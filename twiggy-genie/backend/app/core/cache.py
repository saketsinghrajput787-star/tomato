import threading
import time
from contextvars import ContextVar
from typing import Any

# Tracks cache hit/miss for the current request so API routes can emit `X-Cache`
request_cache_status: ContextVar[str] = ContextVar("request_cache_status", default="")


class TTLCache:
    """Thread-safe process-local in-memory TTL cache for read-only catalog queries."""

    def __init__(self, max_entries: int = 512):
        self._store: dict[tuple[Any, ...], tuple[float, Any]] = {}
        self._lock = threading.Lock()
        self._max_entries = max_entries

    def get(self, key: tuple[Any, ...]) -> tuple[bool, Any]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return False, None
            expires_at, value = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return False, None
            return True, value

    def set(self, key: tuple[Any, ...], value: Any, ttl_seconds: int) -> None:
        expires_at = time.monotonic() + ttl_seconds
        with self._lock:
            if len(self._store) >= self._max_entries:
                # Evict expired entries first, then oldest if still full
                now = time.monotonic()
                expired = [k for k, (exp, _) in self._store.items() if now >= exp]
                for k in expired:
                    self._store.pop(k, None)
                if len(self._store) >= self._max_entries:
                    oldest_key = next(iter(self._store))
                    self._store.pop(oldest_key, None)
            self._store[key] = (expires_at, value)


catalog_cache = TTLCache()
