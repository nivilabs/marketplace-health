"""Rank plans for a household: price every plan from the local DB, score
against the user's preferences, pick Top 3 / Top 10.

Cost scoring uses yearly cost = 12 × net premium + expected out-of-pocket for
the household's care level, capped at the OOP max (design.md rule 2). The
expected-OOP term is what separates plans once a large tax credit zeroes many
premiums to $0 — a Gold plan ($1.5k deductible) then beats a Bronze ($7.5k)
even though both cost $0/mo. Two score components remain placeholders until
their data lands: nice-to-have coverage (live doctor/drug checks) and quality
(CMS star-rating PUF) — both a neutral 50 for now.
"""

import sqlite3
from dataclasses import dataclass, field

from app.data_pipeline.premiums import Member, age_band, net_premium

NEUTRAL = 50.0  # placeholder score for not-yet-implemented components

# Estimated annual in-network allowed spend for the household, by expected care
# level. Rough but transparent — enough to separate plans by what you'd actually
# pay, not actuarially exact. design.md: "expected out-of-pocket for the care level".
CARE_BILLED = {"low": 3_000.0, "medium": 12_000.0, "high": 45_000.0}

# Representative coinsurance after the deductible, by metal (≈ 1 − actuarial
# value). Used only for the expected-OOP estimate, not shown to users.
_COINS_BY_METAL = {"Bronze": 0.40, "Expanded Bronze": 0.40, "Silver": 0.30, "Gold": 0.20, "Platinum": 0.10}


def expected_oop(deductible: float | None, moop: float | None, metal: str | None, billed: float) -> float:
    """Estimate what the household pays out of pocket on `billed` allowed spend:
    full price up to the deductible, then coinsurance, capped at the OOP max."""
    ded = deductible or 0.0
    coins = _COINS_BY_METAL.get(metal or "", 0.35)
    oop = billed if billed <= ded else ded + coins * (billed - ded)
    return round(min(oop, moop) if moop is not None else oop, 2)


@dataclass
class Weights:
    cost: float = 45
    sliderFit: float = 35
    niceToHave: float = 10
    quality: float = 10


@dataclass
class Prefs:
    deductible_target: float | None = None
    oop_max_target: float | None = None
    deductible_strict: bool = False
    oop_max_strict: bool = False
    care_level: str = "medium"  # low | medium | high — drives expected-OOP
    metal_levels: list[str] | None = None  # None/empty = all metals
    weights: Weights = field(default_factory=Weights)
    # Cost-sharing-reduction level from the user's eligibility notice — CMS
    # determines this from income, which we don't collect (CLAUDE.md: no
    # income), so the user reads it off their notice the same way they do the
    # tax credit amount. One of "73", "87", "94" (AV-level Silver variants) or
    # "limited"/"zero" (AI/AN variants). None = standard Silver cost-sharing.
    csr_level: str | None = None


@dataclass
class ScoredPlan:
    plan_id: str
    standard_component_id: str
    name: str
    issuer_id: str
    issuer_name: str | None
    metal: str
    plan_type: str | None
    monthly_premium: float  # net (after APTC)
    monthly_premium_full: float  # gross
    yearly_cost: float
    deductible: float | None
    # Set only when this plan tracks drug cost-sharing separately from
    # medical (MedicalDrugDeductiblesIntegrated=No) and the drug figure
    # differs from `deductible` — a household on maintenance medications
    # may need to clear this before their drugs are covered, regardless of
    # the (possibly lower, even $0) medical deductible above.
    drug_deductible: float | None
    moop: float | None  # individual out-of-pocket max
    moop_family: float | None  # family out-of-pocket max (per group)
    hsa_eligible: str | None
    score: float = 0.0
    # Research document links (filled from the CMS API in the recommend endpoint).
    brochure_url: str | None = None
    benefits_url: str | None = None
    formulary_url: str | None = None
    network_url: str | None = None


