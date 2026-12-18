"""GitHub 官方周榜 HTTP 适配器；不隐式重试，不发送用户密钥。"""
import asyncio
from dataclasses import dataclass
from hashlib import sha256
from time import monotonic

import httpx
import structlog

from github_weekly.shared.time import utc_ms

logger = structlog.get_logger(__name__)
TRENDING_URL = "https://github.com/trending?since=weekly"
REQUEST_TIMEOUT_SECONDS = 30
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


class TrendingFetchError(Exception):
    """网络、限流及响应异常的稳定分类。"""

    def __init__(self, code: str, message: str, retry_after: str | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


@dataclass(frozen=True)
class TrendingResponse:
    body: bytes
    fetched_at: int
    content_type: str
    content_hash: str
    status: int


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
            async with client.stream("GET", TRENDING_URL, follow_redirects=False,
                                     headers={"Accept": "text/html", "Accept-Encoding": "identity"}) as response:
                if response.status_code == 429 or (response.status_code == 403 and response.headers.get("Retry-After")):
                    raise TrendingFetchError("RATE_LIMITED", "GitHub 限流", response.headers.get("Retry-After"))
                if response.status_code != 200:
                    raise TrendingFetchError("UPSTREAM_HTTP_ERROR", "GitHub 返回非成功状态")
                content_type = response.headers.get("Content-Type", "")
                if "text/html" not in content_type.lower():
                    raise TrendingFetchError("INVALID_TRENDING_RESPONSE", "响应不是 HTML")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise TrendingFetchError("INVALID_TRENDING_RESPONSE", "响应超过安全大小限制")
                raw = bytes(body)
                result = TrendingResponse(raw, utc_ms(), content_type, sha256(raw).hexdigest(), response.status_code)
    except (TimeoutError, httpx.TimeoutException) as exc:
        raise TrendingFetchError("UPSTREAM_TIMEOUT", "周榜请求超时") from exc
    except httpx.RequestError as exc:
        raise TrendingFetchError("UPSTREAM_UNAVAILABLE", "周榜网络请求失败") from exc
    logger.info("collection.fetched", module="collection", message="周榜响应获取完成，尚未提交快照",
                duration_ms=round((monotonic() - start) * 1000), content_size=len(result.body))
    return result
