"""State match-test gate: our local PUF premiums vs HealthCare.gov Window Shop,
plus a lighter check for SBM states we deliberately don't price locally.

Window Shop is powered by the CMS POST /plans/search API, which returns the
authoritative per-plan `premium` (full), `deductibles[]` and `moops[]`. For
each HealthCare.gov (federal-platform) state, this script asks CMS for those
figures per made-up household and compares them against what OUR engine
computes from the local PUF SQLite — the design doc's "definition of done"
gate (docs/design.md).

Some states (GA, and generally any CA/NY-style state) run their own exchange
and are intentionally out of the local pricing pipeline (CLAUDE.md: state-run
marketplaces link out). For those, instead of a premium match we verify CMS
itself confirms the state isn't on the federal platform, and that our app
classifies it as a link-out rather than claiming it's launched.

Households are made-up (CLAUDE.md: no real/personal test data). Each is
tagged with its state so a new state's gate can be run in isolation; add a
state's households to STATE_HOUSEHOLDS (federal-platform/priced states) or
SBM_STATES (confirmed state-run exchanges) below when widening coverage —
see automation/run_match_test.py for the one-command wrapper that builds the
DB and runs this against a chosen set of states, then prints a per-state
PASS/FAIL summary.

Run directly:
  PLAN_DB_PATH=/path/to/planfinder.sqlite \
  CMS_API_KEY=... \
  MATCH_TEST_STATES=TX,FL,GA \
  python -m tests.match_test            # (from backend/)
"""

import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.data.zip_lookup import LAUNCHED_STATES, STATE_MARKETPLACES  # noqa: E402
from app.data_pipeline.premiums import Member, gross_premium  # noqa: E402
from app.data_pipeline.ranking import Prefs, rank  # noqa: E402
from app.data_pipeline.rating_areas import rating_area_for_county  # noqa: E402

CMS_BASE = "https://marketplace.api.healthcare.gov/api/v1"
PLAN_YEAR = int(os.environ.get("PLAN_YEAR", "2027"))
TOLERANCE = 1.0  # dollars; floating-point / rounding slack

