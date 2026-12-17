import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_swagger_docs_and_openapi_available() -> None:
    """Memastikan Swagger /docs dan /openapi.json terbuka dengan status 200."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        docs_res = await client.get("/docs")
        openapi_res = await client.get("/openapi.json")

    assert docs_res.status_code == 200
    assert "SwaggerUIBundle" in docs_res.text
    assert openapi_res.status_code == 200
    assert openapi_res.json()["info"]["title"] == "SiagaDAS Core API"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",  # FE SiagaDAS
        "http://localhost:5174",  # Web Simulator Sensor
        "http://localhost:5175",  # Web Sirene Virtual
    ],
)
async def test_cors_allows_configured_origins(origin: str) -> None:
    """Memastikan CORS mengizinkan origin FE SiagaDAS, Web Sensor, dan Web Sirene."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.options(
            "/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )

    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == origin


@pytest.mark.asyncio
async def test_cors_blocks_unknown_origin() -> None:
    """Memastikan origin tidak dikenal tidak mendapat header allow-origin."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.options(
            "/health",
            headers={
                "Origin": "http://unknown-origin.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert res.headers.get("access-control-allow-origin") is None


@pytest.mark.asyncio
async def test_standard_error_format_on_not_found() -> None:
    """Memastikan respons error REST mengikuti format standar kontrak integrasi."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/tidak-ada")

    assert res.status_code == 404
    body = res.json()
    assert "error" in body
    assert body["error"]["code"] == "NOT_FOUND"
    assert "message" in body["error"]
    assert "details" in body["error"]
    assert "timestamp" in body["error"]


@pytest.mark.asyncio
async def test_health_endpoint_with_database() -> None:
    """Memastikan endpoint /health terhubung ke PostgreSQL dengan status 200."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
