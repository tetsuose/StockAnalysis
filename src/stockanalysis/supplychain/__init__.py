"""行业供需与供应链约束下的经营与盈利情景（框架第 1 层的后续阶段）。

链条：需求 → 供给（各环节产能，载板最紧，其次 HBM / CoWoS）→ 分产品价格与结构
     → 投入成本上涨 → 销售 − 成本 = 利润 → 每股盈利。
不变倍数下的隐含股价是可选的派生输出，只在 implied.py 里算，不进经营报告。

模块：
- inputs.py   读取 data/supplychain/*.toml，检查来源 id 和核验状态
- nvidia.py   英伟达 2028 财年情景（移植 v8 情景脚本）
- memory.py   美光、闪迪 2027 年季度路径（移植 wafer-model-v4 存储层）
- amd.py      AMD 占位：定价输入未核验，拒绝演算
- implied.py  不变倍数下的隐含股价（派生输出）
- render.py   Markdown 报告

方法和边界见 docs/research/supply-chain-to-earnings.md。
"""

# 有供应链数据的股票 → 数据文件名（data/supplychain/<name>.toml）
DATASETS = {"NVDA": "nvda", "MU": "memory", "SNDK": "memory", "AMD": "amd"}
REPORTABLE = ("NVDA", "MU", "SNDK")
