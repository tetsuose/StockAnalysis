# 闪迪 2027 年：NAND 降价周期中的经营与盈利

- 期间：2027 日历年，FQ3-27 至 FQ2-28（与日历季度相差几天）；FY27 = 2026-07 至 2027-06
- 生成日期：2026-11-29；数据：`data/supplychain/memory.toml`（材料截止 2026-11-26）
- 演算：`src/stockanalysis/supplychain/memory.py`，移植自 wafer-model-v4 存储层，三个情形与原输出一致
- 本报告分析行业供需、价格和成本对公司利润的影响，不涉及股价，不构成投资建议。不变倍数下的隐含股价是可选的派生输出，单独由 `stockanalysis implied-price` 生成（reports/supplychain/implied_price.md），不在本报告里。
- 数字来自公司文件、研究机构、媒体、行情网站和结构化模型，不来自 XBRL；每条输入的来源 id、日期和核验状态见文末。

## 结论

- 把 TrendForce 的 NAND 降价路径算进去，2027 日历年每股盈利 **28.19** 美元，比折成日历年的一致预期 32.13 低 12.3%；悲观 24.51。FY27 的差距小（-2.5%），差在 2027 年下半年。
- 闪迪只做 NAND，不受 HBM 支撑；NAND 的回落比 DRAM 早，是美光的回落会不会早于 2028 年的对照。

## 需要注意

- 基准情形读了 25 条输入，其中 7 条未核验（假设）：`price.nand_q2` = -0.06；`price.nand_q3` = -0.08；`price.nand_q4` = -0.1；`sndk.bit_qoq` = 0.04；`sndk.nbm_pass` = 0.25；`sndk.opex_qoq` = 0.03；`sndk.unit_cost_qoq` = 0。2Q27 以后的 NAND 降幅、位元增速、长期协议的价格传导率（条款没有披露，借用美光的比例）和成本路径都是假设。
- 闪迪 2025 年才从西部数据分拆，上一轮周期没有可比的独立财报。
- 公司的每股指引是拆股前口径，1 股拆成 8 股后按 8 折算。

## 一、为什么闪迪先降价

1. **收入增长靠涨价。** FQ1-27 数据中心产品每 GB 收入同比约 +320%，终端产品超过 +450%，总出货容量只多约 10%。价格一转跌，收入的回落比出货容量快。数据中心收入 4.802（十亿美元）占 FQ1-27 收入的 43.5%。
2. **需求缺口出在企业级固态硬盘。** 中国云厂商从 4Q26 中开始削减 2027 年企业级 SSD 采购；同期削减的服务器 DRAM 由北美云厂商补上，企业级 SSD 这边北美新增少于中国削减。
3. **价格先从现货跌起。** NAND 现货价已经跌了 20% 以上；TrendForce 把 4Q26 合约价涨幅预测从 15%–20% 下调为 8%–13%。
4. **2027 年转为下降。** TrendForce 预计 1Q27 NAND 合约价下降 0%–5%，2Q27 起所有品类下降，降幅逐季扩大。
5. **供给同时在增加。** 2027 年 NAND 位元供给 +25% 到 +30%，行业资本开支 +26.7%，和降价同一年。
6. **公司的说法更早。** 管理层 10-29 预计价格全年温和上涨，早于 TrendForce 11-19 的下调。2027 年约 50% 的出货容量签了长期协议，价格条款没有披露；剩余履约义务 88.9（十亿美元）。

## 二、价格路径与长期协议缓冲

闪迪长期协议覆盖 2027 年约 50% 的位元，传导率按 25%（假设）。

| 日历季度 | NAND 市场价 | 闪迪有效 |
|---|---:|---:|
| 1Q27 | -2.5% | -1.6% |
| 2Q27 | -6.0% | -3.8% |
| 3Q27 | -8.0% | -5.0% |
| 4Q27 | -10.0% | -6.2% |

## 三、季度利润路径（十亿美元，非 GAAP）

FQ1-27 用实际数，FQ2-27 用公司指引中点；之后每季收入 = 上季 × (1 + 位元 +4%) × (1 + 有效 NAND 价格变化)，每 GB 成本持平。

