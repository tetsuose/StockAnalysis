# 美光 2027 年：存储周期中的经营与盈利

- 期间：2027 日历年，模型口径 FQ2-27 至 FQ1-28（2026-12 至 2027-11，比日历年早一个月）；FY27 = 2026-09 至 2027-08
- 生成日期：2026-11-29；数据：`data/supplychain/memory.toml`（材料截止 2026-11-26）
- 演算：`src/stockanalysis/supplychain/memory.py`，移植自 wafer-model-v4 存储层，基准、悲观、乐观三个情形与原输出一致
- 本报告分析行业供需、价格和成本对公司利润的影响，不涉及股价，不构成投资建议。不变倍数下的隐含股价是可选的派生输出，单独由 `stockanalysis implied-price` 生成（reports/supplychain/implied_price.md），不在本报告里。
- 数字来自公司文件、研究机构、媒体、行情网站和结构化模型，不来自 XBRL；每条输入的来源 id、日期和核验状态见文末。

## 结论

- 按出货和价格估算，2027 日历年每股盈利 **180.58** 美元，比折成日历年的一致预期 185.05 低 2.4%；悲观 146.59，乐观 198.16。
- 2027 年的利润有指引和合约做依据：FQ1-27 指引收入 61.5（十亿美元）、毛利率 86.25%、每股盈利 38.15；剩余履约义务 134（十亿美元）按合约最低价计；TrendForce 下调后仍预计 2027 年 DRAM 供不应求。
- 风险在 2028 年以后：FY27 净资本开支至少 50，是 FY26 27.37 的 1.8 倍以上，新厂产出大多在 2028 年；NAND 的新增供给 2027 年就到，回落先出现在 NAND。
- 周期视角：收入回到 2027 年的 60%、毛利率回到 FY22 的 45.2% 时，每股盈利约 54（复算 52.6–54.6），只有 2027 年估算的约 30%。

## 需要注意

- 基准情形读了 38 条输入，其中 24 条未核验（假设）：`industry_hbm.mode` = demand_capped；`industry_hbm.price_factor` = 1；`industry_hbm.supply_bngb` = 35.2；`industry_hbm.supply_scale` = 1；`industry_hbm.yield_buffer` = 1.111；`mu.cogs_qoq` = 0.07；`mu.dram_bit_qoq` = 0.03；`mu.fq1_hbm_rev` = 2.5；`mu.hbm_cost_ratio` = 0.3；`mu.hbm_ramp_q1` = 0.175；`mu.hbm_ramp_q2` = 0.225；`mu.hbm_ramp_q3` = 0.275；`mu.hbm_ramp_q4` = 0.325；`mu.hbm_share_2027` = 0.2；`mu.interest_q` = 0.7；`mu.nand_bit_qoq` = 0.05；`mu.opex_qoq` = 0.04；`price.dram_q1` = 0.08；`price.dram_q2` = 0.04；`price.dram_q3` = 0.01；`price.dram_q4` = 0；`price.nand_q2` = -0.06；`price.nand_q3` = -0.08；`price.nand_q4` = -0.1。理由见文末表格。
- 行业 HBM 价格口径和英伟达一侧不一致：这里用 TrendForce 2027 年 HBM4 区间中点 4.25 美元/Gb；英伟达 v8 的中心是 2.05 × (1 + 70%) = 3.485。只把 HBM 价格换成后者，美光 2027 日历年每股盈利是 177.93（-1.5%）。这是本仓库新增的推导，源材料没有这个数。
- FY28 一致预期只有雅虎财经一个来源；日历年一致预期 = (8 × FY27 + 4 × FY28) ÷ 12。

## 一、需求与供给：DRAM 仍紧，NAND 先松

HBM 接英伟达一侧的供给约束：2027 年 ABF 载板是 AI 芯片最紧的环节（见 `reports/supplychain/NVDA.md` 第二节），加速器出货少了，HBM 的需求也被卡住。

