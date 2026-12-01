# 英伟达 2028 财年联动模板：需求 → 供给 → 出货颗数 → 收入 → 利润

- 期间：2028 财年（2027-02 至 2028-01，约等于 2027 日历年）
- 生成日期：2026-12-02；数据：`data/supplychain/nvda.toml`（材料截止 2026-11-29）
- 演算：`src/stockanalysis/supplychain/linked.py`；成本和利润沿用 `nvidia.py`
- 本报告分析行业供需、价格和成本对公司利润的影响，不涉及股价，不构成投资建议。不变倍数下的隐含股价是可选的派生输出，单独由 `stockanalysis implied-price` 生成（reports/supplychain/implied_price.md），不在本报告里。
- 数字来自公司文件、研究机构、媒体、行情网站和结构化模型，不来自 XBRL；每条输入的来源 id、日期和核验状态见文末。

## 这个模板做什么

原来的情景（`reports/supplychain/NVDA.md`）直接使用结构化模型 v4.1 给出的出货颗数，改需求或改产能，结果都不会变。本模板由需求、各环节供给和分配规则算出出货颗数，再接到收入、成本和每股盈利。供给默认用公开产能（第三节）；改用 v4.1 的供给、其他输入取默认值时，结果和原来的中心情景 C'-cost 相同（每股盈利 13.93，测试锁定）。

主观输入：需求、需求结构、分配规则、优先系数、产品结构、价格、成本档。数据输入：各环节 2027 年的全行业供给和其他买家需求、每颗用量、成本构成，见文末的来源和核验状态。

## 一、本次的主观输入

| 输入 | 本次 | 默认 | 依据 |
|---|---|---|---|
| 供给口径 | 公开产能 | 公开产能 | 公开口径见第三节 |
| 载板短缺比例（公开口径） | 9.3% | 9.3% | 摩根士丹利 9.3%（二手、未核实）；各机构 9%–14%；Counterpoint 约 20% |
| 需求：按公司计划口径的 2028 财年收入增长 | 75.0% | 75.0% | 公司电话会口头说约 75%（媒体转述）；按 v4.1 重建单价折成颗数 |
| 需求结构：Rubin 占算力需求金额 | 60.0% | 60.0% | 由 v4.1 计划颗数和重建单价推出 |
| 分配规则 | 固定份额（长约锁定产能） | 固定份额（长约锁定产能） | 主观；两种规则在公司计划需求处结果相同 |
| 优先系数（英伟达满足率 ÷ 全行业） | 1.040 | 1.040 | v4.1 给英伟达载板 78.8%，全行业满足率 75.8% |
| 产品结构 | 先满足 Rubin，剩下给 B300 | 先满足 Rubin，剩下给 B300 | rubin_first 对应原情景 B，proportional 对应情景 A |
| 价格：Rubin 每颗收入 ÷ B300 | 2.00 | 2.00 | TrendForce 约 2.0；按公司计划反推 2.44 |
| 价格：2027 年涨价 | 15.0% | 15.0% | 彭博：多数服务器涨价 15% 以上 |
| 成本档 | 中 | 中 | 外部报价的低 / 中 / 压力涨幅 |

## 二、结果

- 状态：**供给决定（ABF 载板）**。
- 需求颗数：B300 4.740、Rubin 2.910（百万）；出货：B300 4.250、Rubin 2.910，是需求的 93.6%。
- 需求颗数如果全部出货、Rubin 按本次的 2.00 倍、不涨价，收入是 664.6（+56.9%）。和填的需求增长 75.0% 不同，是因为需求按 v4.1 重建单价（Rubin 2.44 倍）折成颗数。
- 收入 725.4（十亿美元），比 2027 财年 +71.2%；毛利率 71.25%；营业利润 470.6；每股盈利 **16.19**，一致预期 16.61（-2.6%）。
- 其他输入不变、改用结构化模型 v4.1的供给：供给决定（ABF 载板），收入 633.8，每股盈利 13.93。

## 三、供给口径：v4.1 和公开产能

| 环节 | 单位 | v4.1 供给 | v4.1 依据 | 公开产能 | 公开口径的算法和依据 |
|---|---|---:|---|---:|---|
| ABF 载板 | 百万 B300 当量 | 12.66 | v4.1 输出（推导） | 15.15 | 全行业计划需求 16.70 × (1 − 短缺 9.3%)；没有公开的绝对产能，短缺比例是二手、未核实 |
| HBM | 十亿 Gb | 35.20 | v3d 报告（未核验，出处不明） | 39.20 | 韩亚证券 2026-11-13：2027 年三家出货合计（二手） |
| CoWoS 封装 | 千片 | 1,596.00 | v4.1：(13.5 + 5.5 万片/月) × 12 × 0.70 | 2,373.00 | (高盛台积电全年 2,730 千片 + 封测厂 55 千片/月 × 12) × 0.70；封测厂产能和有效系数仍是 v4.1 假设 |

公开口径里的其他估计（第六节用来做敏感性）：

| 估计 | 环节 | 全行业供给 |
|---|---|---:|
| 载板短缺 14%（各机构区间上沿） | ABF 载板 | 14.36 |
| 载板短缺 20%（Counterpoint） | ABF 载板 | 13.36 |
| HBM 576 亿 Gb（UBS 5 月推算） | HBM | 57.62 |
| CoWoS：台积电每月 13 万片（2026）到 20 万片（2027）取平均（商业时报） | CoWoS 封装 | 1,848.00 |
| HBM 需求按韩亚证券 440 亿 Gb（其他买家需求相应提高） | HBM | 35.72（等效供给） |

