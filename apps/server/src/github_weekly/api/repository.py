"""repository 模块接口契约，业务实现后替换明确的 501 占位。"""

from datetime import date
from uuid import UUID
from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from github_weekly.infrastructure.database.models import RepositoryReadmes, Tasks
from github_weekly.modules.snapshot.queries import periods, _items
from .favorite import canonical_id
from .task import ready_database
from .schemas import HistoryPoint
from .errors import APIError
from .errors import NotImplementedAPI
from .schemas import (
    Detail,
    Envelope,
    ErrorResponse,
    History,
    OperationRequest,
    Readme,
    TaskAccepted,
)

router = APIRouter(tags=["repository"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


@router.get("/repositories/resolve", operation_id="resolve_repository", summary="名称解析及历史身份歧义处理", response_model=Envelope[Detail])
async def resolve_repository(owner: str, name: str, period_date: date | None = None) -> Envelope[Detail]:
    """名称解析及历史身份歧义处理。"""
    raise NotImplementedAPI()


@router.get("/repositories/{repository_id}", operation_id="repository_detail", summary="项目详情", response_model=Envelope[Detail])
async def repository_detail(repository_id: UUID, period_date: date | None = None) -> Envelope[Detail]:
    """项目详情。"""
    raise NotImplementedAPI()


@router.get("/repositories/{repository_id}/history", operation_id="repository_history", summary="完整历史及缺口", response_model=Envelope[History])
async def repository_history(repository_id: UUID, request: Request) -> Envelope[History]:
    """完整历史及缺口。"""
    async with ready_database(request).transaction() as session:
        rid = UUID(await canonical_id(session, repository_id))
        points: list[HistoryPoint] = []
        for period in await periods(session):
            item = None
            if period.snapshot_id:
                item = next((r for r in await _items(session, period.snapshot_id, period.period_start_date) if r.id == rid), None)
            points.append(HistoryPoint(period=period, metrics=item.metrics if item else None,
                                       appearance_status=item.appearance_status if item else None))
        seen = [p for p in points if p.metrics is not None]
        ranks = [p.metrics.rank for p in seen if p.metrics is not None and p.metrics.rank is not None]
        streak = 0
        for p in points:
            if p.period.snapshot_id is None:
                continue
            if p.metrics is None:
                break
            streak += 1
        data = History(repository_id=rid, appearance_count=len(seen), consecutive_count=streak,
                       best_rank=min(ranks) if ranks else None,
                       first_seen_date=seen[-1].period.period_start_date if seen else None,
                       last_seen_date=seen[0].period.period_start_date if seen else None, points=points)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get("/repositories/{repository_id}/readme", operation_id="get_readme", summary="README 缓存", response_model=Envelope[Readme])
async def get_readme(repository_id: UUID, request: Request) -> Envelope[Readme]:
    """README 缓存。"""
    async with ready_database(request).transaction() as session:
        rid = await canonical_id(session, repository_id)
        data = await readme_view(session, rid)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post("/repositories/{repository_id}/readme/refresh", operation_id="refresh_readme", summary="手动刷新", response_model=Envelope[TaskAccepted], status_code=202)
async def refresh_readme(repository_id: UUID, body: OperationRequest) -> Envelope[TaskAccepted]:
    """手动刷新。"""
    raise NotImplementedAPI()


@router.post("/repositories/{repository_id}/introduction/regenerate", operation_id="regenerate_introduction", summary="重新生成介绍", response_model=Envelope[TaskAccepted], status_code=202)
async def regenerate_introduction(repository_id: UUID, body: OperationRequest) -> Envelope[TaskAccepted]:
    """重新生成介绍。"""
    raise NotImplementedAPI()


async def readme_view(session: AsyncSession, rid: str) -> Readme:
    """读取缓存，不将旧缓存误报为本次获取成功。"""
    row = await session.get(RepositoryReadmes, rid)
    active = await session.scalar(select(Tasks.id).where(
        Tasks.repository_id == rid, Tasks.task_type == "readme_refresh",
        Tasks.status.in_(("queued", "running"))).order_by(Tasks.created_at.desc()).limit(1))
    return Readme.model_validate({
        "repository_id": rid, "markdown": row.content if row else None,
        "content_version": row.content_version if row else 0,
        "content_hash": row.content_hash if row else None,
        "source_url": row.source_url if row else None, "file_path": row.file_path if row else None,
        "branch": row.branch if row else None, "fetch_status": row.fetch_status if row else "pending",
        "fetched_at": row.fetched_at if row else None, "checked_at": row.checked_at if row else None,
        "usable_for_chat": bool(row and row.content and row.fetch_status not in {"not_found", "inaccessible"}),
        "error_code": row.error_code if row else None, "active_task_id": active,
    })
