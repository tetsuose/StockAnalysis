"""逐层核对的输出：Markdown 报告和页面用的 JSON 文件。

stockanalysis reconcile → reports/supplychain/reconcile.md
                          reports/supplychain/supply_model/reconcile_*.json（页面读取）
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import reconcile as rc
from .reconcile import BUYERS
from .render import _n, _p, _table

GBIT_PER_GB = 8


def build() -> dict:
    return {"history": rc.history(), "packages": rc.packages(), "totals": rc.totals(),
            "residual": rc.residual(), "gens": rc.generations(), "substrate": rc.substrate(), "film": rc.film_check(),
            "chips": rc.load_chips(), "units": rc.load_units(), "evidence": rc.load_evidence()}


# ---------------------------------------------------------------- 推导出来的说明数字

def _ev(r: dict, key: str, period: str | None = None) -> float:
    rows = r["evidence"][key]
    return next(x for x in rows if period is None or x["period"] == period)["value"]


def _inv(r: dict, period: str) -> dict:
    """英伟达某个期末的原材料、在制品、成品（十亿美元），从 note 里读。"""
    row = next(x for x in r["evidence"]["nvda_inventory"] if x["period"] == period)
    parts = dict(p.strip().split(" ") for p in row["note"].split("、"))
    return {"total": row["value"], "raw": float(parts["原材料"]), "wip": float(parts["在制品"]), "fg": float(parts["成品"])}


def hbm_gap(r: dict) -> dict:
    """2024 年 HBM 对不上的部分，以及公开数能找到去向的上限（十亿 Gb）。"""
    h = {(x["year"], x["buyer"]): x for x in r["history"] if x["tier"] == "HBM"}
    t24, t25 = h[(2024, "全行业")], h[(2025, "全行业")]
    gap24 = t24["topdown"]["mid"] - t24["bottomup"]
    gap25 = (t25["topdown"]["low"] - t25["bottomup"], t25["topdown"]["mid"] - t25["bottomup"])
    asp24 = _ev(r, "hbm_asp_2024") * GBIT_PER_GB                     # 美元/GB
    a, b, c = _inv(r, "2024-01-28"), _inv(r, "2025-01-26"), _inv(r, "2026-01-25")
    inv24_usd = (b["raw"] - a["raw"]) + (b["fg"] - a["fg"])            # 原材料 + 成品的增加
    inv24 = inv24_usd / asp24 * GBIT_PER_GB                            # 全部当作 HBM 的上限，十亿 Gb
    inv25_usd = (c["raw"] - b["raw"]) + (c["fg"] - b["fg"])
    inv25 = inv25_usd / (1.80 * GBIT_PER_GB) * GBIT_PER_GB
    charges25 = (_ev(r, "nvda_h20_charge") + _ev(r, "amd_mi308_charge")) / (1.80 * GBIT_PER_GB) * GBIT_PER_GB
    stacks = _ev(r, "china_stockpile_dec2024")                         # 百万颗
    china_dec = stacks * 16 / 1000 * GBIT_PER_GB                       # 按每颗 16 GB（HBM2E 8 层）
    china_q4 = t24["topdown"]["mid"] / 4 * _ev(r, "china_stockpile_q4_share")
    return {"gap24": gap24, "gap25": gap25, "inv24_usd": inv24_usd, "inv24": inv24, "inv25_usd": inv25_usd,
            "inv25": inv25, "charges25": charges25, "china_dec": china_dec, "china_q4": china_q4,
            "explained24_hi": inv24 + max(china_dec, china_q4)}


def ibiden_check(r: dict) -> dict:
    """英伟达载板面积的增长 × 揖斐电在英伟达里的份额变化，和揖斐电自己的负荷指数比。"""
    s = {(x["year"], x["buyer"]): x for x in r["substrate"]}
    a, b = s[(2024, "英伟达")], s[(2026, "英伟达")]
    grow = (b["lo"] / a["hi"], b["hi"] / a["lo"])
    share24 = _ev(r, "ibiden_nvda_share_2024")
    share26 = 1 - _ev(r, "unimicron_nvda_share_2026") - _ev(r, "kinsus_nvda_share_2026")
    ib = (grow[0] * share26 / share24, grow[1] * share26 / share24)
    return {"area24": (a["lo"], a["hi"]), "area26": (b["lo"], b["hi"]), "grow": grow, "share26": share26,
            "ibiden_nvda": ib, "ibiden_load": _ev(r, "ibiden_load_2026")}


def units_residual(r: dict) -> list[dict]:
    """DIGITIMES 的全行业颗数 − 同一版本里点名的买家 − AMD（DIGITIMES 没给，用摩根士丹利或本仓库推算）。"""
    out = []
    for y in (2026, 2027):
        rows = [u for u in r["units"] if u["year"] == y and u["family"] == "全部" and u["type"] == "预测"]
        tot = next((u for u in rows if u["buyer"] == "全行业"), None)
        if tot is None:
            continue
        same = {u["buyer"]: u["units_m"] for u in rows if u["forecaster"] == tot["forecaster"] and u["buyer"] != "全行业"}
        amd = next((u["units_m"] for u in rows if u["buyer"] == "AMD"), 0.0)
        small = {u["buyer"]: u["units_m"] for u in rows if u["buyer"] in ("微软", "Meta")}
        named = dict(same, AMD=amd)
        out.append({"year": y, "total": tot["units_m"], "named": named, "others": tot["units_m"] - sum(named.values()),
                    "small": small})
    return out


# ---------------------------------------------------------------- Markdown

def _rng(lo, mid, hi, d=2) -> str:
    if lo is None:
        return "—"
    if _n(lo, d) == _n(hi, d):
        return _n(mid, d)
    return f"{_n(mid, d)}（{_n(lo, d)}–{_n(hi, d)}）"


def _ratio(row) -> str:
    if row.get("ratio") is None:
        return "—"
    if row.get("ratio_low") is not None and abs(row["ratio_high"] - row["ratio_low"]) > 0.005:
        return f"{row['ratio']:.2f}（{row['ratio_low']:.2f}–{row['ratio_high']:.2f}）"
    return f"{row['ratio']:.2f}"


def render_markdown(r: dict, today: date | None = None) -> str:
    today = today or date.today()
    g, ib = hbm_gap(r), ibiden_check(r)
    hist = {(x["year"], x["tier"], x["buyer"]): x for x in r["history"]}
    pk = {(x["year"], x["buyer"]): x for x in r["packages"]}
    tot = {(x["year"], x["tier"]): x for x in r["totals"]}
    out = ["# AI 加速器供应链逐层核对：出货、HBM、CoWoS、载板（2024–2027）", "",
           f"- 生成日期：{today}；代码：`src/stockanalysis/supplychain/reconcile.py`；"
           "输入：`data/supplychain/` 下的 chip_content、chip_mix、units_by_family、epoch_components、topdown、reconcile_evidence、film_assumptions 七个表",
           "- 第一性原理：每颗加速器 = 1 个封装 = 1 片 ABF 载板 + 若干颗 HBM + 一块 CoWoS 中介层。"
           "所以\"载板片数\"就是\"封装颗数\"，HBM 和载板对不对得上，等于 HBM 推出来的颗数和出货颗数对不对得上。",
           "- 比值 = 自上而下 ÷ 自下而上。差 15% 以内算\"对得上\"，15%–35% 算\"大致\"，超过 35% 算\"对不上\"。",
           "- 口径：芯片出货前 8–10 周就要用掉 HBM 和 CoWoS。Epoch 的组件数据按消耗的季度记，"
           "所以历史年份用\"按消耗\"去和内存厂、台积电的年供给比；\"按出货\"（出货颗数 × 规格）只用来说明提前备料有多大。",
           "- 几乎所有数都是券商、研究机构的估计，经媒体转述；规格来自公司官网。不构成投资建议。", "",
           "## 结论", ""]
    c24, c25 = hist[(2024, "CoWoS", "全行业")], hist[(2025, "CoWoS", "全行业")]
    h24, h25 = hist[(2024, "HBM", "全行业")], hist[(2025, "HBM", "全行业")]
    cb = [hist[(2025, "CoWoS", b)]["ratio"] for b in BUYERS if hist[(2025, "CoWoS", b)]["ratio"]]
    hb = [hist[(y, "HBM", b)]["ratio"] for y in (2024, 2025) for b in BUYERS[1:]]
    n24, n25 = hist[(2024, "HBM", "英伟达")], hist[(2025, "HBM", "英伟达")]
    out += [
        f"- **CoWoS 基本对得上**：2024、2025 年台积电等的 CoWoS 总量是 Epoch 按消耗算出来的 {c24['ratio']:.2f} 倍和 {c25['ratio']:.2f} 倍（大致）；"
        f"分买家（2025 年英伟达、谷歌、亚马逊、AMD）在 {min(cb):.2f}–{max(cb):.2f} 之间。总量多出来的部分用在交换芯片、CPU、"
        "FPGA 等不在这几家加速器里的东西上。",
        f"- **HBM 在 2025 年大致对得上，2024 年对不上**：2025 年内存厂出货 {_n(h25['topdown']['low'], 1)}–{_n(h25['topdown']['mid'], 1)} 十亿 Gb，"
        f"已知芯片用掉 {_n(h25['bottomup'], 1)}，比值 {h25['ratio_low']:.2f}–{h25['ratio']:.2f}。2024 年出货 {_n(h24['topdown']['mid'], 1)}，"
        f"芯片只用掉 {_n(h24['bottomup'], 1)}，多出 {_n(g['gap24'], 1)}（比值 {h24['ratio']:.2f}）。",
        f"- 2024 年多出来的 HBM，公开数最多能找到约 {_n(g['explained24_hi'], 1)} 十亿 Gb 的去向（英伟达原材料和成品库存增加的上限 "
        f"{_n(g['inv24'], 1)}，中国在出口管制前囤货约 {_n(g['china_dec'], 1)}–{_n(g['china_q4'], 1)}），剩下至少 "
        f"{_n(g['gap24'] - g['explained24_hi'], 1)} 找不到。",
        f"- **按买家的 HBM 份额**：英伟达 2025 年比值 {n25['ratio_low']:.2f}–{n25['ratio']:.2f}，大致对得上；2024 年 {n24['ratio']:.2f}。"
        f"TrendForce 给谷歌、亚马逊、AMD 的份额，换算出来是它们芯片实际用量的 {min(hb):.1f}–{max(hb):.1f} 倍。"
        "可能是这几家买的 HBM 比装进芯片的多，也可能是 Epoch 对它们的出货数偏低（Epoch 自己说亚马逊那组最不确定）。",
    ]
    p27 = pk[(2027, "谷歌 TPU 系")]
    n27 = pk[(2027, "英伟达")]
    tpu = {u["forecaster"]: u["units_m"] for u in r["units"]
           if u["year"] == 2027 and u["buyer"] == "谷歌 TPU 系" and u["type"] == "预测"}
    ib_txt = (f"用揖斐电粗对：英伟达载板面积涨 {ib['grow'][0]:.1f}–{ib['grow'][1]:.1f} 倍，揖斐电在英伟达里的份额从约 100% 降到约 "
              f"{_p(ib['share26'], 0)}，揖斐电做的英伟达载板约涨 {ib['ibiden_nvda'][0]:.1f}–{ib['ibiden_nvda'][1]:.1f} 倍，"
              f"揖斐电自己说 2026 年负荷是 2024 年的 {ib['ibiden_load']:.1f} 倍，方向和大小都对得上。")
    out += [
        f"- **2027 年三条路基本一致**：英伟达 HBM 路 {_n(n27['HBM']['implied']['mid'], 2)}、CoWoS 路 {_n(n27['CoWoS']['implied']['mid'], 2)}，"
        f"公司计划 {_n(n27['units']['mid'], 2)} 百万颗；谷歌 TPU HBM 路 {_n(p27['HBM']['implied']['mid'], 2)}、CoWoS 路 "
        f"{_n(p27['CoWoS']['implied']['mid'], 2)}，和 DIGITIMES 的 {tpu['DIGITIMES Research']:.1f} 百万颗一致。"
        f"摩根士丹利自己的 TPU 颗数预测是 {tpu['摩根士丹利']:.1f} 百万，和它自己的 HBM、CoWoS 数对不上。",
        f"- **载板按买家查不到**：没有任何公开来源给出英伟达、谷歌、亚马逊各用多少载板。只能用出货 × 每颗载板面积去算，"
        f"英伟达 2024 年约 {_n(ib['area24'][0], 1)}–{_n(ib['area24'][1], 1)} 千平方米，2026 年约 {_n(ib['area26'][0], 1)}–{_n(ib['area26'][1], 1)}。"
        + ib_txt, ""]
    out += _gen_md(r)
    out += _spec_md(r)
    out += _units_md(r)
    out += ["## 历史核对（2024–2025）：自上而下 vs 自下而上", "",
            "HBM 单位是十亿 Gb（1 GB = 8 Gb），CoWoS 单位是千片。\"按消耗\"是 Epoch 按消耗季度记的组件用量（华为用出货 × 规格补上）；"
            "\"按出货\"是当年出货颗数 × 每颗用量。两者的差就是为下一年初出货提前备的料。", ""]
    rows = []
    for x in r["history"]:
        t = x["topdown"]
        rows.append([str(x["year"]), x["tier"], x["buyer"], _rng(t["low"], t["mid"], t["high"], 1 if x["tier"] == "HBM" else 0) if t else "—",
                     _n(x["bottomup"], 2 if x["tier"] == "HBM" else 0), _n(x["sales_timed"], 2 if x["tier"] == "HBM" else 0), _ratio(x), x["verdict"], t["source"] if t else "没有按买家的数"])
    out += _table(["年份", "环节", "买家", "自上而下", "自下而上（按消耗）", "按出货", "比值", "判断", "自上而下的来源"], rows,
                  right={3, 4, 5, 6})
    out += ["", "### 2024 年多出来的 HBM 去哪了", "",
            f"- 多出来：{_n(h24['topdown']['mid'], 1)} − {_n(h24['bottomup'], 1)} = {_n(g['gap24'], 1)} 十亿 Gb。",
            f"- 英伟达库存：2024 年原材料和成品合计增加 {g['inv24_usd']:.2f} 十亿美元。全部当作 HBM、按 TrendForce 均价 "
            f"{_ev(r, 'hbm_asp_2024'):.2f} 美元/Gb 折算是 {_n(g['inv24'], 1)} 十亿 Gb，这是上限（库存里还有晶圆、载板、整机部件）。",
            f"- 中国囤货：Epoch 说三星 2024 年 12 月一个月就给中国客户发了约 {_ev(r, 'china_stockpile_dec2024'):g} 百万颗，"
            f"按每颗 16 GB 是 {_n(g['china_dec'], 1)} 十亿 Gb；Epoch 还说第四季度\"其他\"买家占全行业约 "
            f"{_p(_ev(r, 'china_stockpile_q4_share'), 0)}，按全年四分之一算是 {_n(g['china_q4'], 1)}。另一位分析师说 2024 年中国只占约 1%，两者冲突。",
            f"- 合计最多能找到 {_n(g['explained24_hi'], 1)}，剩下至少 {_n(g['gap24'] - g['explained24_hi'], 1)} 十亿 Gb 没有公开数能解释。"
            "可能在 AMD、谷歌等其他买家或封测厂的库存里，也可能是 TrendForce 的 2024 年总量（只在搜索摘要里看到）口径不同。"
            "Yole 的收入 ÷ 单价给出同样的 12 十亿 Gb 左右，所以不太像是单一来源的笔误。",
            f"- 2025 年多出 {_n(g['gap25'][0], 1)}–{_n(g['gap25'][1], 1)}；同年英伟达原材料和成品库存增加 {g['inv25_usd']:.2f} 十亿美元"
            f"（上限约 {_n(g['inv25'], 1)} 十亿 Gb），H20 的 {_ev(r, 'nvda_h20_charge'):g} 十亿美元减值和 AMD MI308 的 "
            f"{_ev(r, 'amd_mi308_charge'):g} 十亿美元减值（上限约 {_n(g['charges25'], 1)}）。这几项的上限加起来约 "
            f"{_n(g['inv25'] + g['charges25'], 1)}，和缺口同一个量级，但都是上限，不能说已经解释清楚。", ""]
    out += ["## 预测核对（2026–2027）：三条路算出来的颗数", "",
            "单位百万颗。出货是各机构对全年的预测（最低–最高，中间是中位数）；HBM 路 = 该买家的 HBM ÷ 每颗用量；"
            "CoWoS 路 = 该买家用在加速器上的 CoWoS 片数 × 每片封装位置数 × 封装良率（Epoch 的几何算法）。", ""]
    rows = []
    for x in r["packages"]:
        u = x["units"]
        h, c = x["HBM"], x["CoWoS"]
        rows.append([str(x["year"]), x["buyer"], _n(x["hbm_gb_per_pkg"], 0),
                     _rng(u["low"], u["mid"], u["high"]) if u else "—",
                     _rng(h["implied"]["low"], h["implied"]["mid"], h["implied"]["high"]) if h else "—",
                     f"{h['ratio']:.2f} {h['verdict']}" if h and h["ratio"] else "—",
                     _rng(c["implied"]["low"], c["implied"]["mid"], c["implied"]["high"]) if c else "—",
                     f"{c['ratio']:.2f} {c['verdict']}" if c and c["ratio"] else "—",
                     u["basis"] if u else "—"])
    out += _table(["年份", "买家", "每颗 HBM（GB）", "出货预测", "HBM 路", "HBM 路 ÷ 出货", "CoWoS 路", "CoWoS 路 ÷ 出货", "出货预测来源"],
                  rows, right={2, 3, 4, 5, 6, 7})
    n26, g26, a26, m26 = (pk[(2026, b)] for b in ("英伟达", "谷歌 TPU 系", "亚马逊", "AMD"))
    aw27 = pk[(2027, "亚马逊")]
    out += ["",
            f"- 2026 年 CoWoS 路偏高（英伟达 {n26['CoWoS']['ratio']:.2f}、谷歌 {g26['CoWoS']['ratio']:.2f}）：2026 年的 CoWoS 有一部分用在 "
            "2027 年初出货的 Rubin 和 TPU v8 上，它们每片封得更少；谷歌那一栏的博通 30 万片里还有 Meta、OpenAI 的芯片。",
            f"- 2026 年 AMD 偏高（HBM 路 {m26['HBM']['ratio']:.2f}、CoWoS 路 {m26['CoWoS']['ratio']:.2f}）：没有找到机构对 AMD 全年的颗数预测，"
            "0.45 百万是 Epoch 上半年 × 2，没算下半年 MI450 放量，偏低。",
            f"- 2026 年亚马逊 HBM 路偏高（{a26['HBM']['ratio']:.2f}）：芯片结构用的是 Epoch 上半年（Trainium2 为主，96 GB）；"
            "下半年 Trainium3（144 GB）放量后每颗用量更大，推出来的颗数会更少，比值会往 1 靠。",
            f"- 2027 年亚马逊 HBM 路偏低（{aw27['HBM']['ratio']:.2f}）：摩根士丹利给亚马逊 5% 的份额，只够 "
            f"{aw27['HBM']['implied']['mid']:.1f} 百万颗 Trainium3，比美银和 DIGITIMES 的 {aw27['units']['low']:.2f}–{aw27['units']['high']:.1f} 百万少。"
            "两边至少有一边不对。",
            "- 历史上台积电的 CoWoS 总量比 Epoch 自下而上的多 10%–20%，所以 CoWoS 路的比值在 1.1–1.2 之间也算正常。", ""]
    out += ["## 全行业 HBM 和小买家", ""]
    rows = []
    for (y, tier), x in sorted(tot.items()):
        t = x["topdown"]
        parts = "、".join(f"{b} {v:.1f}" for b, v in x["parts"].items())
        rows.append([str(y), _rng(t["low"], t["mid"], t["high"], 1), _n(x["bottomup"], 1), _ratio(x), parts, t["source"]])
    out += _table(["年份", "全行业（十亿 Gb）", "已知买家合计", "比值", "已知买家", "全行业来源"], rows, right={1, 2, 3})
    out += ["", "小买家 = 全行业 − 点名的四家（英伟达、谷歌 TPU 系、亚马逊、AMD），同一来源：", ""]
    rows = []
    unit = {"HBM": "十亿 Gb", "CoWoS": "千片"}
    for x in r["residual"]:
        rows.append([x["tier"], str(x["year"]), f"{_n(x['total'], 1)} {unit[x['tier']]}", _n(x["named"], 1), _n(x["others"], 1),
                     _p(x["others_share"], 1)])
    out += _table(["环节", "年份", "全行业", "四家合计", "小买家", "小买家占比"], rows, right={2, 3, 4, 5})
    ur = units_residual(r)
    t26 = tot[(2026, "HBM")]["parts"]
    small26 = t26.get("微软", 0.0) + t26.get("Meta", 0.0)
    res26 = next(x["others"] for x in r["residual"] if x["tier"] == "HBM" and x["year"] == 2026)
    out += ["", "颗数（DIGITIMES 高端云端加速器总数 − 点名的买家）：", ""]
    for x in ur:
        sm = "、".join(f"{k} {v:.2f}" for k, v in x["small"].items())
        out.append(f"- {x['year']} 年：全行业 {x['total']:.2f} 百万颗，减去 " + "、".join(f"{k} {v:.2f}" for k, v in x["named"].items())
                   + f"，剩下 {x['others']:.2f} 百万颗是小买家" + (f"，其中已知的有 {sm}" if sm else "")
                   + "；其余是英特尔 Gaudi、中国云厂商自研等，没有单独的数。")
    out += ["",
            f"- HBM 的小买家：2026 年按微软 Maia 200 和 Meta MTIA 的颗数 × 216 GB 算约 {small26:.1f} 十亿 Gb，"
            f"全行业减去四家后剩 {res26:.1f}，差不多。2027 年摩根士丹利把剩下的 8% 拆成创意的客户 3%、微软 2%、Meta 2%。",
            "- 英特尔 Gaudi 没有可靠的颗数：媒体说 2025 年目标从 30–35 万颗降到 20–25 万颗，英特尔没有确认；Epoch 也不覆盖。",
            "- 华为 2024–2025 年用的是三星、海力士在管制前卖出的 HBM2E 库存；2026 年起转向长鑫和自研 HBM，不在三大内存厂的总量里。", ""]
    out += _substrate_md(r, ib)
    out += _film_md(r)
    out += _gaps_md()
    out += ["## 来源", "",
            "每一行数据的来源和链接都在 `data/supplychain/` 的七个表里。主要来源：",
            "- Epoch AI：芯片出货 https://epoch.ai/data/ai_chip_sales_timelines_by_chip.csv ；组件 https://epoch.ai/data/ai-chip-components-documentation/methodology",
            "- TrendForce FMS 2025（Ellie Wang，只看到搜索摘要）https://files.futurememorystorage.com/proceedings/2025/20250805_BMKT-102-1_Ellie-Wang.pdf",
            "- 摩根士丹利 CoWoS 按客户（经 36Kr 2026-07-13）https://eu.36kr.com/en/p/3892020701149697 ；HBM 按客户（经 Gate.com 2026-08-11）"
            "https://www.gate.com/news/detail/google-tpu-drives-35-of-2027-hbm-demand-morgan-stanley-projects-23367545",
            "- UBS HBM（经 Business Post 2026-09-02）https://www.businesspost.co.kr/BP?command=article_view&num=446211",
            "- DIGITIMES Research 加速器出货 https://www.digitimes.com.tw/about_us/article.asp?news_key=1150032",
            "- 英伟达 10-K / 10-Q（XBRL 库存）；载板尺寸和载板厂份额见 allocation_abf.csv", ""]
    return "\n".join(out)


def _gen_md(r: dict) -> list[str]:
    out = ["## 英伟达各代", "",
           "Hopper（H100、H200，2022 年起）→ Blackwell（B200、GB200，2024 年底起）→ Blackwell Ultra（B300、GB300，2025 年下半年起）"
           "→ Rubin（R200，2026 年第三季度起）→ Rubin Ultra（2027 年下半年）。Vera 不是 GPU，是 Grace 之后的 CPU；"
           "\"Vera Rubin\"是一整套平台（Vera CPU + Rubin GPU）。英伟达原来说 NVL144 按晶粒数，后来改回 NVL72，按 72 颗 GPU 封装计。", "",
           "2024–2026 年颗数来自 Epoch（2026 年只到 10 月），2027 年是公司计划（v4.1 情景）。HBM 和 CoWoS 是按出货算的用量（含封装报废）。", ""]
    rows = []
    for d in r["gens"]:
        rows.append([str(d["year"]) + ("（到 10 月）" if d["year"] == 2026 else "（计划）" if d["year"] == 2027 else ""),
                     d["family"], "、".join(d["chips"]), _n(d["units"], 2), _n(d["hbm"], 2), _n(d["cowos"], 0),
                     _rng(d["sub_lo"], (d["sub_lo"] + d["sub_hi"]) / 2, d["sub_hi"], 1)])
    out += _table(["年份", "代", "芯片", "颗数（百万）", "HBM（十亿 Gb）", "CoWoS（千片）", "载板面积（千 m²）"], rows, right={3, 4, 5, 6})
    out += ["", "- 每颗用量一代比一代大：HBM 从 H100 的 80 GB 到 B300 的 288 GB、Rubin Ultra 的 1 TB；每片 CoWoS 能封的颗数从 29 降到 16、9；"
            "载板从约 55×55 mm 到 80×75、100×100 mm。所以颗数涨得不多时，三种材料的用量也会涨得很快。", ""]
    return out


def _spec_md(r: dict) -> list[str]:
    out = ["## 每颗芯片用多少", "",
           "HBM 容量来自公司规格；每片 CoWoS 封装位置数和封装良率来自 Epoch（按中介层面积推算）；载板面积来自台湾媒体引述的法人估计。"
           "— 表示没有公开数。", ""]
    rows = []
    order = {b: i for i, b in enumerate(UNIT_BUYERS)}
    for ch in sorted(r["chips"].values(), key=lambda c: order.get(c.buyer, 99)):
        rows.append([ch.buyer, ch.chip, ch.family, _n(ch.hbm_gb, 0), _n(ch.ppw, 0) if ch.ppw else "—",
                     _p(ch.pkg_yield, 1) if ch.pkg_yield else "—",
                     ("—" if ch.sub_lo is None else _n(ch.sub_lo, 0) if ch.sub_lo == ch.sub_hi else f"{ch.sub_lo:,.0f}–{ch.sub_hi:,.0f}")])
    out += _table(["买家", "芯片", "代", "HBM（GB）", "每片 CoWoS 封装位置", "封装良率", "载板面积（mm²）"], rows, right={3, 4, 5, 6})
    out += [""]
    return out


UNIT_BUYERS = ("英伟达", "谷歌 TPU 系", "亚马逊", "AMD", "华为", "微软", "Meta", "其他", "全行业")


def _units_md(r: dict) -> list[str]:
    out = ["## 出货颗数（百万颗）", "",
           "2023–2025 年是 Epoch 的事后估计；2026 年 Epoch 只到年中或 10 月；预测列出每家机构的数。\"其他\"在 Epoch 里只有寒武纪。", ""]
    cell: dict[tuple[str, str], list[str]] = {}
    for u in r["units"]:
        col = (str(u["year"]) if u["type"] == "事后估计" else
               "2026（Epoch 部分年）" if u["type"] == "部分年" else f"{u['year']} 预测")
        cell.setdefault((u["buyer"], col), []).append(u)
    cols = ["2023", "2024", "2025", "2026（Epoch 部分年）", "2026 预测", "2027 预测"]
    rows = []
    for b in UNIT_BUYERS:
        line = [b]
        for c in cols:
            us = cell.get((b, c), [])
            if not us:
                line.append("—")
            elif "预测" in c:
                line.append("；".join(f"{x['forecaster']} {x['units_m']:g}" for x in sorted(us, key=lambda x: x["units_m"])))
            else:
                line.append(_n(sum(x["units_m"] for x in us), 2))
        rows.append(line)
    out += _table(["买家"] + cols, rows, right={1, 2, 3, 4})
    out += [""]
    return out


def _substrate_md(r: dict, ib: dict) -> list[str]:
    sub = {(x["year"], x["buyer"]): x for x in r["substrate"]}
    s26, s27 = sub[(2026, "英伟达")], sub[(2027, "英伟达")]
    out = ["## 载板", "",
           "公开资料里没有任何一家买家每年用多少载板（片数、面积或金额）。下面是出货颗数 × 每颗载板面积算出的需求，"
           "只在有尺寸的芯片上算（覆盖比例低于 100% 时偏低）。", ""]
    rows = []
    for x in r["substrate"]:
        rows.append([str(x["year"]), x["buyer"], _n(x["units"], 2), _p(x["coverage"], 0),
                     "—" if x["lo"] is None else _rng(x["lo"], (x["lo"] + x["hi"]) / 2, x["hi"], 1)])
    out += _table(["年份", "买家", "颗数（百万）", "有载板尺寸的比例", "载板面积（千 m²）"], rows, right={2, 3, 4})
    out += ["",
            f"- 揖斐电粗对：英伟达载板面积 2024 年 {ib['area24'][0]:.1f}–{ib['area24'][1]:.1f}、2026 年 {ib['area26'][0]:.1f}–{ib['area26'][1]:.1f} 千 m²，"
            f"涨 {ib['grow'][0]:.1f}–{ib['grow'][1]:.1f} 倍。揖斐电 2024 年供应英伟达全部 AI 载板，2026 年欣兴约 35%、景硕约 15%，揖斐电约剩 "
            f"{_p(ib['share26'], 0)}。揖斐电做的英伟达载板约涨 {ib['ibiden_nvda'][0]:.1f}–{ib['ibiden_nvda'][1]:.1f} 倍；"
            f"揖斐电说 2026 年生产负荷是 2024 年的 {ib['ibiden_load']:.1f} 倍（还包括谷歌 TPU、英特尔和层数增加）。方向和大小一致。",
            f"- 摩根士丹利 10 月说\"英伟达 2027 年载板需求大致持平\"，但按计划颗数 × Rubin 更大的载板算，英伟达 2027 年载板面积是 2026 年的 "
            f"{s27['lo'] / s26['hi']:.2f}–{s27['hi'] / s26['lo']:.2f} 倍。"
            "这句话可能指份额，也可能是摩根士丹利预期 Rubin 颗数更少，原文没看到。",
            "- 行业层面的 AI 占比和芯片颗数对不上，见下一节。", ""]
    return out


def _film_md(r: dict) -> list[str]:
    f = r["film"]
    a = f["assumptions"]
    t = f["total"]
    out = ["## 用 ABF 膜面积估算载板面积", "",
           "ABF 膜是载板每一层增层的绝缘材料。做一片载板时，每加一层增层，就要用一层膜盖满整块板面（510×515 mm 左右）。所以：", "",
           "```", "膜面积 = 载板面积 × 增层数 ÷（板面利用率 × 良率）",
           "载板面积 = 膜面积 × 板面利用率 × 良率 ÷ 增层数", "```", "",
           f"2024 年 ABF 膜需求 {f['film24']:.2f} 百万 m²（中泰证券）。三个换算系数都没有公开数，下面是按第一性原理给的区间：", ""]
    rows = [[x["label"], f"{x['low']:g}", f"{x['mode']:g}", f"{x['high']:g}", x["unit"], x["note"]]
            for k, x in a.items() if not k.startswith("ai_")]
    out += _table(["系数", "低", "中", "高", "单位", "理由"], rows, right={1, 2, 3})
    lo, hi = f["accel_all"]
    out += ["",
            f"- **全行业合格载板面积约 {t['low'] / 1000:.2f}–{t['high'] / 1000:.2f} 百万 m²，中间值 {t['mode'] / 1000:.2f}。**"
            "区间差 3 倍左右，主要来自平均增层数：PC 载板层数少、面积大，服务器和 AI 载板层数多、面积小，两者的比例不知道。",
            f"- 同一年 AI 加速器的载板面积（出货 × 每颗面积，没有尺寸的芯片按 Hopper 算）约 {lo:.1f}–{hi:.1f} 千 m²，"
            f"只占全行业载板面积的 {_p(f['area_share'][0], 1)}–{_p(f['area_share'][1], 1)}。AI 载板层数多、良率低，"
            f"用的膜按 {_n(a['ai_layers']['low'], 0)}–{_n(a['ai_layers']['high'], 0)} 层增层、"
            f"{_p(a['ai_utilization']['low'], 0)}–{_p(a['ai_utilization']['high'], 0)} 利用率、"
            f"{_p(a['ai_yield']['low'], 0)}–{_p(a['ai_yield']['high'], 0)} 良率算是 {f['accel_film'][0] / 1000:.2f}–{f['accel_film'][1] / 1000:.2f} 百万 m²，"
            f"占全部膜的 {_p(f['film_share'][0], 1)}–{_p(f['film_share'][1], 1)}。"]
    claims = "；".join(f"{c['source'].split('（')[0]} {c['period']} 年 {_p(c['value'], 0)}（{c['unit']}）" for c in f["claims"])
    out += [f"- 机构说的 AI 占比是：{claims}。按面积或按膜算，AI 加速器只占几个百分点，差了一个数量级。"
            "这些占比更可能是按金额算的：AI 载板面积是 PC 载板的好几倍、层数多一倍以上、良率更低，单价高得多，按金额的比例会高很多。"
            "高盛的 26% 还包括服务器 CPU。",
            f"- 2028 年膜需求预测 {f['film28']:.2f} 百万 m²，是 2024 年的 {f['film28'] / f['film24']:.1f} 倍；"
            f"中泰证券说 2028 年的增层数约是 2025 年的 {f['layer_growth']:g} 倍，按这个粗算，载板面积约是 2024 年的 "
            f"{f['film28'] / f['film24'] / f['layer_growth']:.1f} 倍（两个数的基准年不完全一致）。味之素 2026 年第二季度满载产能约 "
            f"{f['ajinomoto']:g} 百万 m²/月（约 {f['ajinomoto'] * 12:.0f} 百万 m²/年），高于 2024 年的需求；"
            "2028 年的需求预测要求味之素继续扩产。机构说的 2027 年载板短缺，主要在 T-glass 玻纤布和载板厂的产能。",
            "- **结论：能用膜面积估全行业载板面积，但误差约 3 倍，而且拆不到买家。**它能做的是检查一类说法：某个买家或某类芯片的载板需求，"
            "不可能超过膜面积能支持的总量。", ""]
    return out


def _gaps_md() -> list[str]:
    return ["## 对不上的地方缺什么数据", "",
            "1. **载板按买家的用量**：完全没有。要核对，至少需要载板厂按客户的出货片数或面积（揖斐电、欣兴、景硕、南电、三星电机都不公布）。",
            "2. **全行业载板面积**：只能从 ABF 膜面积反推（见上一节），平均增层数、板面利用率、良率都没有公开数，误差约 3 倍。",
            "3. **谷歌 TPU v5/v6、亚马逊 Trainium 的载板尺寸**：没有公开数，所以这两家只能算部分年份。",
            "4. **HBM 全行业位元的原文**：TrendForce 2023–2026 年的总量表只在搜索摘要里看到；按买家的份额哪组是 2024、哪组是 2025 也没在原文确认。",
            "5. **库存里的 HBM**：英伟达只公布原材料、在制品、成品的金额，不拆 HBM；AMD、谷歌、博通、封测厂的 HBM 库存都没有。",
            "6. **2026 年全年颗数**：Epoch 的 2026 年还不完整（英伟达到 10 月，谷歌到第三季度，亚马逊、AMD、华为只有上半年）；AMD 没有机构预测。",
            "7. **同一机构的数互相矛盾**：摩根士丹利 2027 年 TPU 颗数 5.0 百万和它自己的 HBM（175 亿 Gb）、CoWoS（66 万片）对不上；"
            "摩根士丹利给亚马逊的 HBM 份额（5%）和美银、DIGITIMES 的 Trainium 颗数对不上。", ""]


# ---------------------------------------------------------------- JSON

def json_files(r: dict) -> dict[str, dict]:
    meta = [{"label": "代码", "value": "src/stockanalysis/supplychain/reconcile.py"},
            {"label": "输入", "value": "data/supplychain/chip_content.csv、chip_mix.csv、units_by_family.csv、"
                                     "epoch_components.csv、topdown.csv、reconcile_evidence.csv、film_assumptions.csv"}]
    hist = []
    for x in r["history"]:
        t = x["topdown"]
        hist.append({"key": f"{x['year']}|{x['tier']}|{x['buyer']}", "year": x["year"], "tier": x["tier"], "buyer": x["buyer"],
                     "topdown_low": t["low"] if t else None, "topdown": t["mid"] if t else None,
                     "topdown_high": t["high"] if t else None,
                     "bottomup": round(x["bottomup"], 3) if x["bottomup"] else None,
                     "sales_timed": round(x["sales_timed"], 3) if x["sales_timed"] else None,
                     "ratio": round(x["ratio"], 3) if x["ratio"] else None,
                     "ratio_low": round(x["ratio_low"], 3) if x["ratio_low"] else None,
                     "ratio_high": round(x["ratio_high"], 3) if x["ratio_high"] else None,
                     "verdict": x["verdict"], "source": t["source"] if t else "没有按买家的数"})
    pkg = []
    for x in r["packages"]:
        u = x["units"] or {}
        row = {"key": f"{x['year']}|{x['buyer']}", "year": x["year"], "buyer": x["buyer"],
               "hbm_gb_per_pkg": round(x["hbm_gb_per_pkg"], 1),
               "units_low": _r3(u.get("low")), "units": _r3(u.get("mid")), "units_high": _r3(u.get("high")),
               "units_basis": u.get("basis"), "epoch_partial": _r3(x["epoch_partial"])}
        for tier in ("HBM", "CoWoS"):
            t = x[tier]
            k = tier.lower()
            row[f"{k}_low"] = round(t["implied"]["low"], 3) if t else None
            row[k] = round(t["implied"]["mid"], 3) if t else None
            row[f"{k}_high"] = round(t["implied"]["high"], 3) if t else None
            row[f"{k}_ratio"] = round(t["ratio"], 3) if t and t["ratio"] else None
            row[f"{k}_verdict"] = t["verdict"] if t else "—"
        pkg.append(row)
    gens = [{"key": f"{d['year']}|{d['family']}", "year": d["year"], "family": d["family"], "chips": "、".join(d["chips"]),
             "units": round(d["units"], 3), "hbm": round(d["hbm"], 3), "cowos": round(d["cowos"], 1),
             "sub_lo": round(d["sub_lo"], 2), "sub_hi": round(d["sub_hi"], 2)} for d in r["gens"]]
    g, ib = hbm_gap(r), ibiden_check(r)
    h = {(x["year"], x["tier"], x["buyer"]): x for x in r["history"]}
    cb = [h[(2025, "CoWoS", b)]["ratio"] for b in BUYERS if h[(2025, "CoWoS", b)]["ratio"]]
    notes = [{"hbm24_top": h[(2024, "HBM", "全行业")]["topdown"]["mid"], "hbm24_bottom": round(h[(2024, "HBM", "全行业")]["bottomup"], 2),
              "hbm24_ratio": round(h[(2024, "HBM", "全行业")]["ratio"], 2),
              "hbm25_ratio_low": round(h[(2025, "HBM", "全行业")]["ratio_low"], 2),
              "hbm25_ratio": round(h[(2025, "HBM", "全行业")]["ratio"], 2),
              "cowos25_min": round(min(cb), 2), "cowos25_max": round(max(cb), 2),
              "cowos24_total": round(h[(2024, "CoWoS", "全行业")]["ratio"], 2),
              "cowos25_total": round(h[(2025, "CoWoS", "全行业")]["ratio"], 2),
              "gap24": round(g["gap24"], 2), "explained24_hi": round(g["explained24_hi"], 2),
              "inv24": round(g["inv24"], 2), "china_dec": round(g["china_dec"], 2), "china_q4": round(g["china_q4"], 2),
              "gap25_low": round(g["gap25"][0], 2), "gap25_high": round(g["gap25"][1], 2),
              "ibiden_grow_lo": round(ib["grow"][0], 2), "ibiden_grow_hi": round(ib["grow"][1], 2),
              "ibiden_nvda_lo": round(ib["ibiden_nvda"][0], 2), "ibiden_nvda_hi": round(ib["ibiden_nvda"][1], 2),
              "ibiden_load": ib["ibiden_load"], "ibiden_share26": round(ib["share26"], 2),
              "film24": r["film"]["film24"],
              "sub_total_lo": round(r["film"]["total"]["low"] / 1000, 2), "sub_total": round(r["film"]["total"]["mode"] / 1000, 2),
              "sub_total_hi": round(r["film"]["total"]["high"] / 1000, 2),
              "ai_area_share_lo": round(r["film"]["area_share"][0], 3), "ai_area_share_hi": round(r["film"]["area_share"][1], 3),
              "ai_film_share_lo": round(r["film"]["film_share"][0], 3), "ai_film_share_hi": round(r["film"]["film_share"][1], 3)}]
    return {"reconcile_history.json": {"rows": hist, "meta": meta},
            "reconcile_packages.json": {"rows": pkg, "meta": meta},
            "reconcile_gens.json": {"rows": gens, "meta": meta},
            "reconcile_notes.json": {"rows": notes, "meta": meta}}


def _r3(v):
    return None if v is None else round(v, 3)


def write_json(r: dict, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, body in json_files(r).items():
        p = out_dir / name
        p.write_text(json.dumps(body, ensure_ascii=False, indent=1))
        paths.append(p)
    return paths


__all__ = ["BUYERS", "build", "render_markdown", "json_files", "write_json", "hbm_gap", "ibiden_check", "units_residual"]
