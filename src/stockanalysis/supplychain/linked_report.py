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
BASIS_LABEL = {"public": "公开产能", "v41": "结构化模型 v4.1"}
SUPPLY_SCENARIOS = [("载板 +10%", "substrate", 1.10), ("载板 +20%", "substrate", 1.20),
                    ("载板 −10%", "substrate", 0.90), ("HBM −10%", "hbm", 0.90),
                    ("HBM −20%", "hbm", 0.80), ("CoWoS −15%", "cowos", 0.85)]


def _yi(bn: float) -> str:
    """十亿 Gb → 亿 Gb。"""
    return f"{bn * 10:,.0f} 亿"


def _assumption_rows(L: Linked, a: Assumptions) -> list[list]:
    d = L.defaults()
    m = L.m
    def pair(x, y, fmt):
        return [fmt(x), fmt(y)]
    gap = L.ds["capacity.abf_gap_2027_ms"] if a.abf_gap is None else a.abf_gap
    rows = [
        ["供给口径", BASIS_LABEL[a.supply_basis], BASIS_LABEL[d.supply_basis], "公开口径见第三节"],
        ["载板短缺比例（公开口径）", _p(gap) if a.supply_basis == "public" else "不用", _p(L.ds["capacity.abf_gap_2027_ms"]),
         "摩根士丹利 9.3%（二手、未核实）；各机构 9%–14%；Counterpoint 约 20%"],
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
    other = "v41" if r.a.supply_basis == "public" else "public"
    o = L.run(replace(r.a, supply_basis=other))
    lines.append(f"- 其他输入不变、改用{BASIS_LABEL[other]}的供给：{o.regime}，收入 {_n(o.rev)}，每股盈利 {o.eps:.2f}。")
    if r.binding is None and r.a.price_up > 0:
        lines.append(f"- 注意：这组输入下需求低于供给，但仍然假设涨价 {_p(r.a.price_up)}。供给不紧时涨价缺少依据，"
                     "建议同时把涨价调低再看。")
    return lines


def _basis_table(L: Linked, a: Assumptions) -> list[str]:
    d = L.ds
    pub = L.public_supply(a.abf_gap)
    raw = {c.key: c for c in L._components_raw()}
    gap = d["capacity.abf_gap_2027_ms"] if a.abf_gap is None else a.abf_gap
    rows = [
        ["ABF 载板", raw["substrate"].unit, _n(raw["substrate"].supply, 2), "v4.1 输出（推导）", _n(pub["substrate"], 2),
         f"全行业计划需求 {_n(d['supply.substrate_demand_plan_2027'], 2)} × (1 − 短缺 {_p(gap)})；"
         "没有公开的绝对产能，短缺比例是二手、未核实"],
        ["HBM", raw["hbm"].unit, _n(raw["hbm"].supply, 2), "v3d 报告（未核验，出处不明）", _n(pub["hbm"], 2),
         "韩亚证券 2026-11-13：2027 年三家出货合计（二手）"],
        ["CoWoS 封装", raw["cowos"].unit, _n(raw["cowos"].supply, 2), "v4.1：(13.5 + 5.5 万片/月) × 12 × 0.70",
         _n(pub["cowos"], 2), f"(高盛台积电全年 {d['capacity.cowos_tsmc_2027_goldman_kw']:,.0f} 千片 + 封测厂 "
         f"{d['supply.cowos_osat_kpm']:.0f} 千片/月 × 12) × {d['supply.cowos_eff_factor']:.2f}；封测厂产能和有效系数仍是 v4.1 假设"],
    ]
    out = _table(["环节", "单位", "v4.1 供给", "v4.1 依据", "公开产能", "公开口径的算法和依据"], rows, right={2, 4})
    alt_rows = []
    for key, label, val, _src in L.public_alternatives():
        alt_rows.append([label, raw[key].label, _n(val, 2)])
    hana_d = d["capacity.hbm_2027_hana_demand_bngb"]
    hbm_equiv = pub["hbm"] * (L.plan_need["hbm"] + raw["hbm"].others) / hana_d
    alt_rows.append([f"HBM 需求按韩亚证券 {_yi(hana_d)} Gb（其他买家需求相应提高）", "HBM", _n(hbm_equiv, 2) + "（等效供给）"])
    out += ["", "公开口径里的其他估计（第六节用来做敏感性）：", ""]
    out += _table(["估计", "环节", "全行业供给"], alt_rows, right={2})
    out += ["", "- 其他买家的需求仍然用 v4.1 的计划值；只有供给换成了公开数据。",
            f"- HBM 的公开估计差距很大：韩亚证券 11 月 {_yi(pub['hbm'])} Gb；UBS 5 月给三星 {_yi(d['capacity.hbm_2027_ubs_samsung_bngb'])}、"
            f"海力士 {_yi(d['capacity.hbm_2027_ubs_skhynix_bngb'])}，两家合计约占 {_p(d['capacity.hbm_2027_ubs_two_share'], 0)}，"
            f"推算三家约 {_yi(d['capacity.hbm_2027_ubs_bngb'])}。"
            f"韩亚证券同时估计需求约 {_yi(hana_d)}，高于 v4.1 的全行业计划需求 "
            f"{_yi(d['supply.hbm_demand_plan_2027_bngb'])}，说明 v4.1 的需求口径可能漏了一部分买家。",
            "- CoWoS 无论用哪个公开估计，都明显多于 v4.1，不再是限制。"]
    return out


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


def _hbm_equiv(L: Linked, a: Assumptions) -> float:
    """韩亚证券的 HBM 总需求折成等效供给：在公司计划需求下满足率相同。"""
    raw = {c.key: c for c in L._components_raw()}
    return L.public_supply(a.abf_gap)["hbm"] * (L.plan_need["hbm"] + raw["hbm"].others) / L.ds["capacity.hbm_2027_hana_demand_bngb"]


def _supply_table(L: Linked, a: Assumptions) -> list[str]:
    base = L.run(a)
    rows = [["本次输入", base.regime, _n(base.rev), f"{base.eps:.2f}", "—"]]
    def add(label, over):
        r = L.run(replace(a, supply_override={**a.supply_override, **over}))
        rows.append([label, r.regime, _n(r.rev), f"{r.eps:.2f}", _sp(r.eps / base.eps - 1)])
    cur = {c.key: c.supply for c in L.components(a)}
    if a.supply_basis == "public":
        for key, label, val, _src in L.public_alternatives():
            add(label, {key: val})
        add(f"HBM 需求按韩亚证券 {_yi(L.ds['capacity.hbm_2027_hana_demand_bngb'])} Gb", {"hbm": _hbm_equiv(L, a)})
        add("三个环节都用 v4.1 的供给", {c.key: c.supply for c in L._components_raw()})
    for label, key, mult in SUPPLY_SCENARIOS:
        add(label, {key: cur[key] * mult})
    return _table(["2027 年全行业供给", "状态", "收入", "每股盈利", "每股盈利变化"], rows, right={2, 3, 4})


def render_linked(ds: Dataset, a: Assumptions | None = None, today: date | None = None,
                  sources: dict | None = None) -> str:
    today = today or date.today()
    sources = sources or load_sources()
    L = Linked(ds)
    a = a or L.defaults()
    holder: list[list[str]] = []
    used = L.m.inputs_for(lambda: holder.append(_body(L, a, ds, today)))
    return "\n".join(holder[0] + _inputs_section(ds, used, sources, "本模板"))


def _body(L: Linked, a: Assumptions, ds: Dataset, today: date) -> list[str]:
    r = L.run(a)
    d = L.run(L.defaults("v41"))
    out = _header("英伟达 2028 财年联动模板：需求 → 供给 → 出货颗数 → 收入 → 利润", ds,
                  "2028 财年（2027-02 至 2028-01，约等于 2027 日历年）",
                  "`src/stockanalysis/supplychain/linked.py`；成本和利润沿用 `nvidia.py`", today)
    out += ["## 这个模板做什么", "",
            "原来的情景（`reports/supplychain/NVDA.md`）直接使用结构化模型 v4.1 给出的出货颗数，改需求或改产能，结果都不会变。"
            "本模板由需求、各环节供给和分配规则算出出货颗数，再接到收入、成本和每股盈利。"
            "供给默认用公开产能（第三节）；改用 v4.1 的供给、其他输入取默认值时，结果和原来的中心情景 C'-cost 相同"
            f"（每股盈利 {d.eps:.2f}，测试锁定）。",
            "",
            "主观输入：需求、需求结构、分配规则、优先系数、产品结构、价格、成本档。"
            "数据输入：各环节 2027 年的全行业供给和其他买家需求、每颗用量、成本构成，见文末的来源和核验状态。",
            "",
            "## 一、本次的主观输入", ""]
    out += _table(["输入", "本次", "默认", "依据"], _assumption_rows(L, a), right=set())
    out += ["", "## 二、结果", ""] + _result_lines(L, r)
    out += ["", "## 三、供给口径：v4.1 和公开产能", ""] + _basis_table(L, a)
    out += ["", "## 四、各环节的需求、供给和分配（本次口径）", ""] + _stage_table(L, r)
    out += ["", "其他买家需求 = v4.1 全行业计划需求 − 英伟达计划需求，固定不变。"
            "先进制程晶圆只有供需比，没有绝对量，按不随需求变化的满足率处理。", ""]
    out += ["## 五、只改需求：需求增长 → 收入和每股盈利", ""] + _curve(L, a)
    out += ["", "## 六、只改供给：一个环节的产能变化", ""] + _supply_table(L, a)
    out += ["", "改一个环节的供给，看最紧的环节会不会换。供给增加后，下一个变紧的环节会接着限制颗数。", "",
            "## 七、限制", "",
            "- 公开产能大多是券商和研究机构的估计，经媒体或二手转述，不是公司公告。台积电、载板厂、存储厂都不公布精确产能。",
            "- 载板没有公开的绝对产能。公开口径用\"v4.1 全行业计划需求 × (1 − 短缺比例)\"，短缺比例是二手、未核实的数，"
            "而且没说只算 AI 载板还是全部载板。AI 载板层数多、面积大，短缺可能比全部载板更严重。这是结论最大的不确定性。",
            f"- 载板扩产慢于其他环节：欣兴董事长说 2028 年 IC 载板产能约是 2024 年的 {L.ds['capacity.substrate_2028_vs_2024']:.1f} 倍，"
            "同期 CoWoS 约 6.8 倍（二手转述，未核实）。所以就算 2027 年的缺口比 v4.1 小，载板仍然最可能是限制。",
            "- 其他买家的需求、每颗用量、封测厂 CoWoS 产能和有效系数仍然是 v4.1 的假设。",
            "- 价格没有和短缺程度联动。英伟达按合同分配产品，不按出价高低卖；历史上只有这一轮短缺，没有数据可以估计这个关系。",
            "- 其他买家（AMD、谷歌、亚马逊等自研芯片）的需求固定在 v4.1 的计划值，不随价格和英伟达的出货变化。",
            "- 所有环节用同一个优先系数；一个环节因为别的环节短缺而空出来的产能，不会再分给英伟达。",
            "- 营业费用、其他收入、税率、股数固定，不随收入变化。",
            "- 模板没有用历史数据回测过。要回测，需要 2024–2026 年各环节的产能数据，目前仓库里没有。", ""]
    return out
