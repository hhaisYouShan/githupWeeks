"""events 模块接口契约，业务实现后替换明确的 501 占位。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header
from starlette.responses import Response

from .errors import NotImplementedAPI
from .schemas import (
    ErrorResponse,
)

router = APIRouter(
    tags=["events"],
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
    "/events",
    operation_id="system_events",
    summary="全局状态事件",
    response_model=None,
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def system_events(last_event_id: Annotated[str | None, Header()] = None) -> None:
    """全局状态事件。"""
    raise NotImplementedAPI()


@router.get(
    "/generations/{generation_id}/events",
    operation_id="generation_events",
    summary="生成流及断线恢复",
    response_model=None,
    response_class=Response,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def generation_events(
    generation_id: UUID, last_event_id: Annotated[str | None, Header()] = None
) -> None:
    """生成流及断线恢复。"""
    raise NotImplementedAPI()
