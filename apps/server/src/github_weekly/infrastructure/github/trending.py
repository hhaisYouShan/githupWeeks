"""GitHub 官方周榜 HTTP 适配器；不隐式重试，不发送用户密钥。"""

import asyncio
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from hashlib import sha256
from time import monotonic

import httpx
import structlog

from github_weekly.shared.time import utc_ms

logger = structlog.get_logger(__name__)
TRENDING_URL = "https://github.com/trending?since=weekly"
REQUEST_TIMEOUT_SECONDS = 30
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


@dataclass(frozen=True)
class TrendingResponse:
    """完整响应正文及非敏感元数据，获取时间与提交时间分开记录。"""

    body: bytes
    fetched_at: int
    content_type: str
    content_hash: str
    status: int


def _retry_time(after: str | None, reset: str | None, now: int) -> int | None:
    """DEC-48：秒数相对获取时间，HTTP 日期和 GitHub 重置时间为绝对时间。"""
    times: list[int] = []
    if reset and reset.isdecimal() and len(reset) <= 12:
        times.append(int(reset) * 1000)
    if after:
        if after.isdecimal() and len(after) <= 12:
            times.append(now + int(after) * 1000)
        else:
            try:
                date = parsedate_to_datetime(after)
                if date.tzinfo is not None:
                    times.append(int(date.timestamp() * 1000))
            except (ValueError, OverflowError, TypeError):
                logger.warning(
                    "collection.invalid_retry_after", module="collection", message="无效限流时间"
                )
    return max(times, default=None)


class TrendingFetchError(Exception):
    """带完整失败响应和最早重试时间的请求错误，网络中断时无响应。"""

    def __init__(
        self,
        code: str,
        message: str,
        retry_after: str | None = None,
        *,
        response: TrendingResponse | None = None,
        reset: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.response = response
        self.retry_after = retry_after
        self.retry_at = _retry_time(
            retry_after, reset, response.fetched_at if response else utc_ms()
        )


async def fetch_trending(client: httpx.AsyncClient) -> TrendingResponse:
    """获取官方周榜；30 秒为完整请求上限，重试由调度器决定。

    Args:
        client: 不含用户凭据的专用 HTTP 客户端。

    Returns:
        原始响应正文及校验所需元数据。

    Raises:
        TrendingFetchError: 请求失败、限流或响应不符合约束。
    """
    start = monotonic()
    logger.info("collection.fetch_started", module="collection", message="获取官方周榜")
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
            async with client.stream(
                "GET",
                TRENDING_URL,
                follow_redirects=False,
                headers={"Accept": "text/html", "Accept-Encoding": "identity"},
            ) as response:
                # 请求明文传输，拒绝意外的压缩内容，避免解码时绕过内存限制。
                headers = response.headers
                if headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise TrendingFetchError("INVALID_TRENDING_RESPONSE", "响应编码不符合约束")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                        raise TrendingFetchError(
                            "INVALID_TRENDING_RESPONSE", "响应超过安全大小限制"
                        )
                    body.extend(chunk)
                result = TrendingResponse(
                    bytes(body),
                    utc_ms(),
                    headers.get("Content-Type", ""),
                    sha256(body).hexdigest(),
                    response.status_code,
                )
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise TrendingFetchError("UPSTREAM_TIMEOUT", "周榜请求超时") from exc
    except httpx.RequestError as exc:
        raise TrendingFetchError("UPSTREAM_UNAVAILABLE", "周榜网络请求失败") from exc

    after = headers.get("Retry-After")
    if result.status == 429 or (
        result.status == 403
        and (after or headers.get("X-RateLimit-Remaining") == "0" or b"rate limit" in body.lower())
    ):
        raise TrendingFetchError(
            "RATE_LIMITED",
            "GitHub 限流",
            after,
            response=result,
            reset=headers.get("X-RateLimit-Reset"),
        )
    if result.status in {401, 403}:
        raise TrendingFetchError("UPSTREAM_FORBIDDEN", "GitHub 拒绝访问", response=result)
    if result.status != 200:
        raise TrendingFetchError("UPSTREAM_HTTP_ERROR", "GitHub 返回非成功状态", response=result)
    if result.content_type.partition(";")[0].strip().lower() != "text/html":
        raise TrendingFetchError("INVALID_TRENDING_RESPONSE", "响应不是 HTML", response=result)
    logger.info(
        "collection.fetched",
        module="collection",
        message="周榜响应获取完成，尚未提交快照",
        duration_ms=round((monotonic() - start) * 1000),
        content_size=len(result.body),
    )
    return result
