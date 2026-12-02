"""ZIP -> state -> marketplace routing data for GET /v1/start.

Approximate USPS ZIP3-prefix ranges, good enough to route a user to the
right place. This will eventually be replaced by CMS's authoritative
/counties/by/zip/{zip} lookup once the Marketplace API is wired in; until
then, this table is maintained by hand — see tools/check_state_marketplace_urls.py
for a script that flags dead state-exchange links.

Ported from frontend/src/lib/startOptions.ts (now the single source of
truth — the frontend calls this endpoint instead of computing locally).
"""

from dataclasses import dataclass

STATE_ZIP_RANGES: dict[str, list[tuple[int, int]]] = {
    "AL": [(350, 369)],
    "AK": [(995, 999)],
    "AZ": [(850, 865)],
    "AR": [(716, 729)],
    "CA": [(900, 961)],
    "CO": [(800, 816)],
    "CT": [(60, 69)],
    "DE": [(197, 199)],
    "DC": [(200, 205)],
    "FL": [(320, 349)],
    "GA": [(300, 319), (398, 399)],
    "HI": [(967, 968)],
    "ID": [(832, 838)],
    "IL": [(600, 629)],
    "IN": [(460, 479)],
    "IA": [(500, 528)],
    "KS": [(660, 679)],
    "KY": [(400, 427)],
    "LA": [(700, 714)],
    "ME": [(39, 49)],
    "MD": [(206, 219)],
    "MA": [(10, 27), (55, 55)],
    "MI": [(480, 499)],
    "MN": [(550, 567)],
    "MS": [(386, 397)],
    "MO": [(630, 658)],
    "MT": [(590, 599)],
    "NE": [(680, 693)],
    "NV": [(889, 898)],
    "NH": [(30, 38)],
    "NJ": [(70, 89)],
    "NM": [(870, 884)],
    "NY": [(100, 149)],
    "NC": [(270, 289)],
    "ND": [(580, 588)],
    "OH": [(430, 459)],
    "OK": [(730, 749)],
    "OR": [(970, 979)],
    "PA": [(150, 196)],
    "RI": [(28, 29)],
    "SC": [(290, 299)],
    "SD": [(570, 577)],
    "TN": [(370, 385)],
    "TX": [(750, 799), (885, 885)],
    "UT": [(840, 847)],
    "VT": [(50, 59)],
    "VA": [(220, 246)],
    "WA": [(980, 994)],
    "WV": [(247, 268)],
    "WI": [(530, 549)],
    "WY": [(820, 831)],
}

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
    "ID": StateMarketplace("Your Health Idaho", "https://www.yourhealthidaho.org"),
    "KY": StateMarketplace("kynect", "https://kynect.ky.gov"),
    "ME": StateMarketplace("CoverME.gov", "https://www.coverme.gov"),
    "MD": StateMarketplace("Maryland Health Connection", "https://www.marylandhealthconnection.gov"),
    "MA": StateMarketplace("Massachusetts Health Connector", "https://www.mahealthconnector.org"),
    "MN": StateMarketplace("MNsure", "https://www.mnsure.org"),
    "NV": StateMarketplace("Nevada Health Link", "https://www.nevadahealthlink.com"),
    "NJ": StateMarketplace("Get Covered NJ", "https://www.nj.gov/getcoverednj"),
    "NM": StateMarketplace("beWellnm", "https://www.bewellnm.com"),
    "NY": StateMarketplace("NY State of Health", "https://nystateofhealth.ny.gov"),
    "PA": StateMarketplace("Pennie", "https://www.pennie.com"),
    "RI": StateMarketplace("HealthSource RI", "https://healthsourceri.com"),
    "VT": StateMarketplace("Vermont Health Connect", "https://portal.healthconnect.vermont.gov"),
    "VA": StateMarketplace("Virginia's Insurance Marketplace", "https://www.marketplace.virginia.gov"),
    "WA": StateMarketplace("Washington Healthplanfinder", "https://www.wahealthplanfinder.org"),
}

MEDICARE_URL = "https://www.medicare.gov/plan-compare/"
MEDICAID_CONTACTS_URL = "https://www.medicaid.gov/about-us/where-can-people-get-help-medicaid-chip"

# V1 prototype scope (CLAUDE.md): Texas first. Other HealthCare.gov (federal
# platform) states pass ZIP validation too, but plan data only exists for TX.
LAUNCH_STATE = "TX"


def state_for_zip(zip_code: str) -> str | None:
    if not zip_code.isdigit():
        return None
    prefix = int(zip_code[:3])
    for state, ranges in STATE_ZIP_RANGES.items():
        for lo, hi in ranges:
            if lo <= prefix <= hi:
                return state
    return None
