import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import httpx

from app.cv.decision import AssessmentCheckResult
from app.services.image_validation import ValidatedImage
from app.settings import Settings

KEY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{16,128}$")
DATABASE_TIMEOUT_SECONDS = 10.0


class RepositoryConfigurationError(RuntimeError):
    """Raised when controlled database operations are not configured."""


class RepositoryUnavailable(RuntimeError):
    """Raised when Supabase database operations fail."""


class QuotaExceeded(RuntimeError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class IdempotencyKeyInvalid(ValueError):
    pass


@dataclass(frozen=True)
class AssessmentAdmission:
    assessment_id: UUID
    status: str
    replay: bool
    acknowledged_at: datetime | None


class SupabaseAssessmentRepository:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _base_url(self) -> str:
        if self._settings.supabase_url is None:
            raise RepositoryConfigurationError("SUPABASE_URL is required for assessments.")
        return str(self._settings.supabase_url).rstrip("/")

    def _headers(self) -> dict[str, str]:
        if self._settings.supabase_service_role_key is None:
            raise RepositoryConfigurationError(
                "SUPABASE_SERVICE_ROLE_KEY is required for controlled assessment writes."
            )
        key = self._settings.supabase_service_role_key.get_secret_value()
        return {
            "Authorization": f"Bearer {key}",
            "apikey": key,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        payload: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base_url()}/rest/v1/{path}"
        try:
            async with httpx.AsyncClient(timeout=DATABASE_TIMEOUT_SECONDS) as client:
                response = await client.request(
                    method,
                    url,
                    params=params,
                    json=payload,
                    headers=self._headers(),
                )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise RepositoryUnavailable("Assessment storage is temporarily unavailable.") from exc

        if response.is_error:
            try:
                message = response.json().get("message", "")
            except ValueError:
                message = ""
            if message == "assessment_rate_limit_exceeded":
                raise QuotaExceeded("assessment_rate_limit_exceeded")
            if message == "daily_assessment_quota_exceeded":
                raise QuotaExceeded("daily_assessment_quota_exceeded")
            raise RepositoryUnavailable("Assessment storage rejected the operation.")

        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise RepositoryUnavailable("Assessment storage returned an invalid response.") from exc

    async def admit(
        self,
        *,
        user_id: UUID,
        idempotency_key: str,
        disclosure_version: str,
    ) -> AssessmentAdmission:
        if not KEY_PATTERN.fullmatch(idempotency_key):
            raise IdempotencyKeyInvalid("Idempotency-Key must be 16 to 128 safe characters.")

        rows = await self._request(
            "POST",
            "rpc/admit_assessment",
            payload={
                "p_user_id": str(user_id),
                "p_idempotency_key": idempotency_key,
                "p_disclosure_version": disclosure_version,
                "p_active_disclosure_version": self._settings.external_inference_disclosure_version,
                "p_rate_limit_count": self._settings.assessment_rate_limit_count,
                "p_rate_limit_window_seconds": self._settings.assessment_rate_limit_window_seconds,
                "p_daily_quota": self._settings.daily_assessment_quota,
            },
        )
        result = rows[0] if isinstance(rows, list) and rows else rows
        if not isinstance(result, dict):
            raise RepositoryUnavailable("Assessment admission returned an invalid response.")

        try:
            assessment_id = UUID(result["assessment_id"])
            status = str(result["assessment_status"])
            replay = bool(result["is_replay"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RepositoryUnavailable(
                "Assessment admission returned an invalid response."
            ) from exc

        acknowledged_at = None
        if result.get("external_inference_acknowledged_at"):
            try:
                acknowledged_at = datetime.fromisoformat(
                    result["external_inference_acknowledged_at"].replace("Z", "+00:00")
                )
            except (TypeError, ValueError) as exc:
                raise RepositoryUnavailable(
                    "The stored consent timestamp could not be read."
                ) from exc

        return AssessmentAdmission(
            assessment_id=assessment_id,
            status=status,
            replay=replay,
            acknowledged_at=acknowledged_at,
        )

    async def store_image(
        self,
        *,
        user_id: UUID,
        assessment_id: UUID,
        perspective: str,
        storage_path: str,
        image: ValidatedImage,
    ) -> UUID:
        rows = await self._request(
            "POST",
            "rpc/store_assessment_image",
            payload={
                "p_user_id": str(user_id),
                "p_assessment_id": str(assessment_id),
                "p_perspective": perspective,
                "p_storage_bucket": "assessment-images",
                "p_storage_path": storage_path,
                "p_media_type": image.media_type,
                "p_byte_size": len(image.content),
                "p_width": image.width,
                "p_height": image.height,
            },
        )
        return self._extract_uuid(rows)

    async def record_inference_attempt(self, *, user_id: UUID, assessment_id: UUID) -> int:
        rows = await self._request(
            "POST",
            "rpc/record_inference_attempt",
            payload={"p_user_id": str(user_id), "p_assessment_id": str(assessment_id)},
        )
        if isinstance(rows, int):
            return rows
        raise RepositoryUnavailable("Inference accounting returned an invalid response.")

    async def store_check(
        self,
        *,
        user_id: UUID,
        assessment_id: UUID,
        check: AssessmentCheckResult,
    ) -> UUID:
        rows = await self._request(
            "POST",
            "rpc/store_assessment_check",
            payload={
                "p_user_id": str(user_id),
                "p_assessment_id": str(assessment_id),
                "p_check_type": check.check_type.value,
                "p_state": check.state.value,
                "p_reason_code": check.reason_code,
                "p_reason": check.reason,
                "p_confidence_score": check.confidence_score,
                "p_confidence_status": check.confidence_status.value,
                "p_evidence_perspective": check.evidence_perspective,
            },
        )
        return self._extract_uuid(rows)

    async def complete(
        self,
        *,
        user_id: UUID,
        assessment_id: UUID,
        overall_state: str,
        reason: str,
        model_provider: str,
        model_project: str,
        model_version: str,
    ) -> None:
        await self._request(
            "POST",
            "rpc/complete_assessment",
            payload={
                "p_user_id": str(user_id),
                "p_assessment_id": str(assessment_id),
                "p_overall_state": overall_state,
                "p_reason": reason,
                "p_model_provider": model_provider,
                "p_model_project": model_project,
                "p_model_version": model_version,
            },
        )

    async def fail(self, *, user_id: UUID, assessment_id: UUID, failure_code: str) -> None:
        await self._request(
            "POST",
            "rpc/fail_assessment",
            payload={
                "p_user_id": str(user_id),
                "p_assessment_id": str(assessment_id),
                "p_failure_code": failure_code,
            },
        )

    async def get_assessment(
        self, *, user_id: UUID, assessment_id: UUID, access_token: str
    ) -> dict[str, Any] | None:
        if self._settings.supabase_anon_key is None:
            raise RepositoryConfigurationError("SUPABASE_ANON_KEY is required for owner reads.")
        if not access_token.strip():
            raise RepositoryConfigurationError("A verified user token is required for owner reads.")
        url = f"{self._base_url()}/rest/v1/assessments"
        try:
            async with httpx.AsyncClient(timeout=DATABASE_TIMEOUT_SECONDS) as client:
                response = await client.get(
                    url,
                    params={
                        "select": (
                            "id,created_at,completed_at,status,overall_state,reason,"
                            "model_provider,"
                            "external_inference_acknowledged_at,"
                            "external_inference_disclosure_version,"
                            "assessment_checks(check_type,state,reason_code,reason,"
                            "confidence_score,confidence_status),"
                            "assessment_images(perspective,media_type,byte_size,deleted_at)"
                        ),
                        "id": f"eq.{assessment_id}",
                        "user_id": f"eq.{user_id}",
                        "limit": "1",
                    },
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "apikey": self._settings.supabase_anon_key.get_secret_value(),
                    },
                )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise RepositoryUnavailable("Assessment storage is temporarily unavailable.") from exc
        if response.is_error:
            raise RepositoryUnavailable("Assessment storage could not load this result.")
        try:
            rows = response.json()
        except ValueError as exc:
            raise RepositoryUnavailable("Assessment storage returned an invalid response.") from exc
        if not isinstance(rows, list) or not rows:
            return None
        record = rows[0]
        model_provider = record.pop("model_provider", None)
        if model_provider == "roboflow":
            record["inference_mode"] = "hosted"
        elif model_provider == "mock":
            record["inference_mode"] = "mock"
        else:
            raise RepositoryUnavailable(
                "Assessment storage returned an unknown inference provider."
            )
        checks = record.pop("assessment_checks", [])
        helmet_checks = [check for check in checks if check.get("check_type") == "helmet"]
        record["checks"] = helmet_checks
        helmet_check = helmet_checks[0] if helmet_checks else None
        reason_code = helmet_check.get("reason_code") if helmet_check else None
        detection_result, detected_class = (
            {
                "helmet_detected": ("Helmet Detected", "Helmet"),
                "no_helmet_detected": ("No Helmet Detected", "No Helmet"),
            }.get(reason_code, ("Unable to Verify", None))
            if model_provider == "roboflow"
            else ("Unable to Verify", None)
        )
        record["detection_result"] = detection_result
        record["detected_class"] = detected_class
        record["confidence_score"] = (
            helmet_check.get("confidence_score")
            if helmet_check and detection_result != "Unable to Verify"
            else None
        )
        record["view_results"] = []
        record["reason"] = (
            "This is simulated mock output; no AI model was run. It is not evidence "
            "about the rider or helmet use."
            if model_provider == "mock"
            else "This result reports helmet-object classes only. It does not verify "
            "whether a helmet is worn correctly or fits, and it does not establish "
            "rider safety."
        )
        record["images"] = [
            {
                "perspective": image["perspective"],
                "media_type": image["media_type"],
                "byte_size": image["byte_size"],
                "deleted": image["deleted_at"] is not None,
            }
            for image in record.pop("assessment_images", [])
        ]
        return record

    @staticmethod
    def _extract_uuid(rows: Any) -> UUID:
        value: Any = rows
        if isinstance(rows, list) and rows:
            value = rows[0]
        if isinstance(value, dict):
            value = next(iter(value.values()), None)
        try:
            return UUID(str(value))
        except (TypeError, ValueError) as exc:
            raise RepositoryUnavailable(
                "Assessment storage returned an invalid identifier."
            ) from exc
