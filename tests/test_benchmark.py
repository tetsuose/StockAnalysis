import numpy as np
import pandas as pd
import pytest

from stockanalysis import benchmark as bm


def synthetic_panel(n_firms=1500, years=range(2009, 2025), rho=0.6, seed=0) -> pd.DataFrame:
    """ROA 按 AR(1) 生成：偏离均值的部分每年保留 rho，所以回归速度 = 1 − rho。
    收入增长独立同分布，没有持续性。"""
    rng = np.random.default_rng(seed)
    rows = []
    for f in range(n_firms):
        mu = rng.normal(0.05, 0.03)
        roa = mu + rng.normal(0, 0.05)
        rev = 100e6
        for y in years:
            g = rng.normal(0.05, 0.15)
            rev *= 1 + g
            roa = mu + rho * (roa - mu) + rng.normal(0, 0.03)
            rows.append({"cik": f, "fiscal_year": y, "sic": 3500, "revenue": rev,
                         "total_assets": rev, "operating_income": rev * 0.1 * (1 + rng.normal(0, 0.3)),
                         "roa": roa, "revenue_growth": g, "gross_margin": 0.4})
    return pd.DataFrame(rows)


def test_core_universe_filters():
    p = pd.DataFrame({
        "cik": [1, 2, 3, 4], "fiscal_year": [2020] * 4, "sic": [3500, 6020, 3500, None],
        "revenue": [50e6, 50e6, 1e6, 50e6], "total_assets": [50e6] * 4,
    })
    c = bm.core_universe(p)
    assert c["cik"].tolist() == [1]  # 金融、太小、无行业代码都排除


def test_lead_respects_gaps():
    p = pd.DataFrame({"cik": [1, 1, 1], "fiscal_year": [2010, 2011, 2013], "x": [1.0, 2.0, 3.0]})
    lead = bm._lead(p, "x")
    assert lead.iloc[0] == 2.0
    assert np.isnan(lead.iloc[1])  # 2012 缺失，不能把 2013 当成下一年


def test_percentile_rank():
    s = pd.Series([1.0, 2.0, 3.0, 4.0])
    assert bm.percentile_rank(2.5, s) == 0.5
    assert bm.percentile_rank(3.0, s) == pytest.approx(0.625)
    assert bm.percentile_rank(np.nan, s) is None


def test_roa_mean_reversion_recovers_speed():
    # 公司均值各不相同，用横截面中位数做基准时，估计会偏向更慢的回归；
    # 这里只检验方向和量级：真实速度 0.4，估计应明显大于 0、小于 0.4。
    r = bm.roa_mean_reversion(synthetic_panel())
    assert 0.1 < r["reversion"] < 0.4
    assert r["t"] > 10


def test_roa_mean_reversion_exact_when_common_mean():
    rng = np.random.default_rng(1)
    rows = []
    for f in range(2000):
        roa = rng.normal(0.05, 0.05)
        for y in range(2009, 2020):
            roa = 0.05 + 0.6 * (roa - 0.05) + rng.normal(0, 0.03)
            rows.append({"cik": f, "fiscal_year": y, "roa": roa})
    r = bm.roa_mean_reversion(pd.DataFrame(rows))
    assert r["reversion"] == pytest.approx(0.4, abs=0.03)


def test_growth_persistence_matches_chance_for_iid_growth():
    gp = bm.growth_persistence(synthetic_panel(n_firms=800))
    rev = gp[gp["变量"] == "收入增长"].set_index("k 年")
    for k in (1, 2, 3):
        assert rev.at[k, "实际比例"] == pytest.approx(0.5**k, abs=0.02)


def test_volatility_groups_are_ordered():
    vp = bm.volatility_vs_predictability(synthetic_panel(n_firms=800))
    assert vp["过去 5 年 ROA 波动中位数"].is_monotonic_increasing
