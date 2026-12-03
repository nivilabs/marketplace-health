import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import profiles, start, typeahead
from app.version import SERVER_BUILD_DATE, SERVER_VERSION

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
app.include_router(profiles.router, prefix="/v1", tags=["profiles"])
app.include_router(typeahead.router, prefix="/v1", tags=["typeahead"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/version")
def version() -> dict[str, str]:
    return {"version": SERVER_VERSION, "build_date": SERVER_BUILD_DATE}
