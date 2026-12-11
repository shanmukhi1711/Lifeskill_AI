"""Health and OpenAPI contract tests."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "LIFESKILL AI"
    assert body["database_connected"] is True


@pytest.mark.asyncio
async def test_openapi_schema_available(client: AsyncClient) -> None:
    response = await client.get("/api/v1/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert "/api/v1/auth/register" in spec["paths"]
    assert "/api/v1/graph" in spec["paths"]
