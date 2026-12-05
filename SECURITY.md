# Security Policy

## Reporting a vulnerability

Please report security issues privately rather than opening a public GitHub
issue — email **info@nivilabs.ai** with:

- A description of the issue and its potential impact.
- Steps to reproduce (a minimal example, if possible).
- Which part of the app it affects (frontend, backend, data pipeline, CI).

We'll acknowledge your report and let you know a rough timeline for a fix.
Please give us a reasonable window to address the issue before any public
disclosure.

## What's in scope

- The frontend (`frontend/`) and backend (`backend/`) application code.
- The CI/CD workflows (`.github/workflows/`).
- The plan-data pipeline (`backend/app/data_pipeline/`).

## What's explicitly out of scope

- CMS's own Marketplace API and public use files — report issues with those
  directly to CMS.
- HealthCare.gov itself — this app is not affiliated with it; see the
  in-app Disclaimer.
- Denial-of-service testing against the live production deployment
  (`planfinder.nivilabs.ai` / the Azure-hosted backend) — this protects a
  shared, rate-limited CMS API key used by real users; please test against
  your own local deployment instead (see the README's "Running it
  yourself" section).

## A note on this project's privacy design

This app stores no personal data on its servers by design — no accounts, no
user database, no request bodies in logs (see `CLAUDE.md` and
`docs/design.md`'s "Privacy" section). If you find a way this guarantee could
be broken (e.g. personal data ending up in a log, a cache, or a response that
shouldn't have it), that's a high-priority report — please flag it as such.
