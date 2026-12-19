import base64
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

import cv2
import httpx
import numpy as np
import pytest
from fastapi import FastAPI

from app.api.v1.assessments import get_assessment_service
from app.auth.supabase_jwt import AuthenticatedUser, get_authenticated_user
from app.cv.providers.roboflow import (
    InferenceAuthenticationError,
    InferenceRateLimited,
    InferenceTimeout,
    InferenceUnavailable,
)
from app.main import app
from app.services.assessment_service import (
    AssessmentFailed,
    QuotaExceeded,
)

USER_ID = UUID("a59bb58a-1742-4ac7-a7b1-38a3ba4a1171")
DISCLOSURE_VERSION = "helmetcheck-v1"


def valid_jpeg(label: str = "front fixture") -> bytes:
    image = np.zeros((480, 640, 3), dtype=np.uint8)
    image[:, :, 0] = np.arange(640, dtype=np.uint8)
    image[:, :, 1] = np.arange(480, dtype=np.uint8)[:, None]
    cv2.putText(
        image,
        label,
        (10, 100),
        cv2.FONT_HERSHEY_SIMPLEX,
        1,
        (255, 255, 255),
        2,
    )
    success, encoded = cv2.imencode(".jpg", image)
    assert success
    return encoded.tobytes()


@dataclass
class FakeAdmission:
    assessment_id: UUID
    status: str
    replay: bool
    acknowledged_at: datetime


@dataclass
class FakeRepository:
    quota_exhausted: bool = False
    quota_code: str = "daily_assessment_quota_exceeded"
    failed: bool = False
    existing: FakeAdmission | None = None
    admitted: list[dict] = field(default_factory=list)
    image_metadata: list[dict] = field(default_factory=list)
    inference_attempts: list[UUID] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)
    completed: list[dict] = field(default_factory=list)
    failures: list[dict] = field(default_factory=list)
    assessment_record: dict | None = None
    generated_times: list[datetime] = field(default_factory=list)

    async def admit(self, **kwargs):
        if self.existing:
            return self.existing
        if self.quota_exhausted:
            raise QuotaExceeded(self.quota_code)
        if self.failed:
            raise AssessmentFailed("assessment_failed")
        server_time = datetime.now(UTC)
        self.generated_times.append(server_time)
        admission = FakeAdmission(
            assessment_id=uuid4(),
            status="processing",
            replay=False,
            acknowledged_at=server_time,
        )
        self.admitted.append(kwargs)
        return admission

    async def store_image(self, **kwargs):
        self.image_metadata.append(kwargs)
        return uuid4()

    async def record_inference_attempt(self, **kwargs):
        self.inference_attempts.append(kwargs["assessment_id"])

    async def store_check(self, **kwargs):
        check = kwargs["check"]
        self.checks.append(
            {
                "check_type": check.check_type,
                "state": check.state,
                "reason_code": check.reason_code,
                "reason": check.reason,
                "confidence_score": check.confidence_score,
                "confidence_status": check.confidence_status,
            }
        )

    async def complete(self, **kwargs):
        self.completed.append(kwargs)
        self.assessment_record = {
            "id": str(kwargs["assessment_id"]),
            "created_at": "2026-12-19T10:00:00+00:00",
            "completed_at": "2026-12-19T10:00:01+00:00",
            "status": "completed",
            "overall_state": kwargs["overall_state"],
            "reason": kwargs["reason"],
            "inference_mode": ("hosted" if kwargs["model_provider"] == "roboflow" else "mock"),
            "external_inference_acknowledged_at": self.generated_times[0].isoformat(),
            "external_inference_disclosure_version": DISCLOSURE_VERSION,
            "checks": [
                {
                    "check_type": check["check_type"].value,
                    "state": check["state"].value,
                    "reason_code": check["reason_code"],
                    "reason": check["reason"],
                    "confidence_score": check["confidence_score"],
                    "confidence_status": check["confidence_status"].value,
                }
                for check in self.checks
            ],
            "images": [
                {
                    "perspective": "front",
                    "media_type": "image/jpeg",
                    "byte_size": 2048,
                    "deleted": False,
                },
                {
                    "perspective": "side",
                    "media_type": "image/jpeg",
                    "byte_size": 2048,
                    "deleted": False,
                },
            ],
        }

    async def fail(self, **kwargs):
        self.failures.append(kwargs)
        self.existing = FakeAdmission(
            assessment_id=kwargs["assessment_id"],
            status="failed",
            replay=True,
            acknowledged_at=self.generated_times[0],
        )

    async def get_assessment(self, **kwargs):
        return self.assessment_record


