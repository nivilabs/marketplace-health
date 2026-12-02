import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import start

app = FastAPI(title="Marketplace Health Plan Finder API")

# No accounts, no user database — CORS is the only access control needed here.
# See CLAUDE.md: backend holds no personal data, only public plan/routing data.
allowed_origins = os.environ.get(
    "ALLOWED_ORIGINS",
    "https://marketplace-health.pages.dev,https://planfinder.nivilabs.ai",
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"http://localhost:\d+",
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(start.router, prefix="/v1", tags=["start"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}
