"""命令行：uv run stockanalysis AAPL KO ... → reports/<TICKER>.md"""

from __future__ import annotations

import argparse
from pathlib import Path

from .data import sec
from .report import render
from .statements import build_statements

REPORTS = Path(__file__).resolve().parents[2] / "reports"


def analyze(ticker: str, out_dir: Path = REPORTS) -> Path:
    cik = sec.ticker_to_cik(ticker)
    st = build_statements(sec.company_facts(cik))
    sub = sec.submissions(cik)
    sic = int(sub["sic"]) if sub.get("sic") else None
    md = render(st, sic=sic, sic_desc=sub.get("sicDescription", ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ticker.upper()}.md"
    path.write_text(md)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="用 SEC 10-K 数据做公司基本面分析")
    ap.add_argument("tickers", nargs="+")
    ap.add_argument("--out", type=Path, default=REPORTS)
    args = ap.parse_args()
    for tk in args.tickers:
        print(analyze(tk, args.out))


if __name__ == "__main__":
    main()
