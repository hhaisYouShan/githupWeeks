"""collection 模块接口契约，业务实现后替换明确的 501 占位。"""

import asyncio
import httpx
from pydantic import BaseModel
from github_weekly.infrastructure.github.trending import TrendingFetchError, fetch_trending
from github_weekly.modules.collection.parser import TrendingItem, TrendingValidationError
from github_weekly.modules.collection.parser import parse_trending
from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy import func, select

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import Tasks
from github_weekly.modules.scheduler import periods, policy
from github_weekly.modules.snapshot.queries import current_period
from github_weekly.modules.task import queue

from .errors import APIError, NotImplementedAPI
from .schemas import (
    BatchAccepted,
    BatchRetry,
    CollectionOverview,
    Envelope,
    ErrorResponse,
    ManualCollection,
    TaskAccepted,
    TaskStatus,
    WorkCounts,
)
from .task import ready_database, task_projection

router = APIRouter(
    tags=["collection"],
    responses={code: {"model": ErrorResponse} for code in (400, 404, 409, 422, 429, 500, 501, 503)},
)


@router.get(
    "/collection/overview",
    operation_id="collection_overview",
    summary="采集管理概览",
    response_model=Envelope[CollectionOverview],
)
async def collection_overview(request: Request) -> Envelope[CollectionOverview]:
    """采集管理概览。"""
    now = request.app.state.clock()
    async with ready_database(request).transaction() as session:
        period = await current_period(session, now)
        gate = await policy.manual_gate(session, now)
        last = await session.scalar(
            select(Tasks)
            .where(Tasks.task_type == "collection", Tasks.finished_at.is_not(None))
            .order_by(Tasks.finished_at.desc(), Tasks.id.desc())
            .limit(1)
        )
        active = await policy.running(session)
        if active is None:
            active = await session.scalar(
                select(Tasks)
                .where(Tasks.task_type == "collection", Tasks.status == "queued")
                .order_by(Tasks.priority.desc(), Tasks.available_at, Tasks.id)
                .limit(1)
            )
        counts = {}
        for kind in ("metadata_refresh", "introduction_generate"):
            rows = await session.execute(
                select(Tasks.status, func.count())
                .where(Tasks.task_type == kind)
                .group_by(Tasks.status)
            )
            values = dict(rows.all())
            counts[kind] = WorkCounts(
                queued=values.get("queued", 0),
                running=values.get("running", 0),
                succeeded=values.get("succeeded", 0),
                failed=values.get("failed", 0) + values.get("interrupted", 0),
                partial=0,
            )
        monday = policy.monday_of(now)
        next_at = policy.scheduled_at(monday)
        if next_at <= now:
            next_at = policy.scheduled_at(monday + policy.WEEK)
        period_id = str(period.id) if period else None
        data = CollectionOverview(
            current_period=period,
            next_scheduled_at=next_at,
            last_collection=task_projection(last, period_id, gate) if last else None,
            active_collection=task_projection(active, period_id, gate) if active else None,
            manual_collection=gate,
            retry_remaining=len(policy.RETRY_MINUTES) - period.retry_used if period else 0,
            metadata=counts["metadata_refresh"],
            introductions=counts["introduction_generate"],
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post(
    "/collection/run",
    operation_id="run_collection",
    summary="手动采集或确认替换在途",
    response_model=Envelope[TaskAccepted],
    status_code=202,
)
async def run_collection(body: ManualCollection, request: Request) -> Envelope[TaskAccepted]:
    """持久化受理手动采集，202 不代表执行成功。"""
    database: Database | None = getattr(request.app.state, "database", None)
    if not request.app.state.runtime.ready or database is None:
        raise APIError(503, "MAINTENANCE", "系统尚未就绪")
    now = request.app.state.clock()
    async with database.transaction(immediate=True) as session:
        await periods.reconcile(session, now)
        task = await queue.manual(session, body, now)
        status: TaskStatus
        match task.status:
            case (
                "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted"
            ) as valid_status:
                status = valid_status
            case _:
                raise ValueError("持久化任务状态无效")
        data = TaskAccepted(task_id=UUID(task.id), status=status)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post(
    "/collection/metadata/retry",
    operation_id="retry_metadata",
    summary="批量重试失败资料",
    response_model=Envelope[BatchAccepted],
    status_code=202,
)
async def retry_metadata(body: BatchRetry) -> Envelope[BatchAccepted]:
    """批量重试失败资料。"""
    raise NotImplementedAPI()


@router.post(
    "/collection/introductions/retry",
    operation_id="retry_introductions",
    summary="批量重试失败介绍",
    response_model=Envelope[BatchAccepted],
    status_code=202,
)
async def retry_introductions(body: BatchRetry) -> Envelope[BatchAccepted]:
    """批量重试失败介绍。"""
    raise NotImplementedAPI()

class LiveTrendingPreview(BaseModel):
    fetched_at: int
    source_url: str
    items: tuple[TrendingItem, ...]

@router.get("/collection/live-preview", operation_id="live_trending_preview", response_model=Envelope[LiveTrendingPreview])
async def live_trending_preview(request: Request) -> Envelope[LiveTrendingPreview]:
    """读取官方实时周榜，不创建历史快照。"""
    try:
        async with httpx.AsyncClient() as client:
            response = await fetch_trending(client)
        parsed = await asyncio.to_thread(parse_trending, response.body)
    except (TrendingFetchError, TrendingValidationError) as exc:
        raise APIError(503, "TRENDING_UNAVAILABLE", "实时周榜暂时不可用") from exc
    data = LiveTrendingPreview(fetched_at=response.fetched_at, source_url="https://github.com/trending?since=weekly", items=parsed.items)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)