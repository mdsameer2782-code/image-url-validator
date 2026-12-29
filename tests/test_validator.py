import asyncio

import httpx
import pytest

from app.config import MAX_IMAGE_SIZE_BYTES
from app.validator import inspect_image, validate_url_format


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not-a-url",
        "ftp://example.com/image.png",
        "https://",
        "https://user:password@example.com/image.png",
        "https://example.com/image name.png",
        "https://example.com:99999/image.png",
        "https://example.com/" + "a" * 2048,
    ],
)
def test_invalid_url_format(url):
    assert validate_url_format(url) is not None


def test_valid_url_format():
    assert validate_url_format(
        "https://example.com/image.png"
    ) is None


@pytest.mark.parametrize(
    "status_code,content_type,content,expected",
    [
        (200, "image/png", b"image-data", "valid"),
        (404, "text/html", b"missing", "broken"),
        (500, "text/html", b"error", "broken"),
        (200, "text/html", b"html", "broken"),
        (200, "image/png", b"", "broken"),
        (302, "text/html", b"", "broken"),
    ],
)
async def test_image_response(
    status_code,
    content_type,
    content,
    expected,
):
    def handler(request):
        return httpx.Response(
            status_code,
            headers={"content-type": content_type},
            content=content,
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/image.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == expected


async def test_oversized_content_length():
    def handler(request):
        return httpx.Response(
            200,
            headers={
                "content-type": "image/png",
                "content-length": str(
                    MAX_IMAGE_SIZE_BYTES + 1
                ),
            },
            content=b"",
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/large.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == "oversized"


class LargeImageStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        chunk = b"x" * (64 * 1024)

        for _ in range(
            MAX_IMAGE_SIZE_BYTES // len(chunk) + 1
        ):
            yield chunk


async def test_oversized_stream_without_content_length():
    def handler(request):
        return httpx.Response(
            200,
            headers={"content-type": "image/png"},
            stream=LargeImageStream(),
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/large.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == "oversized"
    assert result.size_bytes > MAX_IMAGE_SIZE_BYTES


async def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout(
            "Simulated timeout",
            request=request,
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/slow.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == "timeout"


async def test_total_timeout(monkeypatch):
    monkeypatch.setattr(
        "app.validator.REQUEST_TIMEOUT_SECONDS",
        0.05,
    )

    async def handler(request):
        await asyncio.sleep(1)
        return httpx.Response(200)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/slow.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == "timeout"


async def test_connection_failure():
    def handler(request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/image.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == "broken"


async def test_unsupported_content_encoding():
    def handler(request):
        return httpx.Response(
            200,
            headers={
                "content-type": "image/png",
                "content-encoding": "unsupported",
            },
            content=b"image-data",
        )

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = await inspect_image(
            "https://example.com/image.png",
            client,
            enforce_network_safety=False,
        )

    assert result.status.value == "broken"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/" + chr(0),
        "https://example.com/" + chr(127),
        "https://example.com/" + chr(92) + "image.png",
    ],
)
def test_ambiguous_url_rejected(url):
    assert validate_url_format(url) is not None
