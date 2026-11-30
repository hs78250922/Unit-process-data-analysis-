import numpy as np
import pandas as pd

from u600.modeling import (cluster_regimes, ols_statistics, predict_realtime,
                           train_models)


def _wide(n=200, seed=0):
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2024-01-01", periods=n, freq="1h")
    suction = rng.normal(2.0, 0.1, n)
    speed = rng.normal(9000, 200, n)
    disch = 1.5 + 0.001 * speed + suction + rng.normal(0, 0.05, n)
    return pd.DataFrame({"C-6001|SUCTION": suction,
                         "C-6001|SPEED": speed,
                         "C-6001|DISCHARGE": disch}, index=ts)


def test_train_models_80_20():
    wide = _wide()
    res = train_models(wide, "C-6001|DISCHARGE",
                       ["C-6001|SUCTION", "C-6001|SPEED"])
    assert set(res) >= {"linear", "random_forest"}
    assert res["linear"]["metrics"]["r2"] > 0.9


def test_ols_statistics():
    wide = _wide()
    data = wide[["C-6001|SUCTION", "C-6001|SPEED", "C-6001|DISCHARGE"]].dropna()
    X = data[["C-6001|SUCTION", "C-6001|SPEED"]].values
    y = data["C-6001|DISCHARGE"].values
    st = ols_statistics(X, y, ["C-6001|SUCTION", "C-6001|SPEED"])
    assert st["r2"] > 0.9
    assert all(0 <= p <= 1 for p in st["p_values"].values())
    assert all(v >= 1.0 for v in st["vif"].values())


def test_cluster_regimes():
    wide = _wide()
    df = cluster_regimes(wide, list(wide.columns), n_clusters=2)
    assert set(df["regime"].unique()) == {0, 1}


def test_predict_realtime():
    wide = _wide()
    res = train_models(wide, "C-6001|DISCHARGE",
                       ["C-6001|SUCTION", "C-6001|SPEED"],
                       kinds=["linear"])
    model = res["linear"]["model"]
    snap = {"C-6001|SUCTION": 2.0, "C-6001|SPEED": 9000.0}
    out = predict_realtime(model, list(snap), snap)
    assert out["ok"] and 12 < out["prediction"] < 16
    bad = predict_realtime(model, list(snap), {"C-6001|SUCTION": 2.0})
    assert not bad["ok"] and bad["missing_tags"] == ["C-6001|SPEED"]
