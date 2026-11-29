import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from deskdash.config import ConfigError, load_config
from deskdash.context import Context, compose, normalize_app
from deskdash.providers import REGISTRY, Providers, provider
from deskdash.providers import github
from deskdash.providers.github import _html_url
from deskdash.render import fmt, render_screen
from deskdash.rules import select_screen
from deskdash.server import Dashboard

EXAMPLE = Path(__file__).resolve().parents[1] / "config.example.yaml"


async def test_github_repos_ranks_commit_dates_across_pages(monkeypatch):
    first_page = [{"full_name": f"owner/repo-{index}"} for index in range(100)]
    first_page[0]["pushed_at"] = "2026-11-20T12:00:00Z"
    newest = {"full_name": "owner/newest", "pushed_at": "2026-11-10T12:00:00Z"}

    async def get(session, settings, path, query, *, empty_status=None):
        if path == "/users/owner/repos":
            assert query["per_page"] == 100
            return first_page if query["page"] == 1 else [newest]
        assert query == {"per_page": 1}
        assert empty_status == 409
        if path == "/repos/owner/repo-1/commits":
            raise github._CommitAccessDenied("Missing Contents read access")
        dates = {
            "/repos/owner/repo-0/commits": "2026-10-01T12:00:00Z",
            "/repos/owner/newest/commits": "2026-11-01T12:00:00Z",
        }
        date = dates.get(path)
        return [{"commit": {"committer": {"date": date}}}] if date else []

    monkeypatch.setattr(github, "_get", get)
    items = await github.repos({"limit": 4}, {"user": "owner"}, None)

    assert [repo["full_name"] for repo in items[:2]] == ["owner/newest", "owner/repo-0"]
    assert len(items) == 4
    assert items[0]["committed_ago"]
    assert items[2]["committed_ago"] == "Commit date unavailable"
    assert items[3]["committed_ago"] == ""


