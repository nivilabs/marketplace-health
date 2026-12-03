import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.cms.client import get_cms_client
from app.data.zip_lookup import (
    LAUNCH_STATE,
    MEDICAID_CONTACTS_URL,
    MEDICARE_URL,
    STATE_MARKETPLACES,
    STATE_NAMES,
)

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
    # CMS /counties/by/zip is authoritative for state + county FIPS.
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

    return StartResponse(
        zip=zip,
        state=state,
        state_name=STATE_NAMES.get(state, state),
        uses_healthcare_gov=uses_healthcare_gov,
        launched=uses_healthcare_gov and state == LAUNCH_STATE,
        counties=[County(name=c.get("name", ""), fips=c.get("fips", "")) for c in counties],
        links=StartLinks(
            medicare=MEDICARE_URL,
            medicaid=MEDICAID_CONTACTS_URL,
            state_marketplace=(
                StateMarketplaceLink(name=exchange.name, url=exchange.url) if exchange else None
            ),
        ),
    )
