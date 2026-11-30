"""Format-specific readers converting every known input to the standard
long schema (timestamp, tag, value, quality, section) — Feature 3.

Handled formats (discovered in the Unit 600 data folder):
  1. Raw DCS exports  raw_data/<OSS#>/<TAG>/<D|S|W|H><stamp>.xls
     (.xls may be real BIFF, HTML-table or XML export; sniffed automatically)
  2. Energy parquet   energy_data_YYYY-YYYY.parquet  (already long schema)
  3. Equipment XLSX   C-6001_data.xlsx, UTILITY U-600_data.xlsx ... (wide,
     Jalali or Gregorian time column, one column per tag)
  4. LAB XLSX         U600-1402-01-03.xlsx with Jalali dates
  5. FORMULA XLSX     U-600-FORMOLA-1401.xlsx
  6. Knowledge files  kb.json / deepseek_json_*.json / .md / .docx / .pdf
"""
from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path

import pandas as pd

from ..config import DEFAULT_OPC_GOOD
from ..jalali import parse_jalali

TIME_COL_HINTS = ("time", "date", "زمان", "تاریخ", "stamp", "period", "sample")


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _sniff_excel_bytes(raw: bytes) -> str:
    head = raw[:512].lstrip().lower()
    if head.startswith(b"<html") or head.startswith(b"<!doctype") or b"<table" in head:
        return "html"
    if head.startswith(b"<?xml") or head.startswith(b"<workbook"):
        return "xml"
    return "biff"


def _read_any_excel(path: Path) -> pd.DataFrame:
    """Read .xls/.xlsx regardless of whether the file is BIFF, HTML or XML."""
    raw = Path(path).read_bytes()
    flavour = _sniff_excel_bytes(raw)
    if flavour == "html":
        tables = pd.read_html(BytesIO(raw))
        return tables[0] if tables else pd.DataFrame()
    if flavour == "xml":
        return pd.read_excel(BytesIO(raw), engine="openpyxl") if path.suffix.lower() == ".xlsx" \
            else pd.read_html(BytesIO(raw))[0]
    engine = "xlrd" if path.suffix.lower() == ".xls" else "openpyxl"
    return pd.read_excel(BytesIO(raw), engine=engine, sheet_name=0)


def _find_time_column(df: pd.DataFrame) -> str | None:
    for col in df.columns:
        lc = str(col).strip().lower()
        if any(h in lc for h in TIME_COL_HINTS):
            return col
    return None


def _coerce_time_series(series: pd.Series) -> pd.Series:
    """Coerce a column of mixed Gregorian/Jalali/Excel dates to datetimes.

    Guard: pandas happily parses '1403/01/15' as year 1403, so results with
    implausible years (< 1900) fall back to Jalali parsing.
    """
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    parsed = pd.to_datetime(series, errors="coerce")
    ok = parsed.notna() & (parsed.dt.year >= 1900)
    if ok.mean() > 0.8:
        return parsed.where(ok)
    out = series.map(parse_jalali)
    out = pd.Series(out, index=series.index, dtype="object")
    still = out.isna() & series.notna()
    if still.any():
        fallback = pd.to_datetime(series[still], errors="coerce")
        fallback = fallback.where(fallback.dt.year >= 1900)
        out.loc[still] = fallback
    return pd.to_datetime(out, errors="coerce")
    out = series.map(parse_jalali)
    out = pd.Series(out, index=series.index, dtype="object")
    still = out.isna() & series.notna()
    if still.any():
        fallback = pd.to_datetime(series[still], errors="coerce")
        out.loc[still] = fallback
    return pd.to_datetime(out, errors="coerce")


def _numeric_columns(df: pd.DataFrame) -> list[str]:
    cols = []
    for col in df.columns:
        if col in ("timestamp", "tag", "quality", "section"):
            continue
        conv = pd.to_numeric(df[col].astype(str).str.replace(",", "")
                             .str.replace("٫", "."), errors="coerce")
        if conv.notna().mean() > 0.5:
            cols.append(col)
    return cols


def _persian_digits_to_ascii(s: pd.Series) -> pd.Series:
    return s.astype(str).str.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
                                                     "01234567890123456789"))


