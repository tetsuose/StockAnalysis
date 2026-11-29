"""读取 data/supplychain/*.toml。

每条输入带来源 id、日期、出处说明和核验状态（verified / derived / unverified）。
演算模块只通过 Dataset 取值，Dataset 会记下读过哪些键，报告据此列出演算用到的未核验输入。
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "supplychain"

# 每种核验状态允许的来源层级（basis），沿用原核对表的写法
STATUS_BASES = {
    "verified": {"一手", "媒体", "研究机构", "二手", "行情网站", "已核实事实"},
    "derived": {"推算", "模型输出", "模型重建"},
    "unverified": {"摘要", "假设", "未核实"},
}
STATUS_LABEL = {"verified": "已核验", "derived": "推导", "unverified": "未核验"}
FIELDS = {"value", "unit", "status", "basis", "src", "as_of", "formula", "note"}
SOURCE_FIELDS = {"title", "date", "url", "basis", "record"}


class UnverifiedInputError(ValueError):
    """演算要求已核验的输入，但数据里是未核验或占位。"""


@dataclass(frozen=True)
class Input:
    key: str
    value: float | int | str
    unit: str
    status: str
    basis: str
    src: tuple[str, ...]
    as_of: str
    formula: str = ""
    note: str = ""

    @property
    def is_placeholder(self) -> bool:
        return isinstance(self.value, float) and math.isnan(self.value)

    @property
    def label(self) -> str:
        return STATUS_LABEL.get(self.status, self.status)


@dataclass
class Dataset:
    name: str
    meta: dict
    inputs: dict[str, Input]
    used: set[str] = field(default_factory=set)

    def __getitem__(self, key: str):
        value = self.inputs[key].value
        self.used.add(key)
        return value

    def __contains__(self, key: str) -> bool:
        return key in self.inputs

    def input(self, key: str) -> Input:
        return self.inputs[key]

    def section(self, prefix: str) -> dict[str, Input]:
        return {k: v for k, v in self.inputs.items() if k.startswith(prefix + ".")}

    def with_status(self, status: str, keys=None) -> list[Input]:
        keys = self.inputs if keys is None else keys
        return [self.inputs[k] for k in sorted(keys) if self.inputs[k].status == status]

    def counts(self, keys=None) -> dict[str, int]:
        keys = self.inputs if keys is None else keys
        out = dict.fromkeys(STATUS_BASES, 0)
        for k in keys:
            out[self.inputs[k].status] += 1
        return out

    def require(self, keys, allowed=("verified",)) -> None:
        """演算前检查：keys 里任何一条不在 allowed 状态或是占位，就拒绝。"""
        bad = [self.inputs[k] for k in keys
               if self.inputs[k].status not in allowed or self.inputs[k].is_placeholder]
        if bad:
            lines = [f"{i.key}（{i.label}：{i.note or i.formula}）" for i in bad]
            raise UnverifiedInputError(f"{self.name}：下列输入未核验，不能演算：" + "；".join(lines))

    def overrides(self, scenario: str) -> dict[str, object]:
        """data 里 [scenario.<name>.<section>] 的值，键名换成被覆盖的输入键。"""
        prefix = f"scenario.{scenario}."
        return {k[len(prefix):]: v.value for k, v in self.inputs.items() if k.startswith(prefix)}


def _leaves(tree: dict, prefix: str = ""):
    for k, v in tree.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict) and "value" in v:
            yield key, v
        elif isinstance(v, dict):
            yield from _leaves(v, key)
        else:
            raise ValueError(f"{key}：不是输入条目（应为带 value 的表）")


def load(name: str, data_dir: Path = DATA) -> Dataset:
    with open(data_dir / f"{name}.toml", "rb") as f:
        tree = tomllib.load(f)
    meta = tree.pop("meta", {})
    inputs = {}
    for key, d in _leaves(tree):
        extra = set(d) - FIELDS
        if extra:
            raise ValueError(f"{name}:{key}：未知字段 {sorted(extra)}")
        inputs[key] = Input(key=key, value=d["value"], unit=d.get("unit", ""),
                            status=d.get("status", ""), basis=d.get("basis", ""),
                            src=tuple(d.get("src", ())), as_of=d.get("as_of", ""),
                            formula=d.get("formula", ""), note=d.get("note", ""))
    return Dataset(name, meta, inputs)


def load_sources(data_dir: Path = DATA) -> dict[str, dict]:
    with open(data_dir / "sources.toml", "rb") as f:
        return tomllib.load(f)


def validate_sources(sources: dict[str, dict]) -> list[str]:
    problems = []
    for sid, s in sources.items():
        if set(s) - SOURCE_FIELDS:
            problems.append(f"来源 {sid}：未知字段 {sorted(set(s) - SOURCE_FIELDS)}")
        for f in ("title", "date", "basis", "record"):
            if not s.get(f):
                problems.append(f"来源 {sid}：缺少 {f}")
    return problems


def validate(ds: Dataset, sources: dict[str, dict]) -> list[str]:
    """数据规则（见 data/supplychain/README.md）。返回问题列表，空列表表示通过。"""
    problems = []
    for i in ds.inputs.values():
        where = f"{ds.name}:{i.key}"
        if i.status not in STATUS_BASES:
            problems.append(f"{where}：status 必须是 {list(STATUS_BASES)} 之一，现在是 {i.status!r}")
            continue
        if i.basis not in STATUS_BASES[i.status]:
            problems.append(f"{where}：{i.status} 的 basis 只能是 {sorted(STATUS_BASES[i.status])}，现在是 {i.basis!r}")
        if not i.src:
            problems.append(f"{where}：缺少来源 id")
        problems += [f"{where}：来源 {s} 不在 sources.toml" for s in i.src if s not in sources]
        if not i.as_of:
            problems.append(f"{where}：缺少日期 as_of")
        if not i.unit:
            problems.append(f"{where}：缺少单位")
        if i.status == "derived" and not i.formula:
            problems.append(f"{where}：derived 必须写 formula")
        if i.status == "unverified" and not i.note:
            problems.append(f"{where}：unverified 必须在 note 里说明原因")
        if i.is_placeholder and i.status != "unverified":
            problems.append(f"{where}：占位值（nan）只能标 unverified")
    return problems
