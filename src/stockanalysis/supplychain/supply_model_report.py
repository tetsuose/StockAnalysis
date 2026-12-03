"""第一性原理供给模型的输出：Markdown 报告和页面用的 JSON 文件。

stockanalysis supply-model → reports/supplychain/NVDA_supply_model.md
                             reports/supplychain/supply_model/*.json（每个文件 {rows, meta}，meta 带模型代码）
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import supply_model as smod
from .inputs import Dataset, load_sources
from .nvidia import CENTER, Nvidia
from .render import _n, _p, _table
from .supply_model import SupplyModel, summarize

STAGE_NOTE = {
    "逻辑晶圆（N3，Rubin）": "英伟达拿到的 N3 晶圆 × 每片能切出的好晶粒 ÷ 2",
    "逻辑晶圆（4NP，B300）": "英伟达拿到的 4NP 晶圆 × 每片能切出的好晶粒 ÷ 2",
    "CoWoS 封装": "CoWoS 全年产能 × 有效比例 × 英伟达份额 × 每片封装颗数 × 良率",
    "HBM 总量": "全行业 HBM × 英伟达份额 ÷ 每颗 288 GB",
    "HBM4（Rubin）": "其中 HBM4 只能给 Rubin",
    "ABF 载板": "全行业 AI 载板 × 英伟达份额 ÷ 每颗用量（Rubin 1.33）",
    "整机组装": "NVL72 机柜数 × 72 ÷ 装进机柜的比例",
}


def build(ds: Dataset, n: int = 20000) -> dict:
    sm = SupplyModel(ds)
    sim = sm.simulate(n=n)
    s = summarize(sim)
    t = sm.tornado()
    m = Nvidia(ds)
    center = m.scenarios()[CENTER].eps
    return {"sm": sm, "sim": sim, "s": s, "t": t, "consensus": m.cons_eps, "center": center}


def _meta(code_path: Path) -> list[dict]:
    return [{"label": "supply_model.py", "value": code_path.read_text(), "type": "code", "lang": "python"},
            {"label": "输入", "value": "data/supplychain/nvda_supply_model.toml（低 / 中 / 高）；"
                                     "data/supplychain/nvda.toml（需求颗数、单价、成本）"},
            {"label": "抽样", "value": "三角分布，2 万次，随机种子 20261203"}]


def json_files(r: dict) -> dict[str, dict]:
    s, t, sim, sm = r["s"], r["t"], r["sim"], r["sm"]
    meta = _meta(Path(smod.__file__))
    stages = []
    for k, q in s["ceil"].items():
        stages.append({"stage": k, "p10": round(q[10], 3), "p50": round(q[50], 3), "p90": round(q[90], 3),
                       "mode": round(q["mode"], 3), "binding_share": round(s["binding_share"].get(k, 0.0), 4),
                       "how": STAGE_NOTE[k]})
    top = max(s["binding_share"], key=s["binding_share"].get)
    summary = [{
        "eps_p10": round(s["eps"][10], 2), "eps_p50": round(s["eps"][50], 2), "eps_p90": round(s["eps"][90], 2),
        "units_p10": round(s["units"][10], 2), "units_p50": round(s["units"][50], 2), "units_p90": round(s["units"][90], 2),
        "rev_p50": round(s["rev"][50], 1), "demand_units": round(s["demand"]["total"], 2),
        "fill_p50": round(s["units"][50] / s["demand"]["total"], 3),
        "eps_full_demand": round(s["eps_full_demand"], 2), "demand_met_share": round(s["demand_met_share"], 3),
        "binding_top": top, "binding_top_share": round(s["binding_share"][top], 3),
        "consensus_eps": round(r["consensus"], 2), "scenario_center_eps": round(r["center"], 2),
        "draws": s["n"],
    }]
    base_eps = t.attrs["base_eps"]
    tornado = [{"label": row.label, "stage": row.stage, "kind": row.kind, "base_eps": round(base_eps, 2),
                "eps_low": round(row.eps_low, 2), "eps_high": round(row.eps_high, 2),
                "units_low": round(row.units_low, 2), "units_high": round(row.units_high, 2),
                "swing": round(row.swing, 3),
                "low": sm.vars[row.key].low, "high": sm.vars[row.key].high, "unit": sm.vars[row.key].unit}
               for row in t.itertuples()]
    hist = [{"lo": round(b["lo"], 2), "hi": round(b["hi"], 2), "share": round(b["share"], 4)} for b in s["eps_hist"]]
    variables = [{"stage": v.stage, "label": v.label, "unit": v.unit, "low": v.low, "mode": v.mode, "high": v.high,
                  "kind": v.kind, "src": "、".join(v.src), "note": v.note} for v in sm.vars.values()]
    tornado_meta = meta + [{"label": "基准", "value": f"所有变量取中间值时每股盈利 {base_eps:.2f}"}]
    return {"summary.json": {"rows": summary, "meta": meta},
            "stages.json": {"rows": stages, "meta": meta},
            "tornado.json": {"rows": tornado, "meta": tornado_meta},
            "eps_hist.json": {"rows": hist, "meta": meta},
            "variables.json": {"rows": variables, "meta": [{"label": "文件", "value": "data/supplychain/nvda_supply_model.toml"}]}}


def write_json(r: dict, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, body in json_files(r).items():
        p = out_dir / name
        p.write_text(json.dumps(body, ensure_ascii=False, indent=1))
        paths.append(p)
    return paths


def render_markdown(r: dict, today: date | None = None) -> str:
    today = today or date.today()
    s, t, sm = r["s"], r["t"], r["sm"]
    sources = load_sources()
    d = s["demand"]
    out = ["# 英伟达 2027 年供给：第一性原理模型", "",
           f"- 生成日期：{today}；模型：`src/stockanalysis/supplychain/supply_model.py`；"
           "输入：`data/supplychain/nvda_supply_model.toml`（每个变量 低 / 中 / 高）",
           f"- 需求固定为公司计划：B300 {d['b300']:.2f}、Rubin {d['rubin']:.2f}，合计 {d['total']:.2f} 百万颗（2028 财年收入约增长 75%）",
           f"- 三角分布抽样 {s['n']:,} 次。价格和成本取中心值（Rubin 每颗收入是 B300 的 2.0 倍、涨价 15%、成本中档），"
           "所以每股盈利的分布只反映供给的不确定性。不构成投资建议。", "",
           "## 结论", "",
           f"- 最先卡住的几乎总是 ABF 载板（{_p(s['binding_share'].get('ABF 载板', 0))} 的抽样）；"
           f"供给全部够用、需求能全部满足的只有 {_p(s['demand_met_share'])}。",
           f"- 出货颗数 P10 / P50 / P90：{s['units'][10]:.2f} / {s['units'][50]:.2f} / {s['units'][90]:.2f} 百万颗，"
           f"中位数是计划的 {_p(s['units'][50] / d['total'])}。",
           f"- 2028 财年每股盈利 P10 / P50 / P90：{s['eps'][10]:.2f} / {s['eps'][50]:.2f} / {s['eps'][90]:.2f}；"
           f"需求全部满足时 {s['eps_full_demand']:.2f}，一致预期 {r['consensus']:.2f}，原情景中心 {r['center']:.2f}。",
           "- 只有三个变量会改变结果：全行业 AI 载板供给、英伟达拿到的载板份额、每颗 Rubin 用多少载板。"
           "其他 18 个变量各自取低值或高值，结果都不变，因为载板先卡住。", "",
           "## 各环节能支持的 GPU 颗数（百万颗，按计划的 B300 / Rubin 结构）", ""]
    rows = []
    for k, q in sorted(s["ceil"].items(), key=lambda kv: kv[1][50]):
        rows.append([k, _n(q[10], 2), _n(q[50], 2), _n(q[90], 2), _p(s["binding_share"].get(k, 0.0)), STAGE_NOTE[k]])
    out += _table(["环节", "P10", "P50", "P90", "最先卡住的比例", "怎么算"], rows, right={1, 2, 3, 4})
    out += ["", f"计划需求合计 {d['total']:.2f}。上限低于它的环节会卡住出货。", "",
            "## 只改一个变量（其他取中间值）", "",
            f"所有变量取中间值时，每股盈利 {t.attrs['base_eps']:.2f}，出货 {t.attrs['base_units']:.2f} 百万颗。", ""]
    trows = [[row.label, f"{row.eps_low:.2f}", f"{row.eps_high:.2f}", f"{row.units_low:.2f}", f"{row.units_high:.2f}"]
             for row in t.itertuples() if row.swing > 1e-9]
    out += _table(["变量", "取低值时每股盈利", "取高值时每股盈利", "取低值时出货", "取高值时出货"], trows)
    zero = [row.label for row in t.itertuples() if row.swing <= 1e-9]
    out += ["", f"其余 {len(zero)} 个变量单独取低值或高值时结果不变：{'、'.join(zero)}。", "",
            "## 输入变量", "",
            "kind：数据 = 有具名来源的单个数；数据区间 = 区间来自具名来源的数；估计 = 找不到数据支撑，本仓库给的 best guess 区间。", ""]
    vrows = [[v.stage, v.label, v.unit, _g(v.low), _g(v.mode), _g(v.high), v.kind, "、".join(v.src), v.note]
             for v in sm.vars.values()]
    out += _table(["环节", "变量", "单位", "低", "中", "高", "kind", "来源", "理由"], vrows, right={3, 4, 5})
    out += ["", "## 算法", "", "```", (smod.__doc__ or "").strip(), "```", "",
            "## 来源", ""]
    ids = sorted({sid for v in sm.vars.values() for sid in v.src})
    for sid in ids:
        src = sources[sid]
        url = f" {src['url']}" if src.get("url") else ""
        out.append(f"- `{sid}`：{src['title']}（{src['date']}，{src['basis']}）{url}")
    out.append("")
    return "\n".join(out)


def _g(x: float) -> str:
    return f"{x:,.0f}" if x >= 100 else f"{x:g}"
