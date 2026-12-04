"""5-household match-test: our local PUF premiums vs HealthCare.gov Window Shop.

Window Shop is powered by the CMS POST /plans/search API, which returns the
authoritative per-plan `premium` (full), `deductibles[]` and `moops[]`. This
script, for each test household, asks CMS for those figures and compares them
against what OUR engine computes from the local PUF SQLite — the design doc's
"definition of done" gate (docs/design.md).

Households are made-up (CLAUDE.md: no real/personal test data). Each is
tagged with its state so a new state's gate can be run in isolation; add a
state's households to STATE_HOUSEHOLDS below when widening coverage (see
automation/run_match_test.py for the one-command wrapper that builds the DB
and runs this against a chosen set of states).

Run directly:
  PLAN_DB_PATH=/path/to/planfinder.sqlite \
  CMS_API_KEY=... \
  MATCH_TEST_STATES=TX,FL \
  python -m tests.match_test            # (from backend/)
"""

import json
import os
import sqlite3
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.data_pipeline.premiums import Member, gross_premium  # noqa: E402
from app.data_pipeline.rating_areas import rating_area_for_county  # noqa: E402

CMS_BASE = "https://marketplace.api.healthcare.gov/api/v1"
PLAN_YEAR = int(os.environ.get("PLAN_YEAR", "2027"))
TOLERANCE = 1.0  # dollars; floating-point / rounding slack

# Made-up households per state, each spanning the rules that matter: single,
# couple, family, tobacco, and a 4-child family (exercises the 3-oldest-
# children-under-21 cap). Add a new state's list here when it's ready to be
# gated — automation/run_match_test.py picks these up automatically.
STATE_HOUSEHOLDS: dict[str, list[dict]] = {
    "TX": [
        {"label": "Austin single 40", "zip": "78701", "members": [Member(40)]},
        {"label": "Dallas couple 55+52", "zip": "75201", "members": [Member(55), Member(52)]},
        {"label": "Houston family 42/40/10/8", "zip": "77002",
         "members": [Member(42), Member(40), Member(10), Member(8)]},
        {"label": "El Paso single 30 tobacco", "zip": "79901", "members": [Member(30, tobacco=True)]},
        {"label": "San Antonio 4-kid family", "zip": "78205",
         "members": [Member(45), Member(43), Member(16), Member(14), Member(10), Member(6)]},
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
    ],
}


def _households() -> list[dict]:
    """All households, or only those for MATCH_TEST_STATES (comma-separated) if set."""
    wanted = os.environ.get("MATCH_TEST_STATES")
    states = [s.strip().upper() for s in wanted.split(",")] if wanted else list(STATE_HOUSEHOLDS)
    unknown = [s for s in states if s not in STATE_HOUSEHOLDS]
    if unknown:
        sys.exit(f"No test households defined for: {', '.join(unknown)}")
    out = []
    for s in states:
        out.extend(STATE_HOUSEHOLDS[s])
    return out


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
    """The per-person (individual) deductible/MOOP: the minimum amount among the
    standard (no-CSR) in-network entries. CMS flags entries `individual: True`
    only for single households; for families every entry is `individual: False`
    and the per-person value is simply the smaller of the per-person/family
    pair — so taking the min is correct in both cases."""
    amounts = []
    for it in items or []:
        if it.get("network_tier") != "In-Network":
            continue
        csr = (it.get("csr") or "").lower()
        if not ("no csr" in csr or "exchange variant" in csr):
            continue
        amt = it.get("amount")
        if isinstance(amt, (int, float)):
            amounts.append(amt)
    return min(amounts) if amounts else None


def run() -> int:
    key = _api_key()
    db_path = os.environ.get("PLAN_DB_PATH")
    if not db_path or not os.path.exists(db_path):
        sys.exit("Set PLAN_DB_PATH to the built planfinder.sqlite.")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    grand_total = grand_match = 0
    worst: list[tuple] = []

    for hh in _households():
        county = cms_county(hh["zip"], key)
        area = rating_area_for_county(county["state"], county["name"])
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

        # Deductible/MOOP spot-check on the cheapest-id plan we both priced.
        ded_note = _check_cost_sharing(conn, cms, hh["members"], area)

        grand_total += compared
        grand_match += matched
        diffs.sort(reverse=True)
        worst.extend(diffs[:3])
        pct = (matched / compared * 100) if compared else 0
        print(f"\n{hh['label']}  ({county['name']}, {area})")
        print(f"  premium: {matched}/{compared} match within ${TOLERANCE:.0f}  ({pct:.1f}%)   skipped {skipped}")
        print(f"  cost-sharing: {ded_note}")
        for dlt, scid, name, ours, cp in diffs[:3]:
            print(f"    off ${dlt:.2f}: {scid} {name}  ours {ours} vs CMS {cp}")

    conn.close()
    pct = (grand_match / grand_total * 100) if grand_total else 0
    print(f"\n==== OVERALL: {grand_match}/{grand_total} plan premiums match within ${TOLERANCE:.0f} ({pct:.1f}%) ====")
    return 0 if grand_match == grand_total else 1


def _check_cost_sharing(conn, cms: dict, members: list[Member], area: str) -> str:
    """Compare our deductible/MOOP to CMS for a few plans both sides priced."""
    checked = ded_ok = moop_ok = 0
    for scid, plan in list(cms.items())[:40]:
        row = conn.execute(
            "SELECT deductible_individual, moop_individual FROM plans "
            "WHERE standard_component_id=? AND csr_variation_type LIKE '%Standard%' LIMIT 1",
            (scid,),
        ).fetchone()
        if not row:
            continue
        cms_ded = _cms_individual_amount(plan.get("deductibles"))
        cms_moop = _cms_individual_amount(plan.get("moops"))
        checked += 1
        if cms_ded is not None and row["deductible_individual"] is not None and abs(row["deductible_individual"] - cms_ded) <= 1:
            ded_ok += 1
        elif cms_ded is not None and row["deductible_individual"] is not None:
            print(f"    DED MISMATCH {scid}: ours {row['deductible_individual']} vs CMS {cms_ded}")
        if cms_moop is not None and row["moop_individual"] is not None and abs(row["moop_individual"] - cms_moop) <= 1:
            moop_ok += 1
        elif cms_moop is not None and row["moop_individual"] is not None:
            print(f"    MOOP MISMATCH {scid}: ours {row['moop_individual']} vs CMS {cms_moop}")
    return f"{ded_ok}/{checked} deductibles, {moop_ok}/{checked} MOOPs match"


if __name__ == "__main__":
    sys.exit(run())