def write(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


def test_example_config_is_valid():
    cfg = load_config(EXAMPLE)
    assert cfg.screens[-1]["id"] == "home"


@pytest.mark.parametrize("tab", [None, "matching"])
async def test_repo_terminal_dialog_uses_the_rendered_checkout(tmp_path, monkeypatch, tab):
    from deskdash import server

    config = write(tmp_path, """
        providers:
          github:
            repo_root: .
        screens:
          - id: github
            tiles:
              - source: github.repos
                tile: {label: "{name}", action: {open: "{html_url}"}}
    """)
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "demo project"
    checkout = tmp_path / "demo"
    (checkout / ".git").mkdir(parents=True)
    (checkout / "src").mkdir()
    folder.mkdir()
    calls = []
    messages = []

    async def fetch(source, params):
        return [{"name": "demo", "full_name": "owner/demo", "html_url": "https://github.com/owner/demo"}]

    async def tabs():
        return [
            {"id": "matching", "name": "PowerShell", "folder": str(checkout / "src")},
            {"id": "unrelated", "name": "PowerShell", "folder": str(folder)},
        ]

    async def open_terminal(path):
        calls.append(path)

    async def select_terminal(tab_id):
        calls.append(tab_id)

    class Socket:
        async def send_json(self, message):
            messages.append(message)

    monkeypatch.setattr(server, "list_tabs", tabs)
    monkeypatch.setattr(server, "open_tab", open_terminal)
    monkeypatch.setattr(server, "select_tab", select_terminal)
    dashboard = Dashboard(str(config))
    monkeypatch.setattr(dashboard.providers, "fetch", fetch)
    await dashboard.refresh()
    rendered = dashboard.payload["tiles"][0]
    assert rendered["repository"] == "owner/demo"
    ws, actions = Socket(), {}
    await dashboard._on_message(json.dumps({
        "type": "repo_terminals", "request": "dialog", "rev": dashboard.rev, "tile": rendered["id"],
    }), ws, actions)
    assert messages[-1]["folder"] == str(checkout)
    assert [item["id"] for item in messages[-1]["tabs"]] == ["matching"]
    action = {"type": "repo_terminal_action", "request": "dialog"}
    await dashboard._on_message(json.dumps({**action, "tab": "unrelated"}), ws, actions)
    assert messages[-1]["error"]
    assert calls == []
    if tab is not None:
        action["tab"] = tab
    await dashboard._on_message(json.dumps(action), ws, actions)
    await dashboard._on_message(json.dumps(action), ws, actions)
    assert messages[-1]["done"]
    assert calls == [tab if tab is not None else checkout]


@pytest.mark.parametrize("url,expected,captures", [
    ("https://github.com/mnboos/android-dashboard/pulls", "github-repo",
     {"owner": "mnboos", "repo": "android-dashboard"}),
    ("https://github.com/notifications", "github", {}),
    ("https://github.com/pulls/review-requested", "github", {}),
    ("https://example.com", "home", {}),
])
def test_example_github_rules(url, expected, captures):
    cfg = load_config(EXAMPLE)
    screen, caps = select_screen(cfg.screens, Context(app="firefox", url=url))
    assert screen["id"] == expected
    assert caps == captures


def test_example_app_rules():
    cfg = load_config(EXAMPLE)
    assert select_screen(cfg.screens, Context(app="code"))[0]["id"] == "code"
    assert select_screen(cfg.screens, Context(app="pycharm"))[0]["id"] == "code"
    assert select_screen(cfg.screens, Context(app="kitty"))[0]["id"] == "terminal"


@pytest.mark.parametrize("app,title,docs", [
    ("pycharm64", "example – main.py", ["Python docs"]),
    ("pycharm", "example – build.gradle.kts", ["Python docs"]),
    ("code", "example – README.md", []),
    ("idea64", "example – Main.kt", ["Kotlin docs"]),
    ("studio64", "example – MainActivity.kt", ["Kotlin docs", "Android docs"]),
])
async def test_example_coding_docs_follow_context(app, title, docs):
    class EmptyProviders:
        async def fetch(self, source, params):
            return []

    cfg = load_config(EXAMPLE)
    ctx = Context(app=app, title=title)
    screen, captures = select_screen(cfg.screens, ctx)
    payload, _ = await render_screen(screen, captures, ctx, EmptyProviders(), 3)

    assert payload["id"] == "code"
    assert [tile["label"] for tile in payload["tiles"]] == ["No reviews pending", *docs]


def test_pinned_screen_wins():
    cfg = load_config(EXAMPLE)
    screen, _ = select_screen(cfg.screens, Context(app="code"), pinned="terminal")
    assert screen["id"] == "terminal"


def test_env_expansion(tmp_path, monkeypatch):
    monkeypatch.setenv("MY_TOKEN", "s3cret")
    path = write(tmp_path, """
        server: { token: "${MY_TOKEN}", port: "${MISSING:-9000}" }
        screens: [ { id: a, tiles: [ { label: x } ] } ]
    """)
    cfg = load_config(path)
    assert cfg.token == "s3cret"
    assert cfg.port == 9000


@pytest.mark.parametrize("text,message", [
    ("screens: []", "non-empty"),
    ("screens: [ { id: a }, { id: a } ]", "duplicate"),
    ("screens: [ { id: a, when: { url: '(' } } ]", "invalid regex"),
    ("screens: [ { id: a, when: { foo: x } } ]", "unknown keys"),
    ("screens: [ { id: a, tiles: [ { color: red } ] } ]", "needs"),
])
def test_invalid_configs(tmp_path, text, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write(tmp_path, text))


def test_compose_only_uses_url_for_browsers():
    browsers = ["firefox", "chrome"]
    assert compose(("firefox", "GitHub"), "https://github.com", "", browsers).url == "https://github.com"
    assert compose(("code", "main.kt"), "https://github.com", "", browsers).url == ""
    assert compose(None, "https://github.com", "t", browsers) == Context("browser", "t", "https://github.com")


def test_normalize_app():
    assert normalize_app("C:\\Program Files\\Code.exe".replace("\\", "/")) == "code"
    assert normalize_app("firefox\n") == "firefox"


def test_fmt_is_forgiving():
    assert fmt("{a}-{missing}", {"a": 1}) == "1-"
    assert fmt({"x": ["{a}"]}, {"a": "y"}) == {"x": ["y"]}
    assert fmt("{unbalanced", {}) == "{unbalanced"


def test_notification_urls():
    assert _html_url("https://api.github.com/repos/o/r/pulls/12", "") == "https://github.com/o/r/pull/12"
    assert _html_url("https://api.github.com/repos/o/r/issues/3", "") == "https://github.com/o/r/issues/3"
    assert _html_url("https://api.github.com/repos/o/r/releases/99", "") == "https://github.com/o/r/releases"
    assert _html_url(None, "https://github.com/o/r") == "https://github.com/o/r"


@provider("test.items")
async def _items(params, settings, session):
    return [{"name": f"item{i}", "n": i} for i in range(int(params.get("count", 5)))]


@provider("test.broken")
async def _broken(params, settings, session):
    raise RuntimeError("boom")


async def test_render_with_sources(tmp_path):
    path = write(tmp_path, """
        screens:
          - id: repo
            title: "{owner}/{repo}"
            when: { url: 'github\\.com/(?P<owner>\\w+)/(?P<repo>\\w+)' }
            tiles:
              - { icon: "🔀", label: PRs, action: { open: "https://github.com/{owner}/{repo}/pulls" } }
              - { label: only in firefox, when: { app: firefox } }
              - source: test.items
                params: { count: 4 }
                limit: 2
                tile: { label: "{name}", sublabel: "{repo} {n}", span: 2, action: { open: "x/{name}" } }
              - source: test.broken
              - { label: no action }
    """)
    cfg = load_config(path)
    ctx = Context(app="chrome", url="https://github.com/foo/bar")
    screen, caps = select_screen(cfg.screens, ctx)
    providers = Providers({})
    payload, actions = await render_screen(screen, caps, ctx, providers, 3)
    await providers.close()

    assert payload["title"] == "foo/bar"
    labels = [t["label"] for t in payload["tiles"]]
    assert labels == ["PRs", "item0", "item1", "test.broken", "no action"]
    assert payload["tiles"][1] == {"id": "2.0", "label": "item0", "sublabel": "bar 0",
                                   "span": 2, "enabled": True}
    assert actions == {"0": {"open": "https://github.com/foo/bar/pulls"},
                       "2.0": {"open": "x/item0"}, "2.1": {"open": "x/item1"}}
    assert payload["tiles"][3]["enabled"] is False and "boom" in payload["tiles"][3]["sublabel"]
    json.dumps(payload)  # must be serializable


async def test_provider_cache():
    calls = []

    @provider("test.counting")
    async def counting(params, settings, session):
        calls.append(1)
        return [{"n": len(calls)}]

    providers = Providers({})
    assert await providers.fetch("test.counting", {}) == [{"n": 1}]
    assert await providers.fetch("test.counting", {}) == [{"n": 1}]
    providers.invalidate()
    assert await providers.fetch("test.counting", {}) == [{"n": 2}]
    await providers.close()
    REGISTRY.pop("test.counting")


async def test_command_provider():
    providers = Providers({})
    args = [sys.executable, "-c", "import json; print(json.dumps([dict(name='a'), 3]))"]
    if sys.platform == "win32":
        command = subprocess.list2cmdline(args)
    else:
        from shlex import join

        command = join(args)
    try:
        items = await providers.fetch("command", {"run": command})
    finally:
        await providers.close()
    assert items == [{"name": "a"}, {"value": 3}]


async def test_terminal_refresh_and_tab_selection(monkeypatch, tmp_path):
    from deskdash import actions
    from deskdash.providers import terminal

    tabs = [{"id": f"1:2/{i}", "name": "PowerShell", "detail": f"Window 1 · Tab {i}"}
            for i in range(10)]
    tabs[0]["folder"] = str(tmp_path)
    selected = []
    opened = []

    async def list_tabs():
        return tabs

    async def select_tab(tab_id):
        selected.append(tab_id)

    async def open_tab(folder, tab_id):
        opened.append((folder, tab_id))

    monkeypatch.setattr(terminal, "list_tabs", list_tabs)
    monkeypatch.setattr(actions, "select_tab", select_tab)
    monkeypatch.setattr(actions, "open_tab", open_tab)
    dashboard = Dashboard(str(EXAMPLE))
    try:
        await dashboard.pin("terminal")
        first_rev = dashboard.rev
        assert len(dashboard.payload["tiles"]) == 10
        first_tile, second_tile, *_ = dashboard.payload["tiles"]
        assert first_tile["folder"] == str(tmp_path)
        assert "newTerminalAction" not in second_tile
        tabs[0]["id"] = "1:2/10"
        dashboard.providers.invalidate()
        await dashboard.refresh()
        assert dashboard.rev > first_rev
        for rev in (first_rev, dashboard.rev):
            await dashboard._on_message(json.dumps({"type": "press", "rev": rev, "tile": "0.0"}))
        assert selected == ["1:2/0", "1:2/10"]
        await dashboard._on_message(json.dumps({
            "type": "press", "rev": first_rev, "tile": first_tile["newTerminalAction"],
        }))
        assert opened == [(tmp_path, "1:2/0")]
    finally:
        await dashboard.providers.close()


async def test_wezterm_tabs_group_panes_and_activate_by_id(monkeypatch):
    from deskdash import terminal

    calls = []

    async def run(*args, env=None):
        calls.append(args)
        assert "WEZTERM_PANE" not in env
        assert env["WEZTERM_UNIX_SOCKET"].endswith("gui-sock-123")
        if args[3] == "list-clients":
            return json.dumps([{"pid": 123, "focused_pane_id": 3}])
        return json.dumps([
            {"window_id": 0, "tab_id": 2, "pane_id": 8, "title": "Split", "is_active": False,
             "cwd": "file:///other"},
            {"window_id": 0, "tab_id": 2, "pane_id": 9, "title": "Active pane", "is_active": True,
             "cwd": "file://localhost/C:/Projects/My%20Project/"},
            {"window_id": 1, "tab_id": 7, "pane_id": 3, "title": "Other tab"},
        ])

    monkeypatch.setenv("WEZTERM_PANE", "1")
    monkeypatch.setenv("WEZTERM_UNIX_SOCKET", "stale")
    monkeypatch.setattr(terminal, "_run", run)
    monkeypatch.setattr(terminal, "_last_access", {})
    monkeypatch.setattr(terminal, "_focused_tabs", {})
    tabs = await terminal._wezterm_tabs("123")
    assert [tab["name"] for tab in tabs] == ["Active pane", "Other tab"]
    assert [tab["folder"] for tab in tabs] == [r"c:\projects\my project", ""]
    await terminal.select_tab(tabs[0]["id"])
    assert sorted(terminal._last_access, key=terminal._last_access.get, reverse=True) == [
        tabs[0]["id"], tabs[1]["id"],
    ]
    assert calls == [
        ("wezterm", "cli", "--no-auto-start", "list", "--format", "json"),
        ("wezterm", "cli", "--no-auto-start", "list-clients", "--format", "json"),
        ("wezterm", "cli", "--no-auto-start", "activate-tab", "--tab-id", "2"),
    ]
