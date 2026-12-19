"""collection 模块接口契约，业务实现后替换明确的 501 占位。"""

from uuid import UUID

from fastapi import APIRouter, Request

from github_weekly.infrastructure.database.connection import Database
from github_weekly.modules.scheduler import periods
from github_weekly.modules.task import queue

from .errors import APIError, NotImplementedAPI
from .schemas import (
    BatchAccepted,
    BatchRetry,
    CollectionOverview,
    Envelope,
    ErrorResponse,
    ManualCollection,
    TaskAccepted,
    TaskStatus,
)

router = APIRouter(tags=["collection"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


@router.get("/collection/overview", operation_id="collection_overview", summary="采集管理概览", response_model=Envelope[CollectionOverview])
async def collection_overview() -> Envelope[CollectionOverview]:
    """采集管理概览。"""
    raise NotImplementedAPI()


@router.post("/collection/run", operation_id="run_collection", summary="手动采集或确认替换在途", response_model=Envelope[TaskAccepted], status_code=202)
async def run_collection(body: ManualCollection, request: Request) -> Envelope[TaskAccepted]:
    """持久化受理手动采集，202 不代表执行成功。"""
    database: Database | None = getattr(request.app.state, "database", None)
    if not request.app.state.runtime.ready or database is None:
        raise APIError(503, "MAINTENANCE", "系统尚未就绪")
    now = request.app.state.clock()
    async with database.transaction(immediate=True) as session:
        await periods.reconcile(session, now)
        task = await queue.manual(session, body, now)
        status: TaskStatus
        match task.status:
            case "queued" | "running" | "succeeded" | "failed" | "cancelled" | "interrupted" as valid_status:
                status = valid_status
            case _:
                raise ValueError("持久化任务状态无效")
        data = TaskAccepted(task_id=UUID(task.id), status=status)
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.post("/collection/metadata/retry", operation_id="retry_metadata", summary="批量重试失败资料", response_model=Envelope[BatchAccepted], status_code=202)
async def retry_metadata(body: BatchRetry) -> Envelope[BatchAccepted]:
    """批量重试失败资料。"""
    raise NotImplementedAPI()


@router.post("/collection/introductions/retry", operation_id="retry_introductions", summary="批量重试失败介绍", response_model=Envelope[BatchAccepted], status_code=202)
async def retry_introductions(body: BatchRetry) -> Envelope[BatchAccepted]:
    """批量重试失败介绍。"""
    raise NotImplementedAPI()
