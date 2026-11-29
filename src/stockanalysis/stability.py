"""时间维度：收入和盈利的稳定性、持续性、可预测性。

文献基准（见框架文档第 6 层）：
- Fama & French (2000)：盈利能力（盈利/总资产）偏离均值的部分每年约回归 38%。
- Chan, Karceski & Lakonishok (2003)：利润增长率几乎不持续，收入增长略好。
- Dichev & Tang (2009)：历史盈利波动越大，未来盈利越难预测。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

FF2000_REVERSION = 0.38  # 每年回归比例
MIN_HISTORY = 3  # 样本外预测至少需要的历史年数


@dataclass
class Stat:
    name: str
    value: float | None
    unit: str  # "pct" / "x" / "n"
    note: str = ""


def _ar1(x: pd.Series) -> tuple[float | None, int]:
    """一阶自回归系数（去均值后 x_t 对 x_{t-1} 回归的斜率）。只用连续年份。"""
    x = x.dropna()
    prev = x.shift(1)
    ok = (pd.Series(x.index, index=x.index).diff() == 1) & prev.notna()
    y, z = x[ok], prev[ok]
    if len(y) < 4:
        return None, len(y)
    z_c, y_c = z - z.mean(), y - y.mean()
    denom = float((z_c**2).sum())
    return (float((z_c * y_c).sum() / denom) if denom > 0 else None), len(y)


def _cagr(rev: pd.Series) -> float | None:
    rev = rev.dropna()
    if len(rev) < 2 or rev.iloc[0] <= 0 or rev.iloc[-1] <= 0:
        return None
    years = rev.index[-1] - rev.index[0]
    return float((rev.iloc[-1] / rev.iloc[0]) ** (1 / years) - 1)


def revenue_forecast_errors(rev: pd.Series) -> pd.DataFrame:
    """逐年做样本外一年期收入预测，返回每年两种方法的绝对百分比误差。

    随机游走：明年 = 今年。
    带漂移：明年 = 今年 × (1 + 过去最多 5 年增长率的中位数)。
    """
    rev = rev.dropna()
    g = rev.pct_change()
    rows = []
    for i in range(MIN_HISTORY, len(rev) - 1):
        if rev.index[i + 1] - rev.index[i] != 1:
            continue
        past_g = g.iloc[max(1, i - 4): i + 1].dropna()
        actual, last = rev.iloc[i + 1], rev.iloc[i]
        drift = last * (1 + float(past_g.median()))
        rows.append({
            "fiscal_year": int(rev.index[i + 1]),
            "rw_ape": abs(last / actual - 1),
            "drift_ape": abs(drift / actual - 1),
        })
    return pd.DataFrame(rows).set_index("fiscal_year") if rows else pd.DataFrame()


def roa_forecast_errors(roa: pd.Series) -> pd.DataFrame:
    """逐年做样本外一年期 ROA 预测，返回绝对误差（百分点）。

    随机游走：明年 = 今年。
    均值回归：明年 = 历史均值 + (1 − 0.38) × (今年 − 历史均值)。
    """
    roa = roa.dropna()
    rows = []
    for i in range(MIN_HISTORY, len(roa) - 1):
        if roa.index[i + 1] - roa.index[i] != 1:
            continue
        hist_mean = float(roa.iloc[: i + 1].mean())
        last, actual = roa.iloc[i], roa.iloc[i + 1]
        mr = hist_mean + (1 - FF2000_REVERSION) * (last - hist_mean)
        rows.append({
            "fiscal_year": int(roa.index[i + 1]),
            "rw_ae": abs(last - actual),
            "mr_ae": abs(mr - actual),
        })
    return pd.DataFrame(rows).set_index("fiscal_year") if rows else pd.DataFrame()


def summarize(m: pd.DataFrame) -> list[Stat]:
    rev, g = m["revenue"].dropna(), m["revenue_growth"].dropna()
    out: list[Stat] = []
    span = f"{int(rev.index[0])}–{int(rev.index[-1])}" if len(rev) else "无数据"
    out.append(Stat("收入数据年份", float(len(rev)), "n", span))

    # 稳定性
    out.append(Stat("收入复合增长率", _cagr(rev), "pct", span))
    out.append(Stat("收入增长率均值", float(g.mean()) if len(g) else None, "pct"))
    out.append(Stat("收入增长率标准差", float(g.std()) if len(g) > 2 else None, "pct", "越小越稳"))
    out.append(Stat("收入下滑年份占比", float((g < 0).mean()) if len(g) else None, "pct"))
    gm = m["gross_margin"].dropna()
    out.append(Stat("毛利率标准差", float(gm.std()) if len(gm) > 2 else None, "pct",
                    "毛利率稳定通常说明定价能力稳定"))
    roa = m["roa"].dropna()
    out.append(Stat("ROA 标准差", float(roa.std()) if len(roa) > 2 else None, "pct",
                    "Dichev & Tang (2009)：越大，未来盈利越难预测"))
    rnoa = m["rnoa"].dropna()
    out.append(Stat("RNOA 标准差", float(rnoa.std()) if len(rnoa) > 2 else None, "pct"))

    # 持续性
    b, n = _ar1(m["roa"])
    out.append(Stat("ROA 一阶自相关", b, "x",
                    f"样本 {n} 对；大样本基准约 {1 - FF2000_REVERSION:.2f}（Fama & French 2000）"
                    + ("；样本少，噪声大" if n < 10 else "")))
    b, n = _ar1(m["revenue_growth"])
    out.append(Stat("收入增长率一阶自相关", b, "x",
                    f"样本 {n} 对；接近 0 表示今年增长快不代表明年也快"))

    # 可预测性（样本外）
    re = revenue_forecast_errors(m["revenue"])
    if len(re):
        out.append(Stat("收入预测误差·随机游走", float(re["rw_ape"].mean()), "pct",
                        f"{len(re)} 个样本外年份的平均绝对百分比误差"))
        out.append(Stat("收入预测误差·带漂移", float(re["drift_ape"].mean()), "pct"))
    ra = roa_forecast_errors(m["roa"])
    if len(ra):
        out.append(Stat("ROA 预测误差·随机游走", float(ra["rw_ae"].mean()), "pct",
                        f"{len(ra)} 个样本外年份的平均绝对误差"))
        out.append(Stat("ROA 预测误差·均值回归", float(ra["mr_ae"].mean()), "pct"))
    return out
