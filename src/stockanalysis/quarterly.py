"""季度数据：从 10-Q / 10-K 里拼出每个季度的流量和季末余额。

难点：现金流量表在 10-Q 里只披露年初至今的累计数（3、6、9 个月），第四季度只在 10-K 的全年数里。
做法：
- 长度约 3 个月的期间直接用；
- 同一起点的累计期间相邻相减：Q2 = 6 个月 − 3 个月，Q3 = 9 个月 − 6 个月，Q4 = 全年 − 9 个月；
- 没有 9 个月累计数时，Q4 = 全年 − 前三个季度；
- 同一期间多次披露时取最晚提交的（重述后口径）。
外国公司（20-F）不提交 10-Q，这里没有季度数。
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

import pandas as pd

from .statements import CONCEPTS, PICK_LARGEST, _match_date

QUARTER_FORMS = {"10-Q", "10-Q/A", "10-K", "10-K/A", "10-KT"}
Q_DAYS = (80, 100)
ITEMS = ("revenue", "cogs", "gross_profit", "operating_income", "net_income", "rnd",
         "cfo", "capex", "inventory", "receivables", "total_assets")


def _latest(node: dict, instant: bool) -> dict[tuple[date | None, date], float]:
    best: dict[tuple[date | None, date], tuple[str, float]] = {}
    for x in node.get("units", {}).get("USD", []):
        if x.get("form") not in QUARTER_FORMS or ("start" in x) == instant:
            continue
        key = (date.fromisoformat(x["start"]) if "start" in x else None, date.fromisoformat(x["end"]))
        filed = x.get("filed", "")
        if key not in best or filed > best[key][0]:
            best[key] = (filed, float(x["val"]))
    return {k: v for k, (_, v) in best.items()}


def quarterly_flow(facts: dict, tag: str) -> dict[date, float]:
    """{季末日期: 当季发生额}。"""
    node = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not node:
        return {}
    periods = _latest(node, instant=False)
    out: dict[date, float] = {}
    by_start: dict[date, list[tuple[date, float]]] = defaultdict(list)
    for (start, end), v in periods.items():
        days = (end - start).days
        if Q_DAYS[0] <= days <= Q_DAYS[1]:
            out[end] = v
        if Q_DAYS[0] <= days <= 380:
            by_start[start].append((end, v))
    for cum in by_start.values():
        cum.sort()
        for (e1, v1), (e2, v2) in zip(cum, cum[1:]):
            if Q_DAYS[0] <= (e2 - e1).days <= Q_DAYS[1] and e2 not in out:
                out[e2] = v2 - v1
    # 只披露单季、不披露累计数的公司：第四季度 = 全年 − 前三个季度
    for (start, end), v in periods.items():
        if 340 <= (end - start).days <= 390 and end not in out:
            inside = [x for d, x in out.items() if start < d < end]
            if len(inside) == 3:
                out[end] = v - sum(inside)
    return dict(sorted(out.items()))


def quarterly_instant(facts: dict, tag: str) -> dict[date, float]:
    node = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not node:
        return {}
    return {end: v for (_, end), v in sorted(_latest(node, instant=True).items(), key=lambda kv: kv[0][1])}


def calendar_quarter(end: date) -> pd.Period:
    """按季度中点归到日历季度：英伟达 4 月底结束的季度（2–4 月）算第一季度。"""
    return pd.Period(pd.Timestamp(end) - pd.Timedelta(days=45), freq="Q")


def build_quarterly(facts: dict, items: tuple[str, ...] = ITEMS) -> pd.DataFrame:
    """行是季度（按季末日期），列是标准科目，单位美元。另有 cal_q 列（日历季度）。"""
    cache: dict[tuple[str, bool], dict[date, float]] = {}

    def series(tag: str, instant: bool) -> dict[date, float]:
        if (tag, instant) not in cache:
            cache[(tag, instant)] = (quarterly_instant if instant else quarterly_flow)(facts, tag)
        return cache[(tag, instant)]

    def alt_series(alt: tuple[str, ...], instant: bool) -> dict[date, float]:
        first = series(alt[0].lstrip("-"), instant)
        out = {}
        for d, v in first.items():
            total = v
            for tag in alt[1:]:
                x = _match_date(series(tag.lstrip("-"), instant), d)
                if x is not None:
                    total += -x if tag.startswith("-") else x
            out[d] = total
        return out

    per_item: dict[str, dict[date, float]] = {}
    for item in items:
        instant, alts = CONCEPTS[item]
        cands = [alt_series(a, instant) for a in alts]
        dates = sorted({d for c in cands for d in c})
        chosen: dict[date, float] = {}
        for d in dates:
            vals = [c[d] for c in cands if d in c]
            chosen[d] = max(vals, key=abs) if item in PICK_LARGEST else vals[0]
        per_item[item] = chosen

    master = sorted(per_item.get("revenue", {}))
    if not master:
        return pd.DataFrame(columns=list(items) + ["cal_q"])
    rows = {d: {item: _match_date(per_item[item], d) for item in items} for d in master}
    q = pd.DataFrame.from_dict(rows, orient="index").astype(float)
    q.index = pd.to_datetime(q.index)
    q.index.name = "quarter_end"
    if {"revenue", "cogs", "gross_profit"} <= set(q.columns):
        q["gross_profit"] = q["gross_profit"].fillna(q["revenue"] - q["cogs"])
        q["cogs"] = q["cogs"].fillna(q["revenue"] - q["gross_profit"])
    q["cal_q"] = [calendar_quarter(d.date()) for d in q.index]
    # 季度之间必须连续（约 91 天），否则差分没有意义；只保留最后一段连续的季度
    gaps = q.index.to_series().diff().dt.days
    breaks = gaps[(gaps < Q_DAYS[0]) | (gaps > Q_DAYS[1])].index
    if len(breaks):
        q = q[q.index >= breaks[-1]]
    return q
