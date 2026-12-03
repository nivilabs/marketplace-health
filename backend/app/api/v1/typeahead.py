"""Doctor and medicine typeahead — thin wrappers over the CMS Marketplace
API's autocomplete endpoints, shaped down to just what the frontend needs
(NPI / RxCUI + a readable label). Goes through the throttled, cached CMS client.
"""

import httpx
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.cms.client import get_cms_client

router = APIRouter()


class DoctorOut(BaseModel):
    npi: str
    name: str
    specialty: str | None = None


class MedicineOut(BaseModel):
    rxcui: str
    name: str
    strength: str | None = None
    route: str | None = None


# CMS requires 3+ letters on both autocomplete endpoints.
_MIN_Q = 3


@router.get("/doctors", response_model=list[DoctorOut])
async def doctors(
    q: str = Query(..., min_length=_MIN_Q),
    zip: str = Query(..., pattern=r"^\d{5}$"),
) -> list[DoctorOut]:
    try:
        raw = await get_cms_client().get(
            "/providers/autocomplete",
            {"q": q, "zipcode": zip, "type": "Individual"},
        )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Doctor lookup is unavailable right now.")

    results = raw if isinstance(raw, list) else []
    out: list[DoctorOut] = []
    for r in results:
        if not isinstance(r, dict) or not r.get("npi"):
            continue
        specialties = r.get("specialties") or []
        out.append(
            DoctorOut(
                npi=str(r["npi"]),
                name=r.get("name", ""),
                specialty=specialties[0] if specialties else r.get("taxonomy"),
            )
        )
    return out


@router.get("/medicines", response_model=list[MedicineOut])
async def medicines(q: str = Query(..., min_length=_MIN_Q)) -> list[MedicineOut]:
    try:
        raw = await get_cms_client().get("/drugs/autocomplete", {"q": q})
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Medicine lookup is unavailable right now.")

    results = raw if isinstance(raw, list) else []
    out: list[MedicineOut] = []
    for r in results:
        if not isinstance(r, dict) or not r.get("rxcui"):
            continue
        out.append(
            MedicineOut(
                rxcui=str(r["rxcui"]),
                name=r.get("name", ""),
                strength=r.get("strength"),
                route=r.get("route"),
            )
        )
    return out
