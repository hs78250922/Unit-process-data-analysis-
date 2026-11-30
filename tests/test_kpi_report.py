import numpy as np
import pandas as pd

from u600.kpi import compute_kpis, energy_production_curve
from u600.report import generate_report


def test_kpi(store):
    df = compute_kpis(store)
    assert not df.empty
    assert {"kpi", "current", "design", "deviation_pct"}.issubset(df.columns)


def test_kpi_energy_only(tmp_path):
    from u600.db.store import Store
    s = Store(tmp_path / "energy.duckdb")
    ts = pd.date_range("2024-01-01", periods=48, freq="1h")
    s.insert_energy(pd.DataFrame({
        "timestamp": ts,
        "tag": "ENERGY|TOTAL",
        "value": np.full(len(ts), 100.0),
        "quality": 192,
        "section": "ENERGY",
    }))
    df = compute_kpis(s)
    s.close()
    row = df[df["kpi"] == "energy_consumption"].iloc[0]
    assert row["current"] is not None and np.isclose(row["current"], 100.0)


def test_energy_production_curve():
    rng = np.random.default_rng(1)
    ts = pd.date_range("2024-01-01", periods=100, freq="1D")
    wide = pd.DataFrame({"ENERGY|TOTAL": rng.normal(100, 5, 100),
                         "FIC-60010": rng.normal(40, 2, 100)}, index=ts)
    res = energy_production_curve(wide, "ENERGY|TOTAL", "FIC-60010")
    assert len(res["points"]) == 12 and res["optimal"]["production"] > 0


def test_reports(store, tmp_path):
    for fmt in ("xlsx", "docx", "html"):
        path = generate_report(store, tmp_path, fmt=fmt)
        assert path and __import__("os").path.exists(path)
