import json
import textwrap
from pathlib import Path

import pytest

from deskdash.config import ConfigError, load_config
from deskdash.context import Context, compose, normalize_app
from deskdash.providers import REGISTRY, Providers, provider
from deskdash.providers.github import _html_url
from deskdash.render import fmt, render_screen
from deskdash.rules import select_screen

EXAMPLE = Path(__file__).resolve().parents[1] / "config.example.yaml"


def write(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(textwrap.dedent(text))
    return path


def test_example_config_is_valid():
    cfg = load_config(EXAMPLE)
    assert cfg.screens[-1]["id"] == "home"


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
    items = await providers.fetch("command", {"run": "echo '[{\"name\": \"a\"}, 3]'"})
    await providers.close()
    assert items == [{"name": "a"}, {"value": 3}]
