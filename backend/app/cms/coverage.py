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

# Keep each call small so one big household doesn't blow the URL length or the
# CMS per-request limits; the client caches and merges, so chunking is cheap.
_PLAN_CHUNK = 25

# A must-keep code is satisfied only by these. NotCovered and DataNotProvided
# both fail (CLAUDE.md: DataNotProvided is "unknown", never "covered").
COVERED_STATES = frozenset({"Covered", "GenericCovered"})


def _chunks(items: list[str], size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


async def _coverage(path: str, code_param: str, code_key: str, codes: list[str], scids: list[str], year: str) -> dict[tuple[str, str], str]:
    """Return {(scid, code): status}. Missing pairs default to DataNotProvided."""
    codes = list(dict.fromkeys(c for c in codes if c))
    scids = list(dict.fromkeys(s for s in scids if s))
    if not codes or not scids:
        return {}

    result: dict[tuple[str, str], str] = {(s, c): "DataNotProvided" for s in scids for c in codes}

    async def fetch(chunk: list[str]):
        try:
            return await get_cms_client().get(
                path, {code_param: codes, "planids": chunk, "year": year}
            )
        except Exception:  # noqa: BLE001 — a failed chunk leaves those pairs "unknown"
            return None

    for raw in await asyncio.gather(*(fetch(c) for c in _chunks(scids, _PLAN_CHUNK))):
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
