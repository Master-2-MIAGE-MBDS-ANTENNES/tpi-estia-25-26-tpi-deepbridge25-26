from typing import Any

import httpx

from app.settings import get_settings


class OrthancClient:
    def __init__(self) -> None:
        settings = get_settings()
        self._base_url = settings.orthanc_url.rstrip("/")
        self._auth = (settings.orthanc_username, settings.orthanc_password)

    async def system(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self._base_url}/system", auth=self._auth)
            response.raise_for_status()
            return response.json()

    async def studies(self) -> list[str]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self._base_url}/studies", auth=self._auth)
            response.raise_for_status()
            return response.json()

    async def study(self, study_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(f"{self._base_url}/studies/{study_id}", auth=self._auth)
            response.raise_for_status()
            return response.json()