- 其他买家的需求仍然用 v4.1 的计划值；只有供给换成了公开数据。
- HBM 的公开估计差距很大：韩亚证券 11 月 392 亿 Gb；UBS 5 月给三星 230 亿、海力士 231 亿，两家合计约占 80%，推算三家约 576 亿。韩亚证券同时估计需求约 440 亿，高于 v4.1 的全行业计划需求 401 亿，说明 v4.1 的需求口径可能漏了一部分买家。
- CoWoS 无论用哪个公开估计，都明显多于 v4.1，不再是限制。

## 四、各环节的需求、供给和分配（本次口径）

| 环节 | 单位 | 英伟达需求 | 其他买家需求 | 全行业供给 | 全行业满足率 | 英伟达分到 | 英伟达满足率 | 实际用掉 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| ABF 载板 | 百万 B300 当量 | 8.61 | 8.09 | 15.15 | 90.7% | 8.12 | 94.3% | 8.12 |
| HBM | 十亿 Gb | 17.63 | 22.47 | 39.20 | 97.8% | 17.63 | 100.0% | 16.50 |
| CoWoS 封装 | 千片 | 942.41 | 692.91 | 2,373.00 | 100.0% | 942.41 | 100.0% | 887.92 |
| 先进制程晶圆（N3） | 供需比 | — | — | — | 100.0% | — | 100.0% | — |
| 先进制程晶圆（N4） | 供需比 | — | — | — | 100.0% | — | 100.0% | — |

其他买家需求 = v4.1 全行业计划需求 − 英伟达计划需求，固定不变。先进制程晶圆只有供需比，没有绝对量，按不随需求变化的满足率处理。

## 五、只改需求：需求增长 → 收入和每股盈利

其他输入都按本次的值不变，只改需求增长（按公司计划口径）。实际增长里包含涨价，也受 Rubin 单价倍数影响，所以需求增长 0% 时实际增长也不是 0。

| 需求增长 | 状态（固定份额） | 出货 ÷ 需求 | 收入 | 实际增长 | 每股盈利 | 收入（按订单比例分） | 每股盈利（按订单比例分） |
|---|---|---:|---:|---:|---:|---:|---:|
| 0% | 需求决定 | 100.0% | 433.3 | +2.3% | 9.05 | 433.3 | 9.05 |
| 15% | 需求决定 | 100.0% | 498.5 | +17.6% | 10.64 | 498.5 | 10.64 |
| 30% | 需求决定 | 100.0% | 563.6 | +33.0% | 12.24 | 563.6 | 12.24 |
| 45% | 需求决定 | 100.0% | 628.7 | +48.4% | 13.83 | 628.7 | 13.83 |
| 60% | 需求决定 | 100.0% | 693.8 | +63.8% | 15.42 | 687.9 | 15.28 |
| 75% | 供给决定（ABF 载板） | 93.6% | 725.4 | +71.2% | 16.19 | 725.4 | 16.19 |
| 90% | 供给决定（ABF 载板） | 84.8% | 737.4 | +74.0% | 16.47 | 760.6 | 17.04 |
| 105% | 供给决定（ABF 载板） | 77.4% | 749.4 | +76.9% | 16.75 | 793.8 | 17.85 |

- 固定份额：需求增长不超过 65.5% 时，出货等于需求，收入跟着需求走；超过以后，英伟达分到的载板用完，颗数不再增加。收入还会慢慢上升，原因是多出来的需求里 Rubin 更多，每单位载板能卖更多钱。
- 按订单比例分：需求增长超过 56.6% 全行业就开始短缺。之后英伟达订得越多分得越多，收入随需求上升，但上升得比需求慢。
- 两种规则在公司计划需求（75%）这一点上结果相同，其他需求下差别很大。外部看不到英伟达和载板厂的合同，所以分配规则只能主观选择。
- 供给决定收入的区间里，需求主要通过价格起作用；本模板的价格是单独的主观输入，没有和短缺程度联动。

## 六、只改供给：一个环节的产能变化

| 2027 年全行业供给 | 状态 | 收入 | 每股盈利 | 每股盈利变化 |
|---|---|---:|---:|---:|
| 本次输入 | 供给决定（ABF 载板） | 725.4 | 16.19 | — |
| 载板短缺 14%（各机构区间上沿） | 供给决定（ABF 载板） | 696.5 | 15.47 | -4.4% |
| 载板短缺 20%（Counterpoint） | 供给决定（ABF 载板） | 659.7 | 14.57 | -10.0% |
| HBM 576 亿 Gb（UBS 5 月推算） | 供给决定（ABF 载板） | 725.4 | 16.19 | +0.0% |
| CoWoS：台积电每月 13 万片（2026）到 20 万片（2027）取平均（商业时报） | 供给决定（ABF 载板） | 725.4 | 16.19 | +0.0% |
| HBM 需求按韩亚证券 440 亿 Gb | 供给决定（HBM） | 720.3 | 16.06 | -0.8% |
| 三个环节都用 v4.1 的供给 | 供给决定（ABF 载板） | 633.8 | 13.93 | -14.0% |
| 载板 +10% | 需求决定 | 759.0 | 17.02 | +5.1% |
| 载板 +20% | 需求决定 | 759.0 | 17.02 | +5.1% |
| 载板 −10% | 供给决定（ABF 载板） | 669.7 | 14.81 | -8.5% |
| HBM −10% | 供给决定（HBM） | 714.4 | 15.91 | -1.7% |
| HBM −20% | 供给决定（HBM） | 661.1 | 14.60 | -9.8% |
| CoWoS −15% | 供给决定（ABF 载板） | 725.4 | 16.19 | +0.0% |

改一个环节的供给，看最紧的环节会不会换。供给增加后，下一个变紧的环节会接着限制颗数。

