"""采集 Worker 与持久化队列的连接。"""

import asyncio
import json
from typing import TYPE_CHECKING

import structlog

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import CollectionPeriods, TaskAttempts, Tasks
from github_weekly.infrastructure.github.trending import TrendingFetchError, TrendingResponse
from github_weekly.modules.collection.parser import TrendingValidationError
from github_weekly.modules.collection.service import archive_response, collect_validated
from github_weekly.modules.scheduler import policy
from github_weekly.shared.time import utc_ms

logger = structlog.get_logger(__name__)


async def execute_collection(database: Database, claim: "Claim") -> None:
    """执行单次采集，失败与取消均持久化，不在网络期间持有写锁。"""
    from github_weekly.modules.snapshot import commit_collection
    from github_weekly.modules.task import queue

    raw_id: str | None = None

    async def archive(response: TrendingResponse) -> None:
        nonlocal raw_id
        raw_id = await archive_response(database, claim.attempt_id, response)

    async def collect() -> None:
        async with asyncio.timeout(120):
            result = await collect_validated(
                claim.task_id, claim.period_id, claim.attempt_id, archive
            )
            if raw_id is None:
                raise ValueError("缺少原始响应")
            async with database.transaction(immediate=True) as session:
                await commit_collection(session, claim, result, raw_id, utc_ms())

    code = "INTERNAL_ERROR"
    retry_at: int | None = None
    status = "failed"
    shutting_down = False
    job = asyncio.create_task(collect())
    try:
        while not job.done():
            await asyncio.wait({job}, timeout=0.5)
            if job.done():
                break
            async with database.transaction() as session:
                task = await session.get(Tasks, claim.task_id)
                cancelled = task is not None and task.cancel_requested_at is not None
            if cancelled:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)
                status, code = "cancelled", "CANCELLED"
                break
        if status != "cancelled":
            await job
            return
    except TrendingFetchError as exc:
        code, retry_at = exc.code, exc.retry_at
    except TrendingValidationError:
        code = "INVALID_TRENDING_RESPONSE"
    except TimeoutError:
        code = "TIMEOUT"
    except asyncio.CancelledError:
        shutting_down = True
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        status, code = "interrupted", "INTERRUPTED"
    except Exception as exc:
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        logger.error(
            "collection.worker_failed",
            module="collection",
            message="采集执行异常",
            error_type=type(exc).__name__,
        )

    now = utc_ms()
    async with database.transaction(immediate=True) as session:
        task = await session.get(Tasks, claim.task_id)
        attempt = await session.get(TaskAttempts, claim.attempt_id)
        period = await session.get(CollectionPeriods, claim.period_id)
        if task and attempt and period and task.status == "running":
            if task.cancel_requested_at is not None:
                status, code = "cancelled", "CANCELLED"
            if retry_at is not None:
                payload = json.loads(task.payload_json)
                payload["retry_at"] = retry_at
                task.payload_json = json.dumps(payload)
            queue.finish(
                session,
                task,
                now,
                status,
                "采集未完成",
                attempt,
                code,
                max(0, now - attempt.started_at),
            )
            if status == "failed" and period.status == "pending" and attempt.budget_kind != "none":
                due = policy.retry_time(period, now, retry_at)
                period.next_retry_at = due
                if due is not None and not await queue.pending(session, period.id):
                    await queue.enqueue(
                        session, period, now, "retry", parent=task.id, available=due
                    )
    if shutting_down:
        raise asyncio.CancelledError


if TYPE_CHECKING:
    from github_weekly.modules.task.queue import Claim
