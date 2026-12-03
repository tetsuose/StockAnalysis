# StockAnalysis

用经过实证检验的方法分析公司基本面。当前阶段只分析公司经营与财务，不涉及股价。

## 原则

- 只采用有同行评审论文支撑、并经过独立复制的方法。
- 每个数字都能追溯到 SEC 10-K 里的具体 XBRL 标签。
- 结论注明适用范围和数据限制。

## 文档

- [公司基本面分析框架（不涉及股价）](docs/research/fundamental-analysis-framework.md)：当前使用的框架与文献依据
- [实验结果：过去的财报和行业供需能否预测下一年净利润](docs/research/earnings-predictability-results.md)
- [半导体产业链研究：以英伟达为例](docs/research/semiconductor-chain.md)：只用 SEC 数据看过去——上下游经济性、周期与牛鞭效应、存货信号复验、英伟达的客户和供应承诺，以及和供应链情景的核对
- [行业供需与供应链约束 → 利润](docs/research/supply-chain-to-earnings.md)：看下一年——第 1 层的后续阶段，供给约束下的利润情景，目前覆盖 NVDA、MU、SNDK；数据来源、核验状态和方法边界
- [英伟达 2026、2027 年的盈利和股价：公司、市场和本仓库的判断（2026-12-01）](docs/research/nvda-fy2027-fy2028-outlook.md)：把两份研究、公司指引的历史准确度和股价放在一起；不构成投资建议
- [股票收益预测方法文献综述](docs/research/empirical-fundamental-methods.md)：涉及股价的方法，后续阶段参考

## 使用

```bash
uv sync
uv run stockanalysis report AAPL KO WMT   # 单公司报告 → reports/<TICKER>.md（外国公司 20-F 也可以，如 TSM）
uv run stockanalysis chain NVDA           # 半导体产业链 + 重点公司 → reports/semiconductor_chain.md
uv run pytest
```

全市场基准（可选，需要约 1.5 GB 磁盘）：

```bash
UA="StockAnalysis research contact@example.com"
curl -A "$UA" -o data/raw/sec/bulk/companyfacts.zip https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip
curl -A "$UA" -o data/raw/sec/bulk/submissions.zip https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip
uv run stockanalysis panel    # 构建面板（最晚口径 + 首次披露口径，含年报提交日期），提取行业代码后删除 submissions.zip
uv run stockanalysis market   # → reports/market_benchmark.md
uv run stockanalysis forecast # 净利润样本外预测检验 → reports/earnings_forecast.md
```

有了面板之后，单公司报告会自动加上"和全市场、同行业比较"一节，产业链报告会加上存货信号的全市场复验。

行业供需与供应链约束下的经营与盈利情景（不需要下载，输入在 `data/supplychain/`）：

```bash
uv run stockanalysis supplychain NVDA MU SNDK   # → reports/supplychain/<TICKER>.md，不涉及股价
uv run stockanalysis template --demand-growth 0.5   # 英伟达联动模板：改需求或产能，看颗数、收入、利润 → reports/supplychain/NVDA_template.md
uv run stockanalysis supply-model                   # 英伟达 2027 年供给的第一性原理模型（区间抽样）→ reports/supplychain/NVDA_supply_model.md
uv run stockanalysis implied-price              # 可选派生：倍数不变时的隐含股价 → reports/supplychain/implied_price.md
```

这是情景演算，不是预测，没有经过样本外检验；每条输入标明来源 id 和核验状态（已核验 / 推导 / 未核验）。
AMD 的定价输入没有核验，命令会拒绝生成 AMD 报告。有供应链数据的公司，单公司 SEC 报告会多一小节指针，其他公司的报告不变。

SEC 数据来自 EDGAR 免费接口（产业链报告另用 FRED 的美联储汇率），缓存在 `data/raw/`、`data/processed/`（不入库）。`data/supplychain/` 是手工核验的供应链输入，入库。
可以用环境变量 `SEC_USER_AGENT` 设置请求头里的联系方式。

## 代码结构

| 文件 | 作用 |
|---|---|
| `src/stockanalysis/data/sec.py` | 下载 SEC 数据并缓存 |
| `src/stockanalysis/data/xbrl.py` | 单份年报的 XBRL 实例文档：分部、产品、地区、大客户等带维度的明细；补 companyfacts 缺的年报 |
| `src/stockanalysis/data/fx.py` | 美联储日度汇率（FRED），外国公司金额换算成美元 |
| `src/stockanalysis/statements.py` | XBRL → 标准化年度三张表，记录每个科目的标签来源；支持 20-F（US GAAP / IFRS） |
| `src/stockanalysis/quarterly.py` | 10-Q/10-K → 单季数据（累计数相减拼出单季） |
| `src/stockanalysis/reformulate.py` | Penman 报表重构：经营与融资分开，ROCE 拆分 |
| `src/stockanalysis/metrics.py` | 分层指标：需求、议价能力、经营效率、杠杆、盈利质量 |
| `src/stockanalysis/stability.py` | 时间维度：稳定性、持续性、样本外可预测性 |
| `src/stockanalysis/universe.py` | 用 SEC 批量包构建全市场面板（含已退市公司） |
| `src/stockanalysis/benchmark.py` | 横截面分布、行业分位、时间维度文献规律复验 |
| `src/stockanalysis/forecast.py` | 下一年净利润的样本外预测检验（逐年滚动；训练数据和同行指标按每家公司年报的实际提交日期截断） |
| `src/stockanalysis/chain.py` | 半导体产业链（只用 SEC 数据）：环节定义、经济性、牛鞭效应、领先滞后、存货信号、重点公司明细、最新业绩 8-K |
| `src/stockanalysis/crosscheck.py` | 两条路径互相核对：供应链情景里来自公司 SEC 文件的输入，和 8-K 原文逐条比较 |
| `src/stockanalysis/report.py` | 生成 Markdown 报告 |
| `src/stockanalysis/chain_report.py` | 生成产业链报告 |
| `src/stockanalysis/supplychain/` | 行业供需 → 供给约束 → 分产品价格 → 成本 → 每股盈利的情景演算（英伟达移植自 v8 情景脚本，美光、闪迪移植自 wafer-model-v4 存储层）；`linked.py` 是英伟达联动模板（需求、供给、分配算出颗数）；`implied.py` 单独算不变倍数下的隐含股价 |
| `data/supplychain/` | 供应链输入：数值、来源 id、日期、核验状态；`sources.toml` 是来源登记表 |

## 免责声明

本项目是研究用途，不构成投资建议。
