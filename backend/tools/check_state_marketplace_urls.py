"""Pings every state-marketplace / Medicare / Medicaid link-out URL and
flags any that don't resolve cleanly, so a state switching platforms or
rebranding its exchange site gets caught before a user hits a dead link.

Run: python backend/tools/check_state_marketplace_urls.py
Exits non-zero if any URL fails, so a scheduled CI run can surface it.
"""

import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.zip_lookup import MEDICAID_CONTACTS_URL, MEDICARE_URL, STATE_MARKETPLACES

TIMEOUT_SECONDS = 10
# Plain urllib's default User-Agent gets 403'd by some state sites' bot filters.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def check(label: str, url: str) -> tuple[str, str]:
    """Returns (status, note) where status is "ok", "warn", or "fail".

    "warn" means we can't tell from here whether it's really broken: some
    .gov sites (Medicare.gov, Medicaid.gov, DC Health Link) run bot-detection
    WAFs that 403 any scripted client — including curl with full browser
    headers — while working fine for real users. Likewise some sites (e.g.
    Vermont's) send an incomplete cert chain that Python rejects but
    OS-level trust stores (what curl/browsers use) accept. Both need a human
    to actually open the link rather than trusting the script's exit code.
    """
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            status = response.status
            final_url = response.geturl()
            note = f"HTTP {status}" + (f" -> {final_url}" if final_url != url else "")
            return "ok", note
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return "warn", "HTTP 403 - likely a bot-protection WAF, verify manually in a browser"
        return "fail", f"HTTP {e.code}"
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            unverified = ssl.create_default_context()
            unverified.check_hostname = False
            unverified.verify_mode = ssl.CERT_NONE
            try:
                with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=unverified):
                    pass
                return "warn", "reachable but certificate chain incomplete - verify manually"
            except Exception as e2:  # noqa: BLE001
                return "fail", f"unreachable even without cert verification: {e2}"
        return "fail", f"URLError: {e.reason}"
    except Exception as e:  # noqa: BLE001 - report any other failure
        return "fail", f"{type(e).__name__}: {e}"


def main() -> int:
    targets = [("Medicare", MEDICARE_URL), ("Medicaid/CHIP", MEDICAID_CONTACTS_URL)]
    targets += [(f"{state} ({m.name})", m.url) for state, m in STATE_MARKETPLACES.items()]

    labels = {"ok": "OK  ", "warn": "WARN", "fail": "FAIL"}
    failures, warnings = [], []
    for label, url in targets:
        status, note = check(label, url)
        print(f"{labels[status]}  {label:40s} {url}  [{note}]")
        if status == "fail":
            failures.append((label, url, note))
        elif status == "warn":
            warnings.append((label, url, note))

    if warnings:
        print(f"\n{len(warnings)} link(s) need manual verification (not failed, not trusted):")
        for label, url, note in warnings:
            print(f"  - {label}: {url} ({note})")

    if failures:
        print(f"\n{len(failures)} of {len(targets)} link(s) failed:")
        for label, url, note in failures:
            print(f"  - {label}: {url} ({note})")
        return 1

    print(f"\nNo confirmed-broken links out of {len(targets)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
