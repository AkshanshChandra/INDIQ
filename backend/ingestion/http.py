"""HTTP fetching for ingestion: retries with backoff, per-host pacing, size caps.

Only adapter-defined (allow-listed) URLs go through `fetch_bytes`. User-supplied
URLs must go through `app.core.net.safe_fetch`, which adds SSRF protection.
"""

import hashlib
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app import __version__
from app.core.config import get_settings

USER_AGENT = f"INDIQ/{__version__} (+https://github.com/AkshanshChandra/civicpulse; open-data ingestion)"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    pass


@dataclass(frozen=True)
class Fetched:
    url: str
    content: bytes
    status_code: int
    content_type: str | None
    sha256: str


class HostPacer:
    """Enforces a minimum interval between requests to the same host."""

    def __init__(self, min_interval: float = 1.0) -> None:
        self.min_interval = min_interval
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, host: str) -> None:
        with self._lock:
            now = time.monotonic()
            delay = self._last.get(host, 0) + self.min_interval - now
            self._last[host] = max(now, now + delay)
        if delay > 0:
            time.sleep(delay)


_pacer = HostPacer()


def fetch_bytes(
    url: str,
    *,
    method: str = "GET",
    data: dict | None = None,
    params: dict | None = None,
    max_bytes: int = 200 * 1024 * 1024,
    attempts: int = 4,
    backoff: float = 2.0,
    client: httpx.Client | None = None,
) -> Fetched:
    settings = get_settings()
    own = client is None
    client = client or httpx.Client(timeout=settings.http_timeout_seconds, follow_redirects=True, headers={"User-Agent": USER_AGENT})
    last_error: Exception | None = None
    try:
        for attempt in range(1, attempts + 1):
            _pacer.wait(urlparse(url).netloc)
            try:
                with client.stream(method, url, data=data, params=params) as resp:
                    if resp.status_code in RETRY_STATUS:
                        raise FetchError(f"HTTP {resp.status_code} from {urlparse(url).netloc}")
                    if resp.status_code >= 400:
                        # Client errors are not retried.
                        raise PermissionError(f"HTTP {resp.status_code} from {urlparse(url).netloc}")
                    buf = bytearray()
                    for chunk in resp.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) > max_bytes:
                            raise FetchError(f"Response exceeded {max_bytes} bytes")
                    body = bytes(buf)
                    return Fetched(str(resp.url), body, resp.status_code, resp.headers.get("content-type"), hashlib.sha256(body).hexdigest())
            except PermissionError as exc:
                raise FetchError(str(exc)) from exc
            except (httpx.TransportError, FetchError) as exc:
                last_error = exc
                if attempt < attempts:
                    time.sleep(backoff ** attempt)
        raise FetchError(f"Giving up after {attempts} attempts: {last_error}")
    finally:
        if own:
            client.close()
