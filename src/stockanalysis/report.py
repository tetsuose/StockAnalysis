"""生成单家公司的 Markdown 分析报告。"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd

from . import benchmark as bm
from .metrics import LABELS, LAYERS, PERCENT, compute_metrics
from .reformulate import reformulate
from .stability import Stat, summarize
from .statements import Statements

N_YEARS = 10

STATEMENT_ROWS = {
    "利润表": [("revenue", "收入"), ("cogs", "营业成本"), ("gross_profit", "毛利"),
             ("sga", "销售管理费用"), ("rnd", "研发费用"), ("operating_income", "营业利润"),
             ("interest_expense", "利息支出"), ("income_tax", "所得税"), ("net_income", "净利润")],
    "资产负债表": [("cash", "现金"), ("receivables", "应收账款"), ("inventory", "存货"),
               ("current_assets", "流动资产"), ("ppe", "固定资产净额"), ("total_assets", "总资产"),
               ("accounts_payable", "应付账款"), ("current_liabilities", "流动负债"),
               ("debt_current", "短期债务"), ("debt_noncurrent", "长期债务"),
               ("total_liabilities", "总负债"), ("equity", "股东权益")],
    "现金流量表": [("cfo", "经营现金流"), ("capex", "资本开支"), ("da", "折旧摊销"),
               ("sbc", "股权激励"), ("dividends", "分红"), ("buybacks", "回购")],
}
REFORM_ROWS = [("financial_assets", "金融资产 FA"), ("financial_obligations", "金融负债 FO"),
               ("nfo", "净金融负债 NFO"), ("operating_assets", "经营资产"),
               ("operating_liabilities", "经营负债"), ("noa", "净经营资产 NOA"),
               ("oi", "税后经营利润 OI"), ("nfe", "税后净利息支出 NFE")]


def _fmt(v: float | None, kind: str) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if kind == "pct":
        return f"{v * 100:.1f}%"
    if kind == "bn":
        return f"{v / 1e9:,.1f}"
    if kind == "n":
        return f"{v:.0f}"
    return f"{v:.2f}"


def _table(df: pd.DataFrame, rows: list[tuple[str, str]], kind_of) -> str:
    years = [int(y) for y in df.index]
    head = "| 指标 | " + " | ".join(str(y) for y in years) + " |"
    sep = "|---|" + "---:|" * len(years)
    lines = [head, sep]
    for col, label in rows:
        if col not in df:
            continue
        vals = " | ".join(_fmt(df.at[y, col], kind_of(col)) for y in df.index)
        lines.append(f"| {label} | {vals} |")
    return "\n".join(lines)


def _flags(st: Statements, m: pd.DataFrame, sic: int | None) -> list[str]:
    flags = []
    if sic is not None and 6000 <= sic <= 6799:
        flags.append(f"SIC {sic} 属于金融业。经营和融资分不开，本框架的重构结果不可靠。")
    last = m.dropna(subset=["revenue"]).tail(1)
    if len(last):
        y = last.index[0]
        if pd.isna(m.at[y, "rnoa"]):
            flags.append(f"{y} 年 RNOA 为空：平均净经营资产 ≤ 0 或缺少数据。")
        noa = reformulate(st.table)["avg_noa"].get(y)
        if pd.notna(noa) and abs(noa) < 0.1 * m.at[y, "revenue"]:
            flags.append(f"{y} 年平均净经营资产只有收入的 {noa / m.at[y, 'revenue']:.1%}。"
                         "经营几乎不占用净资产（经营负债很大），RNOA 和 ATO 会非常大，不适合和别的公司直接比。")
        z = m.at[y, "altman_z2"]
        if pd.notna(z) and z < 1.1:
            flags.append(f"{y} 年 Altman Z'' = {z:.2f}，处在困境区（< 1.1）。")
        bm = m.at[y, "beneish_m"]
        if pd.notna(bm) and bm > -1.78:
            flags.append(f"{y} 年 Beneish M-score = {bm:.2f}，高于 −1.78 的警戒线。这是筛查信号，有误报。")
    if len(last) and "AccruedLiabilities" in st.provenance.get("accounts_payable", {}).get(int(last.index[0]), ""):
        flags.append("应付账款只有「应付账款 + 应计负债」的合并数，DPO 和现金转换周期会被高估。")
    for item in ("revenue", "operating_income", "net_income", "total_assets", "cfo"):
        if st.table[item].tail(N_YEARS).isna().any():
            flags.append(f"近 {N_YEARS} 年有年份缺少「{item}」。")
    return flags


def render(st: Statements, sic: int | None = None, sic_desc: str = "",
           panel: pd.DataFrame | None = None, notes: list[str] = (),
           extra_sections: list[str] | None = None) -> str:
    """notes：放进「需要注意」的数据说明；extra_sections：附加在「数据来源」之前的 Markdown 小节（例如供应链指针）。默认都不加，报告不变。"""
    t = st.table
    m = compute_metrics(t)
    r = reformulate(t)
    recent = t.dropna(subset=["revenue"]).tail(N_YEARS).index
    tr, mr, rr = t.loc[recent], m.loc[recent], r.loc[recent]

    out = [f"# {st.entity} 基本面分析", ""]
    out.append(f"- CIK：{st.cik}")
    if sic:
        out.append(f"- 行业：SIC {sic} {sic_desc}")
    out.append(f"- 财年范围：{int(recent[0])}–{int(recent[-1])}"
               f"（最近财年截止 {st.fiscal_year_end[int(recent[-1])]}）")
    form = "10-K" if "10-K" in st.basis.forms else "20-F"
    out.append(f"- 生成日期：{date.today()}；数据来源：SEC EDGAR XBRL {form}")
    out.append("- 本报告只分析公司经营与财务，不涉及股价，不构成投资建议。")
    out.append("")

    flags = list(notes) + _flags(st, m, sic)
    out += ["## 需要注意", ""]
    out += [f"- {f}" for f in flags] if flags else ["- 没有触发预警。"]
    out.append("")

    unit = "十亿美元" if st.currency == "USD" else f"十亿 {st.currency}"
    if st.currency != "USD":
        out += [f"金额单位是公司报告货币 {st.currency}（{st.basis.taxonomy}，{form}），"
                "比率不受货币影响。全市场比较只用美元 10-K 公司，所以对这家公司仅供参考。", ""]
    out += [f"## 一、标准化三张表（{unit}）", ""]
    for title, rows in STATEMENT_ROWS.items():
        out += [f"### {title}", "", _table(tr, rows, lambda c: "bn"), ""]

    out += [f"## 二、报表重构：经营与融资分开（{unit}）", "",
            "金融资产 = 现金 + 短期投资 + 长期有价证券；金融负债 = 短期债务 + 长期债务。"
            "NOA = 经营资产 − 经营负债。OI = 净利润 + 税后净利息支出。", "",
            _table(rr, REFORM_ROWS, lambda c: "bn"), ""]

    out += ["## 三、分层指标", ""]
    for layer, cols in LAYERS.items():
        rows = [(c, LABELS[c]) for c in cols]
        kind = lambda c: "bn" if c == "revenue" else ("pct" if c in PERCENT else "x")
        out += [f"### {layer}", "", _table(mr, rows, kind), ""]
    out += ["说明：ROCE = RNOA + 杠杆贡献。杠杆贡献 = FLEV × (RNOA − NBC)，"
            "有少数股东时会有小的差额。NBC 在净债务接近零时不计算。", ""]

    out += ["## 四、时间维度：稳定性、持续性、可预测性", "",
            "| 指标 | 数值 | 说明 |", "|---|---:|---|"]
    for s in summarize(m):
        out.append(f"| {s.name} | {_fmt(s.value, s.unit)} | {s.note} |")
    out += ["", "样本外预测：每年只用当年及以前的数据预测下一年，再和实际值比较。"
            "单家公司年份少，这些数字只能说明这家公司过去有多好预测，不保证未来。", ""]

    if panel is not None:
        out += _comparison_section(st, m, sic, panel)

    out += list(extra_sections or [])

    out += ["## 数据来源（XBRL 标签）", "", "| 科目 | 使用的标签 |", "|---|---|"]
    for item in t.columns:
        tags = st.tags_used(item)
        if tags:
            out.append(f"| {item} | {'<br>'.join(tags)} |")
    out.append("")
    return "\n".join(out)


# ---------------- 和全市场、同行业比较 ----------------

def _kind(c: str) -> str:
    return "pct" if c in PERCENT else "x"


def _pr(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:.0f}"


STABILITY_LABELS = {
    "revenue_growth_std": ("收入增长率标准差", "pct"),
    "revenue_decline_share": ("收入下滑年份占比", "pct"),
    "gross_margin_std": ("毛利率标准差", "pct"),
    "roa_std": ("ROA 标准差", "pct"),
}


def _comparison_section(st: Statements, m: pd.DataFrame, sic: int | None,
                        panel: pd.DataFrame) -> list[str]:
    core = bm.core_universe(panel)
    last = m.dropna(subset=["revenue"]).index[-1]
    by = bm.benchmark_year(core, int(last))
    mkt = core[core["fiscal_year"] == by]
    peer_label, peers = bm.peer_group(core, sic, by)

    out = ["## 六、和全市场、同行业比较", "",
           f"公司取 {int(last)} 财年；比较对象取 {by} 财年。全市场 = 非金融、收入和总资产都不低于"
           f" 1000 万美元的美股公司，共 {len(mkt)} 家；同行 = {peer_label}，共 {len(peers)} 家。"
           "分位 = 比这家公司低的公司所占百分比（0–100）。", "",
           "| 指标 | 公司 | 全市场中位数 | 全市场分位 | 同行中位数 | 同行分位 |",
           "|---|---:|---:|---:|---:|---:|"]
    for c in bm.BENCH_METRICS:
        v = m.at[last, c] if c in m else None
        k = _kind(c)
        out.append(f"| {LABELS[c]} | {_fmt(v, k)} | {_fmt(mkt[c].median(), k)} | "
                   f"{_pr(bm.percentile_rank(v, mkt[c]))} | "
                   f"{_fmt(peers[c].median() if len(peers) else None, k)} | "
                   f"{_pr(bm.percentile_rank(v, peers[c]) if len(peers) else None)} |")

    mini = m[["revenue_growth", "gross_margin", "roa"]].copy()
    mini["cik"], mini["sic"] = st.cik, sic
    mini = mini.reset_index().rename(columns={"index": "fiscal_year"})
    own = bm.firm_stability(mini, int(last))
    all_stab = bm.firm_stability(core, by)
    peer_stab = all_stab[all_stab["sic"].isin(peers["sic"].unique())] if len(peers) else all_stab.iloc[0:0]
    out += ["", f"### 稳定性比较（近 10 个财年，至少 5 年数据；全市场 {len(all_stab)} 家）", "",
            "| 指标 | 公司 | 全市场中位数 | 全市场分位 | 同行中位数 | 同行分位 |",
            "|---|---:|---:|---:|---:|---:|"]
    for c, (label, k) in STABILITY_LABELS.items():
        v = own[c].iloc[0] if len(own) else None
        out.append(f"| {label} | {_fmt(v, k)} | {_fmt(all_stab[c].median(), k)} | "
                   f"{_pr(bm.percentile_rank(v, all_stab[c]))} | "
                   f"{_fmt(peer_stab[c].median() if len(peer_stab) else None, k)} | "
                   f"{_pr(bm.percentile_rank(v, peer_stab[c]) if len(peer_stab) else None)} |")
    out += ["", "稳定性指标的分位越低，表示越稳定。", ""]
    return out


# ---------------- 全市场基准报告 ----------------

FF2000_REVERSION = 0.38


def render_market(panel: pd.DataFrame) -> str:
    core = bm.core_universe(panel)
    years = bm.complete_years(core)
    latest = years[-1]
    out = ["# 美股全市场基本面基准", "",
           f"- 生成日期：{date.today()}；数据来源：SEC EDGAR XBRL 批量包（含已退市公司）",
           f"- 面板总量：{panel['cik'].nunique()} 家公司，{len(panel)} 个公司-年",
           f"- 基准样本：非金融（SIC 不在 6000–6799）、收入和总资产都 ≥ 1000 万美元、财年 ≥ {bm.FIRST_YEAR}",
           f"- 完整财年（公司数 ≥ 2000）：{years[0]}–{latest}", ""]

    n = core.groupby("fiscal_year")["cik"].nunique()
    out += ["## 一、每年样本公司数", "",
            "| 财年 | " + " | ".join(str(int(y)) for y in n.index) + " |",
            "|---|" + "---:|" * len(n),
            "| 公司数 | " + " | ".join(str(int(v)) for v in n.values) + " |", ""]

    d = bm.distribution(core, latest)
    out += [f"## 二、{latest} 财年横截面分布", "",
            "| 指标 | 公司数 | 10% | 25% | 中位数 | 75% | 90% |", "|---|---:|---:|---:|---:|---:|---:|"]
    for c, row in d.iterrows():
        k = _kind(c)
        out.append(f"| {LABELS[c]} | {int(row.n)} | " +
                   " | ".join(_fmt(row[q], k) for q in ("p10", "p25", "p50", "p75", "p90")) + " |")
    out.append("")

    key = ["gross_margin", "operating_margin", "rnoa", "roa", "ato", "flev", "revenue_growth"]
    y = core[core["fiscal_year"] == latest]
    g = y.groupby("division")
    out += [f"## 三、{latest} 财年各行业大类中位数", "",
            "| 行业大类 | 公司数 | " + " | ".join(LABELS[c] for c in key) + " |",
            "|---|---:|" + "---:|" * len(key)]
    for div, grp in g:
        out.append(f"| {div} | {len(grp)} | " +
                   " | ".join(_fmt(grp[c].median(), _kind(c)) for c in key) + " |")
    out.append("")

    out += ["## 四、时间维度：用全市场数据复验文献规律", ""]
    r1 = bm.roa_mean_reversion(core, "median")
    r2 = bm.roa_mean_reversion(core, "own_past")
    out += ["### 4.1 盈利能力向均值回归（对照 Fama & French 2000）", "",
            "每年做横截面回归：下一年 ROA 的变化 = a + b × (今年 ROA − 基准)，"
            "再对各年的 b 取平均。回归速度 = −b。ROA 在每年 1% 和 99% 处截尾。", "",
            "Fama & French (2000) 的基准是用市值等变量拟合的预期盈利能力，这里不用股价，"
            "所以换成两种只用财报的基准：", "",
            "| 基准 | 每年回归比例 | t 值 | 年份 | 观测数 |", "|---|---:|---:|---|---:|",
            f"| 当年全市场中位数 | {r1['reversion']:.2f} | {r1['t']:.1f} | {r1['years']} | {r1['n_obs']} |",
            f"| 公司自己过去 5 年均值 | {r2['reversion']:.2f} | {r2['t']:.1f} | {r2['years']} | {r2['n_obs']} |",
            f"| 文献（Fama & French 2000, 1964–1996） | 约 {FF2000_REVERSION:.2f} | | | |", "",
            "用全市场中位数做基准时，公司之间长期存在的差别也被算成偏离，回归速度会偏低。", ""]

    gp = bm.growth_persistence(core)
    out += ["### 4.2 增长率的持续性（对照 Chan, Karceski & Lakonishok 2003）", "",
            "连续 k 年增长率都高于当年中位数的公司比例。如果增长完全没有持续性，比例约为 0.5^k。", "",
            "| 变量 | k 年 | 实际比例 | 无持续性时 | 实际 ÷ 无持续性 | 样本数 |",
            "|---|---:|---:|---:|---:|---:|"]
    for _, row in gp.iterrows():
        out.append(f"| {row['变量']} | {row['k 年']} | {row['实际比例'] * 100:.1f}% | "
                   f"{row['无持续性时的比例'] * 100:.1f}% | "
                   f"{row['实际比例'] / row['无持续性时的比例']:.2f} | {row['样本数']} |")
    out.append("")

    out += ["结果和文献不完全一致：本样本里收入和利润增长的持续性都明显高于随机水平，"
            "比 Chan, Karceski & Lakonishok (2003) 报告的更强。可能的原因（未逐一检验）：",
            "",
            "- 样本期不同（2010–2025 对 1951–1998），近十几年里持续高增长的科技公司更多；",
            "- 本样本包含收入 1000 万美元以上的小公司，处于放量期的年轻公司增长会连续几年偏高；",
            "- 收入增长包含并购带来的增长，并购活跃的公司会连续几年增长偏高；",
            "- 以连续存续为条件，增长差、被收购或退市的公司自然退出样本。",
            "",
            "可以确认的是：比例随 k 增加衰减得很快，5 年都高于中位数的公司只有 7%–9%。"
            "过去几年增长快，不能可靠地推出未来几年也快。", ""]

    vp = bm.volatility_vs_predictability(core)
    out += ["### 4.3 历史波动与可预测性（对照 Dichev & Tang 2009）", "",
            "按过去 5 年 ROA 的标准差每年分成五组（1 = 最稳定，5 = 最不稳定）。", "",
            "| 波动分组 | 过去 5 年 ROA 波动中位数 | 下一年 ROA 变化绝对值中位数 | ROA 持续性系数 | 样本数 |",
            "|---:|---:|---:|---:|---:|"]
    for _, row in vp.iterrows():
        out.append(f"| {int(row['波动分组'])} | {row['过去 5 年 ROA 波动中位数'] * 100:.1f}% | "
                   f"{row['下一年 ROA 变化绝对值中位数'] * 100:.2f}% | {row['ROA 持续性系数']:.2f} | "
                   f"{int(row['样本数'])} |")
    out.append("")

    rv = bm.revenue_vs_earnings_change(core)
    out += ["### 4.4 收入和利润，哪个更稳", "",
            "同一批公司-年（上一年营业利润为正），一年变化幅度的中位数：", "",
            "| 收入变化绝对值中位数 | 营业利润变化绝对值中位数 | 样本数 |", "|---:|---:|---:|",
            f"| {rv['收入变化绝对值中位数'] * 100:.1f}% | {rv['营业利润变化绝对值中位数'] * 100:.1f}% | "
            f"{rv['样本数']} |", ""]

    out += ["## 五、限制", "",
            "- XBRL 从 2009 年开始逐步覆盖，早期年份小公司缺失较多。",
            "- 指标口径和单公司报告完全一致，所以继承同样的限制：标签映射可能漏掉部分公司的科目，"
            "带金融子公司的工业企业杠杆偏大。",
            "- 4.1–4.3 的检验只到 ROA 层面，没有像原文那样控制更多变量，只用来核对方向和大致幅度。",
            ""]
    return "\n".join(out)


# ---------------- 净利润样本外预测报告 ----------------

FIVE = {320193: "AAPL", 21344: "KO", 104169: "WMT", 789019: "MSFT", 18230: "CAT"}
SIZE_GROUPS = [("全部公司", 0), ("总资产 ≥ 10 亿美元", 1e9), ("总资产 ≥ 100 亿美元", 1e10)]


def _timing_section(variants: dict[str, pd.DataFrame], models: list[str]) -> list[str]:
    from . import forecast as fc

    show = [m for m in ("M0", "M3", "M7", "M8") if m in models]
    out = ["## 五、检验：预测时点和数据口径", "",
           "旧做法只按财年筛选训练样本。各公司财年截止月份不同，会用到预测日还没公布的数："
           "例如微软 2025-07-30 交 2025 财年年报时，训练集里已经有苹果 2025 财年（2025-10-30 才公布）的净利润；"
           "同行收入增长也包括还没交年报的同行。另一个来源是重述：面板默认取最晚提交的口径，"
           "预测时实际能看到的是第一次披露的数。下面三种做法用同一批公司-年比较。", ""]
    for label, lo in SIZE_GROUPS:
        cmp = fc.compare_variants(variants, show, lo)
        if cmp.empty:
            continue
        n = int(cmp["样本数"].iloc[0])
        out += [f"### {label}（{n} 个公司-年）", "",
                "| 做法 | 模型 | 平均绝对误差 | 中位绝对误差 | 相对随机游走的平均误差变化 | t 值 | 比随机游走更准的比例 |",
                "|---|---|---:|---:|---:|---:|---:|"]
        for _, r in cmp.iterrows():
            t = "—" if pd.isna(r["t 值（按年）"]) else f"{r['t 值（按年）']:.1f}"
            win = "—" if r["模型"] == "M0" else f"{r['比随机游走更准的比例'] * 100:.0f}%"
            out.append(f"| {r['做法']} | {r['模型']} | {r['平均绝对误差'] * 100:.2f}% | {r['中位绝对误差'] * 100:.2f}% | "
                       f"{r['相对随机游走的误差变化'] * 100:+.2f} 个百分点 | {t} | {win} |")
        out.append("")
    out += ["首次披露口径的\"实际值\"是第一次公布的下一年净利润，和另外两种做法的实际值不完全相同，"
            "所以跨做法主要比较\"相对随机游走的平均误差变化\"。", ""]
    return out


def render_forecast(res: pd.DataFrame, companies: dict[int, str] = FIVE,
                    variants: dict[str, pd.DataFrame] | None = None) -> str:
    from . import forecast as fc

    models = list(fc.MODELS)
    out = ["# 过去的财报和行业供需，能预测下一年的净利润吗？", "",
           f"- 生成日期：{date.today()}；数据：SEC EDGAR XBRL（全市场面板，含已退市公司）",
           "- 不用股价。本报告是研究资料，不构成投资建议。", "",
           "## 一、方法", "",
           "- 在第 t 年年报公布后预测 t+1 年净利润。所有变量除以 t 年末总资产，误差也以总资产的百分比计。",
           f"- 回归模型在全市场（非金融、收入和总资产 ≥ 1000 万美元）用过去最多 {fc.TRAIN_YEARS} 年的数据估计。",
           "- 只用预测时已经公布的数据：预测日 = 这家公司第 t 年年报的提交日；训练样本只用答案（下一年净利润）"
           "在预测日所在月份之前已经提交年报的公司-年；同行收入增长只用预测日之前（含当天）已经交年报的同行。"
           "所以同一年里，不同月份交年报的公司用的是不同的训练集。"
           + ("" if res.attrs.get("timing") == "disclosure" else "（本次运行没有按披露日期截断，见第五节。）"),
           "- 不在单家公司上拟合：单家公司只有十几年数据，拟合十几个系数会严重过拟合。",
           f"- 预测起点 {int(res['origin'].min())}–{int(res['origin'].max())}，"
           f"即预测 {int(res['origin'].min()) + 1}–{int(res['origin'].max()) + 1} 年。", "",
           "| 模型 | 包含的信息 |", "|---|---|"]
    for m, (desc, cols) in fc.MODELS.items():
        out.append(f"| {m} | {desc}" + (f"（变量：{', '.join(cols)}）" if cols else "") + " |")
    out += ["", "变量：e = 净利润/总资产；neg = 亏损哑变量；b = 股东权益/总资产；acc = 应计/总资产；"
            "div、dd = 分红及是否分红；e_l1、e_l2 = 前一、二年净利润/当年总资产；rev_g = 公司收入增长；"
            "ind_g = 同 SIC 两位码其他公司合计收入增长；d_ato、d_gm = 资产周转率和毛利率的变化。", ""]

    # 5 家公司
    f = res[res["cik"].isin(companies)].copy()
    f["tk"] = f["cik"].map(companies)
    out += ["## 二、5 家公司的逐年结果（十亿美元）", ""]
    show = ["M0", "M3", "M7", "M8"]
    for cik, tk in companies.items():
        g = f[f["cik"] == cik].sort_values("origin")
        if g.empty:
            continue
        out += [f"### {tk}", "", "| 预测年 | 实际净利润 | " +
                " | ".join(f"{m} 预测" for m in show) + " | " +
                " | ".join(f"{m} 误差" for m in show) + " |",
                "|---:|---:|" + "---:|" * (2 * len(show))]
        for _, r in g.iterrows():
            actual = r["ni_next"]
            preds = [r[m] * r["ta"] for m in show]
            errs = [abs(p - actual) / abs(actual) if actual else np.nan for p in preds]
            out.append(f"| {int(r['origin']) + 1} | {actual / 1e9:.1f} | " +
                       " | ".join(f"{p / 1e9:.1f}" for p in preds) + " | " +
                       " | ".join(f"{e * 100:.0f}%" for e in errs) + " |")
        out.append("")
    out += ["误差 = |预测 − 实际| ÷ |实际净利润|。", "",
            "### 5 家公司汇总", ""]
    head = "| 模型 | " + " | ".join(companies.values()) + " | 5 家合计 |"
    sep = "|---|" + "---:|" * (len(companies) + 1)
    ape_rows, ae_rows, win_rows = [], [], []
    base_ae = (f["M0"] - f["y"]).abs()
    for m in models:
        ape = (f[m] * f["ta"] - f["ni_next"]).abs() / f["ni_next"].abs()
        ae = (f[m] - f["y"]).abs()
        win = (ae < base_ae).astype(float)
        for rows, ser, agg, fmt in ((ape_rows, ape, "median", "{:.1f}%"), (ae_rows, ae, "mean", "{:.2f}%"),
                                    (win_rows, win, "mean", "{:.0f}%")):
            by = ser.groupby(f["tk"]).agg(agg)
            total = getattr(ser, agg)()
            rows.append(f"| {m} | " + " | ".join(fmt.format(by.get(tk, np.nan) * 100) for tk in companies.values())
                        + " | " + fmt.format(total * 100) + " |")
    out += ["相对实际净利润的**中位**绝对百分比误差（净利润接近 0 的年份百分比误差会极大，所以用中位数）：", "",
            head, sep] + ape_rows + ["", "占 t 年总资产的平均绝对误差：", "", head, sep] + ae_rows
    out += ["", "比随机游走（M0）更准的年份比例：", "", head, sep] + win_rows[1:] + [""]

    # 全市场
    out += ["## 三、全市场结果", "",
            "5 家公司、每家约 11–12 年，样本太少，不能下结论。下面是全部公司的样本外结果。"
            "各模型用同一批公司-年比较。", ""]
    for label, lo in SIZE_GROUPS:
        s = fc.error_summary(res[res["ta"] >= lo], models)
        out += [f"### {label}（{int(s['样本数'].iloc[0])} 个公司-年）", "",
                "| 模型 | 平均绝对误差 | 中位绝对误差 | 比随机游走更准的比例 | 相对随机游走的平均误差变化 | t 值 |",
                "|---|---:|---:|---:|---:|---:|"]
        for _, r in s.iterrows():
            t = "—" if pd.isna(r["t 值（按年）"]) else f"{r['t 值（按年）']:.1f}"
            win = "—" if r["模型"] == "M0" else f"{r['比随机游走更准的比例'] * 100:.0f}%"
            out.append(f"| {r['模型']} | {r['平均绝对误差'] * 100:.2f}% | {r['中位绝对误差'] * 100:.2f}% | "
                       f"{win} | {r['相对随机游走的误差变化'] * 100:+.2f} 个百分点 | {t} |")
        out.append("")
    out += ["误差以 t 年总资产的百分比计。t 值：先求每年的平均误差差值，再对年份做 t 检验"
            "（同一年的公司受同样的宏观冲击，不能当成独立样本）。负值表示比随机游走更准。"
            "全部公司组的平均误差对单位标错的数据很敏感。两种口径都有单位错误：最晚口径里少数放大型错误"
            "（例如 CIK 1036044 2021 财年净利润首次披露 1.62e6，后来的提交写成 1.62e12）会把全部公司组的平均误差拉到几百个百分点；"
            "首次披露口径里的错误多是缩小 1000 倍，对平均误差影响小。面板现在会识别这类错误："
            "同一期末第一次和最晚提交正好差 10 的整数次幂（≥100 倍）时，取和前后两年数量级一致的那次提交。"
            "全部公司组里小公司多、误差分布偏斜，仍应同时看中位数。", ""]

    if variants:
        out += _timing_section(variants, models)

    coefs = res.attrs.get("coefs", {})
    origin = max(int(k.split(":")[0]) for k in coefs) if coefs else None
    if origin:
        names = [m for m in ("M5", "M7", "M8") if f"{origin}:{m}" in coefs]
        allv = list(dict.fromkeys(v for m in names for v in coefs[f"{origin}:{m}"]))
        out += [f"## 四、回归系数（预测起点 {origin}，用 {origin - fc.TRAIN_YEARS} 年以来、"
                "提交年报最集中的那个月之前已经公布答案的数据估计）", "",
                "| 变量 | " + " | ".join(names) + " |", "|---|" + "---:|" * len(names)]
        for v in allv:
            out.append(f"| {v} | " + " | ".join(
                f"{coefs[f'{origin}:{m}'][v]:.3f}" if v in coefs[f"{origin}:{m}"] else "" for m in names) + " |")
        out += ["", "M7、M8 的因变量是（明年 − 今年）÷ 总资产，所以系数表示对\"变化\"的影响。"
                "dev5 的系数约等于 −（每年向自身均值回归的比例）。", ""]
    return "\n".join(out)
