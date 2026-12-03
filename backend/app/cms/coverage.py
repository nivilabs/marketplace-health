"""Doctor and drug coverage checks via the CMS Marketplace API.

Both endpoints share a shape: GET /{providers,drugs}/covered with repeated
`planids` (14-char standard component ids) plus repeated codes (`providerids`
for NPIs, `drugs` for RxCUIs), returning
    {"coverage": [{"npi"|"rxcui", "plan_id", "coverage": <status>}, ...]}
where status is Covered | GenericCovered | NotCovered | DataNotProvided.

The API omits (code, plan) pairs it has no answer for, so anything missing from
the response is treated as DataNotProvided ("unknown", never "covered").
Results go through the throttled, 24h-cached CMS client — coverage of a public
plan is a public fact, not personal data.
"""

import asyncio

from app.cms.client import get_cms_client

# The CMS covered endpoints answer for only the FIRST plan id sent (verified
# against the live API: the same plan returns its status when first, but is
# dropped when another id precedes it). So we must query ONE plan per call.
# The client caches (24h) and merges in-flight duplicates, so this stays cheap
# on repeat and for the handful of plans we actually display.
_PLAN_CHUNK = 1

# A must-keep code is satisfied only by these. NotCovered and DataNotProvided
# both fail (CLAUDE.md: DataNotProvided is "unknown", never "covered").
COVERED_STATES = frozenset({"Covered", "GenericCovered"})


def _chunks(items: list[str], size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


async def _coverage(path: str, code_param: str, code_key: str, codes: list[str], scids: list[str], year: str) -> dict[tuple[str, str], str]:
    """Return {(scid, code): status}. Missing pairs default to DataNotProvided.

    One code per call: the CMS endpoints return only the FIRST code's results
    when several are sent together (verified against live API), silently dropping
    the rest. Plan IDs can still be batched — those come back in full."""
    codes = list(dict.fromkeys(c for c in codes if c))
    scids = list(dict.fromkeys(s for s in scids if s))
    if not codes or not scids:
        return {}

    result: dict[tuple[str, str], str] = {(s, c): "DataNotProvided" for s in scids for c in codes}

    async def fetch(code: str, chunk: list[str]):
        try:
            return await get_cms_client().get(
                path, {code_param: code, "planids": chunk, "year": year}
            )
        except Exception:  # noqa: BLE001 — a failed call leaves those pairs "unknown"
            return None

    tasks = [fetch(code, chunk) for code in codes for chunk in _chunks(scids, _PLAN_CHUNK)]
    for raw in await asyncio.gather(*tasks):
        rows = raw.get("coverage") if isinstance(raw, dict) else None
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            scid, code, status = row.get("plan_id"), row.get(code_key), row.get("coverage")
            if scid and code and status:
                result[(scid, str(code))] = status
    return result


async def provider_coverage(npis: list[str], scids: list[str], year: str) -> dict[tuple[str, str], str]:
    return await _coverage("/providers/covered", "providerids", "npi", npis, scids, year)


async def drug_coverage(rxcuis: list[str], scids: list[str], year: str) -> dict[tuple[str, str], str]:
    return await _coverage("/drugs/covered", "drugs", "rxcui", rxcuis, scids, year)
