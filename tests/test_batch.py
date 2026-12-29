import asyncio

import httpx

from app.batch import validate_batch
from app.config import MAX_CONCURRENT_REQUESTS


def image_response(request):
    return httpx.Response(
        200,
        headers={"content-type": "image/png"},
        content=b"image-data",
    )


async def test_empty_batch():
    result = await validate_batch(
        [],
        transport=httpx.MockTransport(image_response),
        enforce_network_safety=False,
    )

    assert result.summary.total == 0
    assert result.results == []


async def test_duplicates_fetched_once():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        return image_response(request)

    urls = [
        "https://example.com/a.png",
        "https://example.com/b.png",
        "https://example.com/a.png",
    ]

    result = await validate_batch(
        urls,
        transport=httpx.MockTransport(handler),
        enforce_network_safety=False,
    )

    assert result.summary.total == 3
    assert result.summary.valid == 2
    assert result.summary.duplicate == 1
    assert len(calls) == 2
    assert result.results[2].status.value == "duplicate"
    assert [item.url for item in result.results] == urls


async def test_mixed_batch():
    def handler(request):
        if request.url.path == "/missing.png":
            return httpx.Response(404)

        return image_response(request)

    urls = [
        "https://example.com/valid.png",
        "https://example.com/missing.png",
        "not-a-url",
        "https://example.com/valid.png",
    ]

    result = await validate_batch(
        urls,
        transport=httpx.MockTransport(handler),
        enforce_network_safety=False,
    )

    assert result.summary.total == 4
    assert result.summary.valid == 1
    assert result.summary.broken == 1
    assert result.summary.invalid == 1
    assert result.summary.duplicate == 1


async def test_10000_unique_urls():
    urls = [
        f"https://example.com/image-{i}.png"
        for i in range(10_000)
    ]

    result = await validate_batch(
        urls,
        transport=httpx.MockTransport(image_response),
        enforce_network_safety=False,
    )

    assert result.summary.total == 10_000
    assert result.summary.valid == 10_000
    assert len(result.results) == 10_000
    assert [item.url for item in result.results] == urls


async def test_concurrency_limit():
    active = 0
    peak = 0

    async def handler(request):
        nonlocal active, peak

        active += 1
        peak = max(peak, active)

        try:
            await asyncio.sleep(0.005)
            return image_response(request)
        finally:
            active -= 1

    transport = httpx.MockTransport(handler)

    async def run_batch(prefix):
        urls = [
            f"https://example.com/{prefix}-{i}.png"
            for i in range(100)
        ]

        return await validate_batch(
            urls,
            transport=transport,
            enforce_network_safety=False,
        )

    first, second = await asyncio.gather(
        run_batch("first"),
        run_batch("second"),
    )

    assert first.summary.valid == 100
    assert second.summary.valid == 100
    assert 1 < peak <= MAX_CONCURRENT_REQUESTS
