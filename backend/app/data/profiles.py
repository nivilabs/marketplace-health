"""Preference profiles, slider config, and default ranking weights for
GET /v1/profiles (CLAUDE.md: "presets, default weights, slider steps").

Kept server-side so the ranking weights live in one place — the actual
plan scoring (screens 5/6) runs on the backend and must use the same
defaults the preferences screen shows.

Numbers come from docs/design.md ("Preference profiles and sliders" and
"Ranking weights"). Two values are prototype placeholders until the CMS
public-use-file data is loaded, since the design says these come from each
county search's `ranges`:
  - the deductible slider max ("highest deductible in the user's county")
  - the out-of-pocket slider max (the plan-year federal cost-sharing cap)
Both are flagged below.
"""

from dataclasses import dataclass

# Plan-year federal maximum on cost sharing (self-only). PLACEHOLDER — the
# real figure changes yearly and the design sources it from CMS `ranges`.
# Update per plan year when the local plan DB lands.
FEDERAL_OOP_MAX_INDIVIDUAL = 10_000

# PLACEHOLDER for "highest deductible in the user's county" — same story.
DEDUCTIBLE_SLIDER_MAX = 10_000


@dataclass(frozen=True)
class SliderConfig:
    min: int
    max: int
    step: int


# docs/design.md "Slider ranges" table.
SLIDERS: dict[str, SliderConfig] = {
    "copay": SliderConfig(min=0, max=100, step=5),
    "deductible": SliderConfig(min=0, max=DEDUCTIBLE_SLIDER_MAX, step=250),
    "oopMax": SliderConfig(min=0, max=FEDERAL_OOP_MAX_INDIVIDUAL, step=250),
}


@dataclass(frozen=True)
class Profile:
    id: str
    label: str
    blurb: str
    copay: int
    deductible: int
    oop_max: int
    # Ranking weights — each profile's row sums to 100.
    w_cost: int
    w_slider_fit: int
    w_nice_to_have: int
    w_quality: int


PROFILES: list[Profile] = [
    Profile(
        id="low",
        label="Low",
        blurb="Pay more each month, little at each visit. Fits frequent care or ongoing conditions.",
        copay=20,
        deductible=500,
        oop_max=3_000,
        w_cost=30,
        w_slider_fit=45,
        w_nice_to_have=15,
        w_quality=10,
    ),
    Profile(
        id="medium",
        label="Medium",
        blurb="A balance. Fits a few visits a year and a couple of regular prescriptions.",
        copay=25,
        deductible=2_000,
        oop_max=5_000,
        w_cost=45,
        w_slider_fit=35,
        w_nice_to_have=10,
        w_quality=10,
    ),
    Profile(
        id="high",
        label="High",
        blurb="Lowest monthly premium, more at each visit. Fits mostly-preventive care with protection from big bills.",
        copay=60,
        deductible=7_500,
        oop_max=FEDERAL_OOP_MAX_INDIVIDUAL,
        w_cost=60,
        w_slider_fit=25,
        w_nice_to_have=5,
        w_quality=10,
    ),
]

CARE_LEVELS: list[dict[str, str]] = [
    {"id": "low", "label": "Low", "blurb": "Mostly preventive visits."},
    {"id": "medium", "label": "Medium", "blurb": "A few visits and prescriptions a year."},
    {"id": "high", "label": "High", "blurb": "Regular care or an ongoing condition."},
]
