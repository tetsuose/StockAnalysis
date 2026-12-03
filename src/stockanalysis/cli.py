"""命令行。

uv run stockanalysis report AAPL KO       单公司报告 → reports/<TICKER>.md
uv run stockanalysis panel                用 SEC 批量包构建全市场面板
uv run stockanalysis market               全市场基准报告 → reports/market_benchmark.md
uv run stockanalysis forecast             净利润样本外预测 → reports/earnings_forecast.md
uv run stockanalysis chain NVDA           半导体产业链（SEC 历史数据）+ 重点公司 → reports/semiconductor_chain.md
uv run stockanalysis supplychain NVDA MU SNDK
                                          供应链约束下的经营与盈利情景 → reports/supplychain/<TICKER>.md
uv run stockanalysis implied-price NVDA MU SNDK
                                          不变倍数下的隐含股价（派生输出）→ reports/supplychain/implied_price.md
uv run stockanalysis supply-model
                                          英伟达 2027 年供给的第一性原理模型 → reports/supplychain/NVDA_supply_model.md
uv run stockanalysis reconcile            AI 加速器出货、HBM、CoWoS、载板逐层核对 → reports/supplychain/reconcile.md
uv run stockanalysis template --demand-growth 0.5
                                          英伟达联动模板：需求、供给、分配 → 颗数 → 利润 → reports/supplychain/NVDA_template.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .data import sec, xbrl
from .report import render, render_forecast, render_market
from .statements import build_statements
from .universe import PANEL, build_all, load_panel

REPORTS = Path(__file__).resolve().parents[2] / "reports"
SUPPLYCHAIN_REPORTS = REPORTS / "supplychain"


def analyze(ticker: str, out_dir: Path = REPORTS, panel=None) -> Path:
    from .supplychain.render import sec_section

    cik = sec.ticker_to_cik(ticker)
    facts, notes = xbrl.fill_missing_annuals(cik, sec.company_facts(cik))
    st = build_statements(facts)
    sub = sec.submissions(cik)
    sic = int(sub["sic"]) if sub.get("sic") else None
    extra = sec_section(ticker)   # 只有 data/supplychain 里有数据的公司才有，其余公司报告不变
    md = render(st, sic=sic, sic_desc=sub.get("sicDescription", ""), panel=panel, notes=notes,
                extra_sections=[extra] if extra else None)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ticker.upper()}.md"
    path.write_text(md)
    return path


def _check_supplychain_data() -> None:
    from .supplychain import DATASETS, inputs

    sources = inputs.load_sources()
    problems = inputs.validate_sources(sources)
    for name in sorted(set(DATASETS.values())):
        problems += inputs.validate(inputs.load(name), sources)
    if problems:
        sys.exit("data/supplychain 数据没有通过检查：\n" + "\n".join(f"- {p}" for p in problems))


def supplychain(tickers: list[str], out_dir: Path = SUPPLYCHAIN_REPORTS) -> tuple[list[Path], list[str]]:
    """生成供应链经营报告。返回 (写出的文件, 跳过的原因)。"""
    from .supplychain import render as sc
    from .supplychain.inputs import UnverifiedInputError

    _check_supplychain_data()
    out_dir.mkdir(parents=True, exist_ok=True)
    paths, skipped = [], []
    for tk in tickers:
        try:
            md = sc.render(tk)
        except UnverifiedInputError as e:
            skipped.append(f"跳过 {tk.upper()}：{e}")
            continue
        except KeyError as e:
            skipped.append(f"跳过 {tk.upper()}：{e.args[0]}")
            continue
        path = out_dir / f"{tk.upper()}.md"
        path.write_text(md)
        paths.append(path)
    return paths, skipped


def implied_price(tickers: list[str], out_dir: Path = SUPPLYCHAIN_REPORTS) -> Path:
    from .supplychain import REPORTABLE
    from .supplychain.inputs import load
    from .supplychain.render import render_implied

    _check_supplychain_data()
    bad = [t for t in tickers if t.upper() not in REPORTABLE]
    if bad:
        sys.exit(f"隐含股价只对 {', '.join(REPORTABLE)} 生成（{', '.join(bad)} 没有已核验的每股盈利情景）")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "implied_price.md"
    path.write_text(render_implied(load("nvda"), load("memory"), tuple(t.upper() for t in tickers)))
    return path


def template(args) -> Path:
    from dataclasses import replace

    from .supplychain.inputs import load
    from .supplychain.linked import Linked
    from .supplychain.linked_report import render_linked

    _check_supplychain_data()
    ds = load("nvda")
    L = Linked(ds)
    a = L.defaults(args.supply_basis)
    over = {k: getattr(args, k) for k in ("demand_growth", "rubin_rev_share", "priority", "rubin_ratio", "price_up",
                                          "abf_gap") if getattr(args, k) is not None}
    for k, attr in (("allocation", "allocation"), ("mix", "mix_rule"), ("cost", "cost_case")):
        if getattr(args, k):
            over[attr] = getattr(args, k)
    supply = {k: v for k, v in (("substrate", args.substrate_supply), ("hbm", args.hbm_supply),
                                ("cowos", args.cowos_supply)) if v is not None}
    a = replace(a, **over, supply_override=supply)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "NVDA_template.md"
    path.write_text(render_linked(ds, a))
    return path


def main() -> None:
    from .supplychain import REPORTABLE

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
    s = sub.add_parser("supplychain", help="行业供需与供应链约束下的经营与盈利情景（不涉及股价）")
    s.add_argument("tickers", nargs="*", default=list(REPORTABLE))
    s.add_argument("--out", type=Path, default=SUPPLYCHAIN_REPORTS)
    t = sub.add_parser("template", help="英伟达联动模板：只改需求（或供给），看颗数、收入和利润怎样变")
    t.add_argument("--demand-growth", type=float, help="需求：按公司计划口径的 2028 财年收入增长（折成颗数），默认 0.75（公司说法）")
    t.add_argument("--rubin-rev-share", type=float, help="Rubin 占算力需求金额，默认由 v4.1 推出（约 0.60）")
    t.add_argument("--allocation", choices=("fixed_share", "proportional"), help="短缺时的分配规则，默认 fixed_share")
    t.add_argument("--priority", type=float, help="英伟达满足率 ÷ 全行业满足率，默认由 v4.1 推出（约 1.04）")
    t.add_argument("--mix", choices=("rubin_first", "proportional"), help="产品结构规则，默认 rubin_first")
    t.add_argument("--rubin-ratio", type=float, help="Rubin 每颗收入 ÷ B300，默认 2.0")
    t.add_argument("--price-up", type=float, help="2027 年涨价，默认 0.15")
    t.add_argument("--cost", choices=("low", "center", "stress"), help="成本档，默认 center")
    t.add_argument("--supply-basis", choices=("public", "v41"), default="public",
                   help="供给口径：public = 公开产能（默认），v41 = 结构化模型 v4.1")
    t.add_argument("--abf-gap", type=float, help="公开口径的 2027 年载板短缺比例，默认 0.093（摩根士丹利，二手）")
    t.add_argument("--substrate-supply", type=float, help="直接指定 2027 年全行业载板供给（百万 B300 当量）")
    t.add_argument("--hbm-supply", type=float, help="直接指定 2027 年全行业 HBM 供给（十亿 Gb）")
    t.add_argument("--cowos-supply", type=float, help="直接指定 2027 年全行业 CoWoS 供给（千片）")
    t.add_argument("--out", type=Path, default=SUPPLYCHAIN_REPORTS)
    smp = sub.add_parser("supply-model", help="英伟达 2027 年供给的第一性原理模型（区间抽样）")
    smp.add_argument("--out", type=Path, default=SUPPLYCHAIN_REPORTS)
    rcp = sub.add_parser("reconcile", help="AI 加速器出货、HBM、CoWoS、载板按买家逐层核对（2024–2027）")
    rcp.add_argument("--out", type=Path, default=SUPPLYCHAIN_REPORTS)
    ip = sub.add_parser("implied-price", help="不变倍数下的隐含股价（派生输出，单独报告）")
    ip.add_argument("tickers", nargs="*", default=list(REPORTABLE))
    ip.add_argument("--out", type=Path, default=SUPPLYCHAIN_REPORTS)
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
        latest = load_panel()
        res = fc.run_oos(fc.build_features(latest))     # 按披露日期截断（主结果）
        variants = {"旧做法：按财年筛选": fc.run_oos(fc.build_features(latest, timing="fiscal_year")),
                    "按披露日期截断": res}
        from .universe import PANEL_FIRST
        if PANEL_FIRST.exists():
            variants["按披露日期截断 + 首次披露口径"] = fc.run_oos(fc.build_features(load_panel("first")))
        REPORTS.mkdir(parents=True, exist_ok=True)
        path = REPORTS / "earnings_forecast.md"
        path.write_text(render_forecast(res, variants=variants))
        print(path)
    elif args.cmd == "chain":
        from . import chain as sc
        from .chain_report import render_chain
        firms, failed = sc.load_chain()
        focus = args.focus.upper()
        if focus not in firms:
            raise SystemExit(f"{focus} 不在产业链样本里（见 chain.SEGMENTS）")
        disc = sc.disclosures(firms[focus].st.cik)
        inv, dist = sc.inventory_signal_test(load_panel()) if PANEL.exists() else (None, None)
        if inv is None:
            print("提示：没有全市场面板，跳过存货信号的全市场复验。")
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / "semiconductor_chain.md"
        from .crosscheck import build_latest
        latest = build_latest(firms[focus])
        path.write_text(render_chain(firms, focus, disc, inv, failed, dist, latest))
        print(path)
    elif args.cmd == "market":
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / "market_benchmark.md"
        path.write_text(render_market(load_panel()))
        print(path)
    elif args.cmd == "supplychain":
        paths, skipped = supplychain(args.tickers, args.out)
        for path in paths:
            print(path)
        for msg in skipped:
            print(msg, file=sys.stderr)
        if skipped:
            sys.exit(1)
    elif args.cmd == "supply-model":
        from .supplychain import inputs as sci
        from .supplychain import supply_model as smod
        from .supplychain.supply_model_report import build, render_markdown, write_json

        _check_supplychain_data()
        problems = smod.validate_vars(smod.load_vars(), sci.load_sources())
        if problems:
            sys.exit("nvda_supply_model.toml 没有通过检查：\n" + "\n".join(f"- {p}" for p in problems))
        r = build(sci.load("nvda"))
        args.out.mkdir(parents=True, exist_ok=True)
        md = args.out / "NVDA_supply_model.md"
        md.write_text(render_markdown(r))
        print(md)
        for path in write_json(r, args.out / "supply_model"):
            print(path)
    elif args.cmd == "reconcile":
        from .supplychain.reconcile_report import build as rbuild
        from .supplychain.reconcile_report import render_markdown as rrender
        from .supplychain.reconcile_report import write_json as rwrite

        r = rbuild()
        args.out.mkdir(parents=True, exist_ok=True)
        md = args.out / "reconcile.md"
        md.write_text(rrender(r))
        print(md)
        for path in rwrite(r, args.out / "supply_model"):
            print(path)
    elif args.cmd == "template":
        print(template(args))
    elif args.cmd == "implied-price":
        print(implied_price(args.tickers, args.out))


if __name__ == "__main__":
    main()
