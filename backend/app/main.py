import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import compare, plans, profiles, recommend, start, typeahead
from app.data_pipeline import store
from app.version import SERVER_BUILD_DATE, SERVER_VERSION


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Build the plan DB in the background if it's missing, so the app starts
    # serving immediately and plan endpoints report "loading" until ready.
    store.ensure_populated_async()
    yield


app = FastAPI(title="Marketplace Health Plan Finder API", lifespan=lifespan)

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
app.include_router(plans.router, prefix="/v1", tags=["plans"])
app.include_router(recommend.router, prefix="/v1", tags=["recommend"])
app.include_router(compare.router, prefix="/v1", tags=["compare"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/version")
def version() -> dict[str, str]:
    return {"version": SERVER_VERSION, "build_date": SERVER_BUILD_DATE}
