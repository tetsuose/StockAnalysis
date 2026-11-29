"""命令行。

uv run stockanalysis report AAPL KO   单公司报告 → reports/<TICKER>.md
uv run stockanalysis panel            用 SEC 批量包构建全市场面板
uv run stockanalysis market           全市场基准报告 → reports/market_benchmark.md
uv run stockanalysis forecast         净利润样本外预测 → reports/earnings_forecast.md
uv run stockanalysis chain NVDA       半导体产业链 + 重点公司 → reports/semiconductor_chain.md
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .data import sec, xbrl
from .report import render, render_forecast, render_market
from .statements import build_statements
from .universe import PANEL, build_all, load_panel

REPORTS = Path(__file__).resolve().parents[2] / "reports"


def analyze(ticker: str, out_dir: Path = REPORTS, panel=None) -> Path:
    cik = sec.ticker_to_cik(ticker)
    facts, notes = xbrl.fill_missing_annuals(cik, sec.company_facts(cik))
    st = build_statements(facts)
    sub = sec.submissions(cik)
    sic = int(sub["sic"]) if sub.get("sic") else None
    md = render(st, sic=sic, sic_desc=sub.get("sicDescription", ""), panel=panel, notes=notes)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ticker.upper()}.md"
    path.write_text(md)
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="用 SEC 10-K 数据做公司基本面分析")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report", help="单公司报告")
    r.add_argument("tickers", nargs="+")
    r.add_argument("--out", type=Path, default=REPORTS)
    p = sub.add_parser("panel", help="构建全市场面板")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--keep-submissions-zip", action="store_true")
    sub.add_parser("forecast", help="净利润样本外预测检验")
    c = sub.add_parser("chain", help="半导体产业链报告")
    c.add_argument("focus", nargs="?", default="NVDA")
    c.add_argument("--out", type=Path, default=REPORTS)
    m = sub.add_parser("market", help="全市场基准报告")
    m.add_argument("--out", type=Path, default=REPORTS)
    args = ap.parse_args()

    if args.cmd == "report":
        panel = load_panel() if PANEL.exists() else None
        if panel is None:
            print("提示：没有全市场面板，报告里不含市场和行业比较。先运行 stockanalysis panel。")
        for tk in args.tickers:
            print(analyze(tk, args.out, panel))
    elif args.cmd == "panel":
        build_all(workers=args.workers, delete_submissions_zip=not args.keep_submissions_zip)
    elif args.cmd == "forecast":
        from . import forecast as fc
        res = fc.run_oos(fc.build_features(load_panel()))
        REPORTS.mkdir(parents=True, exist_ok=True)
        path = REPORTS / "earnings_forecast.md"
        path.write_text(render_forecast(res))
        print(path)
    elif args.cmd == "chain":
        from . import supply_chain as sc
        from .chain_report import render_chain
        firms, failed = sc.load_chain()
        focus = args.focus.upper()
        if focus not in firms:
            raise SystemExit(f"{focus} 不在产业链样本里（见 supply_chain.SEGMENTS）")
        disc = sc.disclosures(firms[focus].st.cik)
        inv, dist = sc.inventory_signal_test(load_panel()) if PANEL.exists() else (None, None)
        if inv is None:
            print("提示：没有全市场面板，跳过存货信号的全市场复验。")
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / "semiconductor_chain.md"
        path.write_text(render_chain(firms, focus, disc, inv, failed, dist))
        print(path)
    elif args.cmd == "market":
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / "market_benchmark.md"
        path.write_text(render_market(load_panel()))
        print(path)


if __name__ == "__main__":
    main()
