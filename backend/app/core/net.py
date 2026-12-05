"""SSRF-safe fetching for URLs supplied by users (e.g. CSV import by URL).

Rules: https only, default port only, every resolved address must be public,
redirects are followed manually and each hop is re-validated, size is capped.
"""

import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx

from ingestion.http import USER_AGENT


class UnsafeURLError(ValueError):
    pass


def _is_public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not (addr.is_multicast or addr.is_reserved or addr.is_loopback or addr.is_link_local or addr.is_private)


def validate_public_url(url: str, resolver=socket.getaddrinfo) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise UnsafeURLError("Only https:// URLs are allowed")
    if not parsed.hostname:
        raise UnsafeURLError("URL has no host")
    if parsed.username or parsed.password:
        raise UnsafeURLError("Credentials in URLs are not allowed")
    if parsed.port not in (None, 443):
        raise UnsafeURLError("Non-standard ports are not allowed")
    try:
        infos = resolver(parsed.hostname, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise UnsafeURLError("Host could not be resolved") from exc
    addresses = {info[4][0] for info in infos}
    if not addresses or not all(_is_public(a) for a in addresses):
        raise UnsafeURLError("URL resolves to a non-public address")
    return url


def safe_fetch(url: str, *, max_bytes: int, max_redirects: int = 3, timeout: float = 30.0, resolver=socket.getaddrinfo) -> bytes:
    current = url
    with httpx.Client(timeout=timeout, follow_redirects=False, headers={"User-Agent": USER_AGENT}) as client:
        for _ in range(max_redirects + 1):
            validate_public_url(current, resolver)
            with client.stream("GET", current) as resp:
                if resp.is_redirect:
                    location = resp.headers.get("location")
                    if not location:
                        raise UnsafeURLError("Redirect without location")
                    current = urljoin(current, location)
                    continue
                resp.raise_for_status()
                buf = bytearray()
                for chunk in resp.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > max_bytes:
                        raise UnsafeURLError(f"File exceeds {max_bytes} bytes")
                return bytes(buf)
    raise UnsafeURLError("Too many redirects")