## 七、限制

- 公开产能大多是券商和研究机构的估计，经媒体或二手转述，不是公司公告。台积电、载板厂、存储厂都不公布精确产能。
- 载板没有公开的绝对产能。公开口径用"v4.1 全行业计划需求 × (1 − 短缺比例)"，短缺比例是二手、未核实的数，而且没说只算 AI 载板还是全部载板。AI 载板层数多、面积大，短缺可能比全部载板更严重。这是结论最大的不确定性。
- 载板扩产慢于其他环节：欣兴董事长说 2028 年 IC 载板产能约是 2024 年的 2.0 倍，同期 CoWoS 约 6.8 倍（二手转述，未核实）。所以就算 2027 年的缺口比 v4.1 小，载板仍然最可能是限制。
- 其他买家的需求、每颗用量、封测厂 CoWoS 产能和有效系数仍然是 v4.1 的假设。
- 价格没有和短缺程度联动。英伟达按合同分配产品，不按出价高低卖；历史上只有这一轮短缺，没有数据可以估计这个关系。
- 其他买家（AMD、谷歌、亚马逊等自研芯片）的需求固定在 v4.1 的计划值，不随价格和英伟达的出货变化。
- 所有环节用同一个优先系数；一个环节因为别的环节短缺而空出来的产能，不会再分给英伟达。
- 营业费用、其他收入、税率、股数固定，不随收入变化。
- 模板没有用历史数据回测过。要回测，需要 2024–2026 年各环节的产能数据，目前仓库里没有。

## 数据来源与核验状态

本模板读取了 `data/supplychain/nvda.toml` 的 77 条输入：已核验 28、推导 30、未核验 19。

状态：已核验 = 原核对表给出具名来源；推导 = 由其他输入按算式算出，或是结构化模型的输出与反推值（算式可复核，输入可能是假设）；未核验 = 假设、只有搜索摘要或来源冲突。

