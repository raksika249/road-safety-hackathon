import base64
import socket
import ssl

import httpx
import pytest
from pydantic import SecretStr

from app.cv.decision import AssessmentState, DetectionResult, build_helmet_check
from app.cv.providers import roboflow
from app.cv.providers.roboflow import (
    InferenceAuthenticationError,
    InferenceRateLimited,
    InferenceTimeout,
    InferenceUnavailable,
    InvalidInferenceResponse,
    RoboflowDetector,
)
from app.settings import Settings

TEST_API_KEY = "not-a-real-test-key"
MODEL_ID = "motorcycle-helmet-q0wmd/1"


def hosted_settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        roboflow_inference_enabled=True,
        roboflow_api_key=SecretStr(TEST_API_KEY),
        **overrides,
    )


def mock_provider(
    monkeypatch,
    handler,
    observed_timeouts: list[float] | None = None,
    observed_ssl_contexts: list[ssl.SSLContext] | None = None,
) -> list:
    requests = []
    real_async_client = httpx.AsyncClient

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return handler(request)

    def create_client(*, timeout: float, verify: ssl.SSLContext) -> httpx.AsyncClient:
        if observed_timeouts is not None:
            observed_timeouts.append(timeout)
        if observed_ssl_contexts is not None:
            observed_ssl_contexts.append(verify)
        return real_async_client(
            transport=httpx.MockTransport(handle),
            timeout=timeout,
            verify=verify,
        )

    monkeypatch.setattr(roboflow.httpx, "AsyncClient", create_client)
    return requests


def prediction(class_name: str = "Helmet") -> dict:
    return {
        "class": class_name,
        "confidence": 0.91,
        "x": 120,
        "y": 80,
        "width": 220,
        "height": 250,
    }


@pytest.mark.asyncio
async def test_uses_model_version_url_and_form_encoded_image(monkeypatch):
    observed_timeouts: list[float] = []
    observed_ssl_contexts: list[ssl.SSLContext] = []
    requests = mock_provider(
        monkeypatch,
        lambda _request: httpx.Response(200, json={"predictions": [prediction()]}),
        observed_timeouts,
        observed_ssl_contexts,
    )
    settings = hosted_settings(inference_timeout_seconds=4.5)

    detections = await RoboflowDetector(settings).detect(
        image_bytes=b"test-image-bytes",
        perspective="front",
    )

    request = requests[0]
    assert str(request.url) == f"https://serverless.roboflow.com/{MODEL_ID}"
    assert request.headers["authorization"] == f"Bearer {TEST_API_KEY}"
    assert request.headers["content-type"] == "application/x-www-form-urlencoded"
    assert len(request.url.params) == 0
    assert request.content == base64.b64encode(b"test-image-bytes")
    assert observed_timeouts == [4.5]
    ssl_context = observed_ssl_contexts[0]
    assert ssl_context.check_hostname
    assert ssl_context.verify_mode == ssl.CERT_REQUIRED
    assert detections[0].class_name == "Helmet"
    assert detections[0].confidence == 0.91
    assert (detections[0].x, detections[0].y) == (120, 80)


@pytest.mark.asyncio
async def test_normalizes_no_helmet_detection_without_classifying_absence(monkeypatch):
    mock_provider(
        monkeypatch,
        lambda _request: httpx.Response(
            200,
            json={"predictions": [prediction("No Helmet")]},
        ),
    )

    detections = await RoboflowDetector(hosted_settings()).detect(
        image_bytes=b"test-image-bytes",
        perspective="front",
    )
    check = build_helmet_check(detections, inference_mode="hosted")

    assert detections[0].class_name == "No Helmet"
    assert check.detection_result == DetectionResult.NO_HELMET_DETECTED
    assert check.state == AssessmentState.UNABLE_TO_VERIFY
    assert "No Helmet" in check.reason
    assert "does not prove" in check.reason.lower()


@pytest.mark.asyncio
async def test_empty_predictions_remain_empty_and_do_not_prove_absence(monkeypatch):
    mock_provider(
        monkeypatch,
        lambda _request: httpx.Response(200, json={"predictions": []}),
    )

    detections = await RoboflowDetector(hosted_settings()).detect(
        image_bytes=b"test-image-bytes",
        perspective="front",
    )
    check = build_helmet_check(detections, inference_mode="hosted")

    assert detections == []
    assert check.detection_result == DetectionResult.UNABLE_TO_VERIFY
    assert check.state == AssessmentState.UNABLE_TO_VERIFY
    assert "does not prove" in check.reason.lower()


@pytest.mark.asyncio
async def test_invalid_api_key_response_is_sanitized(monkeypatch):
    mock_provider(
        monkeypatch,
        lambda _request: httpx.Response(401, json={"message": "invalid provider credential"}),
    )

    with pytest.raises(InferenceAuthenticationError) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert TEST_API_KEY not in str(error.value)
    assert "invalid provider credential" not in str(error.value)


