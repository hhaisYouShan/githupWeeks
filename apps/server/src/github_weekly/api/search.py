"""search 模块接口契约，业务实现后替换明确的 501 占位。"""

from typing import Annotated, Literal
from fastapi import APIRouter, Query
from .errors import NotImplementedAPI
from .schemas import (
    Envelope,
    ErrorResponse,
    Page,
    SearchItem,
)

router = APIRouter(tags=["search"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
PageNumber = Annotated[int, Query(ge=1)]


@router.get("/search", operation_id="search", summary="多关键词搜索", response_model=Envelope[Page[SearchItem]])
async def search(q: Annotated[str, Query(min_length=1)], page: PageNumber = 1, language: str | None = None, sort: Literal['relevance','last_seen','appearance_count','stars_total','stars_period','rank'] = 'relevance', direction: Literal['asc','desc'] = 'desc') -> Envelope[Page[SearchItem]]:
    """多关键词搜索。"""
    raise NotImplementedAPI()
