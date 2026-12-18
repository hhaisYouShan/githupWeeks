"""repository 模块接口契约，业务实现后替换明确的 501 占位。"""

from datetime import date
from uuid import UUID
from fastapi import APIRouter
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
async def repository_history(repository_id: UUID) -> Envelope[History]:
    """完整历史及缺口。"""
    raise NotImplementedAPI()


@router.get("/repositories/{repository_id}/readme", operation_id="get_readme", summary="README 缓存", response_model=Envelope[Readme])
async def get_readme(repository_id: UUID) -> Envelope[Readme]:
    """README 缓存。"""
    raise NotImplementedAPI()


@router.post("/repositories/{repository_id}/readme/refresh", operation_id="refresh_readme", summary="手动刷新", response_model=Envelope[TaskAccepted], status_code=202)
async def refresh_readme(repository_id: UUID, body: OperationRequest) -> Envelope[TaskAccepted]:
    """手动刷新。"""
    raise NotImplementedAPI()


@router.post("/repositories/{repository_id}/introduction/regenerate", operation_id="regenerate_introduction", summary="重新生成介绍", response_model=Envelope[TaskAccepted], status_code=202)
async def regenerate_introduction(repository_id: UUID, body: OperationRequest) -> Envelope[TaskAccepted]:
    """重新生成介绍。"""
    raise NotImplementedAPI()
