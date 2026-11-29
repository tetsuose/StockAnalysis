"""汇率：美联储 H.10 日度汇率（经 FRED 免费下载，无需 API key），带本地缓存。

只用来把外国公司的收入、利润换算成美元，便于和美国公司加总比较。
增长率和利润率用公司自己的报告货币计算，不受汇率影响。
"""

from __future__ import annotations

import io
import time
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

from . import sec

CACHE = sec.DEFAULT_CACHE.parent / "fred"
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"

# 货币 → (FRED 序列, 报价方向)。"per_usd"：1 美元换多少该货币；"usd_per"：1 单位该货币换多少美元。
SERIES = {
    "TWD": ("DEXTAUS", "per_usd"),
    "EUR": ("DEXUSEU", "usd_per"),
    "JPY": ("DEXJPUS", "per_usd"),
    "KRW": ("DEXKOUS", "per_usd"),
    "GBP": ("DEXUSUK", "usd_per"),
    "CNY": ("DEXCHUS", "per_usd"),
}


def daily(currency: str, cache: Path = CACHE, max_age_days: float = 7) -> pd.Series:
    """每单位该货币值多少美元，日度。"""
    series, quote = SERIES[currency]
    path = cache / f"{series}.csv"
    if not path.exists() or time.time() - path.stat().st_mtime > max_age_days * 86400:
        req = urllib.request.Request(URL.format(series=series), headers={"User-Agent": sec.DEFAULT_USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    df = pd.read_csv(io.BytesIO(path.read_bytes()), na_values=["."])
    s = pd.Series(df.iloc[:, 1].values, index=pd.to_datetime(df.iloc[:, 0])).dropna()
    return 1 / s if quote == "per_usd" else s


def usd_per_unit(currency: str, start: date, end: date, rates: pd.Series | None = None) -> float | None:
    """期间平均汇率（流量科目用）。美元返回 1。"""
    if currency == "USD":
        return 1.0
    s = daily(currency) if rates is None else rates
    w = s[(s.index >= pd.Timestamp(start)) & (s.index <= pd.Timestamp(end))]
    return float(w.mean()) if len(w) else None
