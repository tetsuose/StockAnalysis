# 实证有效的股票基本面分析方法：文献综述

> 截至 2026-11-29。本文只收录有同行评审论文支撑、并且经过独立复制检验的方法。
> 本文是研究资料，不是投资建议。

## 0. 先说结论

1. 学术界提出过 400 多个"能预测股票收益"的变量，但大部分在严格复制下不成立或效果大幅缩水。
2. 经过多市场、长样本、发表后检验仍然站得住的**基本面**信号只有少数几类：
   **盈利能力、价值（估值）、投资（资产扩张速度）、综合质量**。
3. 这些信号的有效性是"一大篮子股票的平均结果"，不是"能看准某一只股票"。
   单只股票的收益里，这些信号能解释的部分很小。
4. 很多曾经有名的方法（应计异象、美股大盘股的盈余公告后漂移）在发表后已经明显减弱或消失。
5. 中国 A 股的规律和美股不完全一样：美股发现的异象在 A 股约 83% 不显著；A 股里估值指标用 E/P 比 B/M 更好。

## 1. 判断"实证有效"的标准

一个方法要算"实证有效"，至少要满足下面几条。这些标准来自复制研究暴露出的常见问题：

| 标准 | 原因 |
|---|---|
| 样本外仍有效（时间上、市场上） | 样本内的结果可能是反复试错挑出来的 |
| 多重检验门槛：t 值 ≥ 3，而不是 1.96 | 试过几百个变量后，t ≥ 1.96 会产生大量假阳性（Harvey, Liu & Zhu 2016） |
| 价值加权或排除微盘股后仍有效 | 微盘股只占市值约 3%，却占股票数约 60%；等权结果常被它们撑起来（Hou, Xue & Zhang 2020） |
| 发表之后仍有效 | 平均每个信号发表后收益下降 58%（McLean & Pontiff 2016） |
| 扣除交易成本后仍有效 | 换手高、做空难的策略纸面收益无法实现 |

## 2. 复制研究给出的总体图景

| 研究 | 范围 | 结果 |
|---|---|---|
| Hou, Xue & Zhang (2020, RFS) "Replicating Anomalies" | 美股 452 个异象，NYSE 断点 + 价值加权 | 约 65% 在 t ≥ 1.96 下不显著；门槛提到 2.78 时 82% 不显著。交易摩擦类 96% 失败 |
| Jensen, Kelly & Pedersen (2023, JF) "Is There a Replication Crisis in Finance?" | 美股 + 93 国 153 个因子 | 基准复制率 56%；用贝叶斯方法处理多重检验后约 82%；13 个主题里 10 个复制率 > 75%（失败的是季节性、杠杆、规模） |
| Chen & Zimmermann (2022, CFR) Open Source Asset Pricing | 原文明确显著的 161 个变量 | 98% 的多空组合 t > 1.96（按原文方法复现） |
| McLean & Pontiff (2016, JF) | 97 个变量 | 样本外收益降 26%，发表后降 58% |
| Li, Liu, Liu & Wei (2023, Management Science) | A 股复制 469 个美股异象 | 83.37% 不显著；表现最好的定价模型是 CH-4 和 q 因子模型 |

几篇研究结论看起来冲突，其实是检验口径不同：
- 按原文口径（常含微盘股、等权），大多数能复现（Chen & Zimmermann）。
- 按严格口径（价值加权、排除微盘股），大多数不显著（Hou, Xue & Zhang）。
- 把相似信号归成主题、用贝叶斯方法看，多数**主题**仍然成立（Jensen, Kelly & Pedersen）。

对本项目的含义：单个具体变量很脆弱，**几个经济含义清楚的主题**更可靠。

## 3. 方法分级

### A 级：多市场、长样本、发表后仍成立

#### 3.1 盈利能力（Profitability）

赚钱效率高的公司，未来平均收益更高。

