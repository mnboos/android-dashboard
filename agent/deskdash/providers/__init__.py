"""Data providers that turn a ``source:`` tile into a list of items.

A provider is an async function ``(params, settings, session) -> list[dict]``:

* ``params``   - the ``params:`` mapping of the tile (templated with the context)
* ``settings`` - the ``providers.<namespace>`` section of the config
* ``session``  - a shared :class:`aiohttp.ClientSession`

Register your own with the :func:`provider` decorator from a plugin file listed
under ``plugins:`` in the config.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import logging
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import aiohttp

log = logging.getLogger(__name__)

ProviderFn = Callable[[dict[str, Any], dict[str, Any], aiohttp.ClientSession], Awaitable[list[dict[str, Any]]]]

REGISTRY: dict[str, ProviderFn] = {}


def provider(name: str) -> Callable[[ProviderFn], ProviderFn]:
    def decorator(fn: ProviderFn) -> ProviderFn:
        REGISTRY[name] = fn
        return fn
    return decorator


class ProviderError(Exception):
    pass


def load_plugins(paths: list[Path]) -> None:
    for path in paths:
        spec = importlib.util.spec_from_file_location(f"deskdash_plugin_{path.stem}", path)
        if spec is None or spec.loader is None:
            raise ProviderError(f"cannot load plugin {path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        log.info("loaded plugin %s", path)


class Providers:
    """Calls providers and caches their results for ``ttl`` seconds."""

    def __init__(self, settings: dict[str, dict[str, Any]]) -> None:
        self.settings = settings
        self._cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._session: aiohttp.ClientSession | None = None

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()

    async def session(self) -> aiohttp.ClientSession:
        if self._session is None:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10))
        return self._session

    def invalidate(self) -> None:
        self._cache.clear()

    async def fetch(self, name: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        fn = REGISTRY.get(name)
        if fn is None:
            raise ProviderError(f"unknown source '{name}'")
        namespace = name.split(".", 1)[0]
        settings = self.settings.get(namespace) or {}
        ttl = float(params.get("ttl", settings.get("ttl", 120)))
        key = name + json.dumps(params, sort_keys=True, default=str)
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            cached = self._cache.get(key)
            if cached and time.monotonic() - cached[0] < ttl:
                return cached[1]
            items = await fn(params, settings, await self.session())
            self._cache[key] = (time.monotonic(), items)
            return items


# Register built-in providers.
from . import command, github, terminal  # noqa: E402,F401
