"""英伟达 2028 财年：载板上限内，价格、结构和成本怎样决定每股盈利。

移植自「晶圆到利润」系列 v8-2 情景脚本（01-substrate-limit/materials/v8-eps-scenarios.py，
2026-11-29）。算式和计算顺序不变，输入改从 data/supplychain/nvda.toml 读取。
v8-1 的 C4（HBM 按 TrendForce 综合均价 +121% 乘到每一颗 GPU 上）有重复计算，已被成本推导取代，没有移植。

链条与函数：
- 需求        demand()       计划收入、对华收入占比、买家预算
- 供给        supply()       各环节供需比、最紧的环节、英伟达分到的比例、换代后的 HBM / CoWoS 用量
- 价格与结构  pnl()、scenarios()   载板当量固定为 v4.1 的分配（678.5 万 B300 当量），Rubin 占比和单价可变
- 成本        unit_cost()、costed()   从 2027 财年第四季度（毛利率 71.5%）的成本水平起，逐项加 2027 年涨幅
- 利润        营业利润 = 收入 − 成本 − 运营费用；净利润 = (营业利润 + 其他收入) × (1 − 税率)；EPS = 净利润 ÷ 股数
- 展望检验    outlook_test()、quarterly_growth()、commitments()、guide_reconciliation()
- 检验点      february_check()

单位：收入、成本十亿美元；每颗单价和成本千美元；颗数百万。
"""

from __future__ import annotations

from dataclasses import dataclass

from .inputs import Dataset

CASES = ("low", "center", "stress")
CASE_LABEL = {"low": "低", "center": "中", "stress": "压力"}
CENTER = "C'-cost"

# 引擎里的短名 → 数据键。属性按需读取，Dataset 会记下读过的键。
KEYS = {
    "fy27_rev": "base.fy27_rev", "rev_9m": "base.rev_9m_fy27", "q4_guide": "base.rev_q4_guide_fy27",
    "plan_growth": "base.plan_growth", "uncon": "base.uncon_rev", "compute_frac": "base.compute_frac",
    "asp_b300": "base.asp_b300_compute_k", "asp_rubin": "base.asp_rubin_compute_k",
    "sub_b300": "base.sub_idx_b300", "sub_rubin": "base.sub_idx_rubin",
    "hbm_gb_b300": "base.hbm_gb_b300", "hbm_gb_rubin": "base.hbm_gb_rubin",
    "cowos_b300": "base.cowos_per_wafer_b300", "cowos_rubin": "base.cowos_per_wafer_rubin",
    "plan_b300": "base.plan_units_b300_m", "plan_rubin": "base.plan_units_rubin_m",
    "ship_b300": "base.ship_units_b300_m", "ship_rubin": "base.ship_units_rubin_m",
    "gm_a": "base.gm_q4_fy27", "opex": "base.opex_fy28", "other_inc": "base.other_income_fy28",
    "tax": "base.tax_rate", "shares": "base.diluted_shares", "model_eps_a": "base.model_eps_a",
    "price_up": "pricing.price_up", "gm_c": "pricing.gm_guide_fy28",
    "gm_guide_low": "pricing.gm_guide_fy28_low", "gm_guide_high": "pricing.gm_guide_fy28_high",
    "rubin_ratio": "pricing.rubin_ratio_center", "rubin_ratio_bernstein": "pricing.rubin_ratio_bernstein",
    "cons_eps": "consensus.eps_fy28", "cons_rev": "consensus.rev_fy28",
    "rev_q2": "corporate.rev_q2fy27", "rev_q3": "corporate.rev_q3fy27", "shares_q3fy26": "corporate.shares_q3fy26",
    "supply_fy28": "corporate.supply_commit_fy28", "supply_total": "corporate.supply_commit_total",
    "supply_prior": "corporate.supply_commit_prior",
    # 成本构成
    "ep_logic": "cost.epoch.b200_logic_k", "ep_hbm": "cost.epoch.b200_hbm_k", "ep_cowos": "cost.epoch.b200_cowos_k",
    "ep_yield": "cost.epoch.b200_yield_loss_k", "ep_aux": "cost.epoch.b200_module_aux_k",
    "b300_hbm_pgb": "cost.b300.hbm3e_usd_per_gb", "b300_logic": "cost.b300.logic_k", "b300_cowos": "cost.b300.cowos_k",
    "b300_substrate": "cost.b300.substrate_k", "grace_lp_gb": "cost.b300.grace_lpddr_gb",
    "grace_lp_pgb": "cost.b300.grace_lpddr_usd_per_gb", "pcb_gb300": "cost.b300.ms_pcb_rack_k",
    "sys_b300": "cost.b300.sys_k",
    "ubs_gpu": "cost.rubin.ubs_gpu_k", "ubs_hbm4": "cost.rubin.ubs_hbm4_k", "ubs_vera_si": "cost.rubin.ubs_vera_si_k",
    "ubs_socamm": "cost.rubin.ubs_socamm_k", "rubin_logic": "cost.rubin.logic_k", "pcb_vr200": "cost.rubin.ms_pcb_rack_k",
    "sys_rubin": "cost.rubin.sys_k",
}

