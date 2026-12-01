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
