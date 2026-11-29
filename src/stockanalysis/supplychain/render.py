"""供应链约束下的经营与盈利报告（Markdown）。

render_nvda / render_mu / render_sndk 只读经营数据，不读 [market] 一节，不出现股价；
隐含股价只在 render_implied 里，写进单独的 reports/supplychain/implied_price.md。
sec_section 给 SEC 基本面报告附加一小节指针，没有供应链数据的公司返回 None（报告不变）。
每份报告文末列出它读过的全部输入（Dataset 记录的键），以及这些输入的来源 id。
"""

from __future__ import annotations

import math
from datetime import date

from . import DATASETS, REPORTABLE, amd, implied
from . import memory as mem
from .inputs import Dataset, load, load_sources
from .nvidia import CASES, CENTER, Nvidia

DISCLAIMER = "本报告分析行业供需、价格和成本对公司利润的影响，不涉及股价，不构成投资建议。"
IMPLIED_NOTE = ("不变倍数下的隐含股价是可选的派生输出，单独由 `stockanalysis implied-price` 生成"
                "（reports/supplychain/implied_price.md），不在本报告里。")
SOURCE_NOTE = "数字来自公司文件、研究机构、媒体、行情网站和结构化模型，不来自 XBRL；每条输入的来源 id、日期和核验状态见文末。"

# 闪迪报告不读的存储层键（美光和行业 HBM），以及美光报告不读的键
_SNDK_SKIP = ("mu.", "industry_hbm.", "price.dram_", "scenario.bear.mu.", "scenario.bull.mu.",
              "scenario.bear.industry_hbm.", "scenario.bull.industry_hbm.",
              "scenario.bear.price.dram_", "scenario.bull.price.dram_")
_MU_SKIP = ("sndk.", "scenario.bear.sndk.", "scenario.bull.sndk.")


# ---------------------------------------------------------------- 格式
def _p(x, d=1):
    return "—" if x is None else f"{x * 100:.{d}f}%"


def _sp(x, d=1):
    return "—" if x is None else f"{x * 100:+.{d}f}%"


def _n(x, d=1):
    return "—" if x is None else f"{x:,.{d}f}"


def _usd(k):
    """千美元 → 美元整数（四舍五入；避免 332.5 这类值按银行家舍入显示成 332）。"""
    return f"{math.floor(k * 1000 + 0.5 + 1e-9):,}"


def _cell(s) -> str:
    return str(s).replace("|", "/").replace("\n", " ")


def _table(head: list[str], rows: list[list], right: set[int] | None = None) -> list[str]:
    right = set(range(1, len(head))) if right is None else right
    sep = "|" + "|".join("---:" if i in right else "---" for i in range(len(head))) + "|"
    return ["| " + " | ".join(head) + " |", sep] + ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]


def _value(v) -> str:
    if isinstance(v, float):
        return "占位（nan）" if v != v else f"{v:g}"
    return str(v)


def _src(ds: Dataset, key: str) -> str:
    i = ds.input(key)
    return f"{i.label}，{i.basis}，{'、'.join(i.src)}"


def _inputs_section(ds: Dataset, keys, sources: dict, scope: str) -> list[str]:
    keys = sorted(keys)
    c = ds.counts(keys)
    out = ["## 数据来源与核验状态", "",
           f"{scope}读取了 `data/supplychain/{ds.name}.toml` 的 {len(keys)} 条输入：已核验 {c['verified']}、推导 {c['derived']}、"
           f"未核验 {c['unverified']}。", "",
           "状态：已核验 = 原核对表给出具名来源；推导 = 由其他输入按算式算出，或是结构化模型的输出与反推值（算式可复核，输入可能是假设）；"
           "未核验 = 假设、只有搜索摘要或来源冲突。", ""]
    rows = []
    for k in keys:
        i = ds.input(k)
        rows.append([f"`{k}`", _value(i.value), i.unit, i.label, i.basis, "、".join(i.src), i.as_of, i.formula or i.note])
    out += _table(["键", "数值", "单位", "状态", "来源层级", "来源 id", "日期", "算式或说明"], rows, right={1})
    ids = sorted({s for k in keys for s in ds.input(k).src})
    out += ["", "来源 id：", ""]
    for sid in ids:
        s = sources[sid]
        url = f" {s['url']}" if s.get("url") else ""
        out.append(f"- `{sid}`：{s['title']}（{s['date']}，{s['basis']}；核对位置：{s['record']}）{url}")
    out.append("")
    return out


def _unverified_keys(ds: Dataset, keys) -> list[str]:
    return [f"`{i.key}` = {_value(i.value)}" for i in ds.with_status("unverified", keys)]


def _header(title: str, ds: Dataset, period: str, engine: str, today: date) -> list[str]:
    return [f"# {title}", "",
            f"- 期间：{period}",
            f"- 生成日期：{today}；数据：`data/supplychain/{ds.name}.toml`（材料截止 {ds.meta['as_of']}）",
            f"- 演算：{engine}",
            f"- {DISCLAIMER}{IMPLIED_NOTE}",
            f"- {SOURCE_NOTE}", ""]


# ---------------------------------------------------------------- 英伟达
SCENARIO_ROWS = [  # (情景, Rubin 倍数, 涨价, 毛利率口径)
    ("A", "2.44（模型）", "不变", "71.5%（第四季度，不变）"),
    ("B", "2.44（模型）", "不变", "71.5%"),
    ("C", "2.44（模型）", "+15%", "72.5%（公司指引）"),
    ("C1", "2.44（模型）", "+15%", "71.5%"),
    ("C-low", "2.44（模型）", "+15%", "成本推导，低"),
    ("C-cost", "2.44（模型）", "+15%", "成本推导，中"),
    ("C-str", "2.44（模型）", "+15%", "成本推导，压力"),
    ("A'", "2.0", "不变", "71.5%"),
    ("B'", "2.0", "不变", "71.5%"),
    ("C'", "2.0", "+15%", "72.5%（公司指引）"),
    ("C1'", "2.0", "+15%", "71.5%"),
    ("C'-low", "2.0", "+15%", "成本推导，低"),
    ("C'-cost", "2.0", "+15%", "成本推导，中"),
    ("C'-str", "2.0", "+15%", "成本推导，压力"),
]


