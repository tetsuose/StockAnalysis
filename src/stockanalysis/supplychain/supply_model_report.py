"""第一性原理供给模型的输出：Markdown 报告和页面用的 JSON 文件。

stockanalysis supply-model → reports/supplychain/NVDA_supply_model.md
                             reports/supplychain/supply_model/*.json（每个文件 {rows, meta}，meta 带模型代码）
"""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

from . import supply_model as smod
from .inputs import DATA, Dataset, load_sources
from .nvidia import CENTER, Nvidia
from .render import _n, _p, _table
from .supply_model import SupplyModel, summarize

STAGE_NOTE = {
    "逻辑晶圆（N3，Rubin）": "英伟达拿到的 N3 晶圆 × 每片能切出的好晶粒 ÷ 2",
    "逻辑晶圆（4NP，B300）": "英伟达拿到的 4NP 晶圆 × 每片能切出的好晶粒 ÷ 2",
    "CoWoS 封装": "英伟达 GPU 用的 CoWoS-L 片数 × 每片良品封装数（几何）× 校准系数 × 备料时差",
    "HBM 总量": "英伟达按计划需要的 HBM × 全行业满足率 × 优先系数 ÷ 每颗 288 GB",
    "HBM4（Rubin）": "其中 HBM4 只能给 Rubin",
    "ABF 载板": "英伟达按计划需要的载板 × (1 − 全行业短缺比例) × 优先系数 ÷ 每颗用量",
    "整机组装": "NVL72 机柜数 × 72 ÷ 装进机柜的比例",
}


BUYERS = ("英伟达", "谷歌 TPU 系", "AMD", "亚马逊", "华为", "其他")


def _read_csv(name: str) -> list[dict]:
    with (DATA / name).open(newline="") as f:
        return list(csv.DictReader(f))


def share_rows() -> list[dict]:
    """各级（CoWoS、HBM、加速器颗数）历年按买家的份额。"""
    rows = []
    for r in _read_csv("allocation_shares.csv"):
        rows.append({"tier": r["tier"], "year": int(r["year"]), "buyer": r["buyer"], "share": float(r["share"]),
                     "type": r["type"], "source": r["source"], "note": r["note"],
                     "key": f"{r['tier']}|{r['year']}|{r['buyer']}"})
    return rows


def backtest_rows(m: Nvidia) -> list[dict]:
    """历年：英伟达 CoWoS 片数 × 出货颗数 → 每片实际封装颗数；SEC 算力收入 ÷ 颗数 → 每颗收入。

    每片颗数再拆成三项相乘（逐层核对，reconcile.py）：
      几何 = 出货颗数 ÷ 按出货算的 CoWoS 用量（Epoch 的每片位置数 × 封装良率，按当年芯片结构加权）
      时差 = 按出货算的用量 ÷ Epoch 按消耗季度记的用量（当年封的有一部分在下一年初才出货）
      校准 = Epoch 按消耗记的用量 ÷ 券商片数
    2026 年没有 Epoch 按消耗的数，只给时差 × 校准的乘积。
    """
    from . import reconcile as rc
    chips, mix, ep = rc.load_chips(), rc.load_mix(), rc.epoch_usage()
    out = []
    for r in _read_csv("backtest_history.csv"):
        y = int(r["year"])
        wl, wm, wh = (float(r[k]) for k in ("nvda_cowos_kw_low", "nvda_cowos_kw_mid", "nvda_cowos_kw_high"))
        ul, um, uh = (float(r[k]) for k in ("units_low", "units_mid", "units_high"))
        rev = float(r["compute_rev_bn"]) if r["compute_rev_bn"] else None
        geo = timing = calib = None
        if (y, "英伟达") in mix:
            c = rc.content(y, "英伟达", chips, mix)
            sales_w = rc.cowos_bottomup(um, c)
            geo = um * 1000 / sales_w
            e = ep.get((y, "英伟达"), {}).get("CoWoS")
            if e:
                timing, calib = sales_w / e, e / wm
        out.append({"year": y, "fiscal_year": r["fiscal_year"],
                    "wafers_k": wm, "units_m": um,
                    "ppw_low": round(ul / wh * 1000, 1), "ppw_mid": round(um / wm * 1000, 1),
                    "ppw_high": round(uh / wl * 1000, 1),
                    "geo": round(geo, 1) if geo else None,
                    "timing": round(timing, 2) if timing else None,
                    "calib": round(calib, 2) if calib else None,
                    "timing_calib": round(um * 1000 / geo / wm, 2) if geo else None,
                    "compute_rev_bn": rev,
                    "rev_per_gpu_k_low": round(rev / uh, 1) if rev else None,
                    "rev_per_gpu_k_mid": round(rev / um, 1) if rev else None,
                    "rev_per_gpu_k_high": round(rev / ul, 1) if rev else None,
                    "model_ppw_b300": None, "model_ppw_rubin": None, "v41_asp_b300_k": round(m.asp_b300, 2),
                    "basis": f"{r['cowos_basis']}；出货：{r['units_basis']}", "note": r["note"]})
    return out


