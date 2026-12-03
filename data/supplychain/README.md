# 供应链输入数据（入库）

这里是手工核验过的行业供需、价格和成本输入，供 `stockanalysis supplychain` 使用。
和 `data/raw/`、`data/processed/`（SEC 下载缓存，不入库）不同，这些文件要入库，因为它们是结论的出处。

方法说明见 `docs/research/supply-chain-to-earnings.md`。

## 文件

| 文件 | 内容 |
|---|---|
| `sources.toml` | 来源登记表：来源 id → 出处、日期、链接、来源层级、原核对位置 |
| `nvda.toml` | 英伟达 2028 财年：需求、供给、分产品价格、成本、利润；`[capacity]` 是联动模板用的公开产能 |
| `memory.toml` | 美光、闪迪 2027 年季度路径，以及共用的 DRAM/NAND 价格路径和行业 HBM |
| `amd.toml` | AMD 占位：定价输入没有核验，引擎拒绝演算 |
| `nvda_supply_model.toml` | 英伟达 2027 年第一性原理供给模型的变量（低 / 中 / 高） |
| `allocation_*.csv` | CoWoS、HBM、载板、出货颗数按买家的历年分配（原始记录，每行带分析师、媒体、链接、日期） |
| `allocation_shares.csv`、`backtest_history.csv` | 供给模型页面用的份额表和回测表 |

### 逐层核对（`stockanalysis reconcile`）

| 文件 | 内容 |
|---|---|
| `chip_content.csv` | 每颗芯片的 HBM 容量、每片 CoWoS 封装位置数和封装良率（Epoch）、载板面积 |
| `chip_mix.csv` | 每个买家每年的芯片结构（权重）：历史用 Epoch 出货，未来用机构拆分或公司计划 |
| `units_by_family.csv` | 出货颗数：Epoch 历史（含 2026 年部分年份）和各机构对 2026、2027 年的预测 |
| `epoch_components.csv` | Epoch 按消耗季度记的 CoWoS 片数和 HBM 金额；`hbm_gb_m` = HBM 金额 ÷ Epoch 自己的单价（HBM2E 12.5、HBM3/3E 15 美元/GB），是推算 |
| `topdown.csv` | 自上而下的数：全行业 HBM 位元 × 买家份额（十亿 Gb）、按买家的 CoWoS 片数（千片）；`accel_share` 是用在加速器上的比例 |
| `reconcile_evidence.csv` | 解释差额用的旁证：英伟达库存（XBRL）、减值、中国囤货、载板厂份额、ABF 膜面积和机构说的 AI 占比 |
| `film_assumptions.csv` | ABF 膜面积换算载板面积的三个系数（增层数、板面利用率、良率）的低 / 中 / 高，都是估计 |

这些 CSV 不走 `sources.toml` 的核验状态，每行自带来源和链接；只在搜索摘要里看到的数在 note 里写明。

## 每条输入的字段

```toml
key = { value = 0.70, unit = "ratio", status = "verified", basis = "媒体", src = ["V8-K1"], as_of = "2026-08-26", note = "..." }
```

| 字段 | 含义 |
|---|---|
| `value` | 数值；文字事实用字符串；占位用 `nan` |
| `unit` | 单位，例如 `USD_bn`（十亿美元）、`USD_k`（千美元，每颗）、`ratio` |
| `status` | `verified`、`derived`、`unverified` 三选一，见下 |
| `basis` | 来源层级，沿用原核对表的写法 |
| `src` | 来源 id 列表，必须能在 `sources.toml` 里找到 |
| `as_of` | 数字对应的日期（发布日或数据日） |
| `formula` | `derived` 必填：算式或模型出处 |
| `note` | `unverified` 必填：为什么没核验、怎么用 |

## 核验状态

| status | 允许的 basis | 含义 |
|---|---|---|
| `verified` | 一手、媒体、研究机构、二手、行情网站、已核实事实 | 原核对表给出了具名来源，并且没有标「未核实」 |
| `derived` | 推算、模型输出、模型重建 | 由其他输入按 `formula` 算出，或来自 wafer-model v4.1 的输出 / 反推重建值 |
| `unverified` | 摘要、假设、未核实 | 只有搜索摘要、是假设、来源冲突，或是占位 |

`derived` 不等于可靠：它只说明算式可以复核，输入可能是假设。报告会单独列出演算用到的 `unverified` 输入。

规则由 `stockanalysis.supplychain.inputs.validate` 检查，测试 `tests/test_supplychain.py` 会跑这个检查。