| 季度 | 收入 | 毛利率 | 营业费用 | 净利润 | 每股盈利 |
|---|---:|---:|---:|---:|---:|
| FQ1-27 | 11.03 | 85.07% | 0.51 | 7.62 | 6.19 |
| FQ2-27 | 12.40 | 85.00% | 0.55 | 8.59 | 7.11 |
| FQ3-27 | 12.69 | 84.76% | 0.57 | 8.76 | 7.25 |
| FQ4-27 | 12.71 | 84.17% | 0.58 | 8.69 | 7.20 |
| FQ1-28 | 12.55 | 83.33% | 0.60 | 8.48 | 7.02 |
| FQ2-28 | 12.24 | 82.22% | 0.62 | 8.12 | 6.72 |

## 四、2027 年每股盈利与一致预期

一致预期：FY27 28.47、FY28 35.79（拆股后），折成日历年各占一半 = 32.13。

| 情景 | FY27 收入 | FY27 每股盈利 | 比 FY27 一致预期 | 2027 日历年收入 | 2027 日历年每股盈利 | 比日历年一致预期 |
|---|---:|---:|---:|---:|---:|---:|
| 基准 | 48.8 | 27.74 | -2.5% | 50.2 | **28.19** | -12.3% |
| 悲观 | 47.6 | 26.86 | -5.6% | 45.0 | 24.51 | -23.7% |
| 乐观 | 50.2 | 28.74 | +0.9% | 55.1 | 31.64 | -1.5% |

## 五、检验点

- 下一份季报（2027 年 1 月）：管理层若下修「价格全年温和上涨」的说法，就是在确认 TrendForce 的降价路径。
- 美光 2026-12-17 财报里的 NAND 价格和存货说法，是同一周期的旁证。

## 数据来源与核验状态

本报告读取了 `data/supplychain/memory.toml` 的 49 条输入：已核验 24、推导 8、未核验 17。

状态：已核验 = 原核对表给出具名来源；推导 = 由其他输入按算式算出，或是结构化模型的输出与反推值（算式可复核，输入可能是假设）；未核验 = 假设、只有搜索摘要或来源冲突。

