"""AMD 占位。

v8 框架第 8 节：AMD 同样要加价格、结构和成本，但涨价幅度、MI455X 每颗收入、AMD 的 HBM4 合约价
都没有核实来源，「13.79 美元对 17.61 美元」在补上以前不宜发。所以这里的演算入口在定价输入核验之前一律拒绝。
"""

from __future__ import annotations

from .inputs import Dataset, UnverifiedInputError  # noqa: F401  (UnverifiedInputError 供调用方捕获)

PRICING_KEYS = ("pricing.price_increase_2027", "pricing.mi455x_revenue_per_gpu_k", "pricing.hbm4_contract_increase_2027")


def missing_inputs(ds: Dataset) -> list:
    """还没核验的定价输入。"""
    return [ds.input(k) for k in PRICING_KEYS if ds.input(k).status != "verified" or ds.input(k).is_placeholder]


def price_mix_cost_eps(ds: Dataset) -> float:
    """加上价格、结构和成本后的 AMD 每股盈利。定价输入核验之前抛出 UnverifiedInputError。"""
    ds.require(PRICING_KEYS, allowed=("verified",))
    raise NotImplementedError("AMD 的价格、结构和成本演算还没有建：定价输入核验后再按 nvidia.py 的结构补")


def cost_pressure_vs_nvidia(ds: Dataset, nvda_cost_share: float) -> dict:
    """同样的内存成本涨幅，对 AMD 毛利率的压力约是英伟达的几倍（v8 §8.4 的读法）。
    依赖 mi455x_hbm_gb（只有搜索摘要，未核验），结果只能作方向参考。"""
    cost_share = 1 - ds["known.gm_q4_26_guide"]
    return {"amd_cost_share": cost_share, "nvda_cost_share": nvda_cost_share,
            "pressure_multiple": cost_share / nvda_cost_share,
            "hbm_per_gpu_vs_rubin": ds["known.mi455x_hbm_gb"] / 288,
            "depends_on_unverified": [i.key for i in ds.with_status("unverified", ["known.mi455x_hbm_gb"])]}