def _rate_map(conn: sqlite3.Connection, state: str, rating_area: str, bands: set[str]) -> dict:
    """One query: {(scid, age_band): (base_rate, tobacco_rate)} for this area.

    Rating-area labels ("Rating Area 4") are only unique WITHIN a state —
    most states reuse the same small set of numbers, so filtering by
    rating_area alone (pre-nationwide-rollout, when only 1-2 states were
    loaded and never collided) pulled in every other state's identically-
    numbered area once enough states shared the DB. Must filter by state too."""
    placeholders = ",".join("?" for _ in bands)
    rows = conn.execute(
        f"SELECT standard_component_id, age, individual_rate, individual_tobacco_rate "
        f"FROM rates WHERE state = ? AND rating_area = ? AND age IN ({placeholders})",
        [state, rating_area, *bands],
    ).fetchall()
    return {(r["standard_component_id"], r["age"]): (r["individual_rate"], r["individual_tobacco_rate"]) for r in rows}


def _gross_from_map(rate_map: dict, scid: str, members: list[Member]) -> float | None:
    adults = [m for m in members if m.age >= 21]
    children = sorted((m for m in members if m.age < 21), key=lambda m: m.age, reverse=True)
    charged = adults + children[:3]
    if not charged:
        return None
    total = 0.0
    for m in charged:
        pair = rate_map.get((scid, age_band(m.age)))
        if pair is None:
            return None
        base, tob = pair
        rate = tob if (m.tobacco and tob is not None) else base
        if rate is None:
            return None
        total += rate
    return round(total, 2)


def _candidate_plans(conn: sqlite3.Connection, state: str, county_fips: str | None) -> list[sqlite3.Row]:
    # One row per plan (the base/standard, ON-exchange variant — "Standard"
    # alone also matches "...Off Exchange Plan" rows, which don't carry tax
    # credits and never show on CMS's Window Shop). Catastrophic plans can't
    # use the premium tax credit either, so out of scope too.
    #
    # Filtered by state (without it, every request scanned all plans
    # nationwide — slow, and _rate_map's per-state filter alone wasn't
    # sufficient, see its docstring) AND by service area: a plan's RATING
    # area can span several counties an issuer doesn't actually sell in
    # (confirmed live: AZ's Gila county showed 91 "candidates" for a
    # household CMS only offered 42 plans to). service_areas/
    # service_area_counties (from the Service Area PUF) is the actual
    # per-county sell/don't-sell list CMS's own Window Shop filters on.
    # LEFT JOIN + "sa.service_area_id IS NULL" keeps a plan if we have no
    # service-area data for it at all, rather than silently hiding it —
    # same "unknown, don't penalize" stance as doctor/drug coverage.
    return conn.execute(
        """
        SELECT p.standard_component_id, p.plan_id, p.plan_marketing_name, p.issuer_id, p.issuer_name,
               p.metal_level, p.plan_type, p.deductible_individual, p.deductible_family,
               p.deductible_drug_individual, p.deductible_drug_family, p.moop_individual, p.moop_family,
               p.hsa_eligible, p.formulary_url
        FROM plans p
        LEFT JOIN service_areas sa
            ON sa.issuer_id = p.issuer_id AND sa.state = p.state AND sa.service_area_id = p.service_area_id
        WHERE p.state = ?
          AND p.csr_variation_type LIKE '%Standard%On Exchange%'
          AND p.metal_level != 'Catastrophic'
          AND (
              sa.service_area_id IS NULL
              OR sa.cover_entire_state = 1
              OR EXISTS (
                  SELECT 1 FROM service_area_counties sac
                  WHERE sac.issuer_id = sa.issuer_id AND sac.state = sa.state
                    AND sac.service_area_id = sa.service_area_id AND sac.county_fips = ?
              )
          )
        GROUP BY p.standard_component_id
        """,
        (state, county_fips),
    ).fetchall()


# User-facing CSR level -> exact CMS CSRVariationType string. Premiums don't
# change by CSR level (same scid, same Rate PUF row) — only cost-sharing
# (deductible/MOOP/copays) does, via a separate plan-variant row.
_CSR_VARIANT_NAMES = {
    "73": "73% AV Level Silver Plan",
    "87": "87% AV Level Silver Plan",
    "94": "94% AV Level Silver Plan",
    "limited": "Limited Cost Sharing Plan Variation",
    "zero": "Zero Cost Sharing Plan Variation",
}


