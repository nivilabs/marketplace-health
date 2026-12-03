"""Texas county -> geographic rating area.

Premiums in the Rate PUF are per rating area, so a household's ZIP must
resolve to a rating area: ZIP -> county (CMS /counties/by/zip) -> rating
area (here). Texas defines its 27 rating areas by county.

Source: CMS CCIIO "Texas Geographic Rating Areas"
(cms.gov/CCIIO/Programs-and-Initiatives/Health-Insurance-Market-Reforms/tx-gra).
All 254 Texas counties are covered exactly once (asserted at import).

Nationwide later: other states define rating areas by county, 3-digit ZIP,
or MSA — this module generalizes to a per-state crosswalk then.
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


def _normalize(county_name: str) -> str:
    """Normalize a CMS county name ('Travis County') to a lookup key ('travis')."""
    name = county_name.strip().lower()
    if name.endswith(" county"):
        name = name[: -len(" county")]
    return " ".join(name.split())


# normalized county name -> rating area number
TX_COUNTY_TO_AREA: dict[str, int] = {}
for _area, _counties in _TX_AREA_COUNTIES.items():
    for _c in _counties:
        TX_COUNTY_TO_AREA[_normalize(_c)] = _area

# Integrity check: Texas has 254 counties, each in exactly one area.
assert len(TX_COUNTY_TO_AREA) == 254, f"expected 254 TX counties, got {len(TX_COUNTY_TO_AREA)}"


def rating_area_for_county(state: str, county_name: str) -> str | None:
    """Return the Rate-PUF rating-area label (e.g. 'Rating Area 10') for a
    county, or None if unknown. TX only for now."""
    if state != "TX":
        return None
    area = TX_COUNTY_TO_AREA.get(_normalize(county_name))
    return f"Rating Area {area}" if area else None
