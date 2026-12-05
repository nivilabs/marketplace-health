"""Build the local plan-data SQLite from CMS Exchange Public Use Files.

Loads the Plan Attributes PUF (plan metadata, deductibles, MOOP) and the
Rate PUF (premiums by rating area / age / tobacco) for the given plan year,
filtered to the given states, into a SQLite DB. These are keyless public
downloads (no CMS API key needed).

Design notes:
- State list is a parameter, not hardcoded: TX first for the match-test gate,
  then widen to all HealthCare.gov states (see docs/STATUS.md).
- Streams each PUF straight from its zip (no full 255MB extract to disk) and
  builds SQLite to a LOCAL temp file, then atomically moves it to the target
  (the target is on an Azure Files share — slow for per-insert writes, fast
  for a single file move).
- Benefits & Cost-Sharing PUF (per-benefit copays/coinsurance) is a planned
  second pass; this builds plans + rates, enough for listing + premium math.

Run standalone:  python -m app.data_pipeline.load_puf --out /data/planfinder.sqlite
"""

import argparse
import csv
import io
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import urllib.request
import zipfile

from app.data_pipeline import zip_county

PUF_BASE = "https://download.cms.gov/marketplace-puf"
DEFAULT_PLAN_YEAR = 2027
DEFAULT_STATES = [
    "TX", "FL", "AZ", "WY", "DE", "NH", "AL", "MS", "SC", "UT", "LA", "OK", "TN", "NC",
    "KS", "NE", "MO", "AR", "IN", "IA", "OH", "MI", "WI", "MT", "WV", "AK", "HI", "ND", "SD",
]

# csv field-size: some PUF columns (URLs, descriptions) are long.
csv.field_size_limit(10 * 1024 * 1024)


import re

# Leading currency amount in a PUF cell. Family MOOP/deductible cells carry a
# suffix, e.g. "$21000 per group" / "$10500 per person"; individual cells are
# plain "$10,500". Grab the first number either way; "Not Applicable"/"" -> None.
_MONEY_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def _money(value: str) -> float | None:
    """Parse a PUF currency cell to float|None.

    Handles '$1,500.00', '$21000 per group', 'Not Applicable', ''.
    """
    if not value:
        return None
    m = _MONEY_RE.search(value.replace("$", ""))
    if not m:
        return None
    try:
        return float(m.group().replace(",", ""))
    except ValueError:
        return None


def _deductible(row: dict, scope: str) -> float | None:
    """Headline in-network deductible for `scope` ('Individual' or
    'FamilyPerGroup'). Plans with integrated medical+drug deductibles populate
    the TEHB (total) column; plans that keep them separate leave TEHB empty and
    carry the medical deductible in MEHB (137 TX plans). Fall back to MEHB so
    the figure matches HealthCare.gov's headline deductible (= medical).

    Explicit None check (not `or`) so a real $0 TEHB deductible isn't treated
    as missing and overwritten by MEHB."""
    tehb = _money(row.get(f"TEHBDedInnTier1{scope}"))
    return tehb if tehb is not None else _money(row.get(f"MEHBDedInnTier1{scope}"))


