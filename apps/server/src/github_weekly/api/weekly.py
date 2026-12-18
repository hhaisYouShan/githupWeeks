"""weekly 模块接口契约，业务实现后替换明确的 501 占位。"""

from datetime import date
from typing import Literal
from fastapi import APIRouter
from .errors import NotImplementedAPI
from .schemas import (
    Archive,
    Envelope,
    ErrorResponse,
    Weekly,
)

router = APIRouter(tags=["weekly"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


@router.get("/weekly", operation_id="weekly", summary="默认最新有效榜单或指定周期；unknown 表示未知语言", response_model=Envelope[Weekly])
async def weekly(period_date: date | None = None, appearance: Literal['all','first','continuous','again'] = 'all', language: str | None = None, sort: Literal['rank','stars_period','stars_total','forks_total'] = 'rank') -> Envelope[Weekly]:
    """默认最新有效榜单或指定周期；unknown 表示未知语言。"""
    raise NotImplementedAPI()


@router.get("/periods", operation_id="periods", summary="完整归档周期", response_model=Envelope[Archive])
async def periods() -> Envelope[Archive]:
    """完整归档周期。"""
    raise NotImplementedAPI()


@router.get("/periods/missed", operation_id="missed_periods", summary="漏采周期", response_model=Envelope[Archive])
async def missed_periods() -> Envelope[Archive]:
    """漏采周期。"""
    raise NotImplementedAPI()
