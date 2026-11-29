# 公司基本面分析框架（不涉及股价）

> 范围：只分析公司本身的经营和财务，不预测股价。
> 数据：美股公司向 SEC 提交的 10-K 年报（XBRL，免费）。

## 1. 为什么用这个框架

本框架的主干是 Penman 的**报表重构**：把公司活动分成**经营活动**和**融资活动**两部分（Nissim & Penman 2001, *Review of Accounting Studies*）。

原因：
- 传统 ROE、ROA 把经营和融资混在一起。一家公司 ROE 高，可能是因为生意好，也可能只是因为借钱多。
- 报表重构把 ROE 精确拆成"生意本身赚多少"和"杠杆放大了多少"两部分，各自可以单独检验。
- 拆出来的各个驱动因子，对**未来盈利**的预测力有独立的实证证据（见下文各层）。

用户提出的链条"市场供需 → 收入/议价能力 → 资产负债/杠杆 → 盈利"保留下来，作为分析顺序。报表重构提供每一层的计算口径。

## 2. 核心恒等式

| 符号 | 含义 | 计算 |
|---|---|---|
| FA | 金融资产 | 现金 + 短期投资 + 长期有价证券 |
| FO | 金融负债 | 短期借款 + 一年内到期长期债务 + 长期债务 |
| NFO | 净金融负债 | FO − FA（可以为负，表示净现金） |
| CSE | 普通股股东权益 | 归属母公司股东权益 |
| NOA | 净经营资产 | CSE + NFO + 少数股东权益 |
| NFE | 税后净利息支出 | (利息支出 − 利息收入) × (1 − 税率) |
| OI | 税后经营利润 | 净利润 + NFE |

拆分（Nissim & Penman 2001）：

```
ROCE = RNOA + FLEV × (RNOA − NBC)
RNOA = PM × ATO
  RNOA = OI / 平均 NOA          经营资产回报率
  PM   = OI / 收入               经营利润率
  ATO  = 收入 / 平均 NOA         经营资产周转率
  FLEV = 平均 NFO / 平均 CSE     财务杠杆
  NBC  = NFE / 平均 NFO          净借款成本
```

## 3. 分析层次

### 第 1 层：市场需求 → 收入

| 指标 | 计算 |
|---|---|
| 收入增长率 | 收入同比 |
| 收入复合增长率 | 期初到期末的 CAGR |
| 收入下滑年份占比 | 收入同比 < 0 的年份比例 |

实证依据：
- 收入意外比费用意外更持久。收入驱动的利润增长比靠压缩成本带来的利润增长更可持续（Ertimur, Livnat & Martikainen 2003, *RAST*）。

限制：单家公司的报表反映不了整个行业的需求。行业需求要靠同行对比，计划在后续阶段做。

后续阶段的第一步见 [行业供需与供应链约束 → 利润](supply-chain-to-earnings.md)：对供给约束明显的两条产业链（AI 加速器、存储），按「需求 → 各环节产能 → 分产品价格与结构 → 投入成本 → 利润」做下一年情景，目前覆盖 NVDA、MU、SNDK。它是情景，不是报表事实，输入不来自 XBRL，单独标明来源和核验状态。

### 第 2 层：议价能力

| 指标 | 计算 | 含义 |
|---|---|---|
| 毛利率及其波动 | 毛利 / 收入 | 对客户的定价能力 |
| 加成率 | 收入 / 营业成本 | De Loecker, Eeckhout & Unger (2020, *QJE*) 用这个比值（乘以产出弹性）衡量市场势力 |
| DSO 应收账款天数 | 应收 / 收入 × 365 | 越短，表示客户越难拖欠 |
| DPO 应付账款天数 | 应付 / 营业成本 × 365 | 越长，表示对供应商越强势 |
| DIO 存货天数 | 存货 / 营业成本 × 365 | |
| 现金转换周期 | DSO + DIO − DPO | |
| 经营负债杠杆 OLLEV | 经营负债 / NOA | 供应商、客户预付款提供的无息资金（Nissim & Penman 2003, *RAST*） |

实证依据：
- 公司自身因素对盈利能力差异的解释力大于行业因素（McGahan & Porter 1997, *SMJ*）。所以单看公司自己的报表是有意义的。
- 毛利对未来经营表现的信息量比更靠后的利润指标大（Novy-Marx 2013, *JFE*）。

