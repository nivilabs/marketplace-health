"""Server version, surfaced via GET /version and shown on the frontend's About screen.

Human-owned semver base — bump for a real minor/major release. The deploy
workflow (.github/workflows/backend_deploy.yml) appends a monotonic build
number (git commit count) and sets SERVER_VERSION/SERVER_BUILD_DATE env
vars, so /version reflects exactly what's running. Local dev (no env vars
set) shows the bare base. Mirrors calendar-ocr's backend/server/api/v1/system.py.
"""

import os

_SERVER_VERSION_BASE = "0.1.0"

SERVER_VERSION = os.environ.get("SERVER_VERSION", _SERVER_VERSION_BASE)
SERVER_BUILD_DATE = os.environ.get("SERVER_BUILD_DATE", "dev")
