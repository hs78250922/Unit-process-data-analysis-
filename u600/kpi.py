"""Features 15 and 16: KPI dashboard vs design conditions and the
energy-vs-production chart with the optimal operating state."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

from .config import load_json

DESIGN_CONFIG = Path(__file__).parent / "config" / "design_conditions.json"


def compute_kpis(store, design_path=None, freq: str = "1D") -> pd.DataFrame:
    """Feature 15: current KPIs vs design conditions.

    design_conditions.json format:
    {
      "energy_consumption": {"tag": "ENERGY|TOTAL", "design": 120.0, "unit": "MW",
                             "direction": "lower"},
      "production":         {"tag": "FIC-60010",  "design": 41.0,  "unit": "t/h",
                             "direction": "higher"}
    }
    direction "lower": below design is good; "higher": above design is good.
    """
    design = load_json(design_path or DESIGN_CONFIG)
    wide = store.wide(freq=freq)
    if wide.empty or "ENERGY|TOTAL" not in wide.columns:
        wide = store.wide(table="energy_data", freq=freq).combine_first(wide)
    rows = []
    for name, spec in design.items():
        tag = spec.get("tag")
        if not tag or wide.empty or tag not in wide.columns:
            rows.append({"kpi": name, "tag": tag, "current": None,
                         "design": spec.get("design"), "unit": spec.get("unit", ""),
                         "deviation_pct": None, "ok": None})
            continue
        s = wide[tag].dropna()
        current = float(s.mean()) if not s.empty else None
        design_val = float(spec.get("design", 0) or 0)
        dev = None
        if current is not None and design_val:
            dev = round((current - design_val) / design_val * 100, 2)
        ok = None
        if dev is not None:
            if spec.get("direction", "lower") == "lower":
                ok = current <= design_val * 1.02
            else:
                ok = current >= design_val * 0.98
        rows.append({"kpi": name, "tag": tag, "current": current,
                     "design": design_val, "unit": spec.get("unit", ""),
                     "deviation_pct": dev, "ok": ok})
    return pd.DataFrame(rows)


def energy_production_curve(wide: pd.DataFrame,
                            energy_tag: str, production_tag: str,
                            n_points: int = 12) -> dict:
    """Feature 16: energy vs production curve and the optimal state.

    The optimal state maximizes production while minimizing specific energy
    (energy / production). Returns a chart-ready dict.
    """
    if wide.empty or energy_tag not in wide.columns or production_tag not in wide.columns:
        return {"points": [], "optimal": None}
    df = wide[[energy_tag, production_tag]].dropna()
    if df.empty:
        return {"points": [], "optimal": None}
    e, p = df[energy_tag].values, df[production_tag].values
    spec = np.divide(e, p, out=np.full_like(e, np.nan, dtype=float),
                     where=p != 0)
    qs = np.linspace(0, 100, n_points)
    q_e, q_p = np.percentile(e, qs), np.percentile(p, qs)
    points = [{"energy": float(en), "production": float(pr),
               "specific_energy": float(en / pr) if pr else None}
              for en, pr in zip(q_e, q_p)]
    valid = np.isfinite(spec) & (p > 0)
    optimal = None
    if valid.any():
        idx = np.argmin(spec[valid])
        pts = np.column_stack([e[valid], p[valid], spec[valid]])
        en, pr, sp = pts[idx]
        optimal = {"energy": float(en), "production": float(pr),
                   "specific_energy": round(float(sp), 4),
                   "note": "state with lowest specific energy (energy/production)"}
    return {"points": points, "optimal": optimal}