| 键 | 数值 | 单位 | 状态 | 来源层级 | 来源 id | 日期 | 算式或说明 |
|---|---:|---|---|---|---|---|---|
| `base.asp_b300_compute_k` | 50.65 | USD_k | 推导 | 模型重建 | REP-045 | 2026-11-24 | 反推值：让计划颗数与 v3d 报告的 474 万颗一致；全口径每颗收入 = 50.65 ÷ 0.85 = 59.6 千美元 |
| `base.asp_rubin_compute_k` | 123.75 | USD_k | 推导 | 模型重建 | REP-045 | 2026-11-24 | 反推值：让计划颗数与 v3d 报告的 291 万颗一致；全口径 145.6 千美元，是 B300 的 2.44 倍（公司收入计划倒推，高于所有外部估计，不作中心） |
| `base.compute_frac` | 0.85 | ratio | 未核验 | 假设 | REP-043 | 2026-11-24 | 算力占受载板限制的数据中心收入的比例；v3d 报告没有这个数，是重建时设定的 |
| `base.cowos_per_wafer_b300` | 9 | pkgs | 未核验 | 假设 | ASM-007 | 2026-11-25 | 每片 CoWoS 晶圆封装 B300 的颗数 |
| `base.cowos_per_wafer_rubin` | 7 | pkgs | 未核验 | 假设 | ASM-007 | 2026-11-25 | 每片 CoWoS 晶圆封装 Rubin 的颗数 |
| `base.diluted_shares` | 24.186 | bn_shares | 已核验 | 一手 | NVDA-016、V8-M3 | 2026-11-17 | 第三季度稀释股数 |
| `base.fy27_rev` | 423.68 | USD_bn | 推导 | 推算 | NVDA-031、NVDA-026 | 2026-11-17 | 前三季度 293.681 + 第四季度指引 130.0 = 423.681；模型 v4.1 和 v8 脚本取 423.68 |
| `base.gm_q4_fy27` | 0.715 | ratio | 已核验 | 一手 | NVDA-027、V8-P3 | 2026-11-17 | 第四季度毛利率指引 71.0%–72.0% 的中值；v8 把它当作 2027 年成本的起点（含 2026 年已发生的全部涨价） |
| `base.hbm_gb_b300` | 288 | GB | 推导 | 推算 | HBM-048 | 2026-11-25 | GB300 NVL72 整柜 20 TB ÷ 72 ≈ 278–288 GB，取 288；产品页没有列每颗容量 |
| `base.hbm_gb_rubin` | 288 | GB | 已核验 | 一手 | HBM-046 | 2026-11-25 | Vera Rubin NVL72 产品页：每颗 Rubin 288 GB HBM4 |
| `base.opex_fy28` | 46.2 | USD_bn | 推导 | 推算 | NVDA-028、ASM-012 | 2026-11-25 | 第四季度营业费用指引 110 亿美元（14 周）折 13 周 102.1 亿，每季 +5%，四季合计 462 亿；每季 +5% 是假设 |
| `base.other_income_fy28` | 1 | USD_bn | 推导 | 推算 | NVDA-010、ASM-012 | 2026-11-25 | 第三季度非 GAAP 其他收入 0.253 × 4 = 1.01，取 1.0 |
| `base.plan_growth` | 1.75 | x | 已核验 | 媒体 | NVDA-033、V8-K13 | 2026-11-17 | 公司说下一财年收入增长约 75%；TIKR 摘要与 Newsquawk 电话会实时转述，文字稿未打开；是否已扣除中国未核实 |
| `base.plan_units_b300_m` | 4.7401 | M_units | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 accel.csv：计划收入 741.44 扣除 35.3、乘 0.85，Rubin 占算力收入 60%，按重建单价折算的 B300 计划颗数 |
| `base.plan_units_rubin_m` | 2.9102 | M_units | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | 同上，Rubin 计划颗数 |
| `base.ship_units_b300_m` | 3.735 | M_units | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 accel.csv：载板按「英伟达专属增量优先、其余按需求比例」分配后的 B300 出货 |
| `base.ship_units_rubin_m` | 2.293 | M_units | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | 同上，Rubin 出货 |
| `base.sub_idx_b300` | 1 | B300_eq | 推导 | 推算 | REP-021 | 2026-11-24 | 载板当量的计量单位：一颗 B300 = 1 |
| `base.sub_idx_rubin` | 1.33 | B300_eq | 未核验 | 假设 | REP-021 | 2026-11-24 | v3d 报告给出的 Rubin 载板面积系数（面积 1.49 倍，敏感性 2.24），没有外部来源 |
| `base.tax_rate` | 0.17 | ratio | 已核验 | 一手 | NVDA-030 | 2026-11-17 | 2027 财年全年税率指引中值，沿用到 2028 财年 |
| `base.uncon_rev` | 35.3 | USD_bn | 推导 | 模型重建 | REP-042、NVDA-003 | 2026-11-24 | v3d 报告反推的重建值，拟合 585.4 与 588.7；边缘计算等不受载板限制的收入，单价和成本都按不变 |
| `capacity.abf_gap_2027_cluster_high` | 0.14 | ratio | 未核验 | 摘要 | CAP-VLSI-ABF | 2026-12-01 | VLSI Korea：各机构 2027 年缺口集中在 9%–14%，取上沿；页面日期未核对 |
| `capacity.abf_gap_2027_counterpoint` | 0.2 | ratio | 未核验 | 摘要 | CAP-CP-TGLASS | 2026-12-01 | Counterpoint 报告摘要：T-glass 短缺，新产能 2027 年才到位，缺口约 20%；只读到搜索摘要 |
| `capacity.abf_gap_2027_ms` | 0.093 | ratio | 未核验 | 摘要 | CAP-KI-ABF | 2026-10-14 | 摩根士丹利 ABF 载板 2027 年短缺 9.3%（原 6.2%），二手转述且转述方标未核实；没说按需求还是按供给算，也没说只算 AI 载板 |
| `capacity.cowos_tsmc_2027_goldman_kw` | 2730 | k_wafers | 已核验 | 媒体 | V8-S1 | 2026-10-27 | 高盛：台积电 2027 年 CoWoS 全年 273 万片（2026 年 127.5 万片），全年口径 |
| `capacity.cowos_tsmc_kpm_2026_ctee` | 130 | k_wafers_per_month | 已核验 | 媒体 | V8-S1 | 2026-10-27 | 商业时报转述分析师：2026 年月产能超过 13 万片；没说是年底还是平均（高盛 2026 年全年折合每月约 10.6 万片） |
| `capacity.hbm_2027_hana_bngb` | 39.2 | bn_Gb | 已核验 | 二手 | CAP-HANA-HBM | 2026-11-13 | 韩亚证券：2027 年 HBM 出货，海力士 18.4、三星 16.0、美光 4.8；转述页说原报告按 GB 给出，Gb 是转述方换算 |
| `capacity.hbm_2027_hana_demand_bngb` | 44 | bn_Gb | 已核验 | 二手 | CAP-HANA-HBM | 2026-11-13 | 同一报告：2027 年 HBM 需求约 440 亿 Gb，高于供给 392 亿 |
| `capacity.hbm_2027_ubs_bngb` | 57.625 | bn_Gb | 推导 | 推算 | CAP-UBS-HBM | 2026-05-13 | (三星 23.0 + 海力士 23.1) ÷ 两家合计份额 0.80；比韩亚证券 11 月的 39.2 高 47%，两家机构差距很大 |
| `capacity.hbm_2027_ubs_samsung_bngb` | 23 | bn_Gb | 已核验 | 媒体 | CAP-UBS-HBM | 2026-05-13 | UBS：三星 2027 年 HBM 出货，从 20.3 上调 |
| `capacity.hbm_2027_ubs_skhynix_bngb` | 23.1 | bn_Gb | 已核验 | 媒体 | CAP-UBS-HBM | 2026-05-13 | UBS：海力士 2027 年 HBM 出货，从 24.7 下调 |
| `capacity.hbm_2027_ubs_two_share` | 0.8 | ratio | 已核验 | 媒体 | CAP-UBS-HBM | 2026-05-13 | UBS：三星、海力士各约 40%，美光约 20% |
| `capacity.substrate_2028_vs_2024` | 2 | x | 未核验 | 摘要 | CAP-KI-ABF | 2026-10-20 | 欣兴董事长（TPCA 2026-10-20，二手转述）：2028 年 IC 载板产能是 2024 年的 2.0 倍，CoWoS 6.8 倍，云厂商资本开支 6.3 倍 |
| `consensus.eps_fy28` | 16.61 | USD | 已核验 | 行情网站 | NVDA-039、V8-M1 | 2026-11-24 | 2028 财年非 GAAP 每股盈利一致预期；11-27 再查未变 |
| `cost.b300.cowos_k` | 1.1 | USD_k | 推导 | 推算 | V8-K6、V8-K10 | 2026-11-29 | 取 Epoch B200 的 CoWoS-L 1,100 美元 |
| `cost.b300.grace_lpddr_gb` | 480 | GB | 推导 | 推算 | V8-K3 | 2026-11-29 | Grace 每颗 480 GB LPDDR5X，两颗 B300 共用一颗 Grace，每颗分 240 GB；容量为产品规格，系列没有单独记来源 |
| `cost.b300.grace_lpddr_usd_per_gb` | 12 | USD_per_GB | 推导 | 推算 | V8-K3 | 2026-11-29 | 第四季度水平取 12 美元/GB，低于 SOCAMM 的 12.9（19,355 ÷ 1,500），因 Grace 用板载 LPDDR5X；2027 年 LPDDR5X 合约价未核实 |
| `cost.b300.hbm3e_usd_per_gb` | 12.5 | USD_per_GB | 推导 | 推算 | V8-K2 | 2026-11-29 | 在三星约 12 美元/GB（1.50 美元/Gb × 8）和 Silicon Analysts 2026 年 12 层均价 12.20（区间 11.10–13.90）之间取 12.5；288 GB 合 3,600 美元 |
| `cost.b300.logic_k` | 0.95 | USD_k | 推导 | 推算 | V8-K5、V8-K10 | 2026-11-29 | 两颗 4NP 晶粒：Epoch B200 的 900 美元加 2026 年调价，取 950 |
| `cost.b300.ms_pcb_rack_k` | 35.1 | USD_k_per_rack | 已核验 | 媒体 | V8-K8 | 2026-05-21 | 摩根士丹利物料表：GB300 每柜电路板 35,100 美元，每颗 488 美元 |
| `cost.b300.substrate_k` | 0.25 | USD_k | 未核验 | 假设 | V8-K7 | 2026-11-29 | ABF 载板单价没有找到 AI GPU 载板的每片价格；250 美元是从 Epoch 模块辅料 480 美元里拆出的，占成本 1.5% |
| `cost.b300.sys_k` | 2 | USD_k | 未核验 | 假设 | V8-K9 | 2026-11-29 | 每颗 B300 的电路板 + NVLink 交换芯片分摊 + 网卡 + DPU + 托盘件，按 2,000 美元估计；01 核对表记作推算，但没有可重复的算式，这里按假设处理 |
| `cost.epoch.b200_cowos_k` | 1.1 | USD_k | 已核验 | 研究机构 | V8-K10 | 2025-12-10 | Epoch B200 拆解：CoWoS-L |
| `cost.epoch.b200_hbm_k` | 2.9 | USD_k | 已核验 | 研究机构 | V8-K10 | 2025-12-10 | Epoch B200 拆解：HBM 192 GB |
| `cost.epoch.b200_logic_k` | 0.9 | USD_k | 已核验 | 研究机构 | V8-K10 | 2025-12-10 | Epoch B200 拆解：逻辑晶粒 |
| `cost.epoch.b200_module_aux_k` | 0.48 | USD_k | 已核验 | 研究机构 | V8-K10 | 2025-12-10 | Epoch B200 拆解：模块辅料（含载板） |
| `cost.epoch.b200_yield_loss_k` | 1 | USD_k | 已核验 | 研究机构 | V8-K10 | 2025-12-10 | Epoch B200 拆解：封装良率损失 |
| `cost.increase.abf_center` | 0.2 | ratio | 推导 | 推算 | V8-K7 | 2026-10-14 | 摩根士丹利 2027 年同比 +25% 以上，扣掉 2026 下半年已涨的 5%–10%：1.25 × 1.0375 ÷ 1.075 − 1 ≈ 20.6%，取 20% |
| `cost.increase.cowos_center` | 0.15 | ratio | 推导 | 推算 | V8-K6 | 2026-10-27 | (10% + 20%) ÷ 2 |
| `cost.increase.hbm3e_center` | 0.3 | ratio | 未核验 | 假设 | V8-K2 | 2026-11-29 | 假设：供应商说 HBM 与标准 DRAM 的利润差会缩小；正文写「按 HBM3E 涨 30% 假设」 |
| `cost.increase.hbm4_center` | 0.7 | ratio | 已核验 | 媒体 | V8-K1 | 2026-08-26 | TrendForce 经 Herald：2027 年 HBM 合约价可能涨 70%–140%，部分长约有价格上限，英伟达是最大买家，取区间低端作中性；英伟达自己的合约价未核实 |
| `cost.increase.logic_center` | 0.05 | ratio | 推导 | 推算 | V8-K5 | 2026-10-27 | 3%–6%（自由时报）与 3 纳米 5%–10%（工商时报）的重叠处，取 5% |
| `cost.increase.lpddr_center` | 0.118 | ratio | 推导 | 推算 | V8-K3、ASM-023 | 2026-11-25 | 季度路径 +8%、+4%、+1%、0（本项目假设 ASM-023，依据 TrendForce「涨幅逐季收窄」）：(1.08 + 1.1232 + 1.1344 + 1.1344) ÷ 4 − 1 = 11.8%；对第四季度水平，不对 2026 年均价 |
| `cost.increase.net_center` | 0.05 | ratio | 未核验 | 假设 | V8-K9 | 2026-11-29 | 同上 |
| `cost.increase.pcb_center` | 0.15 | ratio | 未核验 | 假设 | V8-K8 | 2026-11-29 | 同上 |
| `cost.increase.resid_center` | 0 | ratio | 未核验 | 假设 | V8-K9 | 2026-11-29 | 同上 |
| `cost.increase.sys_center` | 0.05 | ratio | 未核验 | 假设 | V8-K9 | 2026-11-29 | 随晶圆 +5% |
| `cost.rubin.logic_k` | 1.4 | USD_k | 推导 | 推算 | V8-K5 | 2026-11-29 | 3 纳米每片约 2 万美元 × 1.15（2026 下半年涨价）= 2.3 万，每片约 18 颗 Rubin 合 1,280，加 I/O 晶粒取 1,400；每片颗数未核实 |
| `cost.rubin.ms_pcb_rack_k` | 116.73 | USD_k_per_rack | 已核验 | 媒体 | V8-K8 | 2026-05-21 | 摩根士丹利物料表：VR200 每柜电路板 116,730 美元，每颗 1,621 美元 |
| `cost.rubin.sys_k` | 4 | USD_k | 未核验 | 假设 | V8-K9 | 2026-11-29 | 每颗 Rubin 的电路板 + 交换芯片 + 网卡 + DPU + 托盘件（Vera Rubin 的 L10 计算托盘由英伟达整盘交付），按 4,000 美元估计 |
| `cost.rubin.ubs_gpu_k` | 9.247 | USD_k | 已核验 | 媒体 | V8-K11 | 2026-08-10 | UBS 经 Wccftech：每颗 Rubin GPU，含 HBM4、封装、中介层和外围件；有一家媒体把同组数归给高盛 |
| `cost.rubin.ubs_hbm4_k` | 4.943 | USD_k | 已核验 | 媒体 | V8-K1、V8-K11 | 2026-08-10 | UBS 经 Wccftech：每颗 Rubin 的 288 GB HBM4，约 17.2 美元/GB。不是英伟达的合约价 |
| `cost.rubin.ubs_socamm_k` | 19.355 | USD_k | 已核验 | 媒体 | V8-K3、V8-K11 | 2026-08-10 | UBS：每颗 Vera 的 SOCAMM2 1.5 TB LPDDR5X，每颗 GPU 分一半 |
| `cost.rubin.ubs_vera_si_k` | 0.704 | USD_k | 已核验 | 媒体 | V8-K11 | 2026-08-10 | UBS：Vera CPU 晶粒（不含内存）；Grace 同价，每颗 GPU 分一半 |
| `pricing.price_up` | 0.15 | ratio | 已核验 | 媒体 | V8-P1 | 2026-08-22 | 彭博：含 Vera Rubin、Grace Blackwell 的服务器多数涨价 15% 以上，2027 年初出货生效。这是服务器价格，英伟达自己的涨幅没有披露 |
| `pricing.rubin_ratio_center` | 2 | x | 已核验 | 研究机构 | V8-P5 | 2026-08-28 | TrendForce：Vera Rubin 系统均价约为 GB300 的两倍。中心情景的 Rubin 每颗收入 = B300 × 2.0 |
| `supply.cowos_demand_plan_kw` | 1635.33 | k_wafers | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 accel.csv cowos demand_at_plan |
| `supply.cowos_eff_factor` | 0.7 | ratio | 未核验 | 假设 | MODEL-V41 | 2026-11-25 | 模型 v4.1 的 CoWoS 有效产能系数 |
| `supply.cowos_osat_kpm` | 55 | k_wafers_per_month | 未核验 | 假设 | MODEL-V41 | 2026-11-25 | 模型 v4.1 的封测厂 CoWoS 月产能，本仓库没有逐项核对 |
| `supply.cowos_supply_2027_kw` | 1596 | k_wafers | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1：(台积电 13.5 万 + 封测厂 5.5 万片/月) × 12 × 0.70 |
| `supply.cowos_tsmc_kpm_ctee` | 200 | k_wafers_per_month | 已核验 | 媒体 | V8-S1 | 2026-10-27 | 商业时报转述分析师的 2027 年台积电 CoWoS 月产能目标 |
| `supply.hbm_demand_plan_2027_bngb` | 40.092 | bn_Gb | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 accel.csv hbm demand_at_plan |
| `supply.hbm_supply_2027_bngb` | 35.2 | bn_Gb | 未核验 | 假设 | REP-033 | 2026-11-24 | v3d 报告的三家合计 2027 年 HBM 供给，原始出处未记录 |
| `supply.ratio_wafer_n3` | 2.57592 | ratio | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 headline.csv ratio.wafer_N3 |
| `supply.ratio_wafer_n4` | 2.66005 | ratio | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 headline.csv ratio.wafer_N4 |
| `supply.substrate_demand_plan_2027` | 16.703 | M_sub_units | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 accel.csv ai_substrate demand_at_plan：各家已公布的 2027 年出货计划 × 载板面积系数 |
| `supply.substrate_supply_2027` | 12.658 | M_sub_units | 推导 | 模型输出 | MODEL-V41 | 2026-11-25 | v4.1 accel.csv ai_substrate supply：各家载板厂 2027 年扩产计划按份额加权（份额是模型假设） |

