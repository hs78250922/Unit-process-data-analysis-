"""FastAPI server exposing every subsystem of the Unit 600 program."""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    _ROOT = Path(__file__).resolve().parent.parent
    os.chdir(_ROOT)
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    __package__ = "u600"

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

from .agents import ManagerAgent
from .balance import BALANCE_CONFIG, check_balances
from .db.store import Store
from .equipment import build_all_log_sheets, build_registry, unit_boundary
from .ingest.pipeline import ingest_folder, refresh_folder
from .kpi import DESIGN_CONFIG, compute_kpis, energy_production_curve
from .knowledge import KnowledgeCore
from .modeling import MODEL_KINDS, cluster_regimes, train_models
from .quality import anomaly_report, flag_anomalies
from .report import generate_report

app = FastAPI(title="Unit 600 Process Data Program", version="1.0.0")

STATE: dict = {"store": None, "data_root": None, "kb": None, "manager": None,
               "chat": []}


def _jsonable(df: pd.DataFrame):
    """DataFrame rows with NaN replaced by None so FastAPI can serialize."""
    def clean(v):
        if isinstance(v, float) and math.isnan(v):
            return None
        return v
    return [{k: clean(v) for k, v in row.items()}
            for row in df.to_dict("records")]


def init_state(data_root: str | None, db_path: str | None = None):
    from .config import Paths
    data_root = data_root or os.environ.get("U600_DATA_ROOT")
    paths = Paths(root=Path(data_root or Path.cwd()))
    db = Path(db_path) if db_path else paths.db
    store = Store(db)
    STATE["store"] = store
    STATE["data_root"] = data_root
    STATE["kb"] = KnowledgeCore.from_store(store)
    STATE["manager"] = ManagerAgent(store, STATE["kb"])


class IngestBody(BaseModel):
    folder: str | None = None
    documents_folder: str | None = None


class TrainBody(BaseModel):
    target: str
    features: list[str]
    kinds: list[str] = list(MODEL_KINDS)
    test_size: float = 0.2


class AskBody(BaseModel):
    question: str
    rating: int | None = None


class PredictBody(BaseModel):
    kind: str = "linear"
    target: str
    snapshot: dict


@app.get("/", response_class=HTMLResponse)
def index():
    dash = Path(__file__).parent / "static" / "dashboard.html"
    if dash.exists():
        return FileResponse(dash)
    return HTMLResponse("<h1>Unit 600 Process Data Program API</h1>"
                        "<p>See /docs for the OpenAPI UI.</p>")


@app.post("/ingest")
def ingest(body: IngestBody = None):
    """Ingest the process-data folder and (optionally) a separate
    process-documents folder. Both are scanned; process files land in the
    DuckDB data tables and documents (json/md/docx/pdf) in the knowledge
    core."""
    folders = []
    if body is not None:
        for f in (body.folder, body.documents_folder):
            if not f:
                continue
            f = f.strip().strip('"').strip("'").strip()
            if f and f not in folders:
                folders.append(f)
    if not folders and STATE.get("data_root"):
        folders = [STATE["data_root"]]
    if not folders:
        raise HTTPException(
            400,
            "مسیر پوشه داده وارد نشده است — در داشبورد مسیر پوشه را وارد کنید "
            "یا هنگام اجرا پوشه را به run.bat بدهید.",
        )
    if not STATE.get("store"):
        init_state(STATE.get("data_root"))
    store = STATE["store"]
    total = {"folders": folders, "rows": 0, "chunks": 0,
             "files_seen": 0, "errors": []}
    for folder in folders:
        if not Path(folder).exists():
            total["errors"].append(f"folder not found: {folder}")
            continue
        stats = ingest_folder(folder, store)
        total["rows"] += stats["rows"]
        total["chunks"] += stats["chunks"]
        total["files_seen"] += stats["files_seen"]
        total["errors"].extend(stats["errors"])
    STATE["data_root"] = folders[0]
    STATE["kb"] = KnowledgeCore.from_store(store)
    STATE["manager"] = ManagerAgent(store, STATE["kb"])
    return total


@app.post("/refresh")
def refresh():
    if not STATE.get("data_root"):
        raise HTTPException(400, "no data folder configured")
    return refresh_folder(STATE["data_root"], STATE["store"])


