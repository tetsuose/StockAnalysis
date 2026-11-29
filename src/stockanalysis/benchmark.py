"""全市场基准：横截面分布、行业分位，以及用全市场数据复验时间维度的文献规律。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .universe import sic_division

MIN_REVENUE = 10e6  # 收入低于 1000 万美元的公司比率噪声太大，排除
MIN_ASSETS = 10e6
MIN_PEERS = 30
FIRST_YEAR = 2009  # XBRL 强制披露从 2009 年开始逐步覆盖

BENCH_METRICS = [
    "revenue_growth", "gross_margin", "markup", "dso", "dio", "dpo", "ccc", "ollev",
    "operating_margin", "pm", "ato", "rnoa", "roa", "roce", "flev", "interest_coverage",
    "net_debt_to_ebitda", "current_ratio", "altman_z2", "cfo_to_ni", "accruals", "fcf_margin",
    "beneish_m",
]


# ---------------- 样本 ----------------

def core_universe(panel: pd.DataFrame) -> pd.DataFrame:
    """非金融、有行业代码、收入和总资产都不低于 1000 万美元的公司-年。"""
    p = panel[
        panel["sic"].notna()
        & ~panel["sic"].between(6000, 6799)
        & (panel["revenue"] >= MIN_REVENUE)
        & (panel["total_assets"] >= MIN_ASSETS)
        & (panel["fiscal_year"] >= FIRST_YEAR)
    ].copy()
    p["sic2"] = (p["sic"] // 100).astype(int)
    p["division"] = p["sic"].map(sic_division)
    return p.sort_values(["cik", "fiscal_year"]).reset_index(drop=True)


def complete_years(p: pd.DataFrame, min_n: int = 2000) -> list[int]:
    """公司数足够的财年。最近一年往往还没报齐。"""
    n = p.groupby("fiscal_year")["cik"].nunique()
    return sorted(int(y) for y in n[n >= min_n].index)


def _lead(p: pd.DataFrame, col: str, k: int = 1) -> pd.Series:
    """同一公司 k 年后的值；中间缺年则为空。"""
    g = p.groupby("cik")
    fut = g[col].shift(-k)
    ok = g["fiscal_year"].shift(-k) == p["fiscal_year"] + k
    return fut.where(ok)


def _lag(p: pd.DataFrame, col: str, k: int = 1) -> pd.Series:
    g = p.groupby("cik")
    past = g[col].shift(k)
    ok = g["fiscal_year"].shift(k) == p["fiscal_year"] - k
    return past.where(ok)


def _winsor(s: pd.Series, q: float = 0.01) -> pd.Series:
    lo, hi = s.quantile(q), s.quantile(1 - q)
    return s.clip(lo, hi)


# ---------------- 横截面分布与分位 ----------------

def distribution(p: pd.DataFrame, year: int, metrics: list[str] = BENCH_METRICS) -> pd.DataFrame:
    y = p[p["fiscal_year"] == year]
    rows = []
    for c in metrics:
        s = y[c].replace([np.inf, -np.inf], np.nan).dropna()
        if s.empty:
            continue
        q = s.quantile([0.1, 0.25, 0.5, 0.75, 0.9])
        rows.append({"metric": c, "n": len(s), "p10": q[0.1], "p25": q[0.25],
                     "p50": q[0.5], "p75": q[0.75], "p90": q[0.9]})
    return pd.DataFrame(rows).set_index("metric")


def percentile_rank(value: float, sample: pd.Series) -> float | None:
    s = sample.replace([np.inf, -np.inf], np.nan).dropna()
    if pd.isna(value) or s.empty:
        return None
    return float(((s < value).sum() + 0.5 * (s == value).sum()) / len(s))


def peer_group(p: pd.DataFrame, sic: int | None, year: int) -> tuple[str, pd.DataFrame]:
    """同年同 SIC 两位码的公司；不足 30 家时退到 SIC 大类。"""
    y = p[p["fiscal_year"] == year]
    if sic is None:
        return "无行业代码", y.iloc[0:0]
    g2 = y[y["sic2"] == int(sic) // 100]
    if len(g2) >= MIN_PEERS:
        return f"SIC {int(sic) // 100:02d}xx", g2
    div = sic_division(sic)
    return f"{div}", y[y["division"] == div]


def benchmark_year(p: pd.DataFrame, fiscal_year: int) -> int:
    """单公司比较用哪一年的分布：同一财年公司数足够就用同一年，否则用最近一个完整年。"""
    years = complete_years(p)
    if fiscal_year in years:
        return fiscal_year
    earlier = [y for y in years if y <= fiscal_year]
    return earlier[-1] if earlier else years[-1]


# ---------------- 稳定性的横截面 ----------------

def firm_stability(p: pd.DataFrame, end_year: int, window: int = 10, min_obs: int = 5) -> pd.DataFrame:
    """每家公司在 [end_year−window+1, end_year] 区间内的稳定性统计。"""
    w = p[p["fiscal_year"].between(end_year - window + 1, end_year)]
    g = w.groupby("cik")
    out = pd.DataFrame({
        "n": g["revenue_growth"].count(),
        "revenue_growth_std": g["revenue_growth"].std(),
        "revenue_decline_share": g["revenue_growth"].apply(lambda s: (s.dropna() < 0).mean()),
        "gross_margin_std": g["gross_margin"].std(),
        "roa_std": g["roa"].std(),
    })
    out = out[out["n"] >= min_obs]
    return out.join(p.groupby("cik")[["sic"]].last())


# ---------------- 文献规律复验 ----------------

def roa_mean_reversion(p: pd.DataFrame, anchor: str = "median") -> dict:
    """Fama & French (2000) 式检验：ROA 偏离基准的部分，下一年回归多少。

    每年横截面回归 ΔROA(t+1) = a + b·(ROA(t) − 基准(t))，再对各年 b 取平均（Fama-MacBeth）。
    回归速度 = −b。
    anchor="median"：基准 = 当年全市场中位数。公司之间长期存在的差别也会被算成偏离，
                      所以回归速度偏低。
    anchor="own_past"：基准 = 公司自己 t−5 到 t−1 年的 ROA 均值（只用过去数据）。
    """
    d = p[["cik", "fiscal_year", "roa"]].copy()
    d["roa"] = d.groupby("fiscal_year")["roa"].transform(_winsor)
    d["roa_next"] = _lead(d, "roa")
    if anchor == "own_past":
        past = pd.concat([_lag(d, "roa", k) for k in range(1, 6)], axis=1)
        d["anchor"] = past.mean(axis=1).where(past.notna().all(axis=1))
    else:
        d["anchor"] = d.groupby("fiscal_year")["roa"].transform("median")
    d = d.dropna(subset=["roa", "roa_next", "anchor"])
    slopes = {}
    for y, g in d.groupby("fiscal_year"):
        if len(g) < 500:
            continue
        x = g["roa"] - g["anchor"]
        dy = g["roa_next"] - g["roa"]
        xc = x - x.mean()
        slopes[int(y)] = float((xc * (dy - dy.mean())).sum() / (xc**2).sum())
    b = pd.Series(slopes)
    return {"reversion": float(-b.mean()), "t": float(-b.mean() / (b.std() / np.sqrt(len(b)))),
            "years": f"{b.index.min()}–{b.index.max()}", "n_years": len(b),
            "n_obs": len(d), "by_year": -b}


def growth_persistence(p: pd.DataFrame, max_k: int = 5) -> pd.DataFrame:
    """Chan, Karceski & Lakonishok (2003) 式检验：连续 k 年增长率高于当年中位数的公司比例。

    如果增长率完全没有持续性，这个比例约等于 0.5^k。
    分母是 k 年都存续、都有数据的公司（和原文一样以存续为条件）。
    """
    d = p[["cik", "fiscal_year", "revenue", "operating_income"]].copy()
    d["rev_g"] = d["revenue"] / _lag(d, "revenue") - 1
    prev_oi = _lag(d, "operating_income")
    d["oi_g"] = (d["operating_income"] / prev_oi - 1).where(prev_oi > 0)
    rows = []
    for var, label in (("rev_g", "收入增长"), ("oi_g", "营业利润增长")):
        d["above"] = d.groupby("fiscal_year")[var].transform(lambda s: s > s.median()).where(d[var].notna())
        for k in range(1, max_k + 1):
            cols = [d["above"]] + [_lead(d, "above", j) for j in range(1, k)]
            m = pd.concat(cols, axis=1)
            valid = m.notna().all(axis=1)
            share = float(m[valid].astype(bool).all(axis=1).mean())
            rows.append({"变量": label, "k 年": k, "实际比例": share,
                         "无持续性时的比例": 0.5**k, "样本数": int(valid.sum())})
    return pd.DataFrame(rows)


def volatility_vs_predictability(p: pd.DataFrame, window: int = 5) -> pd.DataFrame:
    """Dichev & Tang (2009) 式检验：按过去 5 年 ROA 波动分五组，看下一年 ROA 的可预测性。"""
    d = p[["cik", "fiscal_year", "roa"]].copy()
    d["roa"] = d.groupby("fiscal_year")["roa"].transform(_winsor)
    lags = pd.concat([d["roa"]] + [_lag(d, "roa", k) for k in range(1, window)], axis=1)
    d["vol"] = lags.std(axis=1).where(lags.notna().all(axis=1))
    d["roa_next"] = _lead(d, "roa")
    d = d.dropna(subset=["vol", "roa_next"])
    d["q"] = d.groupby("fiscal_year")["vol"].transform(
        lambda s: pd.qcut(s, 5, labels=False, duplicates="drop") + 1)
    rows = []
    for q, g in d.groupby("q"):
        xc = g["roa"] - g["roa"].mean()
        slope = float((xc * (g["roa_next"] - g["roa_next"].mean())).sum() / (xc**2).sum())
        rows.append({"波动分组": int(q), "过去 5 年 ROA 波动中位数": float(g["vol"].median()),
                     "下一年 ROA 变化绝对值中位数": float((g["roa_next"] - g["roa"]).abs().median()),
                     "ROA 持续性系数": slope, "样本数": len(g)})
    return pd.DataFrame(rows)


def revenue_vs_earnings_change(p: pd.DataFrame) -> dict:
    """收入和营业利润一年变化幅度的对比（同一批公司-年）。"""
    d = p[["cik", "fiscal_year", "revenue", "operating_income"]].copy()
    prev_rev, prev_oi = _lag(d, "revenue"), _lag(d, "operating_income")
    rev = (d["revenue"] / prev_rev - 1).abs()
    oi = (d["operating_income"] / prev_oi - 1).abs().where(prev_oi > 0)
    both = rev.notna() & oi.notna()
    return {"收入变化绝对值中位数": float(rev[both].median()),
            "营业利润变化绝对值中位数": float(oi[both].median()),
            "样本数": int(both.sum())}