# Made-up households per federal-platform state, each spanning the rules that
# matter: single, couple, family, tobacco, and a 4-child family (exercises
# the 3-oldest-children-under-21 cap). Add a new state's list here once its
# rating-area crosswalk exists and it's confirmed to still be HealthCare.gov
# (see SBM_STATES below for states that have moved off it).
STATE_HOUSEHOLDS: dict[str, list[dict]] = {
    "TX": [
        {"label": "Austin single 40", "zip": "78701", "members": [Member(40)]},
        {"label": "Dallas couple 55+52", "zip": "75201", "members": [Member(55), Member(52)]},
        {"label": "Houston family 42/40/10/8", "zip": "77002",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "El Paso single 30 tobacco", "zip": "79901", "members": [Member(30, tobacco=True)]},
        {"label": "San Antonio 4-kid family", "zip": "78205",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Austin family 61/56/24/21", "zip": "78701",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # FL rating-area gate (6ced3dbc): same rule coverage as TX, different state.
    "FL": [
        {"label": "Miami single 40", "zip": "33101", "members": [Member(40)]},
        {"label": "Orlando couple 55+52", "zip": "32801", "members": [Member(55), Member(52)]},
        {"label": "Tampa family 42/40/10/8", "zip": "33602",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Tallahassee single 30 tobacco", "zip": "32301", "members": [Member(30, tobacco=True)]},
        {"label": "Miami 4-kid family", "zip": "33101",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Miami family 61/56/24/21", "zip": "33101",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # AZ rating-area gate: 7 multi-county areas (az-gra). Confirmed federal-
    # platform via live /plans/search before adding (unlike GA).
    "AZ": [
        {"label": "Phoenix single 40", "zip": "85001", "members": [Member(40)]},
        {"label": "Tucson couple 55+52", "zip": "85701", "members": [Member(55), Member(52)]},
        {"label": "Prescott family 42/40/10/8", "zip": "86301",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Globe single 30 tobacco", "zip": "85501", "members": [Member(30, tobacco=True)]},
        {"label": "Flagstaff 4-kid family", "zip": "86001",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Phoenix family 61/56/24/21", "zip": "85001",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # WY rating-area gate: Natrona and Laramie each get their own area (1, 2),
    # everything else is area 3 (wy-gra). Confirmed federal-platform live.
    "WY": [
        {"label": "Casper single 40", "zip": "82609", "members": [Member(40)]},
        {"label": "Cheyenne couple 55+52", "zip": "82001", "members": [Member(55), Member(52)]},
        {"label": "Sheridan family 42/40/10/8", "zip": "82801",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Laramie single 30 tobacco", "zip": "82001", "members": [Member(30, tobacco=True)]},
        {"label": "Casper 4-kid family", "zip": "82609",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Casper family 61/56/24/21", "zip": "82609",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # DE rating-area gate: single statewide area (de-gra). Confirmed
    # federal-platform live.
    "DE": [
        {"label": "Dover single 40", "zip": "19901", "members": [Member(40)]},
        {"label": "Wilmington couple 55+52", "zip": "19711", "members": [Member(55), Member(52)]},
        {"label": "Newark family 42/40/10/8", "zip": "19711",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Georgetown single 30 tobacco", "zip": "19930", "members": [Member(30, tobacco=True)]},
        {"label": "Dover 4-kid family", "zip": "19901",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Dover family 61/56/24/21", "zip": "19901",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # NH rating-area gate: single statewide area (nh-gra). Confirmed
    # federal-platform live.
    "NH": [
        {"label": "Manchester single 40", "zip": "03101", "members": [Member(40)]},
        {"label": "Concord couple 55+52", "zip": "03301", "members": [Member(55), Member(52)]},
        {"label": "Berlin family 42/40/10/8", "zip": "03570",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Manchester single 30 tobacco", "zip": "03101", "members": [Member(30, tobacco=True)]},
        {"label": "Concord 4-kid family", "zip": "03301",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Manchester family 61/56/24/21", "zip": "03101",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # AL rating-area gate: 13 areas (al-gra). Confirmed federal-platform live.
    "AL": [
        {"label": "Birmingham single 40", "zip": "35203", "members": [Member(40)]},
        {"label": "Tuscaloosa couple 55+52", "zip": "35401", "members": [Member(55), Member(52)]},
        {"label": "Montgomery family 42/40/10/8", "zip": "36104",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Anniston single 30 tobacco", "zip": "36201", "members": [Member(30, tobacco=True)]},
        {"label": "Mobile 4-kid family", "zip": "36602",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Birmingham family 61/56/24/21", "zip": "35203",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # MS rating-area gate: 6 areas (ms-gra). Confirmed federal-platform live.
    "MS": [
        {"label": "Jackson single 40", "zip": "39201", "members": [Member(40)]},
        {"label": "Biloxi couple 55+52", "zip": "39530", "members": [Member(55), Member(52)]},
        {"label": "Madison family 42/40/10/8", "zip": "39110",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Jackson single 30 tobacco", "zip": "39201", "members": [Member(30, tobacco=True)]},
        {"label": "Biloxi 4-kid family", "zip": "39530",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Jackson family 61/56/24/21", "zip": "39201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # SC rating-area gate: one area per county, alphabetical (like FL)
    # (sc-gra). Confirmed federal-platform live.
    "SC": [
        {"label": "Columbia single 40", "zip": "29201", "members": [Member(40)]},
        {"label": "Greenville couple 55+52", "zip": "29601", "members": [Member(55), Member(52)]},
        {"label": "Charleston family 42/40/10/8", "zip": "29403",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Sumter single 30 tobacco", "zip": "29150", "members": [Member(30, tobacco=True)]},
        {"label": "Columbia 4-kid family", "zip": "29201",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Columbia family 61/56/24/21", "zip": "29201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # UT rating-area gate: 6 areas (ut-gra). Confirmed federal-platform live.
    "UT": [
        {"label": "Salt Lake City single 40", "zip": "84101", "members": [Member(40)]},
        {"label": "Provo couple 55+52", "zip": "84601", "members": [Member(55), Member(52)]},
        {"label": "St George family 42/40/10/8", "zip": "84770",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Logan single 30 tobacco", "zip": "84321", "members": [Member(30, tobacco=True)]},
        {"label": "Salt Lake City 4-kid family", "zip": "84101",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Salt Lake City family 61/56/24/21", "zip": "84101",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # LA rating-area gate: 8 parish-based areas (la-gra). Confirmed
    # federal-platform live.
    "LA": [
        {"label": "New Orleans single 40", "zip": "70112", "members": [Member(40)]},
        {"label": "Lake Charles couple 55+52", "zip": "70601", "members": [Member(55), Member(52)]},
        {"label": "Baton Rouge family 42/40/10/8", "zip": "70802",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Monroe single 30 tobacco", "zip": "71201", "members": [Member(30, tobacco=True)]},
        {"label": "New Orleans 4-kid family", "zip": "70112",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "New Orleans family 61/56/24/21", "zip": "70112",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # OK rating-area gate: 5 areas (ok-gra). Confirmed federal-platform live.
    "OK": [
        {"label": "Enid single 40", "zip": "73701", "members": [Member(40)]},
        {"label": "Lawton couple 55+52", "zip": "73501", "members": [Member(55), Member(52)]},
        {"label": "Shawnee family 42/40/10/8", "zip": "74801",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Enid single 30 tobacco", "zip": "73701", "members": [Member(30, tobacco=True)]},
        {"label": "Lawton 4-kid family", "zip": "73501",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Enid family 61/56/24/21", "zip": "73701",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # TN rating-area gate: 8 areas (tn-gra). Confirmed federal-platform live.
    "TN": [
        {"label": "Nashville single 40", "zip": "37201", "members": [Member(40)]},
        {"label": "Memphis couple 55+52", "zip": "38103", "members": [Member(55), Member(52)]},
        {"label": "Chattanooga family 42/40/10/8", "zip": "37402",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Nashville single 30 tobacco", "zip": "37201", "members": [Member(30, tobacco=True)]},
        {"label": "Memphis 4-kid family", "zip": "38103",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Nashville family 61/56/24/21", "zip": "37201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # NC rating-area gate: 16 areas (nc-gra). Confirmed federal-platform live.
    "NC": [
        {"label": "Raleigh single 40", "zip": "27601", "members": [Member(40)]},
        {"label": "Charlotte couple 55+52", "zip": "28202", "members": [Member(55), Member(52)]},
        {"label": "Greensboro family 42/40/10/8", "zip": "27401",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Greenville single 30 tobacco", "zip": "27858", "members": [Member(30, tobacco=True)]},
        {"label": "Raleigh 4-kid family", "zip": "27601",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Raleigh family 61/56/24/21", "zip": "27601",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # KS rating-area gate: 7 areas (ks-gra). Confirmed federal-platform live.
    "KS": [
        {"label": "Kansas City single 40", "zip": "66101", "members": [Member(40)]},
        {"label": "Wichita couple 55+52", "zip": "67202", "members": [Member(55), Member(52)]},
        {"label": "Topeka family 42/40/10/8", "zip": "66604",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Hutchinson single 30 tobacco", "zip": "67501", "members": [Member(30, tobacco=True)]},
        {"label": "Wichita 4-kid family", "zip": "67202",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Kansas City family 61/56/24/21", "zip": "66101",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # NE rating-area gate: 4 areas (ne-gra). Confirmed federal-platform live.
    "NE": [
        {"label": "Omaha single 40", "zip": "68102", "members": [Member(40)]},
        {"label": "Lincoln couple 55+52", "zip": "68502", "members": [Member(55), Member(52)]},
        {"label": "David City family 42/40/10/8", "zip": "68001",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Omaha single 30 tobacco", "zip": "68102", "members": [Member(30, tobacco=True)]},
        {"label": "Lincoln 4-kid family", "zip": "68502",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Omaha family 61/56/24/21", "zip": "68102",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # MO rating-area gate: 10 areas (mo-gra). Confirmed federal-platform live.
    "MO": [
        {"label": "St Louis single 40", "zip": "63101", "members": [Member(40)]},
        {"label": "Harrisonville couple 55+52", "zip": "64701", "members": [Member(55), Member(52)]},
        {"label": "St Charles family 42/40/10/8", "zip": "63301",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Joplin single 30 tobacco", "zip": "64801", "members": [Member(30, tobacco=True)]},
        {"label": "St Louis 4-kid family", "zip": "63101",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "St Louis family 61/56/24/21", "zip": "63101",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # AR rating-area gate: 7 areas (ar-gra). Confirmed federal-platform live.
    "AR": [
        {"label": "Little Rock single 40", "zip": "72201", "members": [Member(40)]},
        {"label": "Fort Smith couple 55+52", "zip": "72901", "members": [Member(55), Member(52)]},
        {"label": "West Memphis family 42/40/10/8", "zip": "72301",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Little Rock single 30 tobacco", "zip": "72201", "members": [Member(30, tobacco=True)]},
        {"label": "Fort Smith 4-kid family", "zip": "72901",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Little Rock family 61/56/24/21", "zip": "72201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # IN rating-area gate: 17 areas (in-gra). Confirmed federal-platform live.
    "IN": [
        {"label": "Indianapolis single 40", "zip": "46201", "members": [Member(40)]},
        {"label": "Fort Wayne couple 55+52", "zip": "46802", "members": [Member(55), Member(52)]},
        {"label": "South Bend family 42/40/10/8", "zip": "46601",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Indianapolis single 30 tobacco", "zip": "46201", "members": [Member(30, tobacco=True)]},
        {"label": "Fort Wayne 4-kid family", "zip": "46802",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Indianapolis family 61/56/24/21", "zip": "46201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # IA rating-area gate: 7 areas (ia-gra). Confirmed federal-platform live.
    "IA": [
        {"label": "Des Moines single 40", "zip": "50301", "members": [Member(40)]},
        {"label": "Cedar Rapids couple 55+52", "zip": "52401", "members": [Member(55), Member(52)]},
        {"label": "Council Bluffs family 42/40/10/8", "zip": "51501",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Fort Dodge single 30 tobacco", "zip": "50501", "members": [Member(30, tobacco=True)]},
        {"label": "Dubuque 4-kid family", "zip": "52001",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Des Moines family 61/56/24/21", "zip": "50301",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # OH rating-area gate: 17 areas (oh-gra). Confirmed federal-platform live.
    "OH": [
        {"label": "Columbus single 40", "zip": "43201", "members": [Member(40)]},
        {"label": "Cleveland couple 55+52", "zip": "44101", "members": [Member(55), Member(52)]},
        {"label": "Cincinnati family 42/40/10/8", "zip": "45202",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Toledo single 30 tobacco", "zip": "43606", "members": [Member(30, tobacco=True)]},
        {"label": "Columbus 4-kid family", "zip": "43201",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Columbus family 61/56/24/21", "zip": "43201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # MI rating-area gate: 16 areas (mi-gra). Confirmed federal-platform live.
    "MI": [
        {"label": "Detroit single 40", "zip": "48201", "members": [Member(40)]},
        {"label": "Grand Rapids couple 55+52", "zip": "49503", "members": [Member(55), Member(52)]},
        {"label": "Saginaw family 42/40/10/8", "zip": "48602",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Detroit single 30 tobacco", "zip": "48226", "members": [Member(30, tobacco=True)]},
        {"label": "Grand Rapids 4-kid family", "zip": "49503",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Detroit family 61/56/24/21", "zip": "48201",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # WI rating-area gate: 16 areas (wi-gra). Confirmed federal-platform live.
    "WI": [
        {"label": "Milwaukee single 40", "zip": "53202", "members": [Member(40)]},
        {"label": "Madison couple 55+52", "zip": "53703", "members": [Member(55), Member(52)]},
        {"label": "Green Bay family 42/40/10/8", "zip": "54301",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "La Crosse single 30 tobacco", "zip": "54601", "members": [Member(30, tobacco=True)]},
        {"label": "Milwaukee 4-kid family", "zip": "53202",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Milwaukee family 61/56/24/21", "zip": "53202",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # MT rating-area gate: 4 areas (mt-gra). Confirmed federal-platform live.
    "MT": [
        {"label": "Billings single 40", "zip": "59102", "members": [Member(40)]},
        {"label": "Missoula couple 55+52", "zip": "59801", "members": [Member(55), Member(52)]},
        {"label": "Helena family 42/40/10/8", "zip": "59601",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Billings single 30 tobacco", "zip": "59102", "members": [Member(30, tobacco=True)]},
        {"label": "Missoula 4-kid family", "zip": "59801",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Billings family 61/56/24/21", "zip": "59102",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # WV rating-area gate: 11 areas (wv-gra). Confirmed federal-platform live.
    "WV": [
        {"label": "Charleston single 40", "zip": "25301", "members": [Member(40)]},
        {"label": "Morgantown couple 55+52", "zip": "26501", "members": [Member(55), Member(52)]},
        {"label": "Parkersburg family 42/40/10/8", "zip": "26101",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Martinsburg single 30 tobacco", "zip": "25401", "members": [Member(30, tobacco=True)]},
        {"label": "Charleston 4-kid family", "zip": "25301",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Charleston family 61/56/24/21", "zip": "25301",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # AK rating-area gate: rates by 3-digit ZIP prefix, not county (ak-gra)
    # — the first non-county-based state. Confirmed federal-platform live.
    "AK": [
        {"label": "Anchorage single 40", "zip": "99501", "members": [Member(40)]},
        {"label": "Fairbanks couple 55+52", "zip": "99701", "members": [Member(55), Member(52)]},
        {"label": "Juneau family 42/40/10/8", "zip": "99801",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Ketchikan single 30 tobacco", "zip": "99901", "members": [Member(30, tobacco=True)]},
        {"label": "Anchorage 4-kid family", "zip": "99515",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Anchorage family 61/56/24/21", "zip": "99501",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # HI rating-area gate: single statewide area (hi-gra). Confirmed
    # federal-platform live.
    "HI": [
        {"label": "Honolulu single 40", "zip": "96813", "members": [Member(40)]},
        {"label": "Hilo couple 55+52", "zip": "96720", "members": [Member(55), Member(52)]},
        {"label": "Kihei family 42/40/10/8", "zip": "96753",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Honolulu single 30 tobacco", "zip": "96813", "members": [Member(30, tobacco=True)]},
        {"label": "Hilo 4-kid family", "zip": "96720",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Honolulu family 61/56/24/21", "zip": "96813",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # ND rating-area gate: 4 areas (nd-gra). Confirmed federal-platform live.
    "ND": [
        {"label": "Bismarck single 40", "zip": "58501", "members": [Member(40)]},
        {"label": "Fargo couple 55+52", "zip": "58102", "members": [Member(55), Member(52)]},
        {"label": "Grand Forks family 42/40/10/8", "zip": "58203",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Bismarck single 30 tobacco", "zip": "58501", "members": [Member(30, tobacco=True)]},
        {"label": "Fargo 4-kid family", "zip": "58102",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Bismarck family 61/56/24/21", "zip": "58501",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
    # SD rating-area gate: 4 areas (sd-gra). Confirmed federal-platform live.
    "SD": [
        {"label": "Aberdeen single 40", "zip": "57401", "members": [Member(40)]},
        {"label": "Pierre couple 55+52", "zip": "57501", "members": [Member(55), Member(52)]},
        {"label": "Rapid City family 42/40/10/8", "zip": "57701",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "Aberdeen single 30 tobacco", "zip": "57401", "members": [Member(30, tobacco=True)]},
        {"label": "Pierre 4-kid family", "zip": "57501",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
        {"label": "Aberdeen family 61/56/24/21", "zip": "57401",
         "members": [Member(61), Member(56), Member(24), Member(21)]},
    ],
}

# Every state we've told app/data/zip_lookup.py STATE_MARKETPLACES runs its
# own exchange gets a link-out check here instead of a premium match: no
# local PUF data exists for them (they're off the federal platform), so
# there's nothing to price — the gate is "does CMS agree, and does our own
# routing data agree". sample_zip just needs to resolve to that state via
# CMS /counties/by/zip (state's largest city, picked for CMS's own ZIP
# crosswalk coverage, not population significance).
SBM_SAMPLE_ZIP: dict[str, str] = {
    "CA": "90012", "CO": "80202", "CT": "06103", "DC": "20001", "GA": "30303",
    "ID": "83702", "IL": "60601", "KY": "40202", "ME": "04101", "MD": "21201", "MA": "02108",
    "MN": "55401", "NV": "89101", "NJ": "07102", "NM": "87102", "NY": "10001",
    "OR": "97201", "PA": "19102", "RI": "02903", "VT": "05401", "VA": "23219", "WA": "98101",
}

SBM_STATES = {s: STATE_MARKETPLACES[s].name for s in STATE_MARKETPLACES if s in SBM_SAMPLE_ZIP}

ALL_STATES = sorted(set(STATE_HOUSEHOLDS) | set(SBM_STATES))


def _states_to_run() -> list[str]:
    """All known states, or only those in MATCH_TEST_STATES (comma-separated) if set."""
    wanted = os.environ.get("MATCH_TEST_STATES")
    states = [s.strip().upper() for s in wanted.split(",")] if wanted else ALL_STATES
    unknown = [s for s in states if s not in ALL_STATES]
    if unknown:
        sys.exit(f"No gate defined for: {', '.join(unknown)}")
    return states


def _api_key() -> str:
    key = os.environ.get("CMS_API_KEY")
    if not key:
        sys.exit("Set CMS_API_KEY (e.g. from backend/../.env).")
    return key


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def _post(url: str, body: dict) -> dict:
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def cms_county(zip_code: str, key: str) -> dict:
    d = _get(f"{CMS_BASE}/counties/by/zip/{zip_code}?apikey={key}")
    return d["counties"][0]


def cms_plans(place: dict, members: list[Member], key: str) -> dict[str, dict]:
    """All plans from Window Shop for this household → {plan_id: plan}."""
    people = [{"age": m.age, "aptc_eligible": True, "uses_tobacco": m.tobacco} for m in members]
    out: dict[str, dict] = {}
    offset = 0
    while True:
        body = {
            "household": {"income": 60000, "people": people},
            "market": "Individual",
            "place": place,
            "year": PLAN_YEAR,
            "offset": offset,
            "limit": 10,
        }
        r = _post(f"{CMS_BASE}/plans/search?apikey={key}", body)
        for p in r.get("plans", []):
            if p.get("id"):
                out[p["id"]] = p
        total = r.get("total", 0)
        offset += 10
        if offset >= total or not r.get("plans"):
            break
    return out


def _cms_individual_amount(items: list[dict]) -> float | None:
    """The per-person (individual) deductible/MOOP, from a single-member
    household query only. For couples/families, CMS's deductibles[] stops
    including a per-person entry for aggregate (non-embedded) plans — it
    returns only the combined family figure (seen on real WY/DE plans: a
    combined-household query returned exactly 2x the individual amount,
    with no individual entry present at all) — so this is NOT a safe
    "take the min" for multi-member households; callers must only use this
    for single-member households (see _check_cost_sharing).

    Some plans report one "Combined Medical and Drug EHB Deductible"; others
    split it into separate "Medical EHB Deductible" + "Drug EHB Deductible"
    entries (seen on a real SC plan: medical 3900, drug 0) — our PUF-loaded
    deductible_individual is the combined/"Total EHB" figure either way, so
    taking min() across both split entries (which used to grab the drug-only
    0) was comparing against the wrong number, not a real pricing mismatch.
    """
    by_type: dict[str, float] = {}
    for it in items or []:
        if it.get("network_tier") != "In-Network":
            continue
        csr = (it.get("csr") or "").lower()
        if not ("no csr" in csr or "exchange variant" in csr):
            continue
        amt = it.get("amount")
        if isinstance(amt, (int, float)):
            by_type[it.get("type", "")] = amt

    combined = by_type.get("Combined Medical and Drug EHB Deductible")
    if combined is not None:
        return combined
    if "Medical EHB Deductible" in by_type or "Drug EHB Deductible" in by_type:
        return by_type.get("Medical EHB Deductible", 0) + by_type.get("Drug EHB Deductible", 0)
    return min(by_type.values()) if by_type else None


def _check_cost_sharing(conn, cms: dict, members: list[Member], area: str) -> str:
    """Compare our deductible/MOOP to CMS for a few plans both sides priced.
    Single-member households only — see _cms_individual_amount."""
    if len(members) > 1:
        return "skipped (multi-member; per-person figure isn't comparable, see _cms_individual_amount)"
    checked = ded_ok = moop_ok = 0
    for scid, plan in list(cms.items())[:40]:
        row = conn.execute(
            "SELECT deductible_individual, deductible_drug_individual, moop_individual FROM plans "
            "WHERE standard_component_id=? AND csr_variation_type LIKE '%Standard%On Exchange%' LIMIT 1",
            (scid,),
        ).fetchone()
        if not row:
            continue
        cms_ded = _cms_individual_amount(plan.get("deductibles"))
        cms_moop = _cms_individual_amount(plan.get("moops"))
        checked += 1
        # We store medical and drug deductibles as two separate columns when a
        # plan splits them (see load_puf._drug_deductible); CMS's own combined
        # figure is medical+drug either way, so sum ours before comparing.
        ours_ded = row["deductible_individual"]
        if ours_ded is not None and row["deductible_drug_individual"] is not None:
            ours_ded = ours_ded + row["deductible_drug_individual"]
        if cms_ded is not None and ours_ded is not None and abs(ours_ded - cms_ded) <= 1:
            ded_ok += 1
        elif cms_ded is not None and ours_ded is not None:
            print(f"    DED MISMATCH {scid}: ours {ours_ded} vs CMS {cms_ded}")
        if cms_moop is not None and row["moop_individual"] is not None and abs(row["moop_individual"] - cms_moop) <= 1:
            moop_ok += 1
        elif cms_moop is not None and row["moop_individual"] is not None:
            print(f"    MOOP MISMATCH {scid}: ours {row['moop_individual']} vs CMS {cms_moop}")
    return f"{ded_ok}/{checked} deductibles, {moop_ok}/{checked} MOOPs match"


def _check_rank_count(
    conn, state: str, area: str, members: list[Member], cms_total: int, county_fips: str | None
) -> str | None:
    """Sanity-check the actual ranking.rank() path (what /v1/plans/recommend
    calls) against the CMS plan count for this same household. match_test's
    premium checks only exercise premiums.gross_premium(), which filters by
    standard_component_id (globally unique) before rating_area and so never
    exposed either of the two real bugs this caught:
    1. rank()'s internal queries used to filter by rating_area alone — fine
       with 1-2 states loaded, silently wrong once enough states shared a DB
       and reused the same rating-area numbers (AZ/MI/OH/TX all have a
       "Rating Area 4"). Fixed by filtering by state too.
    2. rank() priced every plan RATED for an area, but an issuer doesn't
       always SELL in every county of a multi-county area — CMS's Window
       Shop filters on the actual per-county Service Area PUF, which we
       didn't load (confirmed live: AZ Rating Area 5, Gila county — CMS's
       42 plans were a strict subset of our 91). Fixed by loading it.
    Kept loose (not exact parity) — a third, unfixable-at-query-level gap
    remains: the yearly static Plan Attributes PUF can carry a STALE issuer
    ID that CMS's live Marketplace API no longer serves at all (confirmed
    live: NH's PUF lists issuer 57601 "Anthem Blue Cross Blue Shield" with
    69 plans; CMS's /plans/search for the same county only ever returns
    96751 "Anthem Blue Cross AND Blue Shield" — a different ID, likely a
    re-filing/rename CMS's live system picked up but the yearly PUF still
    carries the old one under). Nothing here can close that without calling
    the live API per request, defeating the point of the offline PUF — this
    check's job is a multi-x BLOWUP backstop (cross-state leak, missing
    service-area filter), not exact parity with CMS's real-time state."""
    ranked, removed = rank(conn, state, area, members, 0, Prefs(), county_fips)
    n = len(ranked)
    if n > max(cms_total * 5, cms_total + 60):
        return f"rank() returned {n} plans, CMS shows {cms_total} for this household — way too many"
    if cms_total > 5 and n < cms_total * 0.5:
        return f"rank() returned {n} plans, CMS shows {cms_total} for this household — way too few"
    return None


def _run_priced_state(conn, state: str, key: str) -> tuple[bool, str]:
    """Premium/cost-sharing match-test for one federal-platform state."""
    state_total = state_match = 0
    rank_issues: list[str] = []
    for hh in STATE_HOUSEHOLDS[state]:
        county = cms_county(hh["zip"], key)
        area = rating_area_for_county(county["state"], county["name"], hh["zip"])
        place = {"countyfips": county["fips"], "state": county["state"], "zipcode": hh["zip"]}
        cms = cms_plans(place, hh["members"], key)

        compared = matched = skipped = 0
        diffs = []
        for scid, plan in cms.items():
            cms_prem = plan.get("premium")
            ours = gross_premium(conn, scid, area, hh["members"])
            if cms_prem is None or ours is None:
                skipped += 1
                continue
            compared += 1
            delta = round(ours - cms_prem, 2)
            if abs(delta) <= TOLERANCE:
                matched += 1
            else:
                diffs.append((abs(delta), scid, plan.get("name", "")[:32], ours, cms_prem))

        ded_note = _check_cost_sharing(conn, cms, hh["members"], area)
        rank_issue = _check_rank_count(conn, state, area, hh["members"], len(cms), county["fips"])
        if rank_issue:
            rank_issues.append(f"{hh['label']}: {rank_issue}")

        state_total += compared
        state_match += matched
        diffs.sort(reverse=True)
        pct = (matched / compared * 100) if compared else 0
        print(f"\n{hh['label']}  ({county['name']}, {area})")
        print(f"  premium: {matched}/{compared} match within ${TOLERANCE:.0f}  ({pct:.1f}%)   skipped {skipped}")
        print(f"  cost-sharing: {ded_note}")
        if rank_issue:
            print(f"  RANK COUNT MISMATCH: {rank_issue}")
        for dlt, scid, name, ours, cp in diffs[:3]:
            print(f"    off ${dlt:.2f}: {scid} {name}  ours {ours} vs CMS {cp}")

    passed = state_total > 0 and state_match == state_total and not rank_issues
    detail = f"{state_match}/{state_total} premiums matched" if state_total else "no comparable plans"
    if rank_issues:
        detail += "; " + "; ".join(rank_issues)
    return passed, detail


def _run_sbm_state(state: str, key: str) -> tuple[bool, str]:
    """Verify a state we don't price locally: CMS confirms it's off the federal
    platform, and our app's own routing data agrees (link-out, not launched)."""
    name = SBM_STATES[state]
    sample_zip = SBM_SAMPLE_ZIP[state]
    reasons = []

    county = cms_county(sample_zip, key)
    if county["state"] != state:
        reasons.append(f"sample ZIP {sample_zip} resolved to {county['state']}, not {state}")

    place = {"countyfips": county["fips"], "state": state, "zipcode": sample_zip}
    body = {
        "household": {"income": 60000, "people": [{"age": 40, "aptc_eligible": True, "uses_tobacco": False}]},
        "market": "Individual", "place": place, "year": PLAN_YEAR, "offset": 0, "limit": 10,
    }
    try:
        _post(f"{CMS_BASE}/plans/search?apikey={key}", body)
        reasons.append("CMS /plans/search accepted this state — it may be back on the federal platform")
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")
        if "not a valid marketplace state" not in msg:
            reasons.append(f"CMS rejected it, but not for the expected reason: {msg[:200]}")

    if state in LAUNCHED_STATES:
        reasons.append("state is in LAUNCHED_STATES (should be link-out only)")

    if state not in STATE_MARKETPLACES:
        reasons.append("missing from STATE_MARKETPLACES — /v1/start wouldn't link out")

    print(f"\n{state} ({name}): link-out check")
    if reasons:
        for r in reasons:
            print(f"    {r}")
        return False, "; ".join(reasons)
    print(f"    not supported by Federal Exchange - confirmed by CMS; app routes to {name}, not launched")
    return True, f"not supported by Federal Exchange, links out to {name}"


def run() -> int:
    key = _api_key()
    states = _states_to_run()
    priced = [s for s in states if s in STATE_HOUSEHOLDS]
    sbm = [s for s in states if s in SBM_STATES]

    results: dict[str, tuple[bool, str]] = {}

    if priced:
        db_path = os.environ.get("PLAN_DB_PATH")
        if not db_path or not os.path.exists(db_path):
            sys.exit("Set PLAN_DB_PATH to the built planfinder.sqlite (needed for priced states).")
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            for state in priced:
                results[state] = _run_priced_state(conn, state, key)
        finally:
            conn.close()

    for state in sbm:
        results[state] = _run_sbm_state(state, key)

    print("\n==== PER-STATE SUMMARY ====")
    all_passed = True
    for state in states:
        passed, detail = results[state]
        all_passed = all_passed and passed
        print(f"  {state}: {'PASS' if passed else 'FAIL'}  ({detail})")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(run())
