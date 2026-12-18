"""DEC-35/48：固定 HTML 样本验证缺字段、重复、异常及限流。"""
import httpx
import pytest
from github_weekly.modules.collection.parser import parse_trending, TrendingValidationError
from github_weekly.infrastructure.github.trending import fetch_trending, TrendingFetchError, TRENDING_URL


def test_duplicate_and_unknown() -> None:
    html = b'<article class="Box-row"><h2><a href="/org/repo">repo</a></h2></article>' * 2
    result = parse_trending(html)
    assert result.raw_count == result.parsed_count == 2
    assert len(result.items) == 1
    assert result.items[0].rank == 1
    assert result.items[0].stars_total is None


def test_bad_row_rejects_whole_list() -> None:
    with pytest.raises(TrendingValidationError):
        parse_trending(b'<article class="Box-row"><h2><a href="/org/repo">repo</a></h2></article><article class="Box-row"></article>')


def test_empty() -> None:
    with pytest.raises(TrendingValidationError):
        parse_trending(b'<html>Sign in</html>')


async def test_rate_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == TRENDING_URL
        return httpx.Response(429, headers={"Retry-After": "60"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(TrendingFetchError) as error:
            await fetch_trending(client)
        assert error.value.code == "RATE_LIMITED"
        assert error.value.retry_after == "60"
