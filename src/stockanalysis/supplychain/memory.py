"""美光、闪迪 2027 年：存储周期里的需求、供给、合约价格、成本和季度利润。

移植自 wafer-model-v4 的存储层（model/layers/memory.py，2026-11-26），算式和顺序不变，
输入改从 data/supplychain/memory.toml 读取。没有移植的部分：AI 出货联动弹性（基准为 0）和
闪迪回购敏感性（要用股价）；两者在基准情形里都不起作用。

链条：
- 需求与供给：行业 HBM 售出 = min(供给, 载板约束下的需求 × 良率缓冲)。HBM 需求接英伟达一侧的载板约束。
  DRAM 2027 年仍供不应求，NAND 位元供给 +25%–30% 而中国云厂商削减企业级 SSD 采购。
- 价格：常规 DRAM、NAND 每季 = 上季 × (1 + 位元增速) × (1 + 有效价格变化)；
  有效价格变化 = 市场价格变化 × (1 − 合约覆盖 × (1 − 传导率))。
- 成本：美光非 HBM 成本每季按固定增速上升（折旧），HBM 成本 = HBM 收入 × 30%；闪迪每 GB 成本持平。
- 利润：税前 = 收入 − 成本 − 营业费用 + 其他收入；净利润 = 税前 × (1 − 税率)；EPS = 净利润 ÷ 股数。

单位：十亿美元；每股美元。季度键：美光 FQ1-27..FQ1-28，闪迪 FQ1-27..FQ2-28。
"""

from __future__ import annotations

from dataclasses import dataclass

from .inputs import Dataset

Q = ("q1", "q2", "q3", "q4")
MU_QUARTERS = ("FQ1-27", "FQ2-27", "FQ3-27", "FQ4-27", "FQ1-28")
SNDK_QUARTERS = ("FQ1-27", "FQ2-27", "FQ3-27", "FQ4-27", "FQ1-28", "FQ2-28")
SCENARIOS = ("base", "bear", "bull")
# 周期正常化示意的参数（MU_SNDK_RISK §4.2）：收入回到 2027 日历年估算值的 60%；毛利率的低情形 30%
NORM_REV_FRAC = 0.6
NORM_GM_LOW = 0.30


@dataclass(frozen=True)
class Quarter:
    rev: float
    cogs: float
    gm: float
    opex: float
    pretax: float
    ni: float
    shares: float
    eps: float
    hbm: float | None = None
    conv_dram: float | None = None
    nand: float | None = None


@dataclass(frozen=True)
class Company:
    ticker: str
    quarters: dict[str, Quarter]
    fy27: tuple[str, ...]
    cy27: tuple[str, ...]
    consensus_fy27: float
    consensus_fy28: float
    fy_next_weight: float          # 2027 日历年里属于下一财年的月份比例
    hbm_cy27: float | None = None

    def _sum(self, keys, field):
        return sum(getattr(self.quarters[k], field) for k in keys)

    @property
    def eps_fy27(self) -> float:
        return self._sum(self.fy27, "eps")

    @property
    def eps_cy27(self) -> float:
        return self._sum(self.cy27, "eps")

    @property
    def rev_fy27(self) -> float:
        return self._sum(self.fy27, "rev")

    @property
    def rev_cy27(self) -> float:
        return self._sum(self.cy27, "rev")

    @property
    def consensus_cy27(self) -> float:
        """按月份加权折成日历年：美光 8 个月 FY27 + 4 个月 FY28；闪迪各半。"""
        w = self.fy_next_weight
        return (1 - w) * self.consensus_fy27 + w * self.consensus_fy28

    @property
    def vs_consensus_cy27(self) -> float:
        return self.eps_cy27 / self.consensus_cy27 - 1

    @property
    def vs_consensus_fy27(self) -> float:
        return self.eps_fy27 / self.consensus_fy27 - 1

    def normalized_eps(self, gm: float, rev_frac: float = NORM_REV_FRAC, other_income: bool = True) -> float:
        """周期正常化示意（MU_SNDK_RISK §4.2）：收入 = 2027 日历年估算值 × rev_frac，毛利率 = gm，
        营业费用、其他收入和税率按 2027 日历年不变。是示意，不是预测。"""
        qs = [self.quarters[k] for k in self.cy27]
        opex = sum(q.opex for q in qs)
        other = sum(q.pretax - (q.rev - q.cogs - q.opex) for q in qs) if other_income else 0.0
        tax = 1 - sum(q.ni for q in qs) / sum(q.pretax for q in qs)
        return (self.rev_cy27 * rev_frac * gm - opex + other) * (1 - tax) / qs[-1].shares


