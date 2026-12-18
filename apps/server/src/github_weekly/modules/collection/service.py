"""采集获取及校验阶段；正式快照事务由 snapshot 模块接入。"""
import asyncio
from dataclasses import dataclass

import httpx
import structlog

from github_weekly.infrastructure.github.trending import TrendingResponse, fetch_trending
from .parser import ParsedTrending, parse_trending

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ValidatedCollection:
    response: TrendingResponse
    parsed: ParsedTrending


async def collect_validated(task_id: str, period_id: str, attempt_id: str) -> ValidatedCollection:
    """执行单次获取与校验，不重试、不标记任务成功。

    Args:
        task_id: 持久化任务 ID。
        period_id: 实际启动所属周期。
        attempt_id: 本次执行 ID。

    Returns:
        可交给快照事务的有效采集结果。
    """
    with structlog.contextvars.bound_contextvars(task_id=task_id, period_id=period_id, attempt_id=attempt_id):
        try:
            async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
                response = await fetch_trending(client)
            parsed = await asyncio.to_thread(parse_trending, response.body)
        except Exception as exc:
            logger.warning("collection.validation_failed", module="collection", message="采集获取或校验失败",
                           error_type=type(exc).__name__)
            raise
        logger.info("collection.validated", module="collection", message="榜单校验完成，等待事务提交",
                    raw_count=parsed.raw_count, effective_count=len(parsed.items))
        return ValidatedCollection(response, parsed)
