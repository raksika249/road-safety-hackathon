import pytest

from app.cv.decision import (
    AssessmentState,
    DetectionResult,
    build_helmet_check,
    build_view_result,
)
from app.cv.interface import Detection


@pytest.mark.parametrize(
    ("class_name", "expected_result"),
    [
        ("Helmet", DetectionResult.HELMET_DETECTED),
        ("helmet", DetectionResult.HELMET_DETECTED),
        ("HELMET", DetectionResult.HELMET_DETECTED),
        ("  HeLmEt  ", DetectionResult.HELMET_DETECTED),
        ("No Helmet", DetectionResult.NO_HELMET_DETECTED),
        ("no helmet", DetectionResult.NO_HELMET_DETECTED),
        ("  NO HELMET  ", DetectionResult.NO_HELMET_DETECTED),
    ],
)
def test_recognized_class_names_are_trimmed_and_case_insensitive(
    class_name: str,
    expected_result: DetectionResult,
) -> None:
    detection = Detection(
        class_name=class_name,
        confidence=0.837555,
        x=729,
        y=350,
        width=808,
        height=688,
    )

    check = build_helmet_check([detection], inference_mode="hosted")

    assert check.detection_result == expected_result
    assert check.detected_class == class_name
    assert check.confidence_score == 0.837555
    assert check.state == AssessmentState.UNABLE_TO_VERIFY
    assert detection.class_name == class_name


def test_helmet_result_is_an_object_detection_not_a_compliance_decision() -> None:
    check = build_helmet_check(
        [Detection("helmet", 0.837555, 729, 350, 808, 688)],
        inference_mode="hosted",
    )

    assert check.detection_result == DetectionResult.HELMET_DETECTED
    assert check.reason_code == "helmet_detected"
    assert "does not verify" in check.reason.lower()
    assert check.state == AssessmentState.UNABLE_TO_VERIFY


def test_explicit_no_helmet_class_is_reported_without_claiming_absence() -> None:
    check = build_helmet_check(
        [Detection("No Helmet", 0.81, 10, 20, 30, 40)],
        inference_mode="hosted",
    )

    assert check.detection_result == DetectionResult.NO_HELMET_DETECTED
    assert check.reason_code == "no_helmet_detected"
    assert "does not prove" in check.reason.lower()
    assert check.state == AssessmentState.UNABLE_TO_VERIFY


@pytest.mark.parametrize(
    "detections",
    [
        [],
        [Detection("Motorcycle", 0.95, 10, 20, 30, 40)],
        [
            Detection("Helmet", 0.91, 10, 20, 30, 40),
            Detection("No Helmet", 0.89, 15, 25, 30, 40),
        ],
    ],
)
def test_missing_unknown_or_conflicting_predictions_are_unable_to_verify(detections) -> None:
    check = build_helmet_check(detections, inference_mode="hosted")

    assert check.detection_result == DetectionResult.UNABLE_TO_VERIFY
    assert check.detected_class is None
    assert check.confidence_score is None
    assert check.state == AssessmentState.UNABLE_TO_VERIFY


def test_front_is_primary_and_side_view_is_reported_separately() -> None:
    front = build_helmet_check(
        [Detection("helmet", 0.9, 1, 2, 3, 4)],
        inference_mode="hosted",
    )
    side = build_view_result(
        [Detection("No Helmet", 0.8, 5, 6, 7, 8)],
        perspective="side",
        inference_mode="hosted",
    )

    assert front.detection_result == DetectionResult.HELMET_DETECTED
    assert side.detection_result == DetectionResult.NO_HELMET_DETECTED
    assert side.predictions[0].class_name == "No Helmet"
    assert (side.predictions[0].x, side.predictions[0].y) == (5, 6)


def test_mock_labels_remain_simulated_and_cannot_be_reported_as_detections() -> None:
    check = build_helmet_check(
        [Detection("Helmet", 0.91, 1, 2, 3, 4)],
        inference_mode="mock",
    )
    view = build_view_result(
        [Detection("Helmet", 0.91, 1, 2, 3, 4)],
        perspective="front",
        inference_mode="mock",
    )

    assert check.detection_result == DetectionResult.UNABLE_TO_VERIFY
    assert check.detected_class is None
    assert "simulated" in check.reason.lower()
    assert view.detection_result == DetectionResult.UNABLE_TO_VERIFY
    assert view.predictions[0].class_name == "Helmet"


def test_view_result_preserves_prediction_fields() -> None:
    detection = Detection("helmet", 0.837555, 729, 350, 808, 688)

    view = build_view_result(
        [detection],
        perspective="front",
        inference_mode="hosted",
    )

    assert view.detection_result == DetectionResult.HELMET_DETECTED
    assert view.detected_class == "helmet"
    assert view.confidence_score == 0.837555
    assert view.predictions[0].class_name == "helmet"
    assert (
        view.predictions[0].x,
        view.predictions[0].y,
        view.predictions[0].width,
        view.predictions[0].height,
    ) == (729, 350, 808, 688)
