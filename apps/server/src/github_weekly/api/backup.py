"""backup 模块接口契约，业务实现后替换明确的 501 占位。"""

import json
import sqlite3
import tempfile
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from zipfile import ZIP_DEFLATED, ZipFile

from anyio import to_thread
from starlette.background import BackgroundTask
from starlette.responses import FileResponse
from uuid import UUID

from fastapi import APIRouter, File, Query, Request, UploadFile
from starlette.responses import Response
from sqlalchemy import text

from .task import ready_database

from .errors import APIError, NotImplementedAPI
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
    "/system/database",
    operation_id="database_info",
    summary="数据库信息",
    response_model=Envelope[DatabaseInfo],
)
async def database_info(request: Request) -> Envelope[DatabaseInfo]:
    """在同一 SQLite 读取快照中查询数据库信息。"""
    database = ready_database(request)
    epoch = request.app.state.runtime.data_epoch
    async with database.transaction() as session:
        await session.execute(text("BEGIN"))
        result = await session.execute(text("""
            SELECT
                (SELECT version_num FROM alembic_version) AS schema_version,
                (SELECT page_count FROM pragma_page_count) *
                    (SELECT page_size FROM pragma_page_size) AS size_bytes,
                (SELECT count(*) FROM weekly_snapshots) AS snapshot_count,
                (SELECT count(*) FROM repositories WHERE identity_status != 'merged') AS repository_count,
                (SELECT count(*) FROM favorites) AS favorite_count,
                (SELECT count(*) FROM chat_sessions) AS session_count
        """))
        info = DatabaseInfo.model_validate(dict(result.mappings().one()))
    return Envelope(data=info, data_epoch=epoch)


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


def _build_export(source: Path, directory: Path) -> Path:
    """仅复制 SQLite 数据库，不访问系统 Keyring 或其他运行目录。"""
    snapshot = directory / "database.sqlite3"
    archive = directory / "github-weekly-backup.zip"
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as origin:
        with closing(sqlite3.connect(snapshot)) as target:
            origin.backup(target, pages=256, sleep=0.05)
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid database integrity")
            if target.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("Invalid foreign keys")
            version = target.execute("SELECT version_num FROM alembic_version").fetchall()
            if len(version) != 1:
                raise ValueError("Invalid schema version")
            # 导出副本清除凭证引用；原数据库及 Keyring 不受影响。
            target.execute("UPDATE ai_model_configs SET secret_ref=NULL")
            target.execute(
                "UPDATE app_settings SET value_json=? WHERE key='github_settings'",
                (json.dumps({"secret_ref": None}),),
            )
            target.commit()
            target.execute("PRAGMA journal_mode=DELETE")
            target.execute("VACUUM")
            if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Invalid sanitized database")
    with snapshot.open("rb") as stream:
        digest = sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    manifest = {
        "format_version": 1,
        "schema_version": version[0][0],
        "database": "database.sqlite3",
        "size_bytes": snapshot.stat().st_size,
        "sha256": digest.hexdigest(),
    }
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, allowZip64=True) as output:
        output.write(snapshot, "database.sqlite3")
        output.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
    with ZipFile(archive) as output:
        if output.testzip() is not None:
            raise ValueError("Invalid archive")
    snapshot.unlink()
    return archive


@router.get(
    "/backup/export",
    operation_id="export_backup",
    summary="下载一致性备份",
    response_class=Response,
    responses={
        200: {"content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}}}
    },
)
async def export_backup(request: Request) -> FileResponse:
    """生成独立临时 ZIP，下载结束后清理，不创建历史备份记录。"""
    database = ready_database(request)
    source = Path(str(database.engine.url.database)).resolve()
    temporary = tempfile.TemporaryDirectory(prefix="ghw-export-", dir=source.parent)
    try:
        archive = await to_thread.run_sync(_build_export, source, Path(temporary.name))
        return FileResponse(
            archive,
            media_type="application/zip",
            filename="github-weekly-backup.zip",
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(temporary.cleanup),
        )
    except BaseException as exc:
        temporary.cleanup()
        if isinstance(exc, Exception):
            raise APIError(500, "STORAGE_FAILURE", "备份生成或完整性校验失败") from None
        raise