def render_nvda(ds: Dataset, today: date | None = None, sources: dict | None = None) -> str:
    today = today or date.today()
    sources = sources or load_sources()
    ds.used.clear()
    m = Nvidia(ds)
    center_keys = m.inputs_for(lambda: m.costed(CENTER, "center"))
    sc = m.scenarios()
    c, c_up, c_g, c_g_up = sc[CENTER], sc["C-cost"], sc["C'"], sc["C"]
    dm, sp, pe = m.demand(), m.supply(), m.price_evidence()
    rec, ot, th = m.recovery(), m.outlook_test(), m.thresholds()
    rc2, rc1 = m.guide_reconciliation("C'-cost"), m.guide_reconciliation("C-cost")
    cc2, cc1 = m.costed(CENTER, "center"), m.costed("C-cost", "center")
    qp, cm = m.quarterly_path(), m.commitments()
    d = ds
    gm_lo, gm_hi = m.gm_guide_low, m.gm_guide_high
    # 文字里的倍数、涨价、毛利率和计划增速都从数据来，数据改了文字跟着改
    lo_r, hi_r = f"{m.rubin_ratio:.1f} 倍", f"{pe['model_ratio']:.2f} 倍"
    up, gc, plan = _p(m.price_up, 0), _p(m.gm_c), _p(m.plan_growth - 1, 0)

    out = _header("NVIDIA 2028 财年：供应链约束下的经营与盈利", ds, d.meta["period"],
                  "`src/stockanalysis/supplychain/nvidia.py`，移植自「晶圆到利润」系列 v8-2 情景脚本，主表 14 个情景与原输出逐项一致", today)

    out += ["## 结论", "",
            f"- **中心情景 {CENTER}**：载板让英伟达只能出货计划的 {_p(sp['nvda_ship_share'])}；Rubin 按计划全部出货、每颗收入取 B300 的 "
            f"{m.rubin_ratio:.1f} 倍（外部估计），单价涨 {_p(m.price_up, 0)}，成本按外部报价逐项加。收入 {_n(c.rev)}（十亿美元），"
            f"增长 {_p(c.growth)}，公司说约 {_p(m.plan_growth - 1, 0)}；毛利率 {_p(c.gm, 2)}，公司指引 {_p(gm_lo, 0)}–{_p(gm_hi, 0)}；"
            f"每股盈利 **{c.eps:.2f}** 美元，比一致预期 {m.cons_eps:.2f} 低 {_p(-(c.eps / m.cons_eps - 1))}。",
            f"- 区间由 Rubin 每颗收入是 B300 的几倍决定：{lo_r}时 {c.eps:.2f}；按公司收入计划倒推的 {pe['model_ratio']:.2f} 倍时 "
            f"{c_up.eps:.2f}（比一致预期 {_sp(c_up.eps / m.cons_eps - 1)}）。毛利率按公司指引 {_p(m.gm_c)} 算，两者是 "
            f"{c_g.eps:.2f} 和 {c_g_up.eps:.2f}。",
            f"- 少出货的收入，换代和涨价补回 {_p(rec[2]['recovered'], 0)}（{lo_r}）到 {_p(rec[1]['recovered'], 0)}（{hi_r}）；"
            f"涨价多收的钱里约 {_p(cc2.cost_take, 0)} 用来付 HBM4、内存和封装的涨价，公司指引隐含只有 {_p(rc2.guide_cost_take, 0)}。",
            f"- 约 {plan} 的收入展望需要每单位载板的收入多 {_p(ot['uplift'])}：Rubin 按 {hi_r}勉强站得住，按 {lo_r}要涨价 "
            f"{_p(ot['panels'][2]['price_needed_b_mix'])}，站不住。",
            f"- **证伪条件**：2 月财报的下一财年毛利率指引守住 {_p(gm_lo, 0)}–{_p(gm_hi, 0)}，且第一季度收入指引超过 {_n(th['q1_falsify'])}"
            f"（十亿美元）。第一季度指引不高于 {_n(th['q1_confirm'])} 则确认中心情景。", ""]

    unv = _unverified_keys(ds, center_keys)
    out += ["## 需要注意", "",
            f"- 中心情景读了 {len(center_keys)} 条输入，其中 {len(unv)} 条未核验（假设）：" + "；".join(unv) + "。理由见文末表格。",
            "- 计划颗数、出货颗数和 B300 / Rubin 单价是结构化模型 v4.1 的输出和反推重建值，不是公司披露。",
            f"- 成本起点是 2027 财年第四季度（毛利率 {_p(m.gm_a)}）的水平，含 2026 年已发生的全部涨价；每项涨幅都是 2027 年平均价对这个水平，"
            "不对 2026 年均价，避免把 2026 年的涨价再算一遍。",
            f"- HBM4 的中心涨幅 {_p(m.inc('hbm4', 'center'), 0)} 是 TrendForce 8 月合约价区间（70%–140%）的低端，作中性；"
            f"{_p(m.inc('hbm4', 'low'), 0)} 是外部估计的最低端（TrendForce 11 月每 Gb 报价推出），只用于低情景和对照。两者不混用。",
            f"- 公司 11 月 17 日在 SK 海力士谈完 2027 年 HBM 量价之后仍重申 {_p(gm_lo, 0)}–{_p(gm_hi, 0)} 的毛利率，这是对成本推导值最强的反证；"
            "本报告仍以成本推导值作中心，理由是涨价幅度和合约价都没有披露，能核对的只有外部报价。",
            f"- 载板占用固定在 v4.1 的分配（英伟达 {m.s_nv:.4f} 百万 B300 当量）。英伟达若拿到更多载板，结论要改，见第六节第 4 条。",
            f"- 治理：{d['corporate.ceo_transition']}。这一项不进本报告的演算，报告也不展开调查内容。",
            "- AMD 的对照没有做，定价输入未核验，见第八节。", ""]

    # 一、需求
    out += ["## 一、需求：2027 年大于供给", ""]
    rows = [
        ["Alphabet 2026 年资本开支", f"{d['demand.googl_capex_2026_low']:.0f}–{d['demand.googl_capex_2026_high']:.0f}", "2027 年「显著增加」，第四季度电话会给数字", _src(d, "demand.googl_capex_2026_low")],
        ["亚马逊 2026 年现金资本开支", f"约 {d['demand.amzn_capex_2026']:.0f}", "", _src(d, "demand.amzn_capex_2026")],
        ["Meta 2026 年资本开支", f"{d['demand.meta_capex_2026_low']:.0f}–{d['demand.meta_capex_2026_high']:.0f}", "", _src(d, "demand.meta_capex_2026_low")],
        ["三家合计（指引中值）", f"约 {dm['three_cloud_capex_2026']:.0f}", "推算，只作量级", "推导"],
        ["瑞银：超大规模云厂商 2027 年资本开支增速", _p(d["demand.capex_growth_2027_ubs"], 0), "2026 年 76%，7 月的估计", _src(d, "demand.capex_growth_2027_ubs")],
        ["摩根士丹利：五家 2027 年资本开支", f"约 {d['demand.capex_2027_top5_ms']:,.0f}", f"英伟达 {plan} 计划 {_n(dm['plan_rev'])} 约占 {_p(dm['plan_vs_ms_capex_2027'], 0)}", _src(d, "demand.capex_2027_top5_ms")],
        ["英伟达第三季度数据中心收入", _n(d["demand.dc_rev_q3fy27"]), f"同比 {_sp(d['demand.dc_growth_q3fy27'], 0)}", _src(d, "demand.dc_rev_q3fy27")],
        ["云行业积压订单（电话会）", f"{d['demand.cloud_backlog_tn']} 万亿", "三个月前 2 万亿", _src(d, "demand.cloud_backlog_tn")],
        ["第三季度对华 Hopper 出货", _n(d["demand.china_hopper_q3fy27"]), f"占当季收入 {_p(dm['china_share_of_q3'])}，占本财年基数 {_p(dm['china_share_of_fy27'], 2)}", _src(d, "demand.china_hopper_q3fy27")],
        ["第四季度指引里的中国数据中心算力收入", _n(d["demand.china_q4_guide"]), f"下一财年 {plan} 是否也不含中国，未核实", _src(d, "demand.china_q4_guide")],
    ]
    out += _table(["指标", "数值（十亿美元）", "说明", "状态、来源"], rows, right={1})
    out += ["", "AI 实验室和新云（合同以吉瓦和多年计）：", ""]
    out += _table(["买家", "规模（金额为十亿美元）", "说明", "状态、来源"], [
        ["OpenAI 与英伟达（意向书）", f"至少 {d['demand.openai_nvda_gw']} 吉瓦；英伟达最多投资 {d['demand.openai_nvda_invest_max']}",
         "第一吉瓦 2026 年下半年用 Vera Rubin；正式协议和进度未核实", _src(d, "demand.openai_nvda_gw")],
        ["SB Energy PORTS 园区（租给 OpenAI）", f"约 {d['demand.sb_energy_gw']} 吉瓦；英伟达信用支持最多 {d['demand.sb_energy_credit_max']}",
         "只放英伟达设备，第一栋 2029 财年", _src(d, "demand.sb_energy_gw")],
        ["Anthropic 与微软、英伟达", f"Azure 算力 {d['demand.anthropic_azure']}；另签最多 1 吉瓦", "Grace Blackwell 和 Vera Rubin", _src(d, "demand.anthropic_azure")],
        ["新云", f"或有承诺 {d['demand.neocloud_contingent']}；云服务和数据中心租赁承诺 {d['demand.cloud_lease_commit']}",
         "英伟达自己的承诺", _src(d, "demand.neocloud_contingent")],
    ], right=set())
    out += ["",
            f"- 实验室的交付集中在 2026 年下半年到 2029 年，和 2027 年的载板缺口同期。合同的风险在买家的融资：英伟达已经开始为园区和新云担保，"
            f"CFO 评论里的担保敞口合计 {d['demand.guarantee_exposure']}（十亿美元）。",
            f"- 公司计划：本财年收入 {_n(m.fy27_rev, 2)}（前三季度 {m.rev_9m} + 第四季度指引 {m.q4_guide}）× {m.plan_growth} = "
            f"{_n(dm['plan_rev'], 2)}，按 GPU 单价折合 {dm['plan_units']:.2f} 百万颗（B300 {m.plan_b300:.2f}、Rubin {m.plan_rubin:.2f}）。",
            f"- 全行业 2027 年计划需求折合 {_n(dm['plan_h100e'], 2)} 百万颗 H100，载板能装 {_n(dm['ship_h100e'], 2)} 百万颗，"
            f"少 {_n(dm['short_h100e'], 2)} 百万颗；按载板面积，需求比供给多 {_p(sp['substrate_gap'])}。",
            f"- 对华禁令已经从收入里出清：2025 年 H20 需要许可证后计提 {d['demand.h20_charge_fy26q1']}（十亿美元），"
            "第四季度指引里的中国数据中心算力收入按 0 计，2027 年不会再扣一次。",
            "- 需求的风险在 2028 年以后和买家融资，不在 2027 年的数量。", ""]

    # 二、供给
    notes = {"ABF 载板": "最紧，是 2027 年唯一的硬约束",
             "HBM": f"不先于载板受限；{d['supply.hbm4_yield_note']}",
             "CoWoS 封装": f"按商业时报、高盛的 2027 年新产能是 {sp['cowos_ratio_ctee']:.2f}–{sp['cowos_ratio_goldman']:.2f}，不再受限",
             "先进制程晶圆（N3）": "不受限", "先进制程晶圆（N4）": "不受限"}
    rows = [[k, f"{v:.3f}", notes[k]] for k, v in sorted(sp["ratios"].items(), key=lambda kv: kv[1])]
    out += ["## 二、供给：各环节 2027 年供需比", "",
            "供需比 = 2027 年供给 ÷ 计划需求，低于 1 就不够。数值是结构化模型 v4.1 的输出（推导）。", ""]
    out += _table(["环节", "供需比", "判断"], rows, right={1})
    out += ["",
            f"- 最紧的环节：**{sp['binding']}**。2027 年载板供给只比 2026 年多 {_p(sp['substrate_growth_2027'])}。"
            f"新产能多在 2028 年：揖斐电大野厂 {d['supply.ibiden_ono_ramp']}；欣兴光复厂 {d['supply.unimicron_kf_ramp']}；"
            f"景硕专属产能扩到 {d['supply.kinsus_dedicated_multiple']} 倍以上，2027 年下半年开始量产。",
            "- 三个百分比各指什么，不要混用：",
            f"  - {_p(sp['ratios']['ABF 载板'])}：全行业载板供需比，2027 年所有 AI 芯片用的载板供给 ÷ 计划需求；",
            f"  - {_p(sp['nvda_ship_share'])}：英伟达出货占自己计划的比例，{dm['ship_units']:.3f} 对 {dm['plan_units']:.4f} 百万颗；",
            f"  - {_p(sc['A'].growth)}：只按出货量、单价停在 2026 年的收入增速（情景 A）。加上涨价和结构是 {_p(c.growth)} 到 "
            f"{_p(c_g_up.growth)}，「按载板只能增长 40%」不再成立。",
            f"- 换代不需要更多 HBM 和 CoWoS：情景 B 的 HBM 用量 {sp['hbm_bngb_b']:.2f} 对 A 的 {sp['hbm_bngb_a']:.2f}（十亿 Gb），"
            f"CoWoS {sp['cowos_kw_b']:.1f} 对 {sp['cowos_kw_a']:.1f}（千片）；Rubin 的 HBM4 用量 {sp['rubin_hbm4_bngb_b']:.2f}，等于计划里 Rubin 的用量。", ""]

    # 三、价格与结构
    ornn, chg = pe["ornn"], pe["ornn_change"]
    rows = [[mdl, f"{o:.2f}", f"{n:.2f}", _sp(chg[mdl]), f"{pe['ratio_to_h100'][mdl]:.2f} 倍" if mdl in pe["ratio_to_h100"] else "—"]
            for mdl, (o, n) in ornn.items()]
    rows.append(["B300", "—", f"{d['price_evidence.ornn_b300_1127']:.2f}", "—", f"{pe['ratio_to_h100']['B300']:.2f} 倍"])
    out += ["## 三、分产品价格与结构", "",
            "### 3.1 租金按型号分开看", "",
            "Ornn 按需成交价指数，每卡每小时美元（10-06 结算值经 uvik.net 转引）。按需是小批量、随用随付；长约是大集群、多年锁定，"
            "两者不能混成一个「GPU 价格」。", ""]
    out += _table(["型号", "10-06", "11-27", "变化", "对 H100（11-27）"], rows)
    out += ["",
            f"- 2026 年连老一代也在涨，新一代涨得更快。按每颗 B300 折合 {d['price_evidence.b300_h100e']} 颗 H100，"
            f"B300 每 H100 当量 {pe['b300_per_h100e']:.2f} 美元，高于 H100 本身的 {pe['h100']:.2f}，买家为新一代付溢价。",
            f"- **H100 或小集群租金不能代表整体 GPU 需求。** H100 一年期租金从 2023 年年中约 {d['price_evidence.h100_1yr_mid2023']:.2f} 美元跌到 "
            f"2025 年 10 月的 {d['price_evidence.h100_1yr_2025_10']:.2f}（{_sp(pe['h100_1yr_drop'])}），同期英伟达数据中心季度收入从 "
            f"{d['price_evidence.dc_rev_q2fy24']:.2f} 增长到 {d['price_evidence.dc_rev_q3fy26']:.1f}（十亿美元），是 {pe['dc_rev_multiple']:.2f} 倍。"
            "老一代降价发生在换代时，不是需求下降。将来 H100 降价、Vera Rubin 涨价可以同时发生。",
            f"- 按需价不代表英伟达的单价：一份 {d['price_evidence.axe_months']} 个月、{d['price_evidence.axe_gpus']:,} 颗 B300 的专属集群合同"
            f"（约 {d['price_evidence.axe_contract_usd_m']} 百万美元，含存储）折合每卡每小时不超过 {pe['axe_per_hr']:.2f} 美元，"
            f"是 Ornn B300 按需价的 {_p(pe['axe_vs_ondemand'], 0)}。", "",
            "### 3.2 整柜价格与 Rubin 的单价倍数", ""]
    rows = [["摩根士丹利物料估算（VR200 对 GB300 整柜）", f"{pe['ms_rack_ratio']:.2f}", _src(d, "pricing.ms_rack_vr200_musd")],
            ["TrendForce：系统均价约为 GB300 的两倍", f"{m.rubin_ratio:.1f}", _src(d, "pricing.rubin_ratio_center")],
            ["TrendForce：NVL72 产值增长 ÷ 出货增长（上限）", f"≤ {pe['tf_value_per_rack_max']:.2f}", _src(d, "pricing.tf_nvl72_value_growth")],
            ["第三季度 Rubin 收入 ÷ Epoch 出货颗数，对 B300 全口径（上限）", f"≤ {pe['rubin_q3_vs_b300']:.2f}", _src(d, "pricing.rubin_rev_q3fy27_bn")],
            ["X 帖转述 Bernstein（下沿）", f"约 {m.rubin_ratio_bernstein}", _src(d, "pricing.rubin_ratio_bernstein")],
            [f"按公司 {plan} 收入计划倒推（模型重建）", f"{pe['model_ratio']:.2f}", _src(d, "base.asp_rubin_compute_k")]]
    out += _table(["估计", "Rubin ÷ B300", "状态、来源"], rows, right={1})
    bern_eps = m.guide_eps(m.rubin_ratio_bernstein)
    out += ["",
            f"中心取 {m.rubin_ratio:.1f} 倍（B300 全口径每颗 {_usd(pe['allin_b300'])} 美元，Rubin {_usd(pe['allin_rubin_center'])} 美元）；"
            f"{pe['model_ratio']:.2f} 倍高于所有外部估计，只作上沿。Bernstein 的约 1.5 倍只作下沿敏感性（指引口径每股盈利 {bern_eps:.2f}；这么低的单价下有来源的成本项已超过基准成本，成本推导不适用）。", "",
            "### 3.3 涨价与换代补回多少", "",
            f"据彭博 8 月 22 日报道，2027 年初起出货的 Vera Rubin 和 Grace Blackwell 服务器多数涨价 {_p(m.price_up, 0)} 以上，原因是内存成本"
            "（这是服务器价格，英伟达自己的涨幅没有披露）。情景 B 让 Rubin 按计划全部出货，少出的落在 B300，"
            f"Rubin 占颗数从 {_p(sp['rubin_share_a'])} 升到 {_p(sp['rubin_share_b'])}。十亿美元：", ""]
    rows = [[lbl, _n(rec[p]["gap"]), _n(rec[p]["mix"]), _n(rec[p]["price"]), _n(rec[p]["rev_c"]),
             _p(sc["C" if p == 1 else "C'"].growth), _p(rec[p]["recovered"], 0)]
            for p, lbl in ((2, f"Rubin {lo_r}"), (1, f"Rubin {hi_r}"))]
    out += _table(["", f"离 {plan} 计划的差额", "换代补回", "涨价补回", "C 的收入", "增长", "补回比例"], rows)
    out += ["", "收入按颗数 × 单价算，补回的是收入；利润还要减成本，见下一节。", ""]

    # 四、成本
    out += ["## 四、成本：涨价的同时投入也在涨", "",
            f"每颗基准成本 = 每颗全口径收入 × (1 − {_p(m.gm_a)})。能找到来源的项按金额填：Rubin 的 GPU、HBM4、Vera 晶粒和 SOCAMM2 用 UBS 的拆解，"
            "B300 的晶圆、CoWoS、良率损失和辅料用 Epoch 的 B200 拆解，电路板用摩根士丹利的物料表；余数记作「其他」。"
            "封装良率损失的涨幅按 HBM、晶圆、CoWoS 加权，因为封装失败时晶粒和 HBM 一起报废。", ""]
    for prod, asp, label in (("B300", m.asp_b300, "B300"), ("Rubin", m.asp_rubin_center, f"Rubin（{m.rubin_ratio:.1f} 倍）")):
        ucs = {k: m.unit_cost(prod, asp, k) for k in CASES}
        u = ucs["center"]
        rows = [[r.label, _usd(r.base), _p(r.base / u.base), _sp(ucs["low"].rows[i].inc), _sp(r.inc),
                 _sp(ucs["stress"].rows[i].inc), _usd(r.base * r.inc)] for i, r in enumerate(u.rows)]
        rows.append(["**合计**", f"**{_usd(u.base)}**", "100.0%", _sp(ucs["low"].pct), f"**{_sp(u.pct)}**", _sp(ucs["stress"].pct), f"**{_usd(u.delta)}**"])
        out += [f"### {label}：每颗成本（美元）", "",
                f"全口径收入 {_usd(u.allin)} 美元（2026 年价格）；其中内存（HBM 加 CPU 内存）{_usd(u.mem)}，占 {_p(u.mem / u.base)}。", ""]
        out += _table(["项目", "第四季度水平", "占比", "2027 涨幅·低", "中", "压力", "中值增加"], rows)
        out.append("")
    rows = []
    for prod, asp, label in (("B300", m.asp_b300, "B300"), ("Rubin", m.asp_rubin, f"Rubin {hi_r}"), ("Rubin", m.asp_rubin_center, f"Rubin {lo_r}")):
        ucs = {k: m.unit_cost(prod, asp, k) for k in CASES}
        u = ucs["center"]
        rise = m.price_rise_per_gpu(u)
        gm_unit = 1 - (u.base + u.delta) / (u.allin * (1 + m.price_up))
        rows.append([label] + [f"+{_usd(ucs[k].delta)}（{_sp(ucs[k].pct)}）" for k in CASES]
                    + [f"+{_usd(rise)}", _p(u.delta / rise, 0), _p(gm_unit)])
    out += ["### 每颗成本涨多少", ""]
    out += _table(["", "低", "中", "压力", f"涨价 {_p(m.price_up, 0)} 每颗多收", "成本上涨占涨价", "单品毛利率（中）"], rows)
    rows = []
    for tag, lbl, rc in ((CENTER, f"Rubin {lo_r}", rc2), ("C-cost", f"Rubin {hi_r}", rc1)):
        cs = {k: m.costed(tag, k) for k in CASES}
        rows.append([lbl, _n(cs["center"].d_rev), f"{_n(cs['center'].d_cogs)}（{_p(cs['center'].cost_take, 0)}）",
                     f"{_n(rc.guide_d_cogs)}（{_p(rc.guide_cost_take, 0)}）",
                     f"{_n(cs['low'].d_cogs)} / {_n(cs['stress'].d_cogs)}",
                     f"{_n(cs['center'].gp_base)} → {_n(cs['center'].pl.gp)}", _p(cs["center"].pl.gm, 2)])
    out += ["", f"按情景 B 的颗数（B300 {m.mix_b[0]:.3f}、Rubin {m.mix_b[1]:.3f} 百万颗）加权，十亿美元：", ""]
    out += _table(["", "涨价多收", "成本多出（中）", f"公司指引 {gc} 隐含", "低 / 压力", "毛利 B → C", "成本推导毛利率"], rows)
    out += ["",
            f"公司的 {gc} 加上 {up} 的涨价，隐含每颗成本只涨 {_p(m.guide_unit_cost_rise)}；自下而上的中值，按颗数加权是 "
            f"{_p(cc1.d_cogs / cc1.base_cogs)} 到 {_p(cc2.d_cogs / cc2.base_cogs)}。英伟达成本里最大的一块是内存，"
            "晶圆、CoWoS 和载板合计占比小，台积电和载板涨价对英伟达成本的影响小于内存。", ""]

    # 五、利润
    out += ["## 五、利润与每股盈利", "",
            "```",
            f"收入     = 颗数 × 每颗全口径收入 + {m.uncon}（边缘计算等，不受载板限制，单价和成本不变）",
            "指引情景 成本 = 收入 × (1 − 毛利率)",
            "成本推导 成本 = 情景 B 的成本 + Σ 颗数 × 每颗成本涨幅；毛利率 = 1 − 成本 ÷ 收入",
            f"营业利润 = 收入 − 成本 − 运营费用 {m.opex}",
            f"净利润   = (营业利润 + 其他收入 {m.other_inc}) × (1 − {m.tax})",
            f"每股盈利 = 净利润 ÷ {m.shares} 十亿股",
            f"载板占用固定在 {m.s_nv:.4f} 百万 B300 当量 = {m.ship_b300} + {m.ship_rubin} × {m.sub_rubin}",
            "```", ""]
    rows = []
    for tag, ratio, price, gmlbl in SCENARIO_ROWS:
        p = sc[tag]
        star = tag == CENTER
        rows.append([f"**{tag}**" if star else tag, f"{p.b300:.3f} + {p.rubin:.3f}", ratio, price, gmlbl, _p(p.gm, 2), _n(p.rev),
                     _p(p.growth), f"**{p.eps:.2f}**" if star else f"{p.eps:.2f}", _sp(p.eps / m.cons_eps - 1)])
    out += _table(["情景", "颗数 B300 + Rubin（百万）", "Rubin 倍数", "涨价", "毛利率口径", "毛利率", "收入", "增长", "每股盈利", "比一致预期"],
                  rows, right={5, 6, 7, 8, 9})
    out += ["",
            f"一致预期 {m.cons_eps:.2f} 美元（2028 财年非 GAAP，分析师平均预测），收入一致预期 {_n(m.cons_rev)}。"
            f"按中值成本守住 {gc} 要涨价 {_p(rc2.price_needed)}（{lo_r}）或 {_p(rc1.price_needed)}（{hi_r}），每股盈利 "
            f"{rc2.at_price.eps:.2f} 和 {rc1.at_price.eps:.2f}。",
            f"情景 A 是只按出货量的旧结论，移植后复算 {sc['A'].eps:.4f}，结构化模型 v4.1 的基准输出是 {m.model_eps_a}。", "",
            "### 敏感性", ""]
    out += _table(["Rubin ÷ B300", "成本推导毛利率", "每股盈利（成本推导）", f"每股盈利（指引 {gc}）", "成本上涨占涨价收入"],
                  [[f"{r['ratio']:.2f}", _p(r["gm_cost"], 2), f"{r['eps_cost']:.2f}", f"{r['eps_guide']:.2f}", _p(r["cost_take"], 0)]
                   for r in m.ratio_sweep()])
    se, bb = m.sensitivity()["C'"], m.buyback()
    bb_c2 = bb["C'"]
    out += ["",
            f"- 指引口径下，单价每多涨 1 个百分点，C' 多 {se['per_price_pt']:.2f} 美元；毛利率每高 1 个百分点，多 {se['per_gm_pt']:.2f} 美元。",
            f"- 回购：按过去一年稀释股数 {_sp(bb['yoy'])} 的速度，2028 财年平均 {bb['shares']:.3f} 十亿股，C' 变 {bb_c2:.2f}，C 变 {bb['C']:.2f}。", ""]

    # 六、展望
    p1, p2 = ot["panels"][1], ot["panels"][2]
    out += [f"## 六、公司约 {plan} 的展望能不能站住", "",
            f"1. 在模型给英伟达的载板量里，{plan} 需要每单位载板的算力收入多 {_p(ot['uplift'])}，即 1 ÷ {sp['nvda_ship_share']:.3f} − 1。",
            f"2. Rubin 按 {hi_r}：按 B 的结构涨价 {_p(p1['price_needed_b_mix'])} 就够；或者涨价 {up}、Rubin 占颗数升到 {_p(p1['rubin_share_needed'])}。"
            f"证据是 {up} 以上、出货以 Vera Rubin 为主，**勉强站得住**。",
            f"3. Rubin 按 {lo_r}：同样结构要涨价 {_p(p2['price_needed_b_mix'])}；即使全部出 Rubin（{p2['all_rubin_units']:.2f} 百万颗）也要涨 "
            f"{_p(p2['price_needed_all_rubin'])}。**站不住。**",
            f"4. 采购承诺：2028 财年到期的供应和产能承诺 {_n(cm['fy28'])}，总额从 {_n(cm['prior'])} 增到 {_n(cm['total'])}。"
            f"承诺含多年期内存和产能预订，不等于当年销售成本，只能说明公司按 {plan} 下了采购单，不能证明载板够。", ""]
    out += _table(["口径", "销售成本", "÷ 2028 财年到期承诺"], [[k, _n(v), f"{cm['ratio'][k]:.2f}"] for k, v in cm["cogs"].items()])
    q = qp["qoq"]
    out += ["",
            f"5. 季度路径：本财年第二、第三季度环比 {_sp(q['Q2'])}、{_sp(q['Q3'])}；第四季度 14 周指引 {m.q4_guide} 折成 13 周 "
            f"{_n(qp['q4_13wk'])}，只比第三季度多 {_sp(q['Q4_13wk'])}。从这里起连续四个季度同一环比：", ""]
    out += _table(["路径", "2028 财年收入", "每季环比"], [[k, _n(v[0]), _p(v[1])] for k, v in qp["paths"].items()])
    out += ["",
            f"6. 毛利率指引 {_p(gm_lo, 0)}–{_p(gm_hi, 0)} 是另一道题。按中值成本守住 {gc}，要涨价 {_p(rc2.price_needed)}（{lo_r}）或 "
            f"{_p(rc1.price_needed)}（{hi_r}）；或者涨价 {up} 而英伟达拿到的 HBM4 只涨 {_p(rc2.hbm4_allowed)}（{lo_r}）或 "
            f"{_p(rc1.hbm4_allowed)}（{hi_r}），都低于外部估计的最低端 {_p(rc2.hbm4_low_end, 0)}。", ""]

    # 七、检验点
    out += ["## 七、检验点与证伪条件", "",
            "### 2027 财年第四季度财报", "",
            f"日期：{d['checkpoints.q4fy27_report']}。第一季度收入指引从第四季度 13 周口径 {_n(qp['q4_13wk'])} 起算：", ""]
    out += _table(["第一季度收入指引（十亿美元）", "每季环比", "读法"], [
        [f"≤ {_n(th['q1_confirm'])}", f"≤ {_p(th['g_center'])}", "看空成立，向中心情景 C'-cost 靠（确认）"],
        [f"{_n(th['q1_confirm'])}–{_n(th['q1_falsify'])}", "—", "在中心和上沿之间，越靠近上沿越接近一致预期"],
        [f"> {_n(th['q1_falsify'])}", f"> {_p(th['g_upper'])}", f"上沿情景（Rubin 约 {hi_r}）；毛利率同时守住则看空不成立（证伪）"],
    ], right=set())
    out += ["",
            f"- 同一份财报的下一财年毛利率指引：守住 {_p(gm_lo, 0)}–{_p(gm_hi, 0)} 是指引守住情景；低于成本推导的 {_p(th['gm_cost_center'], 2)} "
            f"是看空加深；低到 {_p(th['gm_cost_stress'], 2)} 是成本压力情景。",
            "- 可以用代码检查：`Nvidia(ds).february_check(q1_rev_guide=..., gm_guide_low=..., gm_guide_high=...)`。",
            f"- Rubin 占数据中心收入的比例配合 Epoch 的出货颗数，可以算出 Rubin 每颗收入，检验 {lo_r}还是 {hi_r}。", "",
            "### 其他检验点", "",
            f"- {d['checkpoints.mu_fq1_27_report']} 美光财报：2027 年 HBM 价格涨幅和合约覆盖。同比涨幅在 100% 以上，成本向压力情景靠；"
            "在 50% 以下，向低情景靠。",
            "- 2027 年 1 月：TrendForce 第一季度 DRAM 合约价（LPDDR5X 和服务器内存的季度涨幅是否在 8% 以下）；台积电、SK 海力士、三星第四季度财报。",
            "- 2027 年 1 月下旬到 2 月初：Alphabet、Meta、微软、亚马逊第四季度财报给出 2027 年资本开支。增速高于 25%，买家付得起涨价。",
            f"- 2027 年第二季度：欣兴光复厂按时扩产，中心不变；推迟，英伟达出货低于计划的 {_p(sp['nvda_ship_share'])}。",
            "- 每周：Ornn 的 B200、B300 对 H100 的价差。新一代价差缩小是定价能力减弱的最早信号；"
            "B200、B300 的按需租金和长约一起下跌而 H100 不跌，说明新一代供过于求，限制利润的是需求，要按需求重算。", ""]

    # 八、AMD
    a = load("amd")
    miss = amd.missing_inputs(a)
    nv_cost_share = 1 - m.gm_a
    pr = amd.cost_pressure_vs_nvidia(a, nv_cost_share)
    out += ["## 八、AMD 对照为什么没有做", "",
            f"`data/supplychain/amd.toml` 是占位。只按出货量的旧结果是每股盈利 {a['volume_only.eps_2027_model']:.2f}，对一致预期 "
            f"{a['volume_only.consensus_eps_2027']:.2f} 低 {_p(-(a['volume_only.eps_2027_model'] / a['volume_only.consensus_eps_2027'] - 1))}，"
            "但单价、结构和成本都按不变，不能和上面的中心情景比。加价格和成本需要下面三项，都没有核实来源（**未核验**）：", ""]
    out += [f"- `{i.key}`：{i.note}" for i in miss]
    out += ["",
            f"方向参考（依赖未核验的 MI455X 每颗 {a['known.mi455x_hbm_gb']} GB HBM4）：MI455X 的 HBM4 是 Rubin 的 {pr['hbm_per_gpu_vs_rubin']:.1f} 倍；"
            f"AMD 第四季度毛利率指引 {_p(a['known.gm_q4_26_guide'], 0)}，成本占收入约 {_p(pr['amd_cost_share'], 0)}，对英伟达的 "
            f"{_p(nv_cost_share)}，同样的成本涨幅对毛利率的压力约是英伟达的 {pr['pressure_multiple']:.1f} 倍。"
            "`amd.price_mix_cost_eps()` 在定价输入核验之前会拒绝演算。", ""]

    out += _inputs_section(ds, set(ds.used), sources, "本报告")
    return "\n".join(out)


