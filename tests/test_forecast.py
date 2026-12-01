import numpy as np
import pandas as pd
import pytest

from stockanalysis import forecast as fc


def test_industry_growth_excludes_own_firm():
    p = pd.DataFrame({
        "cik": [1, 1, 2, 2, 3, 3], "fiscal_year": [2020, 2021] * 3, "sic2": [35] * 6,
        "revenue": [100.0, 200.0, 100.0, 110.0, 100.0, 130.0],
    })
    g = fc.industry_growth(p)
    # 公司 1 在 2021 年的行业增长 = 公司 2 和 3 的合计：(110 + 130) / 200 − 1
    assert g.iloc[1] == pytest.approx(0.2)
    assert np.isnan(g.iloc[0])  # 2020 年没有上一年数据


def _synthetic_features(n=4000, years=range(2005, 2016), seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for f in range(n):
        for y in years:
            e = rng.normal(0.05, 0.05)
            dev5 = rng.normal(0, 0.03)
            acc = rng.normal(-0.05, 0.05)
            y_next = e - 0.3 * dev5 - 0.4 * acc + rng.normal(0, 0.01)
            rows.append({"cik": f, "fiscal_year": y, "e": e, "dev5": dev5, "acc": acc,
                         "neg": float(e < 0), "e_neg": e * (e < 0), "y": y_next})
    return pd.DataFrame(rows)


def test_anchored_fit_recovers_change_coefficients():
    d = _synthetic_features()
    m = fc.fit(d, ["dev5", "acc"], anchored=True)
    assert m.coef[1] == pytest.approx(-0.3, abs=0.02)
    assert m.coef[2] == pytest.approx(-0.4, abs=0.02)


def test_run_oos_does_not_use_future_outcomes():
    d = _synthetic_features(n=1500)
    for c in fc.FEATURES:
        if c not in d:
            d[c] = 0.0
    d["ta"], d["ni_next"] = 1.0, d["y"]
    origin = 2012
    a = fc.run_oos(d, first_origin=origin, last_origin=origin)
    # 改动预测时还不知道的结果：fiscal_year = origin 的 y 是 origin+1 年的利润
    d2 = d.copy()
    d2.loc[d2["fiscal_year"] >= origin, "y"] += 10.0
    b = fc.run_oos(d2, first_origin=origin, last_origin=origin)
    for m in ("M1", "M7"):
        assert np.allclose(a[m].to_numpy(), b[m].to_numpy())


def _with_filing_dates(d: pd.DataFrame) -> pd.DataFrame:
    """一半公司 6 月财年末、7 月 30 日交年报；一半 9 月财年末、10 月 30 日交年报。"""
    d = d.copy()
    month = np.where(d["cik"] % 2 == 0, 7, 10)
    d["filed"] = pd.to_datetime({"year": d["fiscal_year"], "month": month, "day": 30})
    d["y_filed"] = pd.to_datetime({"year": d["fiscal_year"] + 1, "month": month, "day": 30})
    return d


def test_disclosure_timing_ignores_outcomes_published_after_the_forecast_date():
    # 复现：6 月财年末的公司 7 月交年报时，9 月财年末的同行当年净利润还没公布
    d = _synthetic_features(n=1500)
    for c in fc.FEATURES:
        if c not in d:
            d[c] = 0.0
    d["ta"], d["ni_next"] = 1.0, d["y"]
    d = _with_filing_dates(d)
    origin = 2012
    late = (d["cik"] % 2 == 1) & (d["fiscal_year"] == origin - 1)   # 答案 10 月 30 日才公布
    d2 = d.copy()
    d2.loc[late, "y"] += 10.0
    june = lambda r: r[r["cik"] % 2 == 0].sort_values("cik")["M7"].to_numpy()  # noqa: E731
    old_a = fc.run_oos(d, origin, origin, timing="fiscal_year")
    old_b = fc.run_oos(d2, origin, origin, timing="fiscal_year")
    assert not np.allclose(june(old_a), june(old_b))      # 旧做法：用到了还没公布的数
    new_a = fc.run_oos(d, origin, origin, timing="disclosure")
    new_b = fc.run_oos(d2, origin, origin, timing="disclosure")
    assert np.allclose(june(new_a), june(new_b))          # 按披露日期：不受影响


def test_industry_growth_asof_uses_only_peers_already_reported():
    p = pd.DataFrame({
        "cik": [1, 1, 2, 2, 3, 3, 4, 4], "fiscal_year": [2020, 2021] * 4, "sic2": [35] * 8,
        "revenue": [100.0, 200.0, 100.0, 110.0, 100.0, 130.0, 100.0, 150.0],
        "filed": pd.to_datetime(["2020-08-01", "2021-08-01", "2020-03-01", "2021-03-01",
                                 "2020-03-01", "2021-03-01", "2020-11-01", "2021-11-01"]),
    })
    g = fc.industry_growth_asof(p).to_numpy()
    assert g[3] == pytest.approx(0.30)                  # 公司 2：同一天交的公司 3 可见
    assert g[1] == pytest.approx((110 + 130) / 200 - 1)  # 公司 1（8 月）：看不到 11 月才交的公司 4
    assert g[7] == pytest.approx((200 + 110 + 130) / 300 - 1)


def test_disclosure_features_require_filing_dates():
    with pytest.raises(ValueError, match="filed"):
        fc.build_features(pd.DataFrame({"cik": [1]}), timing="disclosure")
