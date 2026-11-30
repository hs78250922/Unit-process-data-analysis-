"""Command line interface: python -m u600 <command>."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import Paths
from .db.store import Store


def _open_store(args) -> Store:
    paths = Paths(root=Path(args.root))
    return Store(args.db or paths.db)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="u600",
                                 description="Unit 600 process data program")
    ap.add_argument("--root", default=".", help="working root (db/, reports/ under it)")
    ap.add_argument("--db", default=None, help="DuckDB file path")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest", help="scan a data folder and load the DB (features 1,3)")
    p_ing.add_argument("folder")
    p_ref = sub.add_parser("refresh", help="auto-update DB from the folder (feature 20)")
    p_ref.add_argument("folder")
    sub.add_parser("status", help="database statistics")

    p_log = sub.add_parser("logsheets", help="build equipment log-sheets (features 6,7)")
    p_log.add_argument("--freq", default="1h")

    sub.add_parser("anomalies", help="anomaly report (feature 7)")
    p_bal = sub.add_parser("balances", help="mass/energy balance check (feature 5)")
    p_bal.add_argument("--config", default=None)
    p_bal.add_argument("--freq", default="1D")

    p_tr = sub.add_parser("train", help="train models with 80/20 split (features 9,21)")
    p_tr.add_argument("--target", required=True)
    p_tr.add_argument("--features", required=True, help="comma separated tags")
    p_tr.add_argument("--kinds", default="linear,ridge,random_forest,gradient_boosting")

    p_kpi = sub.add_parser("kpi", help="KPIs vs design conditions (feature 15)")
    p_kpi.add_argument("--config", default=None)

    p_kb = sub.add_parser("kb-search", help="search the knowledge core (feature 2)")
    p_kb.add_argument("query")

    p_ask = sub.add_parser("ask", help="ask the agent team (features 13,14)")
    p_ask.add_argument("question")

    p_rep = sub.add_parser("report", help="generate a report (feature 22)")
    p_rep.add_argument("--fmt", default="xlsx", choices=["xlsx", "docx", "html"])
    p_rep.add_argument("--out", default=None)

    sub.add_parser("serve", help="start the API + dashboard server")
    p_serve = sub.add_parser("watch", help="watch folder for auto-update (feature 20)")
    p_serve.add_argument("folder")
    p_serve.add_argument("--interval", type=int, default=300)

    args = ap.parse_args(argv)

    if args.cmd == "serve":
        import uvicorn
        from .server import init_state
        init_state(None, args.db)
        try:
            uvicorn.run("u600.server:app", host="127.0.0.1", port=8000,
                        log_level="info")
        except OSError as exc:
            print("\n[ERROR] server could not start:", exc)
            print("\u067e\u0648\u0631\u062a 8000 \u0627\u0634\u063a\u0627\u0644 \u0627\u0633\u062a \u2014 \u0627\u062d\u062a\u0645\u0627\u0644\u0627\u064b \u0646\u0633\u062e\u0647 \u0642\u0628\u0644\u06cc \u0647\u0645\u0648\u0646 \u0628\u0631\u0646\u0627\u0645\u0647 \u062f\u0631 \u062d\u0627\u0644 \u0627\u062c\u0631\u0627\u0633\u062a.")
            print("\u067e\u0646\u062c\u0631\u0647 \u0642\u0628\u0644\u06cc \u0631\u0627 \u0628\u0628\u0646\u062f\u06cc\u062f \u06cc\u0627 \u062f\u0631 Task Manager \u067e\u0631\u0648\u0633\u0633 python.exe \u0631\u0627 \u0628\u0628\u0646\u062f\u06cc\u062f\u060c \u0628\u0639\u062f \u062f\u0648\u0628\u0627\u0631\u0647 run.bat \u0631\u0627 \u0627\u062c\u0631\u0627 \u06a9\u0646\u06cc\u062f.")
            return 1
        return 0

    store = _open_store(args)

    if args.cmd == "ingest":
        from .ingest.pipeline import ingest_folder
        stats = ingest_folder(args.folder, store)
        print(stats)
    elif args.cmd == "refresh":
        from .ingest.pipeline import refresh_folder
        print(refresh_folder(args.folder, store))
    elif args.cmd == "status":
        print(store.stats())
    elif args.cmd == "logsheets":
        from .equipment import build_all_log_sheets
        sheet = build_all_log_sheets(store, freq=args.freq)
        print(f"log-sheet rows: {len(sheet)}")
    elif args.cmd == "anomalies":
        from .quality import anomaly_report, flag_anomalies
        long = store.query("SELECT timestamp, tag, value, quality, section FROM process_data")
        print(anomaly_report(flag_anomalies(long)).to_string(index=False))
    elif args.cmd == "balances":
        from .balance import check_balances
        print(check_balances(store, config_path=args.config, freq=args.freq).to_string(index=False))
    elif args.cmd == "train":
        from .modeling import train_models
        wide = store.wide_all(freq="1h")
        feats = [t.strip() for t in args.features.split(",")]
        res = train_models(wide, args.target, feats,
                           kinds=args.kinds.split(","), save_dir=store.path.parent / "models")
        for kind, entry in res.items():
            print(kind, entry["metrics"])
    elif args.cmd == "kpi":
        from .kpi import compute_kpis
        print(compute_kpis(store, design_path=args.config).to_string(index=False))
    elif args.cmd == "kb-search":
        from .knowledge import KnowledgeCore
        kb = KnowledgeCore.from_store(store)
        for hit in kb.search(args.query):
            print(f"[{hit['score']}] {hit['title']} ({hit['source']})\n  {hit['snippet'][:200]}")
    elif args.cmd == "ask":
        from .agents import ManagerAgent
        from .knowledge import KnowledgeCore
        manager = ManagerAgent(store, KnowledgeCore.from_store(store))
        import json
        print(json.dumps(manager.ask(args.question), ensure_ascii=False, indent=2))
    elif args.cmd == "report":
        from .report import generate_report
        out = args.out or store.path.parent / "reports"
        print(generate_report(store, out, fmt=args.fmt))
    elif args.cmd == "watch":
        from .ingest.watcher import watch_folder
        watch_folder(args.folder, store, interval_seconds=args.interval)
    store.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nstopped.")
        sys.exit(0)
    except SystemExit:
        raise
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print("\n[ERROR]", exc)
        print("\u062e\u0637\u0627 \u0631\u062e \u062f\u0627\u062f \u2014 \u0644\u0637\u0641\u0627\u064b \u0627\u06cc\u0646 \u067e\u06cc\u0627\u0645 \u0648 traceback \u0628\u0627\u0644\u0627 \u0631\u0627 \u0627\u0631\u0633\u0627\u0644 \u06a9\u0646\u06cc\u062f.")
        try:
            input("Press Enter to close...")
        except EOFError:
            pass
        sys.exit(1)
