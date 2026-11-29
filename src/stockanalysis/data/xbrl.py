"""单份年报的 XBRL 实例文档（带维度的明细数据）。

companyfacts 接口只给不带维度的合计数。分部收入、按产品和地区的收入、大客户占比、
采购承诺的分类等，都是带维度（axis / member）的数据，只在每份年报自己的 XBRL 实例文档里。

另一个用处：有些外国公司最新一年的 20-F 不在 companyfacts 里（例如台积电 2025 年报），
可以从实例文档补上，见 to_companyfacts。

文件来源：https://www.sec.gov/Archives/edgar/data/<CIK>/<accession>/ ，带本地缓存。
"""

from __future__ import annotations

import io
import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from . import sec

FILINGS_CACHE = sec.DEFAULT_CACHE / "filings"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"
_LINKBASE = re.compile(r"_(cal|def|lab|pre)\.xml$|^FilingSummary\.xml$", re.I)


@dataclass(frozen=True)
class Filing:
    cik: int
    accession: str
    form: str
    report_date: str
    filed: str
    primary_doc: str


def annual_filings(cik: int, forms: tuple[str, ...] = ("10-K", "20-F")) -> list[Filing]:
    """submissions 里最近的年报，新的在前。"""
    r = sec.submissions(cik)["filings"]["recent"]
    out = []
    for i, form in enumerate(r["form"]):
        if form in forms and r["isXBRL"][i]:
            out.append(Filing(cik, r["accessionNumber"][i], form, r["reportDate"][i],
                              r["filingDate"][i], r["primaryDocument"][i]))
    return out


def _get(url: str) -> bytes:
    ua = os.environ.get("SEC_USER_AGENT", sec.DEFAULT_USER_AGENT)
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
    time.sleep(0.15)
    return body


def _instance_name(names: list[str], primary_doc: str) -> str | None:
    """在年报目录里找 XBRL 实例文件：内联 XBRL 抽出的 *_htm.xml 优先，其次是普通 .xml。"""
    stem = primary_doc.rsplit(".", 1)[0]
    if f"{stem}_htm.xml" in names:
        return f"{stem}_htm.xml"
    htm = [n for n in names if n.endswith("_htm.xml")]
    if htm:
        return htm[0]
    xml = [n for n in names if n.lower().endswith(".xml") and not _LINKBASE.search(n)]
    return xml[0] if xml else None


