from functools import lru_cache
from pathlib import Path

from pydantic import AnyHttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPOSITORY_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    supabase_url: AnyHttpUrl | None = None
    supabase_anon_key: SecretStr | None = None
    supabase_service_role_key: SecretStr | None = None
    supabase_jwt_secret: SecretStr | None = None
    supabase_jwt_audience: str = "authenticated"
    cors_origins: str = "http://localhost:5173"
    roboflow_api_key: SecretStr | None = None
    roboflow_model_project: str = "motorcycle-helmet-q0wmd"
    roboflow_model_version: int = 1

    external_inference_disclosure_version: str = "helmetcheck-v1"
    roboflow_inference_enabled: bool = False
    assessment_rate_limit_count: int = 5
    assessment_rate_limit_window_seconds: int = 3600
    daily_assessment_quota: int = 20
    max_image_bytes: int = 10_000_000
    inference_timeout_seconds: float = 10

    @field_validator("external_inference_disclosure_version")
    @classmethod
    def validate_disclosure_version(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized or len(normalized) > 64:
            raise ValueError("Disclosure version must contain 1 to 64 characters.")
        return normalized

    @field_validator("supabase_jwt_audience")
    @classmethod
    def validate_jwt_audience(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Supabase JWT audience must not be empty.")
        return normalized

    @model_validator(mode="after")
    def require_provider_key_when_live_inference_enabled(self) -> "Settings":
        if self.roboflow_inference_enabled and (
            self.roboflow_api_key is None or not self.roboflow_api_key.get_secret_value().strip()
        ):
            raise ValueError(
                "A non-empty ROBOFLOW_API_KEY is required when hosted inference is enabled."
            )
        return self

    @field_validator(
        "assessment_rate_limit_count",
        "assessment_rate_limit_window_seconds",
        "daily_assessment_quota",
        "max_image_bytes",
    )
    @classmethod
    def validate_positive_limit(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Assessment limits must be positive integers.")
        return value

    @field_validator("inference_timeout_seconds")
    @classmethod
    def validate_inference_timeout(cls, value: float) -> float:
        if value <= 0 or value > 12:
            raise ValueError(
                "Inference timeout must be greater than 0 and no more than 12 seconds."
            )
        return value

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        if not origins or "*" in origins:
            raise ValueError("CORS origins must be a non-empty list of explicit origins.")
        for origin in origins:
            AnyHttpUrl(origin)
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_image_limit(self) -> "Settings":
        if self.max_image_bytes > 10_000_000:
            raise ValueError("Maximum image size cannot exceed 10,000,000 bytes.")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return self.cors_origins.split(",")

    @property
    def supabase_issuer(self) -> str:
        if self.supabase_url is None:
            raise ValueError("SUPABASE_URL must be configured for authentication.")
        return f"{str(self.supabase_url).rstrip('/')}/auth/v1"

    @property
    def supabase_jwks_url(self) -> str:
        return f"{self.supabase_issuer}/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
