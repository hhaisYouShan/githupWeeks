"""复用任务表处理项目资料和 README，手动刷新无需等待整批周榜。"""

import asyncio
from uuid import UUID

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.bootstrap.runtime import Runtime
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    Repositories,
    RepositoryReadmes,
    TaskAttempts,
    Tasks,
)
from github_weekly.infrastructure.github import repository as github
from github_weekly.infrastructure.github.trending import REQUEST_TIMEOUT_SECONDS
from github_weekly.modules.repository.enrichment import save_metadata, save_readme
from github_weekly.modules.scheduler import policy
from github_weekly.modules.settings.github_service import SettingsService
from github_weekly.modules.settings.model_service import ModelService
from github_weekly.modules.task import queue
from github_weekly.shared.time import new_id, utc_ms

GITHUB_KINDS = ("metadata_refresh", "readme_refresh")
KINDS = (*GITHUB_KINDS, "introduction_generate")
MANUAL_README = (Tasks.task_type == "readme_refresh") & (Tasks.trigger_type != "post_collection")
IDENTITY_MERGE_RETRY_SECONDS = (
    5,
    10,
    20,
    30,
    60,
    60,
    60,
    60,
)
logger = structlog.get_logger(__name__)


def latest(kind: str):
    """失败重试后，概览和重试入口只看每个项目最后一次任务。"""
    ranked = (
        select(
            Tasks.id,
            func.row_number()
            .over(
                partition_by=Tasks.repository_id,
                order_by=(Tasks.created_at.desc(), Tasks.id.desc()),
            )
            .label("position"),
        )
        .where(Tasks.task_type == kind, Tasks.status != "cancelled")
        .subquery()
    )
    return select(ranked.c.id).where(ranked.c.position == 1)


async def active(session: AsyncSession, rid: str, kind: str) -> Tasks | None:
    return await session.scalar(
        select(Tasks)
        .where(
            Tasks.repository_id == rid,
            Tasks.task_type == kind,
            Tasks.status.in_(("queued", "running")),
        )
        .order_by(Tasks.priority.desc(), Tasks.created_at.desc())
        .limit(1)
    )


async def can_retry(session: AsyncSession, task: Tasks) -> bool:
    if task.task_type not in KINDS or task.status not in ("failed", "interrupted"):
        return False
    if task.task_type == "introduction_generate" and not await ModelService.introduction_model(
        session
    ):
        return False
    last = await session.scalar(
        select(Tasks.id)
        .where(
            Tasks.repository_id == task.repository_id,
            Tasks.task_type == task.task_type,
            Tasks.status != "cancelled",
        )
        .order_by(Tasks.created_at.desc(), Tasks.id.desc())
        .limit(1)
    )
    return last == task.id


