"""Feature 5: mass & energy balance verification.

Balances are configured in config/balance_config.json:
{
  "unit_mass_balance": {
     "inputs":  ["FIC-60001", "FIC-60002"],
     "outputs": ["FIC-60010", "FIC-60011"],
     "tolerance_pct": 5.0
  },
  "energy_balance": {
     "duty_inputs":  ["FI-60020"],
     "duty_outputs": ["FI-60021"],
     "tolerance_pct": 10.0
  }
}
The checker computes closure for every period and flags periods outside
tolerance.
"""
from __future__ import annotations

import pandas as pd

from pathlib import Path

from .config import load_json

BALANCE_CONFIG = Path(__file__).parent / "config" / "balance_config.json"


def balance_for_period(row: pd.Series, inputs: list[str],
                       outputs: list[str], missing="skip") -> dict:
    """Return {input, output, closure_pct, missing_tags} for one period."""
    got_in = [row[t] for t in inputs if t in row.index and pd.notna(row[t])]
    got_out = [row[t] for t in outputs if t in row.index and pd.notna(row[t])]
    missing_tags = ([t for t in inputs if t not in row.index or pd.isna(row.get(t))]
                    + [t for t in outputs if t not in row.index or pd.isna(row.get(t))])
    if missing == "fail" and missing_tags:
        return {"input": None, "output": None, "closure_pct": None,
                "missing_tags": missing_tags}
    total_in = float(sum(got_in))
    total_out = float(sum(got_out))
    denom = max(abs(total_in), abs(total_out), 1e-9)
    closure = (total_in - total_out) / denom * 100 if (got_in or got_out) else None
    return {"input": total_in, "output": total_out,
            "closure_pct": None if closure is None else round(closure, 2),
            "missing_tags": missing_tags}


def check_balances(store, config_path=None, freq: str = "1D") -> pd.DataFrame:
    """Run every configured balance over the process data."""
    cfg = load_json(config_path or BALANCE_CONFIG)
    wide = store.wide(freq=freq)
    if wide.empty or not cfg:
        return pd.DataFrame()
    rows = []
    for name, spec in cfg.items():
        inputs = spec.get("inputs") or spec.get("duty_inputs") or []
        outputs = spec.get("outputs") or spec.get("duty_outputs") or []
        tol = float(spec.get("tolerance_pct", 5.0))
        for ts, row in wide.iterrows():
            res = balance_for_period(row, inputs, outputs)
            rows.append({
                "balance": name, "period": ts,
                "input": res["input"], "output": res["output"],
                "closure_pct": res["closure_pct"],
                "tolerance_pct": tol,
                "within_tolerance": (res["closure_pct"] is not None
                                     and abs(res["closure_pct"]) <= tol),
                "missing_tags": len(res["missing_tags"]),
            })
    return pd.DataFrame(rows)
