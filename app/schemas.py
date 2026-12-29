from enum import Enum

from pydantic import BaseModel, Field

from app.config import MAX_URLS


class ValidationStatus(str, Enum):
    VALID = "valid"
    BROKEN = "broken"
    OVERSIZED = "oversized"
    DUPLICATE = "duplicate"
    TIMEOUT = "timeout"
    INVALID = "invalid"


class ValidationRequest(BaseModel):
    urls: list[str] = Field(
        ...,
        max_length=MAX_URLS,
        description="List of image URLs to validate",
    )


class ImageResult(BaseModel):
    url: str
    status: ValidationStatus
    reason: str | None = None
    status_code: int | None = None
    content_type: str | None = None
    size_bytes: int | None = None


class ValidationSummary(BaseModel):
    total: int = 0
    valid: int = 0
    broken: int = 0
    oversized: int = 0
    duplicate: int = 0
    timeout: int = 0
    invalid: int = 0


class ValidationResponse(BaseModel):
    summary: ValidationSummary
    results: list[ImageResult]