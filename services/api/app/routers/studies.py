from typing import Any

from fastapi import APIRouter, HTTPException
from httpx import HTTPStatusError

from app.clients.orthanc import OrthancClient

router = APIRouter(prefix="/studies", tags=["studies"])


@router.get("")
async def list_studies() -> dict[str, list[str]]:
    try:
        return {"study_ids": await OrthancClient().studies()}
    except HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text) from exc


@router.get("/{study_id}")
async def get_study(study_id: str) -> dict[str, Any]:
    try:
        return await OrthancClient().study(study_id)
    except HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail=exc.response.text) from exc