def _drug_deductible(row: dict, scope: str) -> float | None:
    """Drug-specific deductible for `scope`, or None when it's the same as
    _deductible() (medical+drug integrated into one combined figure, the
    common case). Only meaningful when MedicalDrugDeductiblesIntegrated is
    explicitly "No" — those plans track the drug deductible separately from
    medical in DEHBDedInnTier1*, and it can be *higher* than the medical
    figure _deductible() returns (seen live: a $0 medical / $3,000 drug
    deductible SC plan — showing $0 to a household on maintenance
    medications would be actively misleading, which matters since matching
    specific medicines is this app's whole purpose)."""
    if (row.get("MedicalDrugDeductiblesIntegrated") or "").strip().lower() != "no":
        return None
    return _money(row.get(f"DEHBDedInnTier1{scope}"))


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "planfinder-data-loader"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def _rows_from_zip(zip_bytes: bytes):
    """Yield dict rows from the single CSV inside a PUF zip, streaming."""
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
    with zf.open(name) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
        yield from csv.DictReader(text)


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

        CREATE TABLE plans (
            plan_id TEXT PRIMARY KEY,          -- variant-level PlanId
            standard_component_id TEXT,        -- 14-char base id (joins to rates)
            state TEXT,
            issuer_id TEXT,
            issuer_name TEXT,
            plan_marketing_name TEXT,
            plan_type TEXT,
            metal_level TEXT,
            csr_variation_type TEXT,
            deductible_individual REAL,
            deductible_family REAL,
            deductible_drug_individual REAL,  -- NULL unless split from medical (see _drug_deductible)
            deductible_drug_family REAL,
            moop_individual REAL,
            moop_family REAL,
            hsa_eligible TEXT,
            national_network TEXT,
            referral_required TEXT,
            formulary_url TEXT,
            service_area_id TEXT    -- joins to service_areas (issuer_id, state, service_area_id)
        );
        CREATE INDEX idx_plans_state_metal ON plans(state, metal_level);
        CREATE INDEX idx_plans_scid ON plans(standard_component_id);
        CREATE INDEX idx_plans_service_area ON plans(issuer_id, state, service_area_id);

        -- Service Area PUF: which counties each issuer's product actually
        -- sells in. Rating areas price a whole multi-county region, but an
        -- issuer doesn't always sell in every county of that region — this
        -- is what CMS's own Window Shop filters on and we didn't, which
        -- showed real users plans not actually available where they live.
        CREATE TABLE service_areas (
            issuer_id TEXT,
            state TEXT,
            service_area_id TEXT,
            cover_entire_state INTEGER,  -- 1 = every county in the state
            PRIMARY KEY (issuer_id, state, service_area_id)
        );

        CREATE TABLE service_area_counties (
            issuer_id TEXT,
            state TEXT,
            service_area_id TEXT,
            county_fips TEXT
        );
        CREATE INDEX idx_sac_lookup ON service_area_counties(issuer_id, state, service_area_id, county_fips);

        CREATE TABLE rates (
            standard_component_id TEXT,
            state TEXT,
            rating_area TEXT,
            age TEXT,
            individual_rate REAL,
            individual_tobacco_rate REAL
        );
        CREATE INDEX idx_rates_lookup ON rates(standard_component_id, rating_area, age);

        CREATE TABLE benefits (
            standard_component_id TEXT,   -- joins to plans.standard_component_id
            benefit_name TEXT,            -- canonical CMS BenefitName (see SBC_BENEFITS)
            copay TEXT,                   -- e.g. "$35.00", "$950.00 Copay after deductible"; NULL if n/a
            coinsurance TEXT,             -- e.g. "50.00% Coinsurance after deductible"; NULL if n/a
            covered TEXT,                 -- "Covered" / "Not Covered"
            PRIMARY KEY (standard_component_id, benefit_name)
        );
        CREATE INDEX idx_benefits_scid ON benefits(standard_component_id);

        CREATE TABLE zip_county (
            zip TEXT PRIMARY KEY,
            state TEXT,
            county_name TEXT,
            county_fips TEXT
        );
        """
    )


# The Summary of Benefits & Coverage "Common Medical Events" rows we surface in
# the compare grid, as {canonical CMS BenefitName: (display label, sort order)}.
# Exact strings matter — the PUF is matched on BenefitName verbatim.
SBC_BENEFITS: dict[str, tuple[str, int]] = {
    "Primary Care Visit to Treat an Injury or Illness": ("Primary care visit", 1),
    "Specialist Visit": ("Specialist visit", 2),
    "Preventive Care/Screening/Immunization": ("Preventive care", 3),
    "Emergency Room Services": ("Emergency room", 4),
    "Emergency Transportation/Ambulance": ("Ambulance", 5),
    "Urgent Care Centers or Facilities": ("Urgent care", 6),
    "Imaging (CT/PET Scans, MRIs)": ("Imaging (CT/MRI/PET)", 7),
    "X-rays and Diagnostic Imaging": ("X-rays & diagnostic imaging", 8),
    "Laboratory Outpatient and Professional Services": ("Lab tests", 9),
    "Generic Drugs": ("Generic drugs", 10),
    "Preferred Brand Drugs": ("Preferred brand drugs", 11),
    "Non-Preferred Brand Drugs": ("Non-preferred brand drugs", 12),
    "Specialty Drugs": ("Specialty drugs", 13),
    "Outpatient Facility Fee (e.g., Ambulatory Surgery Center)": ("Outpatient surgery (facility)", 14),
    "Inpatient Hospital Services (e.g., Hospital Stay)": ("Hospital stay (inpatient)", 15),
    "Delivery and All Inpatient Services for Maternity Care": ("Maternity (delivery)", 16),
    "Mental/Behavioral Health Outpatient Services": ("Mental health (outpatient)", 17),
    # Adult dental/vision are NOT essential health benefits — most ACA medical
    # plans don't cover them at all. Surfacing them answers "does this plan
    # marketed with 'Dental + Vision' in its name actually cover adults, or
    # just the pediatric EHB every plan must carry?"
    "Routine Dental Services (Adult)": ("Adult dental care", 18),
    "Routine Eye Exam (Adult)": ("Adult vision exam", 19),
}


def _clean_cell(value: str | None) -> str | None:
    """PUF cost-sharing cell -> trimmed string, or None for blank/'Not Applicable'."""
    v = (value or "").strip()
    return None if not v or v.lower() == "not applicable" else v


def _variant_priority(plan_id: str) -> int:
    """Prefer the on-exchange standard variant (-01), then off-exchange (-00).
    CSR variations (-02+) carry reduced cost-sharing and must not represent the
    plan's standard benefits. Returns 0 for variants we skip."""
    suffix = plan_id.rsplit("-", 1)[-1] if "-" in plan_id else ""
    return {"01": 2, "00": 1}.get(suffix, 0)


