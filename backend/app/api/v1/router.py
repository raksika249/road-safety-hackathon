from fastapi import APIRouter

from app.api.v1.assessments import router as assessment_router

router = APIRouter()
router.include_router(assessment_router)


@router.get("/health", tags=["service"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}
