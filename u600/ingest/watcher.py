"""Feature 20: folder watcher — polls a source folder and refreshes the DB."""
from __future__ import annotations

import time

from ..db.store import Store
from .pipeline import refresh_folder


def watch_folder(root, store: Store, interval_seconds: int = 300,
                 state_path=None, log=print, stop=None):
    """Blocking loop: refresh the database every *interval_seconds*."""
    log(f"watching {root} every {interval_seconds}s (Ctrl+C to stop)")
    while True:
        try:
            stats = refresh_folder(root, store, state_path=state_path, log=log)
            if stats.get("rows") or stats.get("chunks"):
                log(f"refresh: +{stats.get('rows', 0)} rows, "
                    f"+{stats.get('chunks', 0)} chunks")
        except Exception as exc:
            log(f"watch error: {exc}")
        if stop is not None and stop():
            return
        time.sleep(interval_seconds)
