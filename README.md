# StockAnalysis

用经过实证检验的方法分析公司基本面。当前阶段只分析公司经营与财务，不涉及股价。

## 原则

- 只采用有同行评审论文支撑、并经过独立复制的方法。
- 每个数字都能追溯到 SEC 10-K 里的具体 XBRL 标签。
- 结论注明适用范围和数据限制。

## 文档

- [公司基本面分析框架（不涉及股价）](docs/research/fundamental-analysis-framework.md)：当前使用的框架与文献依据
- [实验结果：过去的财报和行业供需能否预测下一年净利润](docs/research/earnings-predictability-results.md)
- [股票收益预测方法文献综述](docs/research/empirical-fundamental-methods.md)：涉及股价的方法，后续阶段参考

## 使用

```bash
uv sync
uv run stockanalysis report AAPL KO WMT   # 单公司报告 → reports/<TICKER>.md
uv run pytest
```

全市场基准（可选，需要约 1.5 GB 磁盘）：

```bash
UA="StockAnalysis research contact@example.com"
curl -A "$UA" -o data/raw/sec/bulk/companyfacts.zip https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip
curl -A "$UA" -o data/raw/sec/bulk/submissions.zip https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip
uv run stockanalysis panel    # 构建面板，提取行业代码后删除 submissions.zip
uv run stockanalysis market   # → reports/market_benchmark.md
uv run stockanalysis forecast # 净利润样本外预测检验 → reports/earnings_forecast.md
```

有了面板之后，单公司报告会自动加上"和全市场、同行业比较"一节。

数据来自 SEC EDGAR 免费接口，缓存在 `data/`（不入库）。
可以用环境变量 `SEC_USER_AGENT` 设置请求头里的联系方式。

## 代码结构

| 文件 | 作用 |
|---|---|
| `src/stockanalysis/data/sec.py` | 下载 SEC 数据并缓存 |
| `src/stockanalysis/statements.py` | XBRL → 标准化年度三张表，记录每个科目的标签来源 |
| `src/stockanalysis/reformulate.py` | Penman 报表重构：经营与融资分开，ROCE 拆分 |
| `src/stockanalysis/metrics.py` | 分层指标：需求、议价能力、经营效率、杠杆、盈利质量 |
| `src/stockanalysis/stability.py` | 时间维度：稳定性、持续性、样本外可预测性 |
| `src/stockanalysis/universe.py` | 用 SEC 批量包构建全市场面板（含已退市公司） |
| `src/stockanalysis/benchmark.py` | 横截面分布、行业分位、时间维度文献规律复验 |
| `src/stockanalysis/forecast.py` | 下一年净利润的样本外预测检验（逐年滚动，不用未来数据） |
| `src/stockanalysis/report.py` | 生成 Markdown 报告 |

## 免责声明

本项目是研究用途，不构成投资建议。
