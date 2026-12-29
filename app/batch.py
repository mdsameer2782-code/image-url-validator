import asyncio
import time

import httpx

from app.config import (
    MAX_CONCURRENT_REQUESTS,
    REQUEST_TIMEOUT_SECONDS,
)
from app.schemas import (
    ImageResult,
    ValidationResponse,
    ValidationStatus,
    ValidationSummary,
)
from app.validator import inspect_image
from app.logging_config import get_logger

logger = get_logger("batch")


# Shared limit across requests in this application process.
network_limit = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)


async def validate_batch(
    urls: list[str],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    enforce_network_safety: bool = True,
) -> ValidationResponse:
    """Validate URLs while preserving their original order."""

    started = time.perf_counter()
    logger.info("batch_started total=%d", len(urls))

    results: list[ImageResult | None] = [None] * len(urls)
    seen: set[str] = set()
    queue: asyncio.Queue = asyncio.Queue()

    for index, url in enumerate(urls):
        if url in seen:
            results[index] = ImageResult(
                url=url,
                status=ValidationStatus.DUPLICATE,
                reason="URL already appeared in this batch.",
            )
        else:
            seen.add(url)
            queue.put_nowait((index, url))

    logger.info(
        "batch_prepared unique=%d duplicates=%d",
        len(seen),
        len(urls) - len(seen),
    )

    limits = httpx.Limits(
        max_connections=MAX_CONCURRENT_REQUESTS,
        max_keepalive_connections=0,
    )

    async with httpx.AsyncClient(
        timeout=REQUEST_TIMEOUT_SECONDS,
        limits=limits,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    ) as client:

        async def worker():
            while True:
                try:
                    index, url = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return

                try:
                    async with network_limit:
                        results[index] = await inspect_image(
                            url,
                            client,
                            enforce_network_safety=enforce_network_safety,
                        )
                finally:
                    queue.task_done()

        worker_count = min(
            MAX_CONCURRENT_REQUESTS,
            queue.qsize(),
        )

        async with asyncio.TaskGroup() as group:
            for _ in range(worker_count):
                group.create_task(worker())

    completed = [
        result for result in results
        if result is not None
    ]

    if len(completed) != len(urls):
        raise RuntimeError("Incomplete batch results.")

    counts = {
        status.value: 0
        for status in ValidationStatus
    }

    for result in completed:
        counts[result.status.value] += 1

    elapsed_ms = (time.perf_counter() - started) * 1000

    logger.info(
        "batch_completed total=%d valid=%d broken=%d "
        "oversized=%d duplicate=%d timeout=%d invalid=%d "
        "duration_ms=%.2f",
        len(urls),
        counts["valid"],
        counts["broken"],
        counts["oversized"],
        counts["duplicate"],
        counts["timeout"],
        counts["invalid"],
        elapsed_ms,
    )

    return ValidationResponse(
        summary=ValidationSummary(
            total=len(urls),
            **counts,
        ),
        results=completed,
    )
