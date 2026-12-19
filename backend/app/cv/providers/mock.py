from app.cv.interface import Detection


class MockDetector:
    """Local deterministic detector substitute; its outputs are never compliance proof."""

    async def detect(self, *, image_bytes: bytes, perspective: str) -> list[Detection]:
        if not image_bytes:
            raise ValueError("Detector input must contain image bytes.")
        if perspective not in {"front", "side"}:
            raise ValueError("Perspective must be front or side.")
        label = "Helmet" if perspective == "front" else "No Helmet"
        return [
            Detection(
                class_name=label,
                confidence=0.91,
                x=0.25,
                y=0.2,
                width=0.5,
                height=0.6,
            )
        ]
