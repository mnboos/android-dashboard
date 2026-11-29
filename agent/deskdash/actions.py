"""Executing what a tile does when it is pressed on the phone."""

from __future__ import annotations

import asyncio
import logging
import webbrowser
from pathlib import Path
from typing import Any

import aiohttp

from .terminal import open_tab, select_tab

log = logging.getLogger(__name__)


async def execute(action: Any, session_factory: Any) -> str | None:
    """Run an action (or a list of actions).

    Returns the id of a screen to pin if the action is ``{screen: <id>}``,
    which the server handles itself.
    """
    pin: str | None = None
    for step in action if isinstance(action, list) else [action]:
        if isinstance(step, str):  # shorthand: "action: https://..."
            step = {"open": step}
        if not isinstance(step, dict):
            log.warning("ignoring invalid action %r", step)
            continue
        if "open" in step:
            url = str(step["open"])
            log.info("open %s", url)
            await asyncio.to_thread(webbrowser.open, url)
        elif "run" in step:
            cmd = str(step["run"])
            log.info("run %s", cmd)
            await asyncio.create_subprocess_shell(
                cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        elif "http" in step:
            req = step["http"] if isinstance(step["http"], dict) else {"url": step["http"]}
            method = str(req.get("method", "POST")).upper()
            log.info("http %s %s", method, req.get("url"))
            session: aiohttp.ClientSession = await session_factory()
            async with session.request(method, str(req["url"]), json=req.get("json"),
                                       data=req.get("body"), headers=req.get("headers")) as resp:
                if resp.status >= 400:
                    log.warning("http action failed with %s", resp.status)
        elif "terminal_tab" in step:
            await select_tab(str(step["terminal_tab"]))
        elif "new_terminal" in step:
            await open_tab(Path(step["new_terminal"]), step.get("terminal_tab_id", ""))
        elif "screen" in step:
            pin = str(step["screen"])
        else:
            log.warning("unknown action %r (use open, run, http, terminal_tab, new_terminal or screen)", step)
    return pin
