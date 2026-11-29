"""Loading and validating the YAML configuration."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")

DEFAULT_BROWSERS = [
    "chrome", "chromium", "google-chrome", "firefox", "brave", "brave-browser",
    "msedge", "microsoft-edge", "vivaldi", "opera", "safari", "arc", "librewolf",
    "zen", "floorp",
]


class ConfigError(Exception):
    pass


@dataclass
class Config:
    path: Path
    host: str = "0.0.0.0"
    port: int = 8765
    token: str = ""
    poll_interval: float = 0.5
    refresh_interval: float = 60.0
    columns: int = 3
    browsers: list[str] = field(default_factory=lambda: list(DEFAULT_BROWSERS))
    providers: dict[str, dict[str, Any]] = field(default_factory=dict)
    plugins: list[Path] = field(default_factory=list)
    screens: list[dict[str, Any]] = field(default_factory=list)

    def screen(self, screen_id: str) -> dict[str, Any] | None:
        return next((s for s in self.screens if s["id"] == screen_id), None)


def expand_env(value: Any) -> Any:
    """Replace ``${VAR}`` / ``${VAR:-default}`` in all strings of a parsed structure."""
    if isinstance(value, str):
        return _ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), m.group(2) or ""), value)
    if isinstance(value, list):
        return [expand_env(v) for v in value]
    if isinstance(value, dict):
        return {k: expand_env(v) for k, v in value.items()}
    return value


def load_config(path: str | os.PathLike[str]) -> Config:
    path = Path(path).expanduser().resolve()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as e:
        raise ConfigError(f"cannot read {path}: {e}") from e
    except yaml.YAMLError as e:
        raise ConfigError(f"invalid YAML: {e}") from e
    if not isinstance(raw, dict):
        raise ConfigError("top level of the config must be a mapping")
    raw = expand_env(raw)

    server = raw.get("server") or {}
    defaults = raw.get("defaults") or {}
    cfg = Config(
        path=path,
        host=str(server.get("host", "0.0.0.0")),
        port=int(server.get("port", 8765)),
        token=str(server.get("token") or ""),
        poll_interval=float(server.get("poll_interval", 0.5)),
        refresh_interval=float(server.get("refresh_interval", 60)),
        columns=int(defaults.get("columns", 3)),
        browsers=[b.lower() for b in raw.get("browsers") or DEFAULT_BROWSERS],
        providers=raw.get("providers") or {},
        plugins=[(path.parent / p).resolve() for p in raw.get("plugins") or []],
    )

    screens = raw.get("screens")
    if not isinstance(screens, list) or not screens:
        raise ConfigError("'screens' must be a non-empty list")
    seen: set[str] = set()
    for i, screen in enumerate(screens):
        if not isinstance(screen, dict):
            raise ConfigError(f"screens[{i}] must be a mapping")
        screen.setdefault("id", f"screen{i}")
        sid = str(screen["id"])
        screen["id"] = sid
        if sid in seen:
            raise ConfigError(f"duplicate screen id '{sid}'")
        seen.add(sid)
        _validate_when(screen.get("when"), f"screens[{sid}].when")
        tiles = screen.setdefault("tiles", [])
        if not isinstance(tiles, list):
            raise ConfigError(f"screens[{sid}].tiles must be a list")
        for j, tile in enumerate(tiles):
            if not isinstance(tile, dict):
                raise ConfigError(f"screens[{sid}].tiles[{j}] must be a mapping")
            if "source" not in tile and "label" not in tile and "icon" not in tile:
                raise ConfigError(f"screens[{sid}].tiles[{j}] needs 'label', 'icon' or 'source'")
            _validate_when(tile.get("when"), f"screens[{sid}].tiles[{j}].when")
    cfg.screens = screens
    return cfg


def _validate_when(when: Any, where: str) -> None:
    if when is None:
        return
    conditions = when if isinstance(when, list) else [when]
    for cond in conditions:
        if not isinstance(cond, dict):
            raise ConfigError(f"{where}: each condition must be a mapping")
        unknown = set(cond) - {"app", "title", "url"}
        if unknown:
            raise ConfigError(f"{where}: unknown keys {sorted(unknown)} (allowed: app, title, url)")
        for key, pattern in cond.items():
            try:
                re.compile(str(pattern))
            except re.error as e:
                raise ConfigError(f"{where}.{key}: invalid regex {pattern!r}: {e}") from e