### 第 3 层：经营效率与盈利

| 指标 | 计算 |
|---|---|
| RNOA、PM、ATO | 见第 2 节 |
| 营业利润率 | 营业利润 / 收入 |
| 费用结构 | 研发、销售管理费用占收入比 |

实证依据：
- 资产周转率 ATO 的变化能预测下一年 RNOA 的变化。利润率 PM 的变化不能（Fairfield & Yohn 2001, *RAST*；Soliman 2008, *TAR*）。
- 费用有"黏性"：收入下降时，费用下降得比收入上升时增加得少。把这个规律放进模型，可以提高盈利预测精度（Anderson, Banker & Janakiraman 2003, *JAR*；Banker & Chen 2006, *TAR*）。

### 第 4 层：资产负债与杠杆

| 指标 | 计算 |
|---|---|
| FLEV、NBC、杠杆贡献 | FLEV × (RNOA − NBC) |
| 利息覆盖倍数 | EBIT / 利息支出 |
| 净债务 / EBITDA | NFO / (营业利润 + 折旧摊销) |
| 流动比率 | 流动资产 / 流动负债 |
| Altman Z''（账面版） | 6.56·营运资本/总资产 + 3.26·留存收益/总资产 + 6.72·EBIT/总资产 + 1.05·账面权益/总负债 |

实证依据：
- Altman Z 预测企业破产（Altman 1968, *JF*）。Z'' 版本只用账面数，不需要股价（Altman 1995/2000）。阈值：< 1.1 困境区，> 2.6 安全区。
- 后来的风险模型（Shumway 2001；Campbell, Hilscher & Szilagyi 2008）预测更准，但要用股价，本阶段不用。

### 第 5 层：盈利质量

| 指标 | 计算 |
|---|---|
| 经营现金流 / 净利润 | CFO / NI |
| 应计比率 | (NI − CFO) / 平均总资产 |
| 自由现金流 | CFO − 资本开支 |
| Beneish M-score | 8 个财务变量的线性组合 |

实证依据：
- 利润里的现金部分比应计部分持续性更强，应计多的利润更容易在未来回落（Sloan 1996, *TAR*；Richardson, Sloan, Soliman & Tuna 2005, *JAE*）。这是关于**盈利本身**的结论，和股价无关。
- M-score > −1.78 时，财务造假概率明显上升（Beneish 1999, *FAJ*）。它是风险筛查工具，有误报。

### 第 6 层：时间维度——稳健性与可预测性

先看大样本的规律，作为预期基准：

| 规律 | 证据 |
|---|---|
| 盈利能力会向平均水平回归，偏离部分每年约回归 38% | Fama & French (2000, *J. Business*) |
| 长期利润增长率几乎不持续：过去高增长的公司，未来高增长的比例和随机差不多 | Chan, Karceski & Lakonishok (2003, *JF*) |
| 收入增长的持续性比利润增长略强 | 同上 |
| 过去盈利波动大的公司，未来盈利更难预测；这种关系可以持续 5 年 | Dichev & Tang (2009, *JAE*) |
| 预测下一年利润时，"等于今年"的简单方法很难被复杂模型打败；用全市场横截面估计的模型比单公司时间序列更稳定 | Gerakos & Gramacy (2013)；Hou, van Dijk & Zhang (2012, *JAE*)；Li & Mohanram (2014, *RAST*) |

单公司指标：

| 指标 | 含义 |
|---|---|
| 收入增长率标准差 | 收入的波动 |
| RNOA / ROA 标准差 | 盈利波动，Dichev & Tang 的可预测性代理变量 |
| RNOA 一阶自相关 | 盈利的持续性（年份少时噪声很大，只作参考） |
| 简单模型的样本外误差 | 用过去数据预测下一年收入和利润，统计实际误差 |

### 全市场基准

