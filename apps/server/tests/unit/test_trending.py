"""DEC-35/48：固定 HTML 样本验证缺字段、重复、异常及限流。"""

import httpx
import pytest

from github_weekly.infrastructure.github import trending
from github_weekly.infrastructure.github.trending import (
    TRENDING_URL,
    TrendingFetchError,
    fetch_trending,
)
from github_weekly.modules.collection import service
from github_weekly.modules.collection.parser import TrendingValidationError, parse_trending


def test_duplicate_and_unknown() -> None:
    html = b'<article class="Box-row"><h2><a href="/org/repo">repo</a></h2></article>' * 2
    result = parse_trending(html)
    assert result.raw_count == result.parsed_count == 2
    assert len(result.items) == 1
    assert result.items[0].rank == 1
    assert result.items[0].stars_total is None


def test_bad_row_rejects_whole_list() -> None:
    with pytest.raises(TrendingValidationError):
        parse_trending(
            b'<article class="Box-row"><h2><a href="/org/repo">repo</a></h2></article>'
            b'<article class="Box-row"></article>'
        )


def test_empty() -> None:
    with pytest.raises(TrendingValidationError):
        parse_trending(b"<html>Sign in</html>")


async def test_rate_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == TRENDING_URL
        return httpx.Response(429, headers={"Retry-After": "60"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TrendingFetchError) as error:
            await fetch_trending(client)
        assert error.value.code == "RATE_LIMITED"
        assert error.value.retry_after == "60"


def test_metrics_and_duplicate_ranks() -> None:
    """DEC-35/79：保留原始顺序、首个指标与空缺排名，未知不填零。"""
    result = parse_trending(b"""
        <article class="Box-row"><h2><a href="/Org/Repo">Repo</a></h2>
        <p>First project</p><span itemprop="programmingLanguage">Python</span>
        <a href="/Org/Repo/stargazers">12,345</a><a href="/Org/Repo/forks">0</a>
        <span class="d-inline-block float-sm-right">1,234 stars this week</span></article>
        <article class="Box-row"><h2><a href="/org/repo">repo</a></h2></article>
        <article class="Box-row"><h2><a href="/org/second">second</a></h2>
        <a href="/org/second/stargazers">1.2k</a><a href="/org/second/forks">-1</a>
        <span class="d-inline-block float-sm-right">1 star this week</span></article>
    """)
    first, second = result.items
    assert result.raw_count == result.parsed_count == 3
    assert [first.rank, second.rank] == [1, 3]
    assert first.full_name == "Org/Repo" and first.url == "https://github.com/Org/Repo"
    assert first.language == "Python" and first.description == "First project"
    assert (first.stars_total, first.forks_total, first.stars_period) == (12345, 0, 1234)
    assert (second.stars_total, second.forks_total, second.stars_period) == (None, None, 1)


@pytest.mark.parametrize("href", ["//other/org/repo", "///org/repo", "/../repo", "/a/b?x"])
def test_invalid_identity(href: str) -> None:
    """地址不唯一或不可信时整份榜单作废。"""
    with pytest.raises(TrendingValidationError):
        parse_trending(f'<article class="Box-row"><h2><a href="{href}"/></h2></article>'.encode())


@pytest.mark.parametrize(
    "fragment",
    [
        b"<article><h2>other</h2></article>",
        b"<title>Sign in to GitHub</title>",
        b"<title>Too many requests</title>",
    ],
)
def test_partial_markup_or_error_page(fragment: bytes) -> None:
    """异常页即使含可解析项目、部分项目结构已变化也不能提交。"""
    with pytest.raises(TrendingValidationError):
        parse_trending(fragment + b'<article class="Box-row"><h2><a href="/abc/x"/></h2></article>')


@pytest.mark.parametrize(
    ("status", "headers", "expected"),
    [
        (429, {"Retry-After": "60"}, 61000),
        (403, {"Retry-After": "Thu, 01 Jan 1970 00:02:00 GMT"}, 120000),
        (403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "123"}, 123000),
        (429, {"Retry-After": "invalid", "X-RateLimit-Reset": "123"}, 123000),
        (429, {"Retry-After": "unsupported"}, None),
    ],
)
async def test_retry_time(
    status: int, headers: dict[str, str], expected: int | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DEC-48：限流的绝对时间交给调度器与周期边界比较。"""
    monkeypatch.setattr(trending, "utc_ms", lambda: 1000)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _: httpx.Response(status, headers=headers))
    ) as client:
        with pytest.raises(TrendingFetchError) as error:
            await fetch_trending(client)
        assert error.value.code == "RATE_LIMITED"
        assert error.value.retry_at == expected


@pytest.mark.parametrize(
    ("status", "content_type", "body", "code"),
    [
        (302, "text/html", b"no", "UPSTREAM_HTTP_ERROR"),
        (403, "text/html", b"no", "UPSTREAM_FORBIDDEN"),
        (200, "text/html-bad", b"no", "INVALID_TRENDING_RESPONSE"),
        (200, "text/html", b"bad", "INVALID_TRENDING_RESPONSE"),
    ],
)
async def test_response_limits(
    status: int, content_type: str, body: bytes, code: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """响应不跟随重定向，精确校验 MIME，读取前检查累计大小。"""
    monkeypatch.setattr(trending, "MAX_RESPONSE_BYTES", 2)

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == TRENDING_URL
        return httpx.Response(
            status,
            headers={"Content-Type": content_type, "Location": "https://other.example/"},
            content=body,
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TrendingFetchError) as error:
            await fetch_trending(client)
        assert error.value.code == code


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (httpx.ReadTimeout("timeout"), "UPSTREAM_TIMEOUT"),
        (httpx.ConnectError("network"), "UPSTREAM_UNAVAILABLE"),
    ],
)
async def test_transport_failure(exc: httpx.RequestError, code: str) -> None:
    """请求适配器只分类一次失败，不隐式重试。"""
    requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        raise exc

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TrendingFetchError) as error:
            await fetch_trending(client)
        assert error.value.code == code and requests == 1


@pytest.mark.parametrize(
    ("status", "body", "failure"),
    [
        (429, b"rate limited", TrendingFetchError),
        (200, b"login", TrendingValidationError),
    ],
)
async def test_archive_complete_failure(
    status: int, body: bytes, failure: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    """获得完整响应才留档，异常响应不能通过校验。"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"Content-Type": "text/html"}, content=body)

    async def request_once(client: httpx.AsyncClient) -> trending.TrendingResponse:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as fake:
            return await fetch_trending(fake)

    received: list[bytes] = []

    async def archive(response: trending.TrendingResponse) -> None:
        received.append(response.body)

    monkeypatch.setattr(service, "fetch_trending", request_once)
    with pytest.raises(failure):
        await service.collect_validated("task", "period", "attempt", archive)
    assert received == [body]