@app.get("/status")
def status():
    if not STATE.get("store"):
        init_state(STATE.get("data_root"))
    return {"db": STATE["store"].stats(),
            "knowledge": STATE["kb"].stats() if STATE.get("kb") else {}}


@app.get("/equipment")
def equipment():
    reg = build_registry(STATE["store"].tags())
    return _jsonable(reg)


@app.get("/equipment/boundary")
def boundary():
    return unit_boundary(build_registry(STATE["store"].tags()))


@app.post("/logsheets")
def logsheets(freq: str = "1h"):
    sheet = build_all_log_sheets(STATE["store"], freq=freq)
    return {"rows": len(sheet)}


@app.get("/anomalies")
def anomalies():
    long = STATE["store"].query(
        "SELECT timestamp, tag, value, quality, section FROM process_data")
    flagged = flag_anomalies(long)
    return _jsonable(anomaly_report(flagged))


@app.get("/balances")
def balances(config: str | None = None, freq: str = "1D"):
    cfg = Path(config) if config and Path(config).exists() else BALANCE_CONFIG
    df = check_balances(STATE["store"], config_path=cfg, freq=freq)
    return _jsonable(df)


@app.post("/train")
def train(body: TrainBody):
    wide = STATE["store"].wide_all(freq="1h")
    try:
        results = train_models(wide, body.target, body.features,
                               kinds=body.kinds, test_size=body.test_size,
                               save_dir=STATE["store"].path.parent / "models")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    reg = [{"kind": k, "target": body.target,
            "features": ",".join(body.features),
            "metrics_json": str(v["metrics"]),
            "trained_at": pd.Timestamp.now()}
           for k, v in results.items()]
    if reg:
        STATE["store"].con.executemany(
            "INSERT INTO models (name, kind, target, features, metrics_json, trained_at, model_path) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(r["kind"], r["kind"], r["target"], r["features"],
              r["metrics_json"], r["trained_at"],
              results[r["kind"]].get("model_path", "")) for r in reg])
    return {k: {kk: vv for kk, vv in v.items() if kk != "model"}
            for k, v in results.items()}


@app.get("/cluster")
def cluster(tags: str, n_clusters: int = 3):
    feature_tags = [t.strip() for t in tags.split(",") if t.strip()]
    wide = STATE["store"].wide_all(freq="1h")
    df = cluster_regimes(wide, feature_tags, n_clusters=n_clusters)
    if df.empty:
        return {"regimes": []}
    return {"regimes": df["regime"].value_counts().to_dict()}


@app.post("/ask")
def ask(body: AskBody):
    res = STATE["manager"].ask(body.question)
    STATE["chat"].append({"question": body.question, "rating": body.rating,
                          "agent": res.get("routed_to")})
    return res


@app.get("/chat/history")
def chat_history():
    return STATE["chat"]


@app.post("/predict")
def predict(body: PredictBody):
    from .modeling import predict_realtime
    model_dir = STATE["store"].path.parent / "models"
    path = model_dir / f"{body.target.replace('/', '_')}__{body.kind}.pkl"
    if not path.exists():
        raise HTTPException(404, f"model not trained yet: {path.name} — call /train first")
    import pickle
    with path.open("rb") as f:
        bundle = pickle.load(f)
    res = predict_realtime(bundle["model"], bundle["features"], body.snapshot)
    res["target"] = body.target
    res["kind"] = body.kind
    return res


@app.get("/kpi")
def kpi(config: str | None = None):
    cfg = Path(config) if config and Path(config).exists() else DESIGN_CONFIG
    df = compute_kpis(STATE["store"], design_path=cfg)
    return _jsonable(df)


@app.get("/kpi/energy-production")
def energy_production(energy_tag: str, production_tag: str):
    wide = STATE["store"].wide(freq="1D")
    return energy_production_curve(wide, energy_tag, production_tag)


@app.get("/report")
def report(fmt: str = "xlsx"):
    out_dir = STATE["store"].path.parent / "reports"
    try:
        path = generate_report(STATE["store"], out_dir, fmt=fmt)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return FileResponse(path, filename=Path(path).name)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")
