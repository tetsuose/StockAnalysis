"""SEC EDGAR 数据下载（免费接口，带本地缓存）。

接口文档：https://www.sec.gov/search-filings/edgar-application-programming-interfaces
SEC 要求请求头带 User-Agent。用环境变量 SEC_USER_AGENT 覆盖默认值。
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from pathlib import Path

DEFAULT_CACHE = Path(__file__).resolve().parents[3] / "data" / "raw" / "sec"
DEFAULT_USER_AGENT = "StockAnalysis research contact@example.com"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"


def _get_json(url: str, path: Path, max_age_days: float) -> dict:
    if path.exists() and (time.time() - path.stat().st_mtime) < max_age_days * 86400:
        return json.loads(path.read_text())
    ua = os.environ.get("SEC_USER_AGENT", DEFAULT_USER_AGENT)
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    time.sleep(0.15)  # SEC 限速 10 次/秒
    return json.loads(body)


def ticker_to_cik(ticker: str, cache: Path = DEFAULT_CACHE) -> int:
    data = _get_json(TICKERS_URL, cache / "company_tickers.json", max_age_days=7)
    t = ticker.upper().replace(".", "-")
    for row in data.values():
        if row["ticker"].upper() == t:
            return int(row["cik_str"])
    raise KeyError(f"SEC 代码表里找不到 ticker: {ticker}")


def company_facts(cik: int, cache: Path = DEFAULT_CACHE, max_age_days: float = 1) -> dict:
    return _get_json(FACTS_URL.format(cik=cik), cache / f"CIK{cik:010d}.json", max_age_days)


def submissions(cik: int, cache: Path = DEFAULT_CACHE, max_age_days: float = 7) -> dict:
    return _get_json(SUBMISSIONS_URL.format(cik=cik), cache / f"submissions_CIK{cik:010d}.json", max_age_days)
