"""通过 GitHub REST API 获取项目资料及默认分支 README。"""

import asyncio
import re
from base64 import b64decode
from dataclasses import dataclass
from urllib.parse import unquote

import httpx

from .trending import REQUEST_TIMEOUT_SECONDS


@dataclass(frozen=True)
class ReadmeFile:
    content: str
    path: str
    branch: str
    source_url: str


class GitHubFetchError(Exception):
    def __init__(self, status: str, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


async def _get(
    client: httpx.AsyncClient, path: str, token: str | None, *, raw: bool = False
) -> httpx.Response:
    headers = {
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
        "User-Agent": "GitHub-Weekly",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            response = await client.get(
                f"https://api.github.com/repos/{path}", headers=headers, follow_redirects=False
            )
            # 仓库改名时，凭证仅可随请求跳转到 GitHub 自己的仓库 ID 地址。
            location = response.headers.get("Location", "")
            if response.status_code == 301 and re.fullmatch(
                r"https://api\.github\.com/repositories/[0-9]+", location
            ):
                response = await client.get(location, headers=headers, follow_redirects=False)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise GitHubFetchError("failed", "UPSTREAM_TIMEOUT") from exc
    except httpx.RequestError as exc:
        raise GitHubFetchError("failed", "UPSTREAM_UNAVAILABLE") from exc

    status = response.status_code
    if status == 429 or (
        status == 403
        and (
            "Retry-After" in response.headers
            or response.headers.get("X-RateLimit-Remaining") == "0"
            or b"rate limit" in response.content.lower()
        )
    ):
        raise GitHubFetchError("rate_limited", "RATE_LIMITED")
    if status in (401, 403):
        raise GitHubFetchError("inaccessible", "UPSTREAM_FORBIDDEN")
    if status not in (200, 404):
        raise GitHubFetchError("failed", "UPSTREAM_HTTP_ERROR")
    return response


def _object(response: httpx.Response) -> dict[str, object]:
    try:
        data = response.json()
    except ValueError as exc:
        raise GitHubFetchError("failed", "INVALID_GITHUB_RESPONSE") from exc
    if not isinstance(data, dict):
        raise GitHubFetchError("failed", "INVALID_GITHUB_RESPONSE")
    return data


async def fetch_metadata(
    client: httpx.AsyncClient, full_name: str, token: str | None
) -> dict[str, object]:
    response = await _get(client, full_name, token)
    if response.status_code == 404:
        raise GitHubFetchError("inaccessible", "REPOSITORY_NOT_FOUND")
    return _object(response)


async def fetch_readme(client: httpx.AsyncClient, full_name: str, token: str | None) -> ReadmeFile:
    endpoint = f"{full_name}/readme"
    response = await _get(client, endpoint, token)
    if response.status_code == 404:
        # 仅在确认公开仓库仍可访问时，才将旧 README 标为历史内容。
        repo = await fetch_metadata(client, full_name, token)
        if type(repo.get("id")) is int and not repo.get("private"):
            raise GitHubFetchError("not_found", "README_NOT_FOUND")
        raise GitHubFetchError("inaccessible", "UPSTREAM_FORBIDDEN")

    data = _object(response)
    path, url = data.get("path"), data.get("html_url")
    if not isinstance(path, str) or not path or not isinstance(url, str):
        raise GitHubFetchError("failed", "INVALID_README_RESPONSE")
    # 文件可能在 docs/ 下，分支名本身也可包含斜杠。
    match = re.fullmatch(
        rf"https://github\.com/{re.escape(full_name)}/blob/(.+)/{re.escape(path)}",
        unquote(url),
        re.I,
    )
    if not match:
        raise GitHubFetchError("failed", "INVALID_README_RESPONSE")
    try:
        encoded = data.get("content")
        if data.get("encoding") == "base64" and isinstance(encoded, str):
            body = b64decode("".join(encoded.split()), validate=True)
        elif data.get("encoding") == "none":
            # 大文件只返回元数据，再向同一端点请求原文。
            raw = await _get(client, endpoint, token, raw=True)
            if raw.status_code != 200:
                raise GitHubFetchError("failed", "UPSTREAM_HTTP_ERROR")
            body = raw.content
        else:
            raise ValueError
        content = body.decode("utf-8-sig")
        if not content.strip():
            raise ValueError
    except ValueError as exc:
        raise GitHubFetchError("failed", "INVALID_README_RESPONSE") from exc
    return ReadmeFile(content, path, match[1], url)
