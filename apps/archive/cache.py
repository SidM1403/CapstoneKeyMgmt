"""Versioned Redis/Django cache keys for the Public Showcase."""

import hashlib

from django.core.cache import cache

SHOWCASE_CACHE_VERSION_KEY = "archive:showcase:version"
SHOWCASE_CACHE_TTL_SECONDS = 300


def get_showcase_cache_version() -> int:
    ver = cache.get(SHOWCASE_CACHE_VERSION_KEY)
    if ver is None:
        cache.add(SHOWCASE_CACHE_VERSION_KEY, 1, timeout=None)
        return 1
    return int(ver)


def invalidate_showcase_cache() -> int:
    """Atomically bumps the showcase cache version so stale entries are bypassed immediately."""
    try:
        return int(cache.incr(SHOWCASE_CACHE_VERSION_KEY))
    except ValueError:
        cache.set(SHOWCASE_CACHE_VERSION_KEY, 2, timeout=None)
        return 2


def showcase_list_cache_key(*, query: str = "", department: str = "") -> str:
    version = get_showcase_cache_version()
    raw = f"{query.strip().lower()}|{department.strip().lower()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    return f"archive:showcase:v{version}:list:{digest}"


def showcase_detail_cache_key(entry_id) -> str:
    version = get_showcase_cache_version()
    return f"archive:showcase:v{version}:detail:{entry_id}"
