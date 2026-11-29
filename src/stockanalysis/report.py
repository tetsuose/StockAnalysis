"""生成单家公司的 Markdown 分析报告。"""

from __future__ import annotations

import math
from datetime import date

import pandas as pd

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
    for item in ("revenue", "operating_income", "net_income", "total_assets", "cfo"):
        if st.table[item].tail(N_YEARS).isna().any():
            flags.append(f"近 {N_YEARS} 年有年份缺少「{item}」。")
    return flags


def render(st: Statements, sic: int | None = None, sic_desc: str = "") -> str:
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

    out += ["## 五、数据来源（XBRL 标签）", "", "| 科目 | 使用的标签 |", "|---|---|"]
    for item in t.columns:
        tags = st.tags_used(item)
        if tags:
            out.append(f"| {item} | {'<br>'.join(tags)} |")
    out.append("")
    return "\n".join(out)
