"""task 模块接口契约，业务实现后替换明确的 501 占位。"""

from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Query, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import Tasks, TaskAttempts, TaskEvents, WeeklySnapshots, CollectionRawData, WeeklySnapshotItems
from github_weekly.modules.scheduler import policy, periods
from github_weekly.modules.task import queue
from .errors import APIError
from .schemas import TaskAttempt
from .errors import NotImplementedAPI
from .schemas import (
    CursorPage,
    Envelope,
    ErrorResponse,
    Page,
    RawData,
    RetryRequest,
    Task,
    TaskAccepted,
    TaskDetail,
    TaskEvent,
    TaskStatus,
    TaskType,
)

router = APIRouter(tags=["task"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
PageNumber = Annotated[int, Query(ge=1)]


@router.get("/tasks", operation_id="list_tasks", summary="任务分页", response_model=Envelope[Page[Task]])
async def list_tasks(request: Request, page: PageNumber = 1, task_type: TaskType | None = None, status: TaskStatus | None = None, period_id: UUID | None = None, repository_id: UUID | None = None) -> Envelope[Page[Task]]:
    """任务分页。"""
    async with ready_database(request).transaction() as session:
        filters = []
        for column, value in ((Tasks.task_type, task_type), (Tasks.status, status),
                              (Tasks.period_id, period_id), (Tasks.repository_id, repository_id)):
            if value is not None:
                filters.append(column == str(value))
        total = await session.scalar(select(func.count()).select_from(Tasks).where(*filters)) or 0
        rows = await session.scalars(select(Tasks).where(*filters).order_by(
            Tasks.created_at.desc(), Tasks.id.desc()).offset((page - 1) * 20).limit(20))
        items = [await task_view(session, row, request.app.state.clock()) for row in rows]
        data = Page[Task](items=items, total=total, page=page, page_size=20,
                          total_pages=(total + 19) // 20)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get("/tasks/{task_id}", operation_id="task_detail", summary="任务详情", response_model=Envelope[TaskDetail])
async def task_detail(task_id: UUID, request: Request) -> Envelope[TaskDetail]:
    """任务详情。"""
    async with ready_database(request).transaction() as session:
        task = await require_task(session, task_id)
        attempts = list(await session.scalars(select(TaskAttempts).where(
            TaskAttempts.task_id == task.id).order_by(TaskAttempts.attempt_no)))
        raw_ids = list(await session.scalars(select(CollectionRawData.id).join(
            TaskAttempts, CollectionRawData.attempt_id == TaskAttempts.id).where(
            TaskAttempts.task_id == task.id).order_by(CollectionRawData.fetched_at)))
        snapshot = await session.scalar(select(WeeklySnapshots).where(WeeklySnapshots.task_id == task.id))
        unique = None
        if snapshot is not None:
            unique = await session.scalar(select(func.count()).select_from(WeeklySnapshotItems).where(
                WeeklySnapshotItems.snapshot_id == snapshot.id))
        data = TaskDetail(
            task=await task_view(session, task, request.app.state.clock()),
            attempts=[TaskAttempt.model_validate({k: getattr(a, k) for k in TaskAttempt.model_fields}) for a in attempts],
            raw_data_ids=[UUID(x) for x in raw_ids], snapshot_id=UUID(snapshot.id) if snapshot else None,
            raw_item_count=snapshot.raw_item_count if snapshot else None,
            parsed_item_count=snapshot.parsed_item_count if snapshot else None,
            unique_item_count=unique,
            validation_status="passed" if snapshot else "failed" if task.error_code == "INVALID_TRENDING_RESPONSE" else "pending",
            recovery_message=task.error_message if task.status == "interrupted" else None,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get("/tasks/{task_id}/events", operation_id="task_events", summary="日志按ID升序每100条", response_model=Envelope[CursorPage[TaskEvent]])
async def task_events(task_id: UUID, request: Request, after_id: int | None = None) -> Envelope[CursorPage[TaskEvent]]:
    """日志按ID升序每100条。"""
    import json
    async with ready_database(request).transaction() as session:
        await require_task(session, task_id)
        rows = list(await session.scalars(select(TaskEvents).where(
            TaskEvents.task_id == str(task_id), TaskEvents.id > (after_id or 0)
        ).order_by(TaskEvents.id).limit(101)))
        items = [TaskEvent.model_validate({
            **{k: getattr(row, k) for k in TaskEvent.model_fields if k != "details"},
            "details": json.loads(row.details_json),
        }) for row in rows[:100]]
        data = CursorPage[TaskEvent](items=items, has_more=len(rows) > 100,
                                     next_cursor=items[-1].id if items else None)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get("/tasks/{task_id}/raw/{raw_id}", operation_id="task_raw", summary="脱敏原始响应", response_model=Envelope[RawData])
async def task_raw(task_id: UUID, raw_id: UUID) -> Envelope[RawData]:
    """脱敏原始响应。"""
    raise NotImplementedAPI()


@router.post("/tasks/{task_id}/retry", operation_id="retry_task", summary="重试指定失败任务", response_model=Envelope[TaskAccepted], status_code=202)
async def retry_task(task_id: UUID, body: RetryRequest) -> Envelope[TaskAccepted]:
    """重试指定失败任务。"""
    now = request.app.state.clock()
    async with ready_database(request).transaction(immediate=True) as session:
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


async def task_view(session: AsyncSession, task: Tasks, now: int) -> Task:
    """复用采集重试门禁。"""
    period = await policy.current(session, now)
    if (task.task_type == "collection" and task.status in {"failed", "interrupted"}
            and period is not None and task.period_id == period.id):
        gate = await policy.manual_gate(session, now)
    else:
        gate = policy.denied("CONFLICT", "当前任务不可重试")
    return Task.model_validate({
        **{k: getattr(task, k) for k in Task.model_fields if k != "retry"},
        "retry": gate,
    })