MEMORY_CATS = ("hbm3e", "hbm4", "lpddr")


@dataclass(frozen=True)
class PL:
    """一个情景的利润表。"""
    b300: float
    rubin: float
    asp_rubin: float
    price: float
    gm: float
    shares: float
    compute: float
    rev: float
    growth: float
    cogs: float
    gp: float
    op: float
    ni: float
    eps: float
    sub: float
    hbm_bngb: float
    cowos_kw: float

    @property
    def rubin_share(self) -> float:
        return self.rubin / (self.b300 + self.rubin)


@dataclass(frozen=True)
class CostRow:
    label: str
    base: float      # 第四季度水平，千美元
    inc: float       # 2027 年涨幅
    category: str


@dataclass(frozen=True)
class UnitCost:
    product: str
    case: str
    allin: float         # 每颗全口径收入（2026 年价格），千美元
    rows: tuple[CostRow, ...]
    base: float          # 每颗基准成本 = 全口径收入 × (1 − 71.5%)
    delta: float         # 2027 年每颗成本增加
    ident: float         # 有来源的项合计（不含余数和网络产品）
    resid: float
    mem: float

    @property
    def pct(self) -> float:
        return self.delta / self.base


@dataclass(frozen=True)
class Costed:
    """成本推导情景：成本 = 情景 B 的成本 + Σ 颗数 × 每颗成本涨幅。"""
    tag: str
    case: str
    pl: PL
    base_cogs: float
    d_cogs: float
    d_rev: float
    gp_base: float
    b300_part: float     # 成本增加里 B300 的份额

    @property
    def cost_take(self) -> float:
        """涨价多收的收入里，用来付成本上涨的比例。"""
        return self.d_cogs / self.d_rev


@dataclass(frozen=True)
class Reconciliation:
    """公司指引 72.5% 和成本推导值怎样对上。"""
    tag: str
    guide_d_cogs: float      # 指引隐含的成本增加
    guide_cost_take: float
    price_needed: float      # 中值成本下守住 72.5% 需要的涨价
    price_needed_715: float
    at_price: PL
    hbm4_allowed: float      # 涨价 15%、其他项中值时，守住 72.5% 允许的 HBM4 涨幅
    hbm4_low_end: float      # 外部估计最低端（46%），用来对照，不参与计算


@dataclass(frozen=True)
class FebruaryCheck:
    q1_guide: float | None
    gm_low: float | None
    gm_high: float | None
    q1_confirm: float        # 不高于它：看空成立（中心）
    q1_falsify: float        # 超过它（且毛利率守住）：看空不成立（上沿）
    bear_confirmed: bool
    bear_falsified: bool
    readings: tuple[str, ...]