@dataclass
class FakeStorage:
    uploaded: list[dict] = field(default_factory=list)

    async def upload_image(self, **kwargs):
        self.uploaded.append(kwargs)
        return f"{kwargs['perspective']}.jpg"

    async def cleanup_assessment_images(self, **kwargs):
        return None


@dataclass
class FakeDetector:
    calls: list[dict] = field(default_factory=list)
    failure: Exception | None = None

    async def detect(self, *, image_bytes: bytes, perspective: str):
        self.calls.append({"image_bytes": image_bytes, "perspective": perspective})
        if self.failure:
            raise self.failure
        return [{"class": "Helmet", "confidence": 0.99}]


@dataclass
class Harness:
    repository: FakeRepository = field(default_factory=FakeRepository)
    storage: FakeStorage = field(default_factory=FakeStorage)
    detector: FakeDetector = field(default_factory=FakeDetector)


def create_harness_app(harness: Harness | None = None) -> tuple[FastAPI, Harness]:
    state = harness or Harness()
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(
        user_id=USER_ID,
        access_token="test-token",
    )
    app.dependency_overrides[get_assessment_service] = lambda: create_test_service(state)
    return app, state


def create_test_service(harness: Harness):
    from app.services.assessment_service import AssessmentService
    from app.settings import Settings

    return AssessmentService(
        settings=Settings(_env_file=None),
        repository=harness.repository,
        storage=harness.storage,
        detector=harness.detector,
    )


def create_authenticated_app(service=None):
    app.dependency_overrides[get_authenticated_user] = lambda: AuthenticatedUser(
        user_id=USER_ID,
        access_token="test-token",
    )
    if service is not None:
        app.dependency_overrides[get_assessment_service] = lambda: service
    return app


async def post_assessment(client, idempotency_key, disclosure_version=DISCLOSURE_VERSION):
    return await client.post(
        "/api/v1/assessments",
        headers={"Idempotency-Key": idempotency_key},
        data={
            "external_inference_acknowledged": "true",
            "external_inference_disclosure_version": disclosure_version,
        },
        files={
            "front_image": ("front.jpg", valid_jpeg(), "image/jpeg"),
            "side_image": ("side.jpg", valid_jpeg("side fixture"), "image/jpeg"),
        },
    )


@pytest.fixture(autouse=True)
def clear_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_valid_submission_persists_server_time_before_two_mock_calls():
    application, harness = create_harness_app()
    image = valid_jpeg()
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "valid-submission-key-001"},
            data={
                "external_inference_acknowledged": "true",
                "external_inference_disclosure_version": DISCLOSURE_VERSION,
            },
            files={
                "front_image": ("front.jpg", image, "image/jpeg"),
                "side_image": ("side.jpg", valid_jpeg("side fixture"), "image/jpeg"),
            },
        )

    assert response.status_code == 201
    payload = response.json()
    assert payload["overall_state"] == "Unable to Verify"
    assert payload["detection_result"] == "Unable to Verify"
    assert payload["detected_class"] is None
    assert payload["inference_mode"] == "mock"
    assert "simulated" in payload["reason"].lower()
    assert "no ai model was run" in payload["reason"].lower()
    assert "model detected" not in response.text.lower()
    assert [view["perspective"] for view in payload["view_results"]] == ["front", "side"]
    assert all(view["detection_result"] == "Unable to Verify" for view in payload["view_results"])
    assert payload["external_inference_disclosure_version"] == DISCLOSURE_VERSION
    assert datetime.fromisoformat(payload["external_inference_acknowledged_at"]).tzinfo
    assert len(harness.detector.calls) == 2
    assert len(harness.repository.inference_attempts) == 2
    assert (
        datetime.fromisoformat(payload["external_inference_acknowledged_at"])
        == (harness.repository.generated_times[0])
    )
    assert "acknowledged_at" not in harness.repository.admitted[0]
    assert "external_inference_acknowledged_at" not in harness.repository.admitted[0]
    assert len(harness.repository.checks) == 1
    assert harness.repository.checks[0]["check_type"].value == "helmet"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "form_data",
    [
        {"external_inference_disclosure_version": DISCLOSURE_VERSION},
        {
            "external_inference_acknowledged": "false",
            "external_inference_disclosure_version": DISCLOSURE_VERSION,
        },
        {
            "external_inference_acknowledged": "true",
            "external_inference_disclosure_version": "old-version",
        },
    ],
)
async def test_missing_false_or_stale_acknowledgment_never_admits_or_calls_detector(form_data):
    application, harness = create_harness_app()
    image = valid_jpeg()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "invalid-consent-key-0001"},
            data=form_data,
            files={
                "front_image": ("front.jpg", image, "image/jpeg"),
                "side_image": ("side.jpg", valid_jpeg("side fixture"), "image/jpeg"),
            },
        )

    assert response.status_code == 422
    assert harness.repository.admitted == []
    assert harness.storage.uploaded == []
    assert harness.detector.calls == []