def _load_benefits(conns: dict[str, sqlite3.Connection], zip_bytes: bytes) -> dict[str, int]:
    """Load per-plan cost-sharing for the curated SBC benefit set, keyed by the
    standard (non-CSR) plan variant. `conns` maps each state we care about to
    its target connection — several states can point at the SAME connection
    (one combined DB, what the match-test harness still builds) or each at
    its own file (one DB per state, what production serves); this function
    doesn't know or care which, it just writes each row to conns[state]."""
    # (state, scid, benefit) -> (variant_priority, copay, coins, covered)
    best: dict[tuple[str, str, str], tuple[int, str | None, str | None, str | None]] = {}
    for r in _rows_from_zip(zip_bytes):
        state = r.get("StateCode")
        if state not in conns:
            continue
        name = r.get("BenefitName")
        if name not in SBC_BENEFITS:
            continue
        prio = _variant_priority(r.get("PlanId") or "")
        if prio == 0:
            continue
        scid = r.get("StandardComponentId")
        if not scid:
            continue
        key = (state, scid, name)
        if key in best and best[key][0] >= prio:
            continue
        best[key] = (
            prio,
            _clean_cell(r.get("CopayInnTier1")),
            _clean_cell(r.get("CoinsInnTier1")),
            r.get("IsCovered") or None,
        )

    counts: dict[str, int] = {s: 0 for s in conns}
    batches: dict[str, list] = {s: [] for s in conns}
    for (state, scid, name), (_p, cp, ci, cov) in best.items():
        batches[state].append((scid, name, cp, ci, cov))
    for state, batch in batches.items():
        conns[state].executemany("INSERT OR REPLACE INTO benefits VALUES (?,?,?,?,?)", batch)
        counts[state] = len(batch)
    return counts


def _load_plans(conns: dict[str, sqlite3.Connection], zip_bytes: bytes) -> dict[str, int]:
    counts: dict[str, int] = {s: 0 for s in conns}
    batches: dict[str, list] = {s: [] for s in conns}
    sql = "INSERT OR REPLACE INTO plans VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    for r in _rows_from_zip(zip_bytes):
        state = r.get("StateCode")
        if state not in conns:
            continue
        # Skip dental-only plans — out of scope.
        if (r.get("DentalOnlyPlan") or "").strip().lower() == "yes":
            continue
        batches[state].append(
            (
                r.get("PlanId") or r.get("StandardComponentId"),
                r.get("StandardComponentId"),
                state,
                r.get("IssuerId"),
                r.get("IssuerMarketPlaceMarketingName"),
                r.get("PlanMarketingName"),
                r.get("PlanType"),
                r.get("MetalLevel"),
                r.get("CSRVariationType"),
                _deductible(r, "Individual"),
                _deductible(r, "FamilyPerGroup"),
                _drug_deductible(r, "Individual"),
                _drug_deductible(r, "FamilyPerGroup"),
                _money(r.get("TEHBInnTier1IndividualMOOP")),
                _money(r.get("TEHBInnTier1FamilyPerGroupMOOP")),
                r.get("IsHSAEligible"),
                r.get("NationalNetwork"),
                r.get("IsReferralRequiredForSpecialist"),
                r.get("FormularyURL"),
                r.get("ServiceAreaId"),
            )
        )
        counts[state] += 1
        if len(batches[state]) >= 2000:
            conns[state].executemany(sql, batches[state])
            batches[state] = []
    for state, batch in batches.items():
        if batch:
            conns[state].executemany(sql, batch)
    return counts


