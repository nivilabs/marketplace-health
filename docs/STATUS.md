# Build status & remaining work

Living tracker of what's built vs. what's left. The full design is in
[design.md](design.md); this is the "where are we" companion. Dates are absolute.

Last updated: 2026-12-03 (Compare + coverage matching live; all 6 screens up).

**Nationwide note:** the loader's state list is a parameter — TX now (for the
5-household match-test gate), widen to all HealthCare.gov states later. "USA-wide"
≈ ~32 federal-platform states (state-run marketplaces like CA/NY are out of scope
and link out). Per-state premium-rule variations (tobacco surcharge, age curve,
rating areas) are the real gate — validate per state before enabling.

## Live URLs

| Piece | URL |
| --- | --- |
| Frontend (Cloudflare Pages) | https://marketplace-health.pages.dev |
| Backend (Google Cloud Run, via Cloudflare) | https://planfinder-api.nivilabs.ai |
| Repo | https://github.com/nivilabs/marketplace-health |

## Done

**Frontend** — Vite + React + TypeScript + Tailwind v4, all 6 screens built:
- Screen 1 Start — ZIP + "what are you shopping for", state-marketplace/Medicare/Medicaid link-outs (all via backend).
- Screen 2 Tax credit — amount, Silver CSR question, "use less than full credit", help tip.
- Screen 3 Family — Parent/Child rows, age, tobacco, doctor/medicine chips with Must-keep/Nice-to-have. Doctor/medicine entry is **live CMS autocomplete** (debounced, picks carry NPI/RxCUI).
- Screen 4 Preferences — Low/Med/High profiles, sliders with Strict toggles, care level, metal filter, foldable "How we rank" weights (auto-rebalance to 100).
- Screen 5 Results — sticky summary strip, Top 3 cards (net premium, deductible, OOP max, **✓/✗ keeps your doctors & medicines**, research doc links), Top 10 table with show-all, select-up-to-3-to-compare.
- Screen 6 Compare — SBC-style benefits grid for up to 3 plans, per-plan coverage status, document links, **Enroll at HealthCare.gov**.
- Cross-cutting: left step-nav, sticky header, light/dark toggle (default light), hamburger menu, About page, "Clear my data", all answers in `localStorage` only (no server storage).

**Backend** — FastAPI on Google Cloud Run (`planfinder-api`, scales 0→1 — see
§ below on why max is pinned to 1):
- `GET /health`, `GET /version`
- `GET /v1/start?zip=` — ZIP → state → marketplace routing (placeholder ZIP3 table)
- `GET /v1/links` — Medicare/Medicaid link-outs
- `GET /v1/profiles` — profile presets, slider config, default ranking weights, care levels
- `GET /v1/doctors?q=&zip=`, `GET /v1/medicines?q=` — CMS autocomplete (NPI/RxCUI) via the throttled CMS client (`app/cms/`), key read from Secret Manager
- `GET /v1/data-version`, `GET /v1/plans/sample`, protected `POST /v1/data/refresh` — local plan DB status/query/rebuild
- `POST /v1/plans/recommend` — prices all TX plans locally, coverage-checks must-keeps live (CMS), scores, returns Top 3/10 + per-plan doc URLs + enroll_url
- `POST /v1/plans/compare` — up to 3 plans, SBC-style benefits grid + coverage status

