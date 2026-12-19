from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.db import assessment_repository
from app.db.assessment_repository import SupabaseAssessmentRepository
from app.settings import Settings


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model_provider", "expected_mode"),
    [("mock", "mock"), ("roboflow", "hosted")],
)
async def test_get_assessment_returns_persisted_inference_mode(
    monkeypatch,
    model_provider,
    expected_mode,
):
    settings = Settings(
        _env_file=None,
        supabase_url="https://supabase.example",
        supabase_anon_key=SecretStr("test-anon-key"),
    )
    assessment_id = uuid4()
    request_parameters = {}
    response_record = {
        "id": str(assessment_id),
        "created_at": "2026-12-19T10:00:00+00:00",
        "completed_at": "2026-12-19T10:00:01+00:00",
        "status": "completed",
        "overall_state": "Unable to Verify",
        "reason": "Evidence was insufficient.",
        "model_provider": model_provider,
        "external_inference_acknowledged_at": "2026-12-19T10:00:00+00:00",
        "external_inference_disclosure_version": "helmetcheck-v1",
        "assessment_checks": [
            {
                "check_type": "helmet",
                "state": "Unable to Verify",
                "reason_code": "helmet_detected"
                if model_provider == "roboflow"
                else "helmet_detection_unvalidated",
                "reason": "Legacy-safe object result.",
                "confidence_score": 0.91,
                "confidence_status": "not_validated",
            },
            {
                "check_type": "chin_strap",
                "state": "Unable to Verify",
                "reason_code": "chin_strap_not_validated",
                "reason": "Legacy check must be hidden.",
                "confidence_score": None,
                "confidence_status": "not_validated",
            },
        ],
        "assessment_images": [],
    }

    class MockAsyncClient:
        def __init__(self, *, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url, *, params, headers):
            request_parameters.update(params)
            return httpx.Response(
                200,
                json=[response_record],
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(assessment_repository.httpx, "AsyncClient", MockAsyncClient)

    result = await SupabaseAssessmentRepository(settings).get_assessment(
        user_id=uuid4(),
        assessment_id=assessment_id,
        access_token="test-user-token",
    )

    assert result is not None
    assert result["inference_mode"] == expected_mode
    assert "model_provider" in request_parameters["select"]
    assert len(result["checks"]) == 1
    assert result["checks"][0]["check_type"] == "helmet"
    assert result["detection_result"] == (
        "Helmet Detected" if model_provider == "roboflow" else "Unable to Verify"
    )
    assert result["view_results"] == []
    assert "chin strap" not in result["reason"].lower()
