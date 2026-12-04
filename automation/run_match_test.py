"""One-command runner for the state match-test gate (backend/tests/match_test.py).

Builds a scratch local PUF SQLite for the requested states, points
match_test.py at it, runs it against live CMS Window Shop, then deletes the
scratch DB. This is the gate a state must pass before it's added to
app.data.zip_lookup.LAUNCHED_STATES and load_puf.DEFAULT_STATES.

Usage (from repo root):
  python automation/run_match_test.py                 # all launched states
  python automation/run_match_test.py --states TX,FL
  python automation/run_match_test.py --states GA      # gate a new state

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

    if args.states:
        states = [s.strip().upper() for s in args.states.split(",")]
    else:
        sys.path.insert(0, str(BACKEND_DIR))
        from app.data.zip_lookup import LAUNCHED_STATES  # noqa: E402
        states = sorted(LAUNCHED_STATES)

    cms_api_key = _load_cms_api_key()

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "match_test.sqlite"
        print(f"Building scratch DB for {','.join(states)}...")
        subprocess.run(
            [sys.executable, "-m", "app.data_pipeline.load_puf",
             "--states", ",".join(states), "--plan-year", str(args.plan_year), "--out", str(db_path)],
            cwd=BACKEND_DIR, check=True,
        )

        print(f"\nRunning match-test gate for {','.join(states)}...\n")
        result = subprocess.run(
            [sys.executable, "-m", "tests.match_test"],
            cwd=BACKEND_DIR,
            env={**os.environ, "CMS_API_KEY": cms_api_key, "PLAN_DB_PATH": str(db_path),
                 "MATCH_TEST_STATES": ",".join(states)},
        )
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())