# ---------------------------------------------------------------- 美光、闪迪
def _memory_price_table(ds: Dataset, ticker: str) -> list[str]:
    rows = []
    for q, cal in zip(mem.Q, ("1Q27", "2Q27", "3Q27", "4Q27")):
        nand = ds[f"price.nand_{q}"]
        if ticker == "MU":
            cover, cp = ds["mu.contract_cover"], ds["mu.contract_pass"]
            dram = ds[f"price.dram_{q}"]
            rows.append([cal, _sp(dram), _sp(mem._eff(dram, cover, cp)), _sp(nand), _sp(mem._eff(nand, cover, cp))])
        else:
            cover, cp = ds["sndk.nbm_cover"], ds["sndk.nbm_pass"]
            rows.append([cal, _sp(nand), _sp(mem._eff(nand, cover, cp))])
    head = (["日历季度", "常规 DRAM 市场价", "美光有效", "NAND 市场价", "美光有效"] if ticker == "MU"
            else ["日历季度", "NAND 市场价", "闪迪有效"])
    return _table(head, rows)


def _scenario_eps_table(co_by: dict[str, mem.Company]) -> list[str]:
    lbl = {"base": "基准", "bear": "悲观", "bull": "乐观"}
    rows = [[lbl[s], _n(co.rev_fy27), f"{co.eps_fy27:.2f}", _sp(co.vs_consensus_fy27), _n(co.rev_cy27),
             f"**{co.eps_cy27:.2f}**" if s == "base" else f"{co.eps_cy27:.2f}", _sp(co.vs_consensus_cy27)]
            for s, co in co_by.items()]
    return _table(["情景", "FY27 收入", "FY27 每股盈利", "比 FY27 一致预期", "2027 日历年收入", "2027 日历年每股盈利", "比日历年一致预期"], rows)


