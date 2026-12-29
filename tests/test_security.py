import pytest

from app.security import UnsafeURL, resolve_public_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/image.png",
        "http://10.0.0.1/image.png",
        "http://192.168.1.1/image.png",
        "http://172.16.0.1/image.png",
        "http://169.254.169.254/image.png",
        "http://0.0.0.0/image.png",
        "http://[::1]/image.png",
        "http://[fc00::1]/image.png",
        "http://[fe80::1]/image.png",
    ],
)
async def test_private_destinations_blocked(url):
    with pytest.raises(UnsafeURL):
        await resolve_public_url(url)


async def test_nonstandard_port_blocked():
    with pytest.raises(UnsafeURL):
        await resolve_public_url(
            "http://example.com:8080/image.png"
        )


async def test_public_ip_pinning():
    target, headers, extensions = (
        await resolve_public_url(
            "https://8.8.8.8/image.png"
        )
    )

    assert target.host == "8.8.8.8"
    assert headers["Host"] == "8.8.8.8"
    assert extensions["sni_hostname"] == "8.8.8.8"


async def test_dns_resolution_failure(monkeypatch):
    import asyncio
    import socket

    async def fake_resolver(*args, **kwargs):
        raise socket.gaierror("Simulated DNS failure")

    monkeypatch.setattr(
        asyncio.get_running_loop(),
        "getaddrinfo",
        fake_resolver,
    )

    with pytest.raises(
        UnsafeURL,
        match="Hostname could not be resolved",
    ):
        await resolve_public_url(
            "https://example.com/image.png"
        )


async def test_empty_dns_response(monkeypatch):
    import asyncio

    async def fake_resolver(*args, **kwargs):
        return []

    monkeypatch.setattr(
        asyncio.get_running_loop(),
        "getaddrinfo",
        fake_resolver,
    )

    with pytest.raises(
        UnsafeURL,
        match="No IP addresses found",
    ):
        await resolve_public_url(
            "https://example.com/image.png"
        )


async def test_mixed_public_private_dns(monkeypatch):
    import asyncio
    import socket

    async def fake_resolver(*args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("8.8.8.8", 443),
            ),
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("127.0.0.1", 443),
            ),
        ]

    monkeypatch.setattr(
        asyncio.get_running_loop(),
        "getaddrinfo",
        fake_resolver,
    )

    with pytest.raises(UnsafeURL):
        await resolve_public_url(
            "https://example.com/image.png"
        )


async def test_hostname_preserved_during_pinning(monkeypatch):
    import asyncio
    import socket

    async def fake_resolver(*args, **kwargs):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("8.8.8.8", 443),
            ),
        ]

    monkeypatch.setattr(
        asyncio.get_running_loop(),
        "getaddrinfo",
        fake_resolver,
    )

    target, headers, extensions = (
        await resolve_public_url(
            "https://example.com/image.png"
        )
    )

    assert target.host == "8.8.8.8"
    assert target.path == "/image.png"
    assert headers["Host"] == "example.com"
    assert extensions["sni_hostname"] == "example.com"