| 键 | 数值 | 单位 | 状态 | 来源层级 | 来源 id | 日期 | 算式或说明 |
|---|---:|---|---|---|---|---|---|
| `market_facts.china_csp_cuts` | 中国云厂商从 4Q26 中开始削减 2027 年企业级 SSD 采购；同期削减的服务器 DRAM 由北美云厂商补上，企业级 SSD 这边北美新增少于中国削减 | text | 已核验 | 研究机构 | HBM-060、HBM-055 | 2026-11-25 | TrendForce 没有给削减的百分比 |
| `market_facts.nand_4q26_forecast_new` | 8%–13% | text | 已核验 | 研究机构 | HBM-055 | 2026-11-19 | 11-19 下调后的预测 |
| `market_facts.nand_4q26_forecast_old` | 15%–20% | text | 已核验 | 研究机构 | HBM-055 | 2026-11-19 | TrendForce 原来的 4Q26 NAND 合约涨幅预测 |
| `market_facts.nand_bits_growth_2027_high` | 0.3 | ratio | 已核验 | 研究机构 | HBM-053 | 2026-11-19 | 同上 |
| `market_facts.nand_bits_growth_2027_low` | 0.25 | ratio | 已核验 | 研究机构 | HBM-053 | 2026-11-19 | TrendForce：2027 年 NAND 位元供给 +25%–30% |
| `market_facts.nand_capex_growth_2027` | 0.267 | ratio | 已核验 | 研究机构 | HBM-054 | 2026-11-19 | 同上 |
| `market_facts.nand_spot_drop` | 0.2 | ratio | 已核验 | 研究机构 | HBM-055 | 2026-11-19 | NAND 现货价已跌 20% 以上（下限） |
| `mu.facts.earnings_date` | 2026-12-17 | text | 已核验 | 行情网站 | HBM-063、EVID-V | 2026-11-20 | 公布 FQ1-27 业绩并给 FQ2-27 指引 |
| `price.nand_q1` | -0.025 | ratio_qoq | 推导 | 推算 | HBM-052 | 2026-11-19 | TrendForce：1Q27 NAND 合约价下降 0%–5%，取中点 −2.5% |
| `price.nand_q2` | -0.06 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-052 | 2026-11-25 | TrendForce：2Q27 起所有品类下降，没有给百分比 |
| `price.nand_q3` | -0.08 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-052 | 2026-11-25 | TrendForce：降幅逐季扩大；供给 +25%–30% 对中国云厂商需求偏弱 |
| `price.nand_q4` | -0.1 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-052 | 2026-11-25 | 同上 |
| `scenario.bear.price.nand_q1` | -0.05 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观：NAND 跌得更快 |
| `scenario.bear.price.nand_q2` | -0.12 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.nand_q3` | -0.15 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.nand_q4` | -0.15 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.sndk.nbm_pass` | 0.5 | ratio | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bull.price.nand_q1` | 0.03 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观：NAND 只是温和下跌 |
| `scenario.bull.price.nand_q2` | 0 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.nand_q3` | -0.02 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.nand_q4` | -0.04 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `sndk.bit_qoq` | 0.04 | ratio_qoq | 未核验 | 假设 | ASM-026 | 2026-11-25 | 公司说位元增长「十几个百分点的中到高段」，约每年 15%–19% |
| `sndk.consensus_eps_fy27` | 28.47 | USD | 已核验 | 行情网站 | SNDK-008 | 2026-11-24 | FY27 一致预期（拆股后） |
| `sndk.consensus_eps_fy28` | 35.79 | USD | 已核验 | 行情网站 | SNDK-028 | 2026-11-25 | FY28 一致预期（拆股后），只有雅虎财经一个来源 |
| `sndk.facts.dc_rev_fq1` | 4.802 | USD_bn | 已核验 | 一手 | SNDK-019 | 2026-10-29 | 数据中心收入，环比 +61% |
| `sndk.facts.dc_rev_per_gb_yoy` | 3.2 | ratio | 已核验 | 一手 | SNDK-020 | 2026-10-30 | FQ1-27 数据中心产品每 GB 收入同比约 +320% |
| `sndk.facts.edge_rev_per_gb_yoy` | 4.5 | ratio | 已核验 | 一手 | SNDK-020 | 2026-10-30 | 终端（手机、电脑等）每 GB 收入同比超过 +450%（下限） |
| `sndk.facts.exabytes_yoy` | 0.1 | ratio | 已核验 | 一手 | SNDK-020 | 2026-10-30 | 总出货容量同比约 +10% |
| `sndk.facts.mgmt_price_view` | 管理层 10-29 预计价格全年温和上涨，早于 TrendForce 11-19 的下调 | text | 已核验 | 一手 | SNDK-030 | 2026-10-29 | 2027 年 1 月的季报若下修全年说法，就是在确认 TrendForce 的降价路径 |
| `sndk.facts.next_report` | 2027 年 1 月 | text | 未核验 | 未核实 | MU-SNDK-RISK | 2026-11-26 | 下一份季报只知道月份，没有核实具体日期 |
| `sndk.facts.rpo` | 88.9 | USD_bn | 已核验 | 一手 | SNDK-021 | 2026-10-02 | 剩余履约义务 |
| `sndk.fq1_cogs` | 1.647 | USD_bn | 推导 | 推算 | SNDK-017 | 2026-10-29 | 11.031 − 非 GAAP 毛利 9.384 = 1.647 |
| `sndk.fq1_opex` | 0.513 | USD_bn | 已核验 | 一手 | SNDK-017 | 2026-10-29 | 非 GAAP 营业费用 |
| `sndk.fq1_other` | 0.029 | USD_bn | 已核验 | 一手 | SNDK-017 | 2026-10-29 | 非 GAAP 利息和其他收入 |
| `sndk.fq1_rev` | 11.031 | USD_bn | 已核验 | 行情网站 | SNDK-011 | 2026-10-29 | FQ1-27（2026-07 至 09）实际收入 |
| `sndk.fq1_shares_presplit` | 0.154 | bn_shares | 已核验 | 一手 | SNDK-016 | 2026-10-29 | 拆股前稀释股数 |
| `sndk.fq1_tax` | 0.1434 | ratio | 推导 | 推算 | SNDK-017 | 2026-10-29 | 非 GAAP 税 1.276 ÷ 税前 8.900 = 14.34% |
| `sndk.fq2_gm` | 0.85 | ratio | 推导 | 推算 | SNDK-018 | 2026-10-29 | 非 GAAP 毛利率指引 84.5%–85.5% 的中点 |
| `sndk.fq2_opex` | 0.55 | USD_bn | 推导 | 推算 | SNDK-018 | 2026-10-29 | 非 GAAP 营业费用指引 5.4–5.6 亿美元的中点 |
| `sndk.fq2_rev` | 12.4 | USD_bn | 推导 | 推算 | SNDK-018 | 2026-10-29 | FQ2-27 收入指引 122–126 亿美元的中点 |
| `sndk.fq2_shares_presplit` | 0.151 | bn_shares | 已核验 | 一手 | SNDK-018 | 2026-10-29 | 约 1.51 亿股（拆股前） |
| `sndk.nbm_cover` | 0.5 | ratio | 已核验 | 一手 | SNDK-030 | 2026-10-29 | 2027 年约 50% 位元在长期协议（NBM）内，2028 年约三分之二；价格条款没有披露 |
| `sndk.nbm_pass` | 0.25 | ratio | 未核验 | 假设 | ASM-026 | 2026-11-25 | NBM 价格条款没有披露，借用美光「约 1/4 定期议价」的比例 |
| `sndk.opex_qoq` | 0.03 | ratio_qoq | 未核验 | 假设 | ASM-026 | 2026-11-25 | 营业费用每季 +3% |
| `sndk.other_q` | 0.03 | USD_bn | 推导 | 推算 | SNDK-017 | 2026-10-29 | FQ1-27 非 GAAP 其他收入 0.029，取 0.03 |
| `sndk.shares` | 1.208 | bn_shares | 推导 | 推算 | SNDK-018、SNDK-015、ASM-027 | 2026-11-25 | 1.51 亿 × 8 = 12.08 亿股，基准不计回购 |
| `sndk.split` | 8 | x | 已核验 | 一手 | SNDK-015 | 2026-11-19 | 1 股拆成 8 股，2026-11-20 起按拆股后交易；公司的每股指引是拆股前口径 |
| `sndk.tax` | 0.143 | ratio | 已核验 | 一手 | SNDK-018 | 2026-10-29 | FQ2-27 非 GAAP 税率指引 14.3% |
| `sndk.unit_cost_qoq` | 0 | ratio_qoq | 未核验 | 假设 | ASM-026 | 2026-11-25 | 每 GB 成本持平：BiCS8 降本对冲 FQ2 指引隐含的成本上升 |

