"""favorite 模块接口契约，业务实现后替换明确的 501 占位。"""

from typing import Literal
from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Query
from .errors import NotImplementedAPI
from .schemas import (
    Envelope,
    ErrorResponse,
    FavoriteState,
    Page,
    Repository,
)

router = APIRouter(tags=["favorite"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
PageNumber = Annotated[int, Query(ge=1)]


@router.get("/favorites", operation_id="favorites", summary="收藏列表", response_model=Envelope[Page[Repository]])
async def favorites(page: PageNumber = 1, q: str | None = None, language: str | None = None, sort: Literal['favorited_at','stars_total'] = 'favorited_at') -> Envelope[Page[Repository]]:
    """收藏列表。"""
    raise NotImplementedAPI()


@router.get("/repositories/{repository_id}/favorite", operation_id="get_favorite", summary="读取真实收藏状态", response_model=Envelope[FavoriteState])
async def get_favorite(repository_id: UUID) -> Envelope[FavoriteState]:
    """读取真实收藏状态。"""
    raise NotImplementedAPI()


@router.put("/repositories/{repository_id}/favorite", operation_id="add_favorite", summary="幂等收藏", response_model=Envelope[FavoriteState])
async def add_favorite(repository_id: UUID) -> Envelope[FavoriteState]:
    """幂等收藏。"""
    raise NotImplementedAPI()


@router.delete("/repositories/{repository_id}/favorite", operation_id="remove_favorite", summary="幂等取消", response_model=Envelope[FavoriteState])
async def remove_favorite(repository_id: UUID) -> Envelope[FavoriteState]:
    """幂等取消。"""
    raise NotImplementedAPI()
