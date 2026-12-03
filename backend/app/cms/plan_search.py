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


async def coverage_sets(
    place: dict, ages: list[int], year: int, npis: list[str], rxcuis: list[str]
) -> dict[str, set[str]]:
    """{code: set of plan ids that cover it}, one entry per NPI and RxCUI.
    Used for the per-plan ✓/✗ marks."""
    codes = [("providers", n) for n in npis] + [("drugs", r) for r in rxcuis]
    sets = await asyncio.gather(
        *(_ids_for_filter(place, ages, year, {field: [code]}) for field, code in codes)
    )
    return {code: s for (_field, code), s in zip(codes, sets)}


async def covered_combined(
    place: dict, ages: list[int], year: int, npis: list[str], rxcuis: list[str]
) -> set[str]:
    """Plan ids matching the doctors AND medicines in ONE /plans/search call —
    mirrors HealthCare.gov's checkbox filter exactly: OR within a type (covers
    ANY listed doctor / ANY listed drug), AND across types. This is what makes
    our "only show plans covering my doctors/medicines" count match the site's."""
    filt: dict = {}
    if npis:
        filt["providers"] = npis
    if rxcuis:
        filt["drugs"] = rxcuis
    if not filt:
        return set()
    return await _ids_for_filter(place, ages, year, filt)
