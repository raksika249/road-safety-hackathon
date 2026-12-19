import base64
import socket
import ssl
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.cv.interface import Detection
from app.settings import Settings

ROBOFLOW_SERVERLESS_BASE_URL = "https://serverless.roboflow.com"


class InferenceError(RuntimeError):
    """Base class for safe, classified inference failures."""

    def __init__(
        self,
        message: str,
        *,
        category: str = "inference_error",
        status_code: int | None = None,
        provider_message: str | None = None,
    ) -> None:
        self.category = category
        self.status_code = status_code
        self.provider_message = provider_message or message
        super().__init__(message)


class InferenceRateLimited(InferenceError):
    pass


class InferenceAuthenticationError(InferenceError):
    pass


class InferenceUnavailable(InferenceError):
    pass


class InferenceTimeout(InferenceUnavailable):
    pass


class InvalidInferenceResponse(InferenceError):
    pass


class _ProviderDetection(BaseModel):
    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)

    class_name: str = Field(alias="class", min_length=1)
    confidence: float = Field(ge=0, le=1)
    x: float
    y: float
    width: float = Field(gt=0)
    height: float = Field(gt=0)


class _ProviderResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    predictions: list[_ProviderDetection]


def _caused_by(exc: BaseException, error_type: type[BaseException]) -> bool:
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, error_type):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


class RoboflowDetector:
    def __init__(self, settings: Settings) -> None:
        if not settings.roboflow_inference_enabled or settings.roboflow_api_key is None:
            raise RuntimeError("Hosted Roboflow inference is not enabled.")
        self._settings = settings

    async def detect(self, *, image_bytes: bytes, perspective: str) -> list[Detection]:
        if not image_bytes or perspective not in {"front", "side"}:
            raise ValueError("Detector requires non-empty bytes and a front or side perspective.")
        model_project = quote(self._settings.roboflow_model_project, safe="")
        request_url = (
            f"{ROBOFLOW_SERVERLESS_BASE_URL}/{model_project}/"
            f"{self._settings.roboflow_model_version}"
        )
        headers = {
            "Authorization": f"Bearer {self._settings.roboflow_api_key.get_secret_value()}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        encoded_image = base64.b64encode(image_bytes)
        try:
            async with httpx.AsyncClient(
                timeout=self._settings.inference_timeout_seconds,
                verify=ssl.create_default_context(),
            ) as client:
                response = await client.post(
                    request_url,
                    content=encoded_image,
                    headers=headers,
                )
        except httpx.ProxyError as exc:
            if _caused_by(exc, ssl.SSLError):
                raise InferenceUnavailable(
                    "TLS certificate verification failed for hosted inference.",
                    category="tls_error",
                ) from None
            raise InferenceUnavailable(
                "The configured proxy could not connect to hosted inference.",
                category="proxy_error",
            ) from None
        except httpx.ConnectTimeout:
            raise InferenceTimeout(
                "The connection to hosted inference timed out.",
                category="connect_timeout",
            ) from None
        except httpx.ReadTimeout:
            raise InferenceTimeout(
                "Hosted inference did not respond before the timeout.",
                category="read_timeout",
            ) from None
        except httpx.TimeoutException:
            raise InferenceTimeout(
                "Hosted inference timed out.",
                category="timeout",
            ) from None
        except httpx.RemoteProtocolError:
            raise InferenceUnavailable(
                "The hosted inference provider returned an invalid network response.",
                category="remote_protocol_error",
            ) from None
        except httpx.ConnectError as exc:
            if _caused_by(exc, ssl.SSLError):
                raise InferenceUnavailable(
                    "TLS certificate verification failed for hosted inference.",
                    category="tls_error",
                ) from None
            if _caused_by(exc, socket.gaierror):
                raise InferenceUnavailable(
                    "The hosted inference provider could not be resolved.",
                    category="dns_error",
                ) from None
            raise InferenceUnavailable(
                "A connection to hosted inference could not be established.",
                category="connect_error",
            ) from None
        except httpx.RequestError:
            raise InferenceUnavailable(
                "Hosted inference is temporarily unavailable.",
                category="network_error",
            ) from None

        if response.status_code == 429:
            raise InferenceRateLimited(
                "Hosted inference is rate-limited.",
                category="rate_limited",
                status_code=response.status_code,
                provider_message=(
                    f"Roboflow returned HTTP {response.status_code}; response body omitted."
                ),
            )
        if response.status_code == 408:
            raise InferenceTimeout(
                "Hosted inference timed out.",
                category="provider_timeout",
                status_code=response.status_code,
                provider_message=(
                    f"Roboflow returned HTTP {response.status_code}; response body omitted."
                ),
            )
        if response.status_code in {401, 403}:
            raise InferenceAuthenticationError(
                "Hosted inference authentication failed. Verify the backend "
                "provider key configuration.",
                category="authentication_error",
                status_code=response.status_code,
                provider_message=(
                    f"Roboflow returned HTTP {response.status_code}; response body omitted."
                ),
            )
        if response.status_code >= 500:
            raise InferenceUnavailable(
                "Hosted inference is temporarily unavailable.",
                category="provider_error",
                status_code=response.status_code,
                provider_message=(
                    f"Roboflow returned HTTP {response.status_code}; response body omitted."
                ),
            )
        if response.is_error:
            raise InvalidInferenceResponse(
                "Hosted inference rejected the request.",
                category="provider_rejected",
                status_code=response.status_code,
                provider_message=(
                    f"Roboflow returned HTTP {response.status_code}; response body omitted."
                ),
            )

        try:
            result = _ProviderResponse.model_validate(response.json())
        except (ValueError, ValidationError):
            raise InvalidInferenceResponse(
                "Hosted inference returned an invalid response.",
                category="invalid_response",
                status_code=response.status_code,
                provider_message="Roboflow response format was invalid; response body omitted.",
            ) from None

        return [
            Detection(
                class_name=item.class_name,
                confidence=item.confidence,
                x=item.x,
                y=item.y,
                width=item.width,
                height=item.height,
            )
            for item in result.predictions
        ]
