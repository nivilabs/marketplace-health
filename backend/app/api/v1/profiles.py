from fastapi import APIRouter
from pydantic import BaseModel

from app.data.profiles import CARE_LEVELS, PROFILES, SLIDERS

router = APIRouter()


class SliderOut(BaseModel):
    min: int
    max: int
    step: int


class WeightsOut(BaseModel):
    cost: int
    sliderFit: int
    niceToHave: int
    quality: int


class ProfileOut(BaseModel):
    id: str
    label: str
    blurb: str
    targets: dict[str, int]
    weights: WeightsOut


class CareLevelOut(BaseModel):
    id: str
    label: str
    blurb: str


class ProfilesResponse(BaseModel):
    sliders: dict[str, SliderOut]
    profiles: list[ProfileOut]
    careLevels: list[CareLevelOut]


@router.get("/profiles", response_model=ProfilesResponse)
def get_profiles() -> ProfilesResponse:
    return ProfilesResponse(
        sliders={k: SliderOut(min=s.min, max=s.max, step=s.step) for k, s in SLIDERS.items()},
        profiles=[
            ProfileOut(
                id=p.id,
                label=p.label,
                blurb=p.blurb,
                targets={"copay": p.copay, "deductible": p.deductible, "oopMax": p.oop_max},
                weights=WeightsOut(
                    cost=p.w_cost,
                    sliderFit=p.w_slider_fit,
                    niceToHave=p.w_nice_to_have,
                    quality=p.w_quality,
                ),
            )
            for p in PROFILES
        ],
        careLevels=[CareLevelOut(**c) for c in CARE_LEVELS],
    )
