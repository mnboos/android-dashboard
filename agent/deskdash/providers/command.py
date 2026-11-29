"""``command`` provider: run a shell command that prints a JSON list of objects."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from . import ProviderError, provider


@provider("command")
async def command(params: dict[str, Any], settings: dict[str, Any], session: Any) -> list[dict[str, Any]]:
    cmd = params.get("run")
    if not cmd:
        raise ProviderError("command source needs params.run")
    proc = await asyncio.create_subprocess_shell(
        str(cmd), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=float(params.get("timeout", 10)))
    except asyncio.TimeoutError as e:
        proc.kill()
        raise ProviderError(f"command timed out: {cmd}") from e
    if proc.returncode != 0:
        raise ProviderError(f"command failed ({proc.returncode}): {err.decode(errors='replace').strip()[:200]}")
    try:
        data = json.loads(out.decode() or "[]")
    except json.JSONDecodeError as e:
        raise ProviderError(f"command did not print JSON: {e}") from e
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ProviderError("command must print a JSON list")
    return [item if isinstance(item, dict) else {"value": item} for item in data]