@pytest.mark.asyncio
async def test_missing_consent_never_dispatches_a_roboflow_http_request(monkeypatch):
    from pydantic import SecretStr

    from app.cv.providers import roboflow
    from app.cv.providers.roboflow import RoboflowDetector
    from app.services.assessment_service import AssessmentService, InvalidConsent
    from app.settings import Settings

    requests = []
    real_async_client = httpx.AsyncClient

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"predictions": []})

    def create_mock_client(*, timeout):
        return real_async_client(
            transport=httpx.MockTransport(handler),
            timeout=timeout,
        )

    monkeypatch.setattr(roboflow.httpx, "AsyncClient", create_mock_client)
    settings = Settings(
        _env_file=None,
        roboflow_inference_enabled=True,
        roboflow_api_key=SecretStr("not-a-real-test-key"),
    )
    repository = FakeRepository()
    service = AssessmentService(
        settings=settings,
        repository=repository,
        storage=FakeStorage(),
        detector=RoboflowDetector(settings),
    )

    with pytest.raises(InvalidConsent):
        await service.submit(
            user_id=USER_ID,
            access_token="test-token",
            front_content=b"not decoded after consent rejection",
            front_media_type="image/jpeg",
            side_content=b"not decoded after consent rejection",
            side_media_type="image/jpeg",
            acknowledged=False,
            disclosure_version=DISCLOSURE_VERSION,
            idempotency_key="missing-consent-roboflow-1",
        )

    assert requests == []
    assert repository.admitted == []


@pytest.mark.asyncio
async def test_stale_consent_is_rejected_without_a_roboflow_http_request(monkeypatch):
    from pydantic import SecretStr

    from app.cv.providers import roboflow
    from app.cv.providers.roboflow import RoboflowDetector
    from app.services.assessment_service import AssessmentService
    from app.settings import Settings

    api_key = "test-stale-consent-key"
    settings = Settings(
        _env_file=None,
        roboflow_inference_enabled=True,
        roboflow_api_key=SecretStr(api_key),
    )
    repository = FakeRepository()
    storage = FakeStorage()
    detector = RoboflowDetector(settings)
    service = AssessmentService(
        settings=settings,
        repository=repository,
        storage=storage,
        detector=detector,
    )
    requests = []
    real_async_client = httpx.AsyncClient
    application = create_authenticated_app(service)
    api_client = real_async_client(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    )

    def provider_handler(request):
        requests.append(request)
        return httpx.Response(200, json={"predictions": []})

    def provider_client(*, timeout, verify):
        return real_async_client(
            transport=httpx.MockTransport(provider_handler),
            timeout=timeout,
            verify=verify,
        )

    monkeypatch.setattr(roboflow.httpx, "AsyncClient", provider_client)

    async with api_client:
        response = await post_assessment(
            api_client,
            "stale-consent-provider-key-01",
            disclosure_version="outdated-disclosure",
        )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_disclosure_acknowledgment"
    assert requests == []
    assert repository.admitted == []
    assert storage.uploaded == []
    assert api_key not in response.text


