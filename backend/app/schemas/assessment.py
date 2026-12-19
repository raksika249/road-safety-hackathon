from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AssessmentState = Literal["Correct", "Incorrect", "Unable to Verify"]
DetectionResult = Literal["Helmet Detected", "No Helmet Detected", "Unable to Verify"]
CheckType = Literal["helmet"]
ConfidenceStatus = Literal["available", "low", "unavailable", "not_validated"]
MediaType = Literal["image/jpeg", "image/png"]


class DetectionPredictionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    class_name: str
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    x: float | None = None
    y: float | None = None
    width: float | None = None
    height: float | None = None


class ImageDetectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perspective: Literal["front", "side"]
    detection_result: DetectionResult
    detected_class: str | None
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    predictions: list[DetectionPredictionResponse]


class AssessmentCheckResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    check_type: CheckType
    state: AssessmentState
    reason_code: str
    reason: str
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    confidence_status: ConfidenceStatus


class AssessmentImageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perspective: Literal["front", "side"]
    media_type: MediaType
    byte_size: int = Field(ge=1)
    deleted: bool


class AssessmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    created_at: datetime
    completed_at: datetime
    status: Literal["completed"]
    inference_mode: Literal["mock", "hosted"]
    overall_state: AssessmentState
    reason: str
    detection_result: DetectionResult
    detected_class: str | None
    confidence_score: float | None = Field(default=None, ge=0, le=1)
    view_results: list[ImageDetectionResponse] = Field(default_factory=list, max_length=2)
    external_inference_acknowledged_at: datetime
    external_inference_disclosure_version: str
    checks: list[AssessmentCheckResponse] = Field(min_length=1, max_length=1)
    images: list[AssessmentImageResponse] = Field(min_length=2, max_length=2)


class AssessmentConfigurationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inference_mode: Literal["mock", "hosted"]
    disclosure_version: str
