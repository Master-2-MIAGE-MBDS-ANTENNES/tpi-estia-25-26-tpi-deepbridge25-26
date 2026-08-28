from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class StenosisInferenceRequest(BaseModel):
    """Input contract for the placeholder stenosis pipeline."""

    study_id: str = Field(min_length=1)
    series_id: str | None = None


class StenosisInferenceResult(BaseModel):
    """Stable result contract for inference and later viewer integration."""

    request_id: str
    status: Literal["queued", "running", "completed", "failed"]
    study_id: str
    series_id: str | None = None
    model_version: str
    left_stenosis_percent: float | None = None
    right_stenosis_percent: float | None = None
    confidence: float | None = None
    message: str
    created_at: datetime
