"""Per-state county -> geographic rating area.

Premiums in the Rate PUF are per rating area, so a household's ZIP must
resolve to a rating area: ZIP -> county (CMS /counties/by/zip) -> rating
area (here). Each state files its own rating-area geography with CMS, by
county, 3-digit ZIP, or MSA — county so far for every state we've added.

Sources: CMS CCIIO "<State> Geographic Rating Areas" pages
(cms.gov/CCIIO/Programs-and-Initiatives/Health-Insurance-Market-Reforms/<xx>-gra).
Each state's county count is asserted at import against the US Census county
count for that state, so a typo or missing county fails loudly at startup
rather than silently mispricing a ZIP.
"""

# area number -> counties (as named by CMS, without the " County" suffix)
_TX_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Brown", "Callahan", "Coleman", "Comanche", "Eastland", "Fisher", "Haskell", "Jones",
        "Kent", "Mitchell", "Nolan", "Runnels", "Scurry", "Shackelford", "Stephens", "Stonewall",
        "Taylor", "Throckmorton"],
    2: ["Armstrong", "Briscoe", "Carson", "Castro", "Childress", "Collingsworth", "Dallam",
        "Deaf Smith", "Donley", "Gray", "Hall", "Hansford", "Hartley", "Hemphill", "Hutchinson",
        "Lipscomb", "Moore", "Ochiltree", "Oldham", "Parmer", "Potter", "Randall", "Roberts",
        "Sherman", "Swisher", "Wheeler"],
    3: ["Bastrop", "Blanco", "Burnet", "Caldwell", "Fayette", "Hays", "Lee", "Llano", "Travis",
        "Williamson"],
    4: ["Angelina", "Hardin", "Houston", "Jasper", "Jefferson", "Nacogdoches", "Newton", "Orange",
        "Polk", "Sabine", "San Augustine", "San Jacinto", "Shelby", "Trinity", "Tyler"],
    5: ["Cameron", "Kenedy", "Willacy"],
    6: ["Brazos", "Burleson", "Grimes", "Leon", "Madison", "Milam", "Robertson", "Washington"],
    7: ["Aransas", "Bee", "Jim Wells", "Kleberg", "Live Oak", "Nueces", "Refugio", "San Patricio"],
    8: ["Collin", "Dallas", "Ellis", "Hunt", "Kaufman", "Navarro", "Rockwall"],
    9: ["Brewster", "Culberson", "El Paso", "Hudspeth", "Jeff Davis", "Presidio"],
    10: ["Galveston", "Harris"],
    11: ["Bell", "Coryell", "Hamilton", "Lampasas", "Mills", "San Saba"],
    12: ["Duval", "Jim Hogg", "McMullen", "Webb", "Zapata"],
    13: ["Gregg", "Harrison", "Marion", "Panola", "Rusk", "Upshur"],
    14: ["Bailey", "Cochran", "Crosby", "Dickens", "Floyd", "Garza", "Hale", "Hockley", "King",
         "Lamb", "Lubbock", "Lynn", "Motley", "Terry", "Yoakum"],
    15: ["Brooks", "Hidalgo", "Starr"],
    16: ["Andrews", "Borden", "Crane", "Dawson", "Ector", "Gaines", "Glasscock", "Howard", "Loving",
         "Martin", "Midland", "Pecos", "Reeves", "Terrell", "Upton", "Ward", "Winkler"],
    17: ["Coke", "Concho", "Crockett", "Irion", "Kimble", "Mason", "McCulloch", "Menard", "Reagan",
         "Schleicher", "Sterling", "Sutton", "Tom Green"],
    18: ["Atascosa", "Bandera", "Bexar", "Comal", "Dimmit", "Edwards", "Frio", "Gillespie",
         "Gonzales", "Guadalupe", "Kendall", "Kerr", "Kinney", "La Salle", "Maverick", "Medina",
         "Real", "Uvalde", "Val Verde", "Wilson", "Zavala"],
    19: ["Cooke", "Fannin", "Grayson"],
    20: ["Bowie", "Camp", "Cass", "Delta", "Franklin", "Hopkins", "Lamar", "Morris", "Red River",
         "Titus"],
    21: ["Anderson", "Cherokee", "Henderson", "Rains", "Smith", "Van Zandt", "Wood"],
    22: ["Calhoun", "DeWitt", "Goliad", "Jackson", "Karnes", "Lavaca", "Victoria"],
    23: ["Bosque", "Falls", "Freestone", "Hill", "Limestone", "McLennan"],
    24: ["Archer", "Baylor", "Clay", "Cottle", "Foard", "Hardeman", "Jack", "Knox", "Montague",
         "Wichita", "Wilbarger", "Young"],
    25: ["Denton", "Erath", "Hood", "Johnson", "Palo Pinto", "Parker", "Somervell", "Tarrant",
         "Wise"],
    26: ["Austin", "Brazoria", "Colorado", "Fort Bend", "Matagorda", "Waller", "Wharton"],
    27: ["Chambers", "Liberty", "Montgomery", "Walker"],
}

