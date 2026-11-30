"""Folder scanner (Features 1 and 20).

Walks a user-supplied data folder and classifies every file into a record:
    kind    : dcs_xls | parquet | equipment_xlsx | lab_xlsx | knowledge | doc | unknown
    source  : OSS1 / OSS2 / OSS3 / DCS / PARQUET / LAB / FORMULA / ...
    tag     : tag folder name for DCS trees (e.g. W01_LOG600)
    prefix  : D (daily) / S (shift) / W (weekly) / H (hourly) for DCS files

Expected raw DCS layout (as in the real unit folder):
    raw_data/<OSS#>/<TAG>/<PREFIX><YYYYMMDD...>.xls
Other known inputs are matched by name patterns (energy_data_*.parquet,
*_data.xlsx, U600-1402-01-03.xlsx, kb.json, ...).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path

DCS_TAG_RE = re.compile(r"^(?P<week>W\d{2}_)?(?P<tag>.+)$")
PREFIX_RE = re.compile(r"^(?P<prefix>[DSWH])(?P<stamp>\d{6,14})", re.I)
LAB_RE = re.compile(r"U600-(?P<jy>\d{4})-(?P<q>\d{2})-\d{2}\.xlsx?$", re.I)
FORMULA_RE = re.compile(r"U-600-FORMOLA-(?P<jy>\d{4})", re.I)
EQUIP_RE = re.compile(r"(?P<name>[A-Za-z][A-Za-z0-9 .\-]*?)_data\.xlsx?$", re.I)
ENERGY_RE = re.compile(r"energy_data.*\.parquet$", re.I)


@dataclass
class FileRecord:
    path: str
    kind: str
    source: str = ""
    tag: str = ""
    prefix: str = ""
    size_bytes: int = 0

    def to_dict(self):
        return asdict(self)


def _classify(path: Path) -> FileRecord | None:
    suffix = path.suffix.lower()
    name = path.name
    rel = path.parts

    if suffix == ".parquet":
        kind = "parquet"
        source = "PARQUET"
        if ENERGY_RE.search(name):
            kind, source = "parquet", "ENERGY_PARQUET"
        return FileRecord(str(path), kind, source, size_bytes=path.stat().st_size)

    if suffix in (".xls", ".xlsx", ".xlsm"):
        if "DCS" in rel or any(p.startswith("OSS") for p in rel):
            parent = path.parent.name
            m = DCS_TAG_RE.match(parent)
            tag = m.group("tag") if m else parent
            pm = PREFIX_RE.match(path.stem)
            prefix = pm.group("prefix").upper() if pm else ""
            return FileRecord(str(path), "dcs_xls", _oss_of(rel), tag, prefix,
                              path.stat().st_size)
        if LAB_RE.search(name):
            return FileRecord(str(path), "lab_xlsx", "LAB", size_bytes=path.stat().st_size)
        if FORMULA_RE.search(name):
            return FileRecord(str(path), "formula_xlsx", "FORMULA", size_bytes=path.stat().st_size)
        if EQUIP_RE.search(name):
            equip = EQUIP_RE.match(name).group("name").strip()
            return FileRecord(str(path), "equipment_xlsx", equip,
                              tag=equip, size_bytes=path.stat().st_size)
        if "instrument" in name.lower() or "tag" in name.lower():
            return FileRecord(str(path), "tag_list_xlsx", "TAGLIST", size_bytes=path.stat().st_size)
        return FileRecord(str(path), "excel", "", size_bytes=path.stat().st_size)

    if suffix == ".json":
        return FileRecord(str(path), "knowledge", "KB", size_bytes=path.stat().st_size)
    if suffix in (".md", ".txt"):
        return FileRecord(str(path), "knowledge", "DOC", size_bytes=path.stat().st_size)
    if suffix == ".docx":
        return FileRecord(str(path), "knowledge", "DOC", size_bytes=path.stat().st_size)
    if suffix == ".pdf":
        return FileRecord(str(path), "doc_pdf", "DOC", size_bytes=path.stat().st_size)
    return FileRecord(str(path), "unknown", size_bytes=path.stat().st_size)


def _oss_of(rel) -> str:
    for p in rel:
        if p.upper().startswith("OSS"):
            return p.upper()
    return "DCS"


def scan_folder(root, progress=None) -> list[FileRecord]:
    """Scan every file under *root* and return classified records."""
    root = Path(root)
    if not root.exists():
        raise FileNotFoundError(f"data folder not found: {root}")
    records = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.name.startswith(("~$", ".")):
            continue
        rec = _classify(path)
        if rec is None:
            continue
        records.append(rec)
        if progress:
            progress(rec)
    return records


def scan_summary(records: list[FileRecord]) -> dict:
    out: dict = {}
    for rec in records:
        key = (rec.kind, rec.source)
        entry = out.setdefault(f"{rec.kind}|{rec.source}",
                               {"kind": rec.kind, "source": rec.source,
                                "n_files": 0, "bytes": 0})
        entry["n_files"] += 1
        entry["bytes"] += rec.size_bytes
    return out
