from datetime import date

import numpy as np
import pandas as pd
import pytest

from stockanalysis import chain as sc
from stockanalysis.data import fx, xbrl
from stockanalysis.quarterly import build_quarterly, calendar_quarter, quarterly_flow
from stockanalysis.statements import FOREIGN_ANNUAL_FORMS, US_BASIS, build_statements, detect_basis


def fact(end, val, start=None, form="10-K", filed="2021-01-01"):
    x = {"end": end, "val": val, "form": form, "filed": filed}
    if start:
        x["start"] = start
    return x


def facts_of(tags: dict, taxonomy="us-gaap", unit="USD") -> dict:
    return {"cik": 1, "entityName": "Test Co",
            "facts": {taxonomy: {t: {"units": {unit: v}} for t, v in tags.items()}}}


# ---------- 季度 ----------

def test_quarterly_flow_differences_year_to_date_cash_flows():
    s = "2020-01-01"
    f = facts_of({"PaymentsToAcquirePropertyPlantAndEquipment": [
        fact("2020-03-31", 10, s, "10-Q"),
        fact("2020-06-30", 25, s, "10-Q"),   # 年初至今
        fact("2020-09-30", 45, s, "10-Q"),
        fact("2020-12-31", 70, s, "10-K"),
    ]})
    q = quarterly_flow(f, "PaymentsToAcquirePropertyPlantAndEquipment")
    assert list(q.values()) == [10, 15, 20, 25]


def test_quarterly_prefers_direct_three_month_value_and_sums_to_annual():
    s = "2020-01-01"
    f = facts_of({
        "Revenues": [fact("2020-03-31", 100, s, "10-Q"), fact("2020-06-30", 110, "2020-04-01", "10-Q"),
                     fact("2020-06-30", 210, s, "10-Q"), fact("2020-09-30", 120, "2020-07-01", "10-Q"),
                     fact("2020-12-31", 460, s, "10-K")],
        "CostOfRevenue": [fact("2020-03-31", 60, s, "10-Q"), fact("2020-06-30", 130, s, "10-Q"),
                          fact("2020-09-30", 200, s, "10-Q"), fact("2020-12-31", 280, s, "10-K")],
    })
    q = build_quarterly(f, items=("revenue", "cogs", "gross_profit"))
    assert q["revenue"].tolist() == [100, 110, 120, 130]
    assert q["cogs"].tolist() == [60, 70, 70, 80]
    assert q["gross_profit"].tolist() == [40, 40, 50, 50]  # 由收入 − 成本补齐


def test_calendar_quarter_uses_period_midpoint():
    assert str(calendar_quarter(date(2025, 4, 27))) == "2025Q1"  # 英伟达 2–4 月的季度
    assert str(calendar_quarter(date(2025, 12, 31))) == "2025Q4"


# ---------- 外国公司口径 ----------

def test_detect_basis():
    us = facts_of({"Revenues": [fact("2020-12-31", 1, "2020-01-01")]})
    assert detect_basis(us) == US_BASIS
    eur = facts_of({"RevenueFromContractWithCustomerExcludingAssessedTax":
                    [fact("2020-12-31", 1, "2020-01-01", "20-F")]}, unit="EUR")
    b = detect_basis(eur)
    assert (b.taxonomy, b.unit, b.forms) == ("us-gaap", "EUR", frozenset(FOREIGN_ANNUAL_FORMS))
    tw = {"facts": {"ifrs-full": {"Revenue": {"units": {
        "TWD": [fact(f"{y}-12-31", 1, f"{y}-01-01", "20-F") for y in (2019, 2020, 2021)],
        "USD": [fact("2021-12-31", 1, "2021-01-01", "20-F")]}}}}}  # 少量美元折算值
    b = detect_basis(tw)
    assert (b.taxonomy, b.unit) == ("ifrs-full", "TWD")