| 行业 HBM 2027 年 | 数值 | 算式 |
|---|---:|---|
| 载板约束下的 HBM 用量（十亿 Gb） | 30.19 | v4.1 加速器层输出 |
| 需求（含良率缓冲） | 33.55 | × 1.111 |
| 供给 | 35.2 | 三家合计（假设） |
| 售出 | 33.55 | min(供给, 需求) |
| 使用率 | 95.3% | 售出 ÷ 供给 |
| 行业 HBM 收入（十亿美元） | 142.6 | × 4.25 美元/Gb |
| 美光 HBM 收入，2027 日历年 | 28.5 | × 份额 20%；占美光收入 9.6% |

- DRAM：TrendForce 11-25 下调预测后仍预计 2027 年 DRAM 供不应求。美光收入大部分来自 DRAM（FY26 75.6%）。
- NAND：2027 年行业资本开支 +26.7% 到 29.9（十亿美元），位元供给 +25% 到 +30%；中国云厂商从 4Q26 中开始削减 2027 年企业级 SSD 采购；同期削减的服务器 DRAM 由北美云厂商补上，企业级 SSD 这边北美新增少于中国削减。
- 所以美光对 HBM 的敞口约一成，对 2027 年利润影响最大的是常规 DRAM 和 NAND 的合约价。

## 二、价格路径与合约缓冲

有效价格变化 = 市场价格变化 × (1 − 合约覆盖 × (1 − 传导率))。美光长期协议覆盖约 35% 的位元，约 1/4 定期议价，传导率 25%。

| 日历季度 | 常规 DRAM 市场价 | 美光有效 | NAND 市场价 | 美光有效 |
|---|---:|---:|---:|---:|
| 1Q27 | +8.0% | +5.9% | -2.5% | -1.8% |
| 2Q27 | +4.0% | +3.0% | -6.0% | -4.4% |
| 3Q27 | +1.0% | +0.7% | -8.0% | -5.9% |
| 4Q27 | +0.0% | +0.0% | -10.0% | -7.4% |

## 三、季度利润路径（十亿美元，非 GAAP）

FQ1-27 用公司指引；之后每季：常规 DRAM、NAND = 上季 × (1 + 位元增速) × (1 + 有效价格变化)；HBM = 2027 年美光 HBM 收入 × 季度爬坡比例；非 HBM 成本每季 +7%（折旧上升），HBM 成本 = HBM 收入 × 30%。

| 季度 | 收入 | HBM | 常规 DRAM | NAND | 毛利率 | 营业费用 | 净利润 | 每股盈利 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| FQ1-27 | 61.50 | 2.50 | 43.99 | 14.70 | 86.25% | 2.06 | 43.93 | 38.20 |
| FQ2-27 | 68.43 | 4.99 | 47.99 | 15.15 | 85.76% | 2.14 | 48.66 | 42.31 |
| FQ3-27 | 72.81 | 6.42 | 50.89 | 15.20 | 85.24% | 2.23 | 51.45 | 44.74 |
| FQ4-27 | 75.97 | 7.84 | 52.80 | 15.02 | 84.48% | 2.32 | 53.17 | 46.24 |
| FQ1-28 | 78.57 | 9.27 | 54.38 | 14.61 | 83.60% | 2.41 | 54.38 | 47.29 |

## 四、2027 年每股盈利与一致预期

一致预期：FY27 175.08、FY28 204.99，折成日历年 (8 × 175.08 + 4 × 204.99) ÷ 12 = 185.05。悲观：DRAM 2Q27 起转跌、NAND 跌得更快、合约传导率 50%、HBM 价格 -20%；乐观：DRAM 涨幅收窄得更慢、NAND 温和下跌、HBM 全部售出、份额 22%。

| 情景 | FY27 收入 | FY27 每股盈利 | 比 FY27 一致预期 | 2027 日历年收入 | 2027 日历年每股盈利 | 比日历年一致预期 |
|---|---:|---:|---:|---:|---:|---:|
| 基准 | 278.7 | 171.50 | -2.0% | 295.8 | **180.58** | -2.4% |
| 悲观 | 251.8 | 152.49 | -12.9% | 248.1 | 146.59 | -20.8% |
| 乐观 | 294.3 | 182.35 | +4.2% | 320.9 | 198.16 | +7.1% |

## 五、周期视角：2027 年是高点