@pytest.mark.asyncio
async def test_disabled_hosted_inference_selects_mock_without_provider_requests(monkeypatch):
    from app.api.v1 import assessments as assessment_api
    from app.cv.providers import roboflow
    from app.cv.providers.mock import MockDetector
    from app.settings import Settings

    settings = Settings(_env_file=None, roboflow_inference_enabled=False)
    repository = FakeRepository()
    storage = FakeStorage()
    selected_detectors = []
    provider_requests = []

    class TrackingMockDetector(MockDetector):
        def __init__(self):
            self.calls = []
            selected_detectors.append(self)

        async def detect(self, *, image_bytes: bytes, perspective: str):
            self.calls.append(perspective)
            return await super().detect(image_bytes=image_bytes, perspective=perspective)

    def unexpected_roboflow_detector(*_args, **_kwargs):
        raise AssertionError("Roboflow detector must not be constructed when disabled.")

    monkeypatch.setattr(assessment_api, "get_settings", lambda: settings)
    monkeypatch.setattr(
        assessment_api,
        "SupabaseAssessmentRepository",
        lambda _settings: repository,
    )
    monkeypatch.setattr(assessment_api, "StorageAdapter", lambda _settings: storage)
    monkeypatch.setattr(assessment_api, "MockDetector", TrackingMockDetector)
    monkeypatch.setattr(assessment_api, "RoboflowDetector", unexpected_roboflow_detector)

    real_async_client = httpx.AsyncClient
    application = create_authenticated_app()
    api_client = real_async_client(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    )

    def provider_handler(request):
        provider_requests.append(request)
        return httpx.Response(200, json={"predictions": []})

    def provider_client(*, timeout, verify):
        return real_async_client(
            transport=httpx.MockTransport(provider_handler),
            timeout=timeout,
            verify=verify,
        )

    monkeypatch.setattr(roboflow.httpx, "AsyncClient", provider_client)

    async with api_client:
        response = await post_assessment(api_client, "mock-mode-no-provider-key-01")

    assert response.status_code == 201
    assert response.json()["inference_mode"] == "mock"
    assert len(selected_detectors) == 1
    assert isinstance(selected_detectors[0], MockDetector)
    assert selected_detectors[0].calls == ["front", "side"]
    assert provider_requests == []