@pytest.mark.asyncio
async def test_network_failure_is_sanitized_without_retry(monkeypatch):
    def raise_network_error(_request):
        raise httpx.ConnectError(f"test connection failure containing {TEST_API_KEY}")

    requests = mock_provider(monkeypatch, raise_network_error)

    with pytest.raises(InferenceUnavailable) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == "connect_error"
    assert TEST_API_KEY not in str(error.value)
    assert TEST_API_KEY not in error.value.provider_message
    assert error.value.__suppress_context__
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_timeout_is_sanitized_without_retry(monkeypatch):
    def raise_timeout(_request):
        raise httpx.ReadTimeout("test timeout")

    requests = mock_provider(monkeypatch, raise_timeout)

    with pytest.raises(InferenceTimeout) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == "read_timeout"
    assert len(requests) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("failure", "category", "exception_type"),
    [
        (
            lambda: httpx.ConnectTimeout("connect timeout"),
            "connect_timeout",
            InferenceTimeout,
        ),
        (
            lambda: httpx.ReadTimeout("read timeout"),
            "read_timeout",
            InferenceTimeout,
        ),
        (
            lambda: httpx.ProxyError("proxy failure"),
            "proxy_error",
            InferenceUnavailable,
        ),
        (
            lambda: httpx.RemoteProtocolError("protocol failure"),
            "remote_protocol_error",
            InferenceUnavailable,
        ),
    ],
)
async def test_transport_failures_are_classified_without_sensitive_details(
    monkeypatch,
    failure,
    category,
    exception_type,
):
    def raise_failure(_request):
        raise failure()

    requests = mock_provider(
        monkeypatch,
        raise_failure,
    )

    with pytest.raises(exception_type) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == category
    assert error.value.status_code is None
    assert TEST_API_KEY not in str(error.value)
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_tls_verification_failure_is_classified_and_sanitized(monkeypatch):
    def fail_with_tls_error(_request):
        try:
            raise ssl.SSLCertVerificationError(20, "sensitive certificate detail")
        except ssl.SSLCertVerificationError as cause:
            raise httpx.ConnectError(f"request failed {TEST_API_KEY}") from cause

    mock_provider(monkeypatch, fail_with_tls_error)

    with pytest.raises(InferenceUnavailable) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == "tls_error"
    assert TEST_API_KEY not in str(error.value)
    assert "sensitive certificate detail" not in str(error.value)


@pytest.mark.asyncio
async def test_tls_verification_failure_through_proxy_is_not_misclassified(monkeypatch):
    def fail_with_proxy_tls_error(_request):
        try:
            raise ssl.SSLCertVerificationError(20, "sensitive certificate detail")
        except ssl.SSLCertVerificationError as cause:
            raise httpx.ProxyError("proxy connection failed") from cause

    mock_provider(monkeypatch, fail_with_proxy_tls_error)

    with pytest.raises(InferenceUnavailable) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == "tls_error"
    assert "sensitive certificate detail" not in str(error.value)


@pytest.mark.asyncio
async def test_dns_failure_is_classified(monkeypatch):
    def fail_with_dns_error(_request):
        try:
            raise socket.gaierror("sensitive resolver detail")
        except socket.gaierror as cause:
            raise httpx.ConnectError("request failed") from cause

    mock_provider(monkeypatch, fail_with_dns_error)

    with pytest.raises(InferenceUnavailable) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == "dns_error"
    assert "sensitive resolver detail" not in str(error.value)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not-json"),
        httpx.Response(200, json={"predictions": {"class": "Helmet"}}),
        httpx.Response(200, json={"predictions": [{**prediction(), "confidence": 2.0}]}),
        httpx.Response(200, json={"predictions": [{**prediction(), "class": ""}]}),
        httpx.Response(
            200,
            content=(
                b'{"predictions":[{"class":"Helmet","confidence":0.91,'
                b'"x":Infinity,"y":80,"width":220,"height":250}]}'
            ),
        ),
    ],
    ids=[
        "invalid-json",
        "wrong-shape",
        "invalid-confidence",
        "empty-class",
        "non-finite-coordinate",
    ],
)
async def test_malformed_provider_responses_are_rejected(monkeypatch, response):
    mock_provider(monkeypatch, lambda _request: response)

    with pytest.raises(InvalidInferenceResponse):
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "exception_type", "category"),
    [
        (401, InferenceAuthenticationError, "authentication_error"),
        (403, InferenceAuthenticationError, "authentication_error"),
        (429, InferenceRateLimited, "rate_limited"),
        (408, InferenceTimeout, "provider_timeout"),
        (500, InferenceUnavailable, "provider_error"),
        (503, InferenceUnavailable, "provider_error"),
    ],
)
async def test_provider_http_errors_are_classified(
    monkeypatch, status_code, exception_type, category
):
    mock_provider(
        monkeypatch,
        lambda _request: httpx.Response(status_code, json={"message": "provider error"}),
    )

    with pytest.raises(exception_type) as error:
        await RoboflowDetector(hosted_settings()).detect(
            image_bytes=b"test-image-bytes",
            perspective="front",
        )

    assert error.value.category == category
    assert error.value.status_code == status_code
    assert "provider error" not in str(error.value)
    assert "provider error" not in error.value.provider_message
