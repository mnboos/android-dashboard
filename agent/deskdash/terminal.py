"""List and select tabs in Windows Terminal and WezTerm."""

from __future__ import annotations

import asyncio
import base64
import json
import ntpath
import os
import posixpath
import re
import shutil
import subprocess
import sys
from time import monotonic_ns
from pathlib import Path
from urllib.parse import unquote, urlsplit


_AUTOMATION = r"""
& {
    param([string]$target)
    $ErrorActionPreference = 'Stop'
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
    $tabs = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::TabItem)
    $tabView = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'TabView')
    $descendants = [System.Windows.Automation.TreeScope]::Descendants
    $windowNumber = 0
    $processIds = @(Get-Process -Name WindowsTerminal -ErrorAction SilentlyContinue |
                    Select-Object -ExpandProperty Id)
    if (!$processIds.Count -and !$target) { return }
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $children = [System.Windows.Automation.TreeScope]::Children
    foreach ($window in $root.FindAll($children, [System.Windows.Automation.Condition]::TrueCondition)) {
        try {
            $info = $window.Current
            if ($info.ProcessId -notin $processIds) { continue }
            if ($info.ClassName -ne 'CASCADIA_HOSTING_WINDOW_CLASS') { continue }
            $handle = $info.NativeWindowHandle
            $windowNumber++
            $view = $window.FindFirst($descendants, $tabView)
            if ($null -eq $view) { continue }
            $tabNumber = 0
            foreach ($tab in $view.FindAll($descendants, $tabs)) {
                $tabNumber++
                $id = "$($info.ProcessId):$handle/$($tab.GetRuntimeId() -join '.')"
                $selection = $null
                if (!$tab.TryGetCurrentPattern(
                    [System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$selection)) {
                    continue
                }
                if ($target) {
                    if ($id -ne $target) { continue }
                    Add-Type -Name Window -Namespace DeskDash -MemberDefinition '
                        [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hwnd);
                        [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr hwnd, int cmd);
                        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
                    '
                    if ([DeskDash.Window]::IsIconic($handle)) {
                        $null = [DeskDash.Window]::ShowWindowAsync($handle, 9)
                    }
                    $selection.Select()
                    if (![DeskDash.Window]::SetForegroundWindow($handle)) {
                        $tab.SetFocus()
                    }
                    return
                }
                $name = $tab.Current.Name
                if (!$name) { $name = "Tab $tabNumber" }
                $detail = "Window $windowNumber · Tab $tabNumber"
                $selected = $selection.Current.IsSelected
                if ($selected) { $detail += ' · Selected' }
                @{id = $id; name = $name; detail = $detail; selected = $selected}
            }
        } catch [System.Windows.Automation.ElementNotAvailableException] {
            # The window or tab closed while enumerating it.
            continue
        }
    }
    if ($target) { throw 'That terminal tab is no longer available.' }
}
"""

_last_access: dict[str, int] = {}
_focused_tabs: dict[str, str] = {}


def _observe_focus(window: str, tab_id: str) -> None:
    if _focused_tabs.get(window) != tab_id:
        _focused_tabs[window] = tab_id
        _last_access[tab_id] = monotonic_ns()


async def _run(*args: str, env: dict[str, str] | None = None) -> str:
    process = await asyncio.create_subprocess_exec(
        *args, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        **({"creationflags": 0x08000000} if sys.platform == "win32" else {}),
    )
    try:
        output, error = await asyncio.wait_for(process.communicate(), timeout=5)
    except (asyncio.TimeoutError, asyncio.CancelledError):
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode:
        raise RuntimeError(error.decode(errors="replace").strip())
    return output.decode("utf-8")


async def _run_automation(target: str = "") -> str:
    # Target IDs contain only numbers and separators from Windows UI Automation.
    if target:
        script = _AUTOMATION.rstrip() + f" '{target}'"
    else:
        script = (
            "$items = @(" + _AUTOMATION + "); "
            "$processes = @(Get-Process -Name wezterm-gui -ErrorAction SilentlyContinue | "
            "Select-Object -ExpandProperty Id); "
            "@{tabs = $items; wezterm_processes = $processes} | ConvertTo-Json -Depth 4 -Compress"
        )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    return await _run(
        "powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded,
    )


async def _wezterm(process_id: str, *args: str) -> str:
    env = os.environ.copy()
    env.pop("WEZTERM_PANE", None)
    if process_id:
        # Explicit paths bypass stale sockets left behind by earlier GUI instances.
        data = Path(env.get("XDG_RUNTIME_DIR") or Path.home() / ".local/share/wezterm")
        env["WEZTERM_UNIX_SOCKET"] = str(data / f"gui-sock-{process_id}")
    else:
        env.pop("WEZTERM_UNIX_SOCKET", None)
    return await _run("wezterm", "cli", "--no-auto-start", *args, env=env)