def _eff(market: float, cover: float, pass_through: float) -> float:
    return market * (1 - cover * (1 - pass_through))


def _pnl(rev, cogs, opex, other, tax, shares, **extra) -> Quarter:
    pretax = rev - cogs - opex + other
    ni = pretax * (1 - tax)
    return Quarter(rev=rev, cogs=cogs, gm=1 - cogs / rev, opex=opex, pretax=pretax, ni=ni, shares=shares,
                   eps=ni / shares, **extra)


class Params:
    """数据值加情景覆盖。读值时经过 Dataset，所以会记下读过的键。"""

    def __init__(self, ds: Dataset, scenario: str = "base"):
        if scenario not in SCENARIOS:
            raise ValueError(scenario)
        self.ds = ds
        self.scenario = scenario
        self.over = {} if scenario == "base" else ds.overrides(scenario)
        for k in self.over:
            ds.used.add(f"scenario.{scenario}.{k}")

    def __call__(self, key: str):
        return self.over[key] if key in self.over else self.ds[key]


def hbm_industry(p: Params) -> dict:
    need = p("industry_hbm.hbm_used_bngb") * p("industry_hbm.yield_buffer")
    supply = p("industry_hbm.supply_bngb") * p("industry_hbm.supply_scale")
    mode = p("industry_hbm.mode")
    if mode == "demand_capped":
        sold = min(supply, need)
    elif mode == "all_supply":
        sold = supply
    else:
        raise ValueError(mode)
    price = p("industry_hbm.price_usd_per_gb") * p("industry_hbm.price_factor")
    return {"need_bngb": need, "supply_bngb": supply, "sold_bngb": sold, "utilisation": sold / supply,
            "price_usd_per_gb": price, "rev": sold * price, "mode": mode}


def micron(p: Params, hbm: dict) -> Company:
    g = lambda k: p("mu." + k)  # noqa: E731
    hbm_cy27 = g("hbm_share_2027") * hbm["rev"]
    rev0, hbm0 = g("fq1_rev"), g("fq1_hbm_rev")
    conv = rev0 * g("mix_dram") - hbm0
    nand = rev0 * g("mix_nand")
    other = rev0 - conv - nand - hbm0
    hcr = g("hbm_cost_ratio")
    cogs_x = rev0 * (1 - g("fq1_gm")) - hbm0 * hcr       # 非 HBM 成本
    opex = g("fq1_opex")
    cover, cp = g("contract_cover"), g("contract_pass")
    tax, sh, it = g("tax"), g("shares"), g("interest_q")
    qs = {"FQ1-27": _pnl(rev0, cogs_x + hbm0 * hcr, opex, it, tax, sh, hbm=hbm0, conv_dram=conv, nand=nand)}
    for name, q in zip(MU_QUARTERS[1:], Q):
        conv *= (1 + g("dram_bit_qoq")) * (1 + _eff(p(f"price.dram_{q}"), cover, cp))
        nand *= (1 + g("nand_bit_qoq")) * (1 + _eff(p(f"price.nand_{q}"), cover, cp))
        h = hbm_cy27 * g(f"hbm_ramp_{q}")
        cogs_x *= 1 + g("cogs_qoq")
        opex *= 1 + g("opex_qoq")
        rev = conv + nand + h + other
        qs[name] = _pnl(rev, cogs_x + h * hcr, opex, it, tax, sh, hbm=h, conv_dram=conv, nand=nand)
    return Company("MU", qs, fy27=MU_QUARTERS[:4], cy27=MU_QUARTERS[1:],
                   consensus_fy27=g("consensus_eps_fy27"), consensus_fy28=g("consensus_eps_fy28"),
                   fy_next_weight=4 / 12, hbm_cy27=hbm_cy27)


