import time
from uuid import uuid4

from fastapi import Request

from app.logging_config import (
    get_logger,
    request_id_context,
)


logger = get_logger("api")


async def request_logging_middleware(
    request: Request,
    call_next,
):
    request_id = uuid4().hex
    token = request_id_context.set(request_id)
    started = time.perf_counter()

    try:
        logger.info(
            "request_started method=%s path=%s",
            request.method,
            request.url.path,
        )

        response = await call_next(request)

        elapsed_ms = (
            time.perf_counter() - started
        ) * 1000

        response.headers["X-Request-ID"] = request_id

        logger.info(
            "request_completed method=%s path=%s "
            "status=%d duration_ms=%.2f",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )

        return response

    except Exception as exc:
        logger.error(
            "request_failed method=%s path=%s error_type=%s",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        raise

    finally:
        request_id_context.reset(token)
