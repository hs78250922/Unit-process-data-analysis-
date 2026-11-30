"""Ingest pipeline: scan -> read -> standardize -> store (Features 1, 2, 3, 20)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from ..db.store import Store
from .readers import read_file_auto
from .scanner import scan_folder, scan_summary
from ..equipment import tag_section


def _load_rows(result, rec, store: Store, stats: dict, log):
    if not rec.source:
        rec.source = "U600"
    mapped = result["tag"].map(lambda t: tag_section(t, rec))
    if "section" in result.columns:
        existing = result["section"].astype("string").str.strip()
        result["section"] = existing.where(
            existing.notna() & existing.ne(""), mapped)
    else:
        result["section"] = mapped
    target = "energy_data" if rec.source == "ENERGY_PARQUET" else "process_data"
    if target == "energy_data":
        store.insert_energy(result)
    else:
        store.insert_process(result)
    stats["rows"] += len(result)
    log(f"  + {Path(rec.path).name}: {len(result):,} rows -> {target}")


def _load_chunks(result, rec, store: Store, stats: dict, log):
    source = Path(rec.path).name
    for i, ch in enumerate(result):
        ch.setdefault("chunk_id", f"{Path(rec.path).stem}#{i}")
    store.con.execute("DELETE FROM knowledge WHERE source = ?", [source])
    store.con.executemany(
        "INSERT INTO knowledge VALUES (?, ?, ?, ?)",
        [(c.get("chunk_id"), c.get("source", ""), c.get("title", ""),
          c.get("text", "")) for c in result])
    stats["chunks"] += len(result)
    log(f"  + {Path(rec.path).name}: {len(result)} knowledge chunks")


def ingest_records(records, store: Store, log=print) -> dict:
    stats = {"files_seen": len(records), "rows": 0, "chunks": 0, "errors": []}
    for rec in records:
        try:
            result = read_file_auto(rec)
        except Exception as exc:
            stats["errors"].append(f"{rec.path}: {exc}")
            log(f"  ! {Path(rec.path).name}: {exc}")
            continue
        try:
            if isinstance(result, pd.DataFrame) and not result.empty:
                _load_rows(result, rec, store, stats, log)
            elif isinstance(result, list) and result:
                _load_chunks(result, rec, store, stats, log)
        except Exception as exc:
            stats["errors"].append(f"{rec.path}: {exc}")
            log(f"  ! {Path(rec.path).name}: skipped ({exc})")
            continue
    return stats


def ingest_folder(root, store: Store, log=print) -> dict:
    """Scan a data folder and load every recognisable file into the store."""
    t0 = time.time()
    stats = {"files_seen": 0, "rows": 0, "chunks": 0, "errors": []}
    try:
        records = scan_folder(root)
    except Exception as exc:
        stats["errors"].append(f"scan {root}: {exc}")
        log(f"  ! scanning failed: {exc}")
        stats["seconds"] = round(time.time() - t0, 1)
        return stats
    stats = ingest_records(records, store, log=log)
    stats["summary"] = scan_summary(records)
    stats["seconds"] = round(time.time() - t0, 1)
    return stats


def refresh_folder(root, store: Store, state_path=None, log=print) -> dict:
    """Feature 20: auto-update — ingest only files newer than the last run."""
    root = Path(root)
    state_path = Path(state_path or root / ".u600_ingest_state.json")
    last = 0.0
    if state_path.exists():
        try:
            last = json.loads(state_path.read_text()).get("last_mtime", 0)
        except (json.JSONDecodeError, OSError):
            last = 0.0
    records = [r for r in scan_folder(root)
               if Path(r.path).stat().st_mtime > last]
    if not records:
        log("no new files since last refresh")
        return {"files_seen": 0, "rows": 0, "chunks": 0}
    stats = ingest_records(records, store, log=log)
    state_path.write_text(json.dumps({"last_mtime": time.time()}))
    return stats