- **毛利率资产比**：毛利润 / 总资产。Novy-Marx (2013, JFE) 发现它预测收益的能力和账面市值比相当，而且两者负相关，可以一起用。
- **经营利润率**：Fama-French 五因子模型（2015, JFE）里的 RMW 因子，用经营利润 / 账面权益。
- **现金口径经营利润**：Ball, Gerakos, Linnainmaa & Nikolaev (2016, JFE) 去掉应计项目后的经营利润。它比含应计的盈利指标更好，并且**吸收了应计异象**。
- A 股：盈利能力指标也有效，但 Liu-Stambaugh-Yuan 三因子模型能解释掉它（即它和 A 股的估值、规模因子有重叠）。

#### 3.2 价值 / 估值（Value）

价格相对基本面便宜的股票，长期平均收益更高。

- 经典指标：账面市值比 B/M、盈利价格比 E/P、现金流价格比 CF/P。
- **问题**：美股传统价值因子 HML 大约从 2007 年起长期表现差。
- **修正**：Eisfeldt, Kim & Papanikolaou (2022, CFR) 把研发、品牌等不在资产负债表上的无形资产（用 SG&A 累计估算）加回账面价值，形成 HML^INT。1975–2018 年它显著好于传统 HML。
- **A 股用 E/P**：Liu, Stambaugh & Yuan (2019, JFE) 发现 A 股里 E/P 是最好的估值指标；同时建议剔除市值最小的 30% 股票（壳价值污染）。

#### 3.3 投资 / 资产增长（Investment）

资产扩张快的公司，未来平均收益更低。

- 总资产增长率：Cooper, Gulen & Schill (2008, JF)。
- Fama-French 五因子的 CMA 因子、Hou-Xue-Zhang q 因子模型的投资因子都基于此。
- 净经营资产（NOA）偏高的公司未来收益较低：Hirshleifer, Hou, Teoh & Zhang (2004, JAE)。

#### 3.4 综合质量（Quality Minus Junk）

Asness, Frazzini & Pedersen (2019, Review of Accounting Studies)：

- 质量 = 盈利能力 + 增长 + 安全性（低杠杆、盈利波动小、信用风险低）+ 分红回购。
- 做多高质量、做空低质量的 QMJ 因子在美股（1957–2016）和 24 个发达市场（1989–2016）都有显著的风险调整后收益，24 国中 23 国为正。
- 注意：质量因子可以连续多年跑输。例如 2026 年第二季度在风险偏好高的行情里，质量因子在全球基本持平或为负（WisdomTree 季度报告，属于业界资料）。

### B 级：有效，但有明确的适用条件

| 方法 | 证据 | 限制 |
|---|---|---|
| Piotroski F-Score（9 项财务打分） | Piotroski (2000, JAR)；Walkshäusl (2020) 国际市场仍有效，覆盖大中小盘 | 原文效果集中在高 B/M 的小盘股；在大盘股里效果弱；各研究结果受样本期和调仓方式影响大 |
| 财务困境概率（Campbell, Hilscher & Szilagyi 2008, JF；Ohlson O-score） | 高困境风险股票未来收益反而低 | 主要价值在于**排除**坏股票，而不是挑好股票 |
| 盈余操纵识别（Beneish M-score, 1999） | 能识别出部分财务造假公司 | 是风控筛子，不是收益来源 |
| 应计异象（Sloan 1996） | 曾经很强 | 美股已明显衰减（Green, Hand & Soliman 2011, MS）；被现金口径盈利吸收，单独使用价值不大 |

### C 级：已失效或证据有争议

- **美股大盘股的盈余公告后漂移（PEAD）**：Martineau (2022, CFR) 发现非微盘股的漂移 2006 年后消失。2025 年有论文反驳，分歧主要来自研究设计。现在不能当作可靠信号。
- **单独的规模效应**：JKP (2023) 里规模主题复制失败；Asness 等 (2018, JFE) 发现控制质量之后小盘溢价才重新出现。
- **大部分交易摩擦类和季节性类异象**：严格口径下基本不显著。

## 4. 机器学习方法说明

