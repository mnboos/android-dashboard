"""Turning a configured screen into the JSON payload the phone renders."""

from __future__ import annotations

import logging
import string
from pathlib import Path
from typing import Any

from .context import Context
from .providers import Providers
from .rules import match_when

log = logging.getLogger(__name__)

TILE_FIELDS = ("label", "sublabel", "icon", "color", "badge", "folder")


class _Missing(dict):
    def __missing__(self, key: str) -> str:
        return ""


class _Formatter(string.Formatter):
    def get_field(self, field_name: str, args: Any, kwargs: Any) -> Any:
        try:
            return super().get_field(field_name, args, kwargs)
        except (KeyError, AttributeError, IndexError, TypeError):
            return "", field_name


_formatter = _Formatter()


def fmt(value: Any, variables: dict[str, Any]) -> Any:
    """Fill ``{placeholders}`` in every string of ``value`` (recursively)."""
    if isinstance(value, str):
        try:
            return _formatter.vformat(value, (), _Missing(variables))
        except (ValueError, IndexError):
            return value
    if isinstance(value, list):
        return [fmt(v, variables) for v in value]
    if isinstance(value, dict):
        return {k: fmt(v, variables) for k, v in value.items()}
    return value


def _tile(spec: dict[str, Any], variables: dict[str, Any], tile_id: str,
          actions: dict[str, Any]) -> dict[str, Any]:
    tile: dict[str, Any] = {"id": tile_id}
    for key in TILE_FIELDS:
        if spec.get(key) not in (None, ""):
            tile[key] = str(fmt(spec[key], variables))
    tile["span"] = max(1, int(spec.get("span", 1)))
    action = spec.get("action")
    if action:
        actions[tile_id] = fmt(action, variables)
    tile["enabled"] = bool(action)
    return tile


async def render_screen(screen: dict[str, Any], captures: dict[str, str], ctx: Context,
                        providers: Providers, default_columns: int) -> tuple[dict[str, Any], dict[str, Any]]:
    """Returns ``(payload, actions)``; ``actions`` maps tile ids to their action."""
    variables: dict[str, Any] = {**ctx.as_dict(), **captures}
    tiles: list[dict[str, Any]] = []
    actions: dict[str, Any] = {}

    for i, spec in enumerate(screen.get("tiles", [])):
        if match_when(spec.get("when"), ctx) is None:
            continue
        source = spec.get("source")
        if not source:
            tiles.append(_tile(spec, variables, str(i), actions))
            continue
        params = fmt(spec.get("params") or {}, variables)
        try:
            items = await providers.fetch(str(source), params)
        except Exception as e:  # noqa: BLE001 - shown on the phone instead of crashing
            log.warning("source %s failed: %s", source, e)
            tiles.append({"id": f"{i}.err", "icon": "⚠️", "label": str(source),
                          "sublabel": str(e)[:120], "color": "#7f1d1d", "span": 1, "enabled": False})
            continue
        template = spec.get("tile") or {"label": "{name}"}
        if source == "terminal.tabs":
            template = {"folder": "{folder}", **template}
        limit = spec.get("limit", 6)
        for j, item in enumerate(items if limit is None else items[:int(limit)]):
            tile = _tile(template, {**variables, **item}, f"{i}.{j}", actions)
            if source in ("github.repos", "github.starred") and item.get("full_name"):
                tile["repository"] = item["full_name"]
            if source == "terminal.tabs" and Path(tile.get("folder", "")).is_absolute():
                action_id = f"{tile['id']}.new_terminal"
                tile["newTerminalAction"] = action_id
                actions[action_id] = {"new_terminal": tile["folder"], "terminal_tab_id": item["id"]}
            tiles.append(tile)
        if not items and spec.get("empty"):
            tiles.append(_tile(spec["empty"], variables, f"{i}.empty", actions))

    payload = {
        "type": "screen",
        "id": screen["id"],
        "title": str(fmt(screen.get("title", screen["id"]), variables)),
        "subtitle": str(fmt(screen.get("subtitle", ""), variables)),
        "columns": int(screen.get("columns", default_columns)),
        "tiles": tiles,
    }
    return payload, actions


def error_payload(message: str) -> dict[str, Any]:
    return {"type": "screen", "id": "_error", "title": "Config error", "subtitle": "",
            "columns": 1, "tiles": [{"id": "err", "icon": "⚠️", "label": "Fix your config",
                                     "sublabel": message[:300], "color": "#7f1d1d",
                                     "span": 1, "enabled": False}]}
