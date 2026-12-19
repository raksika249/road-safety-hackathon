import pytest
from pydantic import ValidationError

from app.settings import Settings


def test_settings_accept_safe_local_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.roboflow_inference_enabled is False
    assert settings.max_image_bytes == 10_000_000
    assert settings.cors_origin_list == ["http://localhost:5173"]


def test_hosted_inference_is_disabled_without_an_explicit_provider_key() -> None:
    settings = Settings(_env_file=None)
    assert settings.roboflow_inference_enabled is False

    with pytest.raises(ValidationError):
        Settings(_env_file=None, roboflow_inference_enabled=True)

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            roboflow_inference_enabled=True,
            roboflow_api_key=" ",
        )


@pytest.mark.parametrize(
    "override",
    [
        {"assessment_rate_limit_count": 0},
        {"assessment_rate_limit_window_seconds": 0},
        {"daily_assessment_quota": 0},
        {"max_image_bytes": 10_000_001},
        {"inference_timeout_seconds": 12.1},
        {"external_inference_disclosure_version": "  "},
        {"cors_origins": "*"},
    ],
)
def test_settings_reject_invalid_limits_and_origins(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **override)
