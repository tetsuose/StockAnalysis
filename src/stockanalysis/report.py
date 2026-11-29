"""生成单家公司的 Markdown 分析报告。"""

from __future__ import annotations

import math
from datetime import date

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
           panel: pd.DataFrame | None = None) -> str:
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
    out.append(f"- 生成日期：{date.today()}；数据来源：SEC EDGAR XBRL 10-K")
    out.append("- 本报告只分析公司经营与财务，不涉及股价，不构成投资建议。")
    out.append("")

    flags = _flags(st, m, sic)
    out += ["## 需要注意", ""]
    out += [f"- {f}" for f in flags] if flags else ["- 没有触发预警。"]
    out.append("")

    out += ["## 一、标准化三张表（十亿美元）", ""]
    for title, rows in STATEMENT_ROWS.items():
        out += [f"### {title}", "", _table(tr, rows, lambda c: "bn"), ""]

    out += ["## 二、报表重构：经营与融资分开（十亿美元）", "",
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