@pytest.mark.asyncio
async def test_hosted_assessment_response_does_not_expose_provider_key(monkeypatch, caplog):
    from pydantic import SecretStr

    from app.api.v1 import assessments as assessment_api
    from app.cv.providers import roboflow
    from app.cv.providers.roboflow import RoboflowDetector
    from app.settings import Settings

    api_key = "test-hosted-response-key"
    settings = Settings(
        _env_file=None,
        roboflow_inference_enabled=True,
        roboflow_api_key=SecretStr(api_key),
    )
    repository = FakeRepository()
    storage = FakeStorage()
    monkeypatch.setattr(assessment_api, "get_settings", lambda: settings)
    monkeypatch.setattr(
        assessment_api,
        "SupabaseAssessmentRepository",
        lambda _settings: repository,
    )
    monkeypatch.setattr(assessment_api, "StorageAdapter", lambda _settings: storage)
    service = assessment_api.get_assessment_service()
    assert isinstance(service.detector, RoboflowDetector)
    assert assessment_api.get_assessment_configuration()["inference_mode"] == "hosted"

    requests = []
    real_async_client = httpx.AsyncClient
    application = create_authenticated_app(service)
    api_client = real_async_client(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    )

    def provider_handler(request):
        requests.append(request)
        class_name = "Helmet" if len(requests) == 1 else "No Helmet"
        return httpx.Response(
            200,
            json={
                "predictions": [
                    {
                        "class": class_name,
                        "confidence": 0.91 if len(requests) == 1 else 0.81,
                        "x": 120,
                        "y": 80,
                        "width": 220,
                        "height": 250,
                    }
                ]
            },
        )

    def provider_client(*, timeout, verify):
        return real_async_client(
            transport=httpx.MockTransport(provider_handler),
            timeout=timeout,
            verify=verify,
        )

    monkeypatch.setattr(roboflow.httpx, "AsyncClient", provider_client)

    async with api_client:
        response = await post_assessment(api_client, "hosted-response-safe-key-01")

    assert response.status_code == 201
    assert response.json()["inference_mode"] == "hosted"
    assert response.json()["overall_state"] == "Unable to Verify"
    assert response.json()["detection_result"] == "Helmet Detected"
    assert response.json()["detected_class"] == "Helmet"
    assert response.json()["confidence_score"] == 0.91
    assert response.json()["checks"][0]["check_type"] == "helmet"
    assert "chin_strap" not in response.text
    assert "returned the class 'Helmet'" in response.json()["checks"][0]["reason"]
    assert [view["perspective"] for view in response.json()["view_results"]] == ["front", "side"]
    assert response.json()["view_results"][0]["detection_result"] == "Helmet Detected"
    assert response.json()["view_results"][1]["detection_result"] == "No Helmet Detected"
    assert response.json()["view_results"][1]["predictions"][0]["class_name"] == "No Helmet"
    assert api_key not in response.text
    assert api_key not in caplog.text
    assert len(requests) == 2
    assert all(
        str(request.url) == "https://serverless.roboflow.com/motorcycle-helmet-q0wmd/1"
        for request in requests
    )
    assert base64.b64decode(requests[0].content) == valid_jpeg()
    assert base64.b64decode(requests[1].content) == valid_jpeg("side fixture")
    assert repository.completed[0]["model_provider"] == "roboflow"
    assert repository.completed[0]["model_project"] == "motorcycle-helmet-q0wmd"
    assert repository.completed[0]["model_version"] == "1"


@pytest.mark.asyncio
async def test_sanitized_provider_error_and_logs_do_not_expose_api_key(monkeypatch, caplog):
    from pydantic import SecretStr

    from app.cv.providers import roboflow
    from app.cv.providers.roboflow import RoboflowDetector
    from app.services.assessment_service import AssessmentService
    from app.settings import Settings

    api_key = "test-provider-error-key"
    settings = Settings(
        _env_file=None,
        roboflow_inference_enabled=True,
        roboflow_api_key=SecretStr(api_key),
    )
    repository = FakeRepository()
    storage = FakeStorage()
    service = AssessmentService(
        settings=settings,
        repository=repository,
        storage=storage,
        detector=RoboflowDetector(settings),
    )
    real_async_client = httpx.AsyncClient
    application = create_authenticated_app(service)
    api_client = real_async_client(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    )

    def provider_handler(_request):
        return httpx.Response(401, json={"message": api_key})

    def provider_client(*, timeout, verify):
        return real_async_client(
            transport=httpx.MockTransport(provider_handler),
            timeout=timeout,
            verify=verify,
        )

    monkeypatch.setattr(roboflow.httpx, "AsyncClient", provider_client)

    async with api_client:
        response = await post_assessment(api_client, "provider-error-safe-key-01")

    assert response.status_code == 502
    assert response.json()["code"] == "provider_authentication_failed"
    assert api_key not in response.text
    assert api_key not in caplog.text


@pytest.mark.asyncio
async def test_client_timestamp_is_rejected_and_never_used():
    application, harness = create_harness_app()
    image = valid_jpeg()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "client-time-key-000001"},
            data={
                "external_inference_acknowledged": "true",
                "external_inference_disclosure_version": DISCLOSURE_VERSION,
                "external_inference_acknowledged_at": "2000-01-01T00:00:00Z",
            },
            files={
                "front_image": ("front.jpg", image, "image/jpeg"),
                "side_image": ("side.jpg", valid_jpeg("side fixture"), "image/jpeg"),
            },
        )

    assert response.status_code == 422
    assert harness.repository.admitted == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "quota_code",
    ["daily_assessment_quota_exceeded", "assessment_rate_limit_exceeded"],
)
async def test_quota_exhaustion_happens_before_upload_and_inference(quota_code):
    harness = Harness(repository=FakeRepository(quota_exhausted=True, quota_code=quota_code))
    application, state = create_harness_app(harness)
    image = valid_jpeg()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "quota-exhaustion-key-01"},
            data={
                "external_inference_acknowledged": "true",
                "external_inference_disclosure_version": DISCLOSURE_VERSION,
            },
            files={
                "front_image": ("front.jpg", image, "image/jpeg"),
                "side_image": ("side.jpg", valid_jpeg("side fixture"), "image/jpeg"),
            },
        )

    assert response.status_code == 429
    assert response.json()["code"] == quota_code
    assert state.storage.uploaded == []
    assert state.detector.calls == []


