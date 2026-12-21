"""backup 模块接口契约，业务实现后替换明确的 501 占位。"""

import asyncio
import json
import sqlite3
import tempfile
from contextlib import closing
from hashlib import sha256
from typing import Annotated
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from anyio import to_thread
from starlette.responses import FileResponse

from fastapi import APIRouter, File, Form, Request, UploadFile
from starlette.responses import Response
from sqlalchemy import text

from github_weekly.bootstrap.restore_service import restore_database
from github_weekly.bootstrap.upload_gate import (
    MAX_ARCHIVE_BYTES,
)
from github_weekly.infrastructure.database.backup_validation import (
    validate_archive,
)
from github_weekly.infrastructure.database.verification import SCHEMA_REVISION

from .task import ready_database

from .errors import APIError
from .schemas import (
    DatabaseInfo,
    Envelope,
    ErrorResponse,
    RestoreResult,
)

class ExportResponse(FileResponse):
    """响应中断时也释放临时目录。"""

    def __init__(self, path: Path, temporary: tempfile.TemporaryDirectory[str]) -> None:
        super().__init__(
            path, media_type="application/zip",
            filename="github-weekly-backup.zip",
            headers={"Cache-Control": "no-store"},
        )
        self.temporary = temporary

    async def __call__(self, scope, receive, send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.temporary.cleanup()


router = APIRouter(
    tags=["backup"],
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        501: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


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
                "UPDATE app_settings SET value_json=json_remove(value_json, '$.secret_ref') "
                "WHERE key='github_settings'"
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
        return ExportResponse(archive, temporary)
    except BaseException as exc:
        temporary.cleanup()
        if isinstance(exc, Exception):
            raise APIError(500, "STORAGE_FAILURE", "备份生成或完整性校验失败") from None
        raise


async def _save_restore_upload(
    file: UploadFile,
    destination: Path,
) -> None:
    total = 0

    with destination.open("xb") as target:
        while chunk := await file.read(
            1024 * 1024
        ):
            total += len(chunk)

            if total > MAX_ARCHIVE_BYTES:
                raise APIError(
                    422,
                    "VALIDATION_ERROR",
                    "备份文件超过大小限制",
                )

            await to_thread.run_sync(
                target.write,
                chunk,
            )

    if total == 0:
        raise APIError(
            422,
            "VALIDATION_ERROR",
            "备份文件为空",
        )


async def _finish_restore(
    request: Request,
    candidate: Path,
) -> RestoreResult:
    """请求取消时仍等待恢复事务安全结束。"""

    task = asyncio.create_task(
        restore_database(
            request.app,
            candidate,
        )
    )

    try:
        return await asyncio.shield(task)

    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break

        if not task.cancelled():
            task.exception()

        raise


@router.post(
    "/backup/restore",
    operation_id="restore_backup",
    summary="上传备份并覆盖恢复数据库",
    response_model=Envelope[RestoreResult],
)
async def restore_backup(
    request: Request,
    file: Annotated[UploadFile, File()],
    confirm: Annotated[bool, Form()],
) -> Envelope[RestoreResult]:

    if not confirm:
        raise APIError(
            422,
            "VALIDATION_ERROR",
            "必须确认覆盖当前数据库",
        )

    state = request.app.state
    gate = state.request_gate

    if gate.restore_lock.locked():
        raise APIError(
            409,
            "CONFLICT",
            "已有数据库恢复正在执行",
        )

    async with gate.restore_lock:
        database = ready_database(request)

        source = Path(
            str(database.engine.url.database)
        ).resolve()

        with tempfile.TemporaryDirectory(
            prefix="ghw-restore-upload-",
            dir=source.parent,
        ) as temporary:
            directory = Path(temporary)
            archive = directory / "backup.zip"
            candidate = directory / "candidate.sqlite3"

            try:
                await _save_restore_upload(
                    file,
                    archive,
                )

                await to_thread.run_sync(
                    validate_archive,
                    archive,
                    candidate,
                    SCHEMA_REVISION,
                )

            except APIError:
                raise

            except OSError:
                raise APIError(
                    500,
                    "STORAGE_FAILURE",
                    "备份文件读取或存储失败",
                ) from None

            except Exception:
                raise APIError(
                    422,
                    "VALIDATION_ERROR",
                    "备份格式、版本或完整性校验失败",
                ) from None

            finally:
                await file.close()

            result = await _finish_restore(
                request,
                candidate,
            )

            return Envelope(
                data=result,
                data_epoch=result.data_epoch,
            )
