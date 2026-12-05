"""Read-only access to the local plan-data SQLite, plus background populate/refresh.

One SQLite file per state (planfinder_<XX>.sqlite) plus a shared, state-
independent zip_lookup.sqlite for the ZIP -> county crosswalk, all on the
persistent Azure Files mount at PLAN_DB_DIR (default /data). Per-state files
make the rating-area-label collision bug class (see commit cf25b78 — AZ/MI/
OH/TX all have a "Rating Area 4") structurally impossible rather than just
query-filtered-around, and let a state start serving as soon as ITS file
exists instead of waiting on all the others.

On startup, if a state's file (or the zip lookup) is missing, a background
thread builds it; plan queries for that state report "loading" until ready.
"""

import os
import sqlite3
import threading

from app.data_pipeline.load_puf import (
    DEFAULT_PLAN_YEAR,
    DEFAULT_STATES,
    build_state_databases,
    build_zip_lookup_database,
)

PLAN_DB_DIR = os.environ.get("PLAN_DB_DIR", os.environ.get("PLAN_DB_PATH_DIR", "/data"))
PLAN_STATES = os.environ.get("PLAN_STATES", ",".join(DEFAULT_STATES)).split(",")
PLAN_YEAR = int(os.environ.get("PLAN_YEAR", DEFAULT_PLAN_YEAR))
ZIP_LOOKUP_PATH = os.path.join(PLAN_DB_DIR, "zip_lookup.sqlite")

_build_lock = threading.Lock()
_build_status = {"state": "unknown", "error": None}  # unknown|building|ready|error


def _state_db_path(state: str) -> str:
    return os.path.join(PLAN_DB_DIR, f"planfinder_{state}.sqlite")


def _exists(path: str) -> bool:
    return os.path.exists(path) and os.path.getsize(path) > 0


def db_exists(state: str) -> bool:
    """True if this specific state's plan DB is ready to query."""
    return _exists(_state_db_path(state))


def zip_lookup_exists() -> bool:
    return _exists(ZIP_LOOKUP_PATH)


def all_configured_ready() -> bool:
    """True once every state in PLAN_STATES (+ the zip lookup) is built."""
    return zip_lookup_exists() and all(db_exists(s) for s in PLAN_STATES)


def connect(state: str) -> sqlite3.Connection:
    """Read-only connection to one state's plan DB. SQLite opens are cheap;
    one per call keeps threading simple (FastAPI serves across a threadpool)."""
    conn = sqlite3.connect(f"file:{_state_db_path(state)}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def connect_zip_lookup() -> sqlite3.Connection:
    """Read-only connection to the shared ZIP -> county crosswalk."""
    conn = sqlite3.connect(f"file:{ZIP_LOOKUP_PATH}?mode=ro", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def meta(state: str) -> dict | None:
    """This state's meta row, or None if its DB isn't built yet."""
    if not db_exists(state):
        return None
    try:
        conn = connect(state)
        try:
            return {k: v for k, v in conn.execute("SELECT key, value FROM meta")}
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def status() -> dict:
    """Aggregate status across every configured state, for the admin
    /v1/data-version endpoint — individual requests use db_exists(state)
    directly rather than waiting on this global view."""
    if _build_status["state"] == "building":
        return {"state": "building", "error": None}
    if not all_configured_ready():
        return {"state": _build_status["state"], "error": _build_status["error"]}

    plan_rows = rate_rows = benefit_rows = service_area_rows = 0
    loaded_ats = []
    for s in PLAN_STATES:
        m = meta(s) or {}
        plan_rows += int(m.get("plan_rows", 0) or 0)
        rate_rows += int(m.get("rate_rows", 0) or 0)
        benefit_rows += int(m.get("benefit_rows", 0) or 0)
        service_area_rows += int(m.get("service_area_rows", 0) or 0)
        if m.get("loaded_at"):
            loaded_ats.append(m["loaded_at"])
    agg = {
        "plan_year": str(PLAN_YEAR),
        "states": ",".join(sorted(PLAN_STATES)),
        "loaded_at": max(loaded_ats) if loaded_ats else None,
        "plan_rows": str(plan_rows),
        "rate_rows": str(rate_rows),
        "benefit_rows": str(benefit_rows),
        "service_area_rows": str(service_area_rows),
    }
    return {"state": "ready", "meta": agg}


def _run_build(force: bool = False) -> None:
    """force=False (startup): only build whatever's missing, so a partial
    rebuild or a mid-rollout state list doesn't redo existing files. force=
    True (manual/monthly refresh): rebuild everything configured, since the
    yearly PUFs can change for states we already have."""
    with _build_lock:
        _build_status["state"] = "building"
        _build_status["error"] = None
        try:
            if force or not zip_lookup_exists():
                build_zip_lookup_database(ZIP_LOOKUP_PATH)
            targets = list(PLAN_STATES) if force else [s for s in PLAN_STATES if not db_exists(s)]
            if targets:
                build_state_databases(PLAN_DB_DIR, states=targets, plan_year=PLAN_YEAR)
            _build_status["state"] = "ready"
        except Exception as exc:  # noqa: BLE001 — record and surface, don't crash the app
            _build_status["state"] = "error"
            _build_status["error"] = str(exc)


def ensure_populated_async() -> None:
    """Called on startup. If anything's missing, build it in the background
    so the app can start serving health/other endpoints immediately."""
    if all_configured_ready():
        _build_status["state"] = "ready"
        return
    threading.Thread(target=_run_build, name="puf-build", daemon=True).start()


def refresh_async() -> bool:
    """Trigger a full rebuild of every configured state + the zip lookup
    (monthly cron / manual). Returns False if one is already running."""
    if _build_lock.locked():
        return False
    threading.Thread(target=_run_build, kwargs={"force": True}, name="puf-refresh", daemon=True).start()
    return True
