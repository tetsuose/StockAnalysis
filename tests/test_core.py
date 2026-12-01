import math

import numpy as np
import pandas as pd
import pytest

from stockanalysis.metrics import beneish_m, compute_metrics
from stockanalysis.reformulate import reformulate
from stockanalysis.stability import _ar1, revenue_forecast_errors, roa_forecast_errors
from stockanalysis.statements import _annual_facts, _fiscal_year, build_statements


def fact(end, val, start=None, form="10-K", filed="2020-01-01"):
    x = {"end": end, "val": val, "form": form, "filed": filed}
    if start:
        x["start"] = start
    return x


def facts_of(tags: dict[str, list[dict]]) -> dict:
    return {"cik": 1, "entityName": "Test Co",
            "facts": {"us-gaap": {t: {"units": {"USD": v}} for t, v in tags.items()}}}


# ---------- statements ----------

def test_annual_facts_filters_and_takes_latest_filing():
    f = facts_of({"Revenues": [
        fact("2020-12-31", 100, "2020-01-01", filed="2021-02-01"),
        fact("2020-12-31", 105, "2020-01-01", filed="2022-02-01"),  # 重述，取这个
        fact("2020-12-31", 30, "2020-10-01"),  # 季度，排除
        fact("2019-12-31", 90, "2019-01-01", form="10-Q"),  # 非年报，排除
    ]})
    got = _annual_facts(f, "Revenues", instant=False)
    assert list(got.values()) == [105]


def _yearly(tag_vals: dict[int, list[tuple[str, float]]]) -> list[dict]:
    """{财年: [(提交日期, 值), ...]} → 年度期间的 facts。"""
    return [fact(f"{y}-12-31", v, f"{y}-01-01", filed=f) for y, xs in tag_vals.items() for f, v in xs]


def test_unit_error_in_later_filing_takes_first():
    # 2020 年先报 100，后来的年报把单位标错写成 1 亿；前后年份都是 100 左右 → 取 100
    f = facts_of({"Revenues": _yearly({
        2019: [("2020-02-01", 95)],
        2020: [("2021-02-01", 100), ("2023-02-01", 100_000_000)],
        2021: [("2022-02-01", 110)],
    })})
    from datetime import date
    assert _annual_facts(f, "Revenues", instant=False)[date(2020, 12, 31)] == 100
    st = build_statements(f)
    assert st.table.at[2020, "revenue"] == 100
    assert "单位修正" in st.provenance["revenue"][2020]
    assert "2023-02-01" in st.provenance["revenue"][2020]
    assert st.provenance["revenue"][2021] == "Revenues"   # 没改的年份照旧


def test_normal_restatement_keeps_latest():
    f = facts_of({"Revenues": _yearly({
        2019: [("2020-02-01", 95)],
        2020: [("2021-02-01", 100), ("2022-02-01", 90)],   # 正常重述
        2021: [("2022-02-01", 110)],
    })})
    st = build_statements(f)
    assert st.table.at[2020, "revenue"] == 90
    assert st.provenance["revenue"][2020] == "Revenues"


def test_unit_error_in_first_filing_keeps_corrected_value():
    # 反方向：第一次的年报漏了"千"，写成 100；后来改对成 100,000；前后年份都是 10 万左右
    f = facts_of({"Revenues": _yearly({
        2019: [("2020-02-01", 95_000)],
        2020: [("2021-02-01", 100), ("2022-02-01", 100_000)],
        2021: [("2022-02-01", 110_000)],
    })})
    latest = build_statements(f)
    assert latest.table.at[2020, "revenue"] == 100_000
    assert latest.provenance["revenue"][2020] == "Revenues"
    first = build_statements(f, vintage="first")   # 首次披露口径也不用单位标错的值
    assert first.table.at[2020, "revenue"] == 100_000
    assert "单位修正" in first.provenance["revenue"][2020]


def test_unit_gap_without_reference_years_is_left_alone():
    # 只有这一年，判断不了哪次标错 → 不改，仍取最晚提交
    f = facts_of({"Revenues": _yearly({2020: [("2021-02-01", 100), ("2023-02-01", 100_000_000)]})})
    assert build_statements(f).table.at[2020, "revenue"] == 100_000_000


def test_ratio_not_power_of_ten_is_not_unit_error():
    # 借壳上市后整段历史换成经营公司的数：差 886 倍但不是 10 的整数次幂 → 照常取最晚
    f = facts_of({"Revenues": _yearly({
        2019: [("2020-02-01", 120)],
        2020: [("2021-02-01", 100), ("2022-02-01", 88_600)],
        2021: [("2022-02-01", 110)],
    })})
    assert build_statements(f).table.at[2020, "revenue"] == 88_600


def test_same_day_filings_keep_first_listed_value():
    # 同一天提交的两条（例如 10-K 和 10-K/A 同日），最晚口径取先出现的那条，和原规则一致
    f = facts_of({"Revenues": [fact("2020-12-31", 100, "2020-01-01", filed="2021-02-01"),
                               fact("2020-12-31", 105, "2020-01-01", filed="2022-02-01"),
                               fact("2020-12-31", 107, "2020-01-01", filed="2022-02-01")]})
    assert list(_annual_facts(f, "Revenues", instant=False).values()) == [105]


def test_fiscal_year_label_follows_compustat():
    from datetime import date
    assert _fiscal_year(date(2026, 1, 31)) == 2025
    assert _fiscal_year(date(2026, 6, 30)) == 2026


