"""逐层核对：AI 加速器的出货颗数、HBM、CoWoS、载板，按买家和年份能不能对上。

第一性原理：每颗加速器 = 1 个封装 = 1 片 ABF 载板 + 若干颗 HBM + 一块 CoWoS 中介层（占一片 CoWoS 晶圆的一部分）。
所以同一个买家、同一年，有三条互相独立的路去算"封装了多少颗"：

  出货    ：Epoch AI 按财报和供应链推算的出货颗数（历史），或机构预测（未来）
  HBM 路  ：全行业 HBM 位元 × 该买家份额 ÷（每颗 HBM 容量 ÷ 封装良率）
  CoWoS 路：该买家 CoWoS 片数 × 用在加速器上的比例 × 每片封装位置数 × 封装良率

三条路差得不多，说明这些公开数互相是自洽的；差得多，说明至少一个数有问题，或者有东西没算进来（库存、报废、别的买家）。
载板没有按买家的公开数，只能用"出货 × 每颗载板面积"算出需求。

输入（都在 data/supplychain/）：
  chip_content.csv     每颗芯片的 HBM 容量、每片 CoWoS 封装位置数、封装良率、载板面积
  chip_mix.csv         每个买家每年的芯片结构（历史来自 Epoch 出货，未来来自机构拆分或公司计划）
  units_by_family.csv  出货颗数：Epoch 历史 + 各机构预测
  epoch_components.csv Epoch 按"出货 × 规格"算的 CoWoS 消耗（2024–2025）
  topdown.csv          自上而下的数：全行业 HBM 位元 × 份额、按买家的 CoWoS 片数
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .inputs import DATA

BUYERS = ("英伟达", "谷歌 TPU 系", "亚马逊", "AMD")
YEARS = (2024, 2025, 2026, 2027)
DEFAULT_YIELD = 0.90          # Epoch 没给良率的新芯片（Rubin、TPU v8、Trainium3、MI400），取 Epoch 已有芯片的中间值
GB_TO_GBIT = 8
TOL_OK, TOL_ROUGH = 0.15, 0.35
GEN_ORDER = ("Ampere", "Hopper", "H20", "Blackwell", "Blackwell Ultra", "Rubin", "Rubin Ultra")


def _rows(name: str, data_dir: Path = DATA) -> list[dict]:
    with (data_dir / name).open(newline="") as f:
        return list(csv.DictReader(f))


def _f(x: str | None) -> float | None:
    return float(x) if x not in ("", None) else None


@dataclass(frozen=True)
class Chip:
    chip: str
    buyer: str
    family: str
    hbm_gb: float
    ppw: float | None            # 每片 CoWoS 晶圆的封装位置数（Epoch，按中介层面积推）
    pkg_yield: float | None
    sub_lo: float | None         # 载板面积 mm²
    sub_hi: float | None

    @property
    def y(self) -> float:
        return self.pkg_yield or DEFAULT_YIELD


def load_chips(data_dir: Path = DATA) -> dict[str, Chip]:
    return {r["chip"]: Chip(r["chip"], r["buyer"], r["family"], float(r["hbm_gb"]), _f(r["ppw_epoch"]),
                            _f(r["pkg_yield_epoch"]), _f(r["substrate_mm2_low"]), _f(r["substrate_mm2_high"]))
            for r in _rows("chip_content.csv", data_dir)}


def load_mix(data_dir: Path = DATA) -> dict[tuple[int, str], list[tuple[str, float]]]:
    out: dict[tuple[int, str], list[tuple[str, float]]] = {}
    for r in _rows("chip_mix.csv", data_dir):
        out.setdefault((int(r["year"]), r["buyer"]), []).append((r["chip"], float(r["weight"])))
    return out


@dataclass(frozen=True)
class Content:
    """一个买家一年的平均每颗用量（按芯片结构加权）。"""
    hbm_gb: float                 # 每颗出货要消耗的 HBM（GB），已除以封装良率（封装失败时 HBM 一起报废）
    wafers_per_pkg: float | None  # 每颗用 CoWoS 的出货要消耗的 CoWoS 晶圆（片），已除以封装良率
    cowos_share: float            # 用 CoWoS 的芯片占的比例
    sub_lo: float | None          # 平均载板面积（mm²），只在有尺寸的芯片上平均
    sub_hi: float | None
    sub_coverage: float           # 有载板尺寸的芯片占的比例


def content(year: int, buyer: str, chips: dict[str, Chip], mix: dict) -> Content:
    items = mix[(year, buyer)]
    tot = sum(w for _, w in items)
    hbm = sum(w / tot * chips[c].hbm_gb / chips[c].y for c, w in items)
    cw = [(chips[c], w) for c, w in items if chips[c].ppw]
    cshare = sum(w for _, w in cw) / tot
    wpp = sum(w / sum(x for _, x in cw) / (ch.ppw * ch.y) for ch, w in cw) if cw else None
    sw = [(chips[c], w) for c, w in items if chips[c].sub_lo]
    scov = sum(w for _, w in sw) / tot
    lo = hi = None
    if sw:
        st = sum(w for _, w in sw)
        lo = sum(w / st * ch.sub_lo for ch, w in sw)
        hi = sum(w / st * ch.sub_hi for ch, w in sw)
    return Content(hbm, wpp, cshare, lo, hi, scov)


# ---------------------------------------------------------------- 输入表

def load_topdown(data_dir: Path = DATA) -> dict[tuple[str, int, str], dict]:
    """(环节, 年份, 买家) → {low, mid, high, accel_share, source, note}；HBM 单位十亿 Gb，CoWoS 单位千片。"""
    out = {}
    for r in _rows("topdown.csv", data_dir):
        mid = float(r["mid"])
        out[(r["tier"], int(r["year"]), r["buyer"])] = {
            "low": _f(r["low"]) or mid, "mid": mid, "high": _f(r["high"]) or mid,
            "accel_share": _f(r["accel_share"]) or 1.0, "source": r["source"], "note": r["note"]}
    return out


def load_units(data_dir: Path = DATA) -> list[dict]:
    return [{**r, "year": int(r["year"]), "units_m": float(r["units_m"])} for r in _rows("units_by_family.csv", data_dir)]


def units_range(year: int, buyer: str, units: list[dict]) -> dict | None:
    """出货颗数（百万颗）：2024–2025 用 Epoch 全年；2026–2027 用各机构对全年的预测（最低 / 中位 / 最高）。"""
    if year <= 2025:
        rs = [r for r in units if r["year"] == year and r["buyer"] == buyer and r["type"] == "事后估计"]
        if not rs:
            return None
        v = sum(r["units_m"] for r in rs)
        return {"low": v, "mid": v, "high": v, "basis": "Epoch AI"}
    rs = [r for r in units if r["year"] == year and r["buyer"] == buyer and r["family"] in ("全部", "Rubin")
          and r["type"] in ("预测", "公司计划")]
    if not rs:
        return None
    vals = sorted(r["units_m"] for r in rs)
    n = len(vals)
    mid = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2
    basis = "、".join(f"{r['forecaster']} {r['units_m']:g}" for r in sorted(rs, key=lambda r: r["units_m"]))
    return {"low": vals[0], "mid": mid, "high": vals[-1], "basis": basis}


def epoch_partial(year: int, buyer: str, units: list[dict]) -> float | None:
    rs = [r for r in units if r["year"] == year and r["buyer"] == buyer and r["type"] == "部分年"]
    return sum(r["units_m"] for r in rs) if rs else None


# ---------------------------------------------------------------- 换算

def implied_from_hbm(bn_gbit: float, c: Content) -> float:
    """十亿 Gb → 百万颗。"""
    return bn_gbit * 1e9 / (c.hbm_gb * GB_TO_GBIT) / 1e6


def implied_from_cowos(k_wafers: float, c: Content, accel_share: float = 1.0) -> float | None:
    """千片 → 百万颗（只算用 CoWoS 的芯片，再按比例还原成全部颗数）。"""
    if not c.wafers_per_pkg:
        return None
    return k_wafers * accel_share * 1e3 / c.wafers_per_pkg / 1e6 / c.cowos_share


def hbm_bottomup(units_m: float, c: Content) -> float:
    """百万颗 → 十亿 Gb（含封装报废）。"""
    return units_m * 1e6 * c.hbm_gb * GB_TO_GBIT / 1e9


def cowos_bottomup(units_m: float, c: Content) -> float | None:
    """百万颗 → 千片。"""
    if not c.wafers_per_pkg:
        return None
    return units_m * c.cowos_share * c.wafers_per_pkg * 1e3


def verdict(ratio: float | None) -> str:
    if ratio is None:
        return "—"
    d = abs(ratio - 1)
    return "对得上" if d <= TOL_OK else ("大致" if d <= TOL_ROUGH else "对不上")


# ---------------------------------------------------------------- 核对

def epoch_usage(data_dir: Path = DATA) -> dict[tuple[int, str], dict]:
    """Epoch 按消耗季度记的组件用量（只取每个买家的"全部"一行）：HBM 十亿 Gb、CoWoS 千片。"""
    out = {}
    for r in _rows("epoch_components.csv", data_dir):
        if r["family"] != "全部":
            continue
        out[(int(r["year"]), r["buyer"])] = {
            "HBM": float(r["hbm_gb_m"]) * GB_TO_GBIT / 1000 if r["hbm_gb_m"] else None,
            "CoWoS": float(r["cowos_wafers"]) / 1000}
    return out


def history(data_dir: Path = DATA) -> list[dict]:
    """2024–2025，每个买家和全行业：自上而下 vs Epoch 自下而上（按消耗季度），单位是环节自己的单位。

    同时给出"出货颗数 × 规格"（按出货季度）的数，用来说明提前备料的影响。
    全行业的自下而上 = 四家（Epoch，按消耗）+ 华为（出货 × 规格；Epoch 组件数据不含华为）。
    """
    chips, mix, td, units, ep = (load_chips(data_dir), load_mix(data_dir), load_topdown(data_dir),
                                 load_units(data_dir), epoch_usage(data_dir))
    out = []
    for y in (2024, 2025):
        for tier in ("HBM", "CoWoS"):
            tot_bu = tot_sales = 0.0
            for b in BUYERS + ("华为",):
                c = content(y, b, chips, mix) if (y, b) in mix else None
                u = units_range(y, b, units)
                sales = None
                if c and u:
                    sales = hbm_bottomup(u["mid"], c) if tier == "HBM" else cowos_bottomup(u["mid"], c)
                e = ep.get((y, b), {}).get(tier)
                bu = e if e is not None else (sales if b == "华为" and tier == "HBM" else None)
                tot_bu += bu or 0.0
                tot_sales += sales or 0.0
                t = td.get((tier, y, b))
                if b in BUYERS:
                    out.append(_hist_row(y, b, tier, t, bu, sales))
            out.append(_hist_row(y, "全行业", tier, td.get((tier, y, "全行业")), tot_bu, tot_sales))
    return out


def _hist_row(y, b, tier, t, bu, sales) -> dict:
    row = {"year": y, "buyer": b, "tier": tier, "bottomup": bu, "sales_timed": sales,
           "topdown": t, "ratio": None, "ratio_low": None, "ratio_high": None, "verdict": "—"}
    if t and bu:
        row.update(ratio=t["mid"] / bu, ratio_low=t["low"] / bu, ratio_high=t["high"] / bu,
                   verdict=verdict(t["mid"] / bu))
    return row


def packages(data_dir: Path = DATA, years: tuple[int, ...] = (2026, 2027)) -> list[dict]:
    """2026–2027，每个买家：机构的出货预测 vs HBM 路 vs CoWoS 路，单位都是百万颗。"""
    chips, mix, td, units = load_chips(data_dir), load_mix(data_dir), load_topdown(data_dir), load_units(data_dir)
    out = []
    for y in years:
        for b in BUYERS:
            if (y, b) not in mix:
                continue
            c = content(y, b, chips, mix)
            u = units_range(y, b, units)
            row = {"year": y, "buyer": b, "hbm_gb_per_pkg": c.hbm_gb, "units": u,
                   "epoch_partial": epoch_partial(y, b, units)}
            for tier in ("HBM", "CoWoS"):
                t = td.get((tier, y, b))
                if t is None:
                    row[tier] = None
                    continue
                if tier == "HBM":
                    imp = {k: implied_from_hbm(t[k], c) for k in ("low", "mid", "high")}
                else:
                    imp = {k: implied_from_cowos(t[k], c, t["accel_share"]) for k in ("low", "mid", "high")}
                ratio = imp["mid"] / u["mid"] if (u and imp["mid"]) else None
                row[tier] = {"topdown": t, "implied": imp, "ratio": ratio, "verdict": verdict(ratio)}
            out.append(row)
    return out


def totals(data_dir: Path = DATA, years: tuple[int, ...] = (2026, 2027)) -> list[dict]:
    """2026–2027 全行业 HBM：自上而下的总量 vs 已知买家的出货预测 × 每颗用量（按出货季度）。

    华为 2026 年起主要用自研或长鑫的 HBM，不在三大内存厂的总量里，所以不算进来。
    CoWoS 不做全行业比较：各买家的 CoWoS 片数里还有 CPU、交换芯片等，不全是加速器。
    """
    chips, mix, td, units = load_chips(data_dir), load_mix(data_dir), load_topdown(data_dir), load_units(data_dir)
    out = []
    for y in years:
        parts = {}
        for (yy, b) in mix:
            if yy != y or b == "华为":
                continue
            u = units_range(y, b, units)
            if u is None:
                continue
            c = content(y, b, chips, mix)
            parts[b] = {"units": u["mid"], "HBM": hbm_bottomup(u["mid"], c)}
        for tier in ("HBM",):
            t = td.get((tier, y, "全行业"))
            bu = sum(p[tier] or 0.0 for p in parts.values())
            if t is None or not bu:
                continue
            out.append({"year": y, "tier": tier, "topdown": t, "bottomup": bu, "ratio": t["mid"] / bu,
                        "ratio_low": t["low"] / bu, "ratio_high": t["high"] / bu,
                        "parts": {b: p[tier] for b, p in parts.items() if p[tier]}})
    return out


def load_evidence(data_dir: Path = DATA) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for r in _rows("reconcile_evidence.csv", data_dir):
        out.setdefault(r["key"], []).append({**r, "value": float(r["value"])})
    return out


def residual(data_dir: Path = DATA) -> list[dict]:
    """小买家：全行业 − 点名的四家（自上而下）。CoWoS 用各买家的全部片数（含 CPU 等），不只加速器部分。"""
    td = load_topdown(data_dir)
    out = []
    for tier in ("HBM", "CoWoS"):
        for y in YEARS:
            tot = td.get((tier, y, "全行业"))
            named = [td.get((tier, y, b)) for b in BUYERS]
            if tot is None or any(n is None for n in named):
                continue
            s = sum(n["mid"] for n in named)
            out.append({"tier": tier, "year": y, "total": tot["mid"], "named": s, "others": tot["mid"] - s,
                        "others_share": (tot["mid"] - s) / tot["mid"]})
    return out


def generations(data_dir: Path = DATA) -> list[dict]:
    """英伟达按代：出货颗数（百万）、消耗的 HBM（十亿 Gb）、CoWoS（千片）、载板面积（千 m²）。"""
    chips, mix = load_chips(data_dir), load_mix(data_dir)
    fam: dict[tuple[int, str], dict] = {}
    for (y, b), items in mix.items():
        if b != "英伟达":
            continue
        for c, w in items:
            ch = chips[c]
            d = fam.setdefault((y, ch.family), {"year": y, "family": ch.family, "chips": [], "units": 0.0,
                                                 "hbm": 0.0, "cowos": 0.0, "sub_lo": 0.0, "sub_hi": 0.0})
            d["chips"].append(c)
            d["units"] += w
            d["hbm"] += w * ch.hbm_gb / ch.y * GB_TO_GBIT / 1000
            d["cowos"] += w / (ch.ppw * ch.y) * 1000 if ch.ppw else 0.0
            d["sub_lo"] += w * (ch.sub_lo or 0) / 1000
            d["sub_hi"] += w * (ch.sub_hi or 0) / 1000
    order = {f: i for i, f in enumerate(GEN_ORDER)}
    return sorted(fam.values(), key=lambda d: (d["year"], order.get(d["family"], 99)))


def substrate(data_dir: Path = DATA) -> list[dict]:
    """每个买家每年的载板面积需求（千 m²）= 出货颗数 × 平均载板面积。只算有尺寸的芯片，并给出覆盖比例。"""
    chips, mix, units = load_chips(data_dir), load_mix(data_dir), load_units(data_dir)
    out = []
    for y in YEARS:
        for b in BUYERS:
            if (y, b) not in mix:
                continue
            c = content(y, b, chips, mix)
            u = units_range(y, b, units)
            row = {"year": y, "buyer": b, "coverage": c.sub_coverage, "units": u["mid"] if u else None,
                   "lo": None, "hi": None}
            if u and c.sub_lo:
                row["lo"] = u["mid"] * c.sub_coverage * c.sub_lo / 1000
                row["hi"] = u["mid"] * c.sub_coverage * c.sub_hi / 1000
            out.append(row)
    return out


# ---------------------------------------------------------------- ABF 膜面积 → 载板面积

HOPPER_LIKE_MM2 = (3025.0, 3575.0)   # 没有尺寸的单晶粒加速器（TPU v5/v6、Trainium、MI300A、昇腾）按 Hopper 的载板估计


def load_film_assumptions(data_dir: Path = DATA) -> dict[str, dict]:
    return {r["name"]: {**r, "low": float(r["low"]), "mode": float(r["mode"]), "high": float(r["high"])}
            for r in _rows("film_assumptions.csv", data_dir)}


def film_to_substrate(film: float, layers: dict, util: dict, yld: dict) -> dict[str, float]:
    """ABF 膜面积 → 合格载板面积，单位和输入相同。

    每一层增层用一层膜盖满整块板面，所以 膜面积 = 载板面积 × 增层数 ÷（板面利用率 × 良率）。
    反过来：载板面积 = 膜面积 × 板面利用率 × 良率 ÷ 增层数。低 = 利用率、良率取低，层数取高。
    """
    return {"low": film * util["low"] * yld["low"] / layers["high"],
            "mode": film * util["mode"] * yld["mode"] / layers["mode"],
            "high": film * util["high"] * yld["high"] / layers["low"]}


def accel_area(year: int, data_dir: Path = DATA) -> dict:
    """某年 AI 加速器的载板面积（千 m²）：有尺寸的芯片按尺寸；没有尺寸的按 Hopper 估计。"""
    chips, mix = load_chips(data_dir), load_mix(data_dir)
    known_lo = known_hi = est_lo = est_hi = 0.0
    for (y, _b), items in mix.items():
        if y != year:
            continue
        for c, w in items:
            ch = chips[c]
            if ch.sub_lo:
                known_lo += w * ch.sub_lo / 1000
                known_hi += w * ch.sub_hi / 1000
            else:
                est_lo += w * HOPPER_LIKE_MM2[0] / 1000
                est_hi += w * HOPPER_LIKE_MM2[1] / 1000
    return {"known": (known_lo, known_hi), "all": (known_lo + est_lo, known_hi + est_hi)}


def film_check(data_dir: Path = DATA) -> dict:
    """2024 年：ABF 膜面积反推的全行业载板面积，和 AI 加速器载板（自下而上）占多少。"""
    a = load_film_assumptions(data_dir)
    ev = load_evidence(data_dir)
    film24 = next(x["value"] for x in ev["abf_film_demand"] if x["period"] == "2024")   # 百万 m²
    total = film_to_substrate(film24 * 1000, a["layers"], a["utilization"], a["yield"])  # 千 m²
    acc = accel_area(2024, data_dir)
    lo, hi = acc["all"]
    # AI 加速器用掉的膜：面积 × 增层数 ÷（利用率 × 良率）
    f_lo = lo * a["ai_layers"]["low"] / (a["ai_utilization"]["high"] * a["ai_yield"]["high"])
    f_hi = hi * a["ai_layers"]["high"] / (a["ai_utilization"]["low"] * a["ai_yield"]["low"])
    film_k = film24 * 1000
    return {"film24": film24, "total": total, "accel_known": acc["known"], "accel_all": acc["all"],
            "area_share": (lo / total["high"], hi / total["low"]),
            "accel_film": (f_lo, f_hi), "film_share": (f_lo / film_k, f_hi / film_k),
            "claims": ev["ai_share_claim"], "assumptions": a,
            "film28": next(x["value"] for x in ev["abf_film_demand"] if x["period"] == "2028"),
            "ajinomoto": ev["ajinomoto_capacity"][0]["value"], "layer_growth": ev["abf_layer_growth"][0]["value"]}