def _csr_cost_sharing(conn: sqlite3.Connection, state: str, csr_level: str | None) -> dict[str, sqlite3.Row]:
    """{standard_component_id: CSR-variant row} for every Silver plan, or {}
    if no CSR level applies. Standard-variant plans (name, premium, formulary)
    stay the source of truth for everything except deductible/MOOP."""
    variant_name = _CSR_VARIANT_NAMES.get(csr_level or "")
    if not variant_name:
        return {}
    rows = conn.execute(
        "SELECT standard_component_id, deductible_individual, deductible_family, "
        "deductible_drug_individual, deductible_drug_family, "
        "moop_individual, moop_family FROM plans "
        "WHERE state = ? AND metal_level = 'Silver' AND csr_variation_type = ?",
        (state, variant_name),
    ).fetchall()
    return {r["standard_component_id"]: r for r in rows}


def rank(
    conn: sqlite3.Connection,
    state: str,
    rating_area: str,
    members: list[Member],
    monthly_aptc: float,
    prefs: Prefs,
    county_fips: str | None = None,
) -> tuple[list[ScoredPlan], int]:
    """Returns (ranked plans, removed_count)."""
    bands = {age_band(m.age) for m in members}
    rate_map = _rate_map(conn, state, rating_area, bands)
    household = len(members) > 1
    billed = CARE_BILLED.get(prefs.care_level, CARE_BILLED["medium"])
    metals = set(prefs.metal_levels) if prefs.metal_levels else None
    csr_cost_sharing = _csr_cost_sharing(conn, state, prefs.csr_level)

    priced: list[ScoredPlan] = []
    removed = 0
    for p in _candidate_plans(conn, state, county_fips):
        if metals is not None and p["metal_level"] not in metals:
            continue  # metal filter — a chosen set, not "removed by limits"

        gross = _gross_from_map(rate_map, p["standard_component_id"], members)
        if gross is None:
            continue  # plan not offered in this area — not "removed", just absent

        # CSR swaps in the reduced-cost-sharing variant's deductible/MOOP for
        # Silver plans — the user's actual numbers, not the standard variant's.
        csr_row = csr_cost_sharing.get(p["standard_component_id"]) if p["metal_level"] == "Silver" else None
        ded = csr_row["deductible_individual"] if csr_row else p["deductible_individual"]
        moop = csr_row["moop_individual"] if csr_row else p["moop_individual"]
        ded_family = csr_row["deductible_family"] if csr_row else p["deductible_family"]
        moop_family = csr_row["moop_family"] if csr_row else p["moop_family"]
        drug_ded = csr_row["deductible_drug_individual"] if csr_row else p["deductible_drug_individual"]
        # Strict sliders are hard filters. A "Strict $X deductible" pick
        # should hold for drugs too — a plan with $0 medical but a separate,
        # higher drug deductible would otherwise sneak through.
        strict_ded = max(ded, drug_ded) if ded is not None and drug_ded is not None else ded
        if prefs.deductible_strict and prefs.deductible_target is not None and strict_ded is not None and strict_ded > prefs.deductible_target:
            removed += 1
            continue
        if prefs.oop_max_strict and prefs.oop_max_target is not None and moop is not None and moop > prefs.oop_max_target:
            removed += 1
            continue

        net = net_premium(gross, monthly_aptc)
        # Expected yearly cost = premium + what you'd actually spend on care. Use
        # family deductible/OOP cap for multi-member households when available.
        oop_ded = (ded_family if household and ded_family is not None else ded)
        oop_cap = (moop_family if household and moop_family is not None else moop)
        est_oop = expected_oop(oop_ded, oop_cap, p["metal_level"], billed)
        priced.append(
            ScoredPlan(
                plan_id=p["plan_id"],
                standard_component_id=p["standard_component_id"],
                name=p["plan_marketing_name"],
                issuer_id=p["issuer_id"],
                issuer_name=p["issuer_name"],
                metal=p["metal_level"],
                plan_type=p["plan_type"],
                monthly_premium=net,
                monthly_premium_full=gross,
                yearly_cost=round(net * 12 + est_oop, 2),
                deductible=ded,
                drug_deductible=drug_ded,
                moop=moop,
                moop_family=moop_family,
                hsa_eligible=p["hsa_eligible"],
                # Comes straight from our PUF DB (no CMS call needed). The CMS
                # best-effort fetch in the recommend endpoint can still fill the
                # brochure/benefits/network links on top of this.
                formulary_url=p["formulary_url"],
            )
        )

    if not priced:
        return [], removed

    min_yearly = min(p.yearly_cost for p in priced) or 1.0
    w = prefs.weights
    w_total = max(1.0, w.cost + w.sliderFit + w.niceToHave + w.quality)
    for p in priced:
        cost_score = 100.0 * min_yearly / p.yearly_cost if p.yearly_cost else 100.0
        fit = _slider_fit(p, prefs)
        p.score = round(
            (w.cost * cost_score + w.sliderFit * fit + w.niceToHave * NEUTRAL + w.quality * NEUTRAL)
            / w_total,
            1,
        )

    # Cost-first ordering — the human default ("what do I actually pay each
    # month?"). Sort by net monthly premium, then yearly cost, then OOP max.
    # The blended `score` is still computed (shown as a column + drives the
    # "Best match" card), but it no longer decides the list order — a $1,036/mo
    # plan must never sit above a $268/mo one. Users can re-tilt via the sliders.
    priced.sort(key=lambda p: (p.monthly_premium, p.yearly_cost, p.moop if p.moop is not None else 9e9))
    return priced, removed