def _quarter_table(co: mem.Company, with_mix: bool) -> list[str]:
    rows = []
    for k, q in co.quarters.items():
        r = [k, _n(q.rev, 2)]
        if with_mix:
            r += [_n(q.hbm, 2), _n(q.conv_dram, 2), _n(q.nand, 2)]
        rows.append(r + [_p(q.gm, 2), _n(q.opex, 2), _n(q.ni, 2), f"{q.eps:.2f}"])
    head = ["季度", "收入"] + (["HBM", "常规 DRAM", "NAND"] if with_mix else []) + ["毛利率", "营业费用", "净利润", "每股盈利"]
    return _table(head, rows)


def _base_keys(ds: Dataset, skip: tuple[str, ...]) -> set[str]:
    """基准情形读过的键（不含另一家公司的键）。"""
    ds.used.clear()
    mem.run(ds, "base")
    return {k for k in ds.used if not k.startswith(skip)}


def render_mu(ds: Dataset, today: date | None = None, sources: dict | None = None) -> str:
    today = today or date.today()
    sources = sources or load_sources()
    base_keys = _base_keys(ds, _MU_SKIP)
    ds.used.clear()
    res = mem.run_all(ds)
    mu = res["base"].mu
    h = res["base"].hbm
    f, m_f = "mu.facts.", "market_facts."
    v8_price = ds["industry_hbm.v8_center_price_usd_per_gb"]
    v8_hbm = mem.run(ds, sets={"industry_hbm.price_factor": v8_price / ds["industry_hbm.price_usd_per_gb"]}).mu.eps_cy27
    norm = ds[f + "normalized_eps_report"]
    n_lo, n_hi = mu.normalized_eps(ds[f + "gm_fy22"], other_income=False), mu.normalized_eps(ds[f + "gm_fy22"])
    n30_lo, n30_hi = mu.normalized_eps(mem.NORM_GM_LOW, other_income=False), mu.normalized_eps(mem.NORM_GM_LOW)
    bear, bull = ds.overrides("bear"), ds.overrides("bull")

    out = _header("美光 2027 年：存储周期中的经营与盈利", ds,
                  "2027 日历年，模型口径 FQ2-27 至 FQ1-28（2026-12 至 2027-11，比日历年早一个月）；FY27 = 2026-09 至 2027-08",
                  "`src/stockanalysis/supplychain/memory.py`，移植自 wafer-model-v4 存储层，基准、悲观、乐观三个情形与原输出一致", today)
    out += ["## 结论", "",
            f"- 按出货和价格估算，2027 日历年每股盈利 **{mu.eps_cy27:.2f}** 美元，比折成日历年的一致预期 {mu.consensus_cy27:.2f} 低 "
            f"{_p(-mu.vs_consensus_cy27)}；悲观 {res['bear'].mu.eps_cy27:.2f}，乐观 {res['bull'].mu.eps_cy27:.2f}。",
            f"- 2027 年的利润有指引和合约做依据：FQ1-27 指引收入 {ds['mu.fq1_rev']}（十亿美元）、毛利率 {_p(ds['mu.fq1_gm'], 2)}、每股盈利 "
            f"{ds['mu.fq1_eps_guide']}；剩余履约义务 {ds[f + 'rpo']}（十亿美元）按合约最低价计；TrendForce 下调后仍预计 2027 年 DRAM 供不应求。",
            f"- 风险在 2028 年以后：FY27 净资本开支至少 {ds[f + 'capex_fy27_min']}，是 FY26 {ds[f + 'capex_fy26']} 的 "
            f"{ds[f + 'capex_fy27_min'] / ds[f + 'capex_fy26']:.1f} 倍以上，新厂产出大多在 2028 年；NAND 的新增供给 2027 年就到，回落先出现在 NAND。",
            f"- 周期视角：收入回到 2027 年的 {_p(mem.NORM_REV_FRAC, 0)}、毛利率回到 FY22 的 {_p(ds[f + 'gm_fy22'])} 时，每股盈利约 {norm}"
            f"（复算 {n_lo:.1f}–{n_hi:.1f}），只有 2027 年估算的约 {_p(norm / mu.eps_cy27, 0)}。", ""]
    unv = _unverified_keys(ds, base_keys)
    out += ["## 需要注意", "",
            f"- 基准情形读了 {len(base_keys)} 条输入，其中 {len(unv)} 条未核验（假设）：" + "；".join(unv) + "。理由见文末表格。",
            f"- 行业 HBM 价格口径和英伟达一侧不一致：这里用 TrendForce 2027 年 HBM4 区间中点 {ds['industry_hbm.price_usd_per_gb']} 美元/Gb；"
            f"英伟达 v8 的中心是 2.05 × (1 + 70%) = {v8_price:.3f}。只把 HBM 价格换成后者，美光 2027 日历年每股盈利是 {v8_hbm:.2f}"
            f"（{_sp(v8_hbm / mu.eps_cy27 - 1)}）。这是本仓库新增的推导，源材料没有这个数。",
            "- FY28 一致预期只有雅虎财经一个来源；日历年一致预期 = (8 × FY27 + 4 × FY28) ÷ 12。", ""]

    out += ["## 一、需求与供给：DRAM 仍紧，NAND 先松", "",
            "HBM 接英伟达一侧的供给约束：2027 年 ABF 载板是 AI 芯片最紧的环节（见 `reports/supplychain/NVDA.md` 第二节），加速器出货少了，HBM 的需求也被卡住。", ""]
    out += _table(["行业 HBM 2027 年", "数值", "算式"], [
        ["载板约束下的 HBM 用量（十亿 Gb）", _n(ds["industry_hbm.hbm_used_bngb"], 2), "v4.1 加速器层输出"],
        ["需求（含良率缓冲）", _n(h["need_bngb"], 2), f"× {ds['industry_hbm.yield_buffer']}"],
        ["供给", _n(h["supply_bngb"], 1), "三家合计（假设）"],
        ["售出", _n(h["sold_bngb"], 2), "min(供给, 需求)"],
        ["使用率", _p(h["utilisation"]), "售出 ÷ 供给"],
        ["行业 HBM 收入（十亿美元）", _n(h["rev"]), f"× {h['price_usd_per_gb']} 美元/Gb"],
        ["美光 HBM 收入，2027 日历年", _n(mu.hbm_cy27), f"× 份额 {_p(ds['mu.hbm_share_2027'], 0)}；占美光收入 {_p(mu.hbm_cy27 / mu.rev_cy27)}"],
    ], right={1})
    out += ["",
            f"- DRAM：{ds[m_f + 'dram_undersupplied_2027']}。美光收入大部分来自 DRAM（FY26 {_p(ds['mu.mix_dram'])}）。",
            f"- NAND：2027 年行业资本开支 {_sp(ds[m_f + 'nand_capex_growth_2027'])} 到 {ds[m_f + 'nand_capex_2027']}（十亿美元），位元供给 "
            f"{_sp(ds[m_f + 'nand_bits_growth_2027_low'], 0)} 到 {_sp(ds[m_f + 'nand_bits_growth_2027_high'], 0)}；{ds[m_f + 'china_csp_cuts']}。",
            "- 所以美光对 HBM 的敞口约一成，对 2027 年利润影响最大的是常规 DRAM 和 NAND 的合约价。", ""]
    out += ["## 二、价格路径与合约缓冲", "",
            "有效价格变化 = 市场价格变化 × (1 − 合约覆盖 × (1 − 传导率))。美光长期协议覆盖约 "
            f"{_p(ds['mu.contract_cover'], 0)} 的位元，约 1/4 定期议价，传导率 {_p(ds['mu.contract_pass'], 0)}。", ""]
    out += _memory_price_table(ds, "MU")
    out += ["", "## 三、季度利润路径（十亿美元，非 GAAP）", "",
            "FQ1-27 用公司指引；之后每季：常规 DRAM、NAND = 上季 × (1 + 位元增速) × (1 + 有效价格变化)；HBM = 2027 年美光 HBM 收入 × 季度爬坡比例；"
            f"非 HBM 成本每季 {_sp(ds['mu.cogs_qoq'], 0)}（折旧上升），HBM 成本 = HBM 收入 × {_p(ds['mu.hbm_cost_ratio'], 0)}。", ""]
    out += _quarter_table(mu, with_mix=True)
    out += ["", "## 四、2027 年每股盈利与一致预期", "",
            f"一致预期：FY27 {mu.consensus_fy27}、FY28 {mu.consensus_fy28}，折成日历年 (8 × {mu.consensus_fy27} + 4 × {mu.consensus_fy28}) ÷ 12 = "
            f"{mu.consensus_cy27:.2f}。悲观：DRAM 2Q27 起转跌、NAND 跌得更快、合约传导率 {_p(bear['mu.contract_pass'], 0)}、HBM 价格 {_sp(bear['industry_hbm.price_factor'] - 1, 0)}；乐观：DRAM 涨幅收窄得更慢、"
            f"NAND 温和下跌、HBM 全部售出、份额 {_p(bull['mu.hbm_share_2027'], 0)}。", ""]
    out += _scenario_eps_table({s: r.mu for s, r in res.items()})
    out += ["", "## 五、周期视角：2027 年是高点", "",
            f"- 上一轮：FY22 毛利率 {_p(ds[f + 'gm_fy22'])}；FY23 收入从 {ds[f + 'rev_fy22']:.2f} 降到 {ds[f + 'rev_fy23']:.2f}（十亿美元）"
            f"（{_sp(ds[f + 'rev_fy23'] / ds[f + 'rev_fy22'] - 1)}），年报 GAAP 毛利率 {_p(ds[f + 'gm_fy23_gaap'])}；"
            f"存货天数在 FY23 第三季度升到最高的 {ds[f + 'inventory_days_peak']} 天。",
            f"- 这一轮：FQ1-27 毛利率指引 {_p(ds['mu.fq1_gm'], 2)}，是上一轮高点的 {ds['mu.fq1_gm'] / ds[f + 'gm_fy22']:.1f} 倍；"
            f"FY26 第四季度存货天数 {ds[f + 'inventory_days_fq4_26']}，第三季度降到过 {ds[f + 'inventory_days_target']} 天的目标。",
            f"- 周期正常化示意（MU_SNDK_RISK §4.2）：收入 = 2027 日历年估算 {_n(mu.rev_cy27)} × {_p(mem.NORM_REV_FRAC, 0)}，毛利率 {_p(ds[f + 'gm_fy22'])}，"
            f"营业费用和税率不变。每股盈利约 {norm}（复算：不计利息 {n_lo:.2f}，计利息 {n_hi:.2f}）；毛利率只回到 30% 时 "
            f"{n30_lo:.1f}–{n30_hi:.1f}（毛利率 {_p(mem.NORM_GM_LOW, 0)}）。是示意，不是预测。", ""]
    out += ["## 六、新供给什么时候到", "",
            f"- 美光：FY27 净资本开支至少 {ds[f + 'capex_fy27_min']}，FY26 {ds[f + 'capex_fy26']}（十亿美元）。{ds[f + 'fab_timeline']}。",
            f"- NAND 全行业 2027 年资本开支 {ds[m_f + 'nand_capex_2027']}（{_sp(ds[m_f + 'nand_capex_growth_2027'])}），新增位元 2027 年就到，和降价同一年。", ""]
    fq2 = mu.quarters["FQ2-27"].eps
    out += [f"## 七、{ds[f + 'earnings_date']} 看哪四个数", ""]
    out += _table(["观察点", "对照", "读法"], [
        ["FQ1-27 每股盈利", f"指引 {ds['mu.fq1_eps_guide']}，一致预期 {ds['mu.consensus_eps_fq1']}",
         "低于指引：2027 年利润有依据这一条变弱，估算下调；高于指引：只说明 2027 年更稳，风险仍在 2028 年以后"],
        ["FQ1-27 毛利率", f"指引 {_p(ds['mu.fq1_gm'], 2)}", "守住：2027 年估算站得住；低于指引：估算往下改"],
        ["存货天数", f"上季 {ds[f + 'inventory_days_fq4_26']} 天（上一轮高点 {ds[f + 'inventory_days_peak']}，目标 {ds[f + 'inventory_days_target']}）",
         "升向上一轮高点：货在积压，回落早于 2028 年；降回目标：供给仍偏紧"],
        ["**FQ2-27 每股盈利指引**", f"估算 {fq2:.2f}，一致预期 {ds['mu.consensus_eps_fq2']}",
         "离 2027 年价格走势最近。低于两者：回落提前；持平或高于：回落的时点往后推"],
    ], right=set())
    out += ["", "可以用代码检查：`memory.december_check(ds, res, fq1_eps=..., fq1_gm=..., inventory_days=..., fq2_eps_guide=...)`。", ""]
    out += _inputs_section(ds, {k for k in ds.used if not k.startswith(_MU_SKIP)}, sources, "本报告")
    return "\n".join(out)