async def enqueue(
    session: AsyncSession,
    rid: str,
    kind: str,
    key: str,
    now: int,
    parent: Tasks | None = None,
) -> Tasks:
    existing = await session.scalar(select(Tasks).where(Tasks.idempotency_key == key))
    if existing:
        if existing.repository_id != rid or existing.parent_task_id != (
            parent.id if parent else None
        ):
            raise APIError(409, "CONFLICT", "幂等键已用于其他操作")
        return existing
    if kind == "introduction_generate" and not await ModelService.introduction_model(session):
        raise APIError(409, "MODEL_NOT_CONFIGURED", "请先配置介绍模型或默认模型")
    if parent and not await can_retry(session, parent):
        raise APIError(409, "CONFLICT", "只可重试最近一次失败的项目任务")
    pending = await session.scalars(
        select(Tasks).where(
            Tasks.repository_id == rid,
            Tasks.task_type == kind,
            Tasks.status.in_(("queued", "running")),
        )
    )
    for old in pending:
        if kind != "readme_refresh" or old.trigger_type != "post_collection":
            raise APIError(409, "CONFLICT", "项目已有刷新任务")
        attempt = await session.scalar(
            select(TaskAttempts).where(
                TaskAttempts.task_id == old.id,
                TaskAttempts.status == "running",
            )
        )
        queue.finish(session, old, now, "cancelled", "已由手动刷新替代", attempt)
    task = Tasks(
        id=str(new_id()),
        task_type=kind,
        status="queued",
        trigger_type="retry" if parent else "manual",
        repository_id=rid,
        priority=30,
        parent_task_id=parent.id if parent else None,
        period_id=parent.period_id if parent else None,
        idempotency_key=key,
        payload_json="{}",
        available_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(task)
    await session.flush()
    queue.event(session, task, now, "queued", "项目刷新已入队")
    return task


async def retry_batch(
    session: AsyncSession, kind: str, key: UUID, ids: list[UUID] | None, now: int
) -> list[UUID]:
    prefix = f"metadata-batch:{key}:" if kind == "metadata_refresh" else f"intro-batch:{key}:"
    existing = list(
        await session.scalars(
            select(Tasks.id).where(Tasks.idempotency_key.startswith(prefix)).order_by(Tasks.id)
        )
    )
    if existing:
        return [UUID(task_id) for task_id in existing]
    query = select(Tasks).where(
        Tasks.id.in_(latest(kind)), Tasks.status.in_(("failed", "interrupted"))
    )
    if ids is not None:
        query = query.where(Tasks.id.in_([str(i) for i in ids]))
    tasks = []
    for source in await session.scalars(query):
        if source.repository_id:
            task = await enqueue(
                session, source.repository_id, source.task_type, prefix + source.id, now, source
            )
            tasks.append(UUID(task.id))
    return sorted(tasks)


def _defer_identity_merge(
    session: AsyncSession,
    task: Tasks,
    attempt: TaskAttempts,
    now: int,
) -> bool:
    """结束当前尝试，在原任务上持久化下一次执行时间。"""

    index = attempt.attempt_no - 1

    if index < 0:
        raise ValueError("invalid attempt number")

    if index >= len(IDENTITY_MERGE_RETRY_SECONDS):
        return False

    delay = IDENTITY_MERGE_RETRY_SECONDS[index]

    attempt.status = "interrupted"
    attempt.finished_at = now
    attempt.duration_ms = max(
        0,
        now - attempt.started_at,
    )
    attempt.error_code = "IDENTITY_CONFLICT"
    attempt.error_message = "等待关联项目的内容任务完成"

    task.status = "queued"
    task.available_at = now + delay * 1000
    task.updated_at = now
    task.started_at = None
    task.finished_at = None
    task.error_code = None
    task.error_message = None

    queue.event(
        session,
        task,
        now,
        "identity_merge_deferred",
        "项目内容正在刷新，稍后自动继续身份归并",
        attempt.id,
        retry_after_seconds=delay,
        attempt_no=attempt.attempt_no,
    )

    return True


async def recover(session: AsyncSession, now: int, manual: bool | None = None) -> None:
    query = (
        select(Tasks, TaskAttempts)
        .join(TaskAttempts, TaskAttempts.task_id == Tasks.id)
        .where(
            Tasks.task_type.in_(GITHUB_KINDS),
            Tasks.status == "running",
            TaskAttempts.status == "running",
        )
    )
    if manual is not None:
        query = query.where(MANUAL_README if manual else ~MANUAL_README)
    for task, attempt in await session.execute(query):
        queue.finish(session, task, now, "interrupted", "项目刷新中断", attempt, "INTERRUPTED")
        if task.task_type == "readme_refresh":
            row = await session.get(RepositoryReadmes, task.repository_id)
            if row:
                row.fetch_status, row.error_code = "interrupted", "INTERRUPTED"


async def run_one(
    db: Database,
    settings: SettingsService,
    client: httpx.AsyncClient,
    manual: bool,
) -> bool:
    now = utc_ms()
    async with db.transaction(immediate=True) as session:
        task = await session.scalar(
            select(Tasks)
            .where(
                Tasks.task_type.in_(GITHUB_KINDS),
                Tasks.status == "queued",
                Tasks.available_at <= now,
                MANUAL_README if manual else ~MANUAL_README,
            )
            .order_by(Tasks.priority.desc(), Tasks.created_at, Tasks.repository_id, Tasks.task_type)
            .limit(1)
        )
        if not task or await policy.paused(session):
            return False
        repo = await session.get(Repositories, task.repository_id)
        if not repo or repo.identity_status == "merged":
            queue.finish(session, task, now, "cancelled", "项目身份已变化")
            return True
        readme = task.task_type == "readme_refresh"
        revision = 0
        if readme:
            if not manual and await session.scalar(
                select(Tasks.id).where(
                    Tasks.repository_id == repo.id,
                    MANUAL_README,
                    Tasks.status.in_(("queued", "running")),
                )
            ):
                queue.finish(session, task, now, "cancelled", "已有手动刷新")
                return True
            row = await session.get(RepositoryReadmes, repo.id)
            if row is None:
                row = RepositoryReadmes(
                    repository_id=repo.id, fetch_status="pending", request_revision=0
                )
                session.add(row)
            row.request_revision += 1
            revision = row.request_revision
        task.status, task.started_at, task.updated_at = "running", now, now
        previous_attempt = await session.scalar(
            select(
                func.max(TaskAttempts.attempt_no)
            ).where(
                TaskAttempts.task_id == task.id,
            )
        )

        attempt = TaskAttempts(
            id=str(new_id()),
            task_id=task.id,
            attempt_no=(previous_attempt or 0) + 1,
            budget_kind="none",
            started_at=now,
            status="running",
        )
        session.add(attempt)
        await session.flush()
        queue.event(session, task, now, "started", "开始获取项目资料", attempt.id)

    # 请求在事务外执行，已取消的自动请求即使迟到也不提交。
    try:
        token = await settings.get_saved_github_token()
        if manual and repo.github_repository_id:
            # 历史项目名称可能已由新仓库占用，先确认再替换缓存。
            info = await github.fetch_metadata(client, repo.current_full_name, token)
            if info.get("id") != repo.github_repository_id:
                raise github.GitHubFetchError("inaccessible", "IDENTITY_CONFLICT")
        result = (
            await github.fetch_readme(client, repo.current_full_name, token)
            if readme
            else await github.fetch_metadata(client, repo.current_full_name, token)
        )
    except github.GitHubFetchError as exc:
        result = exc
    except APIError as exc:
        result = github.GitHubFetchError("failed", exc.code)
    async with db.transaction(immediate=True) as session:
        current = await session.get(Tasks, task.id)
        if not current or current.status != "running":
            return True
        execution = await session.get(TaskAttempts, attempt.id)
        assert execution is not None
        end = utc_ms()
        execution.fetched_at = end
        if current.repository_id != repo.id:
            queue.finish(session, current, end, "cancelled", "项目身份已变化", execution)
            return True
        if readme:
            assert not isinstance(result, dict)
            row = await session.get(RepositoryReadmes, repo.id)
            if not row or row.request_revision != revision:
                queue.finish(session, current, end, "cancelled", "已由新请求替代", execution)
                return True
            code = save_readme(row, result, end)
        else:
            assert not isinstance(result, github.ReadmeFile)
            code = await save_metadata(session, current, result, end)

            if code == "IDENTITY_MERGE_DEFERRED":
                if _defer_identity_merge(
                    session,
                    current,
                    execution,
                    end,
                ):
                    return True

                queue.finish(
                    session,
                    current,
                    end,
                    "failed",
                    "等待项目身份归并超时，请稍后重试",
                    execution,
                    "IDENTITY_CONFLICT",
                    max(0, end - now),
                )

                return True

        execution.committed_at = end
        message = (
            "部分资料获取失败"
            if code == "METADATA_PARTIAL"
            else "项目刷新失败"
            if code
            else "项目刷新完成"
        )
        queue.finish(
            session,
            current,
            end,
            "failed" if code else "succeeded",
            message,
            execution,
            code,
            max(0, end - now),
        )
    return True


async def worker(
    db: Database, settings: SettingsService, runtime: Runtime, *, manual: bool
) -> None:
    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS, trust_env=False) as client:
        while runtime.ready:
            try:
                if await run_one(db, settings, client, manual):
                    continue
            except Exception as exc:
                logger.error(
                    "repository.refresh_failed",
                    module="repository",
                    message="项目刷新执行异常",
                    error_type=type(exc).__name__,
                )
                async with db.transaction(immediate=True) as session:
                    await recover(session, utc_ms(), manual)
            await asyncio.sleep(0.5)