def test_ifrs_statements_map_concepts():
    s, e = "2020-01-01", "2020-12-31"
    f = facts_of({
        "Revenue": [fact(e, 1000, s, "20-F")], "CostOfSales": [fact(e, 400, s, "20-F")],
        "ProfitLossFromOperatingActivities": [fact(e, 450, s, "20-F")],
        "ProfitLossAttributableToOwnersOfParent": [fact(e, 380, s, "20-F")],
        "Inventories": [fact(e, 80, form="20-F")], "Assets": [fact(e, 3000, form="20-F")],
        "EquityAttributableToOwnersOfParent": [fact(e, 2000, form="20-F")],
        "EquityAndLiabilities": [fact(e, 3000, form="20-F")],
    }, taxonomy="ifrs-full", unit="TWD")
    st = build_statements(f)
    row = st.table.loc[2020]
    assert st.currency == "TWD"
    assert (row["revenue"], row["gross_profit"], row["operating_income"], row["inventory"]) == (1000, 600, 450, 80)
    assert row["total_liabilities"] == 1000  # 恒等式推算


# ---------- XBRL 实例文档 ----------

INSTANCE = b"""<?xml version="1.0"?>
<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
      xmlns:us-gaap="http://fasb.org/us-gaap/2025" xmlns:srt="http://fasb.org/srt/2025"
      xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:co="http://example.com/co">
  <context id="d"><entity><identifier scheme="x">1</identifier></entity>
    <period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
  <context id="i"><entity><identifier scheme="x">1</identifier></entity>
    <period><instant>2025-12-31</instant></period></context>
  <context id="dc"><entity><identifier scheme="x">1</identifier><segment>
    <xbrldi:explicitMember dimension="srt:ProductOrServiceAxis">co:DataCenterMember</xbrldi:explicitMember>
    </segment></entity>
    <period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>
  <unit id="usd"><measure>iso4217:USD</measure></unit>
  <us-gaap:Revenues contextRef="d" unitRef="usd" decimals="-6">1000</us-gaap:Revenues>
  <us-gaap:Revenues contextRef="dc" unitRef="usd" decimals="-6">800</us-gaap:Revenues>
  <us-gaap:InventoryNet contextRef="i" unitRef="usd" decimals="-6">50</us-gaap:InventoryNet>
  <us-gaap:InventoryPolicyTextBlock contextRef="d">text</us-gaap:InventoryPolicyTextBlock>
</xbrl>"""


