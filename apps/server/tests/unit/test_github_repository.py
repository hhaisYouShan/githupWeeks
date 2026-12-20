import httpx
import pytest

from github_weekly.infrastructure.github.repository import (
    GitHubFetchError,
    fetch_metadata,
    fetch_readme,
)


@pytest.mark.parametrize("large", [False, True])
async def test_readme_default_branch_and_raw_fallback(large: bool) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.github.com/repos/org/repo/readme"
        assert request.headers["Authorization"] == "Bearer test"
        if request.headers["Accept"] == "application/vnd.github.raw+json":
            assert large
            return httpx.Response(200, content=b"# Test")
        return httpx.Response(
            200,
            json={
                "html_url": "https://github.com/Org/Repo/blob/release/v1/docs/README.md",
                "path": "docs/README.md",
                "encoding": "none" if large else "base64",
                "content": "" if large else "IyBU\nZXN0\n",
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        file = await fetch_readme(client, "org/repo", "test")
    assert (file.content, file.path, file.branch) == ("# Test", "docs/README.md", "release/v1")


@pytest.mark.parametrize("content", ["", "invalid!"])
async def test_reject_empty_or_corrupt_readme(content: str) -> None:
    data = {
        "html_url": "https://github.com/org/repo/blob/main/README.md",
        "path": "README.md",
        "encoding": "base64",
        "content": content,
    }
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=data))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(GitHubFetchError, match="INVALID_README_RESPONSE"):
            await fetch_readme(client, "org/repo", None)


@pytest.mark.parametrize(
    ("status", "expected"), [(200, "not_found"), (404, "inaccessible"), (429, "rate_limited")]
)
async def test_readme_missing_or_inaccessible(status: int, expected: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "Authorization" not in request.headers
        if request.url.path.endswith("/readme"):
            return httpx.Response(404)
        return httpx.Response(status, json={"id": 1, "private": False})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(GitHubFetchError) as error:
            await fetch_readme(client, "org/repo", None)
    assert error.value.status == expected


async def test_no_token_forwarding() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.github.com"
        return httpx.Response(301, headers={"Location": "https://example.org/repositories/1"})

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler), follow_redirects=True
    ) as client:
        with pytest.raises(GitHubFetchError) as error:
            await fetch_metadata(client, "org/repo", "sensitive")
    assert "sensitive" not in str(error.value)