**Infra & ops — migrated to Google Cloud (2026-12-10), own project
(`nivilabs-planfinder`)**, not shared with another product — this one never
had the Firebase/user-identity reuse reason calendar-ocr's other sibling
products have (no accounts at all), so a dedicated project is simpler than
sharing one. OIDC deploy via Workload Identity Federation.
- `.github/workflows/web_deploy.yml` — frontend auto-deploy on push to `frontend/**`
- `.github/workflows/backend_deploy.yml` — backend deploy (manual `workflow_dispatch`, now GCP/Terraform)
- `.github/workflows/check_state_links.yml` — weekly state-marketplace link checker
- `infra/terraform/main.tf`, `infra/bootstrap.sh` — replaces the retired `tools/az_*.ps1`
- gitleaks pre-commit hook; Dependabot on
- **Known gap vs. the old Azure setup — not yet replicated:** the Cloudflare
  IP-allowlist hardening done 2026-12-05 (item below, "Backend hardened
  behind Cloudflare") relied on Azure Container Apps' ingress IP-restriction
  feature. Cloud Run has no direct equivalent without putting a Global
  External HTTPS Load Balancer + Serverless NEG in front (real infra, not a
  config flag) — until that's built, the raw `*.run.app` hostname is
  reachable directly, bypassing Cloudflare's rate-limit rule. Lower risk
  than it sounds (the raw hostname isn't published/linked anywhere, and the
  app has no accounts/personal data to protect), but a real regression from
  the hardened Azure state — track before this repo goes public.
- Cloudflare Web Analytics enabled on the Pages project (2026-12-04) — cookieless hit counts, no user inputs logged, per CLAUDE.md's "no personal data" rule. Takes effect on the next deploy.

## CMS Marketplace API key — received & provisioned (2026-12-03)

Key received, verified working, stored in Key Vault (`planfinder-cms-api-key`),
backend managed identity granted read access, and in local `.env` for dev. See
[cms-api-key.md](cms-api-key.md). The backend now reads it (throttled client)
and serves live doctor/medicine typeahead — verified in production. Remaining
CMS work: county lookup + coverage checks (section 2 below).

## Remaining work

### 1. CMS data pipeline (no key needed for the files themselves)
- [x] **DB stood up**: SQLite on a persistent **Cloud Storage FUSE volume mount** (bucket `nivilabs-planfinder-plan-data`, replaces the original Azure Files share), mounted into `planfinder-api` at `/data` (Cloud Run's local FS is ephemeral). Survives restarts — same purpose as before, new mechanism (2026-12-10 GCP migration). `max_instance_count` pinned to 1 in Terraform — store.py's build lock only coordinates within one process, so concurrent instances racing to build the same state's file onto the same mounted path would be unsafe. Raise the instance cap only after adding real cross-instance build coordination.
- [x] **Load script** `app/data_pipeline/load_puf.py`: streams the Rate + Plan Attributes PUFs (keyless), filters by state (param — TX now), builds `meta`/`plans`/`rates`. Backend builds it in the background on startup if missing; `GET /v1/data-version`, `GET /v1/plans/sample`, protected `POST /v1/data/refresh`. Live: 2027 TX, 4,473 plans + 223,533 rates.
- [x] **Benefits & Cost-Sharing PUF** loaded (per-benefit copays/coinsurance; `benefits` table, ~15.4k TX rows) — powers the compare grid + expected-OOP scoring.
- [x] Premium computation (`premiums.py`): per-member rate by age band + tobacco, CMS 3-oldest-children-under-21 rule, net = max(0, gross - APTC). ZIP→county→rating area via `rating_areas.py` (all 254 TX counties from CMS CCIIO).
- [ ] Load a ZIP→county / county→rating-area crosswalk into the DB (Census/HUD for ZIP→county; CMS rating-area definitions — NOT bulk-scraping the live CMS API per ToS). Then `/v1/start` reads it locally instead of calling CMS per ZIP. Refresh with each yearly data load, not a cron. *(Decision 2026-12-03: fold into this pipeline; the 24h cache on the live CMS call is fine until then.)*
- [ ] Scheduled monthly refresh workflow calling `POST /v1/data/refresh` (data updates ~yearly; monthly check is cheap).
- [ ] Data refinement: tighten CSR-variant filtering and $0-deductible handling in the loader (some rows show null deductible / return both base+variant).

### 2. CMS API integration (needs the key)
- [x] One throttled CMS client (`app/cms/client.py`): token bucket sized from `X-RateLimit-Limit-second`, backoff + jitter on 429, in-flight request merging, 24h cache. Key from Key Vault via managed identity (`app/cms/secrets.py`). *(Batched coverage calls come with coverage checks below.)*
- [x] Doctor autocomplete — `GET /v1/doctors?q=&zip=` → CMS `/providers/autocomplete` (NPI). Screen 3 now uses real debounced search; picks carry the NPI.
- [x] Medicine autocomplete — `GET /v1/medicines?q=` → CMS `/drugs/autocomplete` (RxCUI). Screen 3 medicine search live; picks carry the RxCUI.
- [x] Replace placeholder ZIP→state with CMS `/counties/by/zip/{zip}` in `GET /v1/start` — now returns authoritative state + county FIPS (array; ZIP can span counties). ZIP3 table removed.
- [x] Coverage checks — live via CMS `/plans/search` (Window Shop engine). The "only show plans covering my doctors/medicines" filter now uses ONE combined call matching HealthCare.gov exactly (OR within a type, AND across) — fixed a 39-vs-97 gap caused by the old per-item AND intersection. Drug coverage is **ingredient-level** (a plan covers a drug if it covers ANY RxCUI form of the molecule) — fixes wrong "not covered" when a user's specific-strength/salt RxCUI isn't on any formulary (e.g. metoprolol XR capsule). Per-plan ✓/✗ with ? for genuine data gaps.

### 3. Ranking + remaining screens
- [x] `POST /v1/plans/recommend` — prices every TX plan locally, live coverage-checks must-keeps, scores on cost + slider fit + expected-OOP, Strict + metal filters, removes plans missing a must-keep doctor/med, Top 3 (Best match / Lowest cost / Best protection) + Top 10. Catastrophic excluded. Returns per-plan doc URLs + enroll_url. **Pending:** quality score (needs star-rating PUF, neutral for now).
- [x] Screen 5 Results — sticky summary strip, Top 3 cards (coverage status + doc links), Top 10 table (show-all, select-to-compare). **Pending:** Family-total/Per-person switch, live re-rank on slider move.
- [x] `POST /v1/plans/compare` + Screen 6 Compare — SBC-style benefits grid, per-plan coverage status, document links, enroll link. **Pending:** cost bars w/ care-use slider + life-event examples, print/PDF.
- [ ] **CSR Silver variant handling** in recommend (currently uses the standard variant's deductible/MOOP; CSR-eligible Silver should use the reduced-cost-sharing variant). — *next correctness fix*
- [ ] Multi-county ZIP: recommend uses the first county's rating area; may need to prompt when a ZIP spans areas with different pricing.
- [ ] Quality score: load the CMS plan star-rating PUF (currently neutral 50).
- [ ] **94-vs-97 provider-filter gap (diagnosed 2026-12-03, benign):** For the test household our "only covering" filter returns 94, HealthCare.gov shows 97. Proven: total plans 152; Dr Jere confirmed-in-network 67, Dr Karathra 66; their union via CMS `/plans/search` provider filter = 94 (a hard, deterministic ceiling); all 3 drugs cover ~all plans (ingredient-level), so drugs don't constrain. Since 97 > 94 and 94 is the filter's ceiling, the 3 extra can't come from the same filter — HealthCare.gov matches providers more inclusively than CMS `/plans/search` (which returns only CONFIRMED in-network), almost certainly counting plans where a doctor's network status is **unknown/not-reported** as a possible match. Our 94 = confirmed-coverage (higher confidence). Optional future parity: loosen the filter to also include "unknown" provider status via `/providers/covered` per-plan (more API calls). Not worth it now — 97% match, and confirmed-only is arguably better.
- [ ] **"By Provider" filter (user ask 2026-12-05, do later):** Results screen feature — a provider-name autocomplete box (e.g. typing "United" resolves to "UHC") that filters the plan list to that issuer/network, sorted low-to-high cost. Needs an issuer-name autocomplete source (plans.issuer_name is in the local DB already; may want common-name aliasing like "United" -> "UHC" / "UnitedHealthcare").
- [ ] **Care-level UX (user ask 2026-12-03, do later):** clarify Low/Medium/High with plain definitions and show how it shapes results. User's framing: Low = routine physicals + wellness only; Medium = Low + 3–4 unplanned visits + pricier routines (colonoscopy, cardiac workup); High = chronic condition / frequent visits. Already drives expected-OOP (`CARE_BILLED` low/med/high = $3k/$12k/$45k). Open question to resolve: how it overlaps with metal level (Bronze/Silver/Gold) — care level changes which metal wins on total yearly cost, so explain that relationship in the UI rather than treating them as independent.

### 4. Replace prototype placeholders
- [x] `backend/app/data/zip_lookup.py` — approximate ZIP3 ranges → CMS county lookup (done). File now holds only state-marketplace routing data.
- [ ] `backend/app/data/profiles.py` — `DEDUCTIBLE_SLIDER_MAX` and `FEDERAL_OOP_MAX_INDIVIDUAL` → real values from each county search's `ranges` / the plan-year federal cap.

### 5. Day-one requirements not yet started
- [ ] Spanish (i18n) — all UI text in translation files, English/Español switch, reviewed by a native speaker.
- [ ] WCAG 2.2 AA pass — keyboard, contrast, icons+words (not color alone).
- [ ] "Confirm with your doctor's office" note on every doctor check; show data date from CMS `GET /versions`.

### 6. Before going public (open source)
- [x] README, LICENSE (MIT), SECURITY.md, "Information only. Not affiliated with HealthCare.gov or CMS." disclaimer — all present and verified (2026-12-05).
- [x] **Git history scrubbed (2026-12-05).** Earlier commits (`0af9e93`, `19962ab`, pre-rewrite `d174276`) had the real Azure subscription ID, tenant ID, client ID, and a managed identity's principal ID hardcoded — removed from *current* files by `d174276` but still present in history, which going public would expose. Rewrote history with `git filter-repo --replace-text` to redact all four values from every commit, then force-pushed. Backup bundle of the pre-rewrite history saved locally (`marketplace-health-backup-20261205.bundle`) in case anything needs recovering. Verified clean with `git log --all -S "<value>"` for each.
- [x] **Repo flipped to public (2026-12-05).** https://github.com/nivilabs/marketplace-health
- [x] **Branch protection enabled on `master` (2026-12-05).** `enforce_admins: false`, `required_approving_review_count: 1`, no force-pushes, no deletions. Owner keeps full flexibility (direct push or self-merge, admin bypasses the PR/review requirement — confirmed via a test push showing GitHub's "Bypassed rule violations" message); external contributors must go through a fork + PR, reviewed and merged by the owner. Forking policy: left as default (public repos allow forking unless explicitly disabled) since accepting outside contributions is the point of going public.

### 7. Quality gate (design doc "definition of done")
- [x] **5 test households match HealthCare.gov Window Shop** — `backend/tests/match_test.py` compares our local PUF-computed figures against CMS `/plans/search` (the engine Window Shop uses) for 5 varied TX households (single, couple, family, tobacco, 4-kid family). Result 2026-12-03: **premiums 693/693 (100%), deductibles 100%, MOOPs 100%** within $1. Doctor/drug checks are match-by-construction (coverage uses the same `/plans/search` engine). Re-run with `PLAN_DB_PATH=... CMS_API_KEY=... python -m tests.match_test` from `backend/`.
- [ ] Extend the gate to a few rule-diverse non-TX states before enabling them (per-state tobacco/age-curve/rating-area variations).

### 8. Observability / ops
- [ ] Dashboard: CMS calls/min, cache hit rate, 429s; alert at 80% of the rate limit.
- [ ] Alert before the 60-day CMS key expiry.
- [ ] Daily premium cross-check (local files vs. API) with fallback to the API.
- [x] **Backend hardened behind Cloudflare (2026-12-05).** Previously the backend was only reachable at the raw, unprotected `*.azurecontainerapps.io` hostname — Cloudflare sat in front of the frontend only. Now: (1) custom domain `planfinder-api.nivilabs.ai` proxied through Cloudflare with a managed cert; (2) a rate-limiting rule (`URI Path` `/v1/*`, 30 req/10s per IP, block) protects the CMS-backed endpoints from being hammered; (3) the Container App's ingress is IP-restricted to Cloudflare's published ranges only, so the old raw hostname now returns 403 — it's no longer a bypass. `HEALTH_URL` repo variable and all local tooling updated to the new hostname. Full runbook, including the gotchas hit along the way (cert-issuance race condition, free-plan field limitations, IPv6 not supported by Container Apps ingress): [azure-cloudflare-hardening.md](azure-cloudflare-hardening.md). The same steps were also applied to Calendar-OCR's `calendarscan-api`.
  **Note:** the `nivilabs.ai` zone is on Cloudflare's free plan, capped at **1 rate-limiting rule total** — so `planfinder-api-rate-limit` is now a **shared rule** covering both projects: `(http.request.uri.path wildcard "/v1/*") or (http.host eq "calendarscan-api.nivilabs.ai")`. If Calendar-OCR's path/hostname scoping ever needs to change, this rule must be edited here too (it isn't owned solely by this repo). Re-verified working for Plan Finder after the shared edit (2026-12-05): burst test against `/v1/profiles` still shows a mix of 200/429, `/health` unaffected.
- [ ] No load/DoS testing of the production deployment has been done yet. The CMS client's token bucket/backoff only protects our CMS key's quota, not throughput under real load. Per `SECURITY.md`, DoS testing against production is out of scope for reporters, so any load test (design.md's "5x open-enrollment traffic" item) needs to run against a local/staging deployment with a throttled or mocked CMS client.
- [ ] **Cost exposure — needs re-verification post-GCP-migration (2026-12-10).** The Azure numbers below are now historical. New Cloud Run setup: 1 vCPU/1Gi, `min_instance_count=0` / `max_instance_count=1` (pinned low both for cost AND the build-coordination reason above) — should idle to ~$0 compute between requests, unlike Azure's `min-replicas 1` which was always-on. No GCP budget alert configured yet for `nivilabs-planfinder` — set one up (Billing → Budgets & alerts) before calling this migration fully done.
  - *(historical, Azure)* `planfinder-api` was Container Apps Consumption, 0.25 vCPU/0.5Gi, min-replicas 1, max-replicas 2 — ~$25-30/mo worst case, ~$3/mo actual as of Dec 5. Startup credits ($4,833 as of Dec 5) expire 2027-01-11 — irrelevant now that this product is off Azure.

## Open questions (from design.md, still open)
- React vs Flutter — **decided: React** (built).
- Which DB for the plan data (TX-only prototype).
- Production CMS rate limit; can it be raised for open enrollment.
- Can a family split across two plans (v1 assumes one plan for everyone).
