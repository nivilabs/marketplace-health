"""Plan-data endpoints backed by the local SQLite (no live CMS calls).

For now: data-version, a sample listing for verification, and a protected
refresh trigger. The real POST /v1/plans/recommend (ranking) lands once
premium computation is built.
"""

import os

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel

from app.data_pipeline import store

router = APIRouter()


class DataVersion(BaseModel):
    state: str  # loading | ready | error | unknown
    plan_year: str | None = None
    states: str | None = None
    loaded_at: str | None = None
    plan_rows: str | None = None
    rate_rows: str | None = None
    benefit_rows: str | None = None
    error: str | None = None


@router.get("/data-version", response_model=DataVersion)
def data_version() -> DataVersion:
    st = store.status()
    m = st.get("meta") or {}
    state = "ready" if st["state"] == "ready" else st["state"]
    return DataVersion(
        state="loading" if state == "building" else state,
        plan_year=m.get("plan_year"),
        states=m.get("states"),
        loaded_at=m.get("loaded_at"),
        plan_rows=m.get("plan_rows"),
        rate_rows=m.get("rate_rows"),
        benefit_rows=m.get("benefit_rows"),
        error=st.get("error"),
    )


class PlanSummary(BaseModel):
    plan_id: str
    plan_marketing_name: str
    plan_type: str | None
    metal_level: str | None
    deductible_individual: float | None
    moop_individual: float | None
    hsa_eligible: str | None


@router.get("/plans/sample", response_model=list[PlanSummary])
def plans_sample(
    state: str = Query("TX", pattern=r"^[A-Z]{2}$"),
    metal: str | None = None,
    limit: int = Query(10, ge=1, le=100),
) -> list[PlanSummary]:
    """Verification endpoint — proves plan data is queryable from SQLite.
    Returns standard (non-CSR-variant) plans for a state/metal."""
    if not store.db_exists(state):
        raise HTTPException(status_code=503, detail="Plan data is still loading. Try again shortly.")

    sql = (
        "SELECT plan_id, plan_marketing_name, plan_type, metal_level, "
        "deductible_individual, moop_individual, hsa_eligible FROM plans "
        "WHERE state = ? AND csr_variation_type LIKE '%Standard%'"
    )
    params: list = [state]
    if metal:
        sql += " AND metal_level = ?"
        params.append(metal)
    sql += " ORDER BY deductible_individual LIMIT ?"
    params.append(limit)

    conn = store.connect(state)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [PlanSummary(**dict(r)) for r in rows]


@router.post("/data/refresh")
def data_refresh(x_refresh_token: str = Header(default="")) -> dict:
    """Trigger a rebuild of the plan DB (monthly cron / manual). Guarded by a
    shared token in env DATA_REFRESH_TOKEN; disabled if that's unset."""
    expected = os.environ.get("DATA_REFRESH_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="Refresh is not configured.")
    if x_refresh_token != expected:
        raise HTTPException(status_code=401, detail="Invalid refresh token.")
    started = store.refresh_async()
    return {"started": started, "status": store.status()["state"]}
