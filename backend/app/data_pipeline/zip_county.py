"""ZIP -> county, from the Census Bureau's public ZCTA-to-county crosswalk.

Every /plans/recommend request needs the household's county (to resolve a
rating area), and we used to get that from a live, keyed CMS call
(/counties/by/zip) on every single request — meaning the whole app went down
the moment that key lapsed, not just the nice-to-have doctor/drug features.
This is a one-time, keyless, public download that makes the core pricing
path independent of the CMS Marketplace API key entirely.

Source: Census Bureau 2020 ZCTA5-to-county relationship file (public, no
login, no key, geography that doesn't change with plan year).
"""

import csv
import io
import urllib.request

ZCTA_COUNTY_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/rel2020/zcta520/"
    "tab20_zcta520_county20_natl.txt"
)

# County FIPS state prefix (first 2 digits) -> USPS state abbreviation.
# Covers all 50 states + DC + the 5 populated territories the Census file
# includes; anything else is out of our scope (HealthCare.gov states only).
_STATE_FIPS_TO_ABBR: dict[str, str] = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT",
    "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL",
    "18": "IN", "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD",
    "25": "MA", "26": "MI", "27": "MN", "28": "MS", "29": "MO", "30": "MT", "31": "NE",
    "32": "NV", "33": "NH", "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND",
    "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA", "54": "WV",
    "55": "WI", "56": "WY", "60": "AS", "66": "GU", "69": "MP", "72": "PR", "78": "VI",
}


def _download_text() -> str:
    req = urllib.request.Request(ZCTA_COUNTY_URL, headers={"User-Agent": "planfinder-data-loader"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8-sig")


def load_zip_county(conn) -> int:
    """Populate the zip_county table. A ZCTA can straddle multiple counties
    (split by land area); keep the county holding the most of that ZIP's
    land, same tie-break a human reading a map would make."""
    best: dict[str, tuple[int, str, str, str]] = {}  # zip -> (land_area, state, county_name, county_fips)
    for row in csv.DictReader(_download_text().splitlines(), delimiter="|"):
        zip5 = row.get("GEOID_ZCTA5_20")
        county_fips = row.get("GEOID_COUNTY_20")
        county_name = row.get("NAMELSAD_COUNTY_20")
        if not zip5 or not county_fips or not county_name:
            continue  # county-only rows with no ZCTA overlap (e.g. water-only)
        state = _STATE_FIPS_TO_ABBR.get(county_fips[:2])
        if not state:
            continue
        land = int(row.get("AREALAND_PART") or 0)
        prev = best.get(zip5)
        if prev is None or land > prev[0]:
            best[zip5] = (land, state, county_name, county_fips)

    rows = [(z, state, name, fips) for z, (_land, state, name, fips) in best.items()]
    conn.executemany("INSERT OR REPLACE INTO zip_county VALUES (?,?,?,?)", rows)
    return len(rows)


def lookup_zip(conn, zip5: str) -> dict | None:
    row = conn.execute(
        "SELECT state, county_name, county_fips FROM zip_county WHERE zip = ?", (zip5,)
    ).fetchone()
    if row is None:
        return None
    return {"state": row["state"], "county_name": row["county_name"], "fips": row["county_fips"]}
