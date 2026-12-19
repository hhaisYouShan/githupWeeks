"""favorite 模块接口契约，业务实现后替换明确的 501 占位。"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    Favorites,
    Repositories,
    RepositoryRedirects,
)
from github_weekly.modules.snapshot.queries import _items, periods

from .errors import APIError
from .schemas import (
    Envelope,
    ErrorResponse,
    FavoriteState,
    Page,
    Repository,
)
from .task import ready_database

router = APIRouter(
    tags=["favorite"],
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
    "/favorites",
    operation_id="favorites",
    summary="收藏列表",
    response_model=Envelope[Page[Repository]],
)
async def favorites(
    request: Request,
    page: PageNumber = 1,
    q: str | None = None,
    language: str | None = None,
    sort: Literal["favorited_at", "stars_total"] = "favorited_at",
) -> Envelope[Page[Repository]]:
    """收藏列表。"""
    async with ready_database(request).transaction() as session:
        ids = set(await session.scalars(select(Favorites.repository_id)))
        found: dict[UUID, Repository] = {}
        for period in await periods(session):
            if period.snapshot_id is None or len(found) == len(ids):
                continue
            for item in await _items(session, period.snapshot_id, period.period_start_date):
                if str(item.id) in ids and item.id not in found:
                    found[item.id] = item
        items = [
            item
            for item in found.values()
            if (not q or q.casefold() in item.full_name.casefold())
            and (language is None or (item.language or "").casefold() == language.casefold())
        ]
        items.sort(key=lambda item: (item.favorited_at or 0, str(item.id)), reverse=True)
        if sort == "stars_total":
            items.sort(
                key=lambda item: (
                    item.metrics.stars_total is not None,
                    item.metrics.stars_total or 0,
                ),
                reverse=True,
            )
        total = len(items)
        data = Page[Repository](
            items=items[(page - 1) * 20 : page * 20],
            total=total,
            page=page,
            page_size=20,
            total_pages=(total + 19) // 20,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/repositories/{repository_id}/favorite",
    operation_id="get_favorite",
    summary="读取真实收藏状态",
    response_model=Envelope[FavoriteState],
)
async def get_favorite(repository_id: UUID, request: Request) -> Envelope[FavoriteState]:
    """读取真实收藏状态。"""
    return await change_favorite(repository_id, request, None)


@router.put(
    "/repositories/{repository_id}/favorite",
    operation_id="add_favorite",
    summary="幂等收藏",
    response_model=Envelope[FavoriteState],
)
async def add_favorite(repository_id: UUID, request: Request) -> Envelope[FavoriteState]:
    """幂等收藏。"""
    return await change_favorite(repository_id, request, True)


@router.delete(
    "/repositories/{repository_id}/favorite",
    operation_id="remove_favorite",
    summary="幂等取消",
    response_model=Envelope[FavoriteState],
)
async def remove_favorite(repository_id: UUID, request: Request) -> Envelope[FavoriteState]:
    """幂等取消。"""
    return await change_favorite(repository_id, request, False)


async def canonical_id(session: AsyncSession, repository_id: UUID) -> str:
    """跟随已持久化重定向，不凭名称猜测身份。"""
    current = str(repository_id)
    visited: set[str] = set()
    while current not in visited:
        visited.add(current)
        repo = await session.get(Repositories, current)
        if repo is None:
            raise APIError(404, "REPOSITORY_NOT_FOUND", "项目不存在")
        redirect = await session.get(RepositoryRedirects, current)
        if redirect is None:
            return current
        current = redirect.target_repository_id
    raise APIError(500, "INTERNAL_ERROR", "项目身份重定向异常")


async def change_favorite(
    repository_id: UUID, request: Request, desired: bool | None
) -> Envelope[FavoriteState]:
    async with ready_database(request).transaction(immediate=desired is not None) as session:
        rid = await canonical_id(session, repository_id)
        favorite = await session.get(Favorites, rid)
        if desired is True and favorite is None:
            favorite = Favorites(repository_id=rid, created_at=request.app.state.clock())
            session.add(favorite)
        elif desired is False and favorite is not None:
            await session.delete(favorite)
            favorite = None
        data = FavoriteState(
            repository_id=UUID(rid),
            favorite=favorite is not None,
            favorited_at=favorite.created_at if favorite else None,
        )
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)
