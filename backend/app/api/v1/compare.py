"""POST /v1/plans/compare — a Summary of Benefits & Coverage style comparison
grid for a few plans the user picked from their Top 10.

Returns the standardized SBC "Common Medical Events" rows (same questions for
every plan) with each plan's copay/coinsurance, plus plan-level figures
(deductible, out-of-pocket max) straight from the plan DB. Premium isn't
recomputed here — the frontend already holds it from /plans/recommend.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.data_pipeline import store
from app.data_pipeline.load_puf import SBC_BENEFITS

router = APIRouter()

MAX_PLANS = 3


class CompareRequest(BaseModel):
    # Variant-level plan ids (as returned in PlanOut.plan_id). The 14-char
    # standard component id is the prefix before the "-NN" variant suffix.
    plan_ids: list[str]
    # Each state has its own plan DB now (see store.py) — plan ids alone
    # don't say which file to look in, so the caller sends the state from
    # the RecommendResponse these plans came from.
    state: str


class BenefitRow(BaseModel):
    name: str  # canonical CMS BenefitName (stable key)
    label: str  # human label for the row


class PlanCompare(BaseModel):
    plan_id: str
    standard_component_id: str
    name: str
    issuer_name: str | None
    metal: str
    plan_type: str | None
    deductible: float | None
    drug_deductible: float | None  # set only when tracked separately from medical
    moop: float | None
    moop_family: float | None
    # benefit_name -> display string ("$35", "50% after deductible",
    # "Not covered", or "—" when CMS didn't publish it).
    cells: dict[str, str]


class CompareResponse(BaseModel):
    benefits: list[BenefitRow]  # ordered SBC rows (the sticky question column)
    plans: list[PlanCompare]


def _scid(plan_id: str) -> str:
    """Standard component id = plan id without its "-NN" variant suffix."""
    return plan_id.rsplit("-", 1)[0] if "-" in plan_id else plan_id


def _display(copay: str | None, coinsurance: str | None, covered: str | None) -> str:
    """Fold a benefit's raw PUF cost-sharing into one short display string."""
    if covered and covered.strip().lower() not in ("covered", ""):
        return "Not covered"
    parts: list[str] = []
    for raw in (copay, coinsurance):
        if not raw:
            continue
        # "$35.00" -> "$35"; "$950.00 Copay after deductible" -> "$950 after deductible";
        # "50.00% Coinsurance after deductible" -> "50% after deductible".
        s = raw.replace("Copay", "").replace("Coinsurance", "")
        s = s.replace(".00%", "%").replace(".00", "")
        s = " ".join(s.split())  # collapse whitespace left by the removals
        parts.append(s)
    return " + ".join(parts) if parts else "—"


@router.post("/plans/compare", response_model=CompareResponse)
def compare(req: CompareRequest) -> CompareResponse:
    if not store.db_exists(req.state):
        raise HTTPException(status_code=503, detail="Plan data is still loading. Try again shortly.")
    ids = list(dict.fromkeys(req.plan_ids))  # de-dupe, keep order
    if not 2 <= len(ids) <= MAX_PLANS:
        raise HTTPException(status_code=422, detail=f"Pick 2 to {MAX_PLANS} plans to compare.")

    # Ordered benefit rows come from the single source of truth in the loader.
    ordered = sorted(SBC_BENEFITS.items(), key=lambda kv: kv[1][1])
    benefit_rows = [BenefitRow(name=n, label=label) for n, (label, _o) in ordered]

    conn = store.connect(req.state)
    try:
        plans: list[PlanCompare] = []
        for pid in ids:
            scid = _scid(pid)
            # Standard, ON-exchange variant only (not ORDER-BY-absent any-row)
            # — a scid has up to 7 CSR-variant rows with different
            # deductible/MOOP, plus a separate Off-Exchange row, so without
            # this filter the query could nondeterministically return a CSR
            # or off-exchange row's numbers.
            prow = conn.execute(
                "SELECT plan_marketing_name, issuer_name, metal_level, plan_type, deductible_individual, "
                "deductible_drug_individual, moop_individual, moop_family FROM plans "
                "WHERE standard_component_id = ? AND csr_variation_type LIKE '%Standard%On Exchange%' LIMIT 1",
                (scid,),
            ).fetchone()
            if prow is None:
                raise HTTPException(status_code=404, detail=f"Plan {pid} not found.")

            brows = conn.execute(
                "SELECT benefit_name, copay, coinsurance, covered FROM benefits "
                "WHERE standard_component_id = ?",
                (scid,),
            ).fetchall()
            by_name = {r["benefit_name"]: r for r in brows}
            cells = {
                n: (
                    _display(by_name[n]["copay"], by_name[n]["coinsurance"], by_name[n]["covered"])
                    if n in by_name
                    else "—"
                )
                for n in SBC_BENEFITS
            }
            plans.append(
                PlanCompare(
                    plan_id=pid,
                    standard_component_id=scid,
                    name=prow["plan_marketing_name"],
                    issuer_name=prow["issuer_name"],
                    metal=prow["metal_level"],
                    plan_type=prow["plan_type"],
                    deductible=prow["deductible_individual"],
                    drug_deductible=prow["deductible_drug_individual"],
                    moop=prow["moop_individual"],
                    moop_family=prow["moop_family"],
                    cells=cells,
                )
            )
    finally:
        conn.close()

    return CompareResponse(benefits=benefit_rows, plans=plans)