- 用 SEC 批量包（companyfacts.zip，含已退市公司）对全部美股公司跑和单公司完全相同的流程，生成面板。
- 基准样本：非金融、收入和总资产都 ≥ 1000 万美元、财年 ≥ 2009。
- 单公司报告给出每个指标在全市场和同行（SIC 两位码，不足 30 家时退到 SIC 大类）里的分位。
- 用全市场数据复验第 6 层的文献规律，结果见 `reports/market_benchmark.md`：
  - 盈利能力均值回归、历史波动与可预测性：方向和幅度都和文献一致。
  - 增长持续性：比 Chan, Karceski & Lakonishok (2003) 报告的更强，但衰减很快。

## 4. 本阶段不做的事

- 不用股价，不算估值，不预测股票收益。
- 不做全市场的行业供需指标（目前只有同行分位）。半导体按真实上下游关系做了两件事：用 SEC 报表做的历史产业链分析（`semiconductor-chain.md`），和供给约束下的下一年情景（`supply-chain-to-earnings.md`）；情景里的不变倍数隐含股价是单独的可选输出，不进本框架的报告。
- 不做全市场横截面盈利预测模型（面板已经具备，后续阶段做）。

## 5. 已知数据限制

- XBRL 数据从 2009 年左右开始，所以每家公司最多约 15 年年度数据。
- 不同公司用的 XBRL 标签不同。代码按优先级尝试多个标签，并在报告里写明每个数字来自哪个标签。
- 金融企业（银行、保险）的经营和融资分不开，本框架不适用。
- 带金融子公司的工业企业（例如 Caterpillar、Ford、Deere）：金融子公司的借款会被算成融资活动，杠杆贡献会偏大。正确做法是把金融子公司单独拆出来，目前还没做。
- 经营负债很大、金融资产很多的公司（例如 Apple）：NOA 很小甚至为负，RNOA 会非常大或无法计算。这是这类公司的真实特点，报告里会给出预警。
- 收入和营业成本两个总额科目，在所有备选标签里取当年最大的值。原因是有的公司会用优先级高的标签披露一个很小的附注项目（例如 Caterpillar 2022 年以后的 `CostOfGoodsAndServicesSold`）。
- 经营租赁负债暂时算作经营负债，没有算进金融负债。

## 参考文献

- Altman (1968). Financial Ratios, Discriminant Analysis and the Prediction of Corporate Bankruptcy. *JF*.
- Anderson, Banker & Janakiraman (2003). Are Selling, General, and Administrative Costs "Sticky"? *JAR*.
- Banker & Chen (2006). Predicting Earnings Using a Model Based on Cost Variability and Cost Stickiness. *TAR*.
- Beneish (1999). The Detection of Earnings Manipulation. *FAJ*.
- Chan, Karceski & Lakonishok (2003). The Level and Persistence of Growth Rates. *JF*.
- De Loecker, Eeckhout & Unger (2020). The Rise of Market Power and the Macroeconomic Implications. *QJE*.
- Dichev & Tang (2009). Earnings Volatility and Earnings Predictability. *JAE*.
- Ertimur, Livnat & Martikainen (2003). Differential Market Reactions to Revenue and Expense Surprises. *RAST*.
- Fairfield & Yohn (2001). Using Asset Turnover and Profit Margin to Forecast Changes in Profitability. *RAST*.
- Fama & French (2000). Forecasting Profitability and Earnings. *Journal of Business*.
- Gerakos & Gramacy (2013). Regression-Based Earnings Forecasts. Working paper.
- Hou, van Dijk & Zhang (2012). The Implied Cost of Capital: A New Approach. *JAE*.
- Li & Mohanram (2014). Evaluating Cross-Sectional Forecasting Models for Implied Cost of Capital. *RAST*.
- McGahan & Porter (1997). How Much Does Industry Matter, Really? *SMJ*.
- Nissim & Penman (2001). Ratio Analysis and Equity Valuation: From Research to Practice. *RAST*.
- Nissim & Penman (2003). Financial Statement Analysis of Leverage and How It Informs About Profitability and Price-to-Book Ratios. *RAST*.
- Novy-Marx (2013). The Other Side of Value: The Gross Profitability Premium. *JFE*.
- Richardson, Sloan, Soliman & Tuna (2005). Accrual Reliability, Earnings Persistence and Stock Prices. *JAE*.
- Sloan (1996). Do Stock Prices Fully Reflect Information in Accruals and Cash Flows about Future Earnings? *TAR*.
- Soliman (2008). The Use of DuPont Analysis by Market Participants. *TAR*.
