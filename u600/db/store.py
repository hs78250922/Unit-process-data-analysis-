"""DuckDB big-data store for Unit 600 (Feature 1).

Tables:
    process_data  -- standard long schema (timestamp, tag, value, quality, section)
    energy_data   -- energy KPI long schema per timestamp/tag/value
    log_sheets    -- per-equipment operating log-sheet rows
    knowledge     -- knowledge-core chunks (Feature 2)
    models        -- trained model registry (Feature 9/21)
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from ..config import STANDARD_SCHEMA

PROCESS_DDL = """
CREATE TABLE IF NOT EXISTS process_data (
    timestamp TIMESTAMP,
    tag VARCHAR,
    value DOUBLE,
    quality BIGINT,
    section VARCHAR
)
"""
ENERGY_DDL = """
CREATE TABLE IF NOT EXISTS energy_data (
    timestamp TIMESTAMP,
    tag VARCHAR,
    value DOUBLE,
    quality BIGINT,
    section VARCHAR
)
"""
LOGSHEET_DDL = """
CREATE TABLE IF NOT EXISTS log_sheets (
    period_start TIMESTAMP,
    period_end TIMESTAMP,
    equipment VARCHAR,
    tag VARCHAR,
    n INTEGER,
    v_min DOUBLE,
    v_max DOUBLE,
    v_mean DOUBLE,
    v_std DOUBLE,
    n_bad INTEGER
)
"""
KNOWLEDGE_DDL = """
CREATE TABLE IF NOT EXISTS knowledge (
    chunk_id VARCHAR,
    source VARCHAR,
    title VARCHAR,
    text VARCHAR
)
"""
MODELS_DDL = """
CREATE TABLE IF NOT EXISTS models (
    name VARCHAR,
    kind VARCHAR,
    target VARCHAR,
    features VARCHAR,
    metrics_json VARCHAR,
    trained_at TIMESTAMP,
    model_path VARCHAR
)
"""


class Store:
    """Thin wrapper around a DuckDB file database."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(str(self.path))
        for ddl in (PROCESS_DDL, ENERGY_DDL, LOGSHEET_DDL, KNOWLEDGE_DDL, MODELS_DDL):
            self.con.execute(ddl)

    def close(self):
        self.con.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # ---- process data -------------------------------------------------
    def insert_process(self, df: pd.DataFrame):
        df = self._coerce(df)
        self.con.execute("INSERT INTO process_data SELECT timestamp, tag, value, quality, section FROM df")

    def insert_energy(self, df: pd.DataFrame):
        df = self._coerce(df)
        self.con.execute("INSERT INTO energy_data SELECT timestamp, tag, value, quality, section FROM df")

    @staticmethod
    def _coerce(df: pd.DataFrame) -> pd.DataFrame:
        missing = [c for c in STANDARD_SCHEMA if c not in df.columns]
        if missing:
            raise ValueError(f"missing standard columns: {missing}")
        out = df.loc[:, list(STANDARD_SCHEMA)].copy()
        out["timestamp"] = pd.to_datetime(out["timestamp"])
        out["tag"] = out["tag"].astype(str)
        out["value"] = pd.to_numeric(out["value"], errors="coerce")
        out["quality"] = pd.to_numeric(out["quality"], errors="coerce").fillna(192).astype("int64")
        out["section"] = out["section"].astype(str)
        return out.dropna(subset=["value"])

    def query(self, sql: str, params=None) -> pd.DataFrame:
        return self.con.execute(sql, params or []).fetchdf()

    def tags(self) -> list[str]:
        return [r[0] for r in self.con.execute(
            "SELECT DISTINCT tag FROM process_data ORDER BY tag").fetchall()]

    def sections(self) -> list[str]:
        return [r[0] for r in self.con.execute(
            "SELECT DISTINCT section FROM process_data ORDER BY section").fetchall()]

    def wide(self, start=None, end=None, sections=None, tags=None,
             table="process_data", freq=None) -> pd.DataFrame:
        """Return data as a wide time-indexed table (one column per tag)."""
        conds, params = [], []
        if start is not None:
            conds.append("timestamp >= ?")
            params.append(pd.Timestamp(start))
        if end is not None:
            conds.append("timestamp <= ?")
            params.append(pd.Timestamp(end))
        if sections:
            conds.append("section IN (" + ",".join("?" * len(sections)) + ")")
            params.extend(sections)
        if tags:
            conds.append("tag IN (" + ",".join("?" * len(tags)) + ")")
            params.extend(tags)
        where = ("WHERE " + " AND ".join(conds)) if conds else ""
        long = self.con.execute(
            f"SELECT * FROM {table} {where} ORDER BY timestamp", params).fetchdf()
        if long.empty:
            return pd.DataFrame()
        wide = long.pivot_table(index="timestamp", columns="tag",
                                values="value", aggfunc="mean")
        if freq:
            wide = wide.resample(freq).mean()
        return wide

    def wide_all(self, start=None, end=None, freq=None) -> pd.DataFrame:
        """Wide table over both process_data and energy_data."""
        a = self.wide(start=start, end=end, freq=freq, table="process_data")
        b = self.wide(start=start, end=end, freq=freq, table="energy_data")
        if a.empty:
            return b
        if b.empty:
            return a
        return b.combine_first(a)

    def stats(self) -> dict:
        out = {}
        for table in ("process_data", "energy_data", "log_sheets", "knowledge", "models"):
            out[table] = self.con.execute(
                f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        out["db_size_mb"] = round(self.path.stat().st_size / 1e6, 2) if self.path.exists() else 0
        return out
