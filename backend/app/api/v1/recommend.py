"""POST /v1/plans/recommend — Top 3 / Top 10 for a household, priced from the
local plan DB. No live CMS calls (doctor/drug coverage status comes later)."""

import asyncio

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
    moop_family: float | None
    hsa_eligible: str | None
    score: float
    # Research document links (insurer's own files, via the CMS API).
    brochure_url: str | None = None
    benefits_url: str | None = None
    formulary_url: str | None = None
    network_url: str | None = None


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
    enroll_url: str
    top3: list[Top3Out]
    top10: list[PlanOut]


# To enroll WITH the premium tax credit you must go through the Marketplace —
# signing up directly with the insurer can forfeit the APTC. Research links
# (brochure/SBC/formulary/network) point at the insurer's own documents; this
# is the one "go enroll" path.
ENROLL_URL = "https://www.healthcare.gov/"

_DOC_FIELDS = ("brochure_url", "benefits_url", "formulary_url", "network_url")


def _to_out(p: ScoredPlan) -> PlanOut:
    return PlanOut(**p.__dict__)


async def _attach_docs(plans: list[ScoredPlan], year: str) -> None:
    """Best-effort: fetch each shown plan's document URLs from the CMS API
    (throttled + 24h-cached). Failures just leave the links empty."""
    by_scid: dict[str, list[ScoredPlan]] = {}
    for p in plans:
        by_scid.setdefault(p.standard_component_id, []).append(p)

    async def fetch(scid: str):
        try:
            raw = await get_cms_client().get(f"/plans/{scid}", {"year": year})
        except Exception:  # noqa: BLE001 — links are optional
            return scid, {}
        detail = raw.get("plan", raw) if isinstance(raw, dict) else {}
        return scid, {k: detail.get(k) for k in _DOC_FIELDS}

    for scid, docs in await asyncio.gather(*(fetch(s) for s in by_scid)):
        for sp in by_scid[scid]:
            for k in _DOC_FIELDS:
                # Don't overwrite a value we already have (e.g. formulary_url
                # from the DB) with a missing CMS field.
                if docs.get(k):
                    setattr(sp, k, docs.get(k))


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

    top3_pairs = pick_top3(ranked)

    # Fetch document links for just the plans we'll show (Top 10 + any Top-3
    # pick outside it). Same ScoredPlan objects back the top3 and top10 views,
    # so attaching once updates both.
    shown: dict[str, ScoredPlan] = {p.plan_id: p for p in ranked[:10]}
    for _pid, _reason, p in top3_pairs:
        shown[p.plan_id] = p
    year = (store.meta() or {}).get("plan_year", "2027")
    await _attach_docs(list(shown.values()), year)

    top3 = [Top3Out(pick=pid, reason=reason, plan=_to_out(p)) for pid, reason, p in top3_pairs]
    return RecommendResponse(
        rating_area=rating_area,
        county=county.get("name", ""),
        state=state,
        monthly_aptc=req.monthly_aptc,
        priced=len(ranked),
        removed=removed,
        enroll_url=ENROLL_URL,
        top3=top3,
        top10=[_to_out(p) for p in ranked[:10]],
    )
