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
