"""backup 模块接口契约，业务实现后替换明确的 501 占位。"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Query, UploadFile
from starlette.responses import Response

from .errors import NotImplementedAPI
from .schemas import (
    Backup,
    DatabaseInfo,
    Deleted,
    Envelope,
    ErrorResponse,
    OperationRequest,
    Page,
    RestorePreview,
    RestoreRequest,
    RestoreStatus,
    TaskAccepted,
)

router = APIRouter(
    tags=["backup"],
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
    "/data/info",
    operation_id="database_info",
    summary="数据库信息",
    response_model=Envelope[DatabaseInfo],
)
async def database_info() -> Envelope[DatabaseInfo]:
    """数据库信息。"""
    raise NotImplementedAPI()


@router.get(
    "/backups",
    operation_id="list_backups",
    summary="备份记录",
    response_model=Envelope[Page[Backup]],
)
async def list_backups(page: PageNumber = 1) -> Envelope[Page[Backup]]:
    """备份记录。"""
    raise NotImplementedAPI()


@router.post(
    "/backups",
    operation_id="create_backup",
    summary="创建备份任务",
    response_model=Envelope[TaskAccepted],
    status_code=202,
)
async def create_backup(body: OperationRequest) -> Envelope[TaskAccepted]:
    """创建备份任务。"""
    raise NotImplementedAPI()


@router.get(
    "/backups/{backup_id}",
    operation_id="get_backup",
    summary="备份状态",
    response_model=Envelope[Backup],
)
async def get_backup(backup_id: UUID) -> Envelope[Backup]:
    """备份状态。"""
    raise NotImplementedAPI()


@router.get(
    "/backups/{backup_id}/download",
    operation_id="download_backup",
    summary="下载 ZIP",
    response_model=None,
    response_class=Response,
    responses={
        200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
async def download_backup(backup_id: UUID) -> None:
    """下载 ZIP。"""
    raise NotImplementedAPI()


@router.get(
    "/data/export",
    operation_id="export_data",
    summary="导出允许字段",
    response_model=None,
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/json": {"schema": {"type": "string", "format": "binary"}},
                "text/csv": {"schema": {"type": "string", "format": "binary"}},
            }
        }
    },
)
async def export_data(format: Literal["json", "csv"] = "json") -> None:
    """导出允许字段。"""
    raise NotImplementedAPI()


@router.post(
    "/restores/preview",
    operation_id="preview_restore",
    summary="上传 ZIP 校验预览",
    response_model=Envelope[RestorePreview],
)
async def preview_restore(file: Annotated[UploadFile, File()]) -> Envelope[RestorePreview]:
    """上传 ZIP 校验预览。"""
    raise NotImplementedAPI()


@router.delete(
    "/restores/preview/{preview_id}",
    operation_id="discard_preview",
    summary="取消预览",
    response_model=Envelope[Deleted],
)
async def discard_preview(preview_id: UUID) -> Envelope[Deleted]:
    """取消预览。"""
    raise NotImplementedAPI()


@router.post(
    "/restores",
    operation_id="start_restore",
    summary="确认覆盖恢复",
    response_model=Envelope[RestoreStatus],
    status_code=202,
)
async def start_restore(body: RestoreRequest) -> Envelope[RestoreStatus]:
    """确认覆盖恢复。"""
    raise NotImplementedAPI()


@router.get(
    "/restores/{restore_id}",
    operation_id="restore_status",
    summary="恢复进度",
    response_model=Envelope[RestoreStatus],
)
async def restore_status(restore_id: UUID) -> Envelope[RestoreStatus]:
    """恢复进度。"""
    raise NotImplementedAPI()
