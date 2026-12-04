"""State-marketplace routing data for GET /v1/start.

The ZIP -> state/county lookup is CMS's authoritative /counties/by/zip/{zip}
(see app/api/v1/start.py). CMS does NOT tell us which states run their own
ACA exchange vs. HealthCare.gov, so that mapping (and the display names /
link-out URLs) is our own hand-maintained data below — see
tools/check_state_marketplace_urls.py for a script that flags dead links.
"""

from dataclasses import dataclass

STATE_NAMES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "HI": "Hawaii",
    "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
}


@dataclass(frozen=True)
class StateMarketplace:
    name: str
    url: str


# States (plus DC) that run their own ACA exchange instead of HealthCare.gov.
STATE_MARKETPLACES: dict[str, StateMarketplace] = {
    "CA": StateMarketplace("Covered California", "https://www.coveredca.com"),
    "CO": StateMarketplace("Connect for Health Colorado", "https://connectforhealthco.com"),
    "CT": StateMarketplace("Access Health CT", "https://www.accesshealthct.com"),
    "DC": StateMarketplace("DC Health Link", "https://www.dchealthlink.com"),
    "GA": StateMarketplace("Georgia Access", "https://georgiaaccess.gov"),
    "ID": StateMarketplace("Your Health Idaho", "https://www.yourhealthidaho.org"),
    "IL": StateMarketplace("Get Covered Illinois", "https://getcoveredillinois.gov"),
    "KY": StateMarketplace("kynect", "https://kynect.ky.gov"),
    "ME": StateMarketplace("CoverME.gov", "https://www.coverme.gov"),
    "MD": StateMarketplace("Maryland Health Connection", "https://www.marylandhealthconnection.gov"),
    "MA": StateMarketplace("Massachusetts Health Connector", "https://www.mahealthconnector.org"),
    "MN": StateMarketplace("MNsure", "https://www.mnsure.org"),
    "NV": StateMarketplace("Nevada Health Link", "https://www.nevadahealthlink.com"),
    "NJ": StateMarketplace("Get Covered NJ", "https://www.nj.gov/getcoverednj"),
    "NM": StateMarketplace("beWellnm", "https://www.bewellnm.com"),
    "NY": StateMarketplace("NY State of Health", "https://nystateofhealth.ny.gov"),
    "OR": StateMarketplace("Explore Health", "https://www.explorehealthor.gov"),
    "PA": StateMarketplace("Pennie", "https://www.pennie.com"),
    "RI": StateMarketplace("HealthSource RI", "https://healthsourceri.com"),
    "VT": StateMarketplace("Vermont Health Connect", "https://portal.healthconnect.vermont.gov"),
    "VA": StateMarketplace("Virginia's Insurance Marketplace", "https://www.marketplace.virginia.gov"),
    "WA": StateMarketplace("Washington Healthplanfinder", "https://www.wahealthplanfinder.org"),
}

MEDICARE_URL = "https://www.medicare.gov/plan-compare/"
MEDICAID_CONTACTS_URL = "https://www.medicaid.gov/about-us/where-can-people-get-help-medicaid-chip"

# V1 prototype scope (CLAUDE.md): Texas first, widening as each state clears
# the 5-household match-test gate against CMS Window Shop (see
# backend/tests/match_test.py). Other HealthCare.gov (federal platform)
# states pass ZIP validation too, but plan data only exists for launched ones.
LAUNCHED_STATES = {
    "TX", "FL", "AZ", "WY", "DE", "NH", "AL", "MS", "SC", "UT", "LA", "OK", "TN", "NC",
    "KS", "NE", "MO", "AR", "IN", "IA", "OH", "MI", "WI", "MT", "WV", "AK", "HI", "ND", "SD",
}
