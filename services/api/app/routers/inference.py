from fastapi import APIRouter, HTTPException

from app.inference.pipeline import run_stenosis_pipeline
from app.models.inference import StenosisInferenceRequest, StenosisInferenceResult

router = APIRouter(prefix="/inference", tags=["inference"])

_RESULTS: dict[str, StenosisInferenceResult] = {}


@router.post("/stenosis", response_model=StenosisInferenceResult)
async def create_stenosis_inference(request: StenosisInferenceRequest) -> StenosisInferenceResult:
    result = await run_stenosis_pipeline(request)
    _RESULTS[result.request_id] = result
    return result


@router.get("/{request_id}", response_model=StenosisInferenceResult)
async def get_inference_result(request_id: str) -> StenosisInferenceResult:
    result = _RESULTS.get(request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Inference request not found")
    return result
