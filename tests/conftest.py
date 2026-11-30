"""Synthetic fixtures mirroring the real Unit 600 data folder:
raw_data/<OSS#>/<TAG>/<PREFIX><stamp>.xls, energy parquet, equipment xlsx
with Jalali dates, lab xlsx and kb.json."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="session")
def data_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("data_u600")
    rng = np.random.default_rng(42)

    tags = {"W01_LOG600": 25.0, "W01_UNIT": 100.0}
    for tag, base in tags.items():
        for oss in ("OSS1", "OSS2"):
            d = root / "DCS" / oss / tag
            d.mkdir(parents=True, exist_ok=True)
            ts = pd.date_range("2024-01-01", periods=48, freq="1h")
            df = pd.DataFrame({"Time": ts,
                               "Value": base + rng.normal(0, 1, len(ts)),
                               "Quality": 192})
            df.to_excel(d / "D20240101.xlsx", index=False)
            (d / "S20240102.xls").write_text(
                df.head(10).to_html(index=False), encoding="utf-8")

    ts = pd.date_range("2024-01-01", periods=240, freq="1h")
    long = pd.DataFrame({
        "timestamp": np.tile(ts, 2),
        "tag": ["ENERGY|TOTAL"] * 240 + ["ENERGY|STEAM"] * 240,
        "value": np.concatenate([rng.normal(110, 5, 240), rng.normal(50, 3, 240)]),
        "quality": 192,
        "section": "ENERGY",
    })
    (root / "PARQUET").mkdir(exist_ok=True)
    long.to_parquet(root / "PARQUET" / "energy_data_2024-2025.parquet", index=False)

    jdates = ["1403/01/15", "1403/02/16", "1403/03/17", "1403/04/18",
              "1403/05/19", "1403/06/20"]
    gdates = pd.to_datetime(["2024-04-04", "2024-05-05", "2024-06-07",
                             "2024-07-09", "2024-08-10", "2024-08-11"])
    eq = pd.DataFrame({
        "Date": gdates,
        "C-6001_SUCTION": rng.normal(2.0, 0.1, 6),
        "C-6001_DISCHARGE": rng.normal(12.0, 0.3, 6),
    })
    (root / "other source").mkdir(exist_ok=True)
    eq.to_excel(root / "other source" / "C-6001_data.xlsx", index=False)

    lab = pd.DataFrame({
        "Date": jdates,
        "PURITY": rng.normal(99.5, 0.1, 6),
        "MOISTURE": rng.normal(0.2, 0.02, 6),
    })
    (root / "LAB-1401-1405").mkdir(exist_ok=True)
    lab.to_excel(root / "LAB-1401-1405" / "U600-1403-01-03.xlsx", index=False)

    kb = {"documents": [
        {"title": "Compressor C-6001 overview",
         "content": "Compressor C-6001 is a centrifugal compressor. "
                    "Normal discharge pressure is 12.5 barg and suction 2 barg. "
                    "High vibration trips the compressor at 8 mm/s."},
        {"title": "Energy saving guideline",
         "content": "Reduce specific energy consumption of unit 600 by "
                    "optimizing compressor load and cooling tower fans."},
    ]}
    (root / "process document").mkdir(exist_ok=True)
    (root / "process document" / "kb.json").write_text(
        json.dumps(kb, ensure_ascii=False), encoding="utf-8")
    return root


@pytest.fixture(scope="session")
def store(data_root, tmp_path_factory):
    from u600.db.store import Store
    from u600.ingest.pipeline import ingest_folder
    db = tmp_path_factory.mktemp("db") / "unit600.duckdb"
    s = Store(db)
    stats = ingest_folder(data_root, s, log=lambda *_: None)
    assert stats["rows"] > 0
    assert stats["chunks"] >= 2
    yield s
    s.close()
