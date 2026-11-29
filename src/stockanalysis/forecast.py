"""样本外检验：过去的财务报表和行业供需，能不能预测下一年的净利润？

做法（只用财报，不用股价）：
- 在第 t 年年报公布后做预测，目标是 t+1 年净利润。所有变量都除以 t 年末总资产。
- 模型在全市场面板上用过去最多 10 年的数据做混合回归（pooled OLS），
  只用 t+1 ≤ 预测起点的样本，所以没有用到未来信息。
- 模型逐层增加信息，看每一层有没有让样本外误差变小。

文献：
- 只用会计数据的横截面盈利预测模型：Hou, van Dijk & Zhang (2012, JAE)；
  Li & Mohanram (2014, RAST) 的 EP 模型和 RI 模型。
- ATO 和毛利率变化：Fairfield & Yohn (2001)；Soliman (2008)。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import benchmark as bm

TRAIN_YEARS = 10
MIN_TRAIN = 3000

BASE = ["e", "neg", "e_neg"]
MODELS: dict[str, tuple[str, list[str] | None]] = {
    "M0": ("随机游走：明年 = 今年", None),
    "M1": ("EP 模型：今年利润", BASE),
    "M2": ("RI 模型：+ 账面权益、应计、分红", BASE + ["b", "acc", "div", "dd"]),
    "M3": ("+ 前两年利润（多年历史）", BASE + ["b", "acc", "div", "dd", "e_l1", "e_l2"]),
    "M4": ("+ 供需：公司和行业收入增长", BASE + ["b", "acc", "div", "dd", "e_l1", "e_l2",
                                     "rev_g", "ind_g"]),
    "M5": ("+ 经营驱动：ATO、毛利率变化", BASE + ["b", "acc", "div", "dd", "e_l1", "e_l2",
                                     "rev_g", "ind_g", "d_ato", "d_gm"]),
    "M6": ("先知对照：+ 明年真实的行业收入增长（实际不可用）",
           BASE + ["b", "acc", "div", "dd", "e_l1", "e_l2", "rev_g", "ind_g", "d_ato", "d_gm",
                   "ind_g_next"]),
    "M7": ("锚定今年：明年 = 今年 + 向自身过去 5 年均值回归 + 应计", ["dev5", "acc"]),
    "M8": ("M7 + 供需：公司和行业收入增长", ["dev5", "acc", "rev_g", "ind_g"]),
}
# 锚定模型：回归目标是 (明年 − 今年)，即今年利润的系数固定为 1，
# 只估计偏离自身历史均值的部分回归多少。这样长期高盈利的公司不会被拉向全市场平均。
ANCHORED = {"M7", "M8"}
FEATURES = sorted({f for _, fs in MODELS.values() if fs for f in fs})


def industry_growth(p: pd.DataFrame) -> pd.Series:
    """同 SIC 两位码其他公司的合计收入增长（剔除公司自己）。只用两年都有收入的公司。"""
    prev = bm._lag(p, "revenue")
    both = p["revenue"].notna() & prev.notna()
    cur_sum = p["revenue"].where(both).groupby([p["sic2"], p["fiscal_year"]]).transform("sum")
    prev_sum = prev.where(both).groupby([p["sic2"], p["fiscal_year"]]).transform("sum")
    own_cur, own_prev = p["revenue"].where(both, 0), prev.where(both, 0)
    g = (cur_sum - own_cur) / (prev_sum - own_prev) - 1
    return g.where((prev_sum - own_prev) > 0)


def build_features(panel: pd.DataFrame) -> pd.DataFrame:
    p = bm.core_universe(panel)
    ta = p["total_assets"]
    f = pd.DataFrame({"cik": p["cik"], "fiscal_year": p["fiscal_year"], "ta": ta,
                      "ni": p["net_income"], "name": p.get("name")})
    f["e"] = p["net_income"] / ta
    f["neg"] = (p["net_income"] < 0).astype(float).where(p["net_income"].notna())
    f["e_neg"] = f["e"] * f["neg"]
    f["b"] = p["equity"] / ta
    f["acc"] = (p["net_income"] - p["cfo"]) / ta
    f["div"] = p["dividends"].fillna(0) / ta
    f["dd"] = (p["dividends"].fillna(0) > 0).astype(float)
    # 前几年利润也除以 t 年总资产，保持同一个规模基准
    f["e_l1"] = bm._lag(p, "net_income", 1) / ta
    f["e_l2"] = bm._lag(p, "net_income", 2) / ta
    f["rev_g"] = p["revenue"] / bm._lag(p, "revenue") - 1
    f["ind_g"] = industry_growth(p)
    ato = p["revenue"] / ta
    f["d_ato"] = ato - bm._lag(p.assign(ato=ato), "ato")
    gm = p["gross_profit"] / p["revenue"]
    f["d_gm"] = (gm - bm._lag(p.assign(gm=gm), "gm")).fillna(0)
    f["ind_g_next"] = bm._lead(p.assign(ig=f["ind_g"]), "ig")
    r = p["net_income"] / ta  # 每年用当年总资产缩放的 ROA
    past = pd.concat([bm._lag(p.assign(r=r), "r", k) for k in range(1, 6)], axis=1)
    f["dev5"] = f["e"] - past.mean(axis=1).where(past.notna().all(axis=1))
    f["ni_next"] = bm._lead(p, "net_income")
    f["y"] = f["ni_next"] / ta
    return f.replace([np.inf, -np.inf], np.nan).reset_index(drop=True)


def _winsor_frame(x: pd.DataFrame, bounds: dict[str, tuple[float, float]]) -> pd.DataFrame:
    return pd.DataFrame({c: x[c].clip(*bounds[c]) for c in x.columns}, index=x.index)


@dataclass
class Fit:
    coef: np.ndarray
    cols: list[str]
    bounds: dict[str, tuple[float, float]]
    n: int


def fit(train: pd.DataFrame, cols: list[str], anchored: bool = False) -> Fit | None:
    d = train.dropna(subset=cols + ["y", "e"])
    if anchored:
        d = d.assign(y=d["y"] - d["e"])
    if len(d) < MIN_TRAIN:
        return None
    use = cols + ["y"]
    bounds = {c: (d[c].quantile(0.01), d[c].quantile(0.99)) for c in use}
    # 哑变量不截尾
    for c in ("neg", "dd"):
        if c in bounds:
            bounds[c] = (0.0, 1.0)
    w = _winsor_frame(d[use], bounds)
    X = np.column_stack([np.ones(len(w)), w[cols].to_numpy()])
    coef, *_ = np.linalg.lstsq(X, w["y"].to_numpy(), rcond=None)
    return Fit(coef, cols, bounds, len(d))


def predict(model: Fit, x: pd.DataFrame) -> pd.Series:
    w = _winsor_frame(x[model.cols], {c: model.bounds[c] for c in model.cols})
    X = np.column_stack([np.ones(len(w)), w.to_numpy()])
    return pd.Series(X @ model.coef, index=x.index).where(x[model.cols].notna().all(axis=1))


def run_oos(feat: pd.DataFrame, first_origin: int = 2014, last_origin: int | None = None) -> pd.DataFrame:
    """逐年滚动的样本外预测。返回每个公司-年的实际值和各模型预测值（都除以 t 年总资产）。"""
    last_origin = last_origin or int(feat["fiscal_year"].max())
    out = []
    coefs = {}
    for t in range(first_origin, last_origin + 1):
        train = feat[(feat["fiscal_year"] + 1 <= t) & (feat["fiscal_year"] >= t - TRAIN_YEARS)]
        test = feat[(feat["fiscal_year"] == t) & feat["y"].notna()].copy()
        if test.empty:
            continue
        test["origin"] = t
        test["M0"] = test["e"]
        for name, (_, cols) in MODELS.items():
            if cols is None:
                continue
            anchored = name in ANCHORED
            m = fit(train, cols, anchored)
            pred = predict(m, test) if m else np.nan
            test[name] = test["e"] + pred if anchored else pred
            if m:
                coefs[f"{t}:{name}"] = dict(zip(["const"] + cols, m.coef))
        out.append(test)
    res = pd.concat(out, ignore_index=True)
    res.attrs["coefs"] = coefs
    return res


def error_summary(res: pd.DataFrame, models: list[str] | None = None) -> pd.DataFrame:
    """同一批样本（所有模型都有预测）上的误差比较。误差以 t 年总资产的百分比计。"""
    models = models or list(MODELS)
    d = res.dropna(subset=models + ["y"])
    rows = []
    base = (d["M0"] - d["y"]).abs()
    for m in models:
        ae = (d[m] - d["y"]).abs()
        diff = ae - base
        # 按年份求平均差，再对年份做 t 检验，避免同一年公司之间相关导致 t 值虚高
        by_year = diff.groupby(d["origin"]).mean()
        t = by_year.mean() / (by_year.std() / np.sqrt(len(by_year))) if len(by_year) > 1 else np.nan
        rows.append({"模型": m, "说明": MODELS[m][0], "平均绝对误差": ae.mean(),
                     "中位绝对误差": ae.median(), "比随机游走更准的比例": float((ae < base).mean()),
                     "相对随机游走的误差变化": diff.mean(), "t 值（按年）": t,
                     "样本数": len(d)})
    return pd.DataFrame(rows)
