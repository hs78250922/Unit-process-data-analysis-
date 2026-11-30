"""Feature 7: anomaly / faulty-data estimation per operating condition."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import GOOD_QUALITY


def flag_anomalies(df: pd.DataFrame, z_limit: float = 4.0,
                   iqr_k: float = 3.0) -> pd.DataFrame:
    """Add anomaly flags to a long-format dataframe.

    Checks per tag:
      * bad OPC quality codes
      * z-score outliers (global)
      * IQR fences
      * stuck values (long runs of identical value)
      * spike/step jumps between consecutive samples
    Adds columns: is_bad_quality, z, is_outlier, is_stuck, is_spike, anomaly.
    """
    out = df.copy()
    out["is_bad_quality"] = ~out["quality"].isin(GOOD_QUALITY)
    out["z"] = 0.0
    out["is_outlier"] = False
    out["is_stuck"] = False
    out["is_spike"] = False

    for tag, idx in out.groupby("tag").groups.items():
        vals = out.loc[idx, "value"].astype(float)
        if len(vals) < 8:
            continue
        mu, sd = vals.mean(), vals.std(ddof=0)
        if sd > 0:
            z = (vals - mu) / sd
            out.loc[idx, "z"] = z.round(3)
            out.loc[idx, "is_outlier"] = z.abs() > z_limit
        q1, q3 = vals.quantile(0.25), vals.quantile(0.75)
        iqr = q3 - q1
        if iqr > 0:
            fence = iqr_k * iqr
            out.loc[idx, "is_outlier"] |= (vals < q1 - fence) | (vals > q3 + fence)
        stuck = vals.eq(vals.shift()) & vals.eq(vals.shift(2)) & vals.eq(vals.shift(3))
        out.loc[idx, "is_stuck"] = stuck
        jump = vals.diff().abs() / (vals.std(ddof=0) or 1.0)
        out.loc[idx, "is_spike"] = jump > 10

    out["anomaly"] = (out["is_bad_quality"] | out["is_outlier"]
                      | out["is_stuck"] | out["is_spike"])
    return out


def anomaly_report(df: pd.DataFrame) -> pd.DataFrame:
    """Per-tag anomaly summary counts."""
    if df.empty or "anomaly" not in df.columns:
        return pd.DataFrame()
    g = df.groupby("tag").agg(
        n=("value", "size"),
        n_bad_quality=("is_bad_quality", "sum"),
        n_outlier=("is_outlier", "sum"),
        n_stuck=("is_stuck", "sum"),
        n_spike=("is_spike", "sum"),
        n_anomaly=("anomaly", "sum"),
    ).reset_index()
    g["anomaly_pct"] = (g["n_anomaly"] / g["n"] * 100).round(2)
    return g.sort_values("anomaly_pct", ascending=False)


def anomalies_by_condition(df: pd.DataFrame, condition_tags: dict) -> pd.DataFrame:
    """Estimate anomalies *per operating condition* (Feature 7 second half).

    condition_tags: {"load": "FIC-60001", "pressure": "PIC-60010"} — the data
    is split into low/medium/high regimes of each condition tag and anomaly
    percentages are reported per regime.
    """
    rows = []
    for name, tag in condition_tags.items():
        sub = df[df["tag"] == tag].copy()
        if sub.empty:
            continue
        try:
            sub["regime"] = pd.qcut(sub["value"], q=3,
                                    labels=["low", "medium", "high"])
        except ValueError:
            sub["regime"] = "single"
        merged = df.merge(sub[["timestamp", "regime"]], on="timestamp", how="inner")
        for regime, grp in merged.groupby("regime", observed=True):
            flags = grp.get("anomaly", pd.Series(False, index=grp.index))
            rows.append({
                "condition": name, "condition_tag": tag, "regime": str(regime),
                "n": len(grp),
                "n_anomaly": int(flags.sum()),
                "anomaly_pct": round(float(flags.mean() * 100), 2),
            })
    return pd.DataFrame(rows)
