from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from app.cv.decision import (
    AssessmentState,
    build_helmet_check,
    build_view_result,
)
from app.cv.interface import Detection
from app.cv.providers.roboflow import (
    InferenceAuthenticationError,
    InferenceError,
    InferenceRateLimited,
    InferenceTimeout,
    InferenceUnavailable,
    InvalidInferenceResponse,
)
from app.services.image_validation import (
    ImageValidationError,
    ValidatedImage,
    validate_image,
)
from app.settings import Settings


class AssessmentServiceError(RuntimeError):
    pass


class InvalidConsent(AssessmentServiceError):
    pass


class QuotaExceeded(AssessmentServiceError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class AssessmentReplayInProgress(AssessmentServiceError):
    pass


class AssessmentFailed(AssessmentServiceError):
    pass


class ConsumedIdempotencyKey(AssessmentServiceError):
    pass


class AssessmentProviderRateLimited(AssessmentServiceError):
    pass


class AssessmentProviderAuthenticationError(AssessmentServiceError):
    pass


class AssessmentProviderUnavailable(AssessmentServiceError):
    pass


class AssessmentProviderInvalidResponse(AssessmentServiceError):
    pass


class AssessmentPersistenceError(AssessmentServiceError):
    pass


@dataclass(frozen=True)
class ImageInput:
    perspective: str
    content: bytes
    media_type: str


class AssessmentService:
    def __init__(self, *, settings, repository, storage, detector) -> None:
        self.settings: Settings = settings
        self.repository = repository
        self.storage = storage
        self.detector = detector

    async def submit(
        self,
        *,
        user_id: UUID,
        access_token: str,
        front_content: bytes,
        front_media_type: str,
        side_content: bytes,
        side_media_type: str,
        acknowledged: bool,
        disclosure_version: str,
        idempotency_key: str,
    ) -> tuple[dict[str, Any], bool]:
        if not acknowledged:
            raise InvalidConsent("Explicit external image-processing acknowledgment is required.")
        if disclosure_version != self.settings.external_inference_disclosure_version:
            raise InvalidConsent(
                "The disclosure version is outdated. Review the current disclosure."
            )

        front = validate_image(front_content, front_media_type, self.settings)
        side = validate_image(side_content, side_media_type, self.settings)
        if front.content == side.content:
            raise ImageValidationError(
                "duplicate_perspectives",
                "Choose separate front and side images instead of submitting the same image twice.",
            )

        try:
            admission = await self.repository.admit(
                user_id=user_id,
                idempotency_key=idempotency_key,
                disclosure_version=disclosure_version,
            )
        except QuotaExceeded:
            raise

        if admission.replay:
            if admission.status == "completed":
                assessment = await self.repository.get_assessment(
                    user_id=user_id,
                    assessment_id=admission.assessment_id,
                    access_token=access_token,
                )
                if assessment is not None:
                    return assessment, True
                raise ConsumedIdempotencyKey(
                    "This request key has already been used and cannot be processed again."
                )
            if admission.status == "processing":
                raise AssessmentReplayInProgress("This assessment is already being processed.")
            if admission.status == "failed":
                raise AssessmentFailed(
                    "This submission previously failed and was not retried. Start a new assessment."
                )
            raise ConsumedIdempotencyKey(
                "This request key has already been used and cannot be processed again."
            )

        if admission.acknowledged_at is None:
            raise AssessmentPersistenceError(
                "The server could not confirm the stored disclosure acknowledgment."
            )

        inputs = (
            (front, "front"),
            (side, "side"),
        )
        try:
            uploaded: list[tuple[ValidatedImage, str]] = []
            for image, perspective in inputs:
                extension = "jpg" if image.media_type == "image/jpeg" else "png"
                object_path = f"{user_id}/{admission.assessment_id}/{perspective}.{extension}"
                await self.repository.store_image(
                    user_id=user_id,
                    assessment_id=admission.assessment_id,
                    perspective=perspective,
                    storage_path=object_path,
                    image=image,
                )
                await self.storage.upload_image(
                    verified_owner_id=user_id,
                    assessment_id=admission.assessment_id,
                    perspective=perspective,
                    media_type=image.media_type,
                    content=image.content,
                    validated_access_token=access_token,
                )
                uploaded.append((image, perspective))

            detections: dict[str, list[Detection]] = {}
            for image, perspective in uploaded:
                await self.repository.record_inference_attempt(
                    user_id=user_id,
                    assessment_id=admission.assessment_id,
                )
                detections[perspective] = await self.detector.detect(
                    image_bytes=image.content,
                    perspective=perspective,
                )

            inference_mode: Literal["mock", "hosted"] = (
                "hosted" if self.settings.roboflow_inference_enabled else "mock"
            )
            helmet_check = build_helmet_check(
                detections["front"],
                inference_mode=inference_mode,
            )
            view_results = [
                build_view_result(
                    detections[perspective],
                    perspective=perspective,
                    inference_mode=inference_mode,
                )
                for perspective in ("front", "side")
            ]
            await self.repository.store_check(
                user_id=user_id,
                assessment_id=admission.assessment_id,
                check=helmet_check,
            )

            overall_state = AssessmentState.UNABLE_TO_VERIFY
            if inference_mode == "mock":
                overall_reason = (
                    "This is simulated mock output; no AI model was run. It is not "
                    "evidence about the rider or helmet use."
                )
            else:
                overall_reason = (
                    "This result reports helmet-object classes only. It does not verify "
                    "whether a helmet is worn correctly or fits, and it does not "
                    "establish rider safety."
                )
            await self.repository.complete(
                user_id=user_id,
                assessment_id=admission.assessment_id,
                overall_state=overall_state.value,
                reason=overall_reason,
                model_provider=("roboflow" if inference_mode == "hosted" else "mock"),
                model_project=(
                    self.settings.roboflow_model_project
                    if self.settings.roboflow_inference_enabled
                    else "development-mock"
                ),
                model_version=(
                    str(self.settings.roboflow_model_version)
                    if self.settings.roboflow_inference_enabled
                    else "1"
                ),
            )
            assessment = await self.repository.get_assessment(
                user_id=user_id,
                assessment_id=admission.assessment_id,
                access_token=access_token,
            )
            if assessment is None:
                raise AssessmentPersistenceError("The completed assessment could not be loaded.")
            assessment["reason"] = overall_reason
            assessment["detection_result"] = helmet_check.detection_result.value
            assessment["detected_class"] = helmet_check.detected_class
            assessment["confidence_score"] = helmet_check.confidence_score
            assessment["view_results"] = [
                {
                    "perspective": view.perspective,
                    "detection_result": view.detection_result.value,
                    "detected_class": view.detected_class,
                    "confidence_score": view.confidence_score,
                    "predictions": [
                        {
                            "class_name": prediction.class_name,
                            "confidence_score": prediction.confidence_score,
                            "x": prediction.x,
                            "y": prediction.y,
                            "width": prediction.width,
                            "height": prediction.height,
                        }
                        for prediction in view.predictions
                    ],
                }
                for view in view_results
            ]
            return assessment, False
        except (
            InferenceAuthenticationError,
            InferenceRateLimited,
            InferenceUnavailable,
            InvalidInferenceResponse,
        ) as exc:
            await self._mark_failed_and_cleanup(
                user_id=user_id,
                assessment_id=admission.assessment_id,
                uploaded=locals().get("uploaded", []),
                failure_code=self._failure_code(exc),
            )
            if isinstance(exc, InferenceRateLimited):
                raise AssessmentProviderRateLimited(
                    "The inference provider is rate-limited. Please wait before "
                    "starting a new assessment."
                ) from exc
            if isinstance(exc, InferenceAuthenticationError):
                raise AssessmentProviderAuthenticationError(
                    "Hosted inference authentication failed. Verify the backend "
                    "ROBOFLOW_API_KEY configuration."
                ) from exc
            if isinstance(exc, InvalidInferenceResponse):
                raise AssessmentProviderInvalidResponse(
                    "The inference provider returned an invalid response."
                ) from exc
            raise AssessmentProviderUnavailable(
                "The inference provider is unavailable. The assessment was not completed."
            ) from exc
        except AssessmentServiceError:
            raise
        except Exception as exc:
            await self._mark_failed_and_cleanup(
                user_id=user_id,
                assessment_id=admission.assessment_id,
                uploaded=locals().get("uploaded", []),
                failure_code="assessment_processing_failed",
            )
            raise AssessmentProviderUnavailable(
                "Assessment processing failed. The result was not completed."
            ) from exc

    async def _mark_failed_and_cleanup(
        self,
        *,
        user_id: UUID,
        assessment_id: UUID,
        uploaded: list[tuple[ValidatedImage, str]],
        failure_code: str,
    ) -> None:
        await self.repository.fail(
            user_id=user_id,
            assessment_id=assessment_id,
            failure_code=failure_code,
        )
        await self.storage.cleanup_assessment_images(
            verified_owner_id=user_id,
            assessment_id=assessment_id,
        )

    @staticmethod
    def _failure_code(error: InferenceError) -> str:
        if isinstance(error, InferenceAuthenticationError):
            return "provider_authentication_failed"
        if isinstance(error, InferenceRateLimited):
            return "provider_rate_limited"
        if isinstance(error, InferenceTimeout):
            return "provider_timeout"
        if isinstance(error, InvalidInferenceResponse):
            return "provider_invalid_response"
        if isinstance(error, InferenceUnavailable):
            return "provider_unavailable"
        return "assessment_processing_failed"
