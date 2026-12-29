# Image URL Validation Service

A lightweight asynchronous backend service that validates batches
of image URLs and identifies broken, oversized, duplicate,
invalid, and unresponsive addresses.

Built as an optional engineering assessment for the Inspo AI
Junior Backend Engineer position.

## Features

- Asynchronous image URL validation
- Broken URL and non-image response detection
- Oversized image detection using headers and streamed bytes
- Duplicate detection without repeated network requests
- Support for batches of up to 10,000 URLs
- Controlled concurrency across simultaneous batches
- Five-second per-URL validation timeout
- Network destination safety checks and DNS IP pinning
- Request IDs and readable operational logs
- Automated tests and GitHub Actions CI

## Technology Stack

- Python 3.11
- FastAPI
- HTTPX
- Pydantic
- asyncio
- pytest
- pytest-asyncio
- pytest-cov
- GitHub Actions

## Quick Start

Clone the repository and enter the project directory.

Create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

On Linux or macOS:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Start the server:

```bash
python -m uvicorn app.main:app
```

Interactive API documentation:

http://127.0.0.1:8000/docs

Health endpoint:

http://127.0.0.1:8000/health

## API

### POST /api/v1/validate

Example request:

```json
{
  "urls": [
    "https://httpbin.org/image/png",
    "https://httpbin.org/status/404",
    "https://httpbin.org/image/png"
  ]
}
```

Illustrative response summary:

```json
{
  "total": 3,
  "valid": 1,
  "broken": 1,
  "oversized": 0,
  "duplicate": 1,
  "timeout": 0,
  "invalid": 0
}
```

The complete response also includes an ordered results array
containing each URL, its validation status, reason, HTTP status,
content type, and observed or declared size when available.

External service availability can affect actual results.

## Validation Statuses

| Status | Meaning |
|---|---|
| valid | Successful, non-empty image response within the size limit |
| broken | Failed HTTP request, unsuccessful response, or non-image response |
| oversized | Declared or observed size exceeds the configured limit |
| duplicate | Exact URL already appeared in the current batch |
| timeout | Validation exceeded the configured timeout |
| invalid | Malformed URL or prohibited network destination |

## Edge Case Behaviour

| Scenario | Behaviour |
|---|---|
| Empty list | HTTP 200 with an empty results array and zero counts |
| 10,000 entries | Accepted and processed using bounded workers |
| More than 10,000 entries | HTTP 422 validation error |
| Unresponsive address | Timeout result without failing the entire batch |
| Duplicate address | First occurrence inspected; later occurrences marked duplicate |
| Missing urls field | HTTP 422 validation error |
| Oversized image | Download avoided or stopped when the limit is detected |
| Private network destination | Rejected before the outbound HTTP request |

## Configuration

Default values are defined in app/config.py.

| Setting | Default |
|---|---|
| Maximum batch size | 10,000 URLs |
| Maximum image size | 10 MiB |
| Per-URL validation timeout | 5 seconds |
| Concurrent validation limit | 20 per application process |
| Maximum URL length | 2,048 characters |

These are application design choices rather than requirements
specified by the assessment.

## Architecture

```text
Client
  |
FastAPI endpoint
  |
Request validation and logging middleware
  |
Batch processor
  |
Duplicate detection and bounded worker queue
  |
URL format validation
  |
DNS resolution and network destination checks
  |
Asynchronous HTTP streaming
  |
Ordered results and validation summary
```

## Project Structure

```text
image-url-validator/
  app/
    main.py
    config.py
    schemas.py
    validator.py
    batch.py
    security.py
    logging_config.py
    middleware.py
  tests/
    test_api.py
    test_batch.py
    test_security.py
    test_validator.py
  .github/workflows/tests.yml
  verify_live.py
  pytest.ini
  requirements.txt
  README.md
```

## Engineering Decisions

### Bounded concurrency instead of unrestricted parallel requests

The most important engineering decision was to avoid creating
10,000 simultaneous outbound requests.

A fixed worker pool and shared asynchronous semaphore limit
concurrent validation work while preserving the original
input order.

This trades some processing speed for predictable resource usage
and improved reliability.

### Streaming instead of full downloads

Content-Length is checked when available. Response bodies are
then streamed and counted to detect oversized responses even
when the server does not provide a size header.

This avoids intentionally buffering complete large image files.

### Exact duplicate detection

A set identifies repeated URL strings in linear average time.
Repeated addresses do not trigger additional network requests.

### Failure isolation

Expected HTTP failures and timeouts become individual results
rather than causing the entire batch to fail.

### Network safety

The service checks resolved IP addresses, blocks prohibited
network destinations, pins outbound requests to checked IPs,
preserves the original HTTP hostname and TLS hostname, disables
redirects, and avoids environment-configured proxies.

These controls reduce SSRF risk but are not a complete
production security guarantee.

## Operational Logging

Application logs include:

- Request identifiers
- Request method and path
- Batch size and duplicate count
- Validation outcome counts
- Processing duration
- HTTP response status
- Unexpected error types

Example from local verification:

```text
batch_started total=4
batch_prepared unique=3 duplicates=1
batch_completed total=4 valid=0 broken=0 oversized=0 duplicate=1 timeout=0 invalid=3 duration_ms=39.88
request_completed method=POST path=/api/v1/validate status=200 duration_ms=46.72
```

Actual application logs also include timestamps, logger names,
log levels, and request IDs.

Raw submitted URLs are not included in batch summary logs.

## Automated Testing

Run the complete test suite:

```bash
python -m pytest -v
```

Run tests with coverage:

```bash
python -m pytest --cov=app --cov-report=term-missing --cov-fail-under=90
```

### Verified Results

Local verification on Windows with Python 3.11:

| Metric | Result |
|---|---|
| Automated tests | 53 passed |
| Statement coverage | 96.27% |
| Coverage test execution time | 8.78 seconds |
| Mock batch size | 10,000 unique URLs |
| Mock batch processing time | 6.78 seconds |
| Observed peak concurrency | 20 |
| Live network verification | All 7 expected outcomes matched |

The 10,000-entry benchmark used mocked HTTP responses and
does not represent real-world download throughput.

### Live Network Verification

```bash
python verify_live.py
```

This optional script checks public PNG and JPEG responses,
HTTP 404 handling, non-image responses, duplicates, and
invalid destinations.

It depends on external service availability and is intentionally
separate from the deterministic automated test suite.

## Limitations

- Image MIME types and byte sizes are checked, but image
  contents are not fully decoded.
- Redirects are intentionally disabled.
- Duplicate detection uses exact URL strings rather than
  normalized URLs or image content hashes.
- Large real-world batches may require several minutes.
- The concurrency limit applies per application process.
- The service is intended as a local assessment implementation,
  not an unrestricted public production endpoint.

## What I Would Improve With Another Day

I would introduce a bounded background job system with progress
tracking and cancellation so that large real-world batches do
not require clients to maintain long-running HTTP connections.

## AI Assistance

ChatGPT assisted with implementation guidance, code generation,
test design, and documentation.

I executed the application locally, ran the verification scripts,
tested the API, and verified the automated test and coverage results.

## Author

Mohammad Sameer
