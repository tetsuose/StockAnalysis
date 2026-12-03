"""英伟达 2027 年供给的第一性原理模型：逻辑晶圆 → CoWoS 封装 → HBM → ABF 载板 → 整机组装。

每个环节 k 算两样东西：
- 英伟达在这个环节能用的资源 A_k（晶圆片数、HBM 位数、载板数、机柜数）；
- 每百万颗 B300、Rubin 各用多少资源 c_b、c_r。
出货颗数：先满足 Rubin，再把剩下的资源给 B300，都不超过公司计划的需求颗数（和 linked.py 的规则相同）。
"按计划结构的上限"：环节 k 最多能支持多少颗 GPU（B300 和 Rubin 按计划的比例），U_k = A_k ÷ (m_b c_b + m_r c_r)。

不确定的变量按三角分布抽样（data/supplychain/nvda_supply_model.toml 的 低 / 中 / 高），
收入和每股盈利沿用 nvidia.py 的算法，价格和成本取中心值（Rubin 2.0 倍、涨价 15%、成本中档），
所以结果的分布只反映供给的不确定性。

主要算式：
- 每片晶圆的晶粒数 = π r² ÷ A − π d ÷ √(2A)（r = 150 mm，d = 300 mm）
- 良率 = e^(−A·D0)（泊松），有缺陷的晶粒有一部分可以屏蔽后使用：有效良率 = Y + (1 − Y) × 可降级比例
- 每颗 GPU 两个计算晶粒
- CoWoS 资源 = 英伟达 GPU 用的 CoWoS-L 片数（机构按买家拆分的需求 × 满足率）；
  每片当年能出货的颗数 = 几何良品数（Epoch：B300 16 个位置、Rubin 9 个，乘封装良率）× 校准系数 × 备料时差，
  后两项用 2024–2025 年逐层核对的结果（三项相乘正好等于回测的每片约 10 颗）
- HBM：英伟达能拿到的 = 自己按计划需要的量 × min(1, 全行业满足率 × 优先系数)，两种 GPU 都用（每颗 288 GB）；
  其中 HBM4 = 总量 × HBM4 比例，只给 Rubin
- 载板：英伟达能拿到的 = 自己按计划需要的量 × min(1, (1 − 全行业短缺比例) × 优先系数)；Rubin 每颗用约 1.4 个 B300 当量
- 整机：机柜数 × 72 ÷ 装进机柜的比例

HBM 和载板不估"英伟达占全行业的份额"，而是用"自己的需求 × 满足率 × 优先系数"：机构公布的是按买家拆分的需求和
全行业缺口，份额是结果。2027 年谷歌 TPU、AMD 的需求增长更快，英伟达的需求占比本身就在下降（HBM 从 2025 年的
约 68% 降到 2027 年预测的约 37%），这样写不需要另外猜份额。
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .inputs import DATA, Dataset
from .nvidia import Nvidia

MODEL_FILE = DATA / "nvda_supply_model.toml"
KINDS = ("数据", "数据区间", "估计")
STAGES = ("逻辑晶圆（N3，Rubin）", "逻辑晶圆（4NP，B300）", "CoWoS 封装", "HBM 总量", "HBM4（Rubin）",
          "ABF 载板", "整机组装")
WAFER_R, WAFER_D = 150.0, 300.0


@dataclass(frozen=True)
class Var:
    key: str
    label: str
    stage: str
    unit: str
    low: float
    mode: float
    high: float
    kind: str
    src: tuple[str, ...]
    as_of: str
    note: str


def load_vars(path: Path = MODEL_FILE) -> dict[str, Var]:
    raw = tomllib.loads(path.read_text())
    return {k: Var(k, v["label"], v["stage"], v["unit"], float(v["low"]), float(v["mode"]), float(v["high"]),
                   v["kind"], tuple(v["src"]), v["as_of"], v["note"])
            for k, v in raw["vars"].items()}


def validate_vars(vs: dict[str, Var], sources: dict[str, dict]) -> list[str]:
    problems = []
    for v in vs.values():
        if not v.low <= v.mode <= v.high:
            problems.append(f"{v.key}：要求 低 ≤ 中 ≤ 高")
        if v.kind not in KINDS:
            problems.append(f"{v.key}：kind 只能是 {KINDS}")
        if v.kind == "数据" and not v.low == v.mode == v.high:
            problems.append(f"{v.key}：数据类的低、中、高必须相同")
        if v.kind == "估计" and "SM-GUESS" not in v.src:
            problems.append(f"{v.key}：估计类必须引用 SM-GUESS")
        problems += [f"{v.key}：来源 {s} 不在 sources.toml" for s in v.src if s not in sources]
        if not v.note:
            problems.append(f"{v.key}：缺少 note")
    return problems


# ------------------------------------------------------------ 物理关系
def dies_per_wafer(area_mm2):
    return math.pi * WAFER_R ** 2 / area_mm2 - math.pi * WAFER_D / np.sqrt(2 * area_mm2)


def effective_yield(area_mm2, d0, salvage):
    y = np.exp(-area_mm2 / 100 * d0)
    return y + (1 - y) * salvage


def cowos_ppw(x: dict) -> tuple:
    """每片 CoWoS 当年能出货的颗数：几何良品数 × 校准系数 × 备料时差（B300, Rubin）。"""
    k = x["cowos_calib"] * x["cowos_timing"]
    return x["cowos_geo_b300"] * k, x["cowos_geo_rubin"] * k


def gpus_per_wafer(area_mm2, d0, salvage):
    return dies_per_wafer(area_mm2) * effective_yield(area_mm2, d0, salvage) / 2


def stages(x: dict, gb_per_gpu: float, demand_b: float, demand_r: float) -> dict[str, tuple]:
    """每个环节：(英伟达能用的资源, 每百万颗 B300 用量, 每百万颗 Rubin 用量)。x 的值可以是数或数组。
    demand_b、demand_r 是计划需求颗数（百万），用来算英伟达自己需要多少 HBM 和载板。"""
    hbm_per_m = gb_per_gpu * 8 / 1000                      # 十亿 Gb / 百万颗
    gpw_r = gpus_per_wafer(x["die_area_mm2"], x["d0_n3"], x["salvage"])
    gpw_b = gpus_per_wafer(x["die_area_mm2"], x["d0_n4"], x["salvage"])
    zero = 0.0 * gpw_r
    ppw_b, ppw_r = cowos_ppw(x)
    hbm_need = (demand_b + demand_r) * hbm_per_m
    hbm_total = hbm_need * np.minimum(1.0, x["hbm_fill"] * x["hbm_priority"])
    sub_need = demand_b * 1.0 + demand_r * x["rubin_sub_idx"]
    sub_alloc = sub_need * np.minimum(1.0, (1 - x["abf_gap"]) * x["abf_priority"])
    return {
        "逻辑晶圆（N3，Rubin）": (x["n3_kwpm_nvda"] * 12, zero, 1000 / gpw_r),
        "逻辑晶圆（4NP，B300）": (x["n4_kwpm_nvda"] * 12, 1000 / gpw_b, zero),
        "CoWoS 封装": (x["nvda_cowos_gpu_kw"] + zero, 1000 / ppw_b, 1000 / ppw_r),
        "HBM 总量": (hbm_total + zero, hbm_per_m + zero, hbm_per_m + zero),
        "HBM4（Rubin）": (hbm_total * x["hbm4_share"], zero, hbm_per_m + zero),
        "ABF 载板": (sub_alloc + zero, 1.0 + zero, x["rubin_sub_idx"] + zero),
        "整机组装": (x["racks_k"] / 1000 * 72 / x["rack_frac"], 1.0 + zero, 1.0 + zero),
    }


def ship(st: dict, demand_b: float, demand_r: float):
    """先满足 Rubin，再给 B300；都不超过需求。返回 (B300, Rubin)，百万颗。"""
    rubin = demand_r
    for a, cb, cr in st.values():
        rubin = np.minimum(rubin, np.where(cr > 0, a / np.where(cr > 0, cr, 1), np.inf))
    b300 = demand_b
    for a, cb, cr in st.values():
        left = a - rubin * cr
        b300 = np.minimum(b300, np.where(cb > 0, left / np.where(cb > 0, cb, 1), np.inf))
    return np.maximum(b300, 0.0), rubin


def ceilings(st: dict, mix_b: float, mix_r: float) -> dict[str, np.ndarray]:
    """按计划结构，每个环节最多支持的 GPU 颗数（百万）。"""
    return {k: a / (mix_b * cb + mix_r * cr) for k, (a, cb, cr) in st.items()}


# ------------------------------------------------------------ 经济：收入、成本对颗数是线性的
@dataclass(frozen=True)
class Econ:
    rev_b: float
    rev_r: float
    cogs_b: float
    cogs_r: float
    uncon_rev: float
    uncon_cogs: float
    opex: float
    other: float
    tax: float
    shares: float

    def eps(self, b300, rubin):
        rev = self.rev_b * b300 + self.rev_r * rubin + self.uncon_rev
        cogs = self.cogs_b * b300 + self.cogs_r * rubin + self.uncon_cogs
        return (rev - cogs - self.opex + self.other) * (1 - self.tax) / self.shares

    def revenue(self, b300, rubin):
        return self.rev_b * b300 + self.rev_r * rubin + self.uncon_rev


def econ(m: Nvidia, rubin_ratio: float | None = None, price_up: float | None = None,
         cost_case: str = "center") -> Econ:
    ratio = m.rubin_ratio if rubin_ratio is None else rubin_ratio
    price = 1 + (m.price_up if price_up is None else price_up)
    asp_r = m.asp_b300 * ratio
    ub = m.unit_cost("B300", m.asp_b300, cost_case)
    ur = m.unit_cost("Rubin", asp_r, cost_case)
    return Econ(rev_b=m.asp_b300 * price / m.compute_frac, rev_r=asp_r * price / m.compute_frac,
                cogs_b=ub.base + ub.delta, cogs_r=ur.base + ur.delta,
                uncon_rev=m.uncon, uncon_cogs=(1 - m.gm_a) * m.uncon,
                opex=m.opex, other=m.other_inc, tax=m.tax, shares=m.shares)


# ------------------------------------------------------------ 模拟
@dataclass
class Simulation:
    vars: dict[str, Var]
    draws: pd.DataFrame          # 每次抽样的输入
    ceil: pd.DataFrame           # 每个环节的上限（按计划结构）
    out: pd.DataFrame            # 出货、收入、每股盈利、最紧的环节
    mode_case: dict              # 所有变量取"中"时的结果
    demand_b: float
    demand_r: float
    econ: Econ

    @property
    def demand_total(self) -> float:
        return self.demand_b + self.demand_r


class SupplyModel:
    def __init__(self, ds: Dataset, vars: dict[str, Var] | None = None):
        self.ds = ds
        self.m = Nvidia(ds)
        self.vars = vars or load_vars()
        self.gb = self.m.hbm_gb_b300
        if self.m.hbm_gb_rubin != self.gb:
            raise ValueError("模型假设 B300 和 Rubin 每颗 HBM 容量相同")

    @property
    def demand(self) -> tuple[float, float]:
        return self.m.plan_b300, self.m.plan_rubin

    def evaluate(self, x: dict) -> dict:
        """一组输入（数或数组）→ 各环节上限、出货、收入、每股盈利。"""
        db, dr = self.demand
        st = stages(x, self.gb, db, dr)
        ce = ceilings(st, db / (db + dr), dr / (db + dr))
        b300, rubin = ship(st, db, dr)
        e = econ(self.m)
        keys = list(ce)
        stack = np.stack([np.broadcast_to(ce[k], np.shape(b300)) for k in keys])
        return {"ceil": ce, "b300": b300, "rubin": rubin, "units": b300 + rubin,
                "rev": e.revenue(b300, rubin), "eps": e.eps(b300, rubin),
                "binding": np.array(keys, dtype=object)[np.argmin(stack, axis=0)],
                "overall": np.min(stack, axis=0)}

    def mode_inputs(self) -> dict[str, float]:
        return {k: v.mode for k, v in self.vars.items()}

    def simulate(self, n: int = 20000, seed: int = 20261203) -> Simulation:
        rng = np.random.default_rng(seed)
        x = {}
        for k, v in self.vars.items():
            x[k] = np.full(n, v.mode) if v.low == v.high else rng.triangular(v.low, v.mode, v.high, n)
        r = self.evaluate(x)
        mode = self.evaluate(self.mode_inputs())
        db, dr = self.demand
        out = pd.DataFrame({"b300": r["b300"], "rubin": r["rubin"], "units": r["units"], "rev": r["rev"],
                            "eps": r["eps"], "binding": r["binding"], "overall": r["overall"]})
        out["demand_met"] = out["units"] >= db + dr - 1e-9
        mode_case = {k: np.asarray(v).item() for k, v in mode.items() if k != "ceil"}
        mode_case["ceil"] = {k: float(v) for k, v in mode["ceil"].items()}
        return Simulation(self.vars, pd.DataFrame(x), pd.DataFrame(r["ceil"]), out, mode_case,
                          db, dr, econ(self.m))

    def tornado(self) -> pd.DataFrame:
        """其他变量取"中"，一个变量取低 / 高时的每股盈利和出货颗数。按每股盈利的摆动排序。"""
        base = self.mode_inputs()
        b = self.evaluate(base)
        rows = []
        for k, v in self.vars.items():
            if v.low == v.high:
                continue
            lo = self.evaluate(base | {k: v.low})
            hi = self.evaluate(base | {k: v.high})
            rows.append({"key": k, "label": v.label, "stage": v.stage, "kind": v.kind,
                         "eps_low": float(lo["eps"]), "eps_high": float(hi["eps"]),
                         "units_low": float(lo["units"]), "units_high": float(hi["units"]),
                         "swing": abs(float(hi["eps"]) - float(lo["eps"]))})
        t = pd.DataFrame(rows).sort_values("swing", ascending=False).reset_index(drop=True)
        t.attrs["base_eps"] = float(b["eps"])
        t.attrs["base_units"] = float(b["units"])
        return t


def summarize(sim: Simulation) -> dict:
    """页面和报告用的汇总（纯 Python 类型，可直接转成 JSON）。"""
    q = lambda s: {p: float(np.percentile(s, p)) for p in (10, 50, 90)}  # noqa: E731
    ceil = {k: q(sim.ceil[k]) | {"mode": sim.mode_case["ceil"][k]} for k in sim.ceil.columns}
    bind = sim.out["binding"].where(sim.out["overall"] < sim.demand_total, "需求（供给都够）")
    share = bind.value_counts(normalize=True)
    return {
        "n": len(sim.out),
        "demand": {"b300": sim.demand_b, "rubin": sim.demand_r, "total": sim.demand_total},
        "ceil": ceil,
        "overall": q(sim.out["overall"]),
        "units": q(sim.out["units"]),
        "rev": q(sim.out["rev"]),
        "eps": q(sim.out["eps"]),
        "eps_full_demand": float(sim.econ.eps(sim.demand_b, sim.demand_r)),
        "demand_met_share": float(sim.out["demand_met"].mean()),
        "binding_share": {str(k): float(v) for k, v in share.items()},
        "mode_case": {"units": float(sim.mode_case["units"]), "eps": float(sim.mode_case["eps"]),
                      "rev": float(sim.mode_case["rev"]), "binding": str(sim.mode_case["binding"]),
                      "b300": float(sim.mode_case["b300"]), "rubin": float(sim.mode_case["rubin"])},
        "eps_hist": _hist(sim.out["eps"].to_numpy()),
    }


def _hist(x: np.ndarray, width: float = 0.25) -> list[dict]:
    lo, hi = math.floor(x.min() / width) * width, math.ceil(x.max() / width) * width
    edges = np.arange(lo, hi + width / 2, width)
    counts, edges = np.histogram(x, bins=edges)
    return [{"lo": float(a), "hi": float(b), "share": float(c / len(x))} for a, b, c in zip(edges[:-1], edges[1:], counts)]
