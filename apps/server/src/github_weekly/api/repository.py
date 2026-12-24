"""repository 模块接口契约，业务实现后替换明确的 501 占位。"""

import asyncio
import json
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    AiModelConfigs,
    RepositoryMetadata,
    RepositoryNames,
    RepositoryReadmes,
    ReadmeTranslations,
)
from github_weekly.modules.settings.providers import ProviderError
from github_weekly.modules.repository.translation import translate_segments
from github_weekly.modules.snapshot.queries import _items, periods
from github_weekly.modules.task import enrichment

from .errors import APIError
from github_weekly.modules.repository.resolution import canonical_id
from .schemas import (
    ActionGate,
    Contract,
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
        task = await enrichment.enqueue(
            session,
            rid,
            "readme_refresh",
            f"readme:{body.idempotency_key}",
            request.app.state.clock(),
        )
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
    repository_id: UUID, body: OperationRequest, request: Request
) -> Envelope[TaskAccepted]:
    """重新生成介绍。"""
    async with ready_database(request).transaction(immediate=True) as session:
        rid = await canonical_id(session, repository_id)
        task = await enrichment.enqueue(
            session,
            rid,
            "introduction_generate",
            f"intro:{body.idempotency_key}",
            request.app.state.clock(),
        )
        data = TaskAccepted.model_validate({"task_id": task.id, "status": task.status})
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


async def readme_view(session: AsyncSession, rid: str) -> Readme:
    """读取缓存，不将旧缓存误报为本次获取成功。"""
    row = await session.get(RepositoryReadmes, rid)
    saved = await session.get(ReadmeTranslations, rid)
    active = await enrichment.active(session, rid, "readme_refresh")
    return Readme.model_validate(
        {
            "repository_id": rid,
            "markdown": row.content if row else None,
            "translation_revision": saved.revision if saved else 0,
            "translation": (
                json.loads(saved.segments_json)
                if saved and row and row.content_hash == saved.content_hash else None
            ),
            "content_version": row.content_version if row else 0,
            "content_hash": row.content_hash if row else None,
            "source_url": row.source_url if row else None,
            "file_path": row.file_path if row else None,
            "branch": row.branch if row else None,
            "fetch_status": row.fetch_status if row else "pending",
            "fetched_at": row.fetched_at if row else None,
            "checked_at": row.checked_at if row else None,
            "usable_for_chat": bool(row and row.content and row.fetch_status != "not_found"),
            "error_code": row.error_code if row else None,
            "active_task_id": active.id if active else None,
            "manual_refresh_active": bool(active and active.trigger_type != "post_collection"),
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
        has_model = await session.scalar(
            select(AiModelConfigs.id).where(AiModelConfigs.enabled == 1).limit(1)
        )
        reason = message = None
        if not item.full_name.strip() or not item.url.strip():
            reason, message = "INSUFFICIENT_CONTEXT", "请刷新项目资料"
        elif not has_model:
            reason, message = "MODEL_NOT_CONFIGURED", "请先在设置中启用 AI 模型"
        return Detail(
            repository=item,
            source_period=period,
            aliases=aliases,
            readme=await readme_view(session, str(rid)),
            metadata_refresh_active=bool(
                await enrichment.active(session, str(rid), "metadata_refresh")
            ),
            metadata_fields=[
                MetadataField.model_validate({k: getattr(m, k) for k in MetadataField.model_fields})
                for m in metadata
            ],
            chat_gate=ActionGate(
                allowed=reason is None,
                reason_code=reason,
                message=message,
                confirmation_required=False,
            ),
        )
    raise APIError(404, "REPOSITORY_NOT_FOUND", "指定范围内无项目快照")


class TranslationBatch(Contract):
    content_version: int
    segments: list[str] = Field(min_length=1, max_length=32)
    model_id: UUID | None = None


class TranslationResult(Contract):
    model_id: UUID
    segments: list[str]


@router.post(
    "/repositories/{repository_id}/readme/translate",
    operation_id="translate_readme",
    summary="将当前 README 的正文片段翻译成简体中文",
)
async def translate_readme(
    repository_id: UUID, body: TranslationBatch, request: Request
) -> Envelope[TranslationResult]:
    if sum(map(len, body.segments)) > 2400 or any(not s.strip() for s in body.segments):
        raise APIError(422, "VALIDATION_ERROR", "翻译片段为空或过长")
    models = request.app.state.models
    async with ready_database(request).transaction() as session:
        rid = await canonical_id(session, repository_id)
        row = await session.get(RepositoryReadmes, rid)
        if not row or not row.content or row.content_version != body.content_version:
            raise APIError(409, "CONFLICT", "README 已变更，请刷新后再翻译")
        if any(segment not in row.content for segment in body.segments):
            raise APIError(409, "CONFLICT", "翻译片段与当前 README 不符，请刷新后重试")
        model = await models.introduction_model(session)
        if not model:
            raise APIError(409, "MODEL_NOT_CONFIGURED", "请先在系统设置中配置可用的中文介绍模型")
        if body.model_id and str(body.model_id) != model.id:
            raise APIError(409, "CONFLICT", "翻译模型已切换，请重新翻译")

    provider = await models.provider_for(model)
    try:
        async with asyncio.timeout(165):
            result = await translate_segments(provider, body.segments)
    except TimeoutError as exc:
        raise APIError(503, "UPSTREAM_UNAVAILABLE", "翻译超时，请重试") from exc
    except ProviderError as exc:
        raise APIError(503, "UPSTREAM_UNAVAILABLE", str(exc)) from exc
    except (ValueError, RecursionError) as exc:
        raise APIError(503, "UPSTREAM_UNAVAILABLE", "译文格式不完整，请重试") from exc
    return Envelope(
        data=TranslationResult(model_id=UUID(model.id), segments=result),
        data_epoch=request.app.state.runtime.data_epoch,
    )


class TranslationSave(Contract):
    content_hash: str
    revision: int = Field(ge=0)
    segments: dict[str, str] = Field(min_length=1)


@router.put(
    "/repositories/{repository_id}/readme/translation",
    operation_id="save_readme_translation",
    summary="保存完整中文译文，拒绝覆盖更新的原文或译文",
)
async def save_readme_translation(
    repository_id: UUID, body: TranslationSave, request: Request
) -> Envelope[int]:
    async with ready_database(request).transaction(immediate=True) as session:
        rid = await canonical_id(session, repository_id)
        row = await session.get(RepositoryReadmes, rid)
        if not row or not row.content or row.content_hash != body.content_hash:
            raise APIError(409, "CONFLICT", "README 已变更，请刷新后再翻译")
        saved = await session.get(ReadmeTranslations, rid)
        if body.revision != (saved.revision if saved else 0):
            raise APIError(409, "REVISION_CONFLICT", "已有更新的译文，请刷新后查看")
        if sum(map(len, body.segments)) > len(row.content) or any(
            not src.strip() or src not in row.content or not dst.strip()
            for src, dst in body.segments.items()
        ):
            raise APIError(422, "VALIDATION_ERROR", "译文片段与 README 不匹配")
        if not saved:
            saved = ReadmeTranslations(repository_id=rid)
            session.add(saved)
        saved.content_hash = body.content_hash
        saved.segments_json = json.dumps(body.segments, ensure_ascii=False)
        saved.revision = body.revision + 1
    return Envelope(data=body.revision + 1, data_epoch=request.app.state.runtime.data_epoch)
