import cv2
import numpy as np
import pytest

from app.services.image_validation import ImageValidationError, validate_image
from app.settings import Settings


def jpeg_fixture(*, width: int = 640, height: int = 480, uniform: bool = False) -> bytes:
    if uniform:
        image = np.full((height, width, 3), 128, dtype=np.uint8)
    else:
        image = np.zeros((height, width, 3), dtype=np.uint8)
        image[:, :, 0] = np.arange(width, dtype=np.uint8)
        image[:, :, 1] = np.arange(height, dtype=np.uint8)[:, None]
        cv2.putText(image, "helmet", (10, 100), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    success, encoded = cv2.imencode(".jpg", image)
    assert success
    return encoded.tobytes()


def test_accepts_valid_jpeg_with_decoded_dimensions() -> None:
    result = validate_image(jpeg_fixture(), "image/jpeg", Settings(_env_file=None))

    assert result.media_type == "image/jpeg"
    assert (result.width, result.height) == (640, 480)


@pytest.mark.parametrize(
    ("content", "media_type", "code"),
    [
        (b"not an image", "image/jpeg", "image_type_mismatch"),
        (jpeg_fixture(), "image/gif", "unsupported_image_type"),
        (jpeg_fixture(width=120, height=120), "image/jpeg", "image_resolution_too_low"),
        (jpeg_fixture(uniform=True), "image/jpeg", "image_too_blurry"),
    ],
    ids=["bad-signature", "unsupported-type", "low-resolution", "blurred"],
)
def test_rejects_mismatched_or_unusable_images(content, media_type, code) -> None:
    with pytest.raises(ImageValidationError) as error:
        validate_image(content, media_type, Settings(_env_file=None))

    assert error.value.code == code


def test_rejects_files_over_configured_size_limit() -> None:
    with pytest.raises(ImageValidationError) as error:
        validate_image(
            jpeg_fixture(),
            "image/jpeg",
            Settings(_env_file=None, max_image_bytes=16),
        )

    assert error.value.code == "image_too_large_or_empty"
