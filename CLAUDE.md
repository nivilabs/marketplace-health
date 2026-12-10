# Marketplace Health Plan Finder

Full design: docs/design.md (exported from the Claude design doc).

## What this is
An information-only web tool for households that already applied on HealthCare.gov and qualify
for a monthly premium tax credit. Users enter their family once and get a Top 3 / Top 10 list of
plans that keep their doctors and medicines, then go back to HealthCare.gov to enroll.
The app never enrolls anyone, never earns commissions, and has no ads in version 1.

## Hard rules
- No personal data on the server: no accounts, no user database, no request bodies in logs.
- Members are labeled Parent 1, Parent 2, Child 1... Inputs: ZIP, age, tobacco use, doctors (NPI),
  medicines (RxCUI). No names, no income.
- Tax credit is typed by the user from their eligibility notice (sent as an override).
- Recent picks and settings live only in browser local storage, with a "Clear my data" button.
- Scope: HealthCare.gov states only (Texas first). Medicare, Medicaid/CHIP and state-run
  marketplaces link out from the start screen.
- Day one: light and dark mode, latest two versions of modern browsers, English and Spanish.

## Architecture
- Backend: FastAPI on Google Cloud Run (migrated off Azure Container Apps
  2026-12-10 — see calendar-ocr's ADR-027 for why), behind Cloudflare. Own GCP
  project (`nivilabs-planfinder`), not shared — this product has no accounts,
  so there's no Firebase/identity reuse reason to share a project the way
  calendar-ocr's other sibling products do. Holds all business rules.
- Frontend: thin web app (React or Flutter web, still open). No CMS key, no ranking logic.
- Plan data: CMS Exchange public use files (Rate PUF, Plan Attributes PUF, Benefits and Cost
  Sharing PUF) loaded into our own database; premiums computed locally. Persisted via a
  Cloud Storage FUSE volume mount (replaces the original Azure Files share) — `max_instance_count`
  is pinned to 1 since the build-lock only coordinates within one process.
- CMS Marketplace API (https://marketplace.api.healthcare.gov/api/v1) only for doctor and drug
  coverage checks and name typeahead. One key in Google Secret Manager; it expires every 60 days.
- All CMS calls go through one throttled client: token bucket from rate-limit headers,
  exponential backoff with jitter on 429, request merging, batched coverage calls,
  24-hour cache of coverage answers (public data only).

## Hosting
- Frontend: Cloudflare Pages (static build), on a nivilabs.ai subdomain (e.g. planfinder.nivilabs.ai).
- Backend: FastAPI on Google Cloud Run, behind Cloudflare (DNS, TLS, WAF, rate limiting
  to protect the CMS quota from bots). Frontend calls the backend over HTTPS with CORS limited
  to the Pages domain. **Known gap**: the old Azure setup additionally IP-restricted
  ingress to Cloudflare's ranges only (blocking the raw hostname); Cloud Run has no
  direct equivalent without a Load Balancer + Serverless NEG in front — not yet built,
  see docs/STATUS.md.
- Secrets: CMS key in Google Secret Manager; Cloudflare-side values in Cloudflare secrets.
- Usage counts: Cloudflare Web Analytics (no cookies); never log or send user inputs.
- An all-Cloudflare backend (Python Worker, D1, KV, Durable Object throttle) is a later option,
  not version 1.

## Repository and open source
- GitHub repo is private for now; it will be made public (open source) after testing.
- Write everything as if it were public already:
  - Never commit secrets, keys or .env files. Commit .env.example with placeholders only.
    GitHub secret scanning and push protection are on.
  - Never commit CMS public use files or other large data. Commit the download/load script.
  - No personal or real test data in fixtures; use made-up households.
- License: MIT unless decided otherwise (add LICENSE before going public).
- Before going public: README, LICENSE, SECURITY.md, and the disclaimer
  "Information only. Not affiliated with HealthCare.gov or CMS."

## App API (single source of truth on the backend)
- GET  /v1/profiles          presets, default weights, slider steps
- GET  /v1/start?zip=        state, county, HealthCare.gov or not, link-outs
- GET  /v1/doctors?q=&zip=   typeahead (NPI)
- GET  /v1/medicines?q=      typeahead (RxCUI)
- POST /v1/plans/recommend   top3 with reasons, top10, family and per-person figures,
                             score breakdown, removed counts, slider limits
- POST /v1/plans/compare     comparison report for up to 3 plans

## Ranking
1. Remove plans missing any must-keep doctor or medicine (GenericCovered passes with a note;
   DataNotProvided is "unknown", never "covered"), and any slider marked Strict.
2. Yearly cost = 12 x net premium + expected out-of-pocket for the care level, capped at OOP max.
3. Score = weighted Cost + Slider fit + Nice-to-have coverage + Quality.
   Defaults: Low 30/45/15/10, Medium 45/35/10/10, High 60/25/5/10. User-adjustable, sum 100.
Top 3 = Best match, Lowest total cost, Best protection (no duplicates).

## Definition of done for the prototype
5 test households match HealthCare.gov Window Shop on net premiums, deductibles, OOP max,
and doctor and drug checks.
