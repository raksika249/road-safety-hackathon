import httpx
import pytest

from app.main import app


@pytest.mark.asyncio
async def test_versioned_health_endpoint_returns_request_id() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"]


@pytest.mark.asyncio
async def test_public_configuration_reports_mock_mode_without_secrets() -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/configuration")

    assert response.status_code == 200
    assert response.json() == {
        "inference_mode": "mock",
        "disclosure_version": "helmetcheck-v1",
    }