async def _wezterm_tabs(process_id: str) -> list[dict[str, str]]:
    panes = json.loads(await _wezterm(process_id, "list", "--format", "json"))
    try:
        clients = json.loads(await _wezterm(process_id, "list-clients", "--format", "json"))
    except RuntimeError:
        clients = []
    focused_pane = next(
        (client["focused_pane_id"] for client in clients
         if str(client.get("pid")) == process_id and client.get("focused_pane_id") is not None),
        None,
    )
    tabs: dict[int, dict[str, str]] = {}
    for pane in panes:
        tab_id = pane["tab_id"]
        target = f"wezterm:{process_id}:{tab_id}"
        if focused_pane is not None and pane["pane_id"] == focused_pane:
            _observe_focus(f"wezterm:{process_id}", target)
        if tab_id in tabs and not pane.get("is_active"):
            continue
        tabs[tab_id] = {
            "id": target,
            "name": pane["title"] or f"Tab {tab_id}",
            "folder": _working_folder(pane.get("cwd")),
            "detail": f"WezTerm · Window {pane['window_id'] + 1}",
        }
    return list(tabs.values())


def _working_folder(cwd: str | None) -> str:
    if not cwd or not cwd.startswith("file://"):
        return cwd or ""
    uri = urlsplit(cwd)
    folder = unquote(uri.path)
    local_hosts = {"", "localhost", os.environ.get("COMPUTERNAME", "").lower()}
    if uri.netloc.lower() in local_hosts and len(folder) >= 3 and folder[0] == "/" and folder[2] == ":":
        return ntpath.normcase(ntpath.normpath(folder[1:]))
    if uri.netloc.lower() not in local_hosts:
        folder = f"//{uri.netloc}{folder}"
    return posixpath.normpath(folder) if folder else ""


async def list_tabs() -> list[dict[str, str]]:
    tabs = []
    processes = [""]
    if sys.platform == "win32":
        desktop = json.loads(await _run_automation())
        tabs = desktop["tabs"]
        for tab in tabs:
            if tab.pop("selected", False):
                _observe_focus(tab["id"].split("/", 1)[0], tab["id"])
            folder = _working_folder(tab["name"].strip().strip("\"'"))
            if folder and Path(folder).is_absolute() and Path(folder).is_dir():
                tab["folder"] = folder
        processes = [str(pid) for pid in desktop["wezterm_processes"]]
    if shutil.which("wezterm"):
        for pid in processes:
            try:
                tabs.extend(await _wezterm_tabs(pid))
            except RuntimeError:
                if pid:
                    raise
                # Off Windows the CLI reports an error when no GUI is running.
    open_ids = {tab["id"] for tab in tabs}
    for tab_id in _last_access.keys() - open_ids:
        del _last_access[tab_id]
    for window, tab_id in list(_focused_tabs.items()):
        if tab_id not in open_ids:
            del _focused_tabs[window]
    return sorted(tabs, key=lambda tab: _last_access.get(tab["id"], 0), reverse=True)


async def select_tab(tab_id: str) -> None:
    if tab_id.startswith("wezterm:"):
        _, pid, target = tab_id.split(":")
        if (pid and not pid.isdecimal()) or not target.isdecimal():
            raise ValueError("Invalid WezTerm tab ID")
        await _wezterm(pid, "activate-tab", "--tab-id", target)
        _observe_focus(f"wezterm:{pid}", tab_id)
        return
    if sys.platform != "win32":
        raise RuntimeError("Tab selection requires Windows Terminal")
    if not tab_id or not set(tab_id) <= set("0123456789:-/."):
        raise ValueError("Invalid terminal tab ID")
    await _run_automation(tab_id)
    _observe_focus(tab_id.split("/", 1)[0], tab_id)


def repository_folder(repository: str, root: str, configured_folder: str) -> Path | None:
    if configured_folder:
        folder = Path(configured_folder).expanduser().resolve()
        return folder if folder.is_dir() else None
    parts = repository.split("/")
    if len(parts) != 2 or any(
        part in (".", "..") or not re.fullmatch(r"[\w.-]+", part) for part in parts
    ):
        return None
    owner, name = parts
    workspace = Path(root).expanduser() if root else Path.cwd()
    roots = [workspace]
    if not root and (workspace / ".git").exists():
        roots.append(workspace.parent)
    for base in roots:
        for folder in (base / owner / name, base / name):
            if (folder / ".git").exists():
                return folder.resolve()
    return None


def tab_in_folder(tab: dict[str, str], folder: Path) -> bool:
    cwd = tab.get("folder") or tab["name"].strip().strip("\"'")
    cwd = _working_folder(cwd)
    if not cwd or not Path(cwd).is_absolute():
        return False
    try:
        return Path(cwd).resolve().is_relative_to(folder)
    except (OSError, ValueError):
        return False


async def open_tab(folder: Path, terminal_tab_id: str = "") -> None:
    if not folder.is_dir():
        raise RuntimeError("The repository folder is no longer available.")
    if terminal_tab_id.startswith("wezterm:"):
        _, pid, _ = terminal_tab_id.split(":")
        await _wezterm(pid, "spawn", "--cwd", str(folder))
    elif terminal_tab_id and sys.platform == "win32":
        await _run("wt.exe", "-w", "0", "new-tab", "-d", str(folder), "--title", str(folder))
    elif shutil.which("wezterm"):
        subprocess.Popen(
            ["wezterm", "start", "--new-tab", "--cwd", str(folder)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}),
        )
    elif sys.platform == "win32":
        await _run("wt.exe", "-w", "0", "new-tab", "-d", str(folder), "--title", str(folder))
    else:
        raise RuntimeError("Install WezTerm to open a terminal from the dashboard.")
