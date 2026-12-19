from dataclasses import dataclass

import cv2
import numpy as np

from app.settings import Settings

MAX_IMAGE_PIXELS = 20_000_000
MIN_IMAGE_DIMENSION = 160
MIN_LAPLACIAN_VARIANCE = 2.0
MIN_MEAN_LUMINANCE = 8.0
MAX_MEAN_LUMINANCE = 248.0


class ImageValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ValidatedImage:
    content: bytes
    media_type: str
    width: int
    height: int


async def read_upload(upload, *, max_bytes: int) -> bytes:
    content = await upload.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise ImageValidationError(
            "image_too_large",
            f"Each image must be no larger than {max_bytes} bytes. Choose a smaller image.",
        )
    if not content:
        raise ImageValidationError("empty_image", "Choose a non-empty image file.")
    return content


def validate_image(content: bytes, declared_media_type: str, settings: Settings) -> ValidatedImage:
    if not content or len(content) > settings.max_image_bytes:
        raise ImageValidationError(
            "image_too_large_or_empty",
            "Each image must be non-empty and no larger than the configured size limit.",
        )

    if declared_media_type not in {"image/jpeg", "image/png"}:
        raise ImageValidationError("unsupported_image_type", "Upload a JPEG or PNG image.")

    is_jpeg = content.startswith(b"\xff\xd8\xff")
    is_png = content.startswith(b"\x89PNG\r\n\x1a\n")
    actual_type = "image/jpeg" if is_jpeg else "image/png" if is_png else None
    if actual_type != declared_media_type:
        raise ImageValidationError(
            "image_type_mismatch",
            "The file content does not match its JPEG or PNG image type.",
        )

    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ImageValidationError(
            "image_decode_failed",
            "This image could not be opened. Choose a valid JPEG or PNG image.",
        )

    height, width = image.shape[:2]
    if width < MIN_IMAGE_DIMENSION or height < MIN_IMAGE_DIMENSION:
        raise ImageValidationError(
            "image_resolution_too_low",
            "Use a clearer image at least 160 pixels wide and 160 pixels tall.",
        )
    if width * height > MAX_IMAGE_PIXELS:
        raise ImageValidationError(
            "image_dimensions_too_large",
            "This image has too many pixels. Resize it and upload it again.",
        )

    grayscale = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if float(np.mean(grayscale)) < MIN_MEAN_LUMINANCE:
        raise ImageValidationError(
            "image_too_dark",
            "The image is too dark. Move to a brighter, evenly lit location.",
        )
    if float(np.mean(grayscale)) > MAX_MEAN_LUMINANCE:
        raise ImageValidationError(
            "image_too_bright",
            "The image is overexposed. Avoid direct glare and retake it.",
        )
    if float(cv2.Laplacian(grayscale, cv2.CV_64F).var()) < MIN_LAPLACIAN_VARIANCE:
        raise ImageValidationError(
            "image_too_blurry",
            "The image is too blurry. Hold the camera steady and retake it in focus.",
        )

    return ValidatedImage(content=content, media_type=actual_type, width=width, height=height)
