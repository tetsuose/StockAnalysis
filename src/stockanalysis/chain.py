"""半导体产业链：把单家公司放回上下游里看。

链条（从上游到下游）：
设计软件与 IP → 制造设备 → 材料 → 晶圆代工 → 存储 → 封装测试与组装 → 芯片设计 → 服务器与系统 → 云计算（终端需求）

做的事（只用财报，不用股价）：
1. 各环节的经济性：利润率、经营资产回报率、资本开支强度、存货天数，以及利润在各环节的分布。
2. 周期：各环节收入增长的波动；公司层面的牛鞭效应（Lee, Padmanabhan & Whang 1997；
   实证口径参考 Cachon, Randall & Schmidt 2007；Bray & Mendelson 2012）。
3. 上下游之间的领先滞后：云厂商资本开支和芯片公司收入、芯片公司收入和上游收入。
4. 存货信号能否预测下一年盈利（Lev & Thiagarajan 1993；Abarbanell & Bushee 1997），
   在全市场和半导体公司里分别复验。
5. 重点公司（默认英伟达）的明细披露：分部、产品、地区、大客户、供应承诺、存货减值。

文献和结论见 docs/research/semiconductor-chain.md。
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from . import benchmark as bm
from .data import fx, sec, xbrl
from .metrics import compute_metrics
from .quarterly import build_quarterly
from .statements import US_BASIS, Statements, build_statements


@dataclass(frozen=True)
class Segment:
    key: str
    name: str
    what: str
    tickers: tuple[str, ...]


SEGMENTS: list[Segment] = [
    Segment("eda", "设计软件与 IP", "芯片设计软件（EDA）和处理器架构授权", ("SNPS", "CDNS", "ARM")),
    Segment("equipment", "制造设备", "光刻、刻蚀、沉积、量测、测试设备", ("ASML", "AMAT", "LRCX", "KLAC", "TER")),
    Segment("materials", "材料", "晶圆制造用的特种化学品和过滤材料", ("ENTG",)),
    Segment("foundry", "晶圆代工", "按芯片设计公司的图纸生产晶圆", ("TSM", "GFS", "UMC")),
    Segment("memory", "存储", "DRAM、高带宽内存 HBM、NAND", ("MU",)),
    Segment("osat", "封装测试与组装", "晶圆切割、封装、测试，光模块等组装", ("AMKR", "ASX", "FN")),
    Segment("chips", "芯片设计（含 IDM）", "设计并销售芯片；IDM 还自己制造", ("NVDA", "AMD", "AVGO", "MRVL", "QCOM", "INTC")),
    Segment("systems", "服务器与系统", "把芯片装成服务器和整机", ("SMCI", "DELL", "HPE")),
    Segment("cloud", "云计算与 AI 服务（终端需求）", "买服务器建数据中心，对外卖算力和服务", ("MSFT", "GOOGL", "AMZN", "META", "ORCL", "CRWV")),
]
SEGMENT_NAME = {s.key: s.name for s in SEGMENTS}
SEGMENT_ORDER = [s.key for s in SEGMENTS]
HYPERSCALERS = ("MSFT", "GOOGL", "AMZN", "META", "ORCL")  # 季度数据从 2015 年前后就齐全

# 不在 SEC 提交 XBRL 财报、但对英伟达很重要的公司（只能在报告里定性说明）
NOT_IN_SEC = [
    ("三星电子 Samsung", "晶圆代工 + 存储", "英伟达 10-K 点名的代工厂和存储供应商"),
    ("SK 海力士 SK hynix", "存储（HBM）", "英伟达 10-K 点名的存储供应商"),
    ("鸿海 Hon Hai / 纬创 Wistron", "服务器组装", "英伟达 10-K 点名的组装测试合同制造商"),
    ("东京电子 Tokyo Electron", "制造设备", "全球主要设备商之一"),
    ("华为 Huawei", "芯片设计", "英伟达 10-K 点名的竞争对手"),
]


# ---------------- 数据 ----------------

@dataclass
class Firm:
    ticker: str
    segment: str
    st: Statements
    q: pd.DataFrame
    notes: list[str] = field(default_factory=list)
    annual: pd.DataFrame = field(init=False)

    def __post_init__(self) -> None:
        t = self.st.table.dropna(subset=["revenue"])
        a = t.join(compute_metrics(t).drop(columns=["revenue"]))
        a["fy_end"] = [self.st.fiscal_year_end[int(y)] for y in a.index]
        a["fx"] = [fx.usd_per_unit(self.st.currency, e - timedelta(days=364), e) for e in a["fy_end"]]
        for c in ("revenue", "operating_income", "net_income", "capex", "gross_profit"):
            a[f"{c}_usd"] = a[c] * a["fx"]
        a["capex_ratio"] = a["capex"] / a["revenue"]
        self.annual = a


def load_firm(ticker: str, segment: str) -> Firm:
    cik = sec.ticker_to_cik(ticker)
    facts, notes = xbrl.fill_missing_annuals(cik, sec.company_facts(cik))
    st = build_statements(facts)
    q = build_quarterly(facts) if st.basis == US_BASIS else pd.DataFrame()
    if st.basis != US_BASIS:
        notes.append(f"外国公司：{st.basis.taxonomy}，报告货币 {st.currency}，只有年度数据；"
                     "美元金额按财年内美联储日度汇率的平均值换算")
    return Firm(ticker, segment, st, q, notes)


def load_chain(segments: list[Segment] = SEGMENTS) -> tuple[dict[str, Firm], list[str]]:
    firms, failed = {}, []
    for s in segments:
        for tk in s.tickers:
            try:
                firms[tk] = load_firm(tk, s.key)
            except Exception as e:  # 个别公司取数失败不影响其他公司
                failed.append(f"{tk}: {e}")
    return firms, failed


# ---------------- 1 各环节经济性 ----------------

SNAPSHOT_COLS = ["revenue_growth", "gross_margin", "operating_margin", "rnoa", "capex_ratio", "dio", "rnd_ratio"]


def snapshot(firms: dict[str, Firm]) -> pd.DataFrame:
    """每家公司最近一个财年。"""
    rows = []
    for tk, f in firms.items():
        a = f.annual
        if a.empty:
            continue
        y = a.index[-1]
        r = {"ticker": tk, "segment": f.segment, "name": f.st.entity, "fiscal_year": int(y),
             "fy_end": a.at[y, "fy_end"], "currency": f.st.currency,
             "revenue_usd": a.at[y, "revenue_usd"], "operating_income_usd": a.at[y, "operating_income_usd"]}
        r.update({c: a.at[y, c] for c in SNAPSHOT_COLS})
        rows.append(r)
    return pd.DataFrame(rows)


def profit_pool(snap: pd.DataFrame) -> pd.DataFrame:
    """各环节最近财年的收入、营业利润合计（美元）及占全链条的比例。"""
    g = snap.groupby("segment").agg(firms=("ticker", "count"), revenue_usd=("revenue_usd", "sum"),
                                    operating_income_usd=("operating_income_usd", "sum"),
                                    median_operating_margin=("operating_margin", "median"),
                                    median_rnoa=("rnoa", "median"), median_capex_ratio=("capex_ratio", "median"))
    g = g.reindex([k for k in SEGMENT_ORDER if k in g.index])
    g["revenue_share"] = g["revenue_usd"] / g["revenue_usd"].sum()
    g["profit_share"] = g["operating_income_usd"] / g["operating_income_usd"].sum()
    g["pooled_margin"] = g["operating_income_usd"] / g["revenue_usd"]
    return g


# ---------------- 2 周期与牛鞭效应 ----------------

def segment_growth(firms: dict[str, Firm], first_year: int = 2011) -> pd.DataFrame:
    """各环节的年度收入增长（固定样本、固定汇率）：行是财年，列是环节。

    每家公司用自己报告货币算增长率，再用上一年美元收入加权。只用两年都有数据的公司，
    所以公司进出样本、汇率变化都不会被算成增长。财年按 Compustat 惯例标注，各公司财年截止月不同。
    """
    rows = []
    for tk, f in firms.items():
        a = f.annual
        prev = a["revenue"].shift(1)
        ok = pd.Series(a.index, index=a.index).diff() == 1
        g = (a["revenue"] / prev - 1).where(ok)
        w = a["revenue_usd"].shift(1).where(ok)
        for y in a.index:
            if pd.notna(g[y]) and pd.notna(w[y]) and y >= first_year:
                rows.append({"fiscal_year": int(y), "segment": f.segment, "g": g[y], "w": w[y]})
    d = pd.DataFrame(rows)
    out = d.groupby(["fiscal_year", "segment"]).apply(
        lambda x: np.average(x["g"], weights=x["w"]), include_groups=False).unstack()
    return out[[k for k in SEGMENT_ORDER if k in out.columns]]


def growth_volatility(growth: pd.DataFrame, last_complete: int) -> pd.DataFrame:
    g = growth[growth.index <= last_complete]
    return pd.DataFrame({"years": g.count(), "mean": g.mean(), "std": g.std(),
                         "worst": g.min(), "decline_share": (g < 0).sum() / g.count()})


def bullwhip_ratio(q: pd.DataFrame, min_quarters: int = 24, window: int = 40) -> dict | None:
    """公司层面的牛鞭效应：生产（采购）波动 ÷ 需求（出货）波动。

    需求 D = 营业成本（按成本计的出货量）；生产 P = 营业成本 + 存货变化。
    用同比差分（t 减 t−4 季度）去掉季节性和趋势，取最近 window 个季度。比值 > 1 表示放大。
    """
    d = q[["cogs", "inventory"]].dropna()
    if len(d) < min_quarters + 5:
        return None
    p = d["cogs"] + d["inventory"].diff()
    dd = (d["cogs"] - d["cogs"].shift(4)).iloc[-window:]
    dp = (p - p.shift(4)).iloc[-window:]
    ok = dd.notna() & dp.notna()
    if ok.sum() < min_quarters or dd[ok].var() == 0:
        return None
    return {"quarters": int(ok.sum()), "ratio": float(dp[ok].var() / dd[ok].var())}


def bullwhip(firms: dict[str, Firm]) -> pd.DataFrame:
    rows = []
    for tk, f in firms.items():
        if f.q.empty:
            continue
        r = bullwhip_ratio(f.q)
        if r:
            rows.append({"ticker": tk, "segment": f.segment, **r})
    return pd.DataFrame(rows)


# ---------------- 3 上下游领先滞后（季度） ----------------

def quarterly_aggregate(firms: dict[str, Firm], tickers: tuple[str, ...] | list[str], item: str) -> pd.DataFrame:
    """若干家公司某个科目按日历季度加总，并给出固定样本的同比增长。"""
    frames = []
    for tk in tickers:
        f = firms.get(tk)
        if f is None or f.q.empty or item not in f.q:
            continue
        s = f.q.groupby("cal_q")[item].sum(min_count=1)
        frames.append(s.rename(tk))
    if not frames:
        return pd.DataFrame()
    w = pd.concat(frames, axis=1).sort_index()
    w.index = pd.PeriodIndex(w.index, freq="Q")
    prev = w.shift(4)
    both = w.notna() & prev.notna()
    yoy = w.where(both).sum(axis=1) / prev.where(both).sum(axis=1) - 1
    return pd.DataFrame({"total": w.sum(axis=1, min_count=1), "firms": w.notna().sum(axis=1),
                         "yoy": yoy.where(both.sum(axis=1) > 0)})


def lead_lag(x: pd.Series, y: pd.Series, lags: range = range(-4, 5)) -> pd.DataFrame:
    """corr(x_t, y_{t+k})：k > 0 表示 x 领先 y k 个季度。"""
    rows = []
    for k in lags:
        z = pd.concat([x, y.shift(-k)], axis=1).dropna()
        rows.append({"lag": k, "corr": float(z.iloc[:, 0].corr(z.iloc[:, 1])) if len(z) > 8 else np.nan,
                     "n": len(z)})
    return pd.DataFrame(rows).set_index("lag")


# ---------------- 4 存货信号能否预测下一年盈利 ----------------

SEMI_SIC = (3674,)


def inventory_signal_frame(p: pd.DataFrame) -> pd.DataFrame:
    """Abarbanell & Bushee (1997) 的存货信号：存货的非预期变化 − 收入的非预期变化。

    %Δx = (x_t − E[x_t]) / E[x_t]，E[x_t] = (x_{t−1} + x_{t−2}) / 2。信号为正表示存货比收入涨得快。
    目标：下一年盈利变化 Δe(t+1) = (净利润_{t+1} − 净利润_t) / 总资产_t；
          下一年毛利率变化 Δgm(t+1)。控制变量：今年盈利变化 Δe(t)。
    """
    d = p[["cik", "fiscal_year", "sic", "revenue", "inventory", "net_income", "total_assets",
           "gross_margin"]].copy()

    def pct_unexpected(col: str) -> pd.Series:
        e = (bm._lag(d, col, 1) + bm._lag(d, col, 2)) / 2
        return ((d[col] - e) / e).where(e > 0)

    d["inv_signal"] = pct_unexpected("inventory") - pct_unexpected("revenue")
    ta_prev = bm._lag(d, "total_assets")
    d["de"] = (d["net_income"] - bm._lag(d, "net_income")) / ta_prev
    d["de_next"] = (bm._lead(d, "net_income") - d["net_income"]) / d["total_assets"]
    d["dgm_next"] = bm._lead(d, "gross_margin") - d["gross_margin"]
    d = d[(d["inventory"] > 0)]
    return d


def fama_macbeth(d: pd.DataFrame, y: str, xs: list[str], min_n: int = 30) -> pd.DataFrame:
    """每年截尾（1%/99%）后做横截面回归，再对年度系数取平均，t 值用年度系数的标准误。"""
    d = d.dropna(subset=[y] + xs).copy()
    for c in [y] + xs:
        d[c] = d.groupby("fiscal_year")[c].transform(bm._winsor)
    coefs = {}
    for yr, g in d.groupby("fiscal_year"):
        if len(g) < min_n:
            continue
        X = np.column_stack([np.ones(len(g))] + [g[c].values for c in xs])
        b, *_ = np.linalg.lstsq(X, g[y].values, rcond=None)
        coefs[int(yr)] = b[1:]
    b = pd.DataFrame(coefs, index=xs).T
    se = b.std() / np.sqrt(len(b))
    return pd.DataFrame({"coef": b.mean(), "t": b.mean() / se, "years": len(b), "obs": len(d)})


def inventory_signal_test(panel: pd.DataFrame) -> tuple[dict, pd.Series]:
    """返回 ({(样本, 目标): 系数表}, 半导体公司-年的存货信号分布)。"""
    core = bm.core_universe(panel)
    d = inventory_signal_frame(core)
    semi = d[d["sic"].isin(SEMI_SIC)]
    out = {}
    for label, sample in (("全市场", d), ("半导体 SIC 3674", semi)):
        for target in ("de_next", "dgm_next"):
            out[(label, target)] = fama_macbeth(sample, target, ["inv_signal", "de"],
                                                min_n=30 if label != "全市场" else 300)
    return out, semi["inv_signal"].dropna()


def inventory_signal_firm(firm: Firm) -> pd.DataFrame:
    a = firm.annual.reset_index().rename(columns={"index": "fiscal_year"})
    a["cik"], a["sic"] = firm.st.cik, None
    d = inventory_signal_frame(a)
    return d.set_index("fiscal_year")[["inv_signal", "de", "de_next", "dgm_next"]]


# ---------------- 5 重点公司明细披露 ----------------

_SUPPLY_TEXT = re.compile(
    r"outstanding inventory purchase (?:and long-term supply (?:and capacity )?)?obligations "
    r"(?:balance was|totaling|totaled) \$ ?([\d,.]+) ?(billion|million)", re.I)


def _plain_text(htm: bytes) -> str:
    t = re.sub(r"<[^>]+>", " ", htm.decode("utf-8", errors="ignore"))
    return re.sub(r"\s+", " ", html.unescape(t))


_SUPPLY_CHANGE = re.compile(
    r"supply (?:and capacity )?commitments (?:increased )?from \$ ?([\d,.]+) ?(billion|million) last quarter "
    r"to \$ ?([\d,.]+) ?(billion|million)", re.I)


def _amount(num: str, unit: str) -> float:
    return float(num.replace(",", "")) * (1e9 if unit.lower() == "billion" else 1e6)


def supply_commitment_change(text: str) -> tuple[float, float] | None:
    """10-Q 和业绩公告的写法："承诺从上季度的 X 增加到 Y"。返回 (上季度, 本季度)。"""
    m = _SUPPLY_CHANGE.search(text)
    return (_amount(m.group(1), m.group(2)), _amount(m.group(3), m.group(4))) if m else None


def supply_obligations_from_text(text: str) -> float | None:
    """正文里"未完成的存货采购和长期供应、产能承诺"金额。

    XBRL 里没有统一的标签（英伟达几乎每年换一个），所以直接读正文这句话。
    年报的写法是"余额为 X"；2027 财年起的 10-Q 改成"从上季度的 X 增加到 Y"，取 Y。
    """
    m = _SUPPLY_TEXT.search(text)
    if m:
        return _amount(m.group(1), m.group(2))
    ch = supply_commitment_change(text)
    return ch[1] if ch else None


def primary_document_text(f: xbrl.Filing) -> str:
    path = xbrl.FILINGS_CACHE / str(f.cik) / f"{f.accession}.htm"
    if not path.exists():
        base = xbrl.ARCHIVE.format(cik=f.cik, acc=f.accession.replace("-", ""))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(xbrl._get(base + f.primary_doc))
    return _plain_text(path.read_bytes())


# 业绩公告：10-Q 要在业绩发布后几周才提交，这段时间里最新一季只有 8-K 附件（新闻稿、CFO 评论）

@dataclass
class EarningsRelease:
    filing: xbrl.Filing
    period_end: date | None
    exhibits: list[str]          # 附件文件名
    text: str                    # 全部附件正文，按文件名顺序拼接


_PERIOD_ENDED = re.compile(r"(?:third|second|first|fourth) quarter (?:of fiscal \d{4} )?ended "
                           r"([A-Z][a-z]+ \d{1,2}, \d{4})")


def _release(cik: int, r: dict, i: int) -> EarningsRelease:
    f = xbrl.Filing(cik, r["accessionNumber"][i], r["form"][i], r["reportDate"][i], r["filingDate"][i],
                    r["primaryDocument"][i])
    base = xbrl.ARCHIVE.format(cik=cik, acc=f.accession.replace("-", ""))
    cache = xbrl.FILINGS_CACHE / str(cik) / f.accession
    names_path = cache / "_exhibits.txt"
    if names_path.exists():
        names = names_path.read_text().split()
    else:
        items = json.loads(xbrl._get(base + "index.json"))["directory"]["item"]
        names = sorted(x["name"] for x in items if x["name"].endswith(".htm")
                       and x["name"] != f.primary_doc and not re.fullmatch(r"R\d+\.htm", x["name"])
                       and "index" not in x["name"])
        cache.mkdir(parents=True, exist_ok=True)
        names_path.write_text("\n".join(names))
    texts = []
    for n in names:
        p = cache / n
        if not p.exists():
            p.write_bytes(xbrl._get(base + n))
        texts.append(_plain_text(p.read_bytes()))
    text = " ".join(texts)
    m = _PERIOD_ENDED.search(text)
    end = datetime.strptime(m.group(1), "%B %d, %Y").date() if m else None
    return EarningsRelease(f, end, names, text)


def earnings_releases(cik: int, since: str = "2022-01-01") -> list[EarningsRelease]:
    """submissions 里全部业绩 8-K（第 2.02 项），新的在前；附件缓存在 data/raw/sec/filings。"""
    r = sec.submissions(cik)["filings"]["recent"]
    items = r.get("items") or [""] * len(r["form"])
    return [_release(cik, r, i) for i, form in enumerate(r["form"])
            if form == "8-K" and "2.02" in items[i] and r["filingDate"][i] >= since]


def latest_earnings_release(cik: int) -> EarningsRelease | None:
    """比最新 10-Q / 10-K 更新的业绩 8-K（第 2.02 项）；没有就返回 None。"""
    r = sec.submissions(cik)["filings"]["recent"]
    periodic = [r["filingDate"][i] for i, f in enumerate(r["form"]) if f in ("10-Q", "10-K", "20-F")]
    last_periodic = max(periodic) if periodic else ""
    items = r.get("items") or [""] * len(r["form"])
    for i, form in enumerate(r["form"]):
        if form == "8-K" and "2.02" in items[i]:
            return _release(cik, r, i) if r["filingDate"][i] > last_periodic else None
    return None


_REV_GUIDE = re.compile(r"Revenue is expected to be \$([\d.]+) billion")
_REV_REPORTED = re.compile(r"revenue for the (?:first|second|third|fourth) quarter (?:of fiscal \d{4} )?ended "
                           r"([A-Z][a-z]+ \d{1,2}, \d{4}),? of \$([\d.]+) billion")


def revenue_guidance_history(releases: list[EarningsRelease], quarterly_revenue: pd.Series) -> pd.DataFrame:
    """每份业绩公告给的下一季收入指引（区间中点），和下一季实际收入比较。

    实际收入优先用 10-Q / 10-K 的 XBRL 单季数；还没有 10-Q 的季度，用下一份业绩公告里的"本季收入"。
    """
    reported: dict[date, float] = {}
    for rel in releases:
        m = _REV_REPORTED.search(rel.text)
        if m:
            reported[datetime.strptime(m.group(1), "%B %d, %Y").date()] = float(m.group(2)) * 1e9
    actual = {d.date(): v for d, v in quarterly_revenue.dropna().items()}
    for d, v in reported.items():
        actual.setdefault(d, v)
    ends = sorted(actual)
    rows = []
    for rel in sorted(releases, key=lambda x: x.filing.filed):
        g = _REV_GUIDE.search(rel.text)
        if not g or rel.period_end is None:
            continue
        nxt = [d for d in ends if 80 <= (d - rel.period_end).days <= 100]
        a = actual[nxt[0]] if nxt else np.nan
        guide = float(g.group(1)) * 1e9
        rows.append({"filed": rel.filing.filed, "quarter_end": nxt[0] if nxt else None,
                     "guide": guide, "actual": a, "surprise": a / guide - 1})
    return pd.DataFrame(rows)


def supply_commitments_quarterly(cik: int, release: EarningsRelease | None = None,
                                 max_filings: int = 6) -> pd.Series:
    """{期末日期: 供应和产能承诺}，来自最近几份 10-Q / 10-K 正文，加上更新的业绩公告。

    "从上季度的 X 增加到 Y"里的 X 也记到上一季度（如果那一季没有自己的数）。
    """
    out: dict[date, float] = {}
    prior: dict[date, float] = {}
    docs = [(date.fromisoformat(f.report_date), primary_document_text(f))
            for f in xbrl.annual_filings(cik, forms=("10-Q", "10-K"))[:max_filings]]
    if release is not None and release.period_end is not None:
        docs.insert(0, (release.period_end, release.text))
    ends = sorted(d for d, _ in docs)
    for end, text in docs:
        v = supply_obligations_from_text(text)
        if v is not None:
            out[end] = v
        ch = supply_commitment_change(text)
        earlier = [d for d in ends if d < end]
        if ch and earlier:
            prior[earlier[-1]] = ch[0]
    for d, v in prior.items():
        out.setdefault(d, v)
    return pd.Series(out, dtype=float).sort_index()


@dataclass
class Disclosures:
    filings: list[xbrl.Filing]
    platform: pd.DataFrame       # 按市场平台的收入
    segment_revenue: pd.DataFrame
    segment_oi: pd.DataFrame
    geography: pd.DataFrame      # 按客户开票地的收入
    customers: pd.DataFrame      # 直接客户占收入的比例（每个 ≥10% 的客户一列）
    supply: pd.DataFrame         # 供应承诺、预付、减值等
    text_quotes: dict[str, str]


def _customers(df: pd.DataFrame, period_ends: list[str]) -> pd.DataFrame:
    """直接客户占总收入的比例（从大到小）。

    只取以收入为基准、按客户拆分、不按地区拆分的数；每年只用当年自己那份年报
    （以后年报里的比较数有时只列当年仍 ≥10% 的客户，会漏掉一些）。
    同一份年报里，同一客户可能既有"占总收入"又有"占某分部"的标注，优先用不带分部维度的。
    没有披露的年份记为 0：英伟达年报的说法是"没有客户占总收入 10% 或以上"。
    """
    c = df[df["tag"] == "ConcentrationRiskPercentage1"].copy()
    c["d"] = c["dims"].map(dict)
    c = c[c["d"].map(lambda d: d.get("ConcentrationRiskByBenchmarkAxis") in
                     ("SalesRevenueNetMember", "RevenueFromContractWithCustomerMember")
                     and "MajorCustomersAxis" in d and "StatementGeographicalAxis" not in d)]
    c = c[c["end"] == c["report_date"]]
    c["customer"] = c["d"].map(lambda d: d["MajorCustomersAxis"])
    c["by_segment"] = c["d"].map(lambda d: "StatementBusinessSegmentsAxis" in d)
    c = c.sort_values("by_segment").drop_duplicates(["end", "customer"], keep="first")
    out = {e: sorted(c.loc[c["end"] == e, "value"], reverse=True) for e in period_ends}
    width = max((len(v) for v in out.values()), default=0)
    return pd.DataFrame({e: v + [np.nan] * (width - len(v)) for e, v in out.items()},
                        index=[f"客户 {i + 1}" for i in range(width)]).T.sort_index()


def _nondim(df: pd.DataFrame, tag: str, dims: tuple = ()) -> pd.Series:
    s = df[(df["tag"] == tag) & (df["dims"] == dims)].sort_values("filed")
    s = s.drop_duplicates("end", keep="last")
    return s.set_index("end")["value"]


def disclosures(cik: int, max_filings: int = 8) -> Disclosures:
    fs = xbrl.annual_filings(cik, ("10-K",))[:max_filings]
    df = pd.concat([xbrl.load_instance(f) for f in fs], ignore_index=True)
    seg_axis = "StatementBusinessSegmentsAxis"
    supply_text = {}
    quotes = {}
    for f in fs:
        text = primary_document_text(f)
        v = supply_obligations_from_text(text)
        if v is not None:
            supply_text[f.report_date] = v
        m = re.search(r"((?:For fiscal year \d{4}, )?[Ss]ales to (?:one|a) (?:direct )?customer[^.]{0,300}\.)", text)
        if m and f is fs[0]:
            quotes["customers"] = m.group(1)
    supply = pd.DataFrame({
        "供应和产能承诺（正文）": pd.Series(supply_text),
        "预付供应和产能协议（非流动）": pd.concat([_nondim(df, "PrepaidSupplyAgreementsNoncurrent"),
                                     _nondim(df, "PrepaidSupplyAndCapacityAgreementsNoncurrent")]
                                    ).groupby(level=0).last(),
        "存货": _nondim(df, "InventoryNet"),
        "存货减值": _nondim(df, "InventoryWriteDown"),
        "超额采购承诺计提（负债）": _nondim(df, "ExcessInventoryPurchaseObligationsCurrent"),
    }).sort_index()
    oc = df[(df["tag"] == "OtherCommitment") & (df["dims"].map(len) == 1)]
    for member, label in (("MultiYearCloudServiceAgreementCommitmentsMember", "多年期云服务采购承诺"),
                          ("InvestmentCommitmentsMember", "投资承诺")):
        s = oc[oc["dims"].map(lambda d: d[0][1] == member)].set_index("end")["value"]
        if len(s):
            supply[label] = s
    tw_end = df[(df["tag"] == "ConcentrationRiskPercentage1")
                & df["dims"].map(lambda d: ("MajorCustomersAxis", "UnitedStatesAndEuropeBasedEndCustomersMember") in d)]
    if len(tw_end):
        quotes["tw_end_customers"] = f"{tw_end['value'].iloc[-1]:.0%}"
    return Disclosures(
        filings=fs,
        platform=xbrl.dimensional(df, "Revenues", "ProductOrServiceAxis"),
        segment_revenue=xbrl.dimensional(df, "Revenues", seg_axis, extra_dims=1),
        segment_oi=xbrl.dimensional(df, "OperatingIncomeLoss", seg_axis, extra_dims=1),
        geography=xbrl.dimensional(df, "Revenues", "StatementGeographicalAxis"),
        customers=_customers(df, sorted({f.report_date for f in fs})),
        supply=supply,
        text_quotes=quotes,
    )


def concentration_index(shares: pd.Series) -> float:
    """Patatoukas (2012) 的客户集中度：各大客户收入占比的平方和。

    只能用披露出来的 ≥10% 客户，所以是下限。
    """
    s = shares.dropna()
    return float((s**2).sum())


def calendar_year_capex(firms: dict[str, Firm], tickers=HYPERSCALERS) -> pd.DataFrame:
    """云厂商资本开支按日历年加总（只算四个季度都有的公司-年）。"""
    rows = {}
    for tk in tickers:
        f = firms.get(tk)
        if f is None or f.q.empty:
            continue
        s = f.q.groupby("cal_q")["capex"].sum(min_count=1)
        s.index = pd.PeriodIndex(s.index, freq="Q")
        by_year = s.groupby(s.index.year).agg(["sum", "count"])
        rows[tk] = by_year["sum"].where(by_year["count"] == 4)
    return pd.DataFrame(rows).sort_index()
