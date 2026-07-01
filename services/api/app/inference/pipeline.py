from datetime import UTC, datetime
from uuid import uuid4

from app.models.inference import StenosisInferenceRequest, StenosisInferenceResult


async def run_stenosis_pipeline(request: StenosisInferenceRequest) -> StenosisInferenceResult:
    """Placeholder inference pipeline.

    Replace this with DICOM retrieval, preprocessing, segmentation, centerline
    extraction, and NASCET-like stenosis measurement.
    """
    request_id = str(uuid4())
    return StenosisInferenceResult(
        request_id=request_id,
        status="completed",
        study_id=request.study_id,
        series_id=request.series_id,
        model_version="placeholder-0.1.0",
        left_stenosis_percent=None,
        right_stenosis_percent=None,
        confidence=None,
        message="Pipeline placeholder completed; no model has been executed yet.",
        created_at=datetime.now(UTC),
    )