def _load_rates(conns: dict[str, sqlite3.Connection], zip_bytes: bytes) -> dict[str, int]:
    counts: dict[str, int] = {s: 0 for s in conns}
    batches: dict[str, list] = {s: [] for s in conns}
    sql = "INSERT INTO rates VALUES (?,?,?,?,?,?)"
    for r in _rows_from_zip(zip_bytes):
        state = r.get("StateCode")
        if state not in conns:
            continue
        # "Family Option" rows carry no per-age individual rate — skip.
        age = r.get("Age") or ""
        if age.lower().startswith("family"):
            continue
        batches[state].append(
            (
                r.get("PlanId"),  # Rate PUF PlanId == StandardComponentId
                state,
                r.get("RatingAreaId"),
                age,
                _money(r.get("IndividualRate")),
                _money(r.get("IndividualTobaccoRate")),
            )
        )
        counts[state] += 1
        if len(batches[state]) >= 5000:
            conns[state].executemany(sql, batches[state])
            batches[state] = []
    for state, batch in batches.items():
        if batch:
            conns[state].executemany(sql, batch)
    return counts


def _load_service_areas(conns: dict[str, sqlite3.Connection], zip_bytes: bytes) -> dict[str, int]:
    """Which counties each issuer's product actually sells in.

    A ServiceAreaId is a geographic footprint, keyed by (issuer, state,
    id) — plans.py joins on exactly that triple, so market type doesn't
    need filtering here: a service area's county list doesn't change
    based on which market CMS happened to tag the one row they filed
    with. Confirmed needed live: NH issuer 57601's medical (Individual)
    plans reference service_area_id "NHS002", but the ONLY PUF row for
    that id is tagged MarketCoverage=SHOP — filtering by Individual
    silently dropped it, leaving those plans un-filterable (same as no
    data at all) instead of actually constraining them by county.
    INSERT OR IGNORE means the first row CMS files for an id wins if
    duplicates ever disagree. One (issuer_id, state, service_area_id) can
    span many county rows; a CoverEntireState=Yes row has none at all."""
    counts: dict[str, int] = {s: 0 for s in conns}
    county_batches: dict[str, list] = {s: [] for s in conns}
    for r in _rows_from_zip(zip_bytes):
        state = r.get("StateCode")
        if state not in conns:
            continue
        issuer_id = r.get("IssuerId")
        service_area_id = r.get("ServiceAreaId")
        entire_state = 1 if r.get("CoverEntireState") == "Yes" else 0
        conns[state].execute(
            "INSERT OR IGNORE INTO service_areas VALUES (?,?,?,?)",
            (issuer_id, state, service_area_id, entire_state),
        )
        county_fips = r.get("County")
        if not entire_state and county_fips:
            county_batches[state].append((issuer_id, state, service_area_id, county_fips))
            counts[state] += 1
        if len(county_batches[state]) >= 5000:
            conns[state].executemany("INSERT INTO service_area_counties VALUES (?,?,?,?)", county_batches[state])
            county_batches[state] = []
    for state, batch in county_batches.items():
        if batch:
            conns[state].executemany("INSERT INTO service_area_counties VALUES (?,?,?,?)", batch)
    return counts


def _publish(tmp_path: str, out_path: str) -> None:
    """Copy the locally-built DB to a sibling temp ON the target filesystem,
    then rename (same-FS, atomic). os.replace across filesystems (local
    /tmp -> the /data Azure Files mount) would fail outright."""
    out_dir = os.path.dirname(os.path.abspath(out_path)) or "."
    os.makedirs(out_dir, exist_ok=True)
    publish_tmp = os.path.join(out_dir, f".{os.path.basename(out_path)}.tmp")
    shutil.copyfile(tmp_path, publish_tmp)
    os.replace(publish_tmp, out_path)


