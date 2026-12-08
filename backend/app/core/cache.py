"""Small JSON cache backed by Redis, falling back to an in-process TTL dict.

Redis is optional: if it is unreachable the API keeps working with a local cache.
"""

import json
import time
from collections.abc import Callable
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


class Cache:
    def __init__(self, url: str | None) -> None:
        self._local: dict[str, tuple[float, str]] = {}
        self._bytes: dict[str, tuple[float, bytes]] = {}
        self._redis = None
        if url:
            try:
                import redis

                client = redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1)
                client.ping()
                self._redis = client
            except Exception as exc:  # pragma: no cover - depends on environment
                log.warning("redis_unavailable_using_local_cache", error=str(exc))

    @property
    def backend(self) -> str:
        return "redis" if self._redis else "memory"

    def get(self, key: str) -> Any | None:
        try:
            if self._redis:
                raw = self._redis.get(key)
                return json.loads(raw) if raw else None
        except Exception:  # pragma: no cover
            return None
        hit = self._local.get(key)
        if hit and hit[0] > time.monotonic():
            return json.loads(hit[1])
        return None

    def set(self, key: str, value: Any, ttl: int) -> None:
        raw = json.dumps(value, default=str)
        try:
            if self._redis:
                self._redis.setex(key, ttl, raw)
                return
        except Exception:  # pragma: no cover
            pass
        if len(self._local) > 2000:
            self._local.clear()
        self._local[key] = (time.monotonic() + ttl, raw)

    def get_bytes(self, key: str) -> bytes | None:
        """Binary values (vector tiles). Stored raw in Redis, or in the local dict."""
        try:
            if self._redis:
                return self._redis.get(key)
        except Exception:  # pragma: no cover
            return None
        hit = self._bytes.get(key)
        return hit[1] if hit and hit[0] > time.monotonic() else None

    def set_bytes(self, key: str, value: bytes, ttl: int) -> None:
        try:
            if self._redis:
                self._redis.setex(key, ttl, value)
                return
        except Exception:  # pragma: no cover
            pass
        if len(self._bytes) > 4000:
            self._bytes.clear()
        self._bytes[key] = (time.monotonic() + ttl, value)

    def incr_window(self, key: str, window: int) -> int:
        """Increment a fixed-window counter (used by the rate limiter)."""
        try:
            if self._redis:
                pipe = self._redis.pipeline()
                pipe.incr(key)
                pipe.expire(key, window, nx=True)
                return int(pipe.execute()[0])
        except Exception:  # pragma: no cover
            pass
        now = time.monotonic()
        exp, raw = self._local.get(key, (now + window, "0"))
        if exp <= now:
            exp, raw = now + window, "0"
        count = int(raw) + 1
        self._local[key] = (exp, str(count))
        return count

    def invalidate_prefix(self, prefix: str) -> None:
        try:
            if self._redis:
                for k in self._redis.scan_iter(f"{prefix}*"):
                    self._redis.delete(k)
        except Exception:  # pragma: no cover
            pass
        for store in (self._local, self._bytes):
            for k in [k for k in store if k.startswith(prefix)]:
                del store[k]

    def cached(self, key: str, ttl: int, fn: Callable[[], Any]) -> Any:
        hit = self.get(key)
        if hit is not None:
            return hit
        value = fn()
        self.set(key, value, ttl)
        return value


_cache: Cache | None = None


def get_cache() -> Cache:
    global _cache
    if _cache is None:
        _cache = Cache(get_settings().redis_url)
    return _cache