def test_fallback_sum_subtract_and_pick_largest():
    s = "2020-01-01"
    e = "2020-12-31"
    f = facts_of({
        "Revenues": [fact(e, 1000, s)],
        "CostOfGoodsAndServicesSold": [fact(e, 5, s)],  # 很小的附注项目
        "CostOfRevenue": [fact(e, 600, s)],
        "NetIncomeLoss": [fact(e, 50, s)],
        "Assets": [fact(e, 2000)],
        "StockholdersEquity": [fact(e, 800)],
        "LiabilitiesAndStockholdersEquity": [fact(e, 2000)],
        "LongTermDebt": [fact(e, 300)],
        "LongTermDebtCurrent": [fact(e, 50)],
    })
    st = build_statements(f)
    row = st.table.loc[2020]
    assert row["cogs"] == 600
    assert row["gross_profit"] == 400
    assert row["debt_noncurrent"] == 250  # LongTermDebt − LongTermDebtCurrent
    assert row["debt_current"] == 50
    assert row["total_liabilities"] == 1200  # 由恒等式推算
    assert st.provenance["total_liabilities"][2020].startswith("推算")


# ---------- reformulation ----------

def _toy_table() -> pd.DataFrame:
    years = [2020, 2021, 2022]
    d = {
        "revenue": [1000, 1100, 1210], "cogs": [600, 650, 700], "gross_profit": [400, 450, 510],
        "operating_income": [150, 170, 190], "net_income": [100, 110, 125],
        "interest_expense": [20, 22, 24], "interest_income": [2, 2, 3],
        "cash": [50, 60, 70], "st_investments": [10, 10, 10], "lt_investments": [0, 0, 0],
        "debt_current": [40, 40, 40], "debt_noncurrent": [300, 320, 330],
        "total_assets": [1500, 1600, 1700], "total_liabilities": [700, 760, 800],
        "equity": [800, 840, 900], "minority_interest": [0, 0, 0],
        "receivables": [100, 110, 120], "inventory": [80, 85, 90], "accounts_payable": [60, 65, 70],
        "current_assets": [300, 320, 340], "current_liabilities": [200, 210, 220],
        "ppe": [700, 720, 750], "retained_earnings": [400, 450, 500], "da": [50, 52, 55],
        "sga": [150, 160, 170], "rnd": [np.nan] * 3, "cfo": [140, 150, 160], "capex": [60, 60, 70],
        "sbc": [5, 5, 6],
    }
    return pd.DataFrame(d, index=pd.Index(years, name="fiscal_year"), dtype=float)


def test_roce_decomposition_identity_without_minority_interest():
    r = reformulate(_toy_table())
    for y in (2021, 2022):
        lhs = r.at[y, "roce"]
        rhs = r.at[y, "rnoa"] + r.at[y, "flev"] * (r.at[y, "rnoa"] - r.at[y, "nbc"])
        assert lhs == pytest.approx(rhs, rel=1e-12)
    # NOA 两种算法一致
    assert np.allclose(r["noa"], r["cse"] + r["nfo"])


def test_beneish_neutral_when_nothing_changes():
    t = _toy_table().iloc[[0, 0]].copy()
    t.index = pd.Index([2020, 2021], name="fiscal_year")
    m = beneish_m(t)
    tata = (100 - 140) / 1500
    expected = -4.84 + 0.920 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 + 4.679 * tata - 0.327
    assert m.loc[2021] == pytest.approx(expected)
    assert math.isnan(m.loc[2020])


def test_metrics_run_and_respect_gaps():
    t = _toy_table()
    t.index = pd.Index([2018, 2019, 2021], name="fiscal_year")  # 2020 缺失
    m = compute_metrics(t)
    assert math.isnan(m.at[2021, "revenue_growth"])  # 不跨缺口算增长
    assert m.at[2019, "revenue_growth"] == pytest.approx(0.1)


# ---------- time dimension ----------

def test_ar1_recovers_coefficient():
    rng = np.random.default_rng(0)
    x = [0.0]
    for _ in range(3000):
        x.append(0.6 * x[-1] + rng.normal())
    b, n = _ar1(pd.Series(x, index=range(len(x))))
    assert b == pytest.approx(0.6, abs=0.05)


def test_forecast_errors_zero_for_constant_growth_and_constant_roa():
    years = range(2010, 2020)
    rev = pd.Series([100 * 1.1**i for i in range(10)], index=years)
    re = revenue_forecast_errors(rev)
    assert re["drift_ape"].max() == pytest.approx(0, abs=1e-12)
    assert re["rw_ape"].iloc[0] == pytest.approx(1 - 1 / 1.1)
    roa = pd.Series([0.08] * 10, index=years)
    ra = roa_forecast_errors(roa)
    assert ra["mr_ae"].max() == pytest.approx(0, abs=1e-12)


def test_statements_vintage_and_first_filed_date():
    from stockanalysis.statements import build_statements as bs

    def x(end, val, filed, start=None):
        r = {"end": end, "val": val, "form": "10-K", "filed": filed}
        if start:
            r["start"] = start
        return r
    facts = {"cik": 1, "entityName": "T", "facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [x("2020-12-31", 100, "2021-02-01", "2020-01-01"),
                                       x("2020-12-31", 90, "2022-02-01", "2020-01-01"),   # 下一年年报里重述
                                       x("2021-12-31", 120, "2022-02-01", "2021-01-01")]}},
        "NetIncomeLoss": {"units": {"USD": [x("2020-12-31", 10, "2021-02-01", "2020-01-01"),
                                            x("2021-12-31", 12, "2022-02-01", "2021-01-01")]}},
    }}}
    assert bs(facts).table.at[2020, "revenue"] == 90
    first = bs(facts, vintage="first")
    assert first.table.at[2020, "revenue"] == 100
    assert str(first.filed[2020]) == "2021-02-01" and str(first.filed[2021]) == "2022-02-01"
