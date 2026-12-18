"""task 模块接口契约，业务实现后替换明确的 501 占位。"""

from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Query
from .errors import NotImplementedAPI
from .schemas import (
    CursorPage,
    Envelope,
    ErrorResponse,
    Page,
    RawData,
    RetryRequest,
    Task,
    TaskAccepted,
    TaskDetail,
    TaskEvent,
    TaskStatus,
    TaskType,
)

router = APIRouter(tags=["task"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
PageNumber = Annotated[int, Query(ge=1)]


@router.get("/tasks", operation_id="list_tasks", summary="任务分页", response_model=Envelope[Page[Task]])
async def list_tasks(page: PageNumber = 1, task_type: TaskType | None = None, status: TaskStatus | None = None, period_id: UUID | None = None, repository_id: UUID | None = None) -> Envelope[Page[Task]]:
    """任务分页。"""
    raise NotImplementedAPI()


@router.get("/tasks/{task_id}", operation_id="task_detail", summary="任务详情", response_model=Envelope[TaskDetail])
async def task_detail(task_id: UUID) -> Envelope[TaskDetail]:
    """任务详情。"""
    raise NotImplementedAPI()


@router.get("/tasks/{task_id}/events", operation_id="task_events", summary="日志按ID升序每100条", response_model=Envelope[CursorPage[TaskEvent]])
async def task_events(task_id: UUID, after_id: int | None = None) -> Envelope[CursorPage[TaskEvent]]:
    """日志按ID升序每100条。"""
    raise NotImplementedAPI()


@router.get("/tasks/{task_id}/raw/{raw_id}", operation_id="task_raw", summary="脱敏原始响应", response_model=Envelope[RawData])
async def task_raw(task_id: UUID, raw_id: UUID) -> Envelope[RawData]:
    """脱敏原始响应。"""
    raise NotImplementedAPI()


@router.post("/tasks/{task_id}/retry", operation_id="retry_task", summary="重试指定失败任务", response_model=Envelope[TaskAccepted], status_code=202)
async def retry_task(task_id: UUID, body: RetryRequest) -> Envelope[TaskAccepted]:
    """重试指定失败任务。"""
    raise NotImplementedAPI()
