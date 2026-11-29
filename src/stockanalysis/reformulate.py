"""Penman 报表重构：把资产负债表和利润表拆成经营部分和融资部分。

参考：Nissim & Penman (2001), Ratio Analysis and Equity Valuation, RAST.

恒等式（无少数股东时严格成立）：
    NOA  = 经营资产 − 经营负债 = CSE + NFO + 少数股东权益
    OI   = 净利润 + NFE
    ROCE = RNOA + FLEV × (RNOA − NBC)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# 美国联邦法定税率。用法定边际税率衡量利息的税盾，这是 Penman 的做法。
def statutory_tax_rate(fiscal_year: int) -> float:
    return 0.35 if fiscal_year < 2018 else 0.21


def _avg(s: pd.Series) -> pd.Series:
    """期初期末平均。要求上一年就是前一个财年，否则为空。"""
    prev = s.shift(1)
    consecutive = pd.Series(s.index, index=s.index).diff() == 1
    return ((s + prev) / 2).where(consecutive)


def reformulate(t: pd.DataFrame) -> pd.DataFrame:
    """输入标准化年度报表，输出重构后的科目和核心比率。"""
    out = pd.DataFrame(index=t.index)
    tax = pd.Series([statutory_tax_rate(int(y)) for y in t.index], index=t.index)

    fa = t["cash"].fillna(0) + t["st_investments"] + t["lt_investments"]
    fo = t["debt_current"] + t["debt_noncurrent"]
    out["financial_assets"] = fa
    out["financial_obligations"] = fo
    out["nfo"] = fo - fa
    out["operating_assets"] = t["total_assets"] - fa
    out["operating_liabilities"] = t["total_liabilities"] - fo
    out["noa"] = out["operating_assets"] - out["operating_liabilities"]
    out["cse"] = t["equity"]

    nfe = (t["interest_expense"].fillna(0) - t["interest_income"].fillna(0)) * (1 - tax)
    out["nfe"] = nfe
    out["oi"] = t["net_income"] + nfe

    avg_noa, avg_nfo, avg_cse = _avg(out["noa"]), _avg(out["nfo"]), _avg(out["cse"])
    out["avg_noa"] = avg_noa
    out["rnoa"] = (out["oi"] / avg_noa).where(avg_noa > 0)
    out["pm"] = out["oi"] / t["revenue"]
    out["ato"] = (t["revenue"] / avg_noa).where(avg_noa > 0)
    out["roce"] = (t["net_income"] / avg_cse).where(avg_cse > 0)
    out["flev"] = (avg_nfo / avg_cse).where(avg_cse > 0)
    # 净债务接近零时借款成本没有意义。
    meaningful_debt = avg_nfo.abs() > 0.05 * avg_noa.abs()
    out["nbc"] = (nfe / avg_nfo).where(meaningful_debt)
    out["leverage_effect"] = out["roce"] - out["rnoa"]
    out["ollev"] = (out["operating_liabilities"] / out["noa"]).where(out["noa"] > 0)
    out = out.replace([np.inf, -np.inf], np.nan)
    return out
