"""Choosing the screen that matches the current context."""

from __future__ import annotations

import re
from typing import Any

from .context import Context


def match_condition(cond: dict[str, Any], ctx: Context) -> dict[str, str] | None:
    """All keys of a condition must match (regex search, case-insensitive).

    Returns the named regex groups on success, ``None`` otherwise.
    """
    captures: dict[str, str] = {}
    for key, pattern in cond.items():
        m = re.search(str(pattern), getattr(ctx, key), re.IGNORECASE)
        if m is None:
            return None
        captures.update({k: v for k, v in m.groupdict().items() if v is not None})
    return captures


def match_when(when: Any, ctx: Context) -> dict[str, str] | None:
    """A ``when`` is a single condition or a list of alternatives (any may match)."""
    if when is None:
        return {}
    for cond in when if isinstance(when, list) else [when]:
        captures = match_condition(cond, ctx)
        if captures is not None:
            return captures
    return None


def select_screen(screens: list[dict[str, Any]], ctx: Context,
                  pinned: str | None = None) -> tuple[dict[str, Any], dict[str, str]]:
    """First matching screen wins; a screen without ``when`` always matches.

    A pinned screen is used regardless of the context; its regex captures are
    still filled in when the context happens to match.
    """
    if pinned is not None:
        for screen in screens:
            if screen["id"] == pinned:
                return screen, match_when(screen.get("when"), ctx) or {}
    for screen in screens:
        captures = match_when(screen.get("when"), ctx)
        if captures is not None:
            return screen, captures
    return screens[-1], {}
