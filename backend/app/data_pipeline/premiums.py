"""Premium computation from the Rate PUF (loaded into SQLite).

ACA individual-market rules:
- Per-member rate by (plan, rating area, age band, tobacco).
- Age bands: 0-14 (one rate), 15..63 (per-year), 64 and over.
- Tobacco: use the tobacco rate when the member uses tobacco and the plan
  provides one; otherwise the base rate (covers states that ban the surcharge).
- Family aggregation: all members 21+ are charged; among members under 21,
  only the three oldest are charged (CMS 3-child rule).
- Net premium = max(0, gross - APTC), i.e. the credit can't drop it below $0.
"""

import sqlite3
from dataclasses import dataclass


@dataclass
class Member:
    age: int
    tobacco: bool = False


def age_band(age: int) -> str:
    if age <= 14:
        return "0-14"
    if age >= 64:
        return "64 and over"
    return str(age)


def member_rate(
    conn: sqlite3.Connection, scid: str, rating_area: str, member: Member
) -> float | None:
    row = conn.execute(
        "SELECT individual_rate, individual_tobacco_rate FROM rates "
        "WHERE standard_component_id = ? AND rating_area = ? AND age = ?",
        (scid, rating_area, age_band(member.age)),
    ).fetchone()
    if not row:
        return None
    base = row["individual_rate"]
    tobacco = row["individual_tobacco_rate"]
    if member.tobacco and tobacco is not None:
        return tobacco
    return base


def gross_premium(
    conn: sqlite3.Connection, scid: str, rating_area: str, members: list[Member]
) -> float | None:
    """Full monthly premium before any tax credit, or None if any charged
    member has no rate for this plan/area (plan not available / incomplete)."""
    adults = [m for m in members if m.age >= 21]
    children = sorted((m for m in members if m.age < 21), key=lambda m: m.age, reverse=True)
    charged = adults + children[:3]  # CMS 3-oldest-children-under-21 rule
    if not charged:
        return None

    total = 0.0
    for m in charged:
        rate = member_rate(conn, scid, rating_area, m)
        if rate is None:
            return None
        total += rate
    return round(total, 2)


def net_premium(gross: float, monthly_aptc: float) -> float:
    """Premium after the advance premium tax credit — never below $0."""
    return round(max(0.0, gross - monthly_aptc), 2)
