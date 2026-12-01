"""联动模板的报告：reports/supplychain/NVDA_template.md。"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from .inputs import Dataset, load_sources
from .linked import Assumptions, Linked, Result
from .render import _header, _inputs_section, _n, _p, _sp, _table

ALLOC_LABEL = {"fixed_share": "固定份额（长约锁定产能）", "proportional": "按订单比例分"}
MIX_LABEL = {"rubin_first": "先满足 Rubin，剩下给 B300", "proportional": "两种产品同比例打折"}
COST_LABEL = {"low": "低", "center": "中", "stress": "压力"}
SUPPLY_SCENARIOS = [("载板 +10%", "substrate", 1.10), ("载板 +20%", "substrate", 1.20),
                    ("载板 −10%", "substrate", 0.90), ("HBM −10%", "hbm", 0.90),
                    ("HBM −20%", "hbm", 0.80), ("CoWoS −15%", "cowos", 0.85)]


def _assumption_rows(L: Linked, a: Assumptions) -> list[list]:
    d = L.defaults()
    m = L.m
    def pair(x, y, fmt):
        return [fmt(x), fmt(y)]
    rows = [
        ["需求：按公司计划口径的 2028 财年收入增长", *pair(a.demand_growth, d.demand_growth, _p),
         "公司电话会口头说约 75%（媒体转述）；按 v4.1 重建单价折成颗数"],
        ["需求结构：Rubin 占算力需求金额", *pair(a.rubin_rev_share, d.rubin_rev_share, _p),
         "由 v4.1 计划颗数和重建单价推出"],
        ["分配规则", ALLOC_LABEL[a.allocation], ALLOC_LABEL[d.allocation], "主观；两种规则在公司计划需求处结果相同"],
        ["优先系数（英伟达满足率 ÷ 全行业）", f"{a.priority:.3f}", f"{d.priority:.3f}",
         f"v4.1 给英伟达载板 {_p(m.s_nv / L.plan_need['substrate'])}，全行业满足率 "
         f"{_p(L._components_raw()[0].supply / (L.plan_need['substrate'] + L._components_raw()[0].others))}"],
        ["产品结构", MIX_LABEL[a.mix_rule], MIX_LABEL[d.mix_rule], "rubin_first 对应原情景 B，proportional 对应情景 A"],
        ["价格：Rubin 每颗收入 ÷ B300", f"{a.rubin_ratio:.2f}", f"{d.rubin_ratio:.2f}", "TrendForce 约 2.0；按公司计划反推 2.44"],
        ["价格：2027 年涨价", _p(a.price_up), _p(d.price_up), "彭博：多数服务器涨价 15% 以上"],
        ["成本档", COST_LABEL[a.cost_case], COST_LABEL[d.cost_case], "外部报价的低 / 中 / 压力涨幅"],
    ]
    for c in L._components_raw():
        if c.key in a.supply_override:
            rows.append([f"供给改动：{c.label}", _n(a.supply_override[c.key], 2), _n(c.supply, 2), c.unit])
    return rows


def _result_lines(L: Linked, r: Result) -> list[str]:
    m = L.m
    lines = [
        f"- 状态：**{r.regime}**。",
        f"- 需求颗数：B300 {r.demand_b300:.3f}、Rubin {r.demand_rubin:.3f}（百万）；"
        f"出货：B300 {r.b300:.3f}、Rubin {r.rubin:.3f}，是需求的 {_p(r.fill)}。",
        f"- 需求颗数如果全部出货、Rubin 按本次的 {r.a.rubin_ratio:.2f} 倍、不涨价，收入是 {_n(L.demand_revenue(r.a))}"
        f"（{_sp(L.demand_revenue(r.a) / m.fy27_rev - 1)}）。和填的需求增长 {_p(r.a.demand_growth)} 不同，"
        "是因为需求按 v4.1 重建单价（Rubin 2.44 倍）折成颗数。",
        f"- 收入 {_n(r.rev)}（十亿美元），比 2027 财年 {_sp(r.growth)}；毛利率 {_p(r.gm, 2)}；"
        f"营业利润 {_n(r.op)}；每股盈利 **{r.eps:.2f}**，一致预期 {m.cons_eps:.2f}（{_sp(r.eps / m.cons_eps - 1)}）。",
    ]
    if r.binding is None and r.a.price_up > 0:
        lines.append(f"- 注意：这组输入下需求低于供给，但仍然假设涨价 {_p(r.a.price_up)}。供给不紧时涨价缺少依据，"
                     "建议同时把涨价调低再看。")
    return lines


def _stage_table(L: Linked, r: Result) -> list[str]:
    rows = []
    for s in r.stages:
        rows.append([s.label, s.unit, _n(s.nvda_need, 2), _n(s.others, 2), _n(s.supply, 2), _p(s.industry_fill),
                     _n(s.nvda_alloc, 2), _p(s.nvda_fill), _n(s.nvda_used, 2)])
    for label, ratio in L.wafer_ratios().items():
        rows.append([label, "供需比", "—", "—", "—", _p(min(1.0, ratio)), "—", _p(min(1.0, ratio * r.a.priority)), "—"])
    return _table(["环节", "单位", "英伟达需求", "其他买家需求", "全行业供给", "全行业满足率",
                   "英伟达分到", "英伟达满足率", "实际用掉"], rows, right=set(range(2, 9)))


def _curve(L: Linked, a: Assumptions) -> list[str]:
    fixed = L.demand_curve(replace(a, allocation="fixed_share"))
    prop = L.demand_curve(replace(a, allocation="proportional"))
    rows = []
    for f, p in zip(fixed, prop):
        rows.append([_p(f.a.demand_growth, 0), f.regime, _p(f.fill), _n(f.rev), _sp(f.growth), f"{f.eps:.2f}",
                     _n(p.rev), f"{p.eps:.2f}"])
    k_fixed = L.kink(replace(a, allocation="fixed_share"))
    k_prop = L.kink(replace(a, allocation="proportional"))
    return [
        "其他输入都按本次的值不变，只改需求增长（按公司计划口径）。实际增长里包含涨价，也受 Rubin 单价倍数影响，"
        "所以需求增长 0% 时实际增长也不是 0。",
        "",
        *_table(["需求增长", "状态（固定份额）", "出货 ÷ 需求", "收入", "实际增长", "每股盈利",
                 "收入（按订单比例分）", "每股盈利（按订单比例分）"], rows, right={2, 3, 4, 5, 6, 7}),
        "",
        f"- 固定份额：需求增长不超过 {_p(k_fixed)} 时，出货等于需求，收入跟着需求走；超过以后，英伟达分到的载板用完，"
        "颗数不再增加。收入还会慢慢上升，原因是多出来的需求里 Rubin 更多，每单位载板能卖更多钱。",
        f"- 按订单比例分：需求增长超过 {_p(k_prop)} 全行业就开始短缺。之后英伟达订得越多分得越多，收入随需求上升，"
        "但上升得比需求慢。",
        "- 两种规则在公司计划需求（75%）这一点上结果相同，其他需求下差别很大。外部看不到英伟达和载板厂的合同，"
        "所以分配规则只能主观选择。",
        "- 供给决定收入的区间里，需求主要通过价格起作用；本模板的价格是单独的主观输入，没有和短缺程度联动。",
    ]


def _supply_table(L: Linked, a: Assumptions) -> list[str]:
    base = L.run(a)
    rows = [["本次输入", base.regime, _n(base.rev), f"{base.eps:.2f}", "—"]]
    comps = {c.key: c for c in L._components_raw()}
    for label, key, mult in SUPPLY_SCENARIOS:
        sup = a.supply_override.get(key, comps[key].supply) * mult
        r = L.run(replace(a, supply_override={**a.supply_override, key: sup}))
        rows.append([label, r.regime, _n(r.rev), f"{r.eps:.2f}", _sp(r.eps / base.eps - 1)])
    return _table(["2027 年全行业供给", "状态", "收入", "每股盈利", "每股盈利变化"], rows, right={2, 3, 4})


def render_linked(ds: Dataset, a: Assumptions | None = None, today: date | None = None,
                  sources: dict | None = None) -> str:
    today = today or date.today()
    sources = sources or load_sources()
    L = Linked(ds)
    a = a or L.defaults()
    used = L.m.inputs_for(lambda: (L.run(a), L.defaults(), L.demand_curve(a)))
    r = L.run(a)
    d = L.run(L.defaults())
    out = _header("英伟达 2028 财年联动模板：需求 → 供给 → 出货颗数 → 收入 → 利润", ds,
                  "2028 财年（2027-02 至 2028-01，约等于 2027 日历年）",
                  "`src/stockanalysis/supplychain/linked.py`；成本和利润沿用 `nvidia.py`", today)
    out += ["## 这个模板做什么", "",
            "原来的情景（`reports/supplychain/NVDA.md`）直接使用结构化模型 v4.1 给出的出货颗数，改需求或改产能，结果都不会变。"
            "本模板由需求、各环节供给和分配规则算出出货颗数，再接到收入、成本和每股盈利。"
            "用默认输入时，结果和原来的中心情景 C'-cost 相同"
            f"（每股盈利 {d.eps:.2f}，测试锁定）。",
            "",
            "主观输入：需求、需求结构、分配规则、优先系数、产品结构、价格、成本档。"
            "数据输入：各环节 2027 年的全行业供给和其他买家需求、每颗用量、成本构成，见文末的来源和核验状态。",
            "",
            "## 一、本次的主观输入", ""]
    out += _table(["输入", "本次", "默认", "依据"], _assumption_rows(L, a), right=set())
    out += ["", "## 二、结果", ""] + _result_lines(L, r)
    out += ["", "## 三、各环节的需求、供给和分配", ""] + _stage_table(L, r)
    out += ["", "其他买家需求 = v4.1 全行业计划需求 − 英伟达计划需求，固定不变。"
            "先进制程晶圆只有供需比，没有绝对量，按不随需求变化的满足率处理。", ""]
    out += ["## 四、只改需求：需求增长 → 收入和每股盈利", ""] + _curve(L, a)
    out += ["", "## 五、只改供给：一个环节的产能变化", ""] + _supply_table(L, a)
    out += ["", "改一个环节的供给，看最紧的环节会不会换。供给增加后，下一个变紧的环节会接着限制颗数。", "",
            "## 六、限制", "",
            "- 供给输入大多是结构化模型 v4.1 的输出（推导），HBM 供给是假设（未核验）。所以供给端还不能算\"客观\"，"
            "要换成各公司公布的产能计划，才能变成可核对的数。",
            "- 价格没有和短缺程度联动。英伟达按合同分配产品，不按出价高低卖；历史上只有这一轮短缺，没有数据可以估计这个关系。",
            "- 其他买家（AMD、谷歌、亚马逊等自研芯片）的需求固定在 v4.1 的计划值，不随价格和英伟达的出货变化。",
            "- 所有环节用同一个优先系数；一个环节因为别的环节短缺而空出来的产能，不会再分给英伟达。",
            "- 营业费用、其他收入、税率、股数固定，不随收入变化。",
            "- 模板没有用历史数据回测过。要回测，需要 2024–2026 年各环节的产能数据，目前仓库里没有。", ""]
    out += _inputs_section(ds, used, sources, "本模板")
    return "\n".join(out)
