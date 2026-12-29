import httpx
import pytest

from app.main import app


@pytest.fixture
async def client():
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client


async def test_root_endpoint(client):
    response = await client.get("/")

    assert response.status_code == 200
    assert response.json()["version"] == "1.0.0"


async def test_health_endpoint(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


async def test_empty_batch_endpoint(client):
    response = await client.post(
        "/api/v1/validate",
        json={"urls": []},
    )

    assert response.status_code == 200
    assert response.json()["summary"]["total"] == 0
    assert response.json()["results"] == []


async def test_missing_urls_field(client):
    response = await client.post(
        "/api/v1/validate",
        json={},
    )

    assert response.status_code == 422


async def test_invalid_input_type(client):
    response = await client.post(
        "/api/v1/validate",
        json={"urls": "not-a-list"},
    )

    assert response.status_code == 422


async def test_batch_limit(client):
    response = await client.post(
        "/api/v1/validate",
        json={"urls": ["invalid"] * 10_001},
    )

    assert response.status_code == 422


async def test_invalid_and_duplicate_urls(client):
    response = await client.post(
        "/api/v1/validate",
        json={
            "urls": [
                "not-a-url",
                "http://127.0.0.1/image.png",
                "http://127.0.0.1/image.png",
            ]
        },
    )

    assert response.status_code == 200

    summary = response.json()["summary"]

    assert summary["total"] == 3
    assert summary["invalid"] == 2
    assert summary["duplicate"] == 1


async def test_request_id_header(client):
    first = await client.get("/health")
    second = await client.get("/health")

    first_id = first.headers["X-Request-ID"]
    second_id = second.headers["X-Request-ID"]

    assert len(first_id) == 32
    assert len(second_id) == 32
    assert first_id != second_id

    int(first_id, 16)
    int(second_id, 16)


async def test_openapi_schema(client):
    response = await client.get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/validate" in response.json()["paths"]
