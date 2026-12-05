# Contributing

Issues and pull requests are welcome.

## Before you file a bug or open a PR

**Never include real household data** — names, real doctors, real income,
real ZIP+medical combinations that could identify someone. Use made-up
households in any bug report, test fixture, or screenshot, same as the
existing tests do (see `backend/tests/match_test.py` for the pattern).

For security vulnerabilities, don't open a public issue — see
[`SECURITY.md`](SECURITY.md) instead.

## Reporting a bug

Open an issue using the **Bug report** template. The more of this you can
fill in, the faster it's actionable:

- What you expected vs. what happened.
- Steps to reproduce, with made-up household data (ages, ZIP, doctor/drug
  search terms — not real ones).
- Screen/endpoint affected (Start, Tax credit, Family, Preferences, Results,
  Compare, or a specific `/v1/...` API route).
- Browser/OS, and whether it reproduces on `planfinder.nivilabs.ai` or only
  in a local dev build.

## Requesting a feature

Open an issue using the **Feature request** template. Since this app's scope
is intentionally narrow (see `CLAUDE.md`'s "Hard rules" and "Scope"), a
feature that adds accounts, server-side storage of personal data, ads, or
enrollment/commission flows is out of scope by design — explain how your
idea fits within "information only, no personal data on the server" before
proposing it.

## Pull requests

- Keep the "Hard rules" in `CLAUDE.md` in mind: no personal data on the
  server, no names (members are "Parent 1", "Child 1", etc.), tax credit is
  user-entered only, recent picks/settings stay in browser `localStorage`.
- Don't commit secrets, `.env` files, or CMS public use files — see the
  README's "Running it yourself" section for how those are fetched locally.
- Run the backend's `match_test.py` if you touch pricing/ranking logic — see
  `docs/STATUS.md` for how it's invoked and what it checks.
- Small, focused PRs are easier to review than large ones bundling unrelated
  changes.

## Questions

Open an issue with the **Question** template if something isn't clearly a
bug or feature request.