def render_sndk(ds: Dataset, today: date | None = None, sources: dict | None = None) -> str:
    today = today or date.today()
    sources = sources or load_sources()
    base_keys = _base_keys(ds, _SNDK_SKIP)
    ds.used.clear()
    res = mem.run_all(ds)
    sn = res["base"].sndk
    f, m_f = "sndk.facts.", "market_facts."
    out = _header("闪迪 2027 年：NAND 降价周期中的经营与盈利", ds,
                  "2027 日历年，FQ3-27 至 FQ2-28（与日历季度相差几天）；FY27 = 2026-07 至 2027-06",
                  "`src/stockanalysis/supplychain/memory.py`，移植自 wafer-model-v4 存储层，三个情形与原输出一致", today)
    out += ["## 结论", "",
            f"- 把 TrendForce 的 NAND 降价路径算进去，2027 日历年每股盈利 **{sn.eps_cy27:.2f}** 美元，比折成日历年的一致预期 "
            f"{sn.consensus_cy27:.2f} 低 {_p(-sn.vs_consensus_cy27)}；悲观 {res['bear'].sndk.eps_cy27:.2f}。FY27 的差距小"
            f"（{_sp(sn.vs_consensus_fy27)}），差在 2027 年下半年。",
            "- 闪迪只做 NAND，不受 HBM 支撑；NAND 的回落比 DRAM 早，是美光的回落会不会早于 2028 年的对照。", ""]
    unv = _unverified_keys(ds, base_keys)
    out += ["## 需要注意", "",
            f"- 基准情形读了 {len(base_keys)} 条输入，其中 {len(unv)} 条未核验（假设）：" + "；".join(unv) + "。"
            "2Q27 以后的 NAND 降幅、位元增速、长期协议的价格传导率（条款没有披露，借用美光的比例）和成本路径都是假设。",
            "- 闪迪 2025 年才从西部数据分拆，上一轮周期没有可比的独立财报。",
            f"- 公司的每股指引是拆股前口径，1 股拆成 {ds['sndk.split']} 股后按 {ds['sndk.split']} 折算。", ""]
    out += ["## 一、为什么闪迪先降价", "",
            f"1. **收入增长靠涨价。** FQ1-27 数据中心产品每 GB 收入同比约 {_sp(ds[f + 'dc_rev_per_gb_yoy'], 0)}，终端产品超过 "
            f"{_sp(ds[f + 'edge_rev_per_gb_yoy'], 0)}，总出货容量只多约 {_p(ds[f + 'exabytes_yoy'], 0)}。价格一转跌，收入的回落比出货容量快。"
            f"数据中心收入 {ds[f + 'dc_rev_fq1']}（十亿美元）占 FQ1-27 收入的 {_p(ds[f + 'dc_rev_fq1'] / ds['sndk.fq1_rev'])}。",
            f"2. **需求缺口出在企业级固态硬盘。** {ds[m_f + 'china_csp_cuts']}。",
            f"3. **价格先从现货跌起。** NAND 现货价已经跌了 {_p(ds[m_f + 'nand_spot_drop'], 0)} 以上；TrendForce 把 4Q26 合约价涨幅预测从 "
            f"{ds[m_f + 'nand_4q26_forecast_old']} 下调为 {ds[m_f + 'nand_4q26_forecast_new']}。",
            "4. **2027 年转为下降。** TrendForce 预计 1Q27 NAND 合约价下降 0%–5%，2Q27 起所有品类下降，降幅逐季扩大。",
            f"5. **供给同时在增加。** 2027 年 NAND 位元供给 {_sp(ds[m_f + 'nand_bits_growth_2027_low'], 0)} 到 "
            f"{_sp(ds[m_f + 'nand_bits_growth_2027_high'], 0)}，行业资本开支 {_sp(ds[m_f + 'nand_capex_growth_2027'])}，和降价同一年。",
            f"6. **公司的说法更早。** {ds[f + 'mgmt_price_view']}。2027 年约 {_p(ds['sndk.nbm_cover'], 0)} 的出货容量签了长期协议，价格条款没有披露；"
            f"剩余履约义务 {ds[f + 'rpo']}（十亿美元）。", ""]
    out += ["## 二、价格路径与长期协议缓冲", "",
            f"闪迪长期协议覆盖 2027 年约 {_p(ds['sndk.nbm_cover'], 0)} 的位元，传导率按 {_p(ds['sndk.nbm_pass'], 0)}（假设）。", ""]
    out += _memory_price_table(ds, "SNDK")
    out += ["", "## 三、季度利润路径（十亿美元，非 GAAP）", "",
            f"FQ1-27 用实际数，FQ2-27 用公司指引中点；之后每季收入 = 上季 × (1 + 位元 {_sp(ds['sndk.bit_qoq'], 0)}) × (1 + 有效 NAND 价格变化)，"
            "每 GB 成本持平。", ""]
    out += _quarter_table(sn, with_mix=False)
    out += ["", "## 四、2027 年每股盈利与一致预期", "",
            f"一致预期：FY27 {sn.consensus_fy27}、FY28 {sn.consensus_fy28}（拆股后），折成日历年各占一半 = {sn.consensus_cy27:.2f}。", ""]
    out += _scenario_eps_table({s: r.sndk for s, r in res.items()})
    out += ["", "## 五、检验点", "",
            f"- 下一份季报（{ds[f + 'next_report']}）：管理层若下修「价格全年温和上涨」的说法，就是在确认 TrendForce 的降价路径。",
            f"- 美光 {ds['mu.facts.earnings_date']} 财报里的 NAND 价格和存货说法，是同一周期的旁证。", ""]
    keys = {k for k in ds.used if not k.startswith(_SNDK_SKIP)} | {"mu.facts.earnings_date"}
    out += _inputs_section(ds, keys, sources, "本报告")
    return "\n".join(out)


