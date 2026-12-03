"""Doctor/drug matching via the CMS POST /plans/search endpoint — the same
engine HealthCare.gov's Window Shop uses.

A single search with several providers (or drugs) is an OR (plans covering ANY),
so to find plans that cover EVERY must-match doctor and medicine we query one
item at a time and intersect the result sets. Each per-item set also tells us,
for free, which plans cover that specific item — so the UI shows ✓/✗ per doctor
and drug without any extra calls.

Only public data leaves here: ZIP/county, member ages, and public NPIs/RxCUIs.
No income is collected (CLAUDE.md hard rule); /plans/search requires a household
income field, so we send a fixed placeholder — it doesn't affect which plans
cover a provider, and we never use the API's credit math (premiums come from our
own PUF data).
"""

import asyncio

from app.cms.client import get_cms_client

_PAGE = 10  # /plans/search returns 10 plans/page; page via offset
_PLACEHOLDER_INCOME = 60_000  # required by the API; irrelevant to coverage sets


async def _ids_for_filter(place: dict, ages: list[int], year: int, filt: dict) -> set[str]:
    """All plan ids (14-char standard component ids) matching one filter."""
    body = {
        "household": {
            "income": _PLACEHOLDER_INCOME,
            "people": [{"age": a, "aptc_eligible": True, "uses_tobacco": False} for a in ages],
        },
        "market": "Individual",
        "place": place,
        "year": year,
        "filter": filt,
    }
    ids: set[str] = set()
    offset = 0
    while True:
        page = {**body, "offset": offset, "limit": _PAGE}
        try:
            r = await get_cms_client().post("/plans/search", page)
        except Exception:  # noqa: BLE001 — a failed page just yields fewer ids
            break
        plans = r.get("plans", []) if isinstance(r, dict) else []
        ids.update(p["id"] for p in plans if p.get("id"))
        total = r.get("total", 0) if isinstance(r, dict) else 0
        offset += _PAGE
        if offset >= total or not plans:
            break
    return ids


async def drug_ingredient_rxcuis(name: str) -> list[str]:
    """Every RxCUI the CMS drug autocomplete returns for a drug name — the
    ingredient's available strengths/forms. Coverage is checked at the molecule
    level (a plan "covers metoprolol" if it covers ANY form) because formularies
    list specific salt/form RxCUIs that rarely equal the one a user happens to
    pick (e.g. an XR capsule reads "not covered" even though the tablet is on
    every formulary). Matches how HealthCare.gov effectively treats a drug."""
    try:
        raw = await get_cms_client().get("/drugs/autocomplete", {"q": name})
    except Exception:  # noqa: BLE001
        return []
    return [x["rxcui"] for x in raw if isinstance(x, dict) and x.get("rxcui")] if isinstance(raw, list) else []


async def coverage_sets(
    place: dict, ages: list[int], year: int, npis: list[str], med_forms: dict[str, list[str]]
) -> dict[str, set[str]]:
    """{code: set of plan ids that cover it} for the per-plan ✓/✗ marks.
    Doctor keys are the NPI (one /plans/search each); medicine keys are the
    picked RxCUI, but the set is the OR over that ingredient's forms."""
    doc_items = [(n, {"providers": [n]}) for n in npis]
    med_items = [(code, {"drugs": forms}) for code, forms in med_forms.items() if forms]
    items = doc_items + med_items
    sets = await asyncio.gather(*(_ids_for_filter(place, ages, year, f) for _c, f in items))
    return {c: s for (c, _f), s in zip(items, sets)}


async def covered_combined(
    place: dict, ages: list[int], year: int, npis: list[str], drug_forms: list[str]
) -> set[str]:
    """Plan ids matching the doctors AND medicines in ONE /plans/search call —
    mirrors HealthCare.gov's checkbox filter: OR within a type (covers ANY listed
    doctor / ANY listed drug form), AND across types. `drug_forms` is the flat
    union of every medicine's ingredient forms."""
    filt: dict = {}
    if npis:
        filt["providers"] = npis
    if drug_forms:
        filt["drugs"] = drug_forms
    if not filt:
        return set()
    return await _ids_for_filter(place, ages, year, filt)
