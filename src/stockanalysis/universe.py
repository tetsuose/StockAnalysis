"""全市场面板：用 SEC 批量包里的全部公司，跑和单公司完全相同的流程。

输入（SEC 免费批量包，每晚更新）：
- companyfacts.zip：每家公司一个 XBRL JSON
- submissions.zip：每家公司的基本信息，这里只取 SIC 行业代码

输出：data/processed/panel.parquet，一行是一家公司的一个财年。
包含已退市公司，所以没有幸存者偏差。
"""

from __future__ import annotations

import json
import re
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from .metrics import compute_metrics
from .statements import US_BASIS, build_statements

ROOT = Path(__file__).resolve().parents[2]
BULK = ROOT / "data" / "raw" / "sec" / "bulk"
PROCESSED = ROOT / "data" / "processed"
PANEL = PROCESSED / "panel.parquet"
COMPANIES = PROCESSED / "companies.parquet"

_MAIN_FILE = re.compile(r"^CIK(\d{10})\.json$")

# SIC 大类（美国劳工部 SIC Division）
SIC_DIVISIONS = [
    (100, 999, "A 农林牧渔"), (1000, 1499, "B 采矿"), (1500, 1799, "C 建筑"),
    (2000, 3999, "D 制造业"), (4000, 4999, "E 运输、通信、公用事业"), (5000, 5199, "F 批发"),
    (5200, 5999, "G 零售"), (6000, 6799, "H 金融、保险、地产"), (7000, 8999, "I 服务业"),
    (9100, 9999, "J 公共管理/其他"),
]


def sic_division(sic: float | int | None) -> str | None:
    if sic is None or pd.isna(sic):
        return None
    for lo, hi, name in SIC_DIVISIONS:
        if lo <= int(sic) <= hi:
            return name
    return None


def extract_companies(submissions_zip: Path = BULK / "submissions.zip") -> pd.DataFrame:
    """从 submissions.zip 取每家公司的名称、SIC、ticker。只读主文件。"""
    rows = []
    with zipfile.ZipFile(submissions_zip) as z:
        for name in z.namelist():
            mt = _MAIN_FILE.match(name)
            if not mt:
                continue
            d = json.loads(z.read(name))
            sic = d.get("sic")
            rows.append({
                "cik": int(mt.group(1)),
                "name": d.get("name"),
                "sic": int(sic) if sic and str(sic).isdigit() else None,
                "sic_description": d.get("sicDescription"),
                "tickers": ",".join(d.get("tickers") or []),
                "exchanges": ",".join(e or "" for e in (d.get("exchanges") or [])),
            })
    df = pd.DataFrame(rows)
    df["sic"] = df["sic"].astype("Int64")
    return df


def _process_chunk(args: tuple[str, list[str]]) -> pd.DataFrame | None:
    zip_path, names = args
    frames = []
    with zipfile.ZipFile(zip_path) as z:
        for name in names:
            try:
                facts = json.loads(z.read(name))
                if "us-gaap" not in facts.get("facts", {}):
                    continue
                st = build_statements(facts, US_BASIS)  # 面板只收美元 10-K，和单位一致
                t = st.table
                if t.empty or t["revenue"].notna().sum() == 0:
                    continue
                m = compute_metrics(t).drop(columns=["revenue"])
                df = t.join(m)
                df["cik"] = int(_MAIN_FILE.match(name).group(1))
                df["fiscal_year_end"] = pd.to_datetime(
                    [st.fiscal_year_end.get(int(y)) for y in df.index])
                frames.append(df.reset_index())
            except Exception:  # 个别公司数据格式异常，跳过，不影响整体
                continue
    return pd.concat(frames, ignore_index=True) if frames else None


def build_panel(facts_zip: Path = BULK / "companyfacts.zip", workers: int = 6,
                chunk: int = 200) -> pd.DataFrame:
    with zipfile.ZipFile(facts_zip) as z:
        names = [n for n in z.namelist() if _MAIN_FILE.match(n)]
    jobs = [(str(facts_zip), names[i:i + chunk]) for i in range(0, len(names), chunk)]
    parts = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for i, part in enumerate(ex.map(_process_chunk, jobs), 1):
            if part is not None:
                parts.append(part)
            if i % 10 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} 批完成", flush=True)
    panel = pd.concat(parts, ignore_index=True)
    return panel


def build_all(workers: int = 6, delete_submissions_zip: bool = True) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    sub_zip = BULK / "submissions.zip"
    if sub_zip.exists():
        print("提取公司行业信息 …", flush=True)
        extract_companies(sub_zip).to_parquet(COMPANIES, index=False)
        if delete_submissions_zip:
            sub_zip.unlink()  # 只需要 SIC，节省 1.5 GB 磁盘
    if not COMPANIES.exists():
        raise FileNotFoundError(f"缺少 {COMPANIES}，请先下载 submissions.zip")
    print("构建全市场面板 …", flush=True)
    panel = build_panel(workers=workers)
    companies = pd.read_parquet(COMPANIES)
    panel = panel.merge(companies[["cik", "name", "sic", "tickers"]], on="cik", how="left")
    panel.to_parquet(PANEL, index=False)
    print(f"完成：{panel['cik'].nunique()} 家公司，{len(panel)} 个公司-年 → {PANEL}")


def load_panel() -> pd.DataFrame:
    return pd.read_parquet(PANEL)
