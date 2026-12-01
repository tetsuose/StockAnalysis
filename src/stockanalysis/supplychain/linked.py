"""英伟达 2028 财年联动模板：需求、供给、分配决定出货颗数，再接到收入、成本和每股盈利。

和 nvidia.py 的区别：nvidia.py 的出货颗数直接取自结构化模型 v4.1 的输出；这里由下面的规则算出来，
改需求或改产能，颗数、收入和利润会跟着变。默认假设下和 nvidia.py 的情景逐项一致（测试锁住）。

链条：
1. 需求（主观）：按公司计划的口径填 2028 财年收入增长 g；Rubin 占算力需求金额的比例。
   算力需求金额 = (2027 财年收入 × (1 + g) − 不受载板限制的收入) × 算力占比；
   需求颗数 = 金额 ÷ 重建单价（v4.1，Rubin 约为 B300 的 2.44 倍）。g = 75% 时就是公司计划的颗数。
   这是颗数口径：Rubin 实际单价低于 2.44 倍时，同样的颗数收入更少，实际增长低于 g。
2. 供给（数据，两种口径）：每个环节 2027 年的全行业供给，以及其他买家的需求（= v4.1 全行业计划需求 − 英伟达计划需求，固定）。
   - "public"（默认）：公开产能。HBM = 韩亚证券 2027 年出货 392 亿 Gb；CoWoS = (高盛台积电全年 273 万片 + 封测厂
     5.5 万片/月 × 12) × 有效系数 0.70；载板没有公开的绝对量，用"全行业计划需求 × (1 − 公开的短缺比例)"，
     短缺比例默认取摩根士丹利 9.3%（二手、未核实）。
   - "v41"：结构化模型 v4.1 的供给（和原情景一致）。
3. 分配（主观，两种规则）：
   - "fixed_share"（默认）：英伟达分到每个环节供给的固定份额 = 计划需求占全行业计划需求的比例 × 优先系数。
     对应长约锁定产能：英伟达多要也拿不到更多，除非供给增加。
   - "proportional"：短缺时按订单比例分。环节 k 的全行业满足率 = min(1, 供给 ÷ (英伟达需求 + 其他买家需求))，
     英伟达分到 = 自己的需求 × min(1, 满足率 × 优先系数)。订得越多分得越多（牛鞭效应里的"多报订单"）。
   优先系数默认取 v4.1 在载板上给英伟达的比例（78.8%）÷ 全行业满足率（75.8%），对所有环节用同一个系数。
   两种规则在公司计划需求（g = 75%）这一点上结果相同，其他需求下不同。
4. 产品结构（主观）："rubin_first" = 先满足 Rubin，剩下的资源给 B300（对应情景 B）；
   "proportional" = 两种产品同比例打折（对应情景 A）。两种规则都满足所有环节的分配上限。
5. 价格（主观）：Rubin 每颗收入 ÷ B300、2027 年涨价幅度。
6. 成本（数据 + 主观选档）：每颗基准成本 = 全口径收入 × (1 − 71.5%)，加上每颗 2027 年成本涨幅（低 / 中 / 压力）。
7. 利润：沿用 nvidia.py 的 pnl()。

近似：其他买家的需求固定，不随价格变；所有环节用同一个优先系数；
一个环节因别的环节短缺而空出来的产能，不会再分给英伟达（偏保守）。
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .inputs import Dataset
from .nvidia import Nvidia

MIX_RULES = ("rubin_first", "proportional")
ALLOCATIONS = ("fixed_share", "proportional")
SUPPLY_BASES = ("public", "v41")


@dataclass(frozen=True)
class Component:
    key: str
    label: str
    unit: str
    use_b300: float          # 每百万颗用量
    use_rubin: float
    supply: float            # 2027 年全行业供给
    others: float            # 其他买家的需求（固定）
    supply_keys: tuple[str, ...]


@dataclass(frozen=True)
class Assumptions:
    """模板里的主观输入。默认值见 defaults()。"""
    demand_growth: float
    rubin_rev_share: float
    priority: float
    mix_rule: str
    rubin_ratio: float
    price_up: float
    cost_case: str
    allocation: str = "fixed_share"
    supply_basis: str = "public"
    abf_gap: float | None = None      # 公开口径的载板短缺比例；None = 数据里的摩根士丹利 9.3%
    supply_override: dict[str, float] = field(default_factory=dict)   # 环节 key → 全行业供给

    def __post_init__(self):
        if self.mix_rule not in MIX_RULES:
            raise ValueError(f"mix_rule 只能是 {MIX_RULES}")
        if self.supply_basis not in SUPPLY_BASES:
            raise ValueError(f"supply_basis 只能是 {SUPPLY_BASES}")
        if self.allocation not in ALLOCATIONS:
            raise ValueError(f"allocation 只能是 {ALLOCATIONS}")
        if self.cost_case not in ("low", "center", "stress"):
            raise ValueError("cost_case 只能是 low / center / stress")


@dataclass(frozen=True)
class Stage:
    key: str
    label: str
    unit: str
    nvda_need: float
    others: float
    supply: float
    industry_fill: float
    nvda_fill: float
    nvda_alloc: float
    nvda_used: float


@dataclass(frozen=True)
class Result:
    a: Assumptions
    demand_b300: float
    demand_rubin: float
    stages: tuple[Stage, ...]
    binding: str | None          # 最紧的环节；需求低于所有环节的供给时为 None
    b300: float
    rubin: float
    rev: float
    growth: float
    gm: float
    cogs: float
    op: float
    eps: float

    @property
    def fill(self) -> float:
        """英伟达出货颗数 ÷ 需求颗数。"""
        return (self.b300 + self.rubin) / (self.demand_b300 + self.demand_rubin)

    @property
    def regime(self) -> str:
        return "需求决定" if self.binding is None else f"供给决定（{self.binding}）"


class Linked:
    def __init__(self, ds: Dataset):
        self.ds = ds
        self.m = Nvidia(ds)

    # ------------------------------------------------------------ 默认假设（由数据推出）
    @property
    def plan_need(self) -> dict[str, float]:
        """英伟达计划颗数（v4.1）对每个环节的需求。"""
        m = self.m
        return {c.key: m.plan_b300 * c.use_b300 + m.plan_rubin * c.use_rubin for c in self._components_raw()}

    def _components_raw(self) -> list[Component]:
        m, d = self.m, self.ds
        def others(industry_key: str, b, r):
            return d[industry_key] - (m.plan_b300 * b + m.plan_rubin * r)
        hbm_b, hbm_r = m.hbm_gb_b300 * 8 / 1000, m.hbm_gb_rubin * 8 / 1000
        cow_b, cow_r = 1000 / m.cowos_b300, 1000 / m.cowos_rubin
        return [
            Component("substrate", "ABF 载板", "百万 B300 当量", m.sub_b300, m.sub_rubin,
                      d["supply.substrate_supply_2027"],
                      others("supply.substrate_demand_plan_2027", m.sub_b300, m.sub_rubin),
                      ("supply.substrate_supply_2027", "supply.substrate_demand_plan_2027")),
            Component("hbm", "HBM", "十亿 Gb", hbm_b, hbm_r, d["supply.hbm_supply_2027_bngb"],
                      others("supply.hbm_demand_plan_2027_bngb", hbm_b, hbm_r),
                      ("supply.hbm_supply_2027_bngb", "supply.hbm_demand_plan_2027_bngb")),
            Component("cowos", "CoWoS 封装", "千片", cow_b, cow_r, d["supply.cowos_supply_2027_kw"],
                      others("supply.cowos_demand_plan_kw", cow_b, cow_r),
                      ("supply.cowos_supply_2027_kw", "supply.cowos_demand_plan_kw")),
        ]

    def public_supply(self, abf_gap: float | None = None) -> dict[str, float]:
        """公开产能口径的 2027 年全行业供给。"""
        d = self.ds
        gap = d["capacity.abf_gap_2027_ms"] if abf_gap is None else abf_gap
        return {
            "substrate": d["supply.substrate_demand_plan_2027"] * (1 - gap),
            "hbm": d["capacity.hbm_2027_hana_bngb"],
            "cowos": (d["capacity.cowos_tsmc_2027_goldman_kw"] + d["supply.cowos_osat_kpm"] * 12)
                     * d["supply.cowos_eff_factor"],
        }

    def public_alternatives(self) -> list[tuple[str, str, float, str]]:
        """公开口径里的其他估计：(环节 key, 说明, 全行业供给, 来源键)。用于敏感性，不进默认值。"""
        d = self.ds
        dem = d["supply.substrate_demand_plan_2027"]
        osat, eff = d["supply.cowos_osat_kpm"] * 12, d["supply.cowos_eff_factor"]
        ctee_avg = (d["capacity.cowos_tsmc_kpm_2026_ctee"] + d["supply.cowos_tsmc_kpm_ctee"]) / 2 * 12
        return [
            ("substrate", "载板短缺 14%（各机构区间上沿）", dem * (1 - d["capacity.abf_gap_2027_cluster_high"]),
             "capacity.abf_gap_2027_cluster_high"),
            ("substrate", "载板短缺 20%（Counterpoint）", dem * (1 - d["capacity.abf_gap_2027_counterpoint"]),
             "capacity.abf_gap_2027_counterpoint"),
            ("hbm", "HBM 576 亿 Gb（UBS 5 月推算）", d["capacity.hbm_2027_ubs_bngb"], "capacity.hbm_2027_ubs_bngb"),
            ("cowos", "CoWoS：台积电每月 13 万片（2026）到 20 万片（2027）取平均（商业时报）", (ctee_avg + osat) * eff,
             "capacity.cowos_tsmc_kpm_2026_ctee"),
        ]

    def components(self, a: Assumptions) -> list[Component]:
        base = self.public_supply(a.abf_gap) if a.supply_basis == "public" else {}
        return [replace(c, supply=a.supply_override.get(c.key, base.get(c.key, c.supply)))
                for c in self._components_raw()]

    def wafer_ratios(self) -> dict[str, float]:
        """先进制程晶圆只有供需比（v4.1），没有绝对量；作为不随需求变化的满足率。"""
        return {"先进制程晶圆（N3）": self.ds["supply.ratio_wafer_n3"],
                "先进制程晶圆（N4）": self.ds["supply.ratio_wafer_n4"]}

    def defaults(self, supply_basis: str = "public") -> Assumptions:
        m, d = self.m, self.ds
        rub = m.plan_rubin * m.asp_rubin
        share = rub / (rub + m.plan_b300 * m.asp_b300)
        sub = self._components_raw()[0]
        industry_fill = sub.supply / (self.plan_need["substrate"] + sub.others)
        nvda_fill = m.s_nv / self.plan_need["substrate"]
        return Assumptions(demand_growth=m.plan_growth - 1, rubin_rev_share=share,
                           priority=nvda_fill / industry_fill, mix_rule="rubin_first",
                           rubin_ratio=m.rubin_ratio, price_up=m.price_up, cost_case="center",
                           supply_basis=supply_basis)

    # ------------------------------------------------------------ 演算
    def demand_revenue(self, a: Assumptions) -> float:
        """需求颗数全部出货、按本次的 Rubin 倍数、不涨价时的收入。"""
        db, dr = self.demand_units(a)
        return self.m.pnl(db, dr, self.m.asp_b300 * a.rubin_ratio).rev

    def demand_units(self, a: Assumptions) -> tuple[float, float]:
        m = self.m
        compute = (m.fy27_rev * (1 + a.demand_growth) - m.uncon) * m.compute_frac
        compute = max(compute, 0.0)
        return compute * (1 - a.rubin_rev_share) / m.asp_b300, compute * a.rubin_rev_share / m.asp_rubin

    def run(self, a: Assumptions | None = None) -> Result:
        a = a or self.defaults()
        m = self.m
        db, dr = self.demand_units(a)
        comps = self.components(a)
        alloc, need, fills = {}, {}, {}
        plan = self.plan_need
        for c in comps:
            need[c.key] = db * c.use_b300 + dr * c.use_rubin
            total = need[c.key] + c.others
            fills[c.key] = min(1.0, c.supply / total) if total > 0 else 1.0
            if a.allocation == "proportional":
                alloc[c.key] = need[c.key] * min(1.0, fills[c.key] * a.priority)
            else:
                share = plan[c.key] / (plan[c.key] + c.others) * a.priority
                alloc[c.key] = min(need[c.key], share * c.supply)
        wafer = min(1.0, min(self.wafer_ratios().values()) * a.priority)

        if a.mix_rule == "proportional":
            f = min([wafer] + [alloc[c.key] / need[c.key] for c in comps if need[c.key] > 0])
            b300, rubin = db * f, dr * f
        else:
            rubin = min([dr * wafer] + [alloc[c.key] / c.use_rubin for c in comps])
            b300 = min([db * wafer] + [(alloc[c.key] - rubin * c.use_rubin) / c.use_b300 for c in comps])
            b300 = max(b300, 0.0)

        stages = []
        tight = []
        for c in comps:
            used = b300 * c.use_b300 + rubin * c.use_rubin
            stages.append(Stage(c.key, c.label, c.unit, need[c.key], c.others, c.supply, fills[c.key],
                                alloc[c.key] / need[c.key] if need[c.key] else 1.0, alloc[c.key], used))
            if alloc[c.key] < need[c.key] - 1e-9 and used >= alloc[c.key] - 1e-6:
                tight.append((alloc[c.key] / need[c.key], c.label))
        binding = min(tight)[1] if tight else ("先进制程晶圆" if wafer < 1 else None)

        asp_r = m.asp_b300 * a.rubin_ratio
        price = 1 + a.price_up
        rev = m.pnl(b300, rubin, asp_r, price=price).rev
        ub = m.unit_cost("B300", m.asp_b300, a.cost_case)
        ur = m.unit_cost("Rubin", asp_r, a.cost_case)
        cogs = (b300 * (ub.base + ub.delta) + rubin * (ur.base + ur.delta) + (1 - m.gm_a) * m.uncon)
        gm = 1 - cogs / rev
        pl = m.pnl(b300, rubin, asp_r, price=price, gm=gm)
        return Result(a=a, demand_b300=db, demand_rubin=dr, stages=tuple(stages), binding=binding,
                      b300=b300, rubin=rubin, rev=pl.rev, growth=pl.growth, gm=pl.gm, cogs=pl.cogs,
                      op=pl.op, eps=pl.eps)

    def demand_curve(self, a: Assumptions | None = None,
                     growths=(0.0, 0.15, 0.30, 0.45, 0.60, 0.75, 0.90, 1.05)) -> list[Result]:
        a = a or self.defaults()
        return [self.run(replace(a, demand_growth=g)) for g in growths]

    def kink(self, a: Assumptions | None = None) -> float:
        """需求增长超过它以后，出货颗数不再随需求增加（二分法）。"""
        a = a or self.defaults()
        lo, hi = -0.5, 3.0
        if self.run(replace(a, demand_growth=hi)).binding is None:
            return float("inf")
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if self.run(replace(a, demand_growth=mid)).binding is None else (lo, mid)
        return hi
