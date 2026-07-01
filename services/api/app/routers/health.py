from fastapi import APIRouter

from app.clients.orthanc import OrthancClient
from app.settings import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, object]:
    settings = get_settings()
    orthanc_available = False
    orthanc_name = None

    try:
        system = await OrthancClient().system()
        orthanc_available = True
        orthanc_name = system.get("Name")
    except Exception:
        orthanc_available = False

    return {
        "status": "ok",
        "orthanc_available": orthanc_available,
        "orthanc_name": orthanc_name,
        "model_dir": settings.model_dir,
    }
