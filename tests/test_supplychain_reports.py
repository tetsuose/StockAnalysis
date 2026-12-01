"""供应链报告：隐含股价和经营报告、SEC 报告的隔离，出处完整，CLI 行为。

测试只读 data/supplychain/（入库），不读仓库外的文件。
"""

import math
import re
from datetime import date

import pytest

from stockanalysis import report
from stockanalysis.statements import build_statements
from stockanalysis.supplychain import inputs as I
from stockanalysis.supplychain import render as R
from stockanalysis.supplychain.nvidia import CENTER, Nvidia

TODAY = date(2026, 11, 29)


def test_amd_report_is_refused():
    with pytest.raises(I.UnverifiedInputError):
        R.render("AMD")

# ---------------------------------------------------------------- 报告：隐含股价隔离、出处完整

def test_operating_reports_have_no_stock_price():
    nds, mds = I.load("nvda"), I.load("memory")
    from stockanalysis.supplychain.linked_report import render_linked
    nv_md = R.render_nvda(nds, TODAY) + render_linked(nds, today=TODAY)   # [capacity] 只被联动模板读取
    assert "13.93" in nv_md and "633.8" in nv_md and "未核验" in nv_md
    assert "AI 实验室" in nv_md and "OpenAI" in nv_md and "对华" in nv_md     # 需求侧：云厂商、AI 实验室、对华禁令
    for s in ("125.2", "149.30", "8.9886"):
        assert s not in nv_md
    assert not any(k.startswith("market.") for k in nds.used)
    for md in (R.render_mu(mds, TODAY), R.render_sndk(mds, TODAY)):
        for s in ("601.25", "73.61", "586.7"):
            assert s not in md
    assert not any(k.startswith("market.") for k in mds.used)


def test_report_text_has_no_unformatted_numbers():
    """正文（出处表之前）里的数都经过格式化：没有 17.876470588235293 这类原始浮点数，也没有漏掉的 {占位}。"""
    nds, mds = I.load("nvda"), I.load("memory")
    docs = {"NVDA": R.render_nvda(nds, TODAY), "MU": R.render_mu(mds, TODAY), "SNDK": R.render_sndk(mds, TODAY),
            "implied": R.render_implied(I.load("nvda"), I.load("memory"), today=TODAY)}
    for name, md in docs.items():
        body = md.split("## 数据来源与核验状态")[0]
        assert not re.search(r"\d\.\d{6,}", body), (name, re.search(r".{30}\d\.\d{6,}.{10}", body))
        assert not re.search(r"\{[a-z_]+\}", body), name


def test_implied_report_states_assumption():
    md = R.render_implied(I.load("nvda"), I.load("memory"), today=TODAY)
    assert "倍数不变" in md and "不是目标价" in md
    assert "8.9886" in md and "125.2" in md and "586.7" in md and "64.6" in md


def test_every_input_is_used_by_some_report():
    """数据里没有孤立条目：经营输入都出现在经营报告的出处表里，[market] 只被隐含股价报告读取。"""
    nds, mds = I.load("nvda"), I.load("memory")
    from stockanalysis.supplychain.linked_report import render_linked
    nv_md = R.render_nvda(nds, TODAY) + render_linked(nds, today=TODAY)   # [capacity] 只被联动模板读取
    mem_md = R.render_mu(mds, TODAY) + R.render_sndk(mds, TODAY)
    for ds, md in ((nds, nv_md), (mds, mem_md)):
        missing = [k for k in ds.inputs if not k.startswith("market.") and f"`{k}`" not in md]
        assert missing == [], (ds.name, missing)
    nds2, mds2 = I.load("nvda"), I.load("memory")
    R.render_implied(nds2, mds2, today=TODAY)
    for ds, used in ((nds, nds2.used), (mds, mds2.used)):
        assert {k for k in ds.inputs if k.startswith("market.")} <= used


def test_sec_section_only_for_companies_with_data():
    assert R.sec_section("AAPL") is None
    assert R.sec_section("AMD") is None
    nv = R.sec_section("nvda")
    assert "补充" in nv and "13.93" in nv and "125.2" not in nv
    assert "180.58" in R.sec_section("MU")


def _tiny_statements():
    def fact(y, v, flow=True):
        x = {"end": f"{y}-12-31", "val": v, "form": "10-K", "filed": f"{y + 1}-02-01"}
        if flow:
            x["start"] = f"{y}-01-01"
        return x
    yrs = range(2018, 2023)
    tags = {"Revenues": [fact(y, 1000 + 50 * i) for i, y in enumerate(yrs)],
            "CostOfRevenue": [fact(y, 600 + 20 * i) for i, y in enumerate(yrs)],
            "NetIncomeLoss": [fact(y, 100 + 5 * i) for i, y in enumerate(yrs)],
            "Assets": [fact(y, 2000, False) for y in yrs],
            "StockholdersEquity": [fact(y, 900, False) for y in yrs],
            "LiabilitiesAndStockholdersEquity": [fact(y, 2000, False) for y in yrs]}
    return build_statements({"cik": 1, "entityName": "Tiny Co", "facts": {"us-gaap": {t: {"units": {"USD": v}} for t, v in tags.items()}}})


def test_sec_report_unchanged_without_supplychain_section():
    st = _tiny_statements()
    plain = report.render(st)
    assert "供应链" not in plain
    assert report.render(st, extra_sections=None) == plain
    extra = "## 补充：测试小节\n"
    with_extra = report.render(st, extra_sections=[extra])
    assert with_extra.index("## 补充：测试小节") < with_extra.index("## 数据来源（XBRL 标签）")
    assert with_extra.replace(extra + "\n", "") == plain


def test_cli_supplychain_skips_amd_and_writes_reports(tmp_path):
    from stockanalysis import cli
    paths, skipped = cli.supplychain(["NVDA", "AMD", "XYZ"], tmp_path)
    assert [p.name for p in paths] == ["NVDA.md"]
    assert any("AMD" in s and "未核验" in s for s in skipped) and any("XYZ" in s for s in skipped)
    path = cli.implied_price(["NVDA"], tmp_path)
    text = path.read_text()
    assert path.name == "implied_price.md" and "8.9886" in text and "美光" not in text
    assert math.isfinite(Nvidia(I.load("nvda")).scenarios()[CENTER].eps)
