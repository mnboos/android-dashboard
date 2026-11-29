"""Detecting what the user is currently doing on the desktop."""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import subprocess
from dataclasses import asdict, dataclass
from typing import Callable

log = logging.getLogger(__name__)

WindowInfo = tuple[str, str]  # (app, title)


@dataclass(frozen=True)
class Context:
    app: str = ""
    title: str = ""
    url: str = ""

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


def normalize_app(name: str) -> str:
    name = os.path.basename(name.strip()).lower()
    return name[:-4] if name.endswith(".exe") else name


def is_browser(app: str, browsers: list[str]) -> bool:
    return any(b in app for b in browsers)


def compose(window: WindowInfo | None, browser_url: str, browser_title: str,
            browsers: list[str]) -> Context:
    """Merge active-window info with the last URL reported by the browser extension."""
    if window is None:
        # No window detection available: rely entirely on the browser extension.
        return Context(app="browser" if browser_url else "", title=browser_title, url=browser_url)
    app, title = window
    url = browser_url if is_browser(app, browsers) else ""
    return Context(app=app, title=title, url=url)


def _run(*cmd: str) -> str:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=2, check=True).stdout.strip()


def _x11() -> WindowInfo | None:
    title = _run("xdotool", "getactivewindow", "getwindowname")
    pid = _run("xdotool", "getactivewindow", "getwindowpid")
    try:
        with open(f"/proc/{pid}/comm", encoding="utf-8") as f:
            app = f.read()
    except OSError:
        app = ""
    return normalize_app(app), title


def _hyprland() -> WindowInfo | None:
    data = json.loads(_run("hyprctl", "activewindow", "-j") or "{}")
    return normalize_app(data.get("class", "")), data.get("title", "")


def _sway() -> WindowInfo | None:
    tree = json.loads(_run("swaymsg", "-t", "get_tree"))
    stack = [tree]
    while stack:
        node = stack.pop()
        if node.get("focused"):
            app = node.get("app_id") or (node.get("window_properties") or {}).get("class", "")
            return normalize_app(app or ""), node.get("name") or ""
        stack.extend(node.get("nodes", []) + node.get("floating_nodes", []))
    return None


_MAC_SCRIPT = '''
tell application "System Events"
  set p to first application process whose frontmost is true
  set n to name of p
  set t to ""
  try
    set t to name of front window of p
  end try
end tell
return n & linefeed & t
'''


def _macos() -> WindowInfo | None:
    out = _run("osascript", "-e", _MAC_SCRIPT)
    app, _, title = out.partition("\n")
    return normalize_app(app), title


def _windows() -> WindowInfo | None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    app = ""
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if handle:
        size = wintypes.DWORD(1024)
        path = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            app = path.value
        kernel32.CloseHandle(handle)
    return normalize_app(app), buf.value


def detect_backend() -> tuple[str, Callable[[], WindowInfo | None]] | None:
    system = platform.system()
    if system == "Windows":
        return "windows", _windows
    if system == "Darwin":
        return "macos", _macos
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        return "hyprland", _hyprland
    if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
        return "sway", _sway
    if os.environ.get("DISPLAY") and shutil.which("xdotool"):
        return "x11", _x11
    return None


class WindowWatcher:
    def __init__(self) -> None:
        backend = detect_backend()
        self.name = backend[0] if backend else None
        self._fn = backend[1] if backend else None
        self._warned = False
        if backend:
            log.info("active window detection: %s", self.name)
        else:
            log.warning("no active window detection available on this system "
                        "(Linux/X11 needs 'xdotool'); relying on the browser extension only")

    def poll(self) -> WindowInfo | None:
        if self._fn is None:
            return None
        try:
            result = self._fn()
            self._warned = False
            return result
        except Exception as e:  # noqa: BLE001 - backends fail in many platform specific ways
            if not self._warned:
                log.warning("active window detection failed: %s", e)
                self._warned = True
            return ("", "")