# Florida: one rating area per county, numbered alphabetically (so, unlike
# Texas's irregular grouping, area number is just the county's alphabetical
# rank). Source: CMS CCIIO "Florida Geographic Rating Areas" (fl-gra).
_FL_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Alachua"], 2: ["Baker"], 3: ["Bay"], 4: ["Bradford"], 5: ["Brevard"],
    6: ["Broward"], 7: ["Calhoun"], 8: ["Charlotte"], 9: ["Citrus"], 10: ["Clay"],
    11: ["Collier"], 12: ["Columbia"], 13: ["Desoto"], 14: ["Dixie"], 15: ["Duval"],
    16: ["Escambia"], 17: ["Flagler"], 18: ["Franklin"], 19: ["Gadsden"], 20: ["Gilchrist"],
    21: ["Glades"], 22: ["Gulf"], 23: ["Hamilton"], 24: ["Hardee"], 25: ["Hendry"],
    26: ["Hernando"], 27: ["Highlands"], 28: ["Hillsborough"], 29: ["Holmes"], 30: ["Indian River"],
    31: ["Jackson"], 32: ["Jefferson"], 33: ["Lafayette"], 34: ["Lake"], 35: ["Lee"],
    36: ["Leon"], 37: ["Levy"], 38: ["Liberty"], 39: ["Madison"], 40: ["Manatee"],
    41: ["Marion"], 42: ["Martin"], 43: ["Miami-Dade"], 44: ["Monroe"], 45: ["Nassau"],
    46: ["Okaloosa"], 47: ["Okeechobee"], 48: ["Orange"], 49: ["Osceola"], 50: ["Palm Beach"],
    51: ["Pasco"], 52: ["Pinellas"], 53: ["Polk"], 54: ["Putnam"], 55: ["Santa Rosa"],
    56: ["Sarasota"], 57: ["Seminole"], 58: ["St. Johns"], 59: ["St. Lucie"], 60: ["Sumter"],
    61: ["Suwannee"], 62: ["Taylor"], 63: ["Union"], 64: ["Volusia"], 65: ["Wakulla"],
    66: ["Walton"], 67: ["Washington"],
}

# Arizona: 7 multi-county rating areas. Source: CMS CCIIO "Arizona
# Geographic Rating Areas" (az-gra). Confirmed still federal-platform via
# live /plans/search before adding (2027: 104 plans for a Maricopa ZIP) —
# unlike GA, which turned out to have moved to its own exchange.
_AZ_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Mohave", "Coconino", "Apache", "Navajo"],
    2: ["Yavapai"],
    3: ["La Paz", "Yuma"],
    4: ["Maricopa"],
    5: ["Pinal", "Gila"],
    6: ["Pima", "Santa Cruz"],
    7: ["Graham", "Greenlee", "Cochise"],
}

# Wyoming: MSAs+1 — Natrona and Laramie each get their own area, every
# other county is lumped into area 3. Source: CMS CCIIO "Wyoming
# Geographic Rating Areas" (wy-gra). Confirmed federal-platform live.
_WY_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Natrona"],
    2: ["Laramie"],
    3: ["Albany", "Big Horn", "Campbell", "Carbon", "Converse", "Crook", "Fremont", "Goshen",
        "Hot Springs", "Johnson", "Lincoln", "Niobrara", "Park", "Platte", "Sheridan", "Sublette",
        "Sweetwater", "Teton", "Uinta", "Washakie", "Weston"],
}

# Delaware: single statewide rating area, all 3 counties. Source: CMS
# CCIIO "Delaware Geographic Rating Areas" (de-gra). Confirmed
# federal-platform live.
_DE_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Kent", "New Castle", "Sussex"],
}

# New Hampshire: single statewide rating area, all 10 counties. Source:
# CMS CCIIO "New Hampshire Geographic Rating Areas" (nh-gra). Confirmed
# federal-platform live.
_NH_AREA_COUNTIES: dict[int, list[str]] = {
    1: ["Rockingham", "Strafford", "Hillsborough", "Belknap", "Carroll", "Cheshire", "Coos",
        "Grafton", "Merrimack", "Sullivan"],
}


def _normalize(county_name: str) -> str:
    """Normalize a CMS county name ('Travis County') to a lookup key ('travis')."""
    name = county_name.strip().lower()
    if name.endswith(" county"):
        name = name[: -len(" county")]
    return " ".join(name.split())


def _build_crosswalk(area_counties: dict[int, list[str]], expected_count: int, state: str) -> dict[str, int]:
    crosswalk: dict[str, int] = {}
    for area, counties in area_counties.items():
        for c in counties:
            crosswalk[_normalize(c)] = area
    assert len(crosswalk) == expected_count, (
        f"expected {expected_count} {state} counties, got {len(crosswalk)}"
    )
    return crosswalk


# state -> {normalized county name -> rating area number}
_STATE_COUNTY_TO_AREA: dict[str, dict[str, int]] = {
    "TX": _build_crosswalk(_TX_AREA_COUNTIES, 254, "TX"),
    "FL": _build_crosswalk(_FL_AREA_COUNTIES, 67, "FL"),
    "AZ": _build_crosswalk(_AZ_AREA_COUNTIES, 15, "AZ"),
    "WY": _build_crosswalk(_WY_AREA_COUNTIES, 23, "WY"),
    "DE": _build_crosswalk(_DE_AREA_COUNTIES, 3, "DE"),
    "NH": _build_crosswalk(_NH_AREA_COUNTIES, 10, "NH"),
}


def rating_area_for_county(state: str, county_name: str) -> str | None:
    """Return the Rate-PUF rating-area label (e.g. 'Rating Area 10') for a
    county, or None if the state isn't loaded yet."""
    crosswalk = _STATE_COUNTY_TO_AREA.get(state)
    if crosswalk is None:
        return None
    area = crosswalk.get(_normalize(county_name))
    return f"Rating Area {area}" if area else None
