"""Read-only access to the local plan-data SQLite, plus background populate/refresh.

The DB lives on the persistent Azure Files mount at PLAN_DB_PATH
(default /data/planfinder.sqlite). On startup, if it's missing, a background
thread builds it (download PUFs -> filter -> SQLite) so the app serves
immediately; plan queries report "loading" until it's ready.
"""

import os
import sqlite3
import threading

from app.data_pipeline.load_puf import DEFAULT_PLAN_YEAR, DEFAULT_STATES, build_database

PLAN_DB_PATH = os.environ.get("PLAN_DB_PATH", "/data/planfinder.sqlite")
PLAN_STATES = os.environ.get("PLAN_STATES", ",".join(DEFAULT_STATES)).split(",")
PLAN_YEAR = int(os.environ.get("PLAN_YEAR", DEFAULT_PLAN_YEAR))

_build_lock = threading.Lock()
_build_status = {"state": "unknown", "error": None}  # unknown|building|ready|error


def db_exists() -> bool:
    return os.path.exists(PLAN_DB_PATH) and os.path.getsize(PLAN_DB_PATH) > 0


def connect() -> sqlite3.Connection:
    """New read-only connection. SQLite opens are cheap; one per call keeps
    threading simple (FastAPI serves requests across a threadpool)."""
    conn = sqlite3.connect(f"file:{PLAN_DB_PATH}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def meta() -> dict | None:
    if not db_exists():
        return None
    try:
        conn = connect()
        try:
            return {k: v for k, v in conn.execute("SELECT key, value FROM meta")}
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def status() -> dict:
    if db_exists() and _build_status["state"] != "building":
        return {"state": "ready", "meta": meta()}
    return {"state": _build_status["state"], "error": _build_status["error"]}


def _run_build() -> None:
    with _build_lock:
        _build_status["state"] = "building"
        _build_status["error"] = None
        try:
            build_database(PLAN_DB_PATH, states=PLAN_STATES, plan_year=PLAN_YEAR)
            _build_status["state"] = "ready"
        except Exception as exc:  # noqa: BLE001 — record and surface, don't crash the app
            _build_status["state"] = "error"
            _build_status["error"] = str(exc)


def ensure_populated_async() -> None:
    """Called on startup. If the DB is missing, build it in the background so
    the app can start serving health/other endpoints immediately."""
    if db_exists():
        _build_status["state"] = "ready"
        return
    threading.Thread(target=_run_build, name="puf-build", daemon=True).start()


def refresh_async() -> bool:
    """Trigger a rebuild (monthly cron / manual). Returns False if one is already
    running."""
    if _build_lock.locked():
        return False
    threading.Thread(target=_run_build, name="puf-refresh", daemon=True).start()
    return True