- 上一轮：FY22 毛利率 45.2%；FY23 收入从 30.76 降到 15.54（十亿美元）（-49.5%），年报 GAAP 毛利率 -9.1%；存货天数在 FY23 第三季度升到最高的 168 天。
- 这一轮：FQ1-27 毛利率指引 86.25%，是上一轮高点的 1.9 倍；FY26 第四季度存货天数 129，第三季度降到过 120 天的目标。
- 周期正常化示意（MU_SNDK_RISK §4.2）：收入 = 2027 日历年估算 295.8 × 60%，毛利率 45.2%，营业费用和税率不变。每股盈利约 54（复算：不计利息 52.56，计利息 54.63）；毛利率只回到 30% 时 32.6–34.7（毛利率 30%）。是示意，不是预测。

## 六、新供给什么时候到

- 美光：FY27 净资本开支至少 50，FY26 27.37（十亿美元）。爱达荷新厂 2027 年年中出首批 DRAM 晶圆；爱达荷第二洁净室 2028 年下半年投产；广岛新洁净室 2028 年底出货。
- NAND 全行业 2027 年资本开支 29.9（+26.7%），新增位元 2027 年就到，和降价同一年。

## 七、2026-12-17 看哪四个数

| 观察点 | 对照 | 读法 |
|---|---|---|
| FQ1-27 每股盈利 | 指引 38.15，一致预期 38.25 | 低于指引：2027 年利润有依据这一条变弱，估算下调；高于指引：只说明 2027 年更稳，风险仍在 2028 年以后 |
| FQ1-27 毛利率 | 指引 86.25% | 守住：2027 年估算站得住；低于指引：估算往下改 |
| 存货天数 | 上季 129 天（上一轮高点 168，目标 120） | 升向上一轮高点：货在积压，回落早于 2028 年；降回目标：供给仍偏紧 |
| **FQ2-27 每股盈利指引** | 估算 42.31，一致预期 42.06 | 离 2027 年价格走势最近。低于两者：回落提前；持平或高于：回落的时点往后推 |

可以用代码检查：`memory.december_check(ds, res, fq1_eps=..., fq1_gm=..., inventory_days=..., fq2_eps_guide=...)`。

## 数据来源与核验状态

本报告读取了 `data/supplychain/memory.toml` 的 81 条输入：已核验 28、推导 9、未核验 44。

状态：已核验 = 原核对表给出具名来源；推导 = 由其他输入按算式算出，或是结构化模型的输出与反推值（算式可复核，输入可能是假设）；未核验 = 假设、只有搜索摘要或来源冲突。

