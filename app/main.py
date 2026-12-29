from fastapi import FastAPI

from app.batch import validate_batch
from app.logging_config import configure_logging
from app.middleware import request_logging_middleware
from app.schemas import (
    ValidationRequest,
    ValidationResponse,
)


configure_logging()


app = FastAPI(
    title="Image URL Validation Service",
    description=(
        "A backend service for detecting broken, "
        "oversized, and duplicate image URLs."
    ),
    version="1.0.0",
)


app.middleware("http")(request_logging_middleware)


@app.get("/")
async def root():
    return {
        "service": "Image URL Validation Service",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.post(
    "/api/v1/validate",
    response_model=ValidationResponse,
)
async def validate_images(
    request: ValidationRequest,
):
    return await validate_batch(request.urls)