def _slider_fit(p: ScoredPlan, prefs: Prefs) -> float:
    fit = 100.0
    if prefs.deductible_target is not None and p.deductible is not None and p.deductible > prefs.deductible_target:
        over = (p.deductible - prefs.deductible_target) / max(prefs.deductible_target, 1.0)
        fit -= min(50.0, over * 50.0)
    if prefs.oop_max_target is not None and p.moop is not None and p.moop > prefs.oop_max_target:
        over = (p.moop - prefs.oop_max_target) / max(prefs.oop_max_target, 1.0)
        fit -= min(50.0, over * 50.0)
    return max(0.0, fit)


def pick_top3(ranked: list[ScoredPlan]) -> list[tuple[str, str, ScoredPlan]]:
    """(pick_id, reason, plan) for Best match / Lowest cost / Best protection,
    no duplicates."""
    if not ranked:
        return []
    picks: list[tuple[str, str, ScoredPlan]] = []
    used: set[str] = set()

    # Lowest monthly cost first — the list is cost-sorted, so ranked[0] is the
    # cheapest net premium. This is the headline "what you pay" pick.
    cheapest = ranked[0]
    picks.append(("lowest_cost", f"Lowest monthly premium — {('$%.0f/mo' % cheapest.monthly_premium)}.", cheapest))
    used.add(cheapest.plan_id)

    # Best match — highest blended score among the rest (balances value + fit).
    best = max((p for p in ranked if p.plan_id not in used), key=lambda p: p.score, default=None)
    if best:
        picks.append(("best_match", "Best overall balance of cost and coverage for your preferences.", best))
        used.add(best.plan_id)

    # "Best protection" means lowest worst-case AT the cheapest price point, not
    # the lowest MOOP anywhere in the market — a far pricier plan isn't
    # "protection" next to a $0/mo pick, it's just a different, costlier plan.
    # Restrict to plans tied with the cheapest net premium; only widen if none
    # are left there.
    floor_premium = cheapest.monthly_premium
    protect_pool = [
        p for p in ranked if p.plan_id not in used and p.moop is not None and p.monthly_premium == floor_premium
    ]
    if not protect_pool:
        protect_pool = [p for p in ranked if p.plan_id not in used and p.moop is not None]
    protection = min(protect_pool, key=lambda p: p.moop, default=None)
    if protection:
        picks.append(
            ("best_protection", f"Lowest worst case - ${protection.moop:,.0f} out-of-pocket max.", protection)
        )

    return picks
