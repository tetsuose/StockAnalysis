"""两条路径互相核对：供应链情景的输入（data/supplychain/）↔ SEC 文件原文。

供应链情景的输入大多来自公司文件、研究机构和媒体，手工录入。其中有一部分本来就是公司向 SEC 提交的数字
（10-Q 的 XBRL、业绩 8-K 附件的新闻稿和 CFO 评论），这里逐条从 SEC 原文重新取数，和录入值比较。
只核对"数和原文是否一致"，不核对外部估计（研究机构、媒体）本身对不对。

每条核对绑定一个季度：业绩公告换成下一季以后，正则会读到新季度的数，所以期末日期对不上的条目直接标"不适用"，
不拿新数去比旧输入。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

from . import chain as sc
from .chain import EarningsRelease

TOLERANCE = 0.005   # 相对差 ≤ 0.5% 算一致（录入值有四舍五入）


@dataclass(frozen=True)
class Fact:
    label: str
    pattern: str                    # 在业绩公告正文里找；没有捕获组 = 找到这句话就取 value_if_found
    groups: tuple[int, ...] = (1,)  # 多个组取平均（指引区间取中点）
    scale: float = 1.0              # 原文单位 → 情景单位
    unit: str = "十亿美元"
    key: str | None = None          # 对应的情景输入；None 表示只展示，不核对
    value_if_found: float | None = None


# 英伟达 2027 财年第三季度（截至 2026-10-25）的业绩 8-K：新闻稿、CFO 评论、补充财务信息
NVDA_PERIOD = date(2026, 10, 25)
NVDA_FACTS = [
    Fact("第三季度收入", r"Revenue \$ ([\d,]+) \$ [\d,]+ \$ [\d,]+ \$ [\d,]+", scale=1e-3, key="corporate.rev_q3fy27"),
    Fact("前三季度收入", r"Revenue \$ [\d,]+ \$ [\d,]+ \$ ([\d,]+) \$ [\d,]+", scale=1e-3, key="base.rev_9m_fy27"),
    Fact("第三季度数据中心收入", r"Data Center \$([\d.]+) \$[\d.]+ \$[\d.]+", key="demand.dc_rev_q3fy27"),
    Fact("数据中心收入同比增速", r"Data Center \$[\d.]+ \$[\d.]+ \$[\d.]+ -?\d+ % (\d+) %", scale=0.01, unit="比例",
         key="demand.dc_growth_q3fy27"),
    Fact("上年同期数据中心收入", r"Data Center \$[\d.]+ \$[\d.]+ \$([\d.]+)", key="price_evidence.dc_rev_q3fy26"),
    Fact("其中：超大规模云厂商", r"Hyperscale ([\d.]+) [\d.]+ [\d.]+"),
    Fact("其中：AI 云、工业和企业", r"AI Clouds, Industrial, & Enterprise ([\d.]+) [\d.]+ [\d.]+"),
    Fact("上年同期：超大规模云厂商", r"Hyperscale [\d.]+ [\d.]+ ([\d.]+)"),
    Fact("上年同期：AI 云、工业和企业", r"AI Clouds, Industrial, & Enterprise [\d.]+ [\d.]+ ([\d.]+)"),
    Fact("第三季度对华 Hopper 出货", r"to China during the quarter were \$([\d.]+) billion", key="demand.china_hopper_q3fy27"),
    Fact("第四季度指引里的中国数据中心算力收入", r"not assuming any Data Center compute revenue from China",
         groups=(), key="demand.china_q4_guide", value_if_found=0.0),
    Fact("第四季度收入指引", r"Revenue is expected to be \$([\d.]+) billion", key="base.rev_q4_guide_fy27"),
    Fact("第四季度毛利率指引（区间中点）", r"gross margins are expected to be between ([\d.]+)% and ([\d.]+)%",
         groups=(1, 2), scale=0.01, unit="比例", key="base.gm_q4_fy27"),
    Fact("2027 财年税率指引（区间中点）", r"tax rates to be between ([\d.]+)% and ([\d.]+)%",
         groups=(1, 2), scale=0.01, unit="比例", key="base.tax_rate"),
    Fact("第三季度稀释股数", r"Diluted ([\d,]+) [\d,]+ [\d,]+ [\d,]+", scale=1e-3, unit="十亿股", key="base.diluted_shares"),
    Fact("上年同期稀释股数", r"Diluted [\d,]+ ([\d,]+) [\d,]+ [\d,]+", scale=1e-3, unit="十亿股", key="corporate.shares_q3fy26"),
    Fact("供应和产能承诺", r"supply commitments increased from \$\d+ billion last quarter to \$(\d+) billion",
         key="corporate.supply_commit_total"),
    Fact("上季度供应和产能承诺", r"supply commitments increased from \$(\d+) billion last quarter", key="corporate.supply_commit_prior"),
    Fact("其中 2028 财年到期", r"Supply and capacity \$ [\d—]+ \$ (\d+)", key="corporate.supply_commit_fy28"),
    Fact("云服务协议和未起租的数据中心租约", r"commitments together of \$(\d+) billion", key="demand.cloud_lease_commit"),
    Fact("新云协议（或有承诺）", r"Neocloud agreements \(1\) (?:\$ [\d—]+ ){6}\$ (\d+)", key="demand.neocloud_contingent"),
    Fact("担保敞口合计", r"Total \$ ([\d.]+) Balance Sheet", key="demand.guarantee_exposure"),
    Fact("存货", r"Inventories ([\d,]+) [\d,]+ Prepaid", scale=1e-3),
    Fact("年初存货", r"Inventories [\d,]+ ([\d,]+) Prepaid", scale=1e-3),
    Fact("应收账款", r"Accounts receivable, net ([\d,]+) [\d,]+", scale=1e-3),
    Fact("应收账款周转天数（DSO）", r"Accounts receivable was \$[\d.]+ billion with (\d+) days", unit="天"),
    Fact("前三季度经营现金流", r"Net cash provided by operating activities ([\d,]+) [\d,]+ ([\d,]+)", groups=(2,), scale=1e-3),
    Fact("前三季度净利润", r"Net income \$ [\d,]+ \$ [\d,]+ \$ ([\d,]+) \$ [\d,]+", scale=1e-3),
    Fact("前三季度权益证券收益（税前）", r"Gains from equity securities, net \([\d,]+\) \([\d,]+\) \(([\d,]+)\) \([\d,]+\) [A-Z]", scale=1e-3),
    Fact("前三季度应收账款增加", r"Accounts receivable \([\d,]+\) \([\d,]+\) \(([\d,]+)\) \([\d,]+\) [A-Z]", scale=1e-3),
    Fact("前三季度存货增加", r"Inventories \([\d,]+\) \([\d,]+\) \(([\d,]+)\) \([\d,]+\) [A-Z]", scale=1e-3),
    Fact("第三季度营业成本", r"Cost of revenue ([\d,]+) [\d,]+ [\d,]+ [\d,]+", scale=1e-3),
]
# 现金流量表是四列（本季、上年同季、前三季度、上年前三季度）；CFO 评论里的调节表是五列，用"四列后接字母"排除
CUSTOMERS = re.compile(r"For the first nine months of fiscal year \d{4}, (\w+) direct customers represented ([^.]*?) of total revenue")


def extract(release: EarningsRelease, facts: list[Fact]) -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for f in facts:
        m = re.search(f.pattern, release.text)
        if not m:
            out[f.label] = None
        elif not f.groups:
            out[f.label] = f.value_if_found
        else:
            vals = [float(m.group(g).replace(",", "")) for g in f.groups]
            out[f.label] = sum(vals) / len(vals) * f.scale
    return out


def customer_shares(release: EarningsRelease) -> list[float]:
    """前三季度占总收入 ≥10% 的直接客户。"""
    m = CUSTOMERS.search(release.text)
    return [float(x) / 100 for x in re.findall(r"(\d+)%", m.group(2))] if m else []


def check(ds, release: EarningsRelease | None, period: date = NVDA_PERIOD,
          facts: list[Fact] = NVDA_FACTS) -> pd.DataFrame:
    """每条有情景输入的事实一行：情景值、SEC 原文值、相对差、结论、情景输入的核验状态。"""
    rows = []
    applicable = release is not None and release.period_end == period
    got = extract(release, facts) if applicable else {}
    for f in facts:
        if f.key is None:
            continue
        inp = ds.input(f.key)
        sec_v = got.get(f.label)
        if not applicable:
            verdict, diff = "不适用（最新业绩公告不是这个季度）", None
        elif sec_v is None:
            verdict, diff = "原文里没找到", None
        else:
            diff = (inp.value - sec_v) / abs(sec_v) if sec_v else inp.value - sec_v
            verdict = "一致" if abs(diff) <= TOLERANCE else "不一致"
        rows.append({"key": f.key, "label": f.label, "unit": f.unit, "scenario": inp.value, "sec": sec_v,
                     "diff": diff, "verdict": verdict, "status": inp.status})
    return pd.DataFrame(rows)


@dataclass
class Latest:
    """重点公司最新一季：业绩公告里的数、和情景输入的核对、供应承诺的季度序列。"""
    release: EarningsRelease
    facts: dict[str, float | None]
    customers: list[float]
    checks: pd.DataFrame
    commitments: pd.Series        # 美元
    cogs_q: pd.Series             # 季度营业成本（美元），含业绩公告那一季
    guidance: pd.DataFrame        # 历次下一季收入指引和实际收入


def build_latest(firm: sc.Firm, ds=None) -> Latest | None:
    """目前只为英伟达写了取数规则；其他公司返回 None。ds 默认读 data/supplychain/nvda.toml。"""
    if firm.ticker != "NVDA":
        return None
    release = sc.latest_earnings_release(firm.st.cik)
    if release is None:
        return None
    if ds is None:
        from .supplychain.inputs import load
        ds = load("nvda")
    facts = extract(release, NVDA_FACTS)
    cogs = firm.q["cogs"].dropna().copy()
    if release.period_end is not None and facts.get("第三季度营业成本") is not None:
        cogs.loc[pd.Timestamp(release.period_end)] = facts["第三季度营业成本"] * 1e9
    guidance = sc.revenue_guidance_history(sc.earnings_releases(firm.st.cik), firm.q["revenue"])
    return Latest(release, facts, customer_shares(release), check(ds, release),
                  sc.supply_commitments_quarterly(firm.st.cik, release), cogs.sort_index(), guidance)
