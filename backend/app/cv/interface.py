from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Detection:
    class_name: str
    confidence: float
    x: float
    y: float
    width: float
    height: float


class Detector(Protocol):
    async def detect(self, *, image_bytes: bytes, perspective: str) -> list[Detection]:
        """Return normalized object detections for one image."""