def test_parse_instance_and_convert_to_companyfacts():
    df = xbrl.parse_instance(INSTANCE)
    assert len(df) == 3  # 文本块没有单位，不算数值事实
    dc = df[df["dims"].map(len) == 1].iloc[0]
    assert (dc["taxonomy"], dc["dims"], dc["unit"], dc["value"]) == (
        "us-gaap", (("ProductOrServiceAxis", "DataCenterMember"),), "USD", 800)
    cf = xbrl.to_companyfacts(df, "10-K", "2026-02-01")
    rev = cf["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    assert rev == [{"end": "2025-12-31", "val": 1000, "form": "10-K", "filed": "2026-02-01", "start": "2025-01-01"}]
    inv = cf["facts"]["us-gaap"]["InventoryNet"]["units"]["USD"][0]
    assert "start" not in inv  # 时点类不能带 start，否则会被当成期间


def test_dimensional_uses_one_filing_per_period():
    def row(member, value, filed):
        return {"tag": "Revenues", "start": "2024-01-01", "end": "2024-12-31",
                "dims": (("StatementGeographicalAxis", member),), "value": value, "filed": filed}
    df = pd.DataFrame([row("US", 60, "2025-02-01"), row("SG", 10, "2025-02-01"), row("Other", 30, "2025-02-01"),
                       row("US", 60, "2026-02-01"), row("Other", 40, "2026-02-01")])  # 新年报不再单列新加坡
    g = xbrl.dimensional(df, "Revenues", "StatementGeographicalAxis")
    assert g.loc["2024-12-31"].dropna().to_dict() == {"Other": 40, "US": 60}


def test_merge_facts_does_not_mutate_input():
    base = facts_of({"Revenues": [fact("2020-12-31", 1, "2020-01-01")]})
    extra = facts_of({"Revenues": [fact("2021-12-31", 2, "2021-01-01")]})
    merged = xbrl.merge_facts(base, extra)
    assert len(merged["facts"]["us-gaap"]["Revenues"]["units"]["USD"]) == 2
    assert len(base["facts"]["us-gaap"]["Revenues"]["units"]["USD"]) == 1


# ---------- 产业链分析 ----------

def test_bullwhip_ratio_is_one_with_constant_inventory_and_above_one_when_amplified():
    idx = pd.date_range("2010-03-31", periods=48, freq="QE")
    rng = np.random.default_rng(1)
    cogs = pd.Series(100 + np.cumsum(rng.normal(0, 5, 48)), index=idx)
    flat = pd.DataFrame({"cogs": cogs, "inventory": 50.0})
    assert sc.bullwhip_ratio(flat)["ratio"] == pytest.approx(1.0)
    # 存货跟着需求变化走（需求涨就多备货）：生产波动被放大
    amplified = pd.DataFrame({"cogs": cogs, "inventory": 0.5 * cogs})
    assert sc.bullwhip_ratio(amplified)["ratio"] > 1.2


def test_lead_lag_finds_shift():
    x = pd.Series(np.sin(np.arange(60) / 3.0))
    y = x.shift(2)  # y 比 x 晚 2 期
    ll = sc.lead_lag(x, y)
    assert int(ll["corr"].idxmax()) == 2
    assert ll.at[2, "corr"] == pytest.approx(1.0)


def test_inventory_signal_definition():
    p = pd.DataFrame({
        "cik": 1, "fiscal_year": [2018, 2019, 2020], "sic": 3674,
        "revenue": [100.0, 100.0, 110.0], "inventory": [10.0, 10.0, 15.0],
        "net_income": [5.0, 6.0, 4.0], "total_assets": [200.0, 200.0, 220.0],
        "gross_margin": [0.5, 0.5, 0.4]})
    d = sc.inventory_signal_frame(p).set_index("fiscal_year")
    # 存货比预期多 50%，收入比预期多 10% → 信号 0.4
    assert d.at[2020, "inv_signal"] == pytest.approx(0.4)
    assert d.at[2019, "de_next"] == pytest.approx((4 - 6) / 200)
    assert d.at[2019, "dgm_next"] == pytest.approx(-0.1)


def test_supply_obligations_from_text():
    t = ("... we had outstanding inventory purchase and long-term supply and capacity obligations "
         "totaling $ 95.2 billion ...")
    assert sc.supply_obligations_from_text(t) == pytest.approx(95.2e9)
    t2 = "outstanding inventory purchase and long-term supply obligations balance was $4,920 million, of which"
    assert sc.supply_obligations_from_text(t2) == pytest.approx(4.92e9)
    assert sc.supply_obligations_from_text("nothing here") is None


def test_concentration_index_lower_bound():
    assert sc.concentration_index(pd.Series([0.22, 0.14, np.nan])) == pytest.approx(0.22**2 + 0.14**2)


def test_fx_period_average_and_usd_passthrough():
    rates = pd.Series([0.03, 0.04, 0.05], index=pd.to_datetime(["2024-12-31", "2025-06-30", "2026-01-02"]))
    assert fx.usd_per_unit("TWD", date(2025, 1, 1), date(2025, 12, 31), rates) == pytest.approx(0.04)
    assert fx.usd_per_unit("USD", date(2025, 1, 1), date(2025, 12, 31)) == 1.0


# ---------- 最新一季（业绩 8-K）与情景核对 ----------

def test_supply_commitment_change_from_quarterly_wording():
    t = "Our supply commitments increased from $279 billion last quarter to $390 billion, primarily"
    assert sc.supply_commitment_change(t) == (279e9, 390e9)
    t2 = "we increased our supply and capacity commitments from $119 billion last quarter to $279 billion as of July"
    assert sc.supply_obligations_from_text(t2) == pytest.approx(279e9)


def _release(text, end=date(2026, 10, 25)):
    f = xbrl.Filing(1, "0000000001-26-000001", "8-K", "2026-11-17", "2026-11-17", "x.htm")
    return sc.EarningsRelease(f, end, ["pr.htm"], text)


def test_crosscheck_extracts_and_compares_with_scenario_inputs():
    from stockanalysis import crosscheck as cc
    from stockanalysis.supplychain.inputs import Dataset, Input

    def inp(key, value):
        return Input(key, value, "USD_bn", "verified", "一手", ("X",), "2026-11-17")
    ds = Dataset("t", {}, {"a.rev": inp("a.rev", 115.844), "a.gm": inp("a.gm", 0.70)})
    facts = [cc.Fact("收入", r"Revenue \$ ([\d,]+)", scale=1e-3, key="a.rev"),
             cc.Fact("毛利率指引", r"between ([\d.]+)% and ([\d.]+)%", groups=(1, 2), scale=0.01, key="a.gm"),
             cc.Fact("存货", r"Inventories ([\d,]+)", scale=1e-3)]
    text = "Revenue $ 115,844 ... gross margins are expected to be between 71.0% and 72.0%. Inventories 39,724"
    out = cc.check(ds, _release(text), date(2026, 10, 25), facts).set_index("key")
    assert out.at["a.rev", "verdict"] == "一致"
    assert out.at["a.gm", "sec"] == pytest.approx(0.715)
    assert out.at["a.gm", "verdict"] == "不一致"          # 情景 0.70 对原文中点 0.715
    assert "a.inv" not in out.index and len(out) == 2     # 没有 key 的事实只展示不核对
    assert cc.extract(_release(text), facts)["存货"] == pytest.approx(39.724)
    # 业绩公告已经换成下一季：不拿新数去比旧输入
    later = cc.check(ds, _release(text, date(2027, 1, 31)), date(2026, 10, 25), facts)
    assert later["verdict"].str.startswith("不适用").all()


def test_crosscheck_missing_sentence_is_reported_not_guessed():
    from stockanalysis import crosscheck as cc
    from stockanalysis.supplychain.inputs import Dataset, Input
    ds = Dataset("t", {}, {"a.x": Input("a.x", 1.0, "USD_bn", "verified", "一手", ("X",), "2026-11-17")})
    out = cc.check(ds, _release("nothing"), date(2026, 10, 25), [cc.Fact("x", r"X is \$([\d.]+)", key="a.x")])
    assert out.iloc[0]["verdict"] == "原文里没找到" and out.iloc[0]["sec"] is None


def test_customer_shares_from_release():
    from stockanalysis import crosscheck as cc
    t = ("For the first nine months of fiscal year 2027, four direct customers represented 13%, 12%, 12%, "
         "and 11% of total revenue, all of which")
    assert cc.customer_shares(_release(t)) == [0.13, 0.12, 0.12, 0.11]


def test_nvda_crosscheck_keys_exist_in_scenario_data():
    from stockanalysis import crosscheck as cc
    from stockanalysis.supplychain.inputs import load
    ds = load("nvda")
    missing = [f.key for f in cc.NVDA_FACTS if f.key and f.key not in ds]
    assert missing == []


def test_revenue_guidance_history_uses_xbrl_then_next_release():
    def rel(filed, end, text):
        f = xbrl.Filing(1, f"acc-{filed}", "8-K", filed, filed, "x.htm")
        return sc.EarningsRelease(f, end, ["pr.htm"], text)
    rels = [
        rel("2026-05-20", date(2026, 4, 26), "Revenue is expected to be $91.0 billion, plus or minus 2%."),
        rel("2026-08-26", date(2026, 7, 26), "Revenue is expected to be $108.0 billion, plus or minus 2%."),
        rel("2026-11-17", date(2026, 10, 25), "today reported revenue for the third quarter ended October 25, 2026, "
            "of $115.8 billion ... Revenue is expected to be $130.0 billion"),
    ]
    q = pd.Series([81.6e9, 96.221e9], index=pd.to_datetime(["2026-04-26", "2026-07-26"]))
    h = sc.revenue_guidance_history(rels, q).set_index("filed")
    assert h.at["2026-05-20", "surprise"] == pytest.approx(96.221 / 91 - 1)
    assert h.at["2026-08-26", "actual"] == pytest.approx(115.8e9)   # 10-Q 还没交，用下一份业绩公告
    assert np.isnan(h.at["2026-11-17", "actual"])                     # 这一季还没出
