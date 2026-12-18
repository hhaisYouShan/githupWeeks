"""collection 模块接口契约，业务实现后替换明确的 501 占位。"""


from fastapi import APIRouter
from .errors import NotImplementedAPI
from .schemas import (
    BatchAccepted,
    BatchRetry,
    CollectionOverview,
    Envelope,
    ErrorResponse,
    ManualCollection,
    TaskAccepted,
)

router = APIRouter(tags=["collection"], responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 500: {"model": ErrorResponse}, 501: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})


@router.get("/collection/overview", operation_id="collection_overview", summary="采集管理概览", response_model=Envelope[CollectionOverview])
async def collection_overview() -> Envelope[CollectionOverview]:
    """采集管理概览。"""
    raise NotImplementedAPI()


@router.post("/collection/run", operation_id="run_collection", summary="手动采集或确认替换在途", response_model=Envelope[TaskAccepted], status_code=202)
async def run_collection(body: ManualCollection) -> Envelope[TaskAccepted]:
    """手动采集或确认替换在途。"""
    raise NotImplementedAPI()


@router.post("/collection/metadata/retry", operation_id="retry_metadata", summary="批量重试失败资料", response_model=Envelope[BatchAccepted], status_code=202)
async def retry_metadata(body: BatchRetry) -> Envelope[BatchAccepted]:
    """批量重试失败资料。"""
    raise NotImplementedAPI()


@router.post("/collection/introductions/retry", operation_id="retry_introductions", summary="批量重试失败介绍", response_model=Envelope[BatchAccepted], status_code=202)
async def retry_introductions(body: BatchRetry) -> Envelope[BatchAccepted]:
    """批量重试失败介绍。"""
    raise NotImplementedAPI()
