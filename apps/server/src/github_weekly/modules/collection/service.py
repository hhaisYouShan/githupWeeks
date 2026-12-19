"""采集获取及校验阶段；原始响应由 Worker 归档，正式快照另行提交。"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx
import structlog

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import CollectionRawData, TaskAttempts
from github_weekly.shared.time import new_id, utc_ms

from github_weekly.infrastructure.github.trending import (
    TRENDING_URL,
    REQUEST_TIMEOUT_SECONDS,
    TrendingFetchError,
    TrendingResponse,
    fetch_trending,
)

from .parser import ParsedTrending, TrendingValidationError, parse_trending

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ValidatedCollection:
    """通过解析校验的结果，持久化前不得视作成功。"""

    response: TrendingResponse
    parsed: ParsedTrending


async def collect_validated(
    task_id: str,
    period_id: str,
    attempt_id: str,
    on_response: Callable[[TrendingResponse], Awaitable[None]] | None = None,
) -> ValidatedCollection:
    """执行单次获取与校验，不重试、不标记任务成功。

    Args:
        task_id: 持久化任务 ID。
        period_id: 实际启动所属周期。
        attempt_id: 本次执行 ID。
        on_response: 解析前归档完整响应，含 HTTP 错误；只读采集检查时可省略。

    Returns:
        可交给快照事务的有效采集结果。
    """
    with structlog.contextvars.bound_contextvars(
        task_id=task_id, period_id=period_id, attempt_id=attempt_id
    ):
        try:
            async with httpx.AsyncClient(
                timeout=REQUEST_TIMEOUT_SECONDS, trust_env=False
            ) as client:
                response = await fetch_trending(client)
        except TrendingFetchError as exc:
            logger.warning(
                "collection.fetch_failed",
                module="collection",
                message="周榜请求失败",
                error_code=exc.code,
            )
            if on_response and exc.response is not None:
                await on_response(exc.response)
            raise
        if on_response:
            await on_response(response)
        try:
            parsed = await asyncio.to_thread(parse_trending, response.body)
        except TrendingValidationError:
            logger.warning(
                "collection.validation_failed", module="collection", message="周榜校验失败"
            )
            raise
        logger.info(
            "collection.validated",
            module="collection",
            message="榜单校验完成，等待事务提交",
            raw_count=parsed.raw_count,
            effective_count=len(parsed.items),
        )
        return ValidatedCollection(response, parsed)


async def archive_response(
    database: Database, attempt_id: str, response: TrendingResponse
) -> str:
    """在独立短事务中保存原始响应，解析失败时仍保留证据。

    Args:
        database: 当前应用数据库。
        attempt_id: 已持久化的执行尝试。
        response: HTTP 适配器返回的完整响应。

    Returns:
        原始响应记录 ID。
    """
    async with database.transaction(immediate=True) as session:
        attempt = await session.get(TaskAttempts, attempt_id)
        if attempt is None or attempt.status != "running":
            raise ValueError("采集尝试不存在或已结束")
        raw_id = str(new_id())
        session.add(
            CollectionRawData(
                id=raw_id,
                attempt_id=attempt_id,
                source_url=TRENDING_URL,
                http_status=response.status,
                content_type=response.content_type or None,
                content_encoding="identity",
                response_body=response.body,
                content_hash=response.content_hash,
                content_size=len(response.body),
                fetched_at=response.fetched_at,
                created_at=utc_ms(),
            )
        )
        attempt.fetched_at = response.fetched_at
        await session.flush()
    return raw_id
