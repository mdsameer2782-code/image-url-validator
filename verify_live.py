import asyncio
import json

from app.batch import validate_batch
from app.logging_config import configure_logging


async def main():
    configure_logging()

    urls = [
        "https://httpbin.org/image/png",
        "https://httpbin.org/image/jpeg",
        "https://httpbin.org/status/404",
        "https://httpbin.org/html",
        "https://httpbin.org/image/png",
        "http://127.0.0.1/image.png",
        "not-a-url",
    ]

    response = await validate_batch(urls)

    print("\nLIVE NETWORK VERIFICATION")
    print("=" * 60)

    for result in response.results:
        print(
            f"{result.status.value.upper():12} | "
            f"{result.url}"
        )

        if result.reason:
            print(f"  Reason: {result.reason}")

        if result.size_bytes is not None:
            print(f"  Size: {result.size_bytes} bytes")

    print("\nSUMMARY")
    print(json.dumps(
        response.summary.model_dump(),
        indent=2,
    ))

    expected = [
        "valid",
        "valid",
        "broken",
        "broken",
        "duplicate",
        "invalid",
        "invalid",
    ]

    actual = [
        result.status.value
        for result in response.results
    ]

    if actual == expected:
        print("\nPASS: Live network verification.")
    else:
        print("\nFAIL: Unexpected live network results.")
        print("Expected:", expected)
        print("Actual:  ", actual)
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