def _clean_tag(name: str) -> str:
    tag = re.sub(r"\s+", "_", str(name).strip())
    tag = re.sub(r"[^\w.\-/]", "", tag)
    return tag or "TAG"


# --------------------------------------------------------------------------
# 1. raw DCS files
# --------------------------------------------------------------------------
def read_dcs_file(path, tag: str = "", source: str = "") -> pd.DataFrame:
    """Read one raw DCS export file into the standard long schema.

    Supports:
      * long  layout: a time column + a value column (+ optional quality)
      * wide  layout: a time column + one numeric column per tag
      * HTML/XML exports of either layout
    """
    path = Path(path)
    df = _read_any_excel(path)
    if df.empty:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])

    df.columns = [str(c).strip() for c in df.columns]
    tcol = _find_time_column(df)
    if tcol is None:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])

    ts = _coerce_time_series(df[tcol])
    qcol = next((c for c in df.columns if str(c).strip().lower().startswith("qual")), None)

    numeric = [c for c in _numeric_columns(df) if c != tcol and c != qcol]
    frames = []
    for col in numeric:
        values = pd.to_numeric(df[col].astype(str).str.replace(",", "")
                               .str.replace("٫", "."), errors="coerce")
        tag_name = _clean_tag(tag) if (tag and len(numeric) == 1) else _clean_tag(col)
        frames.append(pd.DataFrame({
            "timestamp": ts,
            "tag": tag_name,
            "value": values,
            "quality": pd.to_numeric(df[qcol], errors="coerce") if qcol else DEFAULT_OPC_GOOD,
            "section": source or "U600",
        }).dropna(subset=["value", "timestamp"]))
    if not frames:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])
    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------------------------------
# 2. energy / already-long parquet
# --------------------------------------------------------------------------
def read_parquet_file(path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    cols = {c.lower().strip(): c for c in df.columns}
    ts = cols.get("timestamp") or cols.get("time") or cols.get("date")
    tag = cols.get("tag") or cols.get("tagname") or cols.get("variable")
    val = cols.get("value") or cols.get("val") or cols.get("measurement")
    if ts is None or tag is None or val is None:
        raise ValueError(f"parquet {path} is not in long format "
                         f"(need timestamp/tag/value): columns={list(df.columns)}")
    out = pd.DataFrame({
        "timestamp": pd.to_datetime(df[ts]),
        "tag": df[tag].astype(str),
        "value": pd.to_numeric(df[val], errors="coerce"),
        "quality": pd.to_numeric(df[cols.get("quality", "quality")], errors="coerce")
        if "quality" in cols else DEFAULT_OPC_GOOD,
        "section": df[cols["section"]].astype(str) if "section" in cols else "ENERGY",
    })
    return out.dropna(subset=["value", "timestamp"])


# --------------------------------------------------------------------------
# 3. per-equipment / utility XLSX (wide, maybe Jalali dates)
# --------------------------------------------------------------------------
def read_equipment_xlsx(path, equipment: str = "") -> pd.DataFrame:
    path = Path(path)
    equip = equipment or _clean_tag(path.stem.replace("_data", ""))
    df = _read_any_excel(path)
    if df.empty:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])
    df.columns = [str(c).strip() for c in df.columns]
    tcol = _find_time_column(df)
    if tcol is None:
        # fall back: first column that parses as datetime
        for col in df.columns:
            if _coerce_time_series(df[col]).notna().mean() > 0.8:
                tcol = col
                break
    if tcol is None:
        raise ValueError(f"no time column found in {path.name}")

    ts = _coerce_time_series(df[tcol])
    frames = []
    for col in _numeric_columns(df):
        if col == tcol:
            continue
        values = pd.to_numeric(df[col].astype(str).str.replace(",", "")
                               .str.replace("٫", "."), errors="coerce")
        frames.append(pd.DataFrame({
            "timestamp": ts,
            "tag": f"{equip}|{_clean_tag(col)}",
            "value": values,
            "quality": DEFAULT_OPC_GOOD,
            "section": equip,
        }))
    if not frames:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])
    return pd.concat(frames, ignore_index=True).dropna(subset=["value", "timestamp"])