# ---------------------------------------------------------------- 隐含股价（派生输出，单独报告）
def render_implied(nvda_ds: Dataset, mem_ds: Dataset, tickers=("NVDA", "MU", "SNDK"), today: date | None = None) -> str:
    today = today or date.today()
    out = ["# 不变倍数下的隐含股价（派生输出）", "",
           f"- 生成日期：{today}",
           f"- {implied.ASSUMPTION}",
           "- 为什么单独成报告：SEC 基本面报告和供应链经营报告都不涉及股价。这里把情景每股盈利换算成「倍数不变时的价格」，"
           "只用来检验公司展望和一致预期在什么条件下站得住，不是估值。倍数本身没有被检验，低倍数里可能有治理、周期等利润以外的因素。",
           "- 每股盈利来自 `reports/supplychain/<TICKER>.md` 的同一套演算；收盘价、一致预期的出处见 `data/supplychain/*.toml` 的 [market] 和 [consensus] 节。", ""]
    if "NVDA" in tickers:
        m = Nvidia(nvda_ds)
        mult = implied.nvda_multiple(nvda_ds)
        c = m.scenarios()[CENTER]
        d = nvda_ds
        out += ["## 一、英伟达", "",
                f"倍数 = {mult.price_date} 收盘 {mult.price:.2f} ÷ {mult.eps_label} {mult.eps:.2f} = **{mult.value:.4f}**（写 8.99 倍）。", ""]
        out += _table(["情景", "每股盈利", "隐含股价", f"比 {mult.price:.2f}"],
                      [[f"**{k}**" if k == CENTER else k, f"{e:.2f}", f"**{p:.1f}**" if k == CENTER else f"{p:.1f}", _sp(ch)]
                       for k, e, p, ch in implied.nvda_rows(m)])
        alt = d["market.close_2026_11_27"] / mult.eps
        out += ["",
                f"- 中心情景 {CENTER}：{c.eps:.2f} × {mult.value:.4f} = **{mult.implied(c.eps):.1f}** 美元，比 {mult.price:.2f} 低 {_p(-mult.change(c.eps))}。",
                f"- 11-27 收盘 {d['market.close_2026_11_27']:.2f}（半日市）对应 {alt:.4f} 倍，隐含股价同比例变化；两个倍数不混用。",
                f"- 11-25 收盘比 52 周高点 {d['market.high_52w']:.2f} 低 {_p(-(mult.price / d['market.high_52w'] - 1))}。"
                f"{d['corporate.ceo_transition']}。8.99 倍的低倍数里有治理风险，倍数不变的算法只计利润带来的那部分变化。",
                "- 2 月财报：毛利率指引守住 72%–73% 且第一季度收入指引超过上沿分界时，按上沿情景 C-cost / C 看，看空不成立。", ""]
    if "MU" in tickers or "SNDK" in tickers:
        res = mem.run_all(mem_ds)
        mults = implied.memory_multiples(mem_ds, res["base"])
        d = mem_ds
    if "MU" in tickers:
        mu, bear = res["base"].mu, res["bear"].mu
        mm = mults["MU"]
        px = mm.price
        norm = d["mu.facts.normalized_eps_report"]
        n_lo, n_hi = mu.normalized_eps(d["mu.facts.gm_fy22"], other_income=False), mu.normalized_eps(d["mu.facts.gm_fy22"])
        n30_lo, n30_hi = mu.normalized_eps(mem.NORM_GM_LOW, other_income=False), mu.normalized_eps(mem.NORM_GM_LOW)
        out += ["## 二、美光", "",
                f"- {mm.price_date} 收盘 {px:.2f}，比 10-28 收盘 {d['market.mu_close_2026_10_28']:.2f} 低 {_p(-(px / d['market.mu_close_2026_10_28'] - 1), 2)}。",
                f"- 市盈率：对 2027 日历年估算 {mu.eps_cy27:.2f} 是 {px / mu.eps_cy27:.2f} 倍；对一致预期 {mm.eps:.2f} 是 {mm.value:.4f} 倍；"
                f"悲观 {bear.eps_cy27:.2f} 时 {px / bear.eps_cy27:.2f} 倍。",
                f"- 倍数不变（{mm.value:.4f}）：估算对应 {mm.implied(mu.eps_cy27):.1f}（{_sp(mm.change(mu.eps_cy27))}），悲观对应 "
                f"{mm.implied(bear.eps_cy27):.1f}（{_sp(mm.change(bear.eps_cy27))}）。2027 年估算和一致预期只差 {_p(-mu.vs_consensus_cy27)}，"
                "现价的低倍数不是因为 2027 年利润算错了。",
                f"- 按周期平均利润：正常化每股盈利约 {norm}（复算 {n_lo:.1f}–{n_hi:.1f}）对应 {px / norm:.1f} 倍（{px / n_hi:.1f}–{px / n_lo:.1f}）；"
                f"毛利率只回到 30% 时 {px / n30_hi:.1f}–{px / n30_lo:.1f} 倍。",
                f"- 上一轮股价先于利润见底：2022-01-05 盘中高点 {d['market.mu_high_2022_01_05']:.2f}，2022-12-22 盘中低点 "
                f"{d['market.mu_low_2022_12_22']:.2f}（{_sp(d['market.mu_low_2022_12_22'] / d['market.mu_high_2022_01_05'] - 1)}）；"
                f"FY23 利润最差的时点在后面，2023 年底收盘 {d['market.mu_close_2023_12_29']:.2f} 已高于那个低点。",
                "- 03 篇的读法：现价在给 2028 年以后的利润回落定价。这是读法，不是检验过的结论。", ""]
    if "SNDK" in tickers:
        sn, bear = res["base"].sndk, res["bear"].sndk
        sm = mults["SNDK"]
        out += ["## 三、闪迪", "",
                f"- {sm.price_date} 收盘 {sm.price:.2f}（拆股后），比 2026-06-22 历史高点 {d['market.sndk_ath_2026_06_22']:.2f} 低 "
                f"{_p(-(sm.price / d['market.sndk_ath_2026_06_22'] - 1))}。",
                f"- 市盈率：对 2027 日历年估算 {sn.eps_cy27:.2f} 是 {sm.price / sn.eps_cy27:.2f} 倍；对一致预期 {sm.eps:.2f} 是 {sm.value:.4f} 倍。",
                f"- 倍数不变：估算对应 {sm.implied(sn.eps_cy27):.1f}（{_sp(sm.change(sn.eps_cy27))}），悲观 {bear.eps_cy27:.2f} 对应 "
                f"{sm.implied(bear.eps_cy27):.1f}（{_sp(sm.change(bear.eps_cy27))}）。"
                "03 核对表 V8 用取整后的 2.2910 × 24.51 写成 56.2；按未取整的倍数和每股盈利是 56.1。", ""]
    return "\n".join(out)


