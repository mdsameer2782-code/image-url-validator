import asyncio
from urllib.parse import urlsplit

import httpx

from app.config import (
    MAX_IMAGE_SIZE_BYTES,
    MAX_URL_LENGTH,
    REQUEST_TIMEOUT_SECONDS,
)
from app.schemas import ImageResult, ValidationStatus
from app.security import UnsafeURL, resolve_public_url


def validate_url_format(url: str) -> str | None:
    """Return an error message if the URL is invalid."""

    if not url or not url.strip():
        return "URL cannot be empty."

    if len(url) > MAX_URL_LENGTH:
        return "URL exceeds the maximum allowed length."

    if any(char.isspace() for char in url):
        return "URL must not contain whitespace."

    if any(ord(char) < 32 or ord(char) == 127 for char in url):
        return "URL must not contain control characters."

    if chr(92) in url:
        return "URL must not contain backslashes."

    try:
        parsed = urlsplit(url)

        if parsed.scheme not in ("http", "https"):
            return "Only HTTP and HTTPS URLs are supported."

        if not parsed.hostname:
            return "URL must contain a valid hostname."

        if parsed.username or parsed.password:
            return "URLs containing credentials are not allowed."

        # Accessing port also validates its format and range.
        _ = parsed.port

    except ValueError:
        return "Malformed URL."

    return None


async def inspect_image(
    url: str,
    client: httpx.AsyncClient,
    *,
    enforce_network_safety: bool = True,
) -> ImageResult:
    """Inspect an image response without downloading unlimited data."""

    error = validate_url_format(url)

    if error:
        return ImageResult(
            url=url,
            status=ValidationStatus.INVALID,
            reason=error,
        )

    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            target = url
            headers = {"Accept-Encoding": "identity"}
            extensions = {}

            if enforce_network_safety:
                target, headers, extensions = (
                    await resolve_public_url(url)
                )

            async with client.stream(
                "GET",
                target,
                follow_redirects=False,
                headers=headers,
                extensions=extensions,
            ) as response:

                status_code = response.status_code

                if not 200 <= status_code < 300:
                    return ImageResult(
                        url=url,
                        status=ValidationStatus.BROKEN,
                        reason=f"HTTP status {status_code}.",
                        status_code=status_code,
                    )

                content_type = (
                    response.headers.get("content-type", "")
                    .split(";")[0]
                    .strip()
                    .lower()
                )

                if not content_type.startswith("image/"):
                    return ImageResult(
                        url=url,
                        status=ValidationStatus.BROKEN,
                        reason="Response is not an image.",
                        status_code=status_code,
                        content_type=content_type,
                    )

                encoding = response.headers.get(
                    "content-encoding", "identity"
                ).lower().strip()

                if encoding not in ("", "identity"):
                    return ImageResult(
                        url=url,
                        status=ValidationStatus.BROKEN,
                        reason="Unsupported content encoding.",
                        status_code=status_code,
                    )

                content_length = response.headers.get(
                    "content-length"
                )

                if content_length:
                    try:
                        declared_size = int(content_length)
                    except ValueError:
                        declared_size = None

                    if (
                        declared_size is not None
                        and declared_size > MAX_IMAGE_SIZE_BYTES
                    ):
                        return ImageResult(
                            url=url,
                            status=ValidationStatus.OVERSIZED,
                            reason="Image exceeds the size limit.",
                            status_code=status_code,
                            content_type=content_type,
                            size_bytes=declared_size,
                        )

                size_bytes = 0

                async for chunk in response.aiter_bytes(
                    chunk_size=64 * 1024
                ):
                    size_bytes += len(chunk)

                    if size_bytes > MAX_IMAGE_SIZE_BYTES:
                        return ImageResult(
                            url=url,
                            status=ValidationStatus.OVERSIZED,
                            reason="Image exceeds the size limit.",
                            status_code=status_code,
                            content_type=content_type,
                            size_bytes=size_bytes,
                        )

                if size_bytes == 0:
                    return ImageResult(
                        url=url,
                        status=ValidationStatus.BROKEN,
                        reason="Image response is empty.",
                        status_code=status_code,
                        content_type=content_type,
                        size_bytes=0,
                    )

                return ImageResult(
                    url=url,
                    status=ValidationStatus.VALID,
                    status_code=status_code,
                    content_type=content_type,
                    size_bytes=size_bytes,
                )

    except (TimeoutError, httpx.TimeoutException):
        return ImageResult(
            url=url,
            status=ValidationStatus.TIMEOUT,
            reason="Image server did not respond within the timeout.",
        )

    except UnsafeURL as exc:
        return ImageResult(
            url=url,
            status=ValidationStatus.INVALID,
            reason=str(exc),
        )

    except httpx.InvalidURL:
        return ImageResult(
            url=url,
            status=ValidationStatus.INVALID,
            reason="Invalid URL.",
        )

    except httpx.RequestError:
        return ImageResult(
            url=url,
            status=ValidationStatus.BROKEN,
            reason="Unable to retrieve the image.",
        )