"""不变倍数下的隐含股价（派生输出）。

假设：市场给的市盈率倍数不变。
  倍数     = 基准日收盘价 ÷ 基准每股盈利（一致预期）
  隐含股价 = 情景每股盈利 × 倍数
这不是目标价，也不是估值模型：倍数本身没有被检验，低倍数里可能有治理、周期等利润以外的因素。
本模块只被 `stockanalysis implied-price` 调用，结果写进单独的报告，不进 SEC 基本面报告和供应链经营报告。
"""

from __future__ import annotations

from dataclasses import dataclass

from .inputs import Dataset
from .memory import MemoryResult
from .nvidia import Nvidia

ASSUMPTION = "前提：市场给的倍数不变（隐含股价 = 情景每股盈利 × 基准日收盘价 ÷ 基准每股盈利）。不是目标价，不构成投资建议。"


@dataclass(frozen=True)
class Multiple:
    price: float
    price_date: str
    eps: float
    eps_label: str

    @property
    def value(self) -> float:
        return self.price / self.eps

    def implied(self, eps: float) -> float:
        return eps * self.value

    def change(self, eps: float) -> float:
        """隐含股价相对基准日收盘价的变化。"""
        return self.implied(eps) / self.price - 1


def nvda_multiple(ds: Dataset) -> Multiple:
    """149.30 ÷ 16.61 = 8.9886（01 核对表 V1）。"""
    return Multiple(price=ds["market.close_2026_11_25"], price_date=ds.input("market.close_2026_11_25").as_of,
                    eps=ds["consensus.eps_fy28"], eps_label="2028 财年每股盈利一致预期")


def nvda_rows(model: Nvidia) -> list[tuple[str, float, float, float]]:
    """(情景, 每股盈利, 隐含股价, 相对基准收盘价)。"""
    m = nvda_multiple(model.ds)
    sc = model.scenarios()
    order = ["A", "B", "C", "C1", "C-low", "C-cost", "C-str", "A'", "B'", "C'", "C1'", "C'-low", "C'-cost", "C'-str"]
    rows = [(k, sc[k].eps, m.implied(sc[k].eps), m.change(sc[k].eps)) for k in order]
    for tag in ("C-cost", "C'-cost"):
        r = model.guide_reconciliation(tag)
        rows.append((f"{tag}，涨价 {r.price_needed:.1%} 守住 72.5%", r.at_price.eps, m.implied(r.at_price.eps),
                     m.change(r.at_price.eps)))
    return rows


def memory_multiples(ds: Dataset, res: MemoryResult) -> dict[str, Multiple]:
    """美光、闪迪：11-25 收盘价 ÷ 折成 2027 日历年的一致预期（03 核对表 V1、V6）。"""
    return {"MU": Multiple(ds["market.mu_close_2026_11_25"], ds.input("market.mu_close_2026_11_25").as_of,
                           res.mu.consensus_cy27, "2027 日历年一致预期（FY27、FY28 按月份加权）"),
            "SNDK": Multiple(ds["market.sndk_close_2026_11_25"], ds.input("market.sndk_close_2026_11_25").as_of,
                             res.sndk.consensus_cy27, "2027 日历年一致预期（FY27、FY28 各半）")}
