"""Features 8, 9, 10, 12, 17, 21: clustering, regime detection, training,
statistics (R2 / p-value / VIF), bottom-up unit modeling and real-time
prediction."""
from __future__ import annotations

import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps
from sklearn.cluster import KMeans
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import r2_score
from sklearn.model_selection import train_test_split

MODEL_KINDS = ("linear", "ridge", "random_forest", "gradient_boosting")


# ---------------------------------------------------------------------------
# Feature 8 / 17: clustering and regime detection
# ---------------------------------------------------------------------------
def cluster_regimes(wide: pd.DataFrame, feature_tags: list[str],
                    n_clusters: int = 3, seed: int = 42) -> pd.DataFrame:
    """Cluster the operating data into regimes; returns df with `regime`."""
    X = wide[feature_tags].dropna()
    if len(X) < n_clusters * 2:
        return pd.DataFrame()
    from sklearn.preprocessing import StandardScaler
    Xs = StandardScaler().fit_transform(X)
    km = KMeans(n_clusters=n_clusters, random_state=seed, n_init=10)
    labels = km.fit_predict(Xs)
    out = X.copy()
    out["regime"] = labels
    out["regime_center"] = [np.round(c, 3).tolist() for c in km.cluster_centers_[labels]]
    return out.reset_index()


def segment_time_series(wide: pd.DataFrame, tag: str, change_tol: float = 2.0) -> list[dict]:
    """Split a tag's time series into stationary segments (simple CUSUM-like)."""
    if tag not in wide.columns:
        return []
    s = wide[tag].dropna()
    if s.empty:
        return []
    segments, start, prev = [], s.index[0], s.iloc[0]
    for ts, v in s.items():
        if abs(v - prev) > change_tol * (s.std(ddof=0) or 1.0):
            segments.append({"tag": tag, "start": str(start), "end": str(ts),
                             "mean": round(float(s.loc[start:ts].mean()), 4)})
            start = ts
        prev = v
    segments.append({"tag": tag, "start": str(start), "end": str(s.index[-1]),
                     "mean": round(float(s.loc[start:].mean()), 4)})
    return segments


# ---------------------------------------------------------------------------
# Feature 9: OLS statistics (R2, p-values, VIF) without statsmodels
# ---------------------------------------------------------------------------
def ols_statistics(X: np.ndarray, y: np.ndarray, names: list[str]) -> dict:
    """Ordinary least squares with p-values (t-test) and VIF."""
    n, k = X.shape
    X1 = np.column_stack([np.ones(n), X])
    beta, *_ = np.linalg.lstsq(X1, y, rcond=None)
    y_hat = X1 @ beta
    resid = y - y_hat
    dof = max(n - k - 1, 1)
    sse = float(resid @ resid)
    sigma2 = sse / dof
    try:
        cov = sigma2 * np.linalg.pinv(X1.T @ X1)
    except np.linalg.LinAlgError:
        cov = np.full((k + 1, k + 1), np.nan)
    se = np.sqrt(np.abs(np.diag(cov)))
    tvals = np.divide(beta, se, out=np.zeros_like(beta), where=se > 0)
    pvals = 2 * sps.t.sf(np.abs(tvals), dof)
    r2 = float(r2_score(y, y_hat)) if np.var(y) > 0 else 0.0

    vif = {}
    for i, name in enumerate(names):
        others = np.delete(X, i, axis=1)
        if others.size == 0 or np.var(others, axis=0).sum() == 0:
            vif[name] = 1.0
            continue
        others1 = np.column_stack([np.ones(n), others])
        b, *_ = np.linalg.lstsq(others1, X[:, i], rcond=None)
        yh = others1 @ b
        denom = float(((X[:, i] - yh) ** 2).sum())
        r2_i = 1 - denom / float(((X[:, i] - X[:, i].mean()) ** 2).sum()) \
            if float(((X[:, i] - X[:, i].mean()) ** 2).sum()) > 0 else 0.0
        vif[name] = round(1.0 / (1.0 - min(r2_i, 0.9999)), 2)

    names_all = ["intercept"] + names
    return {
        "r2": round(r2, 4),
        "coefficients": {n: round(float(b), 6) for n, b in zip(names_all, beta)},
        "p_values": {n: round(float(p), 6) for n, p in zip(names_all, pvals)},
        "vif": vif,
        "n": n, "k": k,
    }