def instance_bytes(f: Filing, cache: Path = FILINGS_CACHE) -> bytes:
    path = cache / str(f.cik) / f"{f.accession}.xml"
    if path.exists():
        return path.read_bytes()
    base = ARCHIVE.format(cik=f.cik, acc=f.accession.replace("-", ""))
    index = json.loads(_get(base + "index.json"))
    name = _instance_name([i["name"] for i in index["directory"]["item"]], f.primary_doc)
    if name is None:
        raise FileNotFoundError(f"{f.accession} 里没有 XBRL 实例文件")
    body = _get(base + name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return body


def _prefixes(xml: bytes) -> dict[str, str]:
    """命名空间 URI → 前缀（ElementTree 解析后会丢掉前缀）。"""
    out: dict[str, str] = {}
    for _, (prefix, uri) in ET.iterparse(io.BytesIO(xml), events=("start-ns",)):
        out.setdefault(uri, prefix)
    return out


def _local(qname: str | None) -> str:
    return (qname or "").split(":")[-1]


def parse_instance(xml: bytes) -> pd.DataFrame:
    """实例文档 → 一行一个数值事实。

    列：taxonomy（us-gaap / ifrs-full / 公司自定义前缀）、tag、start、end（时点类 start 为空）、
    dims（((axis, member), ...)，按 axis 排序，只保留本地名）、unit（例如 USD、TWD、pure）、value。
    """
    prefix = _prefixes(xml)
    root = ET.fromstring(xml)
    contexts = {}
    for c in root.iter(XBRLI + "context"):
        p = c.find(XBRLI + "period")
        start, end, inst = (p.find(XBRLI + k) for k in ("startDate", "endDate", "instant"))
        dims = tuple(sorted((_local(m.get("dimension")), _local(m.text))
                            for m in c.iter(XBRLDI + "explicitMember")))
        contexts[c.get("id")] = (start.text if start is not None else None,
                                 (end if end is not None else inst).text, dims)
    units = {}
    for u in root.iter(XBRLI + "unit"):
        measures = [_local(m.text) for m in u.iter(XBRLI + "measure")]
        units[u.get("id")] = "/".join(measures)
    rows = []
    for el in root:
        ctx, unit = el.get("contextRef"), el.get("unitRef")
        if ctx is None or unit is None or el.text is None:
            continue
        try:
            value = float(el.text)
        except ValueError:
            continue
        uri, _, tag = el.tag[1:].partition("}")
        start, end, dims = contexts[ctx]
        rows.append({"taxonomy": prefix.get(uri, uri), "tag": tag, "start": start, "end": end,
                     "dims": dims, "unit": units.get(unit, unit), "value": value})
    df = pd.DataFrame(rows, columns=["taxonomy", "tag", "start", "end", "dims", "unit", "value"])
    return df.drop_duplicates(subset=["taxonomy", "tag", "start", "end", "dims", "unit"])


def load_instance(f: Filing) -> pd.DataFrame:
    df = parse_instance(instance_bytes(f))
    df["accession"], df["form"], df["filed"], df["report_date"] = f.accession, f.form, f.filed, f.report_date
    return df


def to_companyfacts(df: pd.DataFrame, form: str, filed: str) -> dict:
    """把实例文档里不带维度的事实转成 companyfacts 的格式，用来补 companyfacts 缺的年份。"""
    out: dict = {"facts": {}}
    for r in df[df["dims"].map(len) == 0].itertuples():
        x = {"end": r.end, "val": r.value, "form": form, "filed": filed}
        if isinstance(r.start, str):
            x["start"] = r.start
        node = out["facts"].setdefault(r.taxonomy, {}).setdefault(r.tag, {"units": {}})
        node["units"].setdefault(r.unit, []).append(x)
    return out


def merge_facts(base: dict, extra: dict) -> dict:
    """把 extra 的事实追加进 base（不修改输入）。同一期间重复时，statements 会取最晚提交的。"""
    merged = json.loads(json.dumps(base))
    for tax, tags in extra.get("facts", {}).items():
        for tag, node in tags.items():
            dst = merged.setdefault("facts", {}).setdefault(tax, {}).setdefault(tag, {"units": {}})
            for unit, xs in node["units"].items():
                dst["units"].setdefault(unit, []).extend(xs)
    return merged


def _latest_filing_per_period(d: pd.DataFrame) -> pd.DataFrame:
    """同一期间被多份年报披露时（本年数和以后年报里的比较数），只用最晚那份年报里的全部拆分。

    不能按 (期间, member) 分别取最新：公司会改变拆分方式（例如英伟达 2026 财年不再单列新加坡），
    混用两份年报的拆分会让各部分之和不等于总数。
    """
    latest = d.groupby("end")["filed"].transform("max")
    return d[d["filed"] == latest]


def normalize_member(m: str) -> str:
    """同一个分部在不同年份的 member 名字可能不同（ComputeAndNetworkingMember / ...SegmentMember）。"""
    return re.sub(r"SegmentMember$", "Member", m)


def _last_annual_end(facts: dict, forms: set[str]) -> date:
    """companyfacts 里最近一个年度期间（340–390 天）的期末日期，不分科目。"""
    last = date.min
    for tags in facts.get("facts", {}).values():
        for node in tags.values():
            for xs in node.get("units", {}).values():
                for x in xs:
                    if x.get("form") in forms and "start" in x and x["end"] > last.isoformat():
                        days = (date.fromisoformat(x["end"]) - date.fromisoformat(x["start"])).days
                        if 340 <= days <= 390:
                            last = date.fromisoformat(x["end"])
    return last


def fill_missing_annuals(cik: int, facts: dict, max_filings: int = 3) -> tuple[dict, list[str]]:
    """companyfacts 缺最新年报时（例如台积电、联电 2025 年报），从年报的 XBRL 实例文档补上。"""
    last = _last_annual_end(facts, {"10-K", "10-K/A", "20-F", "20-F/A"})
    notes = []
    for f in annual_filings(cik)[:max_filings]:
        if date.fromisoformat(f.report_date) > last + timedelta(days=30):
            facts = merge_facts(facts, to_companyfacts(parse_instance(instance_bytes(f)), f.form, f.filed))
            notes.append(f"{f.report_date} 财年数据不在 companyfacts 里，已从 {f.form}（{f.accession}）实例文档补入")
    return facts, notes


def dimensional(df: pd.DataFrame, tag: str, axis: str, duration_days: tuple[int, int] = (340, 390),
                extra_dims: int = 0) -> pd.DataFrame:
    """取某个科目按某个维度拆分的年度数：行是期末日期，列是 member。

    extra_dims：除了 axis 以外允许再带几个维度（例如分部收入还带 ConsolidationItemsAxis）。
    """
    d = df[df["tag"] == tag].copy()
    d = d[d["dims"].map(lambda ds: any(a == axis for a, _ in ds) and len(ds) <= 1 + extra_dims)]
    if d.empty:
        return pd.DataFrame()
    if d["start"].notna().any():
        days = (pd.to_datetime(d["end"]) - pd.to_datetime(d["start"])).dt.days
        d = d[days.between(*duration_days)]
    d = _latest_filing_per_period(d)
    d["member"] = d["dims"].map(lambda ds: normalize_member(dict(ds)[axis]))
    d = d.drop_duplicates(subset=["end", "member"], keep="last")
    return d.pivot(index="end", columns="member", values="value").sort_index()
