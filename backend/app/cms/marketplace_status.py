"""Runtime check that a LAUNCHED state is still on the federal platform.

CMS can move a state to its own exchange faster than we update
LAUNCHED_STATES — Georgia did, on 2024-11-01, and we only noticed when a
match-test run started failing (see backend/tests/match_test.py). Rather
than trust the static table forever, /v1/start probes CMS's own
/plans/search for any state we claim is launched, and falls back to
"not launched" if CMS itself rejects it — we never want to serve a
locally-priced screen for a state CMS no longer prices that way.

Public data only (ZIP/county/age, no household specifics), so this reuses
the shared CMS client. The client's own cache only remembers successes
though, and the rejection is exactly what we're watching for, so this
keeps a small cache of its own (24h, matching the client's TTL).
"""

import time

import httpx

from app.cms.client import get_cms_client

_CACHE_TTL_SECONDS = 24 * 60 * 60
_cache: dict[str, tuple[bool, float]] = {}

# One real ZIP/FIPS pair per state we might probe — /plans/search needs *a*
# valid place to build a request, the probe doesn't care which county.
_PROBE_PLACE: dict[str, tuple[str, str]] = {
    "TX": ("48453", "78701"),  # Travis
    "FL": ("12057", "33602"),  # Hillsborough
    "AZ": ("04013", "85001"),  # Maricopa
    "WY": ("56021", "82001"),  # Laramie
    "DE": ("10001", "19901"),  # Kent
    "NH": ("33011", "03101"),  # Hillsborough (NH)
    "AL": ("01073", "35203"),  # Jefferson
    "MS": ("28049", "39201"),  # Hinds
    "SC": ("45079", "29201"),  # Richland
    "UT": ("49035", "84101"),  # Salt Lake
    "LA": ("22071", "70112"),  # Orleans
    "OK": ("40109", "73102"),  # Oklahoma
    "TN": ("47037", "37201"),  # Davidson
    "NC": ("37183", "27601"),  # Wake
    "KS": ("20209", "66101"),  # Wyandotte
    "NE": ("31055", "68102"),  # Douglas
    "MO": ("29510", "63101"),  # Saint Louis City
    "AR": ("05119", "72201"),  # Pulaski
    "IN": ("18097", "46201"),  # Marion
    "IA": ("19153", "50301"),  # Polk
    "OH": ("39049", "43201"),  # Franklin
    "MI": ("26163", "48201"),  # Wayne
    "WI": ("55079", "53202"),  # Milwaukee
    "MT": ("30111", "59102"),  # Yellowstone
    "WV": ("54039", "25301"),  # Kanawha
    "AK": ("02020", "99501"),  # Anchorage
    "HI": ("15003", "96813"),  # Honolulu
    "ND": ("38015", "58501"),  # Burleigh
    "SD": ("46013", "57401"),  # Brown
}


async def is_federal_marketplace(state: str, plan_year: int) -> bool:
    """True if CMS /plans/search still accepts this state.

    Defaults to True (trust the static LAUNCHED_STATES table) for states we
    haven't configured a probe for, or if the live check fails for an
    unrelated reason — this should only ever flip a state to False on the
    specific "not a valid marketplace state" rejection CMS used for Georgia,
    never on a transient CMS outage or network hiccup.
    """
    cached = _cache.get(state)
    if cached and time.time() - cached[1] < _CACHE_TTL_SECONDS:
        return cached[0]

    place = _PROBE_PLACE.get(state)
    if not place:
        return True
    fips, zip_code = place

    body = {
        "household": {"income": 60000, "people": [{"age": 40, "aptc_eligible": True, "uses_tobacco": False}]},
        "market": "Individual",
        "place": {"countyfips": fips, "state": state, "zipcode": zip_code},
        "year": plan_year,
        "offset": 0,
        "limit": 1,
    }
    try:
        await get_cms_client().post("/plans/search", body)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 400 and "not a valid marketplace state" in e.response.text:
            _cache[state] = (False, time.time())
            return False
        return True  # unrelated error; don't penalize the state for a CMS hiccup
    except httpx.HTTPError:
        return True  # network/timeout issue; fail open, don't block the user

    _cache[state] = (True, time.time())
    return True
