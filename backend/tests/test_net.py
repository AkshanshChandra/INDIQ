"""SSRF protections for user-supplied URLs."""

import socket

import httpx
import pytest
import respx

from app.core.net import UnsafeURLError, safe_fetch, validate_public_url


def resolver(mapping):
    def _resolve(host, port, proto=0):
        ip = mapping[host]
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(fam, socket.SOCK_STREAM, 6, "", (ip, port))]
    return _resolve


PUBLIC = resolver({"data.example.org": "93.184.216.34", "evil.example": "127.0.0.1", "meta.example": "169.254.169.254",
                   "lan.example": "10.1.2.3", "v6.example": "::1", "mapped.example": "::ffff:192.168.0.1"})


@pytest.mark.parametrize("url", [
    "http://data.example.org/x.csv", "ftp://data.example.org/x", "https://user:pw@data.example.org/x", "https://data.example.org:8443/x",
    "https://evil.example/x", "https://meta.example/latest", "https://lan.example/x", "https://v6.example/x", "https://mapped.example/x",
])
def test_blocks_unsafe_urls(url):
    with pytest.raises(UnsafeURLError):
        validate_public_url(url, resolver=PUBLIC)


def test_allows_public_https():
    assert validate_public_url("https://data.example.org/file.csv", resolver=PUBLIC)


@respx.mock
def test_redirect_to_internal_host_is_blocked():
    respx.get("https://data.example.org/file.csv").mock(return_value=httpx.Response(302, headers={"location": "https://evil.example/admin"}))
    with pytest.raises(UnsafeURLError):
        safe_fetch("https://data.example.org/file.csv", max_bytes=1000, resolver=PUBLIC)


@respx.mock
def test_size_cap():
    respx.get("https://data.example.org/big.csv").mock(return_value=httpx.Response(200, content=b"x" * 5000))
    with pytest.raises(UnsafeURLError):
        safe_fetch("https://data.example.org/big.csv", max_bytes=1000, resolver=PUBLIC)
    respx.get("https://data.example.org/ok.csv").mock(return_value=httpx.Response(200, content=b"a,b\n1,2"))
    assert safe_fetch("https://data.example.org/ok.csv", max_bytes=1000, resolver=PUBLIC) == b"a,b\n1,2"