来源 id：

- `ASM-007`：模型假设：每片 CoWoS 晶圆封装 B300 9 颗、Rubin 7 颗（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-007）
- `ASM-012`：模型假设：营业费用按第四季度 13 周 102.1 亿美元每季 +5%；其他收入 0.253 × 4（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-012）
- `ASM-023`：模型假设：常规 DRAM 2027 年合约价每季 +8/+4/+1/0%，美光 DRAM 位元每季 +3%（2026-11-25，假设；核对位置：wafer-model-v4/data/datapoints.csv ASM-023）
- `CAP-CP-TGLASS`：Counterpoint：从 T-glass 危机到产能侵蚀，多年的载板短缺（缺口约 20%）（页面日期未核对（2026-12-01 查阅），摘要；核对位置：本仓库 2026-12-01 搜索摘要，报告正文未读） https://counterpointresearch.com/de/reports/From-T-Glass-Crisis-Capacity-Erosion-The-Multi-Year-Substrate-Shortage
- `CAP-HANA-HBM`：VLSI Korea 转述韩亚证券 2026-11-13 报告：2027 年 HBM 出货 392 亿 Gb（海力士 47%、三星 41%、美光 12%），需求约 440 亿 Gb（2026-11-14，二手；核对位置：本仓库 2026-12-01 读原页面核对） https://www.vlsi.kr/en/daily-silicon-2026-11-14-en/
- `CAP-KI-ABF`：Korea Invest Insights（2026-11-02，标 secondary·unverified）：摩根士丹利 10-14 把 ABF 载板短缺上调到 2027 年 9.3%、2028 年 13.7%；欣兴董事长：2028 年 IC 载板产能是 2024 年的 2.0 倍（2026-11-02，摘要；核对位置：本仓库 2026-12-01 读原页面核对；摩根士丹利原报告未读） https://koreainvestinsights.substack.com/p/the-202728-ai-bottleneck-is-abf-substrates
- `CAP-UBS-HBM`：Investing.com 转述 UBS：2027 年三星 HBM 230 亿 Gb、海力士 231 亿 Gb，两家各约 40%，美光约 20%（2026-05-13，媒体；核对位置：本仓库 2026-12-01 读原页面核对） https://www.investing.com/news/stock-market-news/ubs-says-samsung-to-reach-market-share-parity-for-hbm-with-sk-hynix-by-2027-4684487
- `CAP-VLSI-ABF`：VLSI Korea：ABF 载板解析，各机构 2027 年短缺 9%–14%、2028 年 14%–19%（页面日期未核对（2026-12-01 查阅），摘要；核对位置：本仓库 2026-12-01 搜索摘要，未逐句核对） https://www.vlsi.kr/en/abf-substrate-deep-anatomy-en/
- `HBM-046`：英伟达 Vera Rubin NVL72 产品页：每颗 Rubin 288 GB HBM4（2026-11-25，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.nvidia.com/en-us/data-center/vera-rubin-nvl72/
- `HBM-048`：英伟达 GB300 NVL72 产品页：整柜 20 TB HBM3E（每颗未列出）（2026-11-25，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://www.nvidia.com/en-us/data-center/gb300-nvl72/
- `MODEL-V41`：wafer-model v4.1 基准输出：outputs/v4_1_base/{accel,headline,companies}.csv（加速器层：计划需求 → 各环节供需比 → 载板分配后的出货）（2026-11-25，模型输出；核对位置：wafer-model-v4/model/outputs/v4_1_base/）
- `NVDA-003`：NVIDIA Q3 FY27 新闻稿：边缘计算收入（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-010`：NVIDIA Q3 FY27 新闻稿：非 GAAP 其他收入 2.53 亿美元（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-016`：NVIDIA Q3 FY27 新闻稿：稀释股数 24,186 百万股（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-026`：NVIDIA Q3 FY27 新闻稿：第四季度（14 周）收入指引（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv；02 核对表 C3） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-027`：NVIDIA Q3 FY27 新闻稿：第四季度毛利率指引 71.0%–72.0%（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-028`：NVIDIA Q3 FY27 新闻稿：第四季度营业费用指引约 110 亿美元（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-030`：NVIDIA Q3 FY27 新闻稿：2027 财年税率指引（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-031`：NVIDIA Q3 FY27 新闻稿：前三季度收入 293,681 百万美元（2026-11-17，一手；核对位置：wafer-model-v4/data/datapoints.csv；02 核对表 C2） https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/default.aspx
- `NVDA-033`：TIKR：英伟达电话会摘要，2028 财年收入增长约 75%（2026-11-19，媒体；核对位置：wafer-model-v4/data/datapoints.csv；02 核对表 A2） https://www.tikr.com/blog/nvidia-guides-75-growth-gil-luria-maybe-we-grow-25-to-50-heres-what-10x-earnings-prices-in
- `NVDA-039`：stockanalysis 英伟达预测页：2028 财年每股盈利一致预期 16.61（2026-11-24，行情网站；核对位置：wafer-model-v4/data/datapoints.csv；02 核对表 A5） https://stockanalysis.com/stocks/nvda/forecast/
- `REP-021`：v3d 报告：Rubin 载板面积系数 1.33（面积 1.49 倍，敏感性 2.24）（2026-11-24，模型重建；核对位置：wafer-model-v4/data/datapoints.csv REP-021）
- `REP-033`：v3d 报告：三家合计 2027 年 HBM 供给 352 亿 Gb（2026-11-24，假设；核对位置：wafer-model-v4/data/datapoints.csv REP-033）
- `REP-042`：v3d 报告重建：不受载板限制的收入 353 亿美元（拟合 585.4 与 588.7）（2026-11-24，模型重建；核对位置：wafer-model-v4/data/datapoints.csv REP-042）
- `REP-043`：重建假设：算力占受载板限制的数据中心收入 85%（v3d 报告没有这个数）（2026-11-24，假设；核对位置：wafer-model-v4/data/datapoints.csv REP-043）
- `REP-045`：v3d 报告重建：B300 / Rubin 算力单价 50.65 / 123.75 千美元，拟合计划颗数 474 万 / 291 万（2026-11-24，模型重建；核对位置：wafer-model-v4/data/datapoints.csv REP-045）
- `V8-K1`：HBM4 价格：UBS 经 Wccftech（每颗 Rubin 4,943 美元）；TrendForce 经 Herald（2027 合约 +70%–140%）；TrendForce 首尔路演（2027 每 Gb 3.00–5.50 对 2026 的 2.05 以上）；首尔经济日报经 Silicon Analysts（每堆叠 560 → 约 1,300 美元）（2026-11-18，媒体；核对位置：01 核对表「v8 成本端核验」K1） https://biz.heraldcorp.com/article/10852833
- `V8-K10`：Epoch AI：B200 成本拆解（逻辑 900、HBM 2,900、CoWoS-L 1,100、良率损失 1,000、辅料 480 美元）（2025-12-10，研究机构；核对位置：01 核对表「v8 成本端核验」K10） https://epoch.ai/data-insights/b200-cost-breakdown
- `V8-K11`：UBS 经 Wccftech：每颗 Rubin GPU 9,247 美元（含 HBM4、封装、外围件），Vera 晶粒 704 美元；Cryptobriefing 把同组数归给高盛（2026-08-10，媒体；核对位置：01 核对表「v8 成本端核验」K11） https://wccftech.com/nvidia-vera-rubin-memory-bill-doubles-grace-blackwells-as-dram-cost-swells-2-5x/
- `V8-K13`：Newsquawk 11-17 电话会实时转述：Q4 为毛利率底部，FY28 回到 72%–73%；FY28 收入 +75%（2026-11-17，媒体；核对位置：01 核对表「v8 成本端核验」K13） https://www.newsquawk.com/headlines/nvidia-nvda-interim-ceo-kress-says-well-positioned-to-accelerate-nvidias-leadership-while-co-now-expects-fiscal-2028-revenue-to-grow-75-yy
- `V8-K2`：HBM3E 价格：Silicon Analysts 2026 年 12 层均价每 GB 12.20（11.10–13.90）；2026 续约约 +20%；2027 年无报价（2026-07-01，二手；核对位置：01 核对表「v8 成本端核验」K2） https://siliconanalysts.com/market-data/hbm-pricing
- `V8-K3`：LPDDR5X / SOCAMM：SemiAnalysis（2026 Q1 约 8 美元/GB，年底可能超过 13）；UBS 经 Wccftech（Vera 1.5 TB 19,355 美元）；TrendForce 11-25（2027 涨幅逐季收窄）（2026-11-25，研究机构；核对位置：01 核对表「v8 成本端核验」K3） https://www.trendforce.com/presscenter/news/20261125-13321.html
- `V8-K5`：台积电晶圆涨价：自由时报经 TrendForce（2027-01 起 3%–6%）；工商时报（3 纳米 2027 再涨 5%–10%）（2026-10-27，媒体；核对位置：01 核对表「v8 成本端核验」K5） https://trendforce.com/news/2026/10/27/news-tsmc-reportedly-eyes-20-cowos-price-hike-skips-equipment-price-renegotiations-amid-ai-demand-surge
- `V8-K6`：CoWoS 涨价：工商时报经 TrendForce，考虑再涨 10%–20%，未证实、无生效日（2026-10-27，媒体；核对位置：01 核对表「v8 成本端核验」K6） https://trendforce.com/news/2026/10/27/news-tsmc-reportedly-eyes-20-cowos-price-hike-skips-equipment-price-renegotiations-amid-ai-demand-surge
- `V8-K7`：ABF 载板涨价：味之素膜 +30%；证券之星转述摩根士丹利 2027 年 +25% 以上、买方预期约 50%（2026-10-14，媒体；核对位置：01 核对表「v8 成本端核验」K7） https://wap.stockstar.com/detail/IG2026101400040790
- `V8-K8`：电路板：摩根士丹利物料表经 Wccftech，GB300 每柜 35,100 美元、VR200 每柜 116,730 美元；2027 年涨幅无来源（2026-05-21，媒体；核对位置：01 核对表「v8 成本端核验」K8） https://wccftech.com/nvidia-vera-rubin-rack-hit-with-memory-price-surge-pushing-hbm4-lpddr5x-bill-to-2m-of-7-8m-total/
- `V8-K9`：交换芯片、网卡、托盘件、网络产品：每颗金额为本系列推算，2027 年涨幅为假设（2026-11-29，假设；核对位置：01 核对表「v8 成本端核验」K9）
- `V8-M1`：stockanalysis 英伟达预测页：11-27 收盘 150.49 美元，一致预期 16.61 未变（2026-11-27，行情网站；核对位置：01 核对表「v8 新增核验」M） https://stockanalysis.com/stocks/nvda/forecast/
- `V8-M3`：NVIDIA Q3 FY27 CFO 评论：稀释股数 241.86 亿对上年 244.83 亿；剩余回购授权 2,273 亿美元（2026-11-17，一手；核对位置：01 核对表「v8 新增核验」M） https://s201.q4cdn.com/141608511/files/doc_financials/2027/Q327/Q3FY27-CFO-Commentary.pdf
- `V8-P1`：Fortune 刊发彭博报道：含 Vera Rubin、Grace Blackwell 的服务器多数涨价 15% 以上，2027 年初出货生效（2026-08-22，媒体；核对位置：01 核对表「v8 新增核验」P） https://fortune.com/2026/08/22/nvidia-customers-ai-related-price-hikes-15-percent-vera-rubin-grace-blackwell-chips/
- `V8-P3`：NVIDIA Q3 FY27 CFO 评论：第四季度毛利率指引 71.0%–72.0%（2026-11-17，一手；核对位置：01 核对表「v8 新增核验」P） https://s201.q4cdn.com/141608511/files/doc_financials/2027/Q327/Q3FY27-CFO-Commentary.pdf
- `V8-P5`：TrendForce 新闻稿：Vera Rubin 系统均价约为 GB300 两倍；2027 年 NVL72 产值 +214%，出货 +50% 以上（2026-08-28，研究机构；核对位置：01 核对表「v8 新增核验」P） https://www.trendforce.com/presscenter/news/20260828-13204.html
- `V8-S1`：TrendForce News 转述商业时报、高盛：2027 年 CoWoS 月产 20 万片；高盛 273 万片/年（2026-10-27，媒体；核对位置：01 核对表「v8 新增核验」S） https://trendforce.com/news/2026/10/27/news-tsmc-reportedly-eyes-20-cowos-price-hike-skips-equipment-price-renegotiations-amid-ai-demand-surge
