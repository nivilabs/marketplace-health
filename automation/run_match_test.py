"""One-command runner for the state match-test gate (backend/tests/match_test.py).

Builds a scratch local PUF SQLite for the requested federal-platform states,
points match_test.py at it, and runs it against live CMS Window Shop. States
that run their own exchange (match_test.SBM_STATES) have no PUF data to build
— they get match_test's link-out check instead, no DB needed. Prints a
per-state PASS/FAIL summary and deletes the scratch DB when done.

Usage (from repo root):
  python automation/run_match_test.py                 # every known state
  python automation/run_match_test.py --states TX,FL
  python automation/run_match_test.py --states GA      # SBM link-out check only
  python automation/run_match_test.py --states TX,GA   # mix of both kinds

CMS_API_KEY is read from the environment, or from backend/.env /
repo-root .env if not set (local-dev convenience; never commit that key).
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"


def _load_cms_api_key() -> str:
    key = os.environ.get("CMS_API_KEY")
    if key:
        return key
    for env_file in (BACKEND_DIR / ".env", REPO_ROOT / ".env"):
        if env_file.exists():
            m = re.search(r"^CMS_API_KEY=(.+)$", env_file.read_text(encoding="utf-8"), re.MULTILINE)
            if m:
                return m.group(1).strip()
    sys.exit("Set CMS_API_KEY, or put it in backend/.env or .env.")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", help="Comma-separated state codes (default: all launched states)")
    ap.add_argument("--plan-year", type=int, default=2027)
    args = ap.parse_args()

    sys.path.insert(0, str(BACKEND_DIR))
    from tests.match_test import ALL_STATES, STATE_HOUSEHOLDS  # noqa: E402

    if args.states:
        states = [s.strip().upper() for s in args.states.split(",")]
    else:
        states = ALL_STATES

    priced_states = [s for s in states if s in STATE_HOUSEHOLDS]
    cms_api_key = _load_cms_api_key()
    base_env = {**os.environ, "CMS_API_KEY": cms_api_key, "MATCH_TEST_STATES": ",".join(states)}

    if not priced_states:
        print("No federal-platform states requested; running link-out checks only...\n")
        result = subprocess.run([sys.executable, "-m", "tests.match_test"], cwd=BACKEND_DIR, env=base_env)
        return result.returncode

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "match_test.sqlite"
        print(f"Building scratch DB for {','.join(priced_states)}...")
        subprocess.run(
            [sys.executable, "-m", "app.data_pipeline.load_puf",
             "--states", ",".join(priced_states), "--plan-year", str(args.plan_year), "--out", str(db_path)],
            cwd=BACKEND_DIR, check=True,
        )

        print(f"\nRunning match-test gate for {','.join(states)}...\n")
        result = subprocess.run(
            [sys.executable, "-m", "tests.match_test"],
            cwd=BACKEND_DIR,
            env={**base_env, "PLAN_DB_PATH": str(db_path)},
        )
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())