class Nvidia:
    def __init__(self, ds: Dataset):
        self.ds = ds

    def __getattr__(self, name):
        if name in KEYS:
            return self.ds[KEYS[name]]
        raise AttributeError(name)

    def inputs_for(self, fn) -> set[str]:
        """运行 fn，返回它读过的数据键。"""
        before = set(self.ds.used)
        self.ds.used.clear()
        fn()
        used = set(self.ds.used)
        self.ds.used |= before
        return used

    # ------------------------------------------------------------ 价格与结构
    @property
    def s_nv(self) -> float:
        """英伟达分到的载板，百万 B300 当量（v4.1 基准分配，所有情景固定）。"""
        return self.ship_b300 * self.sub_b300 + self.ship_rubin * self.sub_rubin

    @property
    def asp_rubin_center(self) -> float:
        """中心情景 Rubin 算力单价 = B300 × 2.0（TrendForce）。"""
        return self.asp_b300 * self.rubin_ratio

    def asp_r(self, panel: int) -> float:
        """panel 1：Rubin 按模型重建值（2.44 倍）；panel 2：按外部估计（2.0 倍）。"""
        return self.asp_rubin if panel == 1 else self.asp_rubin_center

    def pnl(self, b300, rubin, asp_r, price=1.0, gm=None, shares=None) -> PL:
        gm = self.gm_a if gm is None else gm
        shares = self.shares if shares is None else shares
        compute = (b300 * self.asp_b300 + rubin * asp_r) * price
        dc = compute / self.compute_frac
        rev = dc + self.uncon
        gp = rev * gm
        cogs = rev - gp
        op = gp - self.opex
        ni = (op + self.other_inc) * (1 - self.tax)
        return PL(b300=b300, rubin=rubin, asp_rubin=asp_r, price=price, gm=gm, shares=shares,
                  compute=compute, rev=rev, growth=rev / self.fy27_rev - 1, cogs=cogs, gp=gp, op=op, ni=ni,
                  eps=ni / shares, sub=b300 * self.sub_b300 + rubin * self.sub_rubin,
                  hbm_bngb=(b300 * self.hbm_gb_b300 + rubin * self.hbm_gb_rubin) * 8 / 1000,
                  cowos_kw=(b300 / self.cowos_b300 + rubin / self.cowos_rubin) * 1000)

    def mix_units(self, rubin_units: float) -> tuple[float, float]:
        """Rubin 颗数定下后，固定载板里还能装多少 B300。"""
        return (self.s_nv - rubin_units * self.sub_rubin) / self.sub_b300, rubin_units

    def mix_by_share(self, u: float) -> tuple[float, float]:
        """Rubin 占英伟达颗数 u 时的颗数（固定载板）。"""
        n = self.s_nv / ((1 - u) * self.sub_b300 + u * self.sub_rubin)
        return n * (1 - u), n * u

    @property
    def mix_b(self) -> tuple[float, float]:
        """情景 B：Rubin 按计划全部出货，少出的都落在 B300。"""
        return self.mix_units(self.plan_rubin)

    def base_scenarios(self) -> dict[str, PL]:
        bb, br = self.mix_b
        up = 1 + self.price_up
        out = {}
        for prime, panel in (("", 1), ("'", 2)):
            ar = self.asp_r(panel)
            out["A" + prime] = self.pnl(self.ship_b300, self.ship_rubin, ar)
            out["B" + prime] = self.pnl(bb, br, ar)
            out["C" + prime] = self.pnl(bb, br, ar, price=up, gm=self.gm_c)
            out["C1" + prime] = self.pnl(bb, br, ar, price=up, gm=self.gm_a)
        return out

    # ------------------------------------------------------------ 成本
    def inc(self, cat: str, case: str) -> float:
        return self.ds[f"cost.increase.{cat}_{case}"]

    def _items(self, product: str) -> list[tuple[str, float, str, bool]]:
        """(项目, 第四季度每颗金额, 涨幅类别或 'yield', 是否计入良率加权的核心项)。"""
        if product == "B300":
            hbm = self.hbm_gb_b300 * self.b300_hbm_pgb / 1000
            yield_ratio = self.ep_yield / (self.ep_logic + self.ep_hbm + self.ep_cowos)
            return [
                ("HBM3E 288 GB", hbm, "hbm3e", True),
                ("GPU 晶圆（两颗 4NP 晶粒）", self.b300_logic, "logic", True),
                ("CoWoS-L 封装", self.b300_cowos, "cowos", True),
                ("封装良率损失", yield_ratio * (hbm + self.b300_logic + self.b300_cowos), "yield", False),
                ("ABF 载板", self.b300_substrate, "abf", False),
                ("模块辅料", self.ep_aux - self.b300_substrate, "sys", False),
                ("Grace CPU 晶粒（半颗）", self.ubs_vera_si / 2, "logic", False),
                ("LPDDR5X 240 GB", self.grace_lp_gb / 2 * self.grace_lp_pgb / 1000, "lpddr", False),
                ("电路板", self.pcb_gb300 / 72, "pcb", False),
                ("交换芯片、网卡、DPU、托盘件", self.sys_b300 - self.pcb_gb300 / 72, "sys", False),
            ]
        if product == "Rubin":
            cowos = self.b300_cowos * self.cowos_b300 / self.cowos_rubin
            substrate = self.b300_substrate * self.sub_rubin
            return [
                ("HBM4 288 GB", self.ubs_hbm4, "hbm4", True),
                ("GPU 晶圆（两颗 N3P 晶粒加 I/O）", self.rubin_logic, "logic", True),
                ("CoWoS-L 封装", cowos, "cowos", True),
                ("封装良率损失和外围件", self.ubs_gpu - self.ubs_hbm4 - self.rubin_logic - cowos - substrate, "yield", False),
                ("ABF 载板", substrate, "abf", False),
                ("Vera CPU 晶粒（半颗）", self.ubs_vera_si / 2, "logic", False),
                ("SOCAMM2 LPDDR5X 750 GB", self.ubs_socamm / 2, "lpddr", False),
                ("电路板", self.pcb_vr200 / 72, "pcb", False),
                ("交换芯片、网卡、DPU、托盘件", self.sys_rubin - self.pcb_vr200 / 72, "sys", False),
            ]
        raise ValueError(product)

    def unit_cost(self, product: str, asp_compute: float, case: str, hbm4: float | None = None) -> UnitCost:
        """每颗成本：基准 = 全口径收入 × 28.5%；有来源的项按金额填，余数记「其他」；涨幅 = Σ 金额 × 涨幅。
        hbm4 给定时替换 HBM4 涨幅（用于求守住指引允许的 HBM4 涨幅）。"""
        def inc(cat):
            return hbm4 if (cat == "hbm4" and hbm4 is not None) else self.inc(cat, case)
        base_compute = (1 - self.gm_a) * asp_compute
        base_net = (1 - self.gm_a) * asp_compute * (1 / self.compute_frac - 1)
        items = self._items(product)
        core_b = sum(b for _, b, _, core in items if core)
        core_d = sum(b * inc(cat) for _, b, cat, core in items if core)
        rows = [CostRow(label, b, core_d / core_b if cat == "yield" else inc(cat), cat) for label, b, cat, _ in items]
        ident = sum(r.base for r in rows)
        resid = base_compute - ident
        if resid <= 0:
            raise ValueError(f"{product}：有来源的成本项 {ident:.3f} 超过基准成本 {base_compute:.3f}")
        rows.append(CostRow("其他：测试、物流、保修、拨备", resid, inc("resid"), "resid"))
        rows.append(CostRow("网络产品（收入的 15%）", base_net, inc("net"), "net"))
        base = base_compute + base_net
        delta = sum(r.base * r.inc for r in rows)
        mem = sum(r.base for r in rows if r.category in MEMORY_CATS)
        return UnitCost(product=product, case=case, allin=asp_compute / self.compute_frac, rows=tuple(rows),
                        base=base, delta=delta, ident=ident, resid=resid, mem=mem)

    def price_rise_per_gpu(self, uc: UnitCost) -> float:
        """涨价每颗多收，千美元。"""
        return uc.allin * self.price_up

    def unit_costs(self, panel: int, case: str) -> tuple[UnitCost, UnitCost]:
        return (self.unit_cost("B300", self.asp_b300, case),
                self.unit_cost("Rubin", self.asp_r(panel), case))

    def costed(self, tag: str, case: str) -> Costed:
        """tag：'C-cost'（Rubin 2.44 倍）或 "C'-cost"（Rubin 2.0 倍，中心）。"""
        panel = {"C-cost": 1, "C'-cost": 2}[tag]
        bb, br = self.mix_b
        ar = self.asp_r(panel)
        bref = self.pnl(bb, br, ar)                          # 情景 B / B′
        cref = self.pnl(bb, br, ar, price=1 + self.price_up)  # 只用它的收入，毛利率不影响收入
        ub, ur = self.unit_costs(panel, case)
        base_check = bb * ub.base + br * ur.base + (1 - self.gm_a) * self.uncon
        if abs(base_check - bref.cogs) >= 0.05:
            raise AssertionError((base_check, bref.cogs))
        d_cogs = bb * ub.delta + br * ur.delta
        cogs = bref.cogs + d_cogs
        gm = 1 - cogs / cref.rev
        pl = self.pnl(bb, br, ar, price=1 + self.price_up, gm=gm)
        return Costed(tag=tag, case=case, pl=pl, base_cogs=bref.cogs, d_cogs=d_cogs, d_rev=cref.rev - bref.rev,
                      gp_base=bref.gp, b300_part=bb * ub.delta / d_cogs if d_cogs else float("nan"))

    def scenarios(self) -> dict[str, PL]:
        """framework-v8 §5 主表的全部情景。"""
        out = self.base_scenarios()
        for tag in ("C-cost", "C'-cost"):
            head = tag[:-5]
            for case, suffix in (("low", "-low"), ("center", "-cost"), ("stress", "-str")):
                out[head + suffix] = self.costed(tag, case).pl
        return out

    def price_needed_for_gm(self, cogs: float, bref: PL, gm: float) -> float:
        """成本按美元固定时，要多大的涨价才能让毛利率回到 gm。"""
        return (cogs / (1 - gm) - self.uncon) / (bref.rev - self.uncon) - 1

    def guide_reconciliation(self, tag: str) -> Reconciliation:
        panel = {"C-cost": 1, "C'-cost": 2}[tag]
        prime = "" if panel == 1 else "'"
        base = self.base_scenarios()
        bref, cref = base["B" + prime], base["C" + prime]
        c = self.costed(tag, "center")
        cogs_c = c.base_cogs + c.d_cogs
        p_need = self.price_needed_for_gm(cogs_c, bref, self.gm_c)
        bb, br = self.mix_b
        at_price = self.pnl(bb, br, self.asp_r(panel), price=1 + p_need, gm=self.gm_c)
        g_cogs = cref.cogs - bref.cogs
        db = self.unit_cost("B300", self.asp_b300, "center").delta
        lo, hi = -0.5, self.inc("hbm4", "center")
        for _ in range(60):
            mid = (lo + hi) / 2
            dc = bb * db + br * self.unit_cost("Rubin", self.asp_r(panel), "center", hbm4=mid).delta
            lo, hi = (lo, mid) if dc > g_cogs else (mid, hi)
        return Reconciliation(tag=tag, guide_d_cogs=g_cogs, guide_cost_take=g_cogs / (cref.rev - bref.rev),
                              price_needed=p_need, price_needed_715=self.price_needed_for_gm(cogs_c, bref, self.gm_a),
                              at_price=at_price, hbm4_allowed=hi, hbm4_low_end=self.inc("hbm4", "low"))

    @property
    def guide_unit_cost_rise(self) -> float:
        """公司指引 72.5% 加上 15% 涨价，隐含每颗成本只涨多少。"""
        return (1 - self.gm_c) * (1 + self.price_up) / (1 - self.gm_a) - 1

    # ------------------------------------------------------------ 需求与供给
    @property
    def plan_rev(self) -> float:
        return self.fy27_rev * self.plan_growth

    def demand(self) -> dict:
        d = self.ds
        hyperscale_mid = ((d["demand.googl_capex_2026_low"] + d["demand.googl_capex_2026_high"]) / 2
                          + d["demand.amzn_capex_2026"]
                          + (d["demand.meta_capex_2026_low"] + d["demand.meta_capex_2026_high"]) / 2)
        plan_h, ship_h = d["supply.plan_h100e_2027"], d["supply.ship_h100e_2027"]
        return {
            "plan_rev": self.plan_rev,
            "plan_compute": (self.plan_rev - self.uncon) * self.compute_frac,
            "three_cloud_capex_2026": hyperscale_mid,
            "plan_vs_ms_capex_2027": self.plan_rev / d["demand.capex_2027_top5_ms"],
            "china_share_of_q3": d["demand.china_hopper_q3fy27"] / self.rev_q3,
            "china_share_of_fy27": d["demand.china_hopper_q3fy27"] / self.fy27_rev,
            "plan_h100e": plan_h, "ship_h100e": ship_h, "short_h100e": plan_h - ship_h,
            "plan_units": self.plan_b300 + self.plan_rubin, "ship_units": self.ship_b300 + self.ship_rubin,
        }

    def supply(self) -> dict:
        d = self.ds
        ratios = {
            "先进制程晶圆（N4）": d["supply.ratio_wafer_n4"],
            "先进制程晶圆（N3）": d["supply.ratio_wafer_n3"],
            "CoWoS 封装": d["supply.cowos_supply_2027_kw"] / d["supply.cowos_demand_plan_kw"],
            "HBM": d["supply.hbm_supply_2027_bngb"] / d["supply.hbm_demand_plan_2027_bngb"],
            "ABF 载板": d["supply.substrate_supply_2027"] / d["supply.substrate_demand_plan_2027"],
        }
        binding = min(ratios, key=ratios.get)
        osat, eff, dem = d["supply.cowos_osat_kpm"], d["supply.cowos_eff_factor"], d["supply.cowos_demand_plan_kw"]
        base = self.base_scenarios()
        a, b = base["A"], base["B"]
        return {
            "ratios": ratios, "binding": binding,
            "substrate_gap": d["supply.substrate_demand_plan_2027"] / d["supply.substrate_supply_2027"] - 1,
            "substrate_growth_2027": d["supply.substrate_supply_2027"] / d["supply.substrate_supply_2026"] - 1,
            "nvda_ship_share": (self.ship_b300 + self.ship_rubin) / (self.plan_b300 + self.plan_rubin),
            "s_nv": self.s_nv,
            "cowos_ratio_ctee": (d["supply.cowos_tsmc_kpm_ctee"] + osat) * 12 * eff / dem,
            "cowos_ratio_goldman": (d["supply.cowos_tsmc_kpm_goldman"] + osat) * 12 * eff / dem,
            "hbm_bngb_a": a.hbm_bngb, "hbm_bngb_b": b.hbm_bngb,
            "rubin_hbm4_bngb_b": self.plan_rubin * self.hbm_gb_rubin * 8 / 1000,
            "cowos_kw_a": a.cowos_kw, "cowos_kw_b": b.cowos_kw,
            "rubin_share_a": a.rubin_share, "rubin_share_b": b.rubin_share,
        }

    def price_evidence(self) -> dict:
        d = self.ds
        pe = "price_evidence."
        ornn = {m: (d[f"{pe}ornn_{m.lower()}_1006"], d[f"{pe}ornn_{m.lower()}_1127"]) for m in ("A100", "H100", "H200", "B200")}
        h100 = d[pe + "ornn_h100_1127"]
        axe = d[pe + "axe_contract_usd_m"] * 1e6 / (d[pe + "axe_gpus"] * d[pe + "axe_months"] * 730)
        rubin_q3 = d["pricing.rubin_rev_q3fy27_bn"] * 1e9 / (d["pricing.epoch_r200_units_k"] * 1e3) / 1e3
        allin_b300 = self.asp_b300 / self.compute_frac
        return {
            "ornn": ornn, "ornn_change": {m: n / o - 1 for m, (o, n) in ornn.items()},
            "ratio_to_h100": {m: d[f"{pe}ornn_{m.lower()}_1127"] / h100 for m in ("H200", "B200", "B300")},
            "b300_per_h100e": d[pe + "ornn_b300_1127"] / d[pe + "b300_h100e"], "h100": h100,
            "h100_1yr_drop": d[pe + "h100_1yr_2025_10"] / d[pe + "h100_1yr_mid2023"] - 1,
            "dc_rev_multiple": d[pe + "dc_rev_q3fy26"] / d[pe + "dc_rev_q2fy24"],
            "axe_per_hr": axe, "axe_vs_ondemand": axe / d[pe + "ornn_b300_1127"],
            "ms_rack_ratio": d["pricing.ms_rack_vr200_musd"] / d["pricing.ms_rack_gb300_musd"],
            "tf_value_per_rack_max": (1 + d["pricing.tf_nvl72_value_growth"]) / (1 + d["pricing.tf_nvl72_unit_growth"]),
            "rubin_q3_per_gpu_k": rubin_q3, "rubin_q3_vs_b300": rubin_q3 / allin_b300,
            "model_ratio": self.asp_rubin / self.asp_b300,
            "allin_b300": allin_b300, "allin_rubin_model": self.asp_rubin / self.compute_frac,
            "allin_rubin_center": self.asp_rubin_center / self.compute_frac,
        }

    # ------------------------------------------------------------ 展望检验
    def outlook_test(self) -> dict:
        """75% 的展望在模型给英伟达的载板量里能不能站住（v8 第 4 节）。"""
        need = (self.plan_rev - self.uncon) * self.compute_frac
        a = self.base_scenarios()["A"]
        out = {"need_compute": need, "uplift": need / a.compute - 1, "plan_gap_a": self.plan_rev / a.rev - 1, "panels": {}}
        bb, br = self.mix_b
        for panel in (1, 2):
            ar = self.asp_r(panel)
            bm = self.pnl(bb, br, ar)

            def comp_at(u):
                x, y = self.mix_by_share(u)
                return (x * self.asp_b300 + y * ar) * (1 + self.price_up)
            if comp_at(1.0) < need:
                u_need = None
            else:
                lo, hi = 0.0, 1.0
                for _ in range(60):
                    mid = (lo + hi) / 2
                    lo, hi = (mid, hi) if comp_at(mid) < need else (lo, mid)
                u_need = hi
            all_r = self.s_nv / self.sub_rubin
            out["panels"][panel] = {"price_needed_b_mix": need / bm.compute - 1, "rubin_share_needed": u_need,
                                    "all_rubin_units": all_r, "price_needed_all_rubin": need / (all_r * ar) - 1}
        return out

    @property
    def q4_13wk(self) -> float:
        """第四季度 14 周指引折成 13 周。"""
        return self.q4_guide * 13 / 14

    def quarterly_growth(self, rev: float) -> float:
        """从第四季度 13 周口径起，连续四个季度同一环比 g，四季合计等于 rev。"""
        target = rev / self.q4_13wk
        lo, hi = -0.5, 1.0
        g = 0.0
        for _ in range(80):
            g = (lo + hi) / 2
            s = sum((1 + g) ** k for k in range(1, 5))
            lo, hi = (g, hi) if s < target else (lo, g)
        return g

    def quarterly_path(self) -> dict:
        q1 = self.rev_9m - self.rev_q2 - self.rev_q3
        sc = self.scenarios()
        paths = {f"{self.plan_growth - 1:.0%} 计划": self.plan_rev, "C": sc["C"].rev, "C'": sc["C'"].rev, "A": sc["A"].rev}
        return {"q1fy27": q1, "q2fy27": self.rev_q2, "q3fy27": self.rev_q3, "q4_13wk": self.q4_13wk,
                "qoq": {"Q2": self.rev_q2 / q1 - 1, "Q3": self.rev_q3 / self.rev_q2 - 1,
                        "Q4": self.q4_guide / self.rev_q3 - 1, "Q4_13wk": self.q4_13wk / self.rev_q3 - 1},
                "paths": {k: (v, self.quarterly_growth(v)) for k, v in paths.items()}}

    def commitments(self) -> dict:
        sc = self.scenarios()
        cogs = {f"{self.plan_growth - 1:.0%} 计划，毛利率 {self.gm_c:.1%}": self.plan_rev * (1 - self.gm_c)}
        cogs.update({k: sc[k].cogs for k in ("A", "C", "C'", "C-cost", "C'-cost", "C'-low", "C'-str")})
        return {"fy28": self.supply_fy28, "total": self.supply_total, "prior": self.supply_prior,
                "cogs": cogs, "ratio": {k: v / self.supply_fy28 for k, v in cogs.items()}}

    def recovery(self) -> dict:
        """少出货的收入，换代和涨价补回多少（v8 第 3 节）。"""
        base = self.base_scenarios()
        out = {}
        for panel, prime in ((1, ""), (2, "'")):
            a, b, c = base["A" + prime], base["B" + prime], base["C" + prime]
            gap = self.plan_rev - a.rev
            out[panel] = {"gap": gap, "mix": b.rev - a.rev, "price": c.rev - b.rev, "rev_c": c.rev,
                          "recovered": (c.rev - a.rev) / gap}
        return out

    # ------------------------------------------------------------ 敏感性
    def sensitivity(self) -> dict:
        bb, br = self.mix_b
        up = 1 + self.price_up
        out = {}
        for tag, panel in (("C", 1), ("C'", 2)):
            ar = self.asp_r(panel)
            base = self.pnl(bb, br, ar, price=up, gm=self.gm_c).eps
            out[tag] = {"eps": base,
                        "per_price_pt": self.pnl(bb, br, ar, price=up + 0.01, gm=self.gm_c).eps - base,
                        "per_gm_pt": self.pnl(bb, br, ar, price=up, gm=self.gm_c + 0.01).eps - base}
        return out

    def ratio_sweep(self, ratios=(1.8, 2.0, 2.2, 2.44)) -> list[dict]:
        """Rubin 单价倍数变化时，指引口径和成本推导口径的每股盈利（v8 第 13 节）。"""
        bb, br = self.mix_b
        up = 1 + self.price_up
        db = self.unit_cost("B300", self.asp_b300, "center").delta
        rows = []
        for ratio in ratios:
            ar = self.asp_b300 * ratio
            b = self.pnl(bb, br, ar)
            c = self.pnl(bb, br, ar, price=up, gm=self.gm_c)
            cogs = b.cogs + bb * db + br * self.unit_cost("Rubin", ar, "center").delta
            gm = 1 - cogs / c.rev
            r = self.pnl(bb, br, ar, price=up, gm=gm)
            rows.append({"ratio": ratio, "gm_cost": gm, "eps_cost": r.eps, "eps_guide": c.eps,
                         "cost_take": (cogs - b.cogs) / (c.rev - b.rev)})
        return rows

    def guide_eps(self, ratio: float) -> float:
        """指引口径（毛利率 72.5%、涨价 15%、B 的颗数）下，Rubin 单价倍数为 ratio 时的每股盈利。
        倍数很低时有来源的成本项会超过基准成本，成本推导不适用，只能用这个口径（v8 第 8 节）。"""
        bb, br = self.mix_b
        return self.pnl(bb, br, self.asp_b300 * ratio, price=1 + self.price_up, gm=self.gm_c).eps

    def buyback(self) -> dict:
        """按过去一年稀释股数下降的速度，2028 财年平均股数和每股盈利（不用股价）。"""
        yoy = self.shares / self.shares_q3fy26 - 1
        sh = self.shares * (1 + yoy * 4.5 / 4)
        bb, br = self.mix_b
        up = 1 + self.price_up
        return {"yoy": yoy, "shares": sh,
                "C": self.pnl(bb, br, self.asp_rubin, price=up, gm=self.gm_c, shares=sh).eps,
                "C'": self.pnl(bb, br, self.asp_rubin_center, price=up, gm=self.gm_c, shares=sh).eps}

    # ------------------------------------------------------------ 检验点
    def thresholds(self) -> dict:
        """2 月财报的第一季度收入指引分界：从第四季度 13 周口径按中心和上沿的环比走一步。"""
        sc = self.scenarios()
        g_c = self.quarterly_growth(sc[CENTER].rev)
        g_u = self.quarterly_growth(sc["C-cost"].rev)
        return {"g_center": g_c, "g_upper": g_u,
                "q1_center": self.q4_13wk * (1 + g_c), "q1_upper": self.q4_13wk * (1 + g_u),
                "q1_confirm": round(self.q4_13wk * (1 + g_c), 1), "q1_falsify": round(self.q4_13wk * (1 + g_u), 1),
                "gm_cost_center": sc[CENTER].gm, "gm_cost_stress": sc["C'-str"].gm}

    def february_check(self, q1_rev_guide: float | None = None, gm_guide_low: float | None = None,
                       gm_guide_high: float | None = None) -> FebruaryCheck:
        """2 月下旬第四季度财报的读法。
        q1_rev_guide：第一季度收入指引，十亿美元；gm_guide_low/high：下一财年毛利率指引区间。
        确认空方：第一季度指引不高于 134.2。证伪：毛利率指引守住 72%–73%，且第一季度指引超过 141.0。"""
        t = self.thresholds()
        lo_c, hi_f = t["q1_confirm"], t["q1_falsify"]
        readings = []
        if q1_rev_guide is not None:
            if q1_rev_guide <= lo_c:
                readings.append(f"第一季度收入指引 {q1_rev_guide:.1f} ≤ {lo_c:.1f}：每季增长不超过 {t['g_center']:.1%}，看空成立，向中心情景 C'-cost 靠")
            elif q1_rev_guide <= hi_f:
                readings.append(f"第一季度收入指引 {q1_rev_guide:.1f} 在 {lo_c:.1f} 和 {hi_f:.1f} 之间：越靠近 {hi_f:.1f}，越接近上沿情景")
            else:
                readings.append(f"第一季度收入指引 {q1_rev_guide:.1f} > {hi_f:.1f}：每季增长超过 {t['g_upper']:.1%}，是上沿情景（Rubin 约 2.44 倍）")
        gm_holds = None
        if gm_guide_low is not None:
            gm_holds = gm_guide_low >= self.gm_guide_low - 1e-9 and (gm_guide_high is None or gm_guide_high >= self.gm_guide_high - 1e-9)
            mid = gm_guide_low if gm_guide_high is None else (gm_guide_low + gm_guide_high) / 2
            if gm_holds:
                readings.append(f"下一财年毛利率指引守住 {self.gm_guide_low:.0%}–{self.gm_guide_high:.0%}：指引守住情景，涨价可能超过 15%")
            elif mid < t["gm_cost_stress"] + 1e-9:
                readings.append(f"毛利率指引中值 {mid:.1%} 低到成本压力情景（{t['gm_cost_stress']:.2%}）")
            elif mid < t["gm_cost_center"]:
                readings.append(f"毛利率指引中值 {mid:.1%} 低于成本推导中值 {t['gm_cost_center']:.2%}：看空加深")
            else:
                readings.append(f"毛利率指引中值 {mid:.1%} 在成本推导中值和 72% 之间")
        confirmed = q1_rev_guide is not None and q1_rev_guide <= lo_c
        falsified = bool(gm_holds) and q1_rev_guide is not None and q1_rev_guide > hi_f
        if falsified:
            readings.append("毛利率守住且第一季度指引超过上沿分界：看空不成立，按上沿情景看")
        return FebruaryCheck(q1_guide=q1_rev_guide, gm_low=gm_guide_low, gm_high=gm_guide_high, q1_confirm=lo_c,
                             q1_falsify=hi_f, bear_confirmed=confirmed, bear_falsified=falsified,
                             readings=tuple(readings))
