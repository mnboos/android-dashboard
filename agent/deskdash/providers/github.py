"""GitHub providers: repos, starred repos, issue/PR searches and notifications."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import aiohttp

from . import ProviderError, provider

API = "https://api.github.com"


def ago(timestamp: str | None) -> str:
    if not timestamp:
        return ""
    then = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    seconds = max(0, int((datetime.now(timezone.utc) - then).total_seconds()))
    for unit, size in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return f"{seconds // size}{unit} ago"
    return "just now"


async def _get(session: aiohttp.ClientSession, settings: dict[str, Any], path: str,
               query: dict[str, Any]) -> Any:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = settings.get("token")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    base = str(settings.get("api_url", API)).rstrip("/")
    async with session.get(base + path, params={k: str(v) for k, v in query.items()},
                           headers=headers) as resp:
        if resp.status >= 400:
            body = await resp.text()
            raise ProviderError(f"GitHub {resp.status}: {body[:160]}")
        return await resp.json()


def _owner_path(settings: dict[str, Any], params: dict[str, Any], kind: str) -> str:
    user = params.get("user") or (None if settings.get("token") else settings.get("user"))
    if user:
        return f"/users/{user}/{kind}"
    if not settings.get("token"):
        raise ProviderError("set providers.github.token (or providers.github.user for public data)")
    return f"/user/{kind}"


def _repo(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": r.get("name", ""),
        "full_name": r.get("full_name", ""),
        "owner": (r.get("owner") or {}).get("login", ""),
        "description": r.get("description") or "",
        "html_url": r.get("html_url", ""),
        "language": r.get("language") or "",
        "stars": r.get("stargazers_count", 0),
        "open_issues": r.get("open_issues_count", 0),
        "private": r.get("private", False),
        "visibility": "🔒" if r.get("private") else "",
        "pushed_ago": ago(r.get("pushed_at")),
        "updated_ago": ago(r.get("updated_at")),
    }


@provider("github.repos")
async def repos(params: dict[str, Any], settings: dict[str, Any],
                session: aiohttp.ClientSession) -> list[dict[str, Any]]:
    """Your repositories, by default the most recently pushed first."""
    query: dict[str, Any] = {"sort": params.get("sort", "pushed"), "per_page": params.get("limit", 30)}
    if params.get("affiliation"):
        query["affiliation"] = params["affiliation"]
    data = await _get(session, settings, _owner_path(settings, params, "repos"), query)
    return [_repo(r) for r in data]


@provider("github.starred")
async def starred(params: dict[str, Any], settings: dict[str, Any],
                  session: aiohttp.ClientSession) -> list[dict[str, Any]]:
    query = {"sort": params.get("sort", "updated"), "per_page": params.get("limit", 30)}
    data = await _get(session, settings, _owner_path(settings, params, "starred"), query)
    return [_repo(r) for r in data]


@provider("github.search")
async def search(params: dict[str, Any], settings: dict[str, Any],
                 session: aiohttp.ClientSession) -> list[dict[str, Any]]:
    """Issue/PR search, e.g. ``query: "is:pr is:open review-requested:@me"``."""
    q = params.get("query") or "is:open is:pr author:@me"
    data = await _get(session, settings, "/search/issues",
                      {"q": q, "sort": params.get("sort", "updated"), "per_page": params.get("limit", 30)})
    items = []
    for it in data.get("items", []):
        repo = "/".join(urlparse(it.get("repository_url", "")).path.split("/")[-2:])
        items.append({
            "title": it.get("title", ""),
            "number": it.get("number", 0),
            "repo": repo,
            "repo_name": repo.split("/")[-1],
            "html_url": it.get("html_url", ""),
            "user": (it.get("user") or {}).get("login", ""),
            "comments": it.get("comments", 0),
            "is_pr": "pull_request" in it,
            "kind": "PR" if "pull_request" in it else "Issue",
            "updated_ago": ago(it.get("updated_at")),
        })
    return items


def _html_url(api_url: str | None, repo_html: str) -> str:
    """Translate a notification's API subject URL to the matching web page."""
    if not api_url:
        return repo_html
    parts = urlparse(api_url).path.strip("/").split("/")  # repos/o/r/pulls/12
    if len(parts) >= 4 and parts[0] == "repos" and parts[3] == "releases":
        return f"https://github.com/{parts[1]}/{parts[2]}/releases"
    if len(parts) >= 5 and parts[0] == "repos":
        kind = {"pulls": "pull", "issues": "issues", "commits": "commit"}.get(parts[3], parts[3])
        return f"https://github.com/{parts[1]}/{parts[2]}/{kind}/{parts[4]}"
    return repo_html


@provider("github.notifications")
async def notifications(params: dict[str, Any], settings: dict[str, Any],
                        session: aiohttp.ClientSession) -> list[dict[str, Any]]:
    if not settings.get("token"):
        raise ProviderError("github.notifications needs providers.github.token")
    data = await _get(session, settings, "/notifications",
                      {"all": str(params.get("all", False)).lower(), "per_page": params.get("limit", 30)})
    items = []
    for n in data:
        repo = n.get("repository") or {}
        subject = n.get("subject") or {}
        items.append({
            "title": subject.get("title", ""),
            "type": subject.get("type", ""),
            "reason": n.get("reason", "").replace("_", " "),
            "repo": repo.get("full_name", ""),
            "repo_name": repo.get("name", ""),
            "html_url": _html_url(subject.get("url"), repo.get("html_url", "https://github.com/notifications")),
            "updated_ago": ago(n.get("updated_at")),
        })
    return items