来源 id：

- `ASM-024`：模型假设：NAND 2027 年合约价每季 −2.5/−6/−8/−10%，美光 NAND 位元每季 +5%（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-024）
- `ASM-026`：模型假设：闪迪位元每季 +4%、NBM 价格传导 25%、每 GB 成本持平、营业费用每季 +3%（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-026）
- `ASM-027`：模型假设：闪迪股数按 1.51 亿 × 8 持平（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-027）
- `ASM-029`：模型假设：存储悲观、乐观情形的价格路径和合约传导率（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-029）
- `EVID-V`：系列「报告外已核实事实」：美光、闪迪的历史股价、10-K 毛利率、存货天数、财报日期等（2026-11-26，已核实事实；核对位置：shared-materials/evidence-and-sources.md 第二节）
- `HBM-052`：TrendForce 11-19 新闻稿：NAND 合约价 1Q27 −0%–5%，2Q27 起所有品类下降（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E9） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-053`：TrendForce 11-19 新闻稿：2027 年 NAND 位元供给 +25%–30%（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 N2） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-054`：TrendForce 11-19 新闻稿：2027 年 NAND 行业资本开支 +26.7% 到 299 亿美元（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 N1） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-055`：TrendForce 11-19 新闻稿：4Q26 合约涨幅预测下调到 8%–13%，现货跌 20% 以上（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 N4） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-060`：TrendForce 11-25 新闻稿：2027 年 DRAM 仍供不应求；中国云厂商削减部分服务器 DRAM 与企业级 SSD（2026-11-25，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 B5、N3） https://www.trendforce.com/presscenter/news/20261125-13321.html
- `HBM-063`：stockanalysis 新闻：美光 2026-12-17 公布 FQ1-27 业绩（2026-11-20，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 H1） https://stockanalysis.com/news/micron-memory-stocks-plunge-ai-chip-selloff/
- `MU-SNDK-RISK`：MU_SNDK_RISK.md §4.2：周期正常化每股盈利示意（收入为 2027 年估算值的 60%、毛利率回到 FY22 的 45.2%）（2026-11-26，推算；核对位置：wafer-model-v4/MU_SNDK_RISK.md §4.2；03 核对表 F2–F5）
- `SNDK-008`：stockanalysis 闪迪预测页（S&P Global）：FY27 每股盈利一致预期 28.47（拆股后）（2026-11-24，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E10） https://stockanalysis.com/stocks/sndk/forecast/
- `SNDK-011`：stockanalysis 闪迪季度利润表：FQ1-27 收入 110.31 亿美元（2026-11-25，行情网站；核对位置：wafer-model-v4/data/datapoints.csv） https://stockanalysis.com/stocks/sndk/financials/?p=quarterly
- `SNDK-015`：闪迪 8-K：1 拆 8 正向拆股，2026-11-20 起按拆股后交易（2026-11-19，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E2） https://www.sec.gov/Archives/edgar/data/2023554/000162828026075127/sndk-20261119.htm
- `SNDK-016`：闪迪 FQ1-27 新闻稿（8-K 附件 99.1）：非 GAAP 每股盈利 49.51（拆股前），稀释股数（2026-10-29，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.sec.gov/Archives/edgar/data/2023554/000162828026068243/sndkq1-27ex991xpressrelease.htm
- `SNDK-017`：闪迪 FQ1-27 新闻稿：非 GAAP 毛利 93.84 亿、营业费用 5.13 亿、其他收入 0.29 亿、税 12.76 亿美元（2026-10-29，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.sec.gov/Archives/edgar/data/2023554/000162828026068243/sndkq1-27ex991xpressrelease.htm
- `SNDK-018`：闪迪 FQ1-27 新闻稿：FQ2-27 指引收入 122–126 亿、毛利率 84.5%–85.5%、营业费用 5.4–5.6 亿、税率 14.3%、约 1.51 亿股（拆股前）（2026-10-29，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.sec.gov/Archives/edgar/data/2023554/000162828026068243/sndkq1-27ex991xpressrelease.htm
- `SNDK-019`：闪迪 FQ1-27 新闻稿：数据中心收入 48.02 亿美元（环比 +61%）（2026-10-29，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E6） https://www.sec.gov/Archives/edgar/data/2023554/000162828026068243/sndkq1-27ex991xpressrelease.htm
- `SNDK-020`：闪迪 10-Q（截至 2026-10-02）：总出货容量 +约 10%；数据中心每 GB 收入约 +320%，终端超过 +450%（2026-10-30，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E5） https://www.sec.gov/Archives/edgar/data/2023554/000162828026068601/sndk-20261002.htm
- `SNDK-021`：闪迪 10-Q：剩余履约义务 889 亿美元（2026-10-30，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.sec.gov/Archives/edgar/data/2023554/000162828026068601/sndk-20261002.htm
- `SNDK-028`：雅虎财经闪迪分析页：FY28 每股盈利一致预期 35.79（拆股后）（2026-11-25，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E10） https://finance.yahoo.com/quote/SNDK/analysis/
- `SNDK-030`：闪迪 FQ1-27 电话会文字稿：2027 年约 50% 位元在长期协议（NBM）内；管理层预计价格全年温和上涨（2026-10-29，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E8） https://stockanalysis.com/stocks/sndk/transcripts/725299-q1-2027/
