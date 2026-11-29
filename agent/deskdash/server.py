"""HTTP/WebSocket server tying context detection, config and the phone together."""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import socket
from collections import OrderedDict
from typing import Any

from aiohttp import WSMsgType, web

from .actions import execute
from .config import Config, ConfigError, load_config
from .context import Context, WindowWatcher, compose
from .providers import Providers, load_plugins
from .render import error_payload, render_screen
from .rules import select_screen
from .terminal import list_tabs, open_tab, repository_folder, select_tab, tab_in_folder

log = logging.getLogger(__name__)


class Dashboard:
    def __init__(self, config_path: str) -> None:
        self.config_path = config_path
        self.config: Config = load_config(config_path)
        load_plugins(self.config.plugins)
        self.providers = Providers(self.config.providers)
        self.watcher = WindowWatcher()
        self.config_error: str | None = None
        self._config_mtime = self.config.path.stat().st_mtime

        self.ctx = Context()
        self.browser_url = ""
        self.browser_title = ""
        self.pinned: str | None = None

        self.clients: set[web.WebSocketResponse] = set()
        self.payload: dict[str, Any] | None = None
        self.rev = 0
        self._actions: OrderedDict[int, dict[str, Any]] = OrderedDict()
        self._repositories: dict[int, dict[str, Any]] = {}
        self._render_lock = asyncio.Lock()
        self._tasks: list[asyncio.Task[None]] = []

    # ------------------------------------------------------------------ state

    async def refresh(self, force: bool = False) -> None:
        async with self._render_lock:
            if self.config_error:
                payload, actions = error_payload(self.config_error), {}
            else:
                screen, captures = select_screen(self.config.screens, self.ctx, self.pinned)
                payload, actions = await render_screen(
                    screen, captures, self.ctx, self.providers, self.config.columns)
            payload["pinned"] = self.pinned is not None
            payload["screens"] = [{"id": s["id"], "title": s.get("title", s["id"]), "icon": s.get("icon", "")}
                                  for s in self.config.screens if not s.get("hidden")]
            comparable = {k: v for k, v in payload.items() if k != "rev"}
            if not force and self.payload is not None and \
                    comparable == {k: v for k, v in self.payload.items() if k != "rev"} and \
                    actions == self._actions[self.rev]:
                return
            self.rev += 1
            payload["rev"] = self.rev
            self._actions[self.rev] = actions
            self._repositories[self.rev] = {
                tile["id"]: tile for tile in payload["tiles"] if tile.get("repository")
            }
            while len(self._actions) > 8:
                old_rev, _ = self._actions.popitem(last=False)
                del self._repositories[old_rev]
            self.payload = payload
        log.info("screen '%s' (rev %d) for %s", payload["id"], self.rev, self.ctx)
        await self.broadcast(payload)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        data = json.dumps(payload)
        for ws in list(self.clients):
            try:
                await ws.send_str(data)
            except ConnectionError:
                self.clients.discard(ws)

    async def set_context(self, ctx: Context) -> None:
        if ctx != self.ctx:
            self.ctx = ctx
            await self.refresh()

    def reload_config(self) -> bool:
        try:
            mtime = self.config.path.stat().st_mtime
        except OSError:
            return False
        if mtime == self._config_mtime:
            return False
        self._config_mtime = mtime
        try:
            config = load_config(self.config_path)
            load_plugins(config.plugins)
        except Exception as e:  # noqa: BLE001 - any plugin error should be shown, not crash
            log.error("config reload failed: %s", e)
            self.config_error = str(e)
            return True
        self.config = config
        self.config_error = None
        self.providers.settings = config.providers
        self.providers.invalidate()
        if self.pinned and not config.screen(self.pinned):
            self.pinned = None
        log.info("config reloaded")
        return True

    # ------------------------------------------------------------------ loops

    async def _watch_windows(self) -> None:
        while True:
            window = await asyncio.to_thread(self.watcher.poll)
            ctx = compose(window, self.browser_url, self.browser_title, self.config.browsers)
            if ctx != self.ctx:
                await self.set_context(ctx)
            elif not self.config_error:
                screen, _ = select_screen(self.config.screens, ctx, self.pinned)
                if any(tile.get("source") == "terminal.tabs" for tile in screen["tiles"]):
                    await self.refresh()
            await asyncio.sleep(self.config.poll_interval)

    async def _watch_config(self) -> None:
        while True:
            await asyncio.sleep(1)
            if self.reload_config():
                await self.refresh(force=True)

    async def _periodic_refresh(self) -> None:
        while True:
            await asyncio.sleep(self.config.refresh_interval)
            await self.refresh()

    async def start(self, _app: web.Application) -> None:
        await self.refresh(force=True)
        for coro in (self._watch_windows(), self._watch_config(), self._periodic_refresh()):
            self._tasks.append(asyncio.create_task(coro))

    async def stop(self, _app: web.Application) -> None:
        for task in self._tasks:
            task.cancel()
        for ws in list(self.clients):
            await ws.close()
        await self.providers.close()

    # --------------------------------------------------------------- handlers

    def _authorized(self, request: web.Request) -> bool:
        token = self.config.token
        given = request.query.get("token") or request.headers.get("X-Deskdash-Token", "")
        return not token or hmac.compare_digest(token, given)

    async def handle_ws(self, request: web.Request) -> web.StreamResponse:
        if not self._authorized(request):
            raise web.HTTPUnauthorized(text="invalid token")
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        self.clients.add(ws)
        log.info("phone connected from %s", request.remote)
        terminal_actions: dict[str, Any] = {}
        try:
            if self.payload:
                await ws.send_str(json.dumps(self.payload))
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    await self._on_message(msg.data, ws, terminal_actions)
        finally:
            self.clients.discard(ws)
            log.info("phone disconnected")
        return ws

    async def _on_message(self, data: str, ws: web.WebSocketResponse | None = None,
                          terminal_actions: dict[str, Any] | None = None) -> None:
        try:
            msg = json.loads(data)
        except json.JSONDecodeError:
            return
        if not isinstance(msg, dict):
            return
        kind = msg.get("type")
        if kind == "press":
            actions = self._actions.get(int(msg.get("rev", self.rev)), {})
            action = actions.get(str(msg.get("tile")))
            if action is None:
                return
            try:
                pin = await execute(action, self.providers.session)
            except Exception as e:  # noqa: BLE001
                log.warning("action failed: %s", e)
                return
            if pin is not None:
                await self.pin(pin)
        elif kind == "pin":
            await self.pin(msg.get("screen"))
        elif kind == "refresh":
            self.providers.invalidate()
            await self.refresh(force=True)
        elif kind in ("repo_terminals", "repo_terminal_action") and ws is not None and terminal_actions is not None:
            await self._repo_terminals(msg, ws, terminal_actions)

    async def _repo_terminals(self, msg: dict[str, Any], ws: web.WebSocketResponse,
                              actions: dict[str, Any]) -> None:
        request = msg.get("request")
        if not isinstance(request, str):
            return
        response: dict[str, Any] = {"type": "repo_terminals", "request": request}
        try:
            if msg["type"] == "repo_terminals":
                actions.clear()
                rev = msg.get("rev")
                tile = self._repositories.get(rev, {}).get(str(msg.get("tile"))) if isinstance(rev, int) else None
                if tile is None:
                    raise ValueError("The repository button has changed. Open it again.")
                root = self.config.providers.get("github", {}).get("repo_root", "")
                folder = await asyncio.to_thread(
                    repository_folder, tile["repository"], root, tile.get("folder", ""))
                if folder is None:
                    raise ValueError("Local checkout not found. Check the GitHub repo_root setting on the desktop.")
                response["folder"] = str(folder)
                actions.update(request=request, folder=folder, tabs=set())
                tabs = [tab for tab in await list_tabs() if tab_in_folder(tab, folder)]
                actions["tabs"] = {tab["id"] for tab in tabs}
                response["tabs"] = [
                    {"id": tab["id"], "label": tab["name"], "sublabel": tab.get("detail", ""),
                     "folder": tab.get("folder", ""), "enabled": True}
                    for tab in tabs
                ]
            else:
                response["action"] = True
                if actions.get("request") != request:
                    raise ValueError("Open the repository button again.")
                target = msg.get("tab")
                if not actions.get("done"):
                    if target is None:
                        await open_tab(actions["folder"])
                    elif isinstance(target, str) and target in actions["tabs"]:
                        await select_tab(target)
                    else:
                        raise ValueError("That terminal tab is no longer available.")
                    actions["done"] = True
                response["done"] = True
        except (OSError, RuntimeError, ValueError, TimeoutError) as error:
            log.warning("repository terminal request failed: %s", error)
            response["error"] = str(error) or "The terminal did not respond."
        await ws.send_json(response)

    async def pin(self, screen_id: str | None) -> None:
        self.pinned = screen_id if screen_id and self.config.screen(screen_id) else None
        await self.refresh()

    async def handle_context(self, request: web.Request) -> web.Response:
        """Called by the browser extension with the URL of the active tab."""
        if request.remote not in ("127.0.0.1", "::1"):
            raise web.HTTPForbidden(text="only accepted from localhost")
        data = await request.json()
        self.browser_url = str(data.get("url") or "")
        self.browser_title = str(data.get("title") or "")
        await self.set_context(compose(await asyncio.to_thread(self.watcher.poll),
                                       self.browser_url, self.browser_title, self.config.browsers))
        return web.json_response({"ok": True})

    async def handle_status(self, request: web.Request) -> web.Response:
        if not self._authorized(request):
            raise web.HTTPUnauthorized(text="invalid token")
        return web.json_response({"context": self.ctx.as_dict(), "pinned": self.pinned,
                                  "window_backend": self.watcher.name, "clients": len(self.clients),
                                  "config_error": self.config_error, "screen": self.payload})


def lan_addresses() -> list[str]:
    addresses = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            addresses.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(addresses) or ["<this-computer's-ip>"]


def create_app(config_path: str) -> tuple[web.Application, Dashboard]:
    try:
        dashboard = Dashboard(config_path)
    except ConfigError as e:
        raise SystemExit(f"config error: {e}") from e
    app = web.Application()
    app.add_routes([
        web.get("/ws", dashboard.handle_ws),
        web.post("/context", dashboard.handle_context),
        web.get("/status", dashboard.handle_status),
    ])
    app.on_startup.append(dashboard.start)
    app.on_cleanup.append(dashboard.stop)
    return app, dashboard