| 键 | 数值 | 单位 | 状态 | 来源层级 | 来源 id | 日期 | 算式或说明 |
|---|---:|---|---|---|---|---|---|
| `industry_hbm.hbm_used_bngb` | 30.1939 | bn_Gb | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 加速器层：载板分配后各家实际出货 × 每颗 HBM 容量 × 8 ÷ 1000（不含良率缓冲） |
| `industry_hbm.mode` | demand_capped | text | 未核验 | 假设 | ASM-021 | 2026-11-25 | 售出 = min(供给, 载板约束下的需求 × 良率缓冲)；乐观情形改为全部售出（长约、「售罄」） |
| `industry_hbm.price_factor` | 1 | x | 未核验 | 假设 | ASM-021 | 2026-11-25 | 价格倍数，基准 1.0；悲观情形 0.8 |
| `industry_hbm.price_usd_per_gb` | 4.25 | USD_per_Gb | 推导 | 推算 | REP-036、V8-K1 | 2026-11-18 | TrendForce 2027 年 HBM4 每 Gb 3.00–5.50 美元的中点 (3.00 + 5.50) ÷ 2 = 4.25。注意：英伟达一侧 v8 的中心是 2.05 × 1.70 ≈ 3.49，两个模型口径不同 |
| `industry_hbm.supply_bngb` | 35.2 | bn_Gb | 未核验 | 假设 | REP-033 | 2026-11-24 | 三家合计 2027 年 HBM 供给；按 TrendForce +65.7% 的口径约 37.6 |
| `industry_hbm.supply_scale` | 1 | x | 未核验 | 假设 | ASM-021 | 2026-11-25 | 供给倍数，基准 1.0 |
| `industry_hbm.v8_center_price_usd_per_gb` | 3.485 | USD_per_Gb | 推导 | 推算 | V8-K1 | 2026-11-29 | 英伟达一侧 v8 的中心口径：TrendForce 2026 年 HBM4 每 Gb 2.05 美元 × (1 + 70%) = 3.485。只用于口径冲突的敏感性，不进基准 |
| `industry_hbm.yield_buffer` | 1.111 | x | 未核验 | 假设 | REP-035 | 2026-11-24 | 封装良率缓冲 11% |
| `market_facts.china_csp_cuts` | 中国云厂商从 4Q26 中开始削减 2027 年企业级 SSD 采购；同期削减的服务器 DRAM 由北美云厂商补上，企业级 SSD 这边北美新增少于中国削减 | text | 已核验 | 研究机构 | HBM-060、HBM-055 | 2026-11-25 | TrendForce 没有给削减的百分比 |
| `market_facts.dram_undersupplied_2027` | TrendForce 11-25 下调预测后仍预计 2027 年 DRAM 供不应求 | text | 已核验 | 研究机构 | HBM-060 | 2026-11-25 | DRAM 行业收入预测下调到 1.15 万亿美元（+69%） |
| `market_facts.nand_bits_growth_2027_high` | 0.3 | ratio | 已核验 | 研究机构 | HBM-053 | 2026-11-19 | 同上 |
| `market_facts.nand_bits_growth_2027_low` | 0.25 | ratio | 已核验 | 研究机构 | HBM-053 | 2026-11-19 | TrendForce：2027 年 NAND 位元供给 +25%–30% |
| `market_facts.nand_capex_2027` | 29.9 | USD_bn | 已核验 | 研究机构 | HBM-054 | 2026-11-19 | TrendForce：2027 年 NAND 行业资本开支 +26.7% 到 299 亿美元 |
| `market_facts.nand_capex_growth_2027` | 0.267 | ratio | 已核验 | 研究机构 | HBM-054 | 2026-11-19 | 同上 |
| `mu.cogs_qoq` | 0.07 | ratio_qoq | 未核验 | 假设 | ASM-025 | 2026-11-25 | 非 HBM 成本每季 +7%：位元增长加上 FY27 资本开支至少 500 亿美元带来的折旧上升 |
| `mu.consensus_eps_fq1` | 38.25 | USD | 已核验 | 行情网站 | MU-036 | 2026-11-25 | FQ1-27 一致预期 |
| `mu.consensus_eps_fq2` | 42.06 | USD | 已核验 | 行情网站 | MU-036 | 2026-11-25 | FQ2-27（2026-12 至 2027-02）一致预期 |
| `mu.consensus_eps_fy27` | 175.08 | USD | 已核验 | 行情网站 | MU-009 | 2026-11-25 | FY27 非 GAAP 每股盈利一致预期 |
| `mu.consensus_eps_fy28` | 204.99 | USD | 已核验 | 行情网站 | MU-035 | 2026-11-25 | FY28 一致预期，只有雅虎财经一个来源 |
| `mu.contract_cover` | 0.35 | ratio | 已核验 | 一手 | HBM-043 | 2026-09-30 | 长期协议覆盖到 2030 年约 35% 的位元（DRAM 略少、NAND 略多） |
| `mu.contract_pass` | 0.25 | ratio | 推导 | 推算 | MU-030 | 2026-09-30 | 约 3/4 的长期协议收入有带上下限的定价框架，约 1/4 定期议价 → 市场价格变化对协议内位元按 25% 传导 |
| `mu.dram_bit_qoq` | 0.03 | ratio_qoq | 未核验 | 假设 | ASM-023、MU-030 | 2026-11-25 | 公司说 FQ1 位元「个位数」环比增长；爱达荷首批晶圆 2027 年年中 |
| `mu.facts.capex_fy26` | 27.37 | USD_bn | 已核验 | 一手 | HBM-016 | 2026-09-30 | FY26 净资本开支 |
| `mu.facts.capex_fy27_min` | 50 | USD_bn | 已核验 | 一手 | MU-024 | 2026-10-09 | FY27 净资本开支至少 500 亿美元 |
| `mu.facts.earnings_date` | 2026-12-17 | text | 已核验 | 行情网站 | HBM-063、EVID-V | 2026-11-20 | 公布 FQ1-27 业绩并给 FQ2-27 指引 |
| `mu.facts.fab_timeline` | 爱达荷新厂 2027 年年中出首批 DRAM 晶圆；爱达荷第二洁净室 2028 年下半年投产；广岛新洁净室 2028 年底出货 | text | 已核验 | 一手 | MU-028 | 2026-10-09 | 新厂的产出大多在 2028 年 |
| `mu.facts.gm_fy22` | 0.452 | ratio | 已核验 | 行情网站 | MU-037 | 2026-11-25 | 上一轮周期高点 FY22 毛利率 45.18%，与 10-K 的 GAAP 口径一致 |
| `mu.facts.gm_fy23_gaap` | -0.091 | ratio | 已核验 | 已核实事实 | EVID-V | 2023-10-06 | FY23 10-K GAAP 毛利率 −9.1%（非 GAAP 约 −8%）；stockanalysis 的 2.7% 是另一口径 |
| `mu.facts.inventory_days_fq4_26` | 129 | days | 已核验 | 已核实事实 | EVID-V | 2026-09-03 | FY26 第四季度存货天数 |
| `mu.facts.inventory_days_peak` | 168 | days | 已核验 | 已核实事实 | EVID-V | 2023-06-01 | 存货天数上一轮最高点，FY23 第三季度 |
| `mu.facts.inventory_days_target` | 120 | days | 已核验 | 已核实事实 | EVID-V | 2026-06-01 | FY26 第三季度降到过的 120 天目标 |
| `mu.facts.normalized_eps_report` | 54 | USD | 推导 | 推算 | MU-SNDK-RISK | 2026-11-26 | 周期正常化示意：收入回到 2027 日历年估算值的 60%，毛利率回到 FY22 的 45.2%，营业费用和税率不变；报告值约 54，按季度表复算 52.6（不计利息）到 54.6（计利息）。是示意，不是预测 |
| `mu.facts.rev_fy22` | 30.758 | USD_bn | 已核验 | 行情网站 | MU-037 | 2026-11-25 | FY22 收入 |
| `mu.facts.rev_fy23` | 15.54 | USD_bn | 已核验 | 行情网站 | MU-037 | 2026-11-25 | FY23 收入 |
| `mu.facts.rpo` | 134 | USD_bn | 已核验 | 一手 | MU-025 | 2026-09-03 | 剩余履约义务，按合约最低价计；10-K 说按价格下限算的毛利率也高于以往任何一轮周期的季度高点 |
| `mu.fq1_eps_guide` | 38.15 | USD | 已核验 | 一手 | HBM-014、MU-018 | 2026-09-30 | FQ1-27 非 GAAP 每股盈利指引 38.15 ± 1.00 |
| `mu.fq1_gm` | 0.8625 | ratio | 已核验 | 一手 | HBM-014 | 2026-09-30 | FQ1-27 非 GAAP 毛利率指引；上一轮周期高点是 FY22 的 45.2% |
| `mu.fq1_hbm_rev` | 2.5 | USD_bn | 未核验 | 假设 | ASM-022 | 2026-11-25 | 公司不单独披露 HBM 收入；FY26 最大客户不到收入的 10% |
| `mu.fq1_opex` | 2.06 | USD_bn | 已核验 | 一手 | MU-018 | 2026-09-30 | FQ1-27 非 GAAP 营业费用指引 |
| `mu.fq1_rev` | 61.5 | USD_bn | 已核验 | 一手 | HBM-013 | 2026-09-30 | FQ1-27（2026-09 至 11）收入指引 615 亿 ± 15 亿美元 |
| `mu.hbm_cost_ratio` | 0.3 | ratio | 未核验 | 假设 | ASM-025 | 2026-11-25 | HBM 成本 / HBM 收入（HBM 毛利率约 70%，低于公司整体 86%） |
| `mu.hbm_ramp_q1` | 0.175 | ratio | 未核验 | 假设 | ASM-022 | 2026-11-25 | CY27 HBM 收入按季度分配，线性爬坡 |
| `mu.hbm_ramp_q2` | 0.225 | ratio | 未核验 | 假设 | ASM-022 | 2026-11-25 | 同上 |
| `mu.hbm_ramp_q3` | 0.275 | ratio | 未核验 | 假设 | ASM-022 | 2026-11-25 | 同上 |
| `mu.hbm_ramp_q4` | 0.325 | ratio | 未核验 | 假设 | ASM-022 | 2026-11-25 | 同上 |
| `mu.hbm_share_2027` | 0.2 | ratio | 未核验 | 假设 | ASM-022 | 2026-11-25 | 美光占行业 HBM 收入的份额；Counterpoint 2Q26 18%，公司说约等于 DRAM 份额 24%；区间 15%–24% |
| `mu.interest_q` | 0.7 | USD_bn | 未核验 | 假设 | ASM-025 | 2026-11-25 | 每季利息收入；FQ4-26 为 0.575，现金在增加 |
| `mu.mix_dram` | 0.756 | ratio | 推导 | 推算 | MU-022 | 2026-10-09 | FY26 DRAM 100.679 ÷ 总收入 133.188 = 75.6%，假设 FQ1-27 不变 |
| `mu.mix_nand` | 0.239 | ratio | 推导 | 推算 | MU-022 | 2026-10-09 | FY26 NAND 31.785 ÷ 133.188 = 23.9% |
| `mu.nand_bit_qoq` | 0.05 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-053 | 2026-11-25 | 行业 2027 年 NAND 位元 +25%–30% |
| `mu.opex_qoq` | 0.04 | ratio_qoq | 未核验 | 假设 | ASM-025 | 2026-11-25 | 营业费用每季 +4% |
| `mu.shares` | 1.15 | bn_shares | 已核验 | 一手 | MU-019 | 2026-09-30 | FQ1-27 指引的稀释股数；CHIPS 法案限制回购只抵消稀释 |
| `mu.tax` | 0.15 | ratio | 推导 | 推算 | MU-021 | 2026-10-09 | FY26 有效税率 14.8%，Pillar Two 最低税 15%，取 15% |
| `price.dram_q1` | 0.08 | ratio_qoq | 未核验 | 假设 | ASM-023、HBM-060 | 2026-11-25 | 常规 DRAM 1Q27。依据：4Q26 +10%–15%（TrendForce 9-30），涨幅逐季收窄、2027 下半年可能持平（TrendForce 11-25）；具体百分比是假设 |
| `price.dram_q2` | 0.04 | ratio_qoq | 未核验 | 假设 | ASM-023、HBM-060 | 2026-11-25 | 收窄 |
| `price.dram_q3` | 0.01 | ratio_qoq | 未核验 | 假设 | ASM-023、HBM-060 | 2026-11-25 | 下半年持平 |
| `price.dram_q4` | 0 | ratio_qoq | 未核验 | 假设 | ASM-023、HBM-060 | 2026-11-25 | 下半年持平 |
| `price.nand_q1` | -0.025 | ratio_qoq | 推导 | 推算 | HBM-052 | 2026-11-19 | TrendForce：1Q27 NAND 合约价下降 0%–5%，取中点 −2.5% |
| `price.nand_q2` | -0.06 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-052 | 2026-11-25 | TrendForce：2Q27 起所有品类下降，没有给百分比 |
| `price.nand_q3` | -0.08 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-052 | 2026-11-25 | TrendForce：降幅逐季扩大；供给 +25%–30% 对中国云厂商需求偏弱 |
| `price.nand_q4` | -0.1 | ratio_qoq | 未核验 | 假设 | ASM-024、HBM-052 | 2026-11-25 | 同上 |
| `scenario.bear.industry_hbm.price_factor` | 0.8 | x | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观：HBM 价格 −20% |
| `scenario.bear.mu.contract_pass` | 0.5 | ratio | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观：长期协议的价格条件变差，传导率 50% |
| `scenario.bear.price.dram_q1` | 0 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观：DRAM 2Q27 起转跌 |
| `scenario.bear.price.dram_q2` | -0.05 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.dram_q3` | -0.1 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.dram_q4` | -0.15 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.nand_q1` | -0.05 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观：NAND 跌得更快 |
| `scenario.bear.price.nand_q2` | -0.12 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.nand_q3` | -0.15 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bear.price.nand_q4` | -0.15 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 悲观 |
| `scenario.bull.industry_hbm.mode` | all_supply | text | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观：HBM 供给全部售出 |
| `scenario.bull.mu.hbm_share_2027` | 0.22 | ratio | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观：美光 HBM 份额 22% |
| `scenario.bull.price.dram_q1` | 0.12 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观：DRAM 涨幅收窄得更慢 |
| `scenario.bull.price.dram_q2` | 0.08 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.dram_q3` | 0.04 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.dram_q4` | 0.02 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.nand_q1` | 0.03 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观：NAND 只是温和下跌 |
| `scenario.bull.price.nand_q2` | 0 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.nand_q3` | -0.02 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |
| `scenario.bull.price.nand_q4` | -0.04 | ratio_qoq | 未核验 | 假设 | ASM-029 | 2026-11-25 | 乐观 |

来源 id：

- `ASM-021`：模型假设：行业 HBM 售出 = min(供给, 载板约束下的需求 × 1.111)（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-021）
- `ASM-022`：模型假设：美光 HBM 份额 20%、FQ1-27 HBM 收入 25 亿美元、CY27 季度爬坡（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-022）
- `ASM-023`：模型假设：常规 DRAM 2027 年合约价每季 +8/+4/+1/0%，美光 DRAM 位元每季 +3%（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-023）
- `ASM-024`：模型假设：NAND 2027 年合约价每季 −2.5/−6/−8/−10%，美光 NAND 位元每季 +5%（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-024）
- `ASM-025`：模型假设：美光非 HBM 成本每季 +7%、HBM 成本为 HBM 收入的 30%、营业费用每季 +4%、利息收入每季 7 亿美元（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-025）
- `ASM-029`：模型假设：存储悲观、乐观情形的价格路径和合约传导率（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-029）
- `EVID-V`：系列「报告外已核实事实」：美光、闪迪的历史股价、10-K 毛利率、存货天数、财报日期等（2026-11-26，已核实事实；核对位置：shared-materials/evidence-and-sources.md 第二节）
- `HBM-013`：美光 FQ4-26 新闻稿：FQ1-27 收入指引 615 亿 ± 15 亿美元（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 B2） https://finviz.com/news/397277/micron-technology-inc-reports-record-fiscal-fourth-quarter-and-full-year-2026-results
- `HBM-014`：美光 FQ4-26 新闻稿：FQ1-27 非 GAAP 毛利率约 86.25%，每股盈利 38.15 ± 1.00（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 A2） https://finviz.com/news/397277/micron-technology-inc-reports-record-fiscal-fourth-quarter-and-full-year-2026-results
- `HBM-016`：美光 FQ4-26 新闻稿：FY26 净资本开支 273.7 亿美元（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 D6） https://finviz.com/news/397277/micron-technology-inc-reports-record-fiscal-fourth-quarter-and-full-year-2026-results
- `HBM-043`：美光 FQ4-26 电话会文字稿：长期协议覆盖到 2030 年约 35% 的位元（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.webull.com/news/15672802111996928
- `HBM-052`：TrendForce 11-19 新闻稿：NAND 合约价 1Q27 −0%–5%，2Q27 起所有品类下降（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 E9） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-053`：TrendForce 11-19 新闻稿：2027 年 NAND 位元供给 +25%–30%（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 N2） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-054`：TrendForce 11-19 新闻稿：2027 年 NAND 行业资本开支 +26.7% 到 299 亿美元（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 N1） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-055`：TrendForce 11-19 新闻稿：4Q26 合约涨幅预测下调到 8%–13%，现货跌 20% 以上（2026-11-19，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 N4） https://www.trendforce.com/presscenter/news/20261119-13314.html
- `HBM-060`：TrendForce 11-25 新闻稿：2027 年 DRAM 仍供不应求；中国云厂商削减部分服务器 DRAM 与企业级 SSD（2026-11-25，研究机构；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 B5、N3） https://www.trendforce.com/presscenter/news/20261125-13321.html
- `HBM-063`：stockanalysis 新闻：美光 2026-12-17 公布 FQ1-27 业绩（2026-11-20，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 H1） https://stockanalysis.com/news/micron-memory-stocks-plunge-ai-chip-selloff/
- `MODEL-V41`：wafer-model v4.1 基准输出：outputs/v4_1_base/{accel,headline,companies}.csv（加速器层：计划需求 → 各环节供需比 → 载板分配后的出货）（2026-11-25，模型输出；核对位置：wafer-model-v4/model/outputs/v4_1_base/）
- `MU-009`：stockanalysis 美光预测页（S&P Global）：FY27 每股盈利一致预期 175.08（2026-11-25，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 B6） https://stockanalysis.com/stocks/mu/forecast/
- `MU-018`：美光 FQ4-26 新闻稿：FQ1-27 非 GAAP 营业费用约 20.6 亿美元（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://finviz.com/news/397277/micron-technology-inc-reports-record-fiscal-fourth-quarter-and-full-year-2026-results
- `MU-019`：美光 FQ4-26 新闻稿：FQ1-27 稀释股数约 11.5 亿股（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://finviz.com/news/397277/micron-technology-inc-reports-record-fiscal-fourth-quarter-and-full-year-2026-results
- `MU-021`：美光 FY2026 10-K：有效税率 14.8%（Pillar Two 15% 最低税）（2026-10-09，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm
- `MU-022`：美光 FY2026 10-K：按技术分收入 DRAM 1,006.79 亿、NAND 317.85 亿、其他 7.24 亿美元（2026-10-09，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm
- `MU-024`：美光 FY2026 10-K：FY27 净资本开支指引，上半年约 250 亿美元且下半年更高（2026-10-09，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 D6） https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm
- `MU-025`：美光 FY2026 10-K：剩余履约义务约 1,340 亿美元，按最低价计；价格下限下毛利率仍高于以往周期季度高点（2026-10-09，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 B3、B4） https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm
- `MU-028`：美光 FY2026 10-K 与电话会：爱达荷 2027 年年中首批 DRAM 晶圆；爱达荷第二洁净室 2028 下半年；广岛 2028 年底（2026-10-09，一手；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 D7） https://www.sec.gov/Archives/edgar/data/723125/000072312526000023/mu-20260903.htm
- `MU-030`：美光 FQ4-26 电话会：约 3/4 的长期协议收入有定价框架，约 1/4 定期议价（2026-09-30，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.webull.com/news/15672802111996928
- `MU-035`：雅虎财经美光分析页：FY28 每股盈利一致预期 204.99（2026-11-25，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 B8） https://finance.yahoo.com/quote/MU/analysis/
- `MU-036`：雅虎财经美光分析页：本季（FQ1-27）每股盈利一致预期 38.25，下季（FQ2-27）42.06（2026-11-25，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 H3、H5） https://finance.yahoo.com/quote/MU/analysis/
- `MU-037`：stockanalysis 美光年度利润表：FY22 收入 307.58 亿、毛利率 45.18%；FY23 收入 155.40 亿（2026-11-25，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；03 核对表 A3、C3） https://stockanalysis.com/stocks/mu/financials/
- `MU-SNDK-RISK`：MU_SNDK_RISK.md §4.2：周期正常化每股盈利示意（收入为 2027 年估算值的 60%、毛利率回到 FY22 的 45.2%）（2026-11-26，推算；核对位置：wafer-model-v4/MU_SNDK_RISK.md §4.2；03 核对表 F2–F5）
- `REP-033`：v3d 报告：三家合计 2027 年 HBM 供给 352 亿 Gb（2026-11-24，假设；核对位置：wafer-model-v4/data/datapoints.csv REP-033）
- `REP-035`：v3d 报告：HBM 封装良率缓冲 11%（2026-11-24，假设；核对位置：wafer-model-v4/data/datapoints.csv REP-035）
- `REP-036`：v3d 报告：2027 年 HBM 价格取 TrendForce HBM4 区间中点 4.25 美元/Gb（2026-11-24，推算；核对位置：wafer-model-v4/data/datapoints.csv REP-036）
- `V8-K1`：HBM4 价格：UBS 经 Wccftech（每颗 Rubin 4,943 美元）；TrendForce 经 Herald（2027 合约 +70%–140%）；TrendForce 首尔路演（2027 每 Gb 3.00–5.50 对 2026 的 2.05 以上）；首尔经济日报经 Silicon Analysts（每堆叠 560 → 约 1,300 美元）（2026-11-18，媒体；核对位置：01 核对表「v8 成本端核验」K1） https://biz.heraldcorp.com/article/10852833
