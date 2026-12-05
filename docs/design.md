# Marketplace Health Plan Finder — High-Level Design

Dec 2, 2026 · Madhu Rao, Nivi Labs

## The problem

Shopping on HealthCare.gov means paging through 4 to 5 screens of plans, adding each medicine and doctor as a filter, and then comparing plans one table at a time. From two years as an enrollee, that is slow and painful, especially for a family that has just lost job-based coverage.

**This tool does that filtering in one pass.** The user enters the family's ages, doctors, medicines, tax credit and cost preferences once, and gets a short list: the Top 3 and Top 10 plans that keep everyone's doctors and medicines. They then go back to HealthCare.gov with the plans they want and finish enrolling there.

## Summary

**Yes, this is doable, and mostly with official data.** CMS publishes the [Marketplace API](https://developer.cms.gov/marketplace-api/), the same API that powers Window Shop and Plan Compare on HealthCare.gov. It already does the three hard parts: it estimates the premium tax credit (APTC), checks whether a plan covers a given doctor (by NPI), and checks whether it covers a given drug (by RxCUI).

The app adds the parts HealthCare.gov does not have. People choose a preference profile (Low, Medium or High) and adjust sliders for copay, deductible and out-of-pocket max. The app then scores every eligible plan and shows a ranked **Top 10**, with the **Top 3** highlighted and each pick explained.

**Scope:** households who have already applied on HealthCare.gov and been told they qualify for a monthly tax credit. For example, a family that lost job-based coverage and does not qualify for Medicare or Medicaid. The app is free for users. Version 1 has no ads; ads come in a later phase.

The main limits:

- The API key must be requested from CMS and expires every 60 days.
- Results come 10 plans per call, so each search needs several calls and caching.
- The app is information only. It compares plans and links to HealthCare.gov, where people enroll on their own. It never enrolls anyone or earns commissions.

## Goals and user flow

**Goal:** a household that qualifies for a monthly tax credit finds, in under 5 minutes, the 10 HealthCare.gov plans that keep everyone's doctors and medicines at the costs they prefer.

**Who it's for:** people who have finished their HealthCare.gov application and have an eligibility notice showing a monthly tax credit. A typical user is a family that just lost job-based coverage and does not qualify for Medicare, Medicaid or CHIP.

**Not in scope:** user accounts or logins, storing personal data on a server, Medicare plans, Medicaid or CHIP, states that run their own marketplace, employer coverage, dental-only plans, and enrolling people in a plan.

**User flow**

1. **What are you shopping for?** The first screen has four choices. Only the first continues into the app; the others go straight to the right place, so nobody gets wrong results.
   - HealthCare.gov plan with a tax credit: continue.
   - Medicare: link to Medicare.gov's plan finder.
   - Medicaid or CHIP: link to the state's Medicaid site.
   - The ZIP code is in a state that runs its own marketplace (found from the ZIP): link to that state's site.
2. **Tax credit:** enter the monthly amount from the eligibility notice. Also say whether the notice shows extra savings on Silver plans (cost-sharing reductions), which lower Silver deductibles and copays. The user can choose to use less than the full credit.
3. **Family members:** ZIP code once, then one row per person, labeled Parent 1, Parent 2, Child 1 and so on: age, tobacco use, doctors and medicines. No names, income or other personal details are asked for. Each doctor and medicine is marked **Must keep** or **Nice to have**. A checkbox confirms that everyone listed is on the HealthCare.gov application; that is the user's responsibility.
4. **Preferences:** pick Low, Medium or High, fine-tune the copay, deductible and out-of-pocket max sliders, choose expected care use, and optionally adjust the ranking weights.
5. **Results:** the Top 3 at the top, each with a one-line reason, then the Top 10 table. A switch shows **Family total** or **Per person**:
   - Family total: household premium after the tax credit, family deductible, family out-of-pocket max, estimated cost for the year.
   - Per person: each member's share of the premium, their own deductible and out-of-pocket limit, and a check for each of their doctors and medicines.
6. **Compare and act:** open up to 3 plans side by side, view the plan's brochure, list of covered drugs and list of in-network doctors, then go to HealthCare.gov to enroll.

## Screens and UX

There are four short input screens, a results screen and a comparison screen. A step bar shows 1 to 4, Back works everywhere, and every input can be changed from the results screen without starting over.

&#91;embedded content: screen flow · 6 screens, 2 exits\]

| Screen | What the user sees and does | Key details |
| --- | --- | --- |
| 1 · Start | "What are you shopping for?" with four choices, and a ZIP code box | A line under the title: "We don't ask for names or income. Nothing you enter is saved on our servers." Out-of-scope choices go straight to the right site |
| 2 · Tax credit | Monthly tax credit from the eligibility notice; "Does your notice show extra savings on Silver plans?" (Yes, No, Not sure); a switch to use less than the full credit | A small picture shows where the amount appears on the notice. "Not sure" shows plans both ways |
| 3 · Family | One row per person: Parent 1, Parent 2, Child 1, with **Add child**. Each row has age, a tobacco Yes/No switch, and doctor and medicine search boxes | Picks show as chips with a **Must keep** switch. Recent picks from this browser appear first. A checkbox confirms everyone listed is on the HealthCare.gov application |
| 4 · Preferences | Three profile cards (Low, Medium, High), then the copay, deductible and out-of-pocket max sliders, care use, and a folded **How we rank** panel | Each slider also has a number box for typing an amount. A **Strict** switch sits beside each slider |
| 5 · Results | Top 3 cards with reasons, the Top 10 table, the **Family total / Per person** switch, and a line such as "14 plans removed: 9 don't include Dr. Lee" | Sliders stay in a side panel (a bottom sheet on phones) and re-rank instantly. Tick up to 3 plans to show a **Compare** bar |
| 6 · Compare | The comparison report (see Comparing up to 3 plans) | Print or save as PDF; links to each plan's documents and to HealthCare.gov |

**Empty and error states:**

| Situation | What the user sees |
| --- | --- |
| No plan keeps every must-keep doctor and medicine | "No plan covers everyone on your must-keep list." Shows which pick removed the most plans, offers to make it nice-to-have, and lists the closest plans |
| Doctor or medicine not found | Spelling tips, and for doctors a hint to search by practice name |
| A medicine's coverage is unknown | "Unknown" badge with a link to the plan's drug list, never shown as covered |
| Coverage checks are slow | Results appear right away; unfinished checks show "Checking…" and fill in |
| Tax credit is more than a plan's premium | Net premium shows as $0 |
| ZIP is in a state with its own marketplace | A short note and a link to that state's site |

**Accessibility and language:** meet WCAG 2.2 AA. Every slider works by keyboard and has a typed-amount box. Color is never the only signal: checks use icons and words too. Plain words, with a help icon on terms such as deductible and coinsurance. English and Spanish from day one (below).

**Day-one requirements:**

| Requirement | How it works |
| --- | --- |
| Light and dark mode | Follows the device setting on first visit. A switch in the header overrides it, and the choice is remembered in the browser. Cost bars, badges and highlights use theme colors and are checked for contrast in both modes. |
| Modern browsers | Latest two versions of Chrome, Edge, Firefox, Safari on Mac and iPhone, and Samsung Internet. Layout works from 360 px phones up to wide desktop screens. No Internet Explorer. |
| English and Spanish | English by default, or Spanish when the browser's language is Spanish. An **English / Español** switch in the header changes every screen at once and is remembered in the browser. |

Notes on Spanish:

- All app text lives in translation files, reviewed by a native Spanish speaker. Help text for terms such as deductible and coinsurance is translated too.
- Plan names and benefit wording from CMS come in English and are shown as they are. The app's own labels around them are in Spanish.
- Where an insurer offers a Spanish Summary of Benefits, the link points to it.
- Dollar amounts and numbers use the same format in both languages.

## Data source: CMS Marketplace API

Every input maps to an existing endpoint, so the app builds no plan data of its own. Base URL: `https://marketplace.api.healthcare.gov/api/v1` ([API spec](https://developer.cms.gov/marketplace-api/api-spec)).

| Need | Endpoint | What it returns |
| --- | --- | --- |
| ZIP to county | `GET /counties/by/zip/{zip}` | County FIPS code, needed for every plan search |
| Tax credit estimate (not used: users type the amount from their notice) | `POST /households/eligibility/estimates` | APTC amount, cost-sharing reduction level, Medicaid/CHIP flag |
| Doctor lookup | `GET /providers/autocomplete` | Matching doctors and their NPI (needs 3+ letters, ZIP, type) |
| Medicine lookup | `GET /drugs/autocomplete` | Matching drugs and their RxCUI (needs 3+ letters) |
| Plan search | `POST /plans/search` | Plans with `premium`, `premium_w_credit`, `deductibles`, `moops`, benefit copays/coinsurance, `oopc` estimate |
| Doctor coverage | `GET /providers/covered` | Covered or not, per NPI and plan |
| Drug coverage | `GET /drugs/covered` | Covered, GenericCovered, NotCovered or DataNotProvided, per RxCUI and plan |
| Side-by-side detail | `POST /plans` | Full details for several plans at once |

**Useful built-in features of `/plans/search`:**

- Filters for `drugs` (RxCUIs), `providers` (NPIs), `deductible`, `premium`, `metal_levels`, `types` (HMO, PPO, EPO, POS) and `hsa`.
- `aptc_override` sets the tax credit the user chose instead of the estimate.
- Sorting by `premium`, `deductible`, `oopc`, `total_costs` or `quality_rating`.
- An `oopc` estimate of yearly out-of-pocket costs, filled in only when age, gender and `utilization_level` are sent.

**Limits:**

- 10 plans per call, paged with `offset`. A county with 80 plans takes about 8 calls.
- Keys are rate limited (the limit shows in the response headers), expire every 60 days and are requested from CMS.
- CMS says the API is for live use by apps, not for copying the whole dataset.

**Second source: CMS public use files.** CMS publishes yearly downloadable files of every HealthCare.gov plan ([Exchange PUFs](https://www.cms.gov/marketplace/resources/data/public-use-files)). The [Rate PUF](https://catalog.data.gov/dataset/rate-puf-py2026) has premiums by age, tobacco use and location, the Plan Attributes PUF has deductibles, out-of-pocket maximums and HSA eligibility, the Benefits and Cost-Sharing PUF has per-visit copays and coinsurance, and the Service Area PUF has the county-by-county list of where each issuer actually sells (not just where it prices — see Data quality below). Loading these into the app's own database means plan search and premium math need no API calls at all.

One database per state, not one shared file. Early builds combined every state's data into a single SQLite file. A household's premium lookup is keyed by the plan's "rating area" (a label like "Rating Area 4"), and it turned out most states reuse the same small set of area numbers — Arizona, Michigan, Ohio and Texas all have a "Rating Area 4," for instance. A request for Arizona plans could accidentally also match Michigan's, Ohio's and Texas's rows with the same label, once enough states shared one file for a collision to actually happen. Splitting into one SQLite file per state (plus one small shared file for the ZIP-to-county lookup, which doesn't vary by state) makes that whole class of bug impossible rather than something to filter around, and it means a household's request only ever opens the one file it needs.

## Handling the API rate limit

CMS does not publish the rate limit; each key's limit appears in the response headers. The design does not depend on knowing it: most searches never call CMS, and the calls that remain go through one throttled client.

| Layer | What it does | Effect on CMS calls |
| --- | --- | --- |
| Local plan database | Loads the yearly CMS public files for HealthCare.gov states and computes premiums for each household | Plan search and premiums: none |
| Coverage cache | Keeps each "does plan X cover doctor or drug Y" answer for 24 hours. These are public facts, not personal data | Doctors and drugs already checked: none |
| Batched calls | Sends many plan IDs and many doctors or drugs in one coverage call | One call per batch instead of one per plan |
| Merged requests | Identical calls in flight at the same moment share one answer | Busy moments do not multiply calls |
| Typeahead limits | Browser waits 300 ms after typing stops and needs 3+ letters; backend caches answers per prefix for 24 hours | Few calls per name typed |
| Throttled client | One shared outbound client with a token bucket sized from the remaining quota in response headers. On a 429 error it waits with exponential backoff plus random jitter | Stays under the limit |
| Graceful slowdown | When quota runs low, results show right away with unfinished checks marked "Checking…", filled in as they finish | Users never see an error page |

Operations:

- Ask CMS for the production limit before launch, and for a higher one ahead of open enrollment. Use one key; never spread traffic over several keys to get around the limit.
- Dashboard of calls per minute, cache hit rate and 429 errors, with an alert at 80% of the limit.
- Once a day, compare premiums computed from the public files with the API for a few test households. If they differ, switch plan search back to the API until the files are fixed.

## Data quality: what we found widening past Texas, and how we handle it

The public use files are the official record, but they are filed by hundreds of insurers across 50 states and are not perfectly clean. Widening from a Texas-only prototype to all 50 states surfaced several real gaps — some affected every state from day one, not just the new ones. None were theoretical: each was confirmed against CMS's own live Window Shop data before being treated as a bug, and each is now covered by the automated match-test gate so it cannot silently come back.

| Issue | What went wrong | How we handle it |
| --- | --- | --- |
| Drug deductible hidden behind medical | Some plans track the deductible for medicines separately from the deductible for medical care, and the separate drug figure can be *higher*. Reading only the combined/medical field showed "$0 deductible" on a plan that actually had a $3,000 drug deductible — misleading for exactly the households this app is built for, since matching medicines is its core purpose. Affected close to 1,000 plans nationwide, in every state, not just new ones. | Load both figures. Show the drug deductible on a plan's card, in the plan table and in the comparison grid whenever it differs from the medical one; a "Strict deductible" filter checks the higher of the two, not just the medical one. |
| County name spelling is not consistent | CMS's own ZIP-to-county lookup returns "Saint Johns" for one Florida county but our hand-entered rating-area table had "St. Johns" — a mismatch that silently made two Florida counties unpriceable with no error, for as long as Florida had been live. The same county can come back spelled differently depending on which state files it. | Normalize every county name the same way before comparing it — strip periods, treat "Saint," "St." and "St" as the same word — instead of trying to match each state's filing style one county at a time. |
| A plan can be priced where it isn't sold | Premiums are filed by "rating area," a region that can span several counties, but an issuer doesn't always sell in every county of that region. Pricing every plan rated for the whole region, not just the counties the issuer actually serves, showed real users plans that were never actually available to them — more than double the real count, in one Arizona county. | Load the separate Service Area public use file, which lists exactly which counties each issuer sells in, and only show a plan where the issuer actually sells. When we have no service-area record for a plan at all, it's shown rather than hidden — the same "unknown, don't guess no" rule used for doctor and medicine coverage. |
| The same filing can be tagged two different ways | One state's public use file listed a plan's sales region under one label for its small-group product and never filed the matching label for its individual-market product — even though the geography is the same regardless of market. Filtering strictly by market type silently treated that plan as having no service-area data at all. | Load every region filing regardless of which market CMS tagged it under; the region a plan actually ends up matched to is still controlled by its own filing, not by trusting the market label alone. |
| On-exchange and off-exchange plans share an ID | Every plan that is sold both on and off HealthCare.gov files as two rows under the same base plan ID — one for each sales channel. A filter meant to find "the standard plan" matched both, occasionally picking the off-exchange row, which doesn't carry the tax credit and is never shown by HealthCare.gov's own Window Shop. | Filter for the on-exchange row specifically, everywhere a plan's standard figures are read. |
| A state's own source pages have typos | CMS's own published rating-area reference pages for a few states contained a misspelled county name and, in two states, area subtotals that didn't add up to the state's real county count. | Every state's county-to-area table is checked at startup against that state's real county count from the US Census; a missing or misspelled county fails loudly immediately rather than silently mispricing a ZIP later. |
| A yearly filing can list a product that no longer exists | One state's yearly file still listed an issuer/plan combination that CMS's live system no longer serves at all — most likely a company that re-filed under a new ID and the old one was never fully retired from the yearly file. | Accepted as a known limit of using a once-a-year file: closing it fully would mean checking plan availability against the live API on every request, which defeats the purpose of pricing from the offline file. Flagged in the automated test as an expected, documented gap rather than a bug to chase. |
| A state can leave HealthCare.gov after being added | Three states (Georgia, Illinois, Oregon) switched to running their own exchange partway through this rollout, after they were believed to still be on HealthCare.gov. | Before adding any state to the local pricing database, check live whether CMS's own plan-search API still accepts it — catches a state that has already left before time is spent building its data. The app also re-checks this for a state already believed to be on HealthCare.gov once a day, so a future switch is caught automatically instead of silently showing wrong prices until someone notices. |

**The common thread:** nothing here was caught by eyeballing the data. Every one of these was found because the automated match-test gate compares our numbers against CMS's own live Window Shop for real households, not just once at launch but every time a state is added or re-checked — and a couple were found specifically because adding more states made a gap big enough to notice. The gate is the thing that makes "clean until proven otherwise" an actual practice instead of a hope.

## Preference profiles and sliders

Each profile is a preset for the three sliders. Moving any slider switches the profile to **Custom**. All amounts are for one person. For a family, the deductible and out-of-pocket max are compared against the plan's family amounts, which are usually 2× the individual amounts.

| Profile | Copay per doctor visit | Max deductible | Max out-of-pocket | Who it fits | Typical plans |
| --- | --- | --- | --- | --- | --- |
| **Low** (pay more each month, little at visits) | $0–$20 | $500 | $3,000 | Frequent care, ongoing conditions, regular specialist visits | Gold, Platinum, Silver with cost-sharing reductions |
| **Medium** (default) | $25 | $2,000 | $5,000 | A few visits a year, a couple of regular prescriptions | Silver, lower-deductible Gold |
| **High** (lowest monthly premium) | $60 or "after deductible" | $7,500 | Federal limit for the year | Healthy, mostly preventive care, wants protection against big bills | Bronze, HSA-eligible |

**Slider ranges:**

| Slider | Minimum | Maximum | Step |
| --- | --- | --- | --- |
| Copay per primary care visit | $0 | $100 | $5 |
| Deductible | $0 | Highest deductible in the user's county | $250 |
| Out-of-pocket max | $0 | Federal limit for the year | $250 |

The slider limits come from the `ranges` that each search returns, so a slider never goes past what is actually offered in that county.

How the sliders work:

- **Slider value is a target, not a hard cutoff.** A plan $200 over the deductible target loses a few points instead of disappearing. This keeps Top 10 from coming back empty.
- **"Strict" toggle** next to each slider turns it into a hard filter for people who mean it.
- **Expected care level** (low, medium or high) is passed to the API's out-of-pocket estimate and sets the default weights below.

## Filtering and ranking

Plans go through three stages: remove any plan that fails a must-have, estimate what each remaining plan really costs for the year, then score how well it fits the sliders.

1. **Hard filters (removed from the list)**
   - Every **Must keep** doctor is in network (`/providers/covered`).
   - Every **Must keep** medicine is `Covered` or `GenericCovered`. GenericCovered passes but carries a note: "Covered as the generic version only."
   - Any slider with **Strict** turned on.
2. **Estimated cost for the year** (the main number shown to the user)
   - Premiums: 12 × the premium after the tax credit (`premium_w_credit`, or the premium recalculated with the user's own credit amount).
   - Out-of-pocket: the API's `oopc` estimate for the chosen care level, never more than the plan's out-of-pocket max.
3. **Fit score (0 to 100; Medium defaults shown)**
   - **Cost (45%):** lowest yearly cost in the results gets full points.
   - **Slider fit (35%):** points come off for each dollar a plan's copay, deductible or out-of-pocket max is over the user's target.
   - **Nice-to-have doctors and medicines (10%):** share of them the plan covers.
   - **Quality rating (10%):** the plan's CMS star rating. Plans with no rating get a neutral score.

### Ranking weights: shown to users and adjustable

The score blends four factors. Must-keep doctors and medicines are not one of them, because plans that miss one are already removed. The weights decide what matters most among the plans that are left.

| Factor | What it measures | How it is scored (0 to 100) | Why it is in the score |
| --- | --- | --- | --- |
| Cost | Yearly premiums after the tax credit, plus expected out-of-pocket costs at the chosen care level | Cheapest plan gets 100; others lose points in proportion to how much more they cost | It is the money the family actually spends |
| Slider fit | How far the copay, deductible and out-of-pocket max are over the user's targets | 100 when all three are within target; points off for each dollar over | It reflects how the family wants to pay: steady and predictable, or cheap each month |
| Nice-to-have coverage | Share of the nice-to-have doctors and medicines the plan covers | 100 when all are covered | Breaks ties between plans that already keep every must-keep |
| Quality | CMS star rating, 1 to 5 | 5 stars = 100, 1 star = 0, no rating = 50 | Reflects member experience and care quality; many new plans have no rating yet, so it stays small |

**Default weights by profile (each row adds up to 100):**

| Profile | Cost | Slider fit | Nice-to-have | Quality |
| --- | --- | --- | --- | --- |
| Low (predictable costs) | 30 | 45 | 15 | 10 |
| Medium | 45 | 35 | 10 | 10 |
| High (lowest premium) | 60 | 25 | 5 | 10 |

**Why these defaults:** cost leads because it is most families' first worry after losing a job. Slider fit comes second because it is how users said what they want. Nice-to-have and quality are kept small as tie-breakers. These are starting points to tune with user testing.

**In the app:** a **How we rank** panel shows the four weights as sliders. Moving one rebalances the others so they always add up to 100, and **Reset** returns to the profile's defaults. Each plan shows a small bar splitting its score into the four parts, so users see why it ranks where it does. Ads never change the ranking.

**Top 10** is the 10 highest scores. **Top 3** are picked so they are not three near-copies of the same plan:

| Pick | Rule | Example reason shown |
| --- | --- | --- |
| Best match | Highest score | "Keeps all 3 doctors and both medicines; $28 copay is closest to your $25 target." |
| Lowest total cost | Lowest estimated cost for the year | "About $1,100 a year less than Best match at medium care use." |
| Best protection | Lowest out-of-pocket max among plans scoring 70+ | "Worst case for the year is $4,000 instead of $9,000." |

If one plan wins two picks, the next-best plan for that rule takes the spot.

## Comparing up to 3 plans

Users tick up to 3 plans in the results and open a comparison report. HealthCare.gov shows the same choice as one long table. This report starts with what each plan would cost this family, then shows only the metrics that change the decision, and ends with links to each plan's full documents.

**Report layout, top to bottom:**

1. **Plan cards:** one column per plan with name, insurer, metal level, plan type, monthly premium after the tax credit, score and any Top 3 badge. Each card can be removed or swapped for another plan.
2. **Yearly cost at a glance:** one bar per plan on a shared dollar scale. The solid part is premiums, the lighter part is expected out-of-pocket costs, and a thin line runs out to the worst case (premiums plus out-of-pocket max).
   - A **Care use** slider (Low, Medium, High) moves the expected costs as the user drags it.
   - **Life event** buttons swap in a cost example: having a baby, managing diabetes, a simple fracture, or a serious illness such as cancer.
   - The cheapest plan for the current setting is marked.
3. **Your doctors and medicines:** one row per doctor and per medicine, grouped by person, with Covered, Generic only, Not covered or Unknown for each plan.
4. **Key metrics:** one row per metric, in the groups below. The best value in each row is highlighted. Rows where all three plans are the same fold into one line ("4 rows are the same"), which can be opened.
5. **Full details:** links for each plan to its documents, and a link to HealthCare.gov, where the user enrolls on their own.

&#91;embedded content: mock-up · yearly cost bars with care-use slider and life events\]

In this example the Bronze plan is cheapest in a typical year, but all three have similar worst cases. Choosing "Having a baby" or High care use can change which plan comes out cheapest.

**Metrics shown and where they come from:**

| Group | Metric | Source |
| --- | --- | --- |
| Costs | Monthly premium after tax credit, family and per person | Plan database |
| Costs | Deductible, individual and family; separate drug deductible if any | `deductibles` |
| Costs | Out-of-pocket max, individual and family | `moops` |
| Everyday care | Primary care visit, specialist visit, urgent care | `benefits` cost sharing |
| Everyday care | Generic, preferred brand and specialty drugs | `benefits` cost sharing |
| Hospital and surgery | Emergency room, hospital stay, outpatient surgery, imaging (CT or MRI) | `benefits` cost sharing |
| Life events | Having a baby, managing type 2 diabetes, simple fracture | `sbcs` cost examples (baby, diabetes, fracture) |
| Life events | Serious illness such as cancer | Worst case: out-of-pocket max |
| Network and rules | Plan type in plain words (HMO: in-network only, usually needs referrals; EPO: in-network only, no referrals; PPO: some out-of-network coverage; POS: referrals, some out-of-network) | `type` |
| Network and rules | Referral needed for specialists; national network | `specialist_referral_required`, `has_national_network` |
| Extras | HSA eligible, 3-month mail-order drugs, disease programs (for example diabetes, pregnancy) | `hsa_eligible`, `rx_3mo_mail_order`, `disease_mgmt_programs` |
| Quality | Overall star rating, plus member experience, medical care and plan administration ratings | `quality_rating` |

Each cell shows the plan's own wording, such as "$30 copay" or "20% after deductible", with a help icon that explains the term. The API does not fix benefit names, so the backend keeps a mapping from each insurer's benefit names to these rows. A benefit it cannot map shows "See plan details".

**Full-detail links for each plan** (opened in a new tab; they are the insurer's own files):

- **Summary of Benefits and Coverage** (`benefits_url`)
- **Plan brochure** (`brochure_url`)
- **Covered drug list** (`formulary_url`)
- **Doctor and hospital directory** (`network_url`)

**Also:** a **Print or save as PDF** button makes a clean one-page copy in the browser, so nothing is sent to the server. On phones, each plan becomes a card the user swipes between, with the metric names fixed on the left.

## Architecture

A thin web app talks to one backend. The backend holds the CMS key, calls CMS, caches results and runs all the ranking. This matches the CalendarOCR stack (FastAPI on Azure Container Apps), so backend hosting and deployment can be reused. The web app is hosted on Cloudflare Pages, like nivilabs.ai, and Cloudflare also sits in front of the backend.

&#91;embedded content: architecture · web app, backend, CMS API\]

One recommendation request runs like this:

1. Find the state and county from the ZIP (a small, state-independent local lookup table) and use the tax credit the user entered.
2. Open that state's plan database, pull the county's plans, keep only the ones the issuer actually sells in that county (the Service Area PUF — see Data quality below), and compute each member's premium, then the household's net premium.
3. Check the must-keep doctors and medicines through the CMS API (cached, batched, throttled) and remove plans that miss any.
4. Check the nice-to-have doctors and medicines for the plans that remain.
5. Score with the user's weights and return the Top 3 and Top 10, with family and per-person figures.

Plan data for a county changes about once a year, so cached searches make repeat visits and slider changes fast.

## Hosting and repository

The web app runs on Cloudflare Pages and the backend stays on Azure Container Apps behind Cloudflare. The code lives in a private GitHub repo that becomes open source after testing.

| Part | Where it runs | Notes |
| --- | --- | --- |
| Web app | Cloudflare Pages, on a nivilabs.ai subdomain (for example planfinder.nivilabs.ai) | Static files; same setup as nivilabs.ai |
| Backend (FastAPI) | Azure Container Apps | Same stack as CalendarOCR; accepts browser calls only from the Pages site |
| Front door for the backend | Cloudflare | DNS, TLS, firewall and rate limiting, so bots cannot burn the CMS quota |
| CMS API key | Azure Key Vault | Other secrets in Cloudflare secrets; never in the repo |
| Usage counts | Cloudflare Web Analytics | No cookies and no user inputs |

An all-Cloudflare backend (Python Worker, D1 database, KV cache, Durable Object throttle) is possible later, but not for version 1.

**Repository and open-source plan:**

- **Private GitHub repo now, public after testing.** Everything is written as if it were already public, because the history goes public too.
- **Never in the repo:** API keys or `.env` files (only `.env.example`), the large CMS data files (only the script that downloads them), and real household data in tests. GitHub secret scanning and push protection are on from day one.
- **License:** MIT, unless decided otherwise.
- **Before going public:** README, LICENSE, SECURITY.md (how to report a problem), and the disclaimer "Information only. Not affiliated with HealthCare.gov or CMS."

## App API

The web app calls only its own backend, and the backend alone holds the CMS key. Profile presets and slider limits come from the backend, so there is one source of truth and the frontend holds no business rules.

| Endpoint | Input | Output |
| --- | --- | --- |
| `GET /v1/profiles` | none | Low, Medium and High presets: slider targets, default ranking weights, slider steps |
| `GET /v1/start?zip=` | ZIP | State, county, whether the state uses HealthCare.gov, and links for Medicare, Medicaid and the state's own marketplace |
| `GET /v1/doctors?q=&zip=` | 3+ letters of a name, ZIP | Doctors with NPI, specialty, address |
| `GET /v1/medicines?q=` | 3+ letters of a drug name | Drugs with RxCUI, strength, form |
| `POST /v1/plans/recommend` | ZIP; members as Parent 1, Parent 2, Child 1… (age, tobacco use, doctors with must-keep flag, medicines with must-keep flag); monthly tax credit to use; Silver savings level; sliders and strict flags; care level; ranking weights | `top3` with reasons and `top10`, each with family totals, a per-person breakdown and the score split into its four parts; counts of plans removed and why; slider limits for the county |
| `POST /v1/plans/compare` | Up to 3 plan IDs, members, tax credit | The comparison report: grouped metrics, cost bars for each care level and life event, doctor and medicine checks, and links to each plan's documents |

**When sliders move:** the browser sends the same request again with the new values. The backend keeps no sessions. It caches only public plan data, so re-scoring takes well under a second and needs few or no new CMS calls.

## Privacy: nothing personal is stored

The app has no logins and stores no personal data on its servers. What a user types stays in their own browser, and the backend only sees it while a search is running.

| Data | Where it lives | How long |
| --- | --- | --- |
| Doctors and medicines picked (name, NPI, RxCUI) | User's browser (local storage) | Until the user clears it |
| Household (ZIP, ages, tobacco use) | User's browser, only if they tick **Remember on this device** | Until the user clears it |
| Tax credit amount, profile and slider settings | User's browser | Until the user clears it |
| A search request | Backend memory, only while the request runs | A few seconds |
| Backend cache | Public plan data only: plans by county and year, and which plans cover which doctor or medicine | Until CMS publishes new data |

**No names are collected.** Members are labeled Parent 1, Parent 2, Child 1 and so on, with only age, tobacco use, doctors and medicines. Income is not needed, because users type the tax credit from their eligibility notice. Anything a user types is never saved on the server.

- **Suggestions while typing:** doctors, medicines and providers the user picked before appear first, from the browser. Live results from the backend follow.
- **Clear my data** button erases everything stored on the device. A private browsing window keeps nothing after it closes.
- **Server logs** record only status, timing and errors. They never hold doctors, medicines or ages.
- **If the browser blocks storage,** the app still works but does not remember anything between visits.
- **Trade-off:** with no accounts, picks do not follow the user to another device or browser.

## Making money: ads (later phase)

Version 1 ships with no ads. When ads come in a later phase, they must be contextual only. Contextual ads match the page's topic (health insurance), never the person, so the no-personal-data promise still holds. Google's publisher policy already forbids targeting personalized ads on [health or medical information](https://support.google.com/publisherpolicies/answer/15101728?hl=en), so this is also the rule the ad networks set.

- **No tracking:** no ad cookies, no retargeting, no audience lists. Use the ad network's non-personalized mode.
- **Nothing typed reaches the ad network:** no ZIP, ages, doctors or medicines in ad requests or page URLs.
- **Ads never affect the ranking.** If sponsored listings are ever added, they are labeled "Ad" and shown apart from the Top 3 and Top 10.
- **Placement:** on the start screen and below the results, never inside the plan list or between the Top 3 cards.
- **Ad source:** start with a general network in non-personalized mode. Agent ads are allowed only with safeguards: a current Texas license and HealthCare.gov registration checked before any ad runs, labeled "Ad · Licensed agent", click-through only with nothing about the user in the link, a notice before leaving the app, payment per view or click and never per lead or enrollment, and removal on the first complaint.

**Ad software is its own project.** It needs an intake form for advertisers, license and registration checks, ad review and approval, billing, reporting and complaint handling. It is planned for phase 3 and does not block version 1.

## Compliance, privacy and risks

The biggest risks are wrong network data and the regulatory line between helping people compare plans and helping them enroll. Both have clear mitigations.

| Risk | Impact | Mitigation |
| --- | --- | --- |
| App mistaken for an enrollment site or an agent | Users expect to enroll or get advice here; legal exposure | Information only, in every version: no enrollment, no commissions, no agent partners. Every page says "Information only. Enroll at HealthCare.gov." A lawyer reviews this wording and the ads before launch. |
| Ads seen as endorsements or as revealing health interest | Users lose trust; ad network policy violations | Contextual ads only, labeled, never in the ranked list, never fed user inputs. |
| Doctor network data is out of date | A user picks a plan their doctor does not actually take | Show "Confirm with your doctor's office" on every doctor check. Show the data date from `GET /versions`. |
| Drug shows `DataNotProvided` | Unclear whether a medicine is covered | Treat it as "unknown", never "covered". Link the plan's drug list. |
| User enters the wrong tax credit or leaves out a family member | Net premiums are wrong | Ask for the amount exactly as on the eligibility notice. A checkbox confirms everyone listed is on the HealthCare.gov application. |
| Sensitive data (ages, medicines) | Privacy harm if leaked | Store nothing personal on the server: no accounts, no user database, no request contents in logs. Recent picks stay only in the user's browser (see Privacy). Encrypt in transit. Check whether the FTC Health Breach Notification Rule applies. |
| User is in a state with its own marketplace, or needs Medicare or Medicaid | Wrong or empty results | Out of scope. The start screen finds the state from the ZIP and sends the user to the right site. |
| CMS key expires every 60 days or hits rate limits | App slows down in open enrollment | See Handling the API rate limit. Alert before the key expires. |
| Premiums computed from the public files drift from HealthCare.gov | Wrong prices shown | Daily comparison against the API for test households, with automatic fallback to the API. |

## Quality targets and testing

These are proposed targets for version 1, to confirm during the prototype.

| Area | Target |
| --- | --- |
| First results after Preferences | Under 3 seconds for 95% of searches |
| Re-ranking after a slider moves | Under 300 ms |
| Uptime during open enrollment (Nov 1 to Jan 15) | 99.5% |
| Plan data freshness | Public files loaded within a week of each CMS release; coverage answers no older than 24 hours |
| Privacy | Zero personal inputs in server logs or storage, checked by an automated log scan |

**Testing:**

- **Match test:** at least 5 test households (different ages, sizes, tobacco use and Silver savings) must match HealthCare.gov Window Shop on net premiums, deductibles, out-of-pocket max and doctor and drug checks. This is the gate for the public beta.
- **Unit tests** for premium math (age rating, tobacco rates, how many children are charged, tax credit applied only up to the premium) and for the scoring.
- **Load test** at 5× expected open-enrollment traffic, with the CMS client throttled, before November.
- **Usability test** with 5 to 8 people who recently shopped on HealthCare.gov, watching the family screen and the comparison report most closely.

**Usage numbers without personal data:** count only screen views, step completion and button clicks, with no inputs attached, using Cloudflare Web Analytics (no cookies) and no other trackers.

## Roadmap and open questions

Started with a Texas-only prototype that compares plans and links out to HealthCare.gov. The app stays information only in every phase.

&#91;embedded content: roadmap · 3 phases, 2 gates\]

The first gate: for 5 test households, the Top 10 net premiums, deductibles and doctor/drug checks match what HealthCare.gov Window Shop shows.

**Status (Dec 2026): the gate passed, and coverage widened to all 50 states + DC.** Each HealthCare.gov state was added only after passing its own 5-household match-test gate, not assumed to behave like Texas — a few did behave differently (see Data quality below). Of the 51 jurisdictions, 29 run on the local plan database (premiums priced from the public use files); the other 21 states plus DC run their own ACA exchange instead of HealthCare.gov and link out from the start screen, same as the original design. An automated script (one command) rebuilds the gate for any state or the whole country and prints a pass/fail per state, so widening to a new state — or re-checking one CMS has already changed — is a repeatable, one-command check rather than a one-off manual pass.

**Open questions**

- [ ] Do the Marketplace API's terms allow showing ads next to its data? Ask CMS.
- [ ] What rate limit does a production key get, and can it be raised for open enrollment?
- [ ] Which ad network will serve contextual-only health insurance ads with no tracking?
- [ ] Can a family split into two plans (for example, parents and children on different plans)? Version 1 assumes one plan for everyone listed.
- [ ] Do premiums computed from the public files match HealthCare.gov for every test household, including tobacco rates and how children are counted?
- [ ] Build the web app in React or in Flutter web? Flutter web reuses CalendarOCR skills and code; React gives faster first loads and better search-engine visibility.

## Sources

- [CMS Marketplace API overview](https://developer.cms.gov/marketplace-api/)
- [Marketplace API spec](https://developer.cms.gov/marketplace-api/api-spec)
- [CMS Exchange public use files](https://www.cms.gov/marketplace/resources/data/public-use-files)
- [Rate PUF, plan year 2026](https://catalog.data.gov/dataset/rate-puf-py2026)
- [Google publisher policy: personalized advertising](https://support.google.com/publisherpolicies/answer/15101728?hl=en)