def build_database(out_path: str, states=None, plan_year=DEFAULT_PLAN_YEAR) -> dict:
    """Build ONE combined SQLite covering all `states` — used by the
    match-test harness (backend/tests/match_test.py), which already scopes
    every query by state itself, so a shared file is fine there and lets it
    gate several states in one build. Production uses build_state_databases
    instead (one file per state, see its docstring for why)."""
    states_set = set(states or DEFAULT_STATES)
    started = time.time()

    print(f"Downloading PUFs for plan year {plan_year}...", flush=True)
    plan_attr_zip = _download(f"{PUF_BASE}/{plan_year}/plan-attributes-puf.zip")
    rate_zip = _download(f"{PUF_BASE}/{plan_year}/rate-puf.zip")
    benefits_zip = _download(f"{PUF_BASE}/{plan_year}/benefits-and-cost-sharing-puf.zip")
    service_area_zip = _download(f"{PUF_BASE}/{plan_year}/service-area-puf.zip")

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".sqlite")
    os.close(tmp_fd)
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        _create_schema(conn)

        # Every state points at the SAME connection — the dict-of-connections
        # loaders below don't know or care that they're "really" writing one
        # combined file instead of N separate ones.
        conns = {s: conn for s in states_set}

        print("Loading plans...", flush=True)
        n_plans = sum(_load_plans(conns, plan_attr_zip).values())
        print(f"  {n_plans} plan rows", flush=True)

        print("Loading rates...", flush=True)
        n_rates = sum(_load_rates(conns, rate_zip).values())
        print(f"  {n_rates} rate rows", flush=True)

        print("Loading benefits...", flush=True)
        n_benefits = sum(_load_benefits(conns, benefits_zip).values())
        print(f"  {n_benefits} benefit rows", flush=True)

        print("Loading service areas...", flush=True)
        n_service_areas = sum(_load_service_areas(conns, service_area_zip).values())
        print(f"  {n_service_areas} service-area county rows", flush=True)

        print("Loading ZIP -> county crosswalk...", flush=True)
        n_zips = zip_county.load_zip_county(conn)
        print(f"  {n_zips} ZIP rows", flush=True)

        meta = {
            "plan_year": str(plan_year),
            "states": ",".join(sorted(states_set)),
            "loaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "plan_rows": str(n_plans),
            "rate_rows": str(n_rates),
            "benefit_rows": str(n_benefits),
            "service_area_rows": str(n_service_areas),
            "zip_rows": str(n_zips),
        }
        conn.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
        conn.commit()
    finally:
        conn.close()

    _publish(tmp_path, out_path)
    os.remove(tmp_path)
    meta["seconds"] = round(time.time() - started, 1)
    print(f"Done in {meta['seconds']}s -> {out_path}", flush=True)
    return meta


