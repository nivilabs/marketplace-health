"""POST /v1/plans/recommend — Top 3 / Top 10 for a household, priced from the
local plan DB. No live CMS calls (doctor/drug coverage status comes later)."""

import asyncio

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.cms.client import get_cms_client
from app.cms.coverage import drug_coverage, provider_coverage
from app.data_pipeline import store
from app.data_pipeline.premiums import Member
from app.data_pipeline.ranking import Prefs, ScoredPlan, Weights, pick_top3, rank
from app.data_pipeline.rating_areas import rating_area_for_county

router = APIRouter()


class MemberIn(BaseModel):
    age: int
    tobacco: bool = False


class CodedPick(BaseModel):
    code: str  # NPI (doctor) or RxCUI (medicine)
    name: str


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
    care_level: str = "medium"
    metal_levels: list[str] | None = None
    weights: WeightsIn | None = None
    doctors: list[CodedPick] = []
    medicines: list[CodedPick] = []
    match_doctors: bool = False  # hard-filter to plans covering every doctor
    match_medicines: bool = False  # hard-filter to plans covering every medicine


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
    # {NPI/RxCUI: Covered|GenericCovered|NotCovered|DataNotProvided}. Empty when
    # the household entered no doctors/medicines.
    doctor_coverage: dict[str, str] = {}
    drug_coverage: dict[str, str] = {}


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
    removed_coverage: int  # plans dropped for not covering a must-match doctor/medicine
    enroll_url: str
    doctors: list[CodedPick]  # echoed back so the UI can label coverage rows
    medicines: list[CodedPick]
    top3: list[Top3Out]
    top10: list[PlanOut]
    all_plans: list[PlanOut]  # full ranked list for the "show all" view


# To enroll WITH the premium tax credit you must go through the Marketplace —
# signing up directly with the insurer can forfeit the APTC. Research links
# (brochure/SBC/formulary/network) point at the insurer's own documents; this
# is the one "go enroll" path.
ENROLL_URL = "https://www.healthcare.gov/"

_DOC_FIELDS = ("brochure_url", "benefits_url", "formulary_url", "network_url")


def _to_out(
    p: ScoredPlan,
    doc_cov: dict[tuple[str, str], str],
    drug_cov: dict[tuple[str, str], str],
    npis: list[str],
    rxcuis: list[str],
) -> PlanOut:
    s = p.standard_component_id
    return PlanOut(
        **p.__dict__,
        doctor_coverage={n: doc_cov.get((s, n), "DataNotProvided") for n in npis},
        drug_coverage={r: drug_cov.get((s, r), "DataNotProvided") for r in rxcuis},
    )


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
        care_level=req.care_level,
        metal_levels=req.metal_levels,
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

    year = (store.meta() or {}).get("plan_year", "2027")
    npis = [d.code for d in req.doctors if d.code]
    rxcuis = [m.code for m in req.medicines if m.code]

    # Hard-filter: when the household asked to match doctors/medicines, drop any
    # plan that doesn't cover every one of them. Needs coverage for ALL ranked
    # plans, so check before picking Top 3/10. (CLAUDE.md ranking rule 1.)
    doc_cov: dict[tuple[str, str], str] = {}
    drug_cov: dict[tuple[str, str], str] = {}
    filter_doc = req.match_doctors and bool(npis)
    filter_drug = req.match_medicines and bool(rxcuis)
    removed_coverage = 0

    if filter_doc or filter_drug:
        all_scids = [p.standard_component_id for p in ranked]
        if filter_doc:
            doc_cov = await provider_coverage(npis, all_scids, year)
        if filter_drug:
            drug_cov = await drug_coverage(rxcuis, all_scids, year)

        # Remove a plan only when a must-match doctor/medicine is EXPLICITLY
        # NotCovered. DataNotProvided means the issuer didn't submit network/
        # formulary data to CMS (very common — often 150+/165 plans); those are
        # kept and shown as "unknown", matching HealthCare.gov. Filtering on
        # unknown would wrongly drop nearly every plan.
        def keeps(p: ScoredPlan) -> bool:
            s = p.standard_component_id
            if filter_doc and any(doc_cov.get((s, n)) == "NotCovered" for n in npis):
                return False
            if filter_drug and any(drug_cov.get((s, r)) == "NotCovered" for r in rxcuis):
                return False
            return True

        kept = [p for p in ranked if keeps(p)]
        removed_coverage = len(ranked) - len(kept)
        ranked = kept

    if not ranked:
        raise HTTPException(
            status_code=404,
            detail="No plans cover everyone's must-match doctors and medicines. Try turning off a match toggle.",
        )

    top3_pairs = pick_top3(ranked)

    # Plans we'll actually show (Top 10 + any Top-3 pick outside it). Same
    # ScoredPlan objects back both views.
    shown: dict[str, ScoredPlan] = {p.plan_id: p for p in ranked[:10]}
    for _pid, _reason, p in top3_pairs:
        shown[p.plan_id] = p
    shown_scids = [p.standard_component_id for p in shown.values()]

    await _attach_docs(list(shown.values()), year)

    # Coverage for display. If we filtered, we already have it for every plan
    # (incl. the shown ones). Otherwise fetch just the shown plans so the UI can
    # show ✓/✗/unknown without checking the whole list.
    if npis and not filter_doc:
        doc_cov = await provider_coverage(npis, shown_scids, year)
    if rxcuis and not filter_drug:
        drug_cov = await drug_coverage(rxcuis, shown_scids, year)

    def out(p: ScoredPlan) -> PlanOut:
        return _to_out(p, doc_cov, drug_cov, npis, rxcuis)

    top3 = [Top3Out(pick=pid, reason=reason, plan=out(p)) for pid, reason, p in top3_pairs]
    return RecommendResponse(
        rating_area=rating_area,
        county=county.get("name", ""),
        state=state,
        monthly_aptc=req.monthly_aptc,
        priced=len(ranked),
        removed=removed,
        removed_coverage=removed_coverage,
        enroll_url=ENROLL_URL,
        doctors=req.doctors,
        medicines=req.medicines,
        top3=top3,
        top10=[out(p) for p in ranked[:10]],
        all_plans=[out(p) for p in ranked],
    )