def build(ds: Dataset, n: int = 20000) -> dict:
    sm = SupplyModel(ds)
    sim = sm.simulate(n=n)
    s = summarize(sim)
    t = sm.tornado()
    m = Nvidia(ds)
    center = m.scenarios()[CENTER].eps
    bt = backtest_rows(m)
    pb, pr = smod.cowos_ppw(sm.mode_inputs())
    for row in bt:
        row["model_ppw_b300"], row["model_ppw_rubin"] = round(float(pb), 1), round(float(pr), 1)
    return {"sm": sm, "sim": sim, "s": s, "t": t, "consensus": m.cons_eps, "center": center,
            "shares": share_rows(), "backtest": bt}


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
    bt_meta = [{"label": "输入", "value": "data/supplychain/backtest_history.csv（CoWoS 片数：券商估计；出货：Epoch AI；"
                                         "算力收入：英伟达 10-K 的 XBRL 平台拆分）"},
               {"label": "算法", "value": "每片颗数 = 出货 ÷ CoWoS 片数（低 = 出货低 ÷ 片数高）；每颗收入 = 算力收入 ÷ 出货"}]
    return {"shares.json": {"rows": r["shares"], "meta": [{"label": "文件", "value": "data/supplychain/allocation_shares.csv"}]},
            "backtest.json": {"rows": r["backtest"], "meta": bt_meta},
            "summary.json": {"rows": summary, "meta": meta},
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
    top = max(s["binding_share"], key=s["binding_share"].get)
    moving = [row.label for row in t.itertuples() if row.swing > 1e-9]
    flat = [row.label for row in t.itertuples() if row.swing <= 1e-9]
    out = ["# 英伟达 2027 年供给：第一性原理模型", "",
           f"- 生成日期：{today}；模型：`src/stockanalysis/supplychain/supply_model.py`；"
           "输入：`data/supplychain/nvda_supply_model.toml`（每个变量 低 / 中 / 高）",
           f"- 需求固定为公司计划：B300 {d['b300']:.2f}、Rubin {d['rubin']:.2f}，合计 {d['total']:.2f} 百万颗（2028 财年收入约增长 75%）",
           f"- 三角分布抽样 {s['n']:,} 次。价格和成本取中心值（Rubin 每颗收入是 B300 的 2.0 倍、涨价 15%、成本中档），"
           "所以每股盈利的分布只反映供给的不确定性。不构成投资建议。", "",
           "## 结论", "",
           f"- 最常最先卡住出货的是 {top}（{_p(s['binding_share'][top])} 的抽样）；供给全部够用、需求能全部满足的占 "
           f"{_p(s['demand_met_share'], 2)}。",
           f"- 出货颗数 P10 / P50 / P90：{s['units'][10]:.2f} / {s['units'][50]:.2f} / {s['units'][90]:.2f} 百万颗，"
           f"中位数是计划的 {_p(s['units'][50] / d['total'])}。",
           f"- 2028 财年每股盈利 P10 / P50 / P90：{s['eps'][10]:.2f} / {s['eps'][50]:.2f} / {s['eps'][90]:.2f}；"
           f"需求全部满足时 {s['eps_full_demand']:.2f}，一致预期 {r['consensus']:.2f}，原情景中心 {r['center']:.2f}。",
           "- 第二、第三紧的环节离计划需求也不远：" + "；".join(
               f"{k} 中位数 {q[50]:.2f}" for k, q in sorted(s["ceil"].items(), key=lambda kv: kv[1][50])[1:3]) + "。",
           f"- 所有变量取中间值时，单独改一个变量能改变结果的只有：{'、'.join(moving)}。其余 {len(flat)} 个变量单独变化时结果不变，"
           "因为最紧的环节先卡住。", "",
           "## 各环节能支持的 GPU 颗数（百万颗，按计划的 B300 / Rubin 结构）", ""]
    rows = []
    for k, q in sorted(s["ceil"].items(), key=lambda kv: kv[1][50]):
        rows.append([k, _n(q[10], 2), _n(q[50], 2), _n(q[90], 2), _p(s["binding_share"].get(k, 0.0)), STAGE_NOTE[k]])
    out += _table(["环节", "P10", "P50", "P90", "最先卡住的比例", "怎么算"], rows, right={1, 2, 3, 4})
    out += ["", f"计划需求合计 {d['total']:.2f}。上限低于它的环节会卡住出货。", ""]
    out += _history_md(r)
    out += [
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


def _history_md(r: dict) -> list[str]:
    out = ["## 历年谁拿走了产能（按买家的份额）", "",
           "CoWoS 和 HBM 是按买家拆分的需求或分配估计，加速器颗数来自 Epoch AI。谷歌 TPU 系在 CoWoS 一栏是博通和联发科代工的量，"
           "博通还包括 Meta 等；亚马逊在 CoWoS 一栏 2025 年是 Marvell（也做微软的芯片）。", ""]
    tiers = {}
    for row in r["shares"]:
        tiers.setdefault((row["tier"], row["year"]), {})[row["buyer"]] = row
    rows = []
    for (tier, year), b in tiers.items():
        src = next(iter(b.values()))
        rows.append([tier, str(year), src["type"]] + [_p(b[x]["share"], 0) if x in b else "—" for x in BUYERS] + [src["source"]])
    out += _table(["环节", "年份", "类型"] + list(BUYERS) + ["来源"], rows, right=set(range(3, 3 + len(BUYERS))))
    out += ["", "- 英伟达的份额在 2025 年见顶：CoWoS 约 63%，HBM 约 68%（第四季度超过 75%）。",
            "- 2027 年的预测里，英伟达的用量还在增长，但份额下降：CoWoS 约 46%，HBM 约 36%。谷歌 TPU 和 AMD 的需求涨得更快。",
            "- 历史份额不能直接外推到 2027 年：HBM 的份额变化来自谷歌 TPU v8 一次性放量，是需求一侧的跳变。"
            "所以模型里 HBM 和载板用\"英伟达自己的需求 × 全行业满足率 × 优先系数\"，不直接用份额。", "",
            "## 历史回测：产能 × 每片颗数能不能对上实际出货", ""]
    rows = []
    for b in r["backtest"]:
        rows.append([str(b["year"]), b["fiscal_year"], _n(b["wafers_k"], 0), _n(b["units_m"], 2),
                     f"{b['ppw_mid']:.1f}（{b['ppw_low']:.1f}–{b['ppw_high']:.1f}）",
                     _n(b["geo"], 1), _n(b["timing"], 2), _n(b["calib"], 2),
                     "—" if b["rev_per_gpu_k_mid"] is None else f"{b['rev_per_gpu_k_mid']:.1f}（{b['rev_per_gpu_k_low']:.1f}–{b['rev_per_gpu_k_high']:.1f}）",
                     b["note"]])
    out += _table(["年份", "英伟达财年", "英伟达 CoWoS（千片）", "出货（百万颗）", "每片实际封装颗数", "几何", "时差", "校准",
                   "每颗算力收入（千美元）", "说明"], rows, right={2, 3, 5, 6, 7})
    b0 = r["backtest"][0]
    b25 = next(b for b in r["backtest"] if b["year"] == 2025)
    b26 = next(b for b in r["backtest"] if b["year"] == 2026)
    sm = r["sm"]
    v = sm.vars
    from .reconcile import load_units, units_range
    hi26 = units_range(2026, "英伟达", load_units())["high"]
    out += ["",
            f"- 每片实际封装颗数 = 几何 × 时差 × 校准。2025 年：{b25['geo']:.1f} × {b25['timing']:.2f} × {b25['calib']:.2f} ≈ {b25['ppw_mid']:.1f}。"
            "几何是 Epoch 按中介层面积算的每片位置数 × 封装良率（按当年芯片结构加权）；时差是\"按出货算的用量 ÷ Epoch 按消耗季度记的用量\""
            "（芯片出货前 8–10 周就要封装，爬坡时当年封的有一部分在下一年初才出货）；校准是\"Epoch 按消耗的用量 ÷ 券商片数\"。",
            f"- 2026 年 Epoch 还没有按消耗的数，只能看时差 × 校准的乘积：出货按摩根士丹利 {b26['units_m']:.1f} 百万颗是 {b26['timing_calib']:.2f}，"
            f"按 DIGITIMES {hi26:.1f} 百万颗是 {b26['timing_calib'] * hi26 / b26['units_m']:.2f}。模型取的乘积是 "
            f"{v['cowos_calib'].mode * v['cowos_timing'].mode:.2f}，在这两个数之间。",
            f"- 模型 2027 年：B300 几何 {v['cowos_geo_b300'].mode:g}、Rubin {v['cowos_geo_rubin'].mode:g}，校准 {v['cowos_calib'].mode:g}（2024、2025 年的平均），"
            f"时差 {v['cowos_timing'].mode:g}（2027 年增长比 2025 年慢，取在 0.73 和 1 之间）。相乘后 B300 每片 {b0['model_ppw_b300']:g} 颗、"
            f"Rubin {b0['model_ppw_rubin']:g} 颗。上一版直接取 B300 10、Rubin 7.5；Rubin 按 Epoch 的几何（每片 9 个位置）算更少。",
            f"- 情景里 B300 每颗算力收入按 {b0['v41_asp_b300_k']:.2f} 千美元（v4.1 反推），2025 年实际平均约 36 千美元，"
            "2026 年粗算约 44 千美元。算力收入里还有 CPU 和整机部件，2026 年出货只到第三季度，所以这只是提示：单价可能偏高。"
            "单价偏高时，做到 75% 增长需要更多颗数，供给缺口会更大。", ""]
    return out


def _g(x: float) -> str:
    return f"{x:,.0f}" if x >= 100 else f"{x:g}"
