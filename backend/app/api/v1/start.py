import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.cms.client import get_cms_client
from app.cms.marketplace_status import is_federal_marketplace
from app.data.zip_lookup import (
    LAUNCHED_STATES,
    MEDICAID_CONTACTS_URL,
    MEDICARE_URL,
    STATE_MARKETPLACES,
    STATE_NAMES,
)
from app.data_pipeline import store, zip_county

router = APIRouter()


class StateMarketplaceLink(BaseModel):
    name: str
    url: str


class StartLinks(BaseModel):
    medicare: str
    medicaid: str
    state_marketplace: StateMarketplaceLink | None = None


class County(BaseModel):
    name: str
    fips: str


class StartResponse(BaseModel):
    zip: str
    state: str
    state_name: str
    uses_healthcare_gov: bool
    launched: bool
    # A ZIP can span multiple counties; plan availability is per-county, so the
    # user may later need to choose one. Surfaced now for the plan-search stage.
    counties: list[County]
    links: StartLinks


class LinksResponse(BaseModel):
    medicare: str
    medicaid: str


@router.get("/links", response_model=LinksResponse)
def get_links() -> LinksResponse:
    """Medicare/Medicaid link-outs — unlike /start, these don't depend on a
    ZIP at all, so they're a separate endpoint rather than an optional-zip
    variant of /start."""
    return LinksResponse(medicare=MEDICARE_URL, medicaid=MEDICAID_CONTACTS_URL)


@router.get("/start", response_model=StartResponse)
async def get_start(zip: str = Query(..., pattern=r"^\d{5}$")) -> StartResponse:
    # ZIP -> county: local Census crosswalk first (keyless — this is the very
    # first screen in the app, so it can't depend on a CMS key that may have
    # lapsed), falling back to the live CMS lookup only if a ZIP somehow isn't
    # in our table. The local table holds one county per ZIP (the one with
    # the most of that ZIP's land area) rather than every county a split ZIP
    # touches, which is enough for state detection and rating-area lookup.
    local = None
    if store.zip_lookup_exists():
        conn = store.connect_zip_lookup()
        try:
            local = zip_county.lookup_zip(conn, zip)
        finally:
            conn.close()

    if local:
        counties = [{"name": local["county_name"], "fips": local["fips"]}]
        state = local["state"]
    else:
        try:
            raw = await get_cms_client().get(f"/counties/by/zip/{zip}")
        except httpx.HTTPError:
            raise HTTPException(status_code=502, detail="ZIP lookup is unavailable right now.")

        counties = raw.get("counties") if isinstance(raw, dict) else None
        if not counties:
            raise HTTPException(status_code=404, detail="ZIP code not recognized")

        # A ZIP's counties are all in the same state, so the first gives the state.
        state = counties[0].get("state", "")
    exchange = STATE_MARKETPLACES.get(state)
    uses_healthcare_gov = exchange is None
    launched = uses_healthcare_gov and state in LAUNCHED_STATES

    # Our LAUNCHED_STATES table can go stale faster than we notice (Georgia
    # moved to its own exchange in 2024 and we didn't catch it until a
    # match-test run broke) — for any state we're about to price locally,
    # confirm live that CMS still agrees it's on the federal platform before
    # claiming "launched". Only probes launched states: SBM states are
    # already the conservative (link-out) default, so there's no mispricing
    # risk to catch there.
    if launched and not await is_federal_marketplace(state, store.PLAN_YEAR):
        launched = False
        uses_healthcare_gov = False

    return StartResponse(
        zip=zip,
        state=state,
        state_name=STATE_NAMES.get(state, state),
        uses_healthcare_gov=uses_healthcare_gov,
        launched=launched,
        counties=[County(name=c.get("name", ""), fips=c.get("fips", "")) for c in counties],
        links=StartLinks(
            medicare=MEDICARE_URL,
            medicaid=MEDICAID_CONTACTS_URL,
            state_marketplace=(
                StateMarketplaceLink(name=exchange.name, url=exchange.url) if exchange else None
            ),
        ),
    )
