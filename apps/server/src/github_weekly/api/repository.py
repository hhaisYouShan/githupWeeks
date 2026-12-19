"""repository 模块接口契约，业务实现后替换明确的 501 占位。"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    RepositoryMetadata,
    RepositoryNames,
    RepositoryReadmes,
    Tasks,
)
from github_weekly.modules.snapshot.queries import _items, periods
from github_weekly.shared.time import new_id

from .errors import APIError, NotImplementedAPI
from .favorite import canonical_id
from .schemas import (
    ActionGate,
    Detail,
    Envelope,
    ErrorResponse,
    History,
    HistoryPoint,
    MetadataField,
    OperationRequest,
    Readme,
    TaskAccepted,
)
from .task import ready_database

router = APIRouter(
    tags=["repository"],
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


@router.get(
    "/repositories/resolve",
    operation_id="resolve_repository",
    summary="名称解析及历史身份歧义处理",
    response_model=Envelope[Detail],
)
async def resolve_repository(
    request: Request, owner: str, name: str, period_date: date | None = None
) -> Envelope[Detail]:
    """名称解析及历史身份歧义处理。"""
    async with ready_database(request).transaction() as session:
        aliases = await session.scalars(
            select(RepositoryNames.repository_id).where(
                RepositoryNames.normalized_name == f"{owner}/{name}".casefold()
            )
        )
        ids = {await canonical_id(session, UUID(rid)) for rid in aliases}
        if period_date is not None:
            candidates = set()
            for period in await periods(session, day=period_date):
                if period.snapshot_id:
                    candidates.update(
                        str(item.id)
                        for item in await _items(session, period.snapshot_id, period_date)
                    )
            ids &= candidates
        if not ids:
            raise APIError(404, "REPOSITORY_NOT_FOUND", "项目不存在")
        if len(ids) != 1:
            raise APIError(409, "CONFLICT", "历史名称存在多个项目身份，请指定周期")
        data = await detail_view(session, UUID(next(iter(ids))), period_date)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/repositories/{repository_id}",
    operation_id="repository_detail",
    summary="项目详情",
    response_model=Envelope[Detail],
)
async def repository_detail(
    repository_id: UUID, request: Request, period_date: date | None = None
) -> Envelope[Detail]:
    """项目详情。"""
    async with ready_database(request).transaction() as session:
        rid = UUID(await canonical_id(session, repository_id))
        data = await detail_view(session, rid, period_date)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/repositories/{repository_id}/history",
    operation_id="repository_history",
    summary="完整历史及缺口",
    response_model=Envelope[History],
)
async def repository_history(repository_id: UUID, request: Request) -> Envelope[History]:
    """完整历史及缺口。"""
    async with ready_database(request).transaction() as session:
        rid = UUID(await canonical_id(session, repository_id))
        points: list[HistoryPoint] = []
        for period in await periods(session):
            item = None
            if period.snapshot_id:
                item = next(
                    (
                        r
                        for r in await _items(session, period.snapshot_id, period.period_start_date)
                        if r.id == rid
                    ),
                    None,
                )
            points.append(
                HistoryPoint(
                    period=period,
                    metrics=item.metrics if item else None,
                    appearance_status=item.appearance_status if item else None,
                )
            )
        seen = [p for p in points if p.metrics is not None]
        ranks = [
            p.metrics.rank for p in seen if p.metrics is not None and p.metrics.rank is not None
        ]
        streak = 0
        for p in points:
            if p.period.snapshot_id is None:
                continue
            if p.metrics is None:
                break
            streak += 1
        data = History(
            repository_id=rid,
            appearance_count=len(seen),
            consecutive_count=streak,
            best_rank=min(ranks) if ranks else None,
            first_seen_date=seen[-1].period.period_start_date if seen else None,
            last_seen_date=seen[0].period.period_start_date if seen else None,
            points=points,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/repositories/{repository_id}/readme",
    operation_id="get_readme",
    summary="README 缓存",
    response_model=Envelope[Readme],
)
async def get_readme(repository_id: UUID, request: Request) -> Envelope[Readme]:
    """README 缓存。"""
    async with ready_database(request).transaction() as session:
        rid = await canonical_id(session, repository_id)
        data = await readme_view(session, rid)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post(
    "/repositories/{repository_id}/readme/refresh",
    operation_id="refresh_readme",
    summary="手动刷新",
    response_model=Envelope[TaskAccepted],
    status_code=202,
)
async def refresh_readme(
    repository_id: UUID, body: OperationRequest, request: Request
) -> Envelope[TaskAccepted]:
    """手动刷新。"""
    async with ready_database(request).transaction(immediate=True) as session:
        rid = await canonical_id(session, repository_id)
        key = f"readme:{body.idempotency_key}"
        task = await session.scalar(select(Tasks).where(Tasks.idempotency_key == key))
        if task is not None and task.repository_id != rid:
            raise APIError(409, "CONFLICT", "幂等键已用于其他项目")
        if task is None:
            active = await session.scalar(
                select(Tasks.id)
                .where(
                    Tasks.repository_id == rid,
                    Tasks.task_type == "readme_refresh",
                    Tasks.status.in_(("queued", "running")),
                )
                .limit(1)
            )
            if active:
                raise APIError(409, "CONFLICT", "README 刷新任务已存在")
            now = request.app.state.clock()
            task = Tasks(
                id=str(new_id()),
                task_type="readme_refresh",
                status="queued",
                trigger_type="manual",
                repository_id=rid,
                idempotency_key=key,
                payload_json="{}",
                available_at=now,
                created_at=now,
                updated_at=now,
            )
            session.add(task)
        data = TaskAccepted.model_validate({"task_id": task.id, "status": task.status})
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post(
    "/repositories/{repository_id}/introduction/regenerate",
    operation_id="regenerate_introduction",
    summary="重新生成介绍",
    response_model=Envelope[TaskAccepted],
    status_code=202,
)
async def regenerate_introduction(
    repository_id: UUID, body: OperationRequest
) -> Envelope[TaskAccepted]:
    """重新生成介绍。"""
    raise NotImplementedAPI()


async def readme_view(session: AsyncSession, rid: str) -> Readme:
    """读取缓存，不将旧缓存误报为本次获取成功。"""
    row = await session.get(RepositoryReadmes, rid)
    active = await session.scalar(
        select(Tasks.id)
        .where(
            Tasks.repository_id == rid,
            Tasks.task_type == "readme_refresh",
            Tasks.status.in_(("queued", "running")),
        )
        .order_by(Tasks.created_at.desc())
        .limit(1)
    )
    return Readme.model_validate(
        {
            "repository_id": rid,
            "markdown": row.content if row else None,
            "content_version": row.content_version if row else 0,
            "content_hash": row.content_hash if row else None,
            "source_url": row.source_url if row else None,
            "file_path": row.file_path if row else None,
            "branch": row.branch if row else None,
            "fetch_status": row.fetch_status if row else "pending",
            "fetched_at": row.fetched_at if row else None,
            "checked_at": row.checked_at if row else None,
            "usable_for_chat": bool(
                row and row.content and row.fetch_status not in {"not_found", "inaccessible"}
            ),
            "error_code": row.error_code if row else None,
            "active_task_id": active,
        }
    )


async def detail_view(session: AsyncSession, rid: UUID, day: date | None) -> Detail:
    """复用历史快照投影，指定周期不静默回退。"""
    for period in await periods(session, day=day):
        if period.snapshot_id is None:
            continue
        item = next(
            (
                r
                for r in await _items(session, period.snapshot_id, period.period_start_date)
                if r.id == rid
            ),
            None,
        )
        if item is None:
            continue
        aliases = list(
            await session.scalars(
                select(RepositoryNames.full_name)
                .where(RepositoryNames.repository_id == str(rid))
                .order_by(RepositoryNames.first_seen_at)
            )
        )
        metadata = await session.scalars(
            select(RepositoryMetadata)
            .where(RepositoryMetadata.repository_id == str(rid))
            .order_by(RepositoryMetadata.field_name)
        )
        return Detail(
            repository=item,
            source_period=period,
            aliases=aliases,
            readme=await readme_view(session, str(rid)),
            metadata_fields=[
                MetadataField.model_validate({k: getattr(m, k) for k in MetadataField.model_fields})
                for m in metadata
            ],
            chat_gate=ActionGate(
                allowed=False,
                reason_code="MODEL_NOT_CONFIGURED",
                message="问答资格由 AI 业务模块接入",
                confirmation_required=False,
            ),
        )
    raise APIError(404, "REPOSITORY_NOT_FOUND", "指定范围内无项目快照")