# --------------------------------------------------------------------------
# 4. LAB quarterly files with Jalali dates
# --------------------------------------------------------------------------
def read_lab_xlsx(path, jy: int = 0) -> pd.DataFrame:
    path = Path(path)
    df = _read_any_excel(path)
    if df.empty:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])
    df.columns = [str(c).strip() for c in df.columns]
    df = df.map(lambda v: str(v).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
                if isinstance(v, str) else v)
    tcol = _find_time_column(df)
    if tcol is None:
        raise ValueError(f"no Jalali/Gregorian date column found in {path.name}")
    ts = _coerce_time_series(df[tcol])
    frames = []
    for col in _numeric_columns(df):
        if col == tcol:
            continue
        values = pd.to_numeric(df[col].astype(str).str.replace(",", ""), errors="coerce")
        frames.append(pd.DataFrame({
            "timestamp": ts,
            "tag": f"LAB|{_clean_tag(col)}",
            "value": values,
            "quality": DEFAULT_OPC_GOOD,
            "section": "LAB",
        }))
    if not frames:
        return pd.DataFrame(columns=["timestamp", "tag", "value", "quality", "section"])
    return pd.concat(frames, ignore_index=True).dropna(subset=["value", "timestamp"])


# --------------------------------------------------------------------------
# 6. knowledge files
# --------------------------------------------------------------------------
def read_knowledge_json(path) -> list[dict]:
    """kb.json / deepseek_json_*.json -> list of {title, text} chunks."""
    path = Path(path)
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    chunks = []

    def walk(node, prefix=""):
        if isinstance(node, dict):
            title = node.get("title") or node.get("question") or node.get("name") or prefix
            text = node.get("content") or node.get("answer") or node.get("text") or node.get("description")
            if isinstance(text, str) and len(text) > 20:
                chunks.append({"title": str(title), "text": text, "source": path.name})
            for key, val in node.items():
                if key not in ("content", "answer", "text", "description"):
                    walk(val, f"{prefix}.{key}" if prefix else str(key))
        elif isinstance(node, list):
            for item in node:
                walk(item, prefix)

    walk(data)
    return chunks


def read_text_file(path) -> list[dict]:
    """Read .md / .txt / .docx as one knowledge chunk per paragraph group."""
    path = Path(path)
    if path.suffix.lower() == ".docx":
        from docx import Document
        doc = Document(str(path))
        paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    else:
        paras = [ln.strip() for ln in path.read_text(encoding="utf-8",
                                                      errors="ignore").splitlines() if ln.strip()]
    chunks, buf, section = [], [], ""
    for line in paras:
        if line.startswith("#"):
            if buf:
                chunks.append({"title": section or path.stem, "text": "\n".join(buf),
                               "source": path.name})
            buf, section = [], line.lstrip("#").strip()
        else:
            buf.append(line)
    if buf:
        chunks.append({"title": section or path.stem, "text": "\n".join(buf),
                       "source": path.name})
    return chunks


def read_pdf_file(path) -> list[dict]:
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    chunks = []
    for i, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if len(text) > 40:
            chunks.append({"title": f"{Path(path).stem} p.{i + 1}",
                           "text": text, "source": Path(path).name})
    return chunks


def read_file_auto(rec) -> pd.DataFrame | list[dict]:
    """Dispatch on a scanner FileRecord. Returns a standard DataFrame or
    knowledge chunks."""
    kind = rec.kind
    if kind == "dcs_xls":
        return read_dcs_file(rec.path, tag=rec.tag, source=rec.source)
    if kind == "parquet":
        return read_parquet_file(rec.path)
    if kind in ("equipment_xlsx", "formula_xlsx", "excel", "tag_list_xlsx"):
        try:
            return read_equipment_xlsx(rec.path, equipment=rec.tag or rec.source)
        except ValueError:
            return []
    if kind == "lab_xlsx":
        return read_lab_xlsx(rec.path)
    if kind == "knowledge":
        if rec.path.lower().endswith(".json"):
            return read_knowledge_json(rec.path)
        return read_text_file(rec.path)
    if kind == "doc_pdf":
        return read_pdf_file(rec.path)
    return []
