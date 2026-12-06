# Promotion plan — get Plan Finder seen before Open Enrollment closes (12/15)

Written 2026-12-06. ~9 days left in Open Enrollment. This is a time-boxed plan,
not an evergreen SEO strategy — after 12/15 the audience and urgency both
disappear until next year's enrollment window, so everything here is
optimized for *this week*, not for ranking on Google in three months.

**Two different audiences, two different plans:**
1. **People shopping for a plan right now** (the actual users) — urgency-driven,
   found through community/social channels, not search (nobody has time to
   discover a new tool via SEO in 9 days).
2. **Developers / the open-source community** — can come later, less time
   pressure, but still worth doing this week while there's a concrete "it's
   live, it's helping real people during open enrollment" story to tell.

## 0. Technical fixes before posting anywhere (do first, ~30 min)

Right now `frontend/index.html` has no meta description, no Open Graph tags,
and no social preview image — meaning every link posted to Reddit, HN,
Twitter/LinkedIn, or a Facebook group will show up as a bare, ugly link
with no preview. This alone will meaningfully hurt click-through on every
channel below. Fix before posting:

- [ ] `<meta name="description">` — one sentence, user-facing (not "A React
      app that...").
- [ ] Open Graph tags (`og:title`, `og:description`, `og:image`,
      `og:url`) + `twitter:card` — needed for every social platform's link
      preview.
- [ ] An actual OG image (1200×630) — a screenshot of the Results screen
      (Top 3 cards) works well; it visually explains the product faster than
      any headline.
- [ ] `robots.txt` (trivial, allow-all) — not critical for a 9-day SPA push,
      but 2 minutes and removes one unknown.

*(I can implement all of these directly in the codebase — say the word.)*

## 1. Audience 1 — people who need a plan before 12/15

This is where the actual urgency and traffic should come from. Ranked by
expected effort-to-impact for a 9-day window:

### A. Subreddits (today/tomorrow — highest expected ROI this week)
- **r/HealthInsurance** — the single best-fit subreddit; it fills with
  "help me choose a plan" posts every December.
- **r/ACA** — smaller but 100% the right audience.
- **r/personalfinance** — bigger audience, less targeted, but "open
  enrollment ends in X days" posts get traction there every year.
- **r/Austin, r/Texas** (since TX is the only live state) — local
  relevance beats generality here.

**How to post, not what to avoid:** post as "I built this because [your own
2-years-as-enrollee story from design.md]" — a genuine builder's post with
the tool linked, not a drive-by "check out my app" link. Reply to existing
"which plan should I pick" threads with the tool where genuinely relevant,
rather than only making new posts — this is usually higher-converting and
less spam-flagged than cold posts.

### B. Local Facebook groups / Nextdoor (Texas-specific)
ACA shoppers skew older and less terminally-online than Reddit/HN's
audience — a lot of real decision-making happens in local Facebook groups
("Austin Moms," "[County] Community Board," etc.) and Nextdoor. These groups
often have an unwritten no-self-promotion norm — the move is a genuine
"heads up, enrollment deadline is the 15th, here's a free tool that helped
me compare plans" post, ideally from a personal account framed as a
neighbor's tip, not a brand account.

### C. Navigator / enrollment-assister organizations
HealthCare.gov maintains a network of federally-funded "Navigator"
organizations and certified application counselors who help people enroll,
often concentrated around libraries, community health centers, and
nonprofits — in Texas specifically, groups like **Foundation Communities**
and **United Ways of Texas** run enrollment assistance programs. These
organizations are exactly the kind of high-trust referrer that could point
dozens of people to the tool directly, and they're actively doing enrollment
outreach *this week*. Find a few Texas Navigator orgs, send a short,
genuine email explaining what the tool does and that it's free/open-source/
no-data-collected — offer it as a resource for the people they're already
helping. This is a cold-outreach long shot for a 9-day window, but one reply
could be worth more than any subreddit post.

### D. Local news (real long shot, but asymmetric upside)
Local TV/print outlets run "open enrollment deadline" reminder segments
every December and often look for a local expert or tool to feature.
A one-paragraph pitch to an Austin-based health or consumer reporter
("Austin software engineer built a free tool to help ACA shoppers compare
plans before Friday's deadline") is a 10-minute effort with a small chance
of real traffic if it lands. Low probability, but cheap to try.

## 2. Audience 2 — developers / open-source community

Less time-sensitive, but worth doing this week while "live, helping real
users during open enrollment" is a genuinely good hook (better than posting
it cold in February with no users yet).

- **Show HN** (news.ycombinator.com) — post yourself, weekday morning US
  time for best visibility. Strong HN angle already exists: "no accounts,
  no personal data stored, computes everything from public CMS data" is
  exactly the kind of privacy-first technical story HN responds to.
- **Product Hunt** — schedule a launch; gives a clean backlink plus a
  concentrated day of traffic/stars. Needs a short demo GIF or screenshots
  (have these already from the README).
- **r/opensource, r/SideProject** — straightforward fit.
- **GitHub topics** — tag the repo `healthcare`, `aca`, `open-source`,
  `fastapi`, `react`, `health-insurance` so it surfaces in GitHub's own
  topic browsing, which has lasting (not just launch-day) discovery value.
- **A short post on nivilabs.ai** telling the "why" story — gives every
  other channel something substantive to link to instead of a bare tool
  link, and is itself a durable SEO asset after 12/15 for next year.

## 3. What NOT to do

- **No paid ads** — this contradicts the project's own "no ads" design
  decision (`CLAUDE.md`) and would also look inconsistent with the
  privacy-first positioning that's the actual selling point.
- **Don't imply affiliation with HealthCare.gov/CMS anywhere in promotion
  copy** — the in-app disclaimer exists for a reason; a Reddit post or
  tweet that reads as "official" risks both misleading users and credibility
  if called out.
- **Don't oversell "best plan" claims** — frame as "compare and see
  tradeoffs," not "we'll tell you the best plan for you" — avoids
  edging into financial/insurance-advice territory the project isn't
  licensed for.

## 4. Tracking what's working

Cloudflare Web Analytics is already live on the Pages project (enabled
2026-12-04) — check it daily during this push to see which channel is
actually driving traffic, and double down there rather than spreading
effort evenly across every channel above. If a specific subreddit post or
the HN post spikes traffic, that's the channel worth a second post/follow-up
this week; the others can be deprioritized.

## 5. Suggested order of operations (9 days left)

| Day | Action |
|---|---|
| Today | Fix meta tags/OG image (section 0). Post to r/HealthInsurance, r/ACA. Send 2-3 Navigator-org emails. |
| Tomorrow | Post to r/Austin/r/Texas, 1-2 local Facebook groups. Check analytics from day 1, adjust. |
| Day 3 | Show HN post. GitHub topics tagged. |
| Day 4-5 | Product Hunt launch (pick a weekday). r/opensource, r/SideProject. |
| Day 6-7 | Follow up on anything that got traction (reply to comments, answer questions) — this matters more than new posts at this point. |
| Day 8-9 (12/13-12/15) | Last push: a "last chance before deadline" reminder post on whichever channel performed best. |

This is a living document — update it (or just note results inline) as
posts go out and traction (or lack of it) becomes clear, so next year's
open-enrollment push starts from data instead of guessing again.
