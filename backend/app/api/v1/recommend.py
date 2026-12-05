"""POST /v1/plans/recommend — Top 3 / Top 10 for a household, priced from the
local plan DB. No live CMS calls (doctor/drug coverage status comes later)."""

import asyncio

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.cms.client import get_cms_client
from app.cms.plan_search import coverage_sets, covered_combined, drug_ingredient_rxcuis
from app.data_pipeline import store, zip_county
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
    # CSR level from the user's eligibility notice: "73"/"87"/"94" (AV-level
    # Silver variants) or "limited"/"zero" (AI/AN). None = standard Silver.
    csr_level: str | None = None
    weights: WeightsIn | None = None
    doctors: list[CodedPick] = []
    medicines: list[CodedPick] = []
    match_doctors: bool = False  # hard-filter to plans covering every doctor
    match_medicines: bool = False  # hard-filter to plans covering every medicine


class PlanOut(BaseModel):
    plan_id: str
    name: str
    issuer_id: str
    issuer_name: str | None
    metal: str
    plan_type: str | None
    monthly_premium: float
    monthly_premium_full: float
    yearly_cost: float
    deductible: float | None
    # Set only when this plan's drug deductible is tracked separately from
    # medical and differs from `deductible` — see ranking.ScoredPlan.
    drug_deductible: float | None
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
    cov_sets: dict[str, set[str]],
    npis: list[str],
    rxcuis: list[str],
) -> PlanOut:
    # Covered iff the plan is in that item's /plans/search set. If an item's set
    # is EMPTY across all plans, that's a CMS data/RxCUI-resolution gap (common
    # for specific-strength drug codes that formularies list under a different
    # RxCUI) — mark "DataNotProvided" (unknown), never a wrong "NotCovered".
    s = p.standard_component_id

    def status(code: str) -> str:
        covset = cov_sets.get(code)
        if not covset:
            return "DataNotProvided"
        return "Covered" if s in covset else "NotCovered"

    return PlanOut(
        **p.__dict__,
        doctor_coverage={n: status(n) for n in npis},
        drug_coverage={r: status(r) for r in rxcuis},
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


def _covered_count(scid: str, cov_sets: dict[str, set[str]], codes: list[str]) -> int:
    return sum(1 for c in codes if scid in cov_sets.get(c, ()))


def _coverage_top3(
    ranked: list[ScoredPlan], cov_sets: dict[str, set[str]], codes: list[str]
) -> list[tuple[str, str, ScoredPlan]]:
    """Top 3 when the user listed doctors/meds: a coverage hero, cheapest, and
    best protection. `ranked` is cost-sorted (ranked[0] = cheapest net premium)."""
    n_known = sum(1 for c in codes if cov_sets.get(c))  # items we actually have data for
    picks: list[tuple[str, str, ScoredPlan]] = []
    used: set[str] = set()

    # Hero: keeps the most of your doctors+meds; ties broken by lowest premium.
    hero = max(
        ranked,
        key=lambda p: (_covered_count(p.standard_component_id, cov_sets, codes), -p.monthly_premium),
    )
    kept = _covered_count(hero.standard_component_id, cov_sets, codes)
    reason = (
        f"Keeps all {n_known} of your doctors & medicines — lowest price among them."
        if kept >= n_known and n_known > 0
        else f"Keeps {kept} of {n_known} of your doctors & medicines at the lowest price."
    )
    picks.append(("best_match", reason, hero))
    used.add(hero.plan_id)

    cheapest = next((p for p in ranked if p.plan_id not in used), None)
    if cheapest:
        picks.append(("lowest_cost", f"Lowest monthly premium — ${cheapest.monthly_premium:.0f}/mo.", cheapest))
        used.add(cheapest.plan_id)

    # "Best protection" means lowest worst-case AT the same price point, not the
    # lowest MOOP in the whole market — a $988/mo Gold plan isn't "protection"
    # next to two $0/mo picks, it's just a different, far costlier plan. Restrict
    # to plans tied with the cheapest net premium; only widen the search if none
    # are left there.
    floor_premium = cheapest.monthly_premium if cheapest else min((p.monthly_premium for p in ranked), default=None)
    protection_pool = [
        p for p in ranked if p.plan_id not in used and p.moop is not None and p.monthly_premium == floor_premium
    ]
    if not protection_pool:
        protection_pool = [p for p in ranked if p.plan_id not in used and p.moop is not None]
    protection = min(protection_pool, key=lambda p: p.moop, default=None)
    if protection:
        picks.append(
            ("best_protection", f"Lowest worst case - ${protection.moop:,.0f} out-of-pocket max.", protection)
        )
    return picks


@router.post("/plans/recommend", response_model=RecommendResponse)
async def recommend(req: RecommendRequest) -> RecommendResponse:
    if not req.members:
        raise HTTPException(status_code=422, detail="At least one household member is required.")

    # ZIP -> county: local Census crosswalk first (keyless, no CMS dependency
    # on the core pricing path — this request would otherwise fail the moment
    # the CMS API key lapses), falling back to the live CMS lookup only if a
    # ZIP somehow isn't in our table.
    local = None
    if store.zip_lookup_exists():
        local_conn = store.connect_zip_lookup()
        try:
            local = zip_county.lookup_zip(local_conn, req.zip)
        finally:
            local_conn.close()

    if local:
        county = {"name": local["county_name"], "fips": local["fips"]}
        state = local["state"]
    else:
        try:
            raw = await get_cms_client().get(f"/counties/by/zip/{req.zip}")
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="ZIP lookup is unavailable right now.")
        counties = raw.get("counties") if isinstance(raw, dict) else None
        if not counties:
            raise HTTPException(status_code=404, detail="ZIP code not recognized.")
        county = counties[0]  # TODO: a ZIP can span counties/areas — may prompt the user later
        state = county.get("state", "")
    rating_area = rating_area_for_county(state, county.get("name", ""), req.zip)
    if rating_area is None:
        raise HTTPException(
            status_code=400,
            detail=f"Plan pricing isn't available for {county.get('name', 'this area')} yet (Texas only for now).",
        )
    # Each state has its own plan DB now (see store.py) — it can be mid-build
    # even when other states are long since ready.
    if not store.db_exists(state):
        raise HTTPException(status_code=503, detail="Plan data is still loading. Try again shortly.")

    w = req.weights or WeightsIn()
    prefs = Prefs(
        deductible_target=req.deductible_target,
        oop_max_target=req.oop_max_target,
        deductible_strict=req.deductible_strict,
        oop_max_strict=req.oop_max_strict,
        care_level=req.care_level,
        metal_levels=req.metal_levels,
        weights=Weights(cost=w.cost, sliderFit=w.sliderFit, niceToHave=w.niceToHave, quality=w.quality),
        csr_level=req.csr_level,
    )
    members = [Member(age=m.age, tobacco=m.tobacco) for m in req.members]

    conn = store.connect(state)
    try:
        ranked, removed = rank(
            conn, state, rating_area, members, req.monthly_aptc, prefs, county.get("fips")
        )
    finally:
        conn.close()

    if not ranked:
        raise HTTPException(status_code=404, detail="No plans found for this area.")

    year = str(store.PLAN_YEAR)
    npis = [d.code for d in req.doctors if d.code]
    rxcuis = [m.code for m in req.medicines if m.code]

    # Coverage via CMS /plans/search (the Window Shop engine): one search per
    # doctor/medicine gives the set of plans that cover it. A plan "keeps" an
    # item iff it's in that item's set; a must-match requires membership in every
    # required set (strict AND — plans that definitely cover everyone).
    # Expand each medicine to its ingredient's RxCUI forms so coverage is checked
    # at the molecule level (keyed back to the picked RxCUI for the ✓/✗ marks).
    med_forms: dict[str, list[str]] = {}
    for m in req.medicines:
        if m.code:
            forms = await drug_ingredient_rxcuis(m.name)
            med_forms[m.code] = forms or [m.code]
    all_drug_forms = sorted({f for forms in med_forms.values() for f in forms})

    cov_sets: dict[str, set[str]] = {}
    if npis or med_forms:
        place = {"countyfips": county.get("fips", ""), "state": state, "zipcode": req.zip}
        ages = [m.age for m in req.members]
        try:
            cov_sets = await coverage_sets(place, ages, int(year), npis, med_forms)
        except Exception:  # noqa: BLE001 — matching is best-effort; fall back to no coverage data
            cov_sets = {}

    filter_doc = req.match_doctors and bool(npis)
    filter_drug = req.match_medicines and bool(rxcuis)
    removed_coverage = 0

    if filter_doc or filter_drug:
        # Match HealthCare.gov's checkbox filter exactly: ONE combined
        # /plans/search (OR within a type, AND across types). This fixes the old
        # per-item intersection, which (a) AND-ed multiple doctors so "keep both"
        # returned far fewer than the site's "covers either", and (b) collapsed
        # to zero when a drug's RxCUI resolved to no formulary.
        place = {"countyfips": county.get("fips", ""), "state": state, "zipcode": req.zip}
        ages = [m.age for m in req.members]
        try:
            covered = await covered_combined(
                place, ages, int(year),
                npis if filter_doc else [],
                all_drug_forms if filter_drug else [],
            )
        except Exception:  # noqa: BLE001 — on failure, don't wrongly hide everything
            covered = None
        if covered:
            kept = [p for p in ranked if p.standard_component_id in covered]
            removed_coverage = len(ranked) - len(kept)
            ranked = kept

    if not ranked:
        raise HTTPException(
            status_code=404,
            detail="No plans cover your doctors and medicines. Try turning off a match toggle.",
        )

    # Build the Top 3. When the household entered doctors/medicines, make the
    # hero pick coverage-aware: the cheapest plan that keeps the MOST of them —
    # directly answering "which affordable plan keeps my doctors & meds?" rather
    # than a hard AND filter that one narrowly-covered drug could collapse.
    codes = npis + rxcuis
    if codes and cov_sets:
        top3_pairs = _coverage_top3(ranked, cov_sets, codes)
    else:
        top3_pairs = pick_top3(ranked)

    # Fetch doc links (brochure/formulary/network) for EVERY ranked plan, not
    # just the Top 10/3 — `all_plans` below already returns the full list for
    # the frontend's "Show all N plans" toggle, so only eagerly fetching the
    # first 10 left every other row's plan name a dead (non-clickable) link
    # once a user expanded past Top 10. The CMS client underneath already
    # throttles, 24h-caches per scid+year, and merges duplicate in-flight
    # calls, so this is the same safe, bounded pattern the client was built
    # for (see design.md "Handling the API rate limit") — just applied to
    # the full ranked list instead of an artificial top-10 cutoff.
    await _attach_docs(ranked, year)

    def out(p: ScoredPlan) -> PlanOut:
        return _to_out(p, cov_sets, npis, rxcuis)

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
