import asyncio
import ipaddress
import socket

import httpx

from app.config import REQUEST_TIMEOUT_SECONDS


class UnsafeURL(ValueError):
    """Raised when a URL targets a prohibited destination."""


async def resolve_public_url(
    url: str,
) -> tuple[httpx.URL, dict, dict]:
    """Resolve a hostname and pin the request to a public IP."""

    target = httpx.URL(url)
    hostname = target.host

    if not hostname:
        raise UnsafeURL("Missing hostname.")

    if target.port not in (None, 80, 443):
        raise UnsafeURL("Only standard HTTP/HTTPS ports are allowed.")

    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            records = await asyncio.get_running_loop().getaddrinfo(
                hostname,
                target.port or (443 if target.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
    except socket.gaierror as exc:
        raise UnsafeURL("Hostname could not be resolved.") from exc

    addresses = list(dict.fromkeys(
        record[4][0] for record in records
    ))

    if not addresses:
        raise UnsafeURL("No IP addresses found.")

    for address in addresses:
        ip = ipaddress.ip_address(address)

        if (
            not ip.is_global
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_unspecified
        ):
            raise UnsafeURL(
                "Private or prohibited network destination."
            )

    pinned_url = target.copy_with(host=addresses[0])

    headers = {
        "Host": target.netloc.decode("ascii"),
        "Accept-Encoding": "identity",
        "Connection": "close",
    }

    extensions = {"sni_hostname": hostname}

    return pinned_url, headers, extensions