# ---------------------------------------------------------------- SEC 报告的附加小节
def sec_section(ticker: str) -> str | None:
    """有供应链数据的公司，在 SEC 基本面报告里附一小节指针；没有的返回 None。不含股价。"""
    tk = ticker.upper()
    if tk not in REPORTABLE:
        return None
    head = ["## 补充：行业供需与供应链约束（第 1 层的后续阶段）", "",
            "第 1 层的限制是单家公司的报表反映不了整个行业的需求。这家公司有手工核验的供应链数据，"
            f"完整的情景分析见 `reports/supplychain/{tk}.md`。下面的数字来自 `data/supplychain/`，不来自 XBRL，"
            "是情景演算，不是报表事实。", ""]
    if tk == "NVDA":
        m = Nvidia(load("nvda"))
        c = m.scenarios()[CENTER]
        sp = m.supply()
        body = [f"- 2027 年最紧的环节是 ABF 载板，全行业供需比 {_p(sp['ratios']['ABF 载板'])}；英伟达能出货计划的 {_p(sp['nvda_ship_share'])}。",
                f"- 中心情景（Rubin 每颗收入为 B300 的 {m.rubin_ratio:g} 倍、涨价 {_p(m.price_up, 0)}、成本按外部报价）：2028 财年收入 {_n(c.rev)}（十亿美元），增长 "
                f"{_p(c.growth)}；毛利率 {_p(c.gm, 2)}；每股盈利 {c.eps:.2f}，一致预期 {m.cons_eps:.2f}。",
                "- 情景输入里本来就来自公司 SEC 文件的数（季度收入、指引、承诺、担保、股数），和业绩 8-K 原文的逐条核对，"
                "以及 SEC 报表里的供应承诺、买家结构和现金流，见 `reports/semiconductor_chain.md` 第 5.7 节。"]
    else:
        res = mem.run(load("memory"))
        co = res.mu if tk == "MU" else res.sndk
        mds = load("memory")
        bits = f"{_sp(mds['market_facts.nand_bits_growth_2027_low'], 0)}–{_p(mds['market_facts.nand_bits_growth_2027_high'], 0)}"
        body = [f"- 2027 日历年每股盈利估算 {co.eps_cy27:.2f}，折成日历年的一致预期 {co.consensus_cy27:.2f}（{_sp(co.vs_consensus_cy27)}）。",
                f"- DRAM 2027 年仍供不应求；NAND 位元供给 {bits}，价格 2027 年起下降。"]
    return "\n".join(head + body + [""])


def render(ticker: str, today: date | None = None) -> str:
    """CLI 入口。AMD 的定价输入未核验，抛出 UnverifiedInputError。"""
    tk = ticker.upper()
    if tk == "NVDA":
        return render_nvda(load("nvda"), today)
    if tk == "MU":
        return render_mu(load("memory"), today)
    if tk == "SNDK":
        return render_sndk(load("memory"), today)
    if tk == "AMD":
        amd.price_mix_cost_eps(load("amd"))
    raise KeyError(f"{tk}：没有供应链数据（已有：{', '.join(DATASETS)}）")
