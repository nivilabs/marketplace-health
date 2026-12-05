# Marketplace Health — Plan Finder

**Information only. Not affiliated with HealthCare.gov or CMS.**

A free tool for households that have already applied on HealthCare.gov and
qualify for a monthly premium tax credit. Enter your family once — ages,
doctors, medicines, your tax credit — and get a ranked Top 3 / Top 10 of
HealthCare.gov plans that keep everyone's doctors and medicines, scored by
the preferences you set. The app never enrolls anyone, never earns a
commission, and has no ads; it always sends you back to HealthCare.gov to
finish enrolling.

Full product design: [`docs/design.md`](docs/design.md).
Current build status: [`docs/STATUS.md`](docs/STATUS.md).

## What this is not

- Not an insurance agent, broker, or enrollment site.
- Not a replacement for HealthCare.gov — always verify the premium,
  deductible, and whether your doctors/medicines are covered directly on
  HealthCare.gov before you enroll.
- Not available for Medicare, Medicaid/CHIP, or the ~20 states that run
  their own ACA exchange instead of HealthCare.gov (the app links out to
  the right site for those).

See the in-app Disclaimer (Start screen and About page) for the full wording.

## Screenshots

The full flow: pick what you're shopping for, enter your tax credit, add
your family (ages, doctors, medicines — no names), set your cost
preferences, then get a ranked Top 3 and Top 10. All data below is
made-up test data, not a real household.

**1. Start** — choose what you're shopping for
![Start screen](docs/screenshots/01-start.png)

**2. Tax credit** — enter the amount from your eligibility notice
![Tax credit screen](docs/screenshots/02-tax-credit.png)

**3. Family** — one row per person; no names, just age, tobacco use, and optional doctors/medicines
![Family screen](docs/screenshots/03-family.png)

**4. Preferences** — cost sliders, must-keep doctors/medicines, metal level, expected care use
![Preferences screen](docs/screenshots/04-preferences.png)

**5. Results — Top 3** — Best match, Lowest cost, and Best protection, each with a tooltip explaining how it's picked
![Results: Top 3 cards](docs/screenshots/05-results-top3.png)

**5. Results — Top 10** — sortable, filterable by insurance provider
![Results: Top 10 table](docs/screenshots/06-results-table.png)

**5. Results — ready to enroll** — links back to HealthCare.gov to finish
![Results: enroll section](docs/screenshots/07-results-enroll.png)

**6. Compare** — side-by-side benefits for up to 3 plans (deductibles, OOP max, copays by service)
![Compare: side-by-side benefits](docs/screenshots/08-compare.png)

## Architecture

- **Frontend** — React + TypeScript + Vite + Tailwind, in `frontend/`.
  Static build, no server-side rendering. Hosted on Cloudflare Pages.
- **Backend** — FastAPI (Python), in `backend/`. Holds the CMS API key,
  prices plans from a locally-loaded copy of CMS's public plan data, and
  proxies live doctor/medicine coverage checks to the CMS Marketplace API.
  Hosted on Azure Container Apps.
- **Plan data** — CMS's yearly [Exchange Public Use
  Files](https://www.cms.gov/marketplace/resources/data/public-use-files)
  (Rate PUF, Plan Attributes PUF, Benefits & Cost-Sharing PUF, Service Area
  PUF), loaded into one SQLite file **per state** by
  `backend/app/data_pipeline/load_puf.py` — see `docs/design.md`'s "Data
  quality" section for why per-state files, not one shared file.
- **No accounts, no database.** Nothing a user types is stored server-side;
  recent picks and preferences live only in the browser's local storage.

## Running it yourself

### Prerequisites

- Python 3.11+
- Node.js 20+
- A CMS Marketplace API key — free, request one at
  [developer.cms.gov/marketplace-api](https://developer.cms.gov/marketplace-api/).
  Expires every 60 days; see `docs/cms-api-key.md`.

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt

# Local dev reads the CMS key from a plain environment variable, not Key
# Vault (that path only exists in production — see backend/app/cms/secrets.py).
# .env.example documents every var this project uses, but nothing auto-loads
# it; just export the one you need directly:
set CMS_API_KEY=your-key-here   # Windows cmd; `export CMS_API_KEY=...` on macOS/Linux/PowerShell, `$env:CMS_API_KEY="..."` on PowerShell

python -m uvicorn app.main:app --reload --port 8000
```

On first run with no `PLAN_DB_DIR` set, the backend builds its plan
database under `./data` in the background — downloading CMS's public plan
files for the states in `PLAN_STATES` (defaults to every launched state;
set it to something small like `TX` for a faster local start) and writing
one SQLite file per state plus a shared ZIP→county lookup. This takes
roughly 20–30 seconds per state the first time; `GET /v1/data-version`
reports progress.

To gate a single state's pricing accuracy against live CMS data before
trusting it, see `automation/run_match_test.py`:

```bash
python automation/run_match_test.py --states TX
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

By default the frontend talks to the production backend. To point it at
your local backend instead, set `VITE_API_BASE_URL`:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

Then open the printed `localhost` URL.

### Running the test gate

```bash
cd backend
python -m tests.match_test                         # needs PLAN_DB_PATH + CMS_API_KEY env vars — see the file's docstring
# or, simpler, build + run in one step:
python ../automation/run_match_test.py --states TX,FL
```

## Deploying your own copy

The included GitHub Actions workflows (`.github/workflows/`) deploy to a
specific Cloudflare Pages project and Azure Container App that this
project's maintainers own — they won't work against your own accounts
without changes. To host your own copy:

1. **Frontend**: any static host that can serve a Vite build (`npm run
   build` in `frontend/`, deploy the `dist/` folder). Cloudflare Pages,
   Netlify, Vercel, or a plain S3 bucket all work.
2. **Backend**: any host that can run a Python ASGI app (FastAPI). Needs:
   - A place to persist the plan SQLite files between restarts (the
     production deploy uses an Azure Files share mounted at `/data`,
     since Azure Container Apps' local disk doesn't survive restarts —
     adjust `PLAN_DB_DIR` for whatever persistent storage your host
     provides).
   - The CMS API key, supplied via `CMS_API_KEY` (simplest) or wired
     through your own secret manager (the production deploy uses Azure
     Key Vault — see `backend/app/cms/secrets.py` and
     `docs/cms-api-key.md` for that pattern specifically, or just set
     `CMS_API_KEY` directly for anything else).
   - CORS configured for your frontend's origin (`backend/app/main.py`).
3. Update `frontend/src/lib/api.ts`'s `API_BASE_URL` default (or just
   always set `VITE_API_BASE_URL` at build time) to point at your backend.

The Azure/Cloudflare *resource names* in this repo (Container App name,
ACR name, Key Vault name, resource group) are just this project's own
infrastructure labels, not secrets. Your Azure **tenant, subscription, and
client (app registration) IDs** are not hardcoded anywhere, though — set
them as GitHub Actions secrets (`AZURE_CLIENT_ID` / `AZURE_TENANT_ID` /
`AZURE_SUBSCRIPTION_ID`, under Settings → Secrets and variables → Actions)
for `backend_deploy.yml` to use, and in your own `.env` (see
`.env.example`) for the local `tools/az_*.ps1` scripts. None of this will
deploy anything for you without your own Azure/Cloudflare accounts and
your own values substituted in throughout.

## Contributing

Issues and pull requests are welcome. Please don't include real household
data (names, real doctors, real income) in any test fixture or bug
report — use made-up data, same as the existing tests do.

## Security

See [`SECURITY.md`](SECURITY.md) for how to report a vulnerability.

## License

MIT — see [`LICENSE`](LICENSE).