@pytest.mark.asyncio
async def test_replay_does_not_trigger_duplicate_inference():
    harness = Harness()
    application, _ = create_harness_app(harness)
    image = valid_jpeg()
    request_data = {
        "external_inference_acknowledged": "true",
        "external_inference_disclosure_version": DISCLOSURE_VERSION,
    }
    files = [
        ("front_image", ("front.jpg", image, "image/jpeg")),
        ("side_image", ("side.jpg", valid_jpeg("side fixture"), "image/jpeg")),
    ]

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        first = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "duplicate-submission-key-01"},
            data=request_data,
            files=files,
        )
        harness.repository.existing = FakeAdmission(
            assessment_id=UUID(first.json()["id"]),
            status="completed",
            replay=True,
            acknowledged_at=datetime.fromisoformat(
                first.json()["external_inference_acknowledged_at"]
            ),
        )
        replay = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "duplicate-submission-key-01"},
            data=request_data,
            files=files,
        )

    assert first.status_code == 201
    assert replay.status_code == 200
    assert len(harness.detector.calls) == 2


@pytest.mark.asyncio
async def test_failed_idempotency_replay_does_not_retry_inference():
    harness = Harness(
        repository=FakeRepository(
            existing=FakeAdmission(
                assessment_id=uuid4(),
                status="failed",
                replay=True,
                acknowledged_at=datetime.now(UTC),
            )
        )
    )
    application, state = create_harness_app(harness)
    image = valid_jpeg()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "provider-failure-replay-1"},
            data={
                "external_inference_acknowledged": "true",
                "external_inference_disclosure_version": DISCLOSURE_VERSION,
            },
            files={
                "front_image": ("front.jpg", image, "image/jpeg"),
                "side_image": ("side.jpg", valid_jpeg("side fixture"), "image/jpeg"),
            },
        )

    assert response.status_code == 503
    assert state.detector.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "expected_status", "expected_code"),
    [
        (InferenceRateLimited("provider limit"), 503, "provider_rate_limited"),
        (
            InferenceAuthenticationError("invalid provider key"),
            502,
            "provider_authentication_failed",
        ),
        (InferenceTimeout("provider timeout"), 503, "assessment_unavailable"),
        (InferenceUnavailable("provider unavailable"), 503, "assessment_unavailable"),
    ],
)
async def test_provider_failures_are_reported_and_same_key_replay_does_not_retry(
    failure,
    expected_status,
    expected_code,
):
    harness = Harness(detector=FakeDetector(failure=failure))
    application, state = create_harness_app(harness)
    image = valid_jpeg()
    request_data = {
        "external_inference_acknowledged": "true",
        "external_inference_disclosure_version": DISCLOSURE_VERSION,
    }
    files = [
        ("front_image", ("front.jpg", image, "image/jpeg")),
        ("side_image", ("side.jpg", valid_jpeg("side fixture"), "image/jpeg")),
    ]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application),
        base_url="http://test",
    ) as client:
        first = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "provider-failure-key-001"},
            data=request_data,
            files=files,
        )
        replay = await client.post(
            "/api/v1/assessments",
            headers={"Idempotency-Key": "provider-failure-key-001"},
            data=request_data,
            files=files,
        )

    assert first.status_code == expected_status
    assert first.json()["code"] == expected_code
    assert replay.status_code == 503
    assert replay.json()["code"] == "previous_assessment_failed"
    assert len(state.detector.calls) == 1
    assert len(state.repository.failures) == 1
