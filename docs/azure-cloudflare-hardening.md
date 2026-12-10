# Hardening an Azure Container Apps backend behind Cloudflare

**Historical — `planfinder-api` itself migrated off Azure to Google Cloud
Run on 2026-12-10** (calendar-ocr's ADR-027). This runbook's Azure-specific
steps (custom domain, rate limiting, IP allowlisting via Container Apps
ingress restrictions) are kept as-is for reference — they're accurate
history, and still useful if another product ever runs on Azure Container
Apps — but the IP-allowlist step has **no direct Cloud Run equivalent** and
was not re-done after the migration. See `docs/STATUS.md`'s "Known gap"
note for the current state and what replacing it would take (a Load
Balancer + Serverless NEG in front of Cloud Run).

A project-agnostic runbook for putting an Azure Container Apps backend fully
behind Cloudflare — custom domain, rate limiting, and IP allowlisting — so
the raw `*.azurecontainerapps.io` URL stops being a bypass around Cloudflare's
protections. Written after doing this for `planfinder-api` (2026-12-05);
reusable as-is for any other Container App (e.g. Calendar-OCR's
`calendarscan-api`), with just the hostnames/resource names swapped.

## Prerequisites

- The app's own Cloudflare zone (e.g. `nivilabs.ai`) with DNS access.
- `az` CLI logged into the right subscription.
- A subdomain name for the API that is **one label deep** under the zone
  (e.g. `foo-api.nivilabs.ai`, not `api.foo.nivilabs.ai`) — see the gotcha
  below for why this matters.

## 1. Custom domain, proxied through Cloudflare

**Gotcha — use a flat (one-label) subdomain.** Cloudflare's free Universal
SSL certificate only covers the zone apex and `*.<zone>` (one label deep).
A two-level subdomain like `api.foo.nivilabs.ai` falls outside that
wildcard, so Cloudflare's edge has no certificate to present and the TLS
handshake fails outright (`alert 40`, no certificate) — this looks like a
config mistake but is actually this plan limitation. Use `foo-api.nivilabs.ai`
instead, which Cloudflare's wildcard does cover.

**Steps:**

1. Find the Container App's actual ingress hostname (NOT the bare
   environment domain — that doesn't resolve on its own):
   ```bash
   az containerapp show --name <app> --resource-group <rg> \
     --query "properties.configuration.ingress.fqdn" -o tsv
   # e.g. foo-api.icyfield-xxxx.eastus.azurecontainerapps.io
   ```
2. In Cloudflare DNS, add a **CNAME**: `foo-api` → that FQDN, **Proxied**
   (orange cloud).
3. Get the domain-ownership verification token:
   ```bash
   az containerapp hostname add --hostname foo-api.nivilabs.ai \
     --name <app> --resource-group <rg>
   ```
   This fails on the first try with the TXT record it wants — that's
   expected. Add the TXT record it names (`asuid.foo-api` → the token shown).
4. Create the managed certificate **as a separate step** (don't go straight
   to `hostname bind` — see the race-condition gotcha below):
   ```bash
   az containerapp env certificate create \
     --name <env> --resource-group <rg> \
     --certificate-name mc-foo-api \
     --hostname foo-api.nivilabs.ai \
     --validation-method TXT
   ```
   This prints a **second** TXT token (different from step 3's). Add it as
   `_dnsauth.foo-api` → token. Unlike `hostname bind`, this command returns
   the token without an aggressive internal timeout, so there's no rush.
5. Confirm the TXT record resolves publicly (`nslookup -type=TXT
   _dnsauth.foo-api.nivilabs.ai 8.8.8.8`), then bind:
   ```bash
   az containerapp hostname bind --hostname foo-api.nivilabs.ai \
     --name <app> --resource-group <rg> --environment <env> \
     --validation-method TXT --certificate mc-foo-api
   ```

**Gotcha — the race condition that makes this fiddly.** `hostname bind`
creates a NEW certificate (with its own brand-new random token) if you don't
pass `--certificate` pointing at an existing one, and it only polls for
validation for a few minutes before giving up — shorter than a realistic
round-trip of "copy token → paste into DNS → propagate." If that window
closes, the certificate is stuck in `Pending` forever; Azure does not retry
it later on its own. The only fix is `az containerapp env certificate
delete` and starting over. **Avoid the whole race** by using the two-step
`certificate create` (no deadline) then `hostname bind --certificate
<name>` (just checks current state, doesn't recreate) shown above — get the
DNS fully correct and confirmed-resolving first, with no clock running, then
bind.

**Verify:** `curl -I https://foo-api.nivilabs.ai/health` should show
`server: cloudflare` and a `CF-RAY` header.

## 2. Rate limiting

Cloudflare dashboard → zone → **Security → WAF → Rate limiting rules**
(NOT the general "Create rule" button, which makes a different rule type) →
**Create rule**.

**Gotcha — no Hostname field in the simple dropdown UI, but it exists via
raw expression.** The guided "Field" dropdown in Rate Limiting Rules doesn't
list `Hostname` on the free plan. But switching to the raw expression editor
and writing `http.host eq "foo-api.nivilabs.ai"` directly works fine — the
field exists, it's just not surfaced in the simplified builder. Prefer this
over the `URI Path` workaround below when you can, since it's the more
precise match.

**Gotcha — the free plan caps the zone at ONE rate-limiting rule, total,
across every project sharing that zone.** `nivilabs.ai` hosts both
`planfinder-api` (this project) and `calendarscan-api` (Calendar-OCR) — they
can't each have their own rule on free. **Current state (2026-12-05): the
single rule `planfinder-api-rate-limit` is shared between both projects**,
via an OR'd expression:
```
(http.request.uri.path wildcard "/v1/*") or (http.host eq "calendarscan-api.nivilabs.ai")
```
The `/v1/*` clause is this project's (routes are all under `/v1/...`,
matched by path since `http.host` wasn't known to work when the rule was
first built). The `http.host eq "calendarscan-api.nivilabs.ai"` clause is a
placeholder added for Calendar-OCR — if it narrows that further, this rule
changes too, and this doc (plus `docs/STATUS.md`) should be updated to
match. This rule is genuinely co-owned between both repos — check the other
project's docs before editing it.

**Gotcha — no Managed Challenge action on the free plan either.** Only
`Block` is available for the rate-limit action on free; Managed Challenge
(gentler, only blocks non-browser traffic) requires a paid plan. Accept
`Block` but don't set the threshold too tight, since there's no soft
fallback — something like 30 requests / 10 seconds per IP is generous
enough that no real user hits it, only scripted hammering does. Max cooldown
duration on free is also capped (10 seconds in testing) — still useful, just
less punishing than a full minute.

**Config used for planfinder-api:**
- Match: `URI Path` `wildcard` `/v1/*`
- Characteristics: `IP address`
- Rate: `30` requests / `10` seconds
- Action: `Block`, duration `10` seconds (free-plan max)

**Verify:** fire ~50 concurrent requests at a cheap endpoint under that path
prefix; you should see a mix of `200`s and `429`s once the threshold trips,
and recovery to `200` after the cooldown. Confirm an endpoint OUTSIDE the
path prefix (e.g. `/health`) is unaffected.

## 3. IP allowlisting (close the raw-hostname bypass)

Even with the custom domain proxied and rate-limited, the original
`*.azurecontainerapps.io` hostname still works and completely bypasses
Cloudflare. Lock the Container App's ingress to only accept Cloudflare's own
IP ranges, so that hostname becomes unreachable from the outside.

**Before running this: make sure the custom domain (step 1) is fully working
first.** The moment the first "Allow" rule is added, ingress switches to
allowlist-only mode — anything not explicitly allowed gets dropped,
including your own health checks, CI/CD deploy workflow's health-check
step, and any local scripts hitting the raw hostname directly. Update those
to the new Cloudflare-proxied hostname BEFORE locking down, or you'll break
your own deploy pipeline.

```bash
# Get the current list live — don't hardcode from memory, it can change
curl -s https://www.cloudflare.com/ips-v4 > /tmp/cf-v4.txt
curl -s https://www.cloudflare.com/ips-v6 > /tmp/cf-v6.txt

i=0
while read -r cidr; do
  i=$((i+1))
  az containerapp ingress access-restriction set \
    --name <app> --resource-group <rg> \
    --rule-name "cf-v4-$i" --ip-address "$cidr" --action Allow
done < /tmp/cf-v4.txt
```

**Gotcha — IPv6 CIDRs are rejected outright.** Azure Container Apps ingress
IP restrictions don't support IPv6 ranges at all
(`IpRestrictionsAddressEnteredInvalid` on every one). This isn't a problem
in practice if the Container App environment has no AAAA record (check with
`nslookup`) — Cloudflare can only reach an IPv4-only origin over IPv4
anyway, so there's no real traffic path the missing IPv6 allowlist could be
covering. Confirm this is true for your environment before assuming it's
fine.

**Gotcha — trailing newline on the downloaded IP list.** Cloudflare's
`ips-v4`/`ips-v6` text files have no trailing newline after the last entry.
A `while read` loop fed from a file (not a pipe) will silently skip that
last line because `wc -l`/line-counting tools don't count an unterminated
line. Double check the final CIDR in the list actually got added
afterward — don't trust the loop completing without error as proof all
lines were processed.

**Verify:**
```bash
curl -I https://foo-api.nivilabs.ai/health                                    # expect 200
curl -I https://foo-api.icyfield-xxxx.eastus.azurecontainerapps.io/health     # expect 403
```

## Checklist for repeating this on another project

- [ ] Pick a one-label subdomain (not two-level) for the custom domain.
- [ ] Create the managed cert as its own step before binding — don't race
      the `hostname bind` timeout.
- [ ] Update CI/CD health-check URLs and any local scripts' hardcoded
      backend URL to the new custom domain BEFORE allowlisting IPs.
- [ ] Rate-limit by URI Path, not Hostname (free plan).
- [ ] Allowlist Cloudflare's IPv4 ranges (fetched live); skip IPv6 if the
      origin has no AAAA record.
- [ ] Verify: custom domain works, raw Azure hostname is blocked, CI/CD
      deploy's health check still passes.
