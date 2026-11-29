"""按分析层次计算年度指标。每个指标的定义和文献依据见
docs/research/fundamental-analysis-framework.md。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .reformulate import _avg, reformulate

LAYERS: dict[str, list[str]] = {
    "1 需求与收入": ["revenue", "revenue_growth"],
    "2 议价能力": ["gross_margin", "markup", "dso", "dio", "dpo", "ccc", "ollev"],
    "3 经营效率与盈利": ["operating_margin", "sga_ratio", "rnd_ratio", "pm", "ato", "rnoa", "roa"],
    "4 资产负债与杠杆": ["roce", "flev", "nbc", "leverage_effect", "interest_coverage",
                       "net_debt_to_ebitda", "current_ratio", "altman_z2"],
    "5 盈利质量": ["cfo_to_ni", "accruals", "fcf_margin", "sbc_ratio", "beneish_m"],
}

PERCENT = {"revenue_growth", "gross_margin", "operating_margin", "sga_ratio", "rnd_ratio", "pm",
           "rnoa", "roa", "roce", "nbc", "leverage_effect", "accruals", "fcf_margin", "sbc_ratio"}

LABELS = {
    "revenue": "收入（十亿美元）",
    "revenue_growth": "收入增长率",
    "gross_margin": "毛利率",
    "markup": "加成率 收入/营业成本",
    "dso": "应收账款天数 DSO",
    "dio": "存货天数 DIO",
    "dpo": "应付账款天数 DPO",
    "ccc": "现金转换周期",
    "ollev": "经营负债杠杆 OLLEV",
    "operating_margin": "营业利润率",
    "sga_ratio": "销售管理费用率",
    "rnd_ratio": "研发费用率",
    "pm": "税后经营利润率 PM",
    "ato": "经营资产周转率 ATO",
    "rnoa": "经营资产回报率 RNOA",
    "roa": "总资产回报率 ROA",
    "roce": "股东权益回报率 ROCE",
    "flev": "财务杠杆 FLEV",
    "nbc": "净借款成本 NBC",
    "leverage_effect": "杠杆贡献 ROCE−RNOA",
    "interest_coverage": "利息覆盖倍数",
    "net_debt_to_ebitda": "净债务/EBITDA",
    "current_ratio": "流动比率",
    "altman_z2": "Altman Z''",
    "cfo_to_ni": "经营现金流/净利润",
    "accruals": "应计比率",
    "fcf_margin": "自由现金流率",
    "sbc_ratio": "股权激励/收入",
    "beneish_m": "Beneish M-score",
}


def _div(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a / b).where(b != 0).replace([np.inf, -np.inf], np.nan)


def beneish_m(t: pd.DataFrame) -> pd.Series:
    """Beneish (1999) 八变量 M-score。缺销售管理费用时 SGAI 取 1（中性值）。"""
    p = t.shift(1)
    consecutive = pd.Series(t.index, index=t.index).diff() == 1
    sales, ps = t["revenue"], p["revenue"]
    dsri = _div(t["receivables"] / sales, p["receivables"] / ps)
    gmi = _div(p["gross_profit"] / ps, t["gross_profit"] / sales)
    aqi = _div(1 - (t["current_assets"] + t["ppe"]) / t["total_assets"],
               1 - (p["current_assets"] + p["ppe"]) / p["total_assets"])
    sgi = _div(sales, ps)
    depi = _div(p["da"] / (p["da"] + p["ppe"]), t["da"] / (t["da"] + t["ppe"]))
    sgai = _div(t["sga"] / sales, p["sga"] / ps).fillna(1.0)
    lev_t = (t["current_liabilities"] + t["debt_noncurrent"]) / t["total_assets"]
    lev_p = (p["current_liabilities"] + p["debt_noncurrent"]) / p["total_assets"]
    lvgi = _div(lev_t, lev_p)
    tata = _div(t["net_income"] - t["cfo"], t["total_assets"])
    m = (-4.84 + 0.920 * dsri + 0.528 * gmi + 0.404 * aqi + 0.892 * sgi + 0.115 * depi
         - 0.172 * sgai + 4.679 * tata - 0.327 * lvgi)
    return m.where(consecutive)


def altman_z2(t: pd.DataFrame) -> pd.Series:
    """Altman Z''：只用账面数，适用于非制造业和不看股价的场景。"""
    ta = t["total_assets"]
    x1 = (t["current_assets"] - t["current_liabilities"]) / ta
    x2 = t["retained_earnings"] / ta
    x3 = t["operating_income"] / ta
    x4 = _div(t["equity"] + t["minority_interest"], t["total_liabilities"])
    return 6.56 * x1 + 3.26 * x2 + 6.72 * x3 + 1.05 * x4


def compute_metrics(t: pd.DataFrame) -> pd.DataFrame:
    r = reformulate(t)
    m = pd.DataFrame(index=t.index)
    rev, cogs = t["revenue"], t["cogs"]
    consecutive = pd.Series(t.index, index=t.index).diff() == 1

    # 1 需求与收入
    m["revenue"] = rev
    m["revenue_growth"] = (rev / rev.shift(1) - 1).where(consecutive)

    # 2 议价能力
    m["gross_margin"] = _div(t["gross_profit"], rev)
    m["markup"] = _div(rev, cogs)
    m["dso"] = _div(t["receivables"], rev) * 365
    m["dio"] = _div(t["inventory"], cogs) * 365
    m["dpo"] = _div(t["accounts_payable"], cogs) * 365
    m["ccc"] = m["dso"] + m["dio"].fillna(0) - m["dpo"]
    m["ollev"] = r["ollev"]

    # 3 经营效率与盈利
    m["operating_margin"] = _div(t["operating_income"], rev)
    m["sga_ratio"] = _div(t["sga"], rev)
    m["rnd_ratio"] = _div(t["rnd"], rev)
    m["pm"] = r["pm"]
    m["ato"] = r["ato"]
    m["rnoa"] = r["rnoa"]
    m["roa"] = _div(t["net_income"], _avg(t["total_assets"]))

    # 4 资产负债与杠杆
    for c in ("roce", "flev", "nbc", "leverage_effect"):
        m[c] = r[c]
    m["interest_coverage"] = _div(t["operating_income"], t["interest_expense"])
    m["net_debt_to_ebitda"] = _div(r["nfo"], t["operating_income"] + t["da"])
    m["current_ratio"] = _div(t["current_assets"], t["current_liabilities"])
    m["altman_z2"] = altman_z2(t)

    # 5 盈利质量
    m["cfo_to_ni"] = _div(t["cfo"], t["net_income"]).where(t["net_income"] > 0)
    m["accruals"] = _div(t["net_income"] - t["cfo"], _avg(t["total_assets"]))
    m["fcf_margin"] = _div(t["cfo"] - t["capex"].fillna(0), rev)
    m["sbc_ratio"] = _div(t["sbc"], rev)
    m["beneish_m"] = beneish_m(t)
    return m.replace([np.inf, -np.inf], np.nan)
