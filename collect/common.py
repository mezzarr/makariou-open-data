"""Shared helpers: HTTP session, time zone, paths, safe CSV upserts."""
from __future__ import annotations

import gzip
import io
import json
import math
import os
import time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = ROOT / "raw"          # local only, git-ignored (bulky live captures)
CONFIG = ROOT / "config"
TZ = ZoneInfo("Asia/Nicosia")
UA = "makariou-open-data/0.1 (civic open-data project; polite polling)"

# Centre of the corridor (Makariou at the Lykavitou / Digeni Akrita junction)
CENTRE = (35.16456, 33.36394)


def session() -> requests.Session:
    s = requests.Session()
    retry = Retry(total=5, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET", "POST"))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers["User-Agent"] = UA
    return s


def km(lat1, lon1, lat2=CENTRE[0], lon2=CENTRE[1]) -> float:
    dy = (lat1 - lat2) * 111.32
    dx = (lon1 - lon2) * 111.32 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(dx, dy)


def load_json(name: str):
    return json.loads((CONFIG / name).read_text(encoding="utf-8"))


def read_csv_any(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def write_csv_any(df: pd.DataFrame, path: Path) -> None:
    """Atomic write; .csv.gz is written with a fixed mtime so unchanged data gives identical bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = df.to_csv(index=False, lineterminator="\n")
    if path.suffix == ".gz":
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
            gz.write(text.encode("utf-8"))
        tmp.write_bytes(buf.getvalue())
    else:
        tmp.write_text(text, encoding="utf-8", newline="\n")
    for attempt in range(20):           # Windows refuses to replace a file another process has open
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.5 * (attempt + 1))
    os.replace(tmp, path)


def upsert(path: Path, new: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Merge new rows into an existing CSV (new rows win on key clashes)."""
    new = new.astype(str)
    old = read_csv_any(path)
    df = new if old is None else pd.concat([old, new], ignore_index=True)
    df = df.drop_duplicates(subset=keys, keep="last").sort_values(keys).reset_index(drop=True)
    write_csv_any(df, path)
    return df


def polite_sleep(seconds: float = 0.3) -> None:
    time.sleep(seconds)
