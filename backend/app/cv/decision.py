import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from app.cv.interface import Detection


class AssessmentState(StrEnum):
    CORRECT = "Correct"
    INCORRECT = "Incorrect"
    UNABLE_TO_VERIFY = "Unable to Verify"


class DetectionResult(StrEnum):
    HELMET_DETECTED = "Helmet Detected"
    NO_HELMET_DETECTED = "No Helmet Detected"
    UNABLE_TO_VERIFY = "Unable to Verify"


class CheckType(StrEnum):
    HELMET = "helmet"


class ConfidenceStatus(StrEnum):
    AVAILABLE = "available"
    LOW = "low"
    UNAVAILABLE = "unavailable"
    NOT_VALIDATED = "not_validated"


@dataclass(frozen=True)
class DetectionPrediction:
    class_name: str
    confidence_score: float | None
    x: float | None
    y: float | None
    width: float | None
    height: float | None


@dataclass(frozen=True)
class ImageDetectionResult:
    perspective: Literal["front", "side"]
    detection_result: DetectionResult
    detected_class: str | None
    confidence_score: float | None
    predictions: tuple[DetectionPrediction, ...]


@dataclass(frozen=True)
class AssessmentCheckResult:
    check_type: CheckType
    state: AssessmentState
    reason_code: str
    reason: str
    confidence_score: float | None
    confidence_status: ConfidenceStatus
    evidence_perspective: str
    detection_result: DetectionResult
    detected_class: str | None


def build_helmet_check(
    detections: Sequence[Detection | dict],
    *,
    inference_mode: Literal["mock", "hosted"],
) -> AssessmentCheckResult:
    view = build_view_result(
        detections,
        perspective="front",
        inference_mode=inference_mode,
    )
    labels = {prediction.class_name.strip().casefold() for prediction in view.predictions}

    if inference_mode == "mock":
        reason_code = "mock_detection_unavailable"
        reason = (
            "The mock detector returned simulated labels. No AI model was run, so "
            "this is not a helmet detection result."
        )
        confidence_status = ConfidenceStatus.NOT_VALIDATED
    elif view.detection_result == DetectionResult.HELMET_DETECTED:
        reason_code = "helmet_detected"
        reason = (
            f"Roboflow returned the class '{view.detected_class}' from the front image. "
            "This object detection does not verify that a helmet is worn or correctly fitted."
        )
        confidence_status = ConfidenceStatus.NOT_VALIDATED
    elif view.detection_result == DetectionResult.NO_HELMET_DETECTED:
        reason_code = "no_helmet_detected"
        reason = (
            f"Roboflow returned the class '{view.detected_class}' from the front image. "
            "This object-detection label does not prove that the rider is helmetless."
        )
        confidence_status = ConfidenceStatus.NOT_VALIDATED
    else:
        reason_code = "helmet_unverifiable"
        if {"helmet", "no helmet"}.issubset(labels):
            reason = (
                "Roboflow returned conflicting Helmet and No Helmet classes from the "
                "front image. The object-detection result is Unable to Verify."
            )
        else:
            reason = (
                "The front image did not produce a supported Helmet or No Helmet class. "
                "An empty or unknown prediction does not prove that a helmet is absent."
            )
        confidence_status = ConfidenceStatus.UNAVAILABLE

    return AssessmentCheckResult(
        check_type=CheckType.HELMET,
        state=AssessmentState.UNABLE_TO_VERIFY,
        reason_code=reason_code,
        reason=reason,
        confidence_score=view.confidence_score,
        confidence_status=confidence_status,
        evidence_perspective="front",
        detection_result=view.detection_result,
        detected_class=view.detected_class,
    )


def build_view_result(
    detections: Sequence[Detection | dict],
    *,
    perspective: Literal["front", "side"],
    inference_mode: Literal["mock", "hosted"],
) -> ImageDetectionResult:
    predictions = tuple(
        prediction
        for detection in detections
        if (prediction := _to_prediction(detection)) is not None
    )
    result, selected = _classify_predictions(predictions)
    if inference_mode == "mock":
        result = DetectionResult.UNABLE_TO_VERIFY
        selected = None

    return ImageDetectionResult(
        perspective=perspective,
        detection_result=result,
        detected_class=selected.class_name if selected is not None else None,
        confidence_score=selected.confidence_score if selected is not None else None,
        predictions=predictions,
    )


def _classify_predictions(
    predictions: Sequence[DetectionPrediction],
) -> tuple[DetectionResult, DetectionPrediction | None]:
    candidates = [
        (prediction, prediction.class_name.strip().casefold())
        for prediction in predictions
        if prediction.class_name.strip().casefold() in {"helmet", "no helmet"}
    ]
    labels = {label for _prediction, label in candidates}
    if len(labels) != 1:
        return DetectionResult.UNABLE_TO_VERIFY, None

    label = next(iter(labels))
    result = (
        DetectionResult.HELMET_DETECTED if label == "helmet" else DetectionResult.NO_HELMET_DETECTED
    )
    selected = max(
        (prediction for prediction, candidate_label in candidates if candidate_label == label),
        key=lambda prediction: (
            prediction.confidence_score if prediction.confidence_score is not None else -1.0
        ),
    )
    return result, selected


def _to_prediction(detection: Detection | dict) -> DetectionPrediction | None:
    if isinstance(detection, Detection):
        return DetectionPrediction(
            class_name=detection.class_name,
            confidence_score=_bounded_number(detection.confidence),
            x=_finite_number(detection.x),
            y=_finite_number(detection.y),
            width=_finite_number(detection.width),
            height=_finite_number(detection.height),
        )

    class_name = detection.get("class", detection.get("class_name"))
    if not isinstance(class_name, str):
        return None
    return DetectionPrediction(
        class_name=class_name,
        confidence_score=_bounded_number(detection.get("confidence")),
        x=_finite_number(detection.get("x")),
        y=_finite_number(detection.get("y")),
        width=_finite_number(detection.get("width")),
        height=_finite_number(detection.get("height")),
    )


def _bounded_number(value: object) -> float | None:
    number = _finite_number(value)
    return number if number is not None and 0 <= number <= 1 else None


def _finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None
