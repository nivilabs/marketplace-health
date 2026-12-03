from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.data.zip_lookup import (
    LAUNCH_STATE,
    MEDICAID_CONTACTS_URL,
    MEDICARE_URL,
    STATE_MARKETPLACES,
    STATE_NAMES,
    state_for_zip,
)

router = APIRouter()


class StateMarketplaceLink(BaseModel):
    name: str
    url: str


class StartLinks(BaseModel):
    medicare: str
    medicaid: str
    state_marketplace: StateMarketplaceLink | None = None


class StartResponse(BaseModel):
    zip: str
    state: str
    state_name: str
    uses_healthcare_gov: bool
    launched: bool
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
def get_start(zip: str = Query(..., pattern=r"^\d{5}$")) -> StartResponse:
    state = state_for_zip(zip)
    if state is None:
        raise HTTPException(status_code=404, detail="ZIP code not recognized")

    exchange = STATE_MARKETPLACES.get(state)
    uses_healthcare_gov = exchange is None

    return StartResponse(
        zip=zip,
        state=state,
        state_name=STATE_NAMES.get(state, state),
        uses_healthcare_gov=uses_healthcare_gov,
        launched=uses_healthcare_gov and state == LAUNCH_STATE,
        links=StartLinks(
            medicare=MEDICARE_URL,
            medicaid=MEDICAID_CONTACTS_URL,
            state_marketplace=(
                StateMarketplaceLink(name=exchange.name, url=exchange.url) if exchange else None
            ),
        ),
    )
