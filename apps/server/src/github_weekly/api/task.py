"""task 模块接口契约，业务实现后替换明确的 501 占位。"""

import gzip
import re
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import (
    CollectionRawData,
    Repositories,
    RepositoryRedirects,
    TaskAttempts,
    TaskEvents,
    Tasks,
    WeeklySnapshotItems,
    WeeklySnapshots,
)
from github_weekly.modules.scheduler import periods, policy
from github_weekly.modules.task import enrichment, queue

from .errors import APIError
from .schemas import (
    ActionGate,
    CursorPage,
    Envelope,
    ErrorResponse,
    Page,
    RawData,
    RetryRequest,
    Task,
    TaskAccepted,
    TaskAttempt,
    TaskDetail,
    TaskEvent,
    TaskStatus,
    TaskType,
)

router = APIRouter(
    tags=["task"],
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        501: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)
PageNumber = Annotated[int, Query(ge=1)]


@router.get(
    "/tasks", operation_id="list_tasks", summary="任务分页", response_model=Envelope[Page[Task]]
)
async def list_tasks(
    request: Request,
    page: PageNumber = 1,
    task_type: TaskType | None = None,
    status: TaskStatus | None = None,
    period_id: UUID | None = None,
    repository_id: UUID | None = None,
) -> Envelope[Page[Task]]:
    """任务分页。"""
    async with ready_database(request).transaction() as session:
        filters = []
        for column, value in (
            (Tasks.task_type, task_type),
            (Tasks.status, status),
            (Tasks.period_id, period_id),
            (Tasks.repository_id, repository_id),
        ):
            if value is not None:
                filters.append(column == str(value))
        total = await session.scalar(select(func.count()).select_from(Tasks).where(*filters)) or 0
        rows = await session.execute(
            tasks_with_repository()
            .where(*filters)
            .order_by(Tasks.created_at.desc(), Tasks.id.desc())
            .offset((page - 1) * 20)
            .limit(20)
        )
        period = await policy.current(session, request.app.state.clock())
        gate = await policy.manual_gate(session, request.app.state.clock())
        items = [
            task_projection(
                row, period.id if period else None, gate, await enrichment.can_retry(session, row),
                repository_full_name=full_name,
            )
            for row, full_name in rows
        ]
        data = Page[Task](
            items=items, total=total, page=page, page_size=20, total_pages=(total + 19) // 20
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/tasks/{task_id}",
    operation_id="task_detail",
    summary="任务详情",
    response_model=Envelope[TaskDetail],
)
async def task_detail(task_id: UUID, request: Request) -> Envelope[TaskDetail]:
    """任务详情。"""
    async with ready_database(request).transaction() as session:
        row = (await session.execute(tasks_with_repository().where(Tasks.id == str(task_id)))).one_or_none()
        if row is None:
            raise APIError(404, "TASK_NOT_FOUND", "任务不存在")
        task, full_name = row
        attempts = list(
            await session.scalars(
                select(TaskAttempts)
                .where(TaskAttempts.task_id == task.id)
                .order_by(TaskAttempts.attempt_no)
            )
        )
        raw_ids = list(
            await session.scalars(
                select(CollectionRawData.id)
                .join(TaskAttempts, CollectionRawData.attempt_id == TaskAttempts.id)
                .where(TaskAttempts.task_id == task.id)
                .order_by(CollectionRawData.fetched_at)
            )
        )
        snapshot = await session.scalar(
            select(WeeklySnapshots).where(WeeklySnapshots.task_id == task.id)
        )
        unique = None
        if snapshot is not None:
            unique = await session.scalar(
                select(func.count())
                .select_from(WeeklySnapshotItems)
                .where(WeeklySnapshotItems.snapshot_id == snapshot.id)
            )
        data = TaskDetail(
            task=await task_view(session, task, request.app.state.clock(), full_name),
            attempts=[
                TaskAttempt.model_validate({k: getattr(a, k) for k in TaskAttempt.model_fields})
                for a in attempts
            ],
            raw_data_ids=[UUID(x) for x in raw_ids],
            snapshot_id=UUID(snapshot.id) if snapshot else None,
            raw_item_count=snapshot.raw_item_count if snapshot else None,
            parsed_item_count=snapshot.parsed_item_count if snapshot else None,
            unique_item_count=unique,
            validation_status="passed"
            if snapshot
            else "failed"
            if task.error_code == "INVALID_TRENDING_RESPONSE"
            else "pending",
            recovery_message=task.error_message if task.status == "interrupted" else None,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/tasks/{task_id}/events",
    operation_id="task_events",
    summary="日志按ID升序每100条",
    response_model=Envelope[CursorPage[TaskEvent]],
)
async def task_events(
    task_id: UUID, request: Request, after_id: int | None = None
) -> Envelope[CursorPage[TaskEvent]]:
    """日志按ID升序每100条。"""
    import json

    async with ready_database(request).transaction() as session:
        await require_task(session, task_id)
        rows = list(
            await session.scalars(
                select(TaskEvents)
                .where(TaskEvents.task_id == str(task_id), TaskEvents.id > (after_id or 0))
                .order_by(TaskEvents.id)
                .limit(101)
            )
        )
        items = [
            TaskEvent.model_validate(
                {
                    **{k: getattr(row, k) for k in TaskEvent.model_fields if k != "details"},
                    "details": json.loads(row.details_json),
                }
            )
            for row in rows[:100]
        ]
        data = CursorPage[TaskEvent](
            items=items, has_more=len(rows) > 100, next_cursor=items[-1].id if items else None
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/tasks/{task_id}/raw/{raw_id}",
    operation_id="task_raw",
    summary="脱敏原始响应",
    response_model=Envelope[RawData],
)
async def task_raw(task_id: UUID, raw_id: UUID, request: Request) -> Envelope[RawData]:
    """脱敏原始响应。"""
    async with ready_database(request).transaction() as session:
        await require_task(session, task_id)
        raw = await session.scalar(
            select(CollectionRawData)
            .join(TaskAttempts, CollectionRawData.attempt_id == TaskAttempts.id)
            .where(CollectionRawData.id == str(raw_id), TaskAttempts.task_id == str(task_id))
        )
        if raw is None:
            raise APIError(404, "NOT_FOUND", "原始响应不存在")
        try:
            body = (
                gzip.decompress(raw.response_body)
                if raw.content_encoding == "gzip"
                else raw.response_body
            )
        except (OSError, EOFError) as exc:
            raise APIError(500, "STORAGE_FAILURE", "原始响应损坏") from exc
        if len(body) != raw.content_size or sha256(body).hexdigest() != raw.content_hash:
            raise APIError(500, "STORAGE_FAILURE", "原始响应校验失败")
        content = redact_raw(body.decode("utf-8", errors="replace"))
        data = RawData(
            id=UUID(raw.id),
            source_url=raw.source_url,
            http_status=raw.http_status,
            content_type=raw.content_type,
            content_hash=raw.content_hash,
            content_size=raw.content_size,
            fetched_at=raw.fetched_at,
            text=content,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post(
    "/tasks/{task_id}/retry",
    operation_id="retry_task",
    summary="重试指定失败任务",
    response_model=Envelope[TaskAccepted],
    status_code=202,
)
async def retry_task(task_id: UUID, body: RetryRequest, request: Request) -> Envelope[TaskAccepted]:
    """重试指定失败任务。"""
    now = request.app.state.clock()
    async with ready_database(request).transaction(immediate=True) as session:
        source = await require_task(session, task_id)
        if source.task_type in enrichment.KINDS and source.repository_id:
            task = await enrichment.enqueue(
                session,
                source.repository_id,
                source.task_type,
                f"retry:{body.idempotency_key}",
                now,
                source,
            )
        else:
            await periods.reconcile(session, now)
            task = await queue.manual(session, body, now, parent=str(task_id))
        data = TaskAccepted.model_validate({"task_id": task.id, "status": task.status})
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


def ready_database(request: Request) -> Database:
    """统一任务查询就绪门禁。"""
    db: Database | None = getattr(request.app.state, "database", None)
    if db is None or not request.app.state.runtime.ready:
        raise APIError(503, "MAINTENANCE", "系统尚未就绪")
    return db


async def require_task(session: AsyncSession, task_id: UUID) -> Tasks:
    task = await session.get(Tasks, str(task_id))
    if task is None:
        raise APIError(404, "TASK_NOT_FOUND", "任务不存在")
    return task


def tasks_with_repository():
    """按归并后的项目身份取名称，同时保留没有关联项目的任务。"""
    return (
        select(Tasks, Repositories.current_full_name)
        .outerjoin(RepositoryRedirects, RepositoryRedirects.source_repository_id == Tasks.repository_id)
        .outerjoin(
            Repositories,
            Repositories.id == func.coalesce(
                RepositoryRedirects.target_repository_id, Tasks.repository_id
            ),
        )
    )


async def task_view(
    session: AsyncSession, task: Tasks, now: int, full_name: str | None
) -> Task:
    period = await policy.current(session, now)
    return task_projection(
        task,
        period.id if period else None,
        await policy.manual_gate(session, now),
        await enrichment.can_retry(session, task),
        repository_full_name=full_name,
    )


def task_projection(
    task: Tasks, period_id: str | None, gate: ActionGate, retry_project: bool = False,
    *, repository_full_name: str | None = None,
) -> Task:
    if retry_project:
        gate = ActionGate(allowed=True, reason_code=None, message=None, confirmation_required=False)
    elif not (
        task.task_type == "collection"
        and task.status in {"failed", "interrupted"}
        and period_id is not None
        and task.period_id == period_id
    ):
        gate = policy.denied("CONFLICT", "当前任务不可重试")
    return Task.model_validate(
        {
            **{k: getattr(task, k) for k in Task.model_fields if k not in {"retry", "repository_full_name"}},
            "repository_full_name": repository_full_name,
            "retry": gate,
        }
    )


def redact_raw(content: str) -> str:
    """仅对展示副本脱敏，不修改原始字节。"""
    content = re.sub(
        r"(?im)^(authorization|proxy-authorization|cookie|set-cookie)\s*:.*$",
        r"\1: [REDACTED]",
        content,
    )
    content = re.sub(
        r"(?i)\b(?:gh[pousr]_[a-z0-9_]+|github_pat_[a-z0-9_]+)\b", "[REDACTED]", content
    )
    return content