Gu, Kelly & Xiu (2020, RFS) 用树模型和神经网络预测美股收益，效果比线性模型好，原因是能捕捉变量之间的非线性关系。
但所有方法里**最重要的预测变量是动量、流动性、波动率**，这些是价格和交易数据，不是基本面。
所以如果本项目只用基本面，预期的预测力要比"全变量机器学习"低。

## 5. 对本项目的建议

1. **信号**：以四个 A 级主题为核心——盈利能力（优先现金口径经营利润）、价值（A 股用 E/P，美股考虑加回无形资产）、投资（资产增长）、质量综合。B 级方法用作排除坏股票的筛子。
2. **检验方法**：价值加权；排除微盘股（A 股剔除最小 30%）；t ≥ 3；留出样本外区间；扣交易成本；看每个信号发表后的表现。
3. **不要做的事**：不要在同一份数据上反复调参数后报告最好的结果；不要用单只股票的回测证明方法有效。
4. **免费数据和代码**：
   - JKP 全球因子数据：https://jkpfactors.com
   - Open Source Asset Pricing（Chen & Zimmermann）：https://www.openassetpricing.com
   - Ken French 数据库：https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
5. **待决定**：目标市场（A 股 / 美股 / 日股 / 全球）。市场不同，有效的指标和数据来源都不同。

## 参考文献

- Asness, Frazzini & Pedersen (2019). Quality Minus Junk. *Review of Accounting Studies* 24(1): 34–112.
- Asness, Frazzini, Israel, Moskowitz & Pedersen (2018). Size Matters, If You Control Your Junk. *JFE*.
- Ball, Gerakos, Linnainmaa & Nikolaev (2016). Accruals, Cash Flows, and Operating Profitability in the Cross Section of Stock Returns. *JFE*.
- Beneish (1999). The Detection of Earnings Manipulation. *Financial Analysts Journal*.
- Campbell, Hilscher & Szilagyi (2008). In Search of Distress Risk. *JF*.
- Chen & Zimmermann (2022). Open Source Cross-Sectional Asset Pricing. *Critical Finance Review* 11(2).
- Cooper, Gulen & Schill (2008). Asset Growth and the Cross-Section of Stock Returns. *JF*.
- Eisfeldt, Kim & Papanikolaou (2022). Intangible Value. *Critical Finance Review*.
- Fama & French (2015). A Five-Factor Asset Pricing Model. *JFE*.
- Green, Hand & Soliman (2011). Going, Going, Gone? The Apparent Demise of the Accruals Anomaly. *Management Science* 57(5).
- Gu, Kelly & Xiu (2020). Empirical Asset Pricing via Machine Learning. *RFS* 33(5).
- Harvey, Liu & Zhu (2016). … and the Cross-Section of Expected Returns. *RFS*.
- Hirshleifer, Hou, Teoh & Zhang (2004). Do Investors Overvalue Firms with Bloated Balance Sheets? *JAE*.
- Hou, Xue & Zhang (2020). Replicating Anomalies. *RFS* 33(5).
- Jensen, Kelly & Pedersen (2023). Is There a Replication Crisis in Finance? *JF*.
- Li, Liu, Liu & Wei (2023). Replicating and Digesting Anomalies in the Chinese A-Share Market. *Management Science*.
- Liu, Stambaugh & Yuan (2019). Size and Value in China. *JFE* 134(1).
- Martineau (2022). Rest in Peace Post-Earnings Announcement Drift. *Critical Finance Review* 11(3-4).
- McLean & Pontiff (2016). Does Academic Research Destroy Stock Return Predictability? *JF* 71(1).
- Novy-Marx (2013). The Other Side of Value: The Gross Profitability Premium. *JFE*.
- Piotroski (2000). Value Investing: The Use of Historical Financial Statement Information. *JAR*.
- Sloan (1996). Do Stock Prices Fully Reflect Information in Accruals and Cash Flows? *The Accounting Review*.
- Walkshäusl (2020). Piotroski's FSCORE: International Evidence. *Journal of Asset Management* 21(2).