def sandisk(p: Params) -> Company:
    g = lambda k: p("sndk." + k)  # noqa: E731
    split = g("split")
    q1 = _pnl(g("fq1_rev"), g("fq1_cogs"), g("fq1_opex"), g("fq1_other"), g("fq1_tax"), g("fq1_shares_presplit") * split)
    rev = g("fq2_rev")
    cogs = rev * (1 - g("fq2_gm"))
    opex = g("fq2_opex")
    tax, oth = g("tax"), g("other_q")
    q2 = _pnl(rev, cogs, opex, oth, tax, g("fq2_shares_presplit") * split)
    qs = {"FQ1-27": q1, "FQ2-27": q2}
    cover, npass = g("nbm_cover"), g("nbm_pass")
    sh = g("shares")
    for name, q in zip(SNDK_QUARTERS[2:], Q):
        bits = g("bit_qoq")
        rev *= (1 + bits) * (1 + _eff(p(f"price.nand_{q}"), cover, npass))
        cogs *= (1 + bits) * (1 + g("unit_cost_qoq"))
        opex *= 1 + g("opex_qoq")
        qs[name] = _pnl(rev, cogs, opex, oth, tax, sh)
    return Company("SNDK", qs, fy27=SNDK_QUARTERS[:4], cy27=SNDK_QUARTERS[2:],
                   consensus_fy27=g("consensus_eps_fy27"), consensus_fy28=g("consensus_eps_fy28"),
                   fy_next_weight=6 / 12)


@dataclass(frozen=True)
class MemoryResult:
    scenario: str
    hbm: dict
    mu: Company
    sndk: Company


def run(ds: Dataset, scenario: str = "base", sets: dict | None = None) -> MemoryResult:
    """scenario：base / bear / bull；sets：额外覆盖（单项敏感性），键名同数据键。"""
    p = Params(ds, scenario)
    if sets:
        p.over = {**p.over, **sets}
    hbm = hbm_industry(p)
    return MemoryResult(scenario, hbm, micron(p, hbm), sandisk(p))


def run_all(ds: Dataset) -> dict[str, MemoryResult]:
    return {s: run(ds, s) for s in SCENARIOS}


def december_check(ds: Dataset, res: MemoryResult, fq1_eps: float | None = None, fq1_gm: float | None = None,
                   inventory_days: float | None = None, fq2_eps_guide: float | None = None) -> list[str]:
    """美光 12 月 17 日四个观察点的读法（03 篇）。只写方向，不写弹性。"""
    f = "mu.facts."
    guide, cons1, gm_g = ds["mu.fq1_eps_guide"], ds["mu.consensus_eps_fq1"], ds["mu.fq1_gm"]
    peak, last, target = ds[f + "inventory_days_peak"], ds[f + "inventory_days_fq4_26"], ds[f + "inventory_days_target"]
    model2, cons2 = res.mu.quarters["FQ2-27"].eps, ds["mu.consensus_eps_fq2"]
    out = []
    if fq1_eps is not None:
        if fq1_eps < guide:
            out.append(f"FQ1 每股盈利 {fq1_eps:.2f} 低于指引 {guide:.2f}：2027 年利润有依据这一条变弱，2027 年估算要下调")
        else:
            out.append(f"FQ1 每股盈利 {fq1_eps:.2f} 不低于指引 {guide:.2f}（一致预期 {cons1:.2f}）：只说明 2027 年的利润更稳，回落风险在 2028 年以后")
    if fq1_gm is not None:
        out.append(f"FQ1 毛利率 {fq1_gm:.2%} " + ("守住指引 {:.2%}：2027 年估算站得住".format(gm_g) if fq1_gm >= gm_g - 1e-9
                                              else "低于指引 {:.2%}：2027 年估算往下改".format(gm_g)))
    if inventory_days is not None:
        if inventory_days > last:
            out.append(f"存货天数 {inventory_days:.0f} 高于上季 {last:.0f}，升向上一轮高点 {peak:.0f}：货在积压，回落可能早于 2028 年")
        elif inventory_days <= target:
            out.append(f"存货天数 {inventory_days:.0f} 降回 {target:.0f} 天目标：供给仍偏紧")
        else:
            out.append(f"存货天数 {inventory_days:.0f} 在 {target:.0f} 和 {last:.0f} 之间：没有明显积压")
    if fq2_eps_guide is not None:
        lo = min(model2, cons2)
        if fq2_eps_guide < lo:
            out.append(f"FQ2 每股盈利指引 {fq2_eps_guide:.2f} 低于估算 {model2:.2f} 和一致预期 {cons2:.2f}：价格回落提前")
        else:
            out.append(f"FQ2 每股盈利指引 {fq2_eps_guide:.2f} 不低于估算 {model2:.2f} 和一致预期 {cons2:.2f}：回落的时点往后推")
    return out
