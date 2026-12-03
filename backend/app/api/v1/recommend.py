"""POST /v1/plans/recommend — Top 3 / Top 10 for a household, priced from the
local plan DB. No live CMS calls (doctor/drug coverage status comes later)."""

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.cms.client import get_cms_client
from app.data_pipeline import store
from app.data_pipeline.premiums import Member
from app.data_pipeline.ranking import Prefs, ScoredPlan, Weights, pick_top3, rank
from app.data_pipeline.rating_areas import rating_area_for_county

router = APIRouter()


class MemberIn(BaseModel):
    age: int
    tobacco: bool = False


class WeightsIn(BaseModel):
    cost: float = 45
    sliderFit: float = 35
    niceToHave: float = 10
    quality: float = 10


class RecommendRequest(BaseModel):
    zip: str
    monthly_aptc: float = 0
    members: list[MemberIn]
    deductible_target: float | None = None
    oop_max_target: float | None = None
    deductible_strict: bool = False
    oop_max_strict: bool = False
    weights: WeightsIn | None = None


class PlanOut(BaseModel):
    plan_id: str
    name: str
    issuer_id: str
    metal: str
    plan_type: str | None
    monthly_premium: float
    monthly_premium_full: float
    yearly_cost: float
    deductible: float | None
    moop: float | None
    hsa_eligible: str | None
    score: float


class Top3Out(BaseModel):
    pick: str
    reason: str
    plan: PlanOut


class RecommendResponse(BaseModel):
    rating_area: str
    county: str
    state: str
    monthly_aptc: float
    priced: int
    removed: int
    top3: list[Top3Out]
    top10: list[PlanOut]


def _to_out(p: ScoredPlan) -> PlanOut:
    return PlanOut(**p.__dict__)


@router.post("/plans/recommend", response_model=RecommendResponse)
async def recommend(req: RecommendRequest) -> RecommendResponse:
    if not store.db_exists():
        raise HTTPException(status_code=503, detail="Plan data is still loading. Try again shortly.")
    if not req.members:
        raise HTTPException(status_code=422, detail="At least one household member is required.")

    # ZIP -> county (CMS, cached) -> rating area.
    try:
        raw = await get_cms_client().get(f"/counties/by/zip/{req.zip}")
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="ZIP lookup is unavailable right now.")
    counties = raw.get("counties") if isinstance(raw, dict) else None
    if not counties:
        raise HTTPException(status_code=404, detail="ZIP code not recognized.")
    county = counties[0]  # TODO: a ZIP can span counties/areas — may prompt the user later
    state = county.get("state", "")
    rating_area = rating_area_for_county(state, county.get("name", ""))
    if rating_area is None:
        raise HTTPException(
            status_code=400,
            detail=f"Plan pricing isn't available for {county.get('name', 'this area')} yet (Texas only for now).",
        )

    w = req.weights or WeightsIn()
    prefs = Prefs(
        deductible_target=req.deductible_target,
        oop_max_target=req.oop_max_target,
        deductible_strict=req.deductible_strict,
        oop_max_strict=req.oop_max_strict,
        weights=Weights(cost=w.cost, sliderFit=w.sliderFit, niceToHave=w.niceToHave, quality=w.quality),
    )
    members = [Member(age=m.age, tobacco=m.tobacco) for m in req.members]

    conn = store.connect()
    try:
        ranked, removed = rank(conn, rating_area, members, req.monthly_aptc, prefs)
    finally:
        conn.close()

    if not ranked:
        raise HTTPException(status_code=404, detail="No plans found for this area.")

    top3 = [Top3Out(pick=pid, reason=reason, plan=_to_out(p)) for pid, reason, p in pick_top3(ranked)]
    return RecommendResponse(
        rating_area=rating_area,
        county=county.get("name", ""),
        state=state,
        monthly_aptc=req.monthly_aptc,
        priced=len(ranked),
        removed=removed,
        top3=top3,
        top10=[_to_out(p) for p in ranked[:10]],
    )
