"""半导体产业链报告：reports/semiconductor_chain.md。"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from . import benchmark as bm
from . import supply_chain as sc
from .report import _fmt

PLATFORM_LABELS = {
    "DataCenterMember": "数据中心", "ComputeMember": "　其中：计算", "NetworkingMember": "　其中：网络",
    "GamingMember": "游戏", "ProfessionalVisualizationMember": "专业可视化", "AutomotiveMember": "汽车",
    "OEMAndOtherMember": "OEM 及其他",
}
GEO_LABELS = {"US": "美国", "TW": "中国台湾", "ChinaIncludingHongKongMember": "中国大陆（含香港）",
              "SG": "新加坡", "OtherCountriesMember": "其他国家和地区"}
SEGMENT_LABELS = {"ComputeAndNetworkingMember": "计算与网络", "GraphicsMember": "图形"}

# 英伟达 2026 财年 10-K 第一部分（业务、竞争）点名的关系。没点名的标"推断"。
RELATION = {
    "TSM": "供应商：晶圆代工、CoWoS 封装（点名）",
    "MU": "供应商：存储（点名）",
    "FN": "供应商：组装测试（点名）",
    "AMD": "竞争对手（点名）", "INTC": "竞争对手（点名）",
    "AVGO": "竞争对手：SoC、网络（点名）", "MRVL": "竞争对手：网络（点名）", "QCOM": "竞争对手：SoC（点名）",
    "HPE": "竞争对手：网络（点名）；也是服务器厂商",
    "MSFT": "竞争对手：自研芯片（点名）；也属于云服务商客户类别",
    "GOOGL": "竞争对手：自研芯片（点名）；也属于云服务商客户类别",
    "AMZN": "竞争对手：自研芯片（点名）；也属于云服务商客户类别",
    "META": "推断：云服务/AI 公司客户类别（未点名）", "ORCL": "推断：云服务商客户类别（未点名）",
    "CRWV": "推断：云服务商客户类别（未点名）",
    "DELL": "推断：OEM 直接客户类别（未点名）", "SMCI": "推断：系统集成商直接客户类别（未点名）",
    "ASML": "间接上游：台积电的设备供应商", "AMAT": "间接上游：台积电的设备供应商",
    "LRCX": "间接上游：台积电的设备供应商", "KLAC": "间接上游：台积电的设备供应商",
    "TER": "间接上游：芯片测试设备", "ENTG": "间接上游：晶圆厂材料",
    "SNPS": "上游：芯片设计软件", "CDNS": "上游：芯片设计软件", "ARM": "上游：CPU 架构授权",
    "GFS": "同环节：其他代工厂", "UMC": "同环节：其他代工厂", "AMKR": "同环节：其他封测厂", "ASX": "同环节：其他封测厂",
}


def _bn(v) -> str:
    return _fmt(v, "bn")


def _pct(v) -> str:
    return _fmt(v, "pct")


def _x(v) -> str:
    return _fmt(v, "x")


def _fy(end: str | date) -> str:
    """英伟达等公司按财年结束的日历年命名：截至 2026-01-25 的财年叫 FY2026。"""
    return f"FY{pd.Timestamp(end).year}"


def render_chain(firms: dict[str, sc.Firm], focus: str, disc: sc.Disclosures | None,
                 inv_test: dict | None, failed: list[str], semi_signal: pd.Series | None = None) -> str:
    snap = sc.snapshot(firms)
    pool = sc.profit_pool(snap)
    growth = sc.segment_growth(firms)
    # 最近一个几乎所有环节都有数据的财年（最新财年很多公司还没出年报）
    last_complete = int(growth.index[growth.notna().sum(axis=1) >= len(growth.columns) - 1].max())
    vol = sc.growth_volatility(growth, last_complete)
    bw = sc.bullwhip(firms)
    f = firms[focus]

    out = [f"# 半导体产业链与 {f.st.entity}", "",
           f"- 生成日期：{date.today()}；数据：SEC EDGAR（companyfacts、10-K/20-F 的 XBRL 实例文档和正文），"
           "汇率：美联储 H.10（FRED）",
           f"- 样本：{len(firms)} 家在 SEC 提交 XBRL 财报的公司，分 {len(sc.SEGMENTS)} 个环节；重点公司：{focus}",
           "- 只分析经营和财务，不涉及股价，不构成投资建议。方法和文献见 "
           "`docs/research/semiconductor-supply-chain.md`。", ""]

    notes = ["财年：表里的\"财年\"按 Compustat 惯例标注（1–5 月结束的财年算上一年），各公司截止月份不同，"
             "最近财年最多相差约 9 个月，所以同一列不是同一段时间。英伟达表格另用公司自己的叫法（FY2026 = 截至 2026 年 1 月）。",
             "外国公司（ASML、台积电、联电、格芯、日月光、Arm）只有年报，没有季度数；金额按财年内平均汇率换成美元，"
             "增长率用报告货币计算。IFRS 公司的金融资产、债务口径和 US GAAP 不完全一样，RNOA 仅供参考。"]
    for tk, fm in firms.items():
        notes += [f"{tk}：{n}" for n in fm.notes if "外国公司" not in n]
    notes += [f"取数失败：{x}" for x in failed]
    out += ["## 需要注意", ""] + [f"- {n}" for n in notes] + [""]

    # ---------- 一 结构 ----------
    out += ["## 一、产业链结构", "",
            "从上游到下游。\"和英伟达的关系\"来自英伟达 2026 财年 10-K 第一部分（业务、竞争）；"
            "10-K 不点名客户，标\"推断\"的是按 10-K 描述的客户类别归的。", "",
            "| 环节 | 做什么 | 样本公司 | 和英伟达的关系 |", "|---|---|---|---|"]
    for s in sc.SEGMENTS:
        names = "<br>".join(f"{tk} {firms[tk].st.entity}" for tk in s.tickers if tk in firms)
        rel = "<br>".join(f"{tk}：{RELATION.get(tk, '—')}" for tk in s.tickers if tk in firms and tk != focus)
        out.append(f"| {s.name} | {s.what} | {names} | {rel or '—'} |")
    out += ["", "不在样本里（不向 SEC 提交 XBRL 财报）但很重要的公司：", "",
            "| 公司 | 环节 | 说明 |", "|---|---|---|"]
    out += [f"| {a} | {b} | {c} |" for a, b, c in sc.NOT_IN_SEC]
    out.append("")

    # ---------- 二 经济性 ----------
    out += ["## 二、各环节的经济性（各公司最近财年）", "",
            "| 环节 | 公司 | 财年截止 | 收入（十亿美元） | 收入增长 | 毛利率 | 营业利润率 | RNOA | 资本开支/收入 | 存货天数 | 研发/收入 |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for _, r in snap.iterrows():
        out.append(f"| {sc.SEGMENT_NAME[r.segment]} | {r.ticker} | {r.fy_end} | {_bn(r.revenue_usd)} | "
                   f"{_pct(r.revenue_growth)} | {_pct(r.gross_margin)} | {_pct(r.operating_margin)} | "
                   f"{_pct(r.rnoa)} | {_pct(r.capex_ratio)} | {_fmt(r.dio, 'n')} | {_pct(r.rnd_ratio)} |")
    out += ["", "RNOA = 税后经营利润 ÷ 平均净经营资产（见基本面框架）。空白表示公司没有披露该科目"
            "（例如 KLA 不报营业利润，Cadence、HPE、Oracle 不报营业成本）。", "",
            "### 利润分布", "",
            "| 环节 | 公司数 | 收入合计（十亿美元） | 收入占比 | 营业利润合计 | 利润占比 | 合计营业利润率 | 资本开支/收入中位数 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k, r in pool.iterrows():
        out.append(f"| {sc.SEGMENT_NAME[k]} | {int(r.firms)} | {_bn(r.revenue_usd)} | {_pct(r.revenue_share)} | "
                   f"{_bn(r.operating_income_usd)} | {_pct(r.profit_share)} | {_pct(r.pooled_margin)} | "
                   f"{_pct(r.median_capex_ratio)} |")
    fr = snap.set_index("ticker").loc[focus]
    chain_oi = snap["operating_income_usd"].sum()
    out += ["", f"{focus} 一家的营业利润 {_bn(fr.operating_income_usd)} 十亿美元，占样本全链条营业利润的 "
            f"{_pct(fr.operating_income_usd / chain_oi)}，收入只占 {_pct(fr.revenue_usd / snap['revenue_usd'].sum())}。"
            "云计算环节的收入包括广告、电商、软件等和芯片无关的业务，所以这张表只说明各环节公司的规模和赚钱能力，"
            "不是\"芯片相关利润\"的精确分配。", ""]

    # ---------- 三 周期 ----------
    out += ["## 三、周期：上游的波动是不是更大", "",
            "### 3.1 各环节收入增长（固定样本、固定汇率）", "",
            "每个环节只用相邻两年都有数据的公司，各公司用报告货币算增长率，再按上一年美元收入加权。", "",
            "| 财年 | " + " | ".join(sc.SEGMENT_NAME[c] for c in growth.columns) + " |",
            "|---|" + "---:|" * len(growth.columns)]
    for y, row in growth.iterrows():
        out.append(f"| {y} | " + " | ".join(_pct(v) for v in row) + " |")
    out += ["", f"### 3.2 波动汇总（{int(growth.index.min())}–{last_complete} 财年）", "",
            "| 环节 | 年数 | 平均增长 | 增长标准差 | 最差一年 | 下滑年份占比 |", "|---|---:|---:|---:|---:|---:|"]
    for k, r in vol.iterrows():
        out.append(f"| {sc.SEGMENT_NAME[k]} | {int(r.years)} | {_pct(r['mean'])} | {_pct(r['std'])} | "
                   f"{_pct(r.worst)} | {_pct(r.decline_share)} |")
    out += ["", "### 3.3 公司层面的牛鞭效应", "",
            "牛鞭效应：越往上游，订单和生产的波动越大（Lee, Padmanabhan & Whang 1997）。"
            "这里用 Cachon, Randall & Schmidt (2007)、Bray & Mendelson (2012) 的公司层面口径："
            "比值 = 生产波动 ÷ 需求波动，需求 = 营业成本，生产 = 营业成本 + 存货变化，"
            "都取同比差分（去掉季节性），用最近 40 个季度。比值 > 1 表示公司把需求波动放大后传给了上游。"
            "外国公司没有季度数据，不在表里。", "",
            "| 环节 | 公司 | 季度数 | 牛鞭比值 |", "|---|---|---:|---:|"]
    for _, r in bw.assign(o=bw["segment"].map(sc.SEGMENT_ORDER.index)).sort_values(["o", "ratio"]).iterrows():
        out.append(f"| {sc.SEGMENT_NAME[r.segment]} | {r.ticker} | {r.quarters} | {r.ratio:.2f} |")
    med = bw.groupby("segment")["ratio"].median()
    out += ["", "各环节中位数：" + "；".join(f"{sc.SEGMENT_NAME[k]} {med[k]:.2f}"
                                       for k in sc.SEGMENT_ORDER if k in med.index) + "。",
            f"{int((bw['ratio'] > 1).sum())}/{len(bw)} 家公司的比值大于 1。"
            "软件和云公司的营业成本主要是服务成本、存货很少，比值接近 1 是口径决定的，不代表管理得好。", ""]

    # ---------- 四 领先滞后 ----------
    capex = sc.calendar_year_capex(firms)
    cap_q = sc.quarterly_aggregate(firms, sc.HYPERSCALERS, "capex")
    out += ["## 四、上下游的领先滞后", ""]
    if disc is not None and "DataCenterMember" in disc.platform:
        dc = disc.platform["DataCenterMember"]
        total = capex.sum(axis=1, min_count=len(sc.HYPERSCALERS))
        out += [f"### 4.1 云厂商资本开支和 {focus} 数据中心收入", "",
                "云厂商 = 微软、Alphabet、亚马逊、Meta、甲骨文，资本开支按日历年加总（现金流量表里购建固定资产的支出）。"
                f"{focus} 财年截至 1 月底，FY2026 约等于 2025 日历年。", "",
                "| 日历年 | 5 家云厂商资本开支（十亿美元） | 同比 | 英伟达财年 | 数据中心收入 | 数据中心收入 ÷ 云厂商资本开支 |",
                "|---:|---:|---:|---|---:|---:|"]
        for end, v in dc.items():
            cy = pd.Timestamp(end).year - 1
            c = total.get(cy, np.nan)
            prev = total.get(cy - 1, np.nan)
            out.append(f"| {cy} | {_bn(c)} | {_pct(c / prev - 1 if prev else np.nan)} | {_fy(end)} | {_bn(v)} | "
                       f"{_pct(v / c if c else np.nan)} |")
        out += ["", "比值只是参照，不是英伟达在云厂商资本开支里的份额：资本开支还包括土地、厂房、电力设备、"
                "其他公司的芯片，亚马逊还包括物流仓储；融资租赁形式的设备不在现金资本开支里（微软、甲骨文较多）；"
                "英伟达的数据中心收入也来自企业、各国政府项目、新兴云厂商和中国客户。", ""]
    nv_q = sc.quarterly_aggregate(firms, [focus], "revenue")
    pairs = [("5 家云厂商资本开支", cap_q, f"{focus} 收入", nv_q),
             (f"{focus} 收入", nv_q, "设备商收入（AMAT、LRCX、KLAC、TER）",
              sc.quarterly_aggregate(firms, ["AMAT", "LRCX", "KLAC", "TER"], "revenue")),
             (f"{focus} 收入", nv_q, "美光收入", sc.quarterly_aggregate(firms, ["MU"], "revenue")),
             (f"{focus} 收入", nv_q, "服务器厂商收入（SMCI、DELL、HPE）",
              sc.quarterly_aggregate(firms, ["SMCI", "DELL", "HPE"], "revenue"))]
    out += ["### 4.2 季度同比增长的相关系数", "",
            "按日历季度对齐（季度中点所在的季度），各序列取固定样本同比增长。"
            "滞后 k > 0 表示前者领先后者 k 个季度。", "",
            "| 前者 | 后者 | " + " | ".join(f"k={k}" for k in range(-4, 5)) + " | 季度数 |",
            "|---|---|" + "---:|" * 10]
    peaks = []
    for a, xa, b, xb in pairs:
        ll = sc.lead_lag(xa["yoy"], xb["yoy"])
        out.append(f"| {a} | {b} | " + " | ".join(f"{v:.2f}" for v in ll["corr"]) + f" | {int(ll['n'].max())} |")
        k = int(ll["corr"].idxmax())
        if k > 0:
            desc = f" {a} 领先 {b} 约 {k} 个季度"
        elif k < 0:
            desc = f" {b} 领先 {a} 约 {-k} 个季度"
        else:
            desc = "同期相关最高"
        peaks.append(f"{a} 与 {b}：最高相关 {ll['corr'].max():.2f}，在 k = {k}，即{desc}")
    out += [""] + [f"- {x}" for x in peaks]
    out += ["", "增长率本身有很强的持续性，相邻季度高度相关，有效样本远少于季度数，"
            "这些相关系数只能描述过去十几年的形态，不能当成统计检验。", ""]

    # ---------- 五 重点公司 ----------
    out += [f"## 五、{f.st.entity}：在链条里的位置", ""]
    if disc is not None:
        out += _focus_section(f, disc)
    out += _inventory_section(f, inv_test, semi_signal)

    out += ["## 六、限制", "",
            "- 三星、SK 海力士、鸿海、东京电子等关键公司不在 SEC 提交 XBRL 财报，样本缺了存储和组装环节的大头。",
            "- 外国公司没有季度数据；各公司财年截止月份不同，年度比较有错位。",
            "- 英伟达 10-K 不点名客户，客户关系只能按类别推断；云厂商同时是客户和竞争对手（自研芯片）。",
            "- 供应承诺的金额取自年报正文的一句话（XBRL 标签每年都在变），口径以年报原文为准。",
            "- 领先滞后只有约 60 个季度，而且样本期被 2023 年以后的 AI 投资周期主导。", ""]
    return "\n".join(out)


def _recent_quarters(f: sc.Firm, n: int = 8) -> list[str]:
    q = f.q.tail(n)
    if q.empty:
        return []
    rows = [("收入（十亿美元）", q["revenue"], "bn"), ("收入同比", q["revenue"] / f.q["revenue"].shift(4).loc[q.index] - 1, "pct"),
            ("毛利率", q["gross_profit"] / q["revenue"], "pct"),
            ("营业利润率", q["operating_income"] / q["revenue"], "pct"),
            ("存货（十亿美元）", q["inventory"], "bn"),
            ("存货天数（按当季成本年化）", q["inventory"] / (q["cogs"] * 4) * 365, "n")]
    out = [f"### 5.0 最近 {len(q)} 个季度", "",
           "| 季度截止 | " + " | ".join(str(d.date()) for d in q.index) + " |", "|---|" + "---:|" * len(q)]
    for label, s, kind in rows:
        out.append(f"| {label} | " + " | ".join(_fmt(v, kind) for v in s) + " |")
    return out + [""]


def _focus_section(f: sc.Firm, d: sc.Disclosures) -> list[str]:
    out = _recent_quarters(f)
    p = d.platform
    if not p.empty:
        cols = [c for c in PLATFORM_LABELS if c in p.columns]
        total = f.annual.set_index("fy_end")["revenue"]
        out += ["### 5.1 收入结构（按市场平台，十亿美元）", "",
                "| 平台 | " + " | ".join(_fy(e) for e in p.index) + " |", "|---|" + "---:|" * len(p)]
        for c in cols:
            out.append(f"| {PLATFORM_LABELS[c]} | " + " | ".join(_bn(v) for v in p[c]) + " |")
        dc_share = [p.at[e, "DataCenterMember"] / total.get(pd.Timestamp(e).date(), np.nan) for e in p.index]
        out.append("| 数据中心占总收入 | " + " | ".join(_pct(v) for v in dc_share) + " |")
        out.append("")
    if not d.segment_revenue.empty:
        r, oi = d.segment_revenue, d.segment_oi.reindex(d.segment_revenue.index)
        out += ["### 5.2 两个报告分部", "",
                "| 分部 | 指标 | " + " | ".join(_fy(e) for e in r.index) + " |", "|---|---|" + "---:|" * len(r)]
        for c in r.columns:
            name = SEGMENT_LABELS.get(c, c)
            out.append(f"| {name} | 收入 | " + " | ".join(_bn(v) for v in r[c]) + " |")
            out.append(f"| {name} | 营业利润率 | " + " | ".join(_pct(o / v) for o, v in zip(oi[c], r[c])) + " |")
        out += ["", "分部营业利润不含总部层面的费用（股权激励、并购相关费用等），所以高于合并口径。", ""]
    g = d.geography
    if not g.empty:
        out += ["### 5.3 按客户开票地的收入（十亿美元）", "",
                "| 地区 | " + " | ".join(_fy(e) for e in g.index) + " |", "|---|" + "---:|" * len(g)]
        for c in [c for c in GEO_LABELS if c in g.columns]:
            out.append(f"| {GEO_LABELS[c]} | " + " | ".join(_bn(v) for v in g[c]) + " |")
        tw = d.text_quotes.get("tw_end_customers")
        out += ["", "开票地是直接客户（服务器组装厂、OEM）所在地，不是芯片最终用在哪里。"
                + (f"2026 财年 10-K 披露：开票地在中国台湾的收入里，{tw} 的最终客户在美国和欧洲。" if tw else "")
                + "每一列取最晚披露该年数据的那份年报，2026 财年年报不再单列新加坡。", ""]
    c = d.customers
    if not c.empty:
        out += ["### 5.4 客户集中度", "",
                "| 财年 | 占总收入 ≥10% 的直接客户 | 集中度指数（占比平方和，下限） |", "|---|---|---:|"]
        for e, row in c.iterrows():
            shares = row.dropna()
            txt = "、".join(_pct(v) for v in shares) if len(shares) else "没有（10-K：无客户 ≥10%）"
            out.append(f"| {_fy(e)} | {txt} | {sc.concentration_index(shares):.3f} |")
        q = d.text_quotes.get("customers")
        out += ["", (f"最新 10-K 原文：\"{q}\"" if q else ""),
                "", "直接客户主要是服务器组装厂、OEM 和分销商，背后的最终客户（云厂商等）更集中，10-K 只说"
                "估计有一些间接客户单独占收入 10% 以上，没有给数字。",
                "文献：客户集中度高的公司，平均资产周转更快、销售管理费用更低，会计回报率更高"
                "（Patatoukas 2012, *TAR*）；但这种好处在合作关系早期不明显，早期集中度和盈利负相关"
                "（Irvine, Park & Yildizhan 2016, *TAR*）。集中度同时意味着少数客户的削减或自研能直接影响收入。", ""]
    s = d.supply.copy()
    if not s.empty:
        a = f.annual.set_index("fy_end")
        s.index = pd.to_datetime(s.index)
        rev = [a["revenue"].get(e.date(), np.nan) for e in s.index]
        cogs = [a["cogs"].get(e.date(), np.nan) for e in s.index]
        s["承诺 ÷ 当年营业成本"] = s["供应和产能承诺（正文）"] / pd.Series(cogs, index=s.index)
        s["存货天数"] = s["存货"] / pd.Series(cogs, index=s.index) * 365
        s["存货减值 ÷ 收入"] = s["存货减值"] / pd.Series(rev, index=s.index)
        s = s[s.index >= pd.Timestamp("2021-01-01")]
        out += ["### 5.5 供应端：承诺、预付和存货", "",
                "| 项目 | " + " | ".join(_fy(e) for e in s.index) + " |", "|---|" + "---:|" * len(s)]
        for col in s.columns:
            kind = "pct" if "÷" in col else ("n" if col == "存货天数" else "bn")
            unit = "" if kind != "bn" else "（十亿美元）"
            out.append(f"| {col}{unit} | " + " | ".join(_fmt(v, kind) for v in s[col]) + " |")
        out += ["", "供应和产能承诺：年报正文\"未完成的存货采购和长期供应、产能承诺\"的余额，"
                "是已经下单、但货还没到的部分。2026 财年 10-K 说其中绝大部分在 2027 财年内支付。"
                "多年期云服务采购承诺是英伟达向云服务商购买算力的合同，不是存货；投资承诺是已承诺、尚未出资的对外投资。"
                "两项都取自 XBRL 的承诺分类（OtherCommitmentsAxis），2026 财年才开始这样披露。"
                "2026 财年年报不再单列预付供应协议。", ""]
    return out


def _inventory_section(f: sc.Firm, inv_test: dict | None, semi_signal: pd.Series | None) -> list[str]:
    out = ["### 5.6 存货信号：存货涨得比收入快，下一年盈利会不会变差", "",
           "Lev & Thiagarajan (1993)、Abarbanell & Bushee (1997) 发现：存货增长快于收入增长，"
           "预示下一年盈利下降（需求放缓、要降价清库存或计提减值）。"
           "存货信号 = 存货的非预期增长 − 收入的非预期增长，预期值 = 前两年平均。", ""]
    if inv_test:
        out += ["先在全市场和半导体公司里复验（Fama-MacBeth：每年横截面回归，再对年度系数取平均）：", "",
                "| 样本 | 目标 | 存货信号系数 | t 值 | 年数 | 观测数 |", "|---|---|---:|---:|---:|---:|"]
        names = {"de_next": "下一年盈利变化 ÷ 总资产", "dgm_next": "下一年毛利率变化"}
        for (label, target), r in inv_test.items():
            row = r.loc["inv_signal"]
            out.append(f"| {label} | {names[target]} | {row.coef:.3f} | {row.t:.1f} | {int(row.years)} | {int(row.obs)} |")
        out += ["", "控制变量：今年盈利变化。所有变量每年在 1% 和 99% 处截尾。", ""]
    s = sc.inventory_signal_firm(f)
    s = s[s["inv_signal"].notna()].tail(10)
    a = f.annual
    has_dist = semi_signal is not None and len(semi_signal)
    out += [f"{f.ticker} 自己的历史" + ("（分位 = 在 2010 年以来全部半导体公司-年里的位置）" if has_dist else "") + "：", "",
            "| 财年 | 截止 | 存货信号 | 分位 | 下一年盈利变化 ÷ 总资产 | 下一年毛利率变化 |",
            "|---:|---|---:|---:|---:|---:|"]
    for y, r in s.iterrows():
        pr = bm.percentile_rank(r.inv_signal, semi_signal) if has_dist else None
        out.append(f"| {_fy(a.at[y, 'fy_end'])} | {a.at[y, 'fy_end']} | {_pct(r.inv_signal)} | "
                   f"{'—' if pr is None else f'{pr * 100:.0f}'} | {_pct(r.de_next)} | {_pct(r.dgm_next)} |")
    out.append("")
    return out
