"""Config helpers and the standard data contract.

Standard long/tidy schema used everywhere:
    timestamp : datetime64[ns]   UTC-naive process time
    tag       : string           tag name e.g. TIC-60030 / C-6001_KDIS
    value     : float64          engineering value
    quality   : int64            OPC quality code (192/197 = good)
    section   : string           unit / equipment section e.g. "U600", "C-6001"
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

STANDARD_SCHEMA = ("timestamp", "tag", "value", "quality", "section")

DEFAULT_OPC_GOOD = 192

# OPC quality codes considered "good"
GOOD_QUALITY = {192, 197, 0}
# Quality codes that indicate bad / suspicious values
BAD_QUALITY = {0 - 1} | set(range(64, 192)) | set(range(200, 256))
BAD_QUALITY.discard(0)


@dataclass
class Paths:
    root: Path = field(default_factory=lambda: Path.cwd())
    db: Path = None
    config: Path = None

    def __post_init__(self):
        if self.db is None:
            self.db = self.root / "db" / "unit600.duckdb"
        if self.config is None:
            self.config = self.root / "config"


def load_json(path) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