def build_state_databases(out_dir: str, states=None, plan_year=DEFAULT_PLAN_YEAR) -> dict[str, dict]:
    """Build ONE SQLite file per state (planfinder_<XX>.sqlite in `out_dir`)
    instead of one shared file for all of them.

    Why: a combined DB is why the rating-area-label collision bug was even
    possible (AZ/MI/OH/TX all have a "Rating Area 4" — see commit cf25b78)
    — per-state files make that whole bug class structurally impossible,
    not just query-filtered-around. It also means each request only opens
    the one file it needs (smaller working set) and a state can go "ready"
    for serving as soon as ITS file exists, without waiting on the other
    28 states to finish building.

    Still only ONE download + ONE pass per PUF — downloading/parsing is the
    expensive part (not the per-state filtering), so this must not re-fetch
    the ~100MB+ nationwide files once per state. Each loader call gets a
    dict of {state: its own connection} and dispatches each row to the
    right one in that single pass (same functions build_database() uses,
    just with N distinct connections instead of every state sharing one)."""
    states_set = set(states or DEFAULT_STATES)
    started = time.time()

    print(f"Downloading PUFs for plan year {plan_year}...", flush=True)
    plan_attr_zip = _download(f"{PUF_BASE}/{plan_year}/plan-attributes-puf.zip")
    rate_zip = _download(f"{PUF_BASE}/{plan_year}/rate-puf.zip")
    benefits_zip = _download(f"{PUF_BASE}/{plan_year}/benefits-and-cost-sharing-puf.zip")
    service_area_zip = _download(f"{PUF_BASE}/{plan_year}/service-area-puf.zip")

    tmp_paths: dict[str, str] = {}
    conns: dict[str, sqlite3.Connection] = {}
    try:
        for state in states_set:
            tmp_fd, tmp_path = tempfile.mkstemp(suffix=f".{state}.sqlite")
            os.close(tmp_fd)
            tmp_paths[state] = tmp_path
            conn = sqlite3.connect(tmp_path)
            conn.execute("PRAGMA journal_mode=OFF")
            conn.execute("PRAGMA synchronous=OFF")
            _create_schema(conn)
            conns[state] = conn

        print(f"Loading plans for {len(states_set)} states...", flush=True)
        plan_counts = _load_plans(conns, plan_attr_zip)

        print("Loading rates...", flush=True)
        rate_counts = _load_rates(conns, rate_zip)

        print("Loading benefits...", flush=True)
        benefit_counts = _load_benefits(conns, benefits_zip)

        print("Loading service areas...", flush=True)
        service_area_counts = _load_service_areas(conns, service_area_zip)

        loaded_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        results: dict[str, dict] = {}
        for state, conn in conns.items():
            meta = {
                "plan_year": str(plan_year),
                "states": state,
                "loaded_at": loaded_at,
                "plan_rows": str(plan_counts[state]),
                "rate_rows": str(rate_counts[state]),
                "benefit_rows": str(benefit_counts[state]),
                "service_area_rows": str(service_area_counts[state]),
            }
            conn.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
            conn.commit()
            conn.close()
            out_path = os.path.join(out_dir, f"planfinder_{state}.sqlite")
            _publish(tmp_paths[state], out_path)
            meta["seconds"] = round(time.time() - started, 1)
            results[state] = meta
            print(f"  {state}: {plan_counts[state]} plans, {rate_counts[state]} rates -> {out_path}", flush=True)
    finally:
        for conn in conns.values():
            try:
                conn.close()
            except sqlite3.Error:
                pass
        for tmp_path in tmp_paths.values():
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    print(f"Done in {round(time.time() - started, 1)}s -> {len(states_set)} state DBs in {out_dir}", flush=True)
    return results


def build_zip_lookup_database(out_path: str) -> dict:
    """The ZIP -> county crosswalk, state-independent and shared across
    every per-state DB — split out so per-state files don't each carry a
    redundant full copy of all ~34k US ZIPs."""
    started = time.time()
    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".sqlite")
    os.close(tmp_fd)
    conn = sqlite3.connect(tmp_path)
    try:
        conn.execute("PRAGMA journal_mode=OFF")
        conn.execute("PRAGMA synchronous=OFF")
        conn.executescript(
            """
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE zip_county (
                zip TEXT PRIMARY KEY,
                state TEXT,
                county_name TEXT,
                county_fips TEXT
            );
            """
        )
        n_zips = zip_county.load_zip_county(conn)
        meta = {"loaded_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "zip_rows": str(n_zips)}
        conn.executemany("INSERT INTO meta VALUES (?,?)", list(meta.items()))
        conn.commit()
    finally:
        conn.close()
    _publish(tmp_path, out_path)
    os.remove(tmp_path)
    meta["seconds"] = round(time.time() - started, 1)
    print(f"Done in {meta['seconds']}s -> {out_path} ({n_zips} ZIPs)", flush=True)
    return meta


def main() -> int:
    ap = argparse.ArgumentParser(description="Build plan-data SQLite from CMS PUFs.")
    ap.add_argument("--out", help="Target SQLite path for a combined DB (e.g. /data/planfinder.sqlite)")
    ap.add_argument("--out-dir", help="Target directory for one SQLite file per state")
    ap.add_argument("--states", default=",".join(DEFAULT_STATES), help="Comma-separated state codes")
    ap.add_argument("--plan-year", type=int, default=DEFAULT_PLAN_YEAR)
    ap.add_argument("--zip-lookup-out", help="Build just the shared ZIP->county crosswalk DB at this path")
    args = ap.parse_args()
    if args.zip_lookup_out:
        build_zip_lookup_database(args.zip_lookup_out)
    elif args.out_dir:
        build_state_databases(args.out_dir, states=args.states.split(","), plan_year=args.plan_year)
    elif args.out:
        build_database(args.out, states=args.states.split(","), plan_year=args.plan_year)
    else:
        ap.error("one of --out, --out-dir, --zip-lookup-out is required")
    return 0


if __name__ == "__main__":
    sys.exit(main())