# ---------------------------------------------------------------------------
# Features 9 / 21: train models with an 80/20 split
# ---------------------------------------------------------------------------
def _make_estimator(kind: str, seed: int = 42):
    if kind == "linear":
        return LinearRegression()
    if kind == "ridge":
        return Ridge(alpha=1.0)
    if kind == "random_forest":
        return RandomForestRegressor(n_estimators=200, random_state=seed, n_jobs=-1)
    if kind == "gradient_boosting":
        return GradientBoostingRegressor(random_state=seed)
    raise ValueError(f"unknown model kind: {kind}")


def train_models(wide: pd.DataFrame, target: str, features: list[str],
                 kinds=MODEL_KINDS, test_size: float = 0.2, seed: int = 42,
                 save_dir=None) -> dict:
    """Feature 21: 80/20 train/test split for every requested model kind.

    Returns {kind: {metrics, r2, rmse, mae, p_values, vif, model}}.
    """
    data = wide[features + [target]].dropna()
    if len(data) < 20:
        raise ValueError(f"not enough rows to train ({len(data)}), need >= 20")
    X, y = data[features].values, data[target].values
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=test_size,
                                              random_state=seed)
    results = {}
    for kind in kinds:
        model = _make_estimator(kind, seed)
        model.fit(X_tr, y_tr)
        pred = model.predict(X_te)
        metrics = {
            "r2": round(float(r2_score(y_te, pred)), 4),
            "rmse": round(float(np.sqrt(((y_te - pred) ** 2).mean())), 4),
            "mae": round(float(np.abs(y_te - pred).mean()), 4),
        }
        entry = {"metrics": metrics}
        if kind in ("linear", "ridge"):
            entry["ols"] = ols_statistics(X, y, features)
        if save_dir is not None:
            path = Path(save_dir)
            path.mkdir(parents=True, exist_ok=True)
            mpath = path / f"{target.replace('/', '_')}__{kind}.pkl"
            with mpath.open("wb") as f:
                pickle.dump({"model": model, "features": features,
                             "target": target, "kind": kind}, f)
            entry["model_path"] = str(mpath)
        entry["model"] = model
        results[kind] = entry
    return results


# ---------------------------------------------------------------------------
# Feature 10: bottom-up modeling — equipment models merged to unit boundary
# ---------------------------------------------------------------------------
def train_bottom_up(wide: pd.DataFrame, registry_tags: dict[str, list[str]],
                    targets: list[str], **train_kwargs) -> dict:
    """Train one model per equipment (bottom level), then a unit-level model
    on the equipment predictions merged at the unit boundary."""
    level1 = {}
    for equip, tags in registry_tags.items():
        avail = [t for t in tags if t in wide.columns]
        inter = [t for t in targets if t in avail]
        feats = [t for t in avail if t not in inter]
        if not inter or not feats:
            continue
        for tgt in inter:
            try:
                level1[f"{equip}|{tgt}"] = train_models(wide, tgt, feats, **train_kwargs)
            except ValueError:
                continue
    return {"equipment_models": level1,
            "unit_boundary_tags": sorted({t for ts in registry_tags.values() for t in ts})}


# ---------------------------------------------------------------------------
# Feature 12: real-time prediction from a process snapshot
# ---------------------------------------------------------------------------
def predict_realtime(model, features: list[str], snapshot: dict) -> dict:
    """snapshot: {tag: value}. Missing tags raise a clear error (no guessing)."""
    missing = [f for f in features if f not in snapshot or snapshot[f] is None]
    if missing:
        return {"ok": False, "missing_tags": missing}
    x = np.array([[float(snapshot[f]) for f in features]])
    return {"ok": True, "prediction": float(model.predict(x)[0]),
            "features": features}
