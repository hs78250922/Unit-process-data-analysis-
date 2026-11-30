"""Features 6 and 10: automatic equipment identification, inputs/outputs,
equipment log-sheets and bottom-up boundary construction."""
from __future__ import annotations

import re

import pandas as pd

from .config import GOOD_QUALITY

# tag-type prefix -> equipment family (ISA-5.1 style prefixes seen in Unit 600)
FAMILY_BY_PREFIX = {
    "C": "compressor", "K": "compressor", "T": "tower/column",
    "E": "exchanger", "D": "drum/vessel", "V": "vessel",
    "CT": "cooling_tower", "P": "pump", "AE": "analyzer",
    "F": "furnace/heater", "B": "furnace/heater", "TK": "tank",
    "R": "reactor", "UT": "utility", "UTILITY": "utility",
}

_TAG_RE = re.compile(r"^\s*([A-Za-z]+)[\s\-_]?(\d+)", re.I)


def parse_tag(tag: str):
    """'C-6001' -> ('C', '6001', 'compressor') ; LAB|... -> ('LAB', ...)"""
    m = _TAG_RE.match(str(tag))
    if not m:
        head = str(tag).split("|")[0].upper()
        return head, "", FAMILY_BY_PREFIX.get(head, "other")
    prefix, number = m.group(1).upper(), m.group(2)
    family = FAMILY_BY_PREFIX.get(prefix, "other")
    return prefix, number, family


def equipment_id_from_tag(tag: str) -> str:
    """Return a stable equipment id for a tag: 'C-6001', 'LAB', 'ENERGY'..."""
    prefix, number, _ = parse_tag(tag)
    return f"{prefix}-{number}" if number else prefix


def infer_equipment_from_tag(tag: str) -> str:
    return equipment_id_from_tag(tag)


def tag_section(tag: str, rec=None) -> str:
    """Section column for the standard schema."""
    if rec is not None and getattr(rec, "source", "") in ("LAB", "FORMULA", "ENERGY_PARQUET"):
        return rec.source
    head = str(tag).split("|")[0]
    prefix, number, _ = parse_tag(tag)
    if "|" in str(tag):
        return head
    if prefix == "LAB":
        return "LAB"
    if number:
        return f"{prefix}-{number}"
    return "U600"


def build_registry(tags: list[str]) -> pd.DataFrame:
    """Feature 6: auto-identify all equipment with inputs/outputs."""
    rows = {}
    for tag in tags:
        eq = equipment_id_from_tag(tag)
        _, _, family = parse_tag(tag)
        r = rows.setdefault(eq, {"equipment": eq, "family": family,
                                 "tags": [], "n_tags": 0})
        r["tags"].append(tag)
        r["n_tags"] += 1
    df = pd.DataFrame(list(rows.values()))
    if df.empty:
        return df
    df["inputs"] = df["tags"].map(
        lambda ts: [t for t in ts if any(k in t.upper()
                                        for k in ("IN", "SUCTION", "FEED", "INLET"))])
    df["outputs"] = df["tags"].map(
        lambda ts: [t for t in ts if any(k in t.upper()
                                        for k in ("OUT", "DISCH", "PROD", "OVHD", "BTMS"))])
    df["boundary_tags"] = df.apply(
        lambda r: (r["inputs"] + r["outputs"]) or r["tags"], axis=1)
    return df.sort_values("equipment").reset_index(drop=True)


def build_log_sheet(long_df: pd.DataFrame, equipment: str,
                    freq: str = "1h") -> pd.DataFrame:
    """Feature 7: one operating log-sheet row group per period for one equipment."""
    df = long_df[long_df["tag"].map(equipment_id_from_tag) == equipment].copy()
    if df.empty:
        return pd.DataFrame()
    df["period"] = df["timestamp"].dt.floor(freq)
    bad = ~df["quality"].isin(GOOD_QUALITY)
    df.loc[bad, "value"] = None
    agg = (df.groupby(["period", "tag"])["value"]
             .agg(n="count", v_min="min", v_max="max",
                  v_mean="mean", v_std="std").reset_index())
    nbad = (df[bad].groupby(["period", "tag"]).size()
            .rename("n_bad").reset_index())
    agg = agg.merge(nbad, on=["period", "tag"], how="left").fillna({"n_bad": 0})
    agg["equipment"] = equipment
    return agg


def build_all_log_sheets(store, freq: str = "1h") -> pd.DataFrame:
    tags = store.tags()
    if not tags:
        return pd.DataFrame()
    long = store.query("SELECT timestamp, tag, value, quality, section FROM process_data")
    if long.empty:
        return pd.DataFrame()
    frames = []
    for eq in sorted({equipment_id_from_tag(t) for t in tags}):
        sheet = build_log_sheet(long, eq, freq=freq)
        if not sheet.empty:
            frames.append(sheet)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    store.con.execute("DELETE FROM log_sheets")
    store.con.executemany(
        "INSERT INTO log_sheets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(r.period, r.period, r.equipment, r.tag, int(r.n), r.v_min, r.v_max,
          r.v_mean, r.v_std, int(r.n_bad)) for r in out.itertuples()])
    return out


def unit_boundary(registry: pd.DataFrame) -> dict:
    """Feature 10: bottom-up boundary — merge equipment boundaries."""
    return {
        "equipment": registry["equipment"].tolist(),
        "boundary_tags": sorted({t for ts in registry["boundary_tags"] for t in ts}),
    }
