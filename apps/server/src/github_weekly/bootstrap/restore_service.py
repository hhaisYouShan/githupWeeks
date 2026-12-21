"""数据库覆盖恢复业务编排。"""

import asyncio
from pathlib import Path
from uuid import uuid4

import structlog
from fastapi import FastAPI
from sqlalchemy import text

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import RestoreResult
from github_weekly.bootstrap.lifecycle import drain_services
from github_weekly.bootstrap.restore_state import rebuild_restored_state
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.database.restore_storage import RestoreStorage
from github_weekly.infrastructure.database.restore_transaction import RestoreTransaction
from github_weekly.infrastructure.database.verification import verify_database

logger = structlog.get_logger(__name__)


async def restore_database(
    app: FastAPI,
    candidate: Path,
) -> RestoreResult:
    """调用者必须持有 restore_lock，候选数据库已离线校验。"""

    state = app.state
    runtime = state.runtime
    gate = state.request_gate

    if not runtime.ready or runtime.maintenance_reason:
        raise APIError(
            503,
            "MAINTENANCE",
            "系统当前不可执行恢复",
        )

    old_database: Database = state.database
    old_epoch = runtime.data_epoch
    old_missing = list(runtime.missing_credentials)

    source = Path(
        str(old_database.engine.url.database)
    ).resolve()

    storage = RestoreStorage(
        source,
        state.data_root / "recovery",
    )

    if any(
        path.exists()
        for path in (
            storage.journal,
            storage.safety,
            storage.staged,
        )
    ):
        runtime.enter_maintenance(
            "DATABASE_RECOVERY_REQUIRED"
        )
        raise APIError(
            503,
            "MAINTENANCE",
            "存在未完成的数据库恢复事务",
        )

    transaction = RestoreTransaction(storage)
    restore_id = uuid4()
    runtime.active_restore_id = restore_id

    new_database: Database | None = None
    old_closed = False
    committed = False

    try:
        chat = state.chat

        # 进入维护状态并等待已准入请求、
        # 流式响应、后台 Worker 及对话任务结束。
        await drain_services(
            runtime,
            gate,
            state.workers,
            chat.jobs,
            close_chat_admission=chat.close_admission,
        )

        await chat.drain()
        await chat.models.retire()

        # 保留 workers 列表对象，供 lifespan 最终清理使用。
        state.workers.clear()

        await old_database.close()
        old_closed = True
        state.database = None

        # 文件操作全部在线程中执行，避免阻塞事件循环。
        await asyncio.to_thread(
            transaction.install,
            candidate,
        )

        new_database, _, _ = await initialize_database(
            source,
            clock=state.clock,
        )

        epoch, missing = await rebuild_restored_state(
            new_database,
            state.clock(),
        )

        await verify_database(new_database)

        # 在安全副本仍存在时确认业务状态已经持久化。
        async with new_database.transaction() as session:
            persisted = (
                await session.execute(
                    text("""
                        SELECT data_epoch,
                               maintenance_mode,
                               scheduler_paused
                        FROM system_state
                        WHERE id = 1
                    """)
                )
            ).one()

        if (
            persisted[0] != str(epoch)
            or persisted[1] != 0
            or persisted[2] != 0
        ):
            raise RuntimeError(
                "Restored database state mismatch"
            )

        # 此时业务事务已经结束，数据库已通过验证。
        # finish 只清理恢复日志和安全副本，
        # 不替换当前数据库文件。
        await asyncio.to_thread(
            transaction.commit
        )
        committed = True

        # 直接复用已经验证的数据库连接，
        # 避免删除安全副本后再次打开数据库。
        state.database = new_database
        runtime.data_epoch = epoch
        runtime.missing_credentials = missing

        runtime.leave_maintenance()

        state.workers.extend(
            state.start_workers(
                app,
                new_database,
            )
        )

        return RestoreResult(
            id=restore_id,
            status="succeeded",
            data_epoch=epoch,
            missing_credentials=missing,
        )

    except Exception as exc:
        runtime.enter_maintenance(
            "DATABASE_RECOVERY_REQUIRED"
        )

        logger.error(
            "database.restore_failed",
            module="system",
            error_type=type(exc).__name__,
            committed=committed,
        )

        # 排空失败或旧连接关闭失败：
        # 不替换文件，不启动第二套 Worker。
        if not old_closed:
            raise APIError(
                503,
                "MAINTENANCE",
                "恢复未完成，系统已暂停以保护数据库",
            ) from None

        try:
            if new_database is not None:
                await new_database.close()

            state.database = None

            # 提交完成后安全副本可能已删除，
            # 禁止假装仍能回滚。
            if committed:
                raise RuntimeError(
                    "Restore already committed"
                )

            await asyncio.to_thread(
                transaction.rollback
            )

            recovered, recovered_epoch, reason = (
                await initialize_database(
                    source,
                    clock=state.clock,
                )
            )

            state.database = recovered

            if recovered_epoch != old_epoch or reason:
                raise RuntimeError(
                    "Rollback database state mismatch"
                )

            runtime.data_epoch = recovered_epoch
            runtime.missing_credentials = old_missing
            runtime.leave_maintenance()

            state.workers.extend(
                state.start_workers(
                    app,
                    recovered,
                )
            )

        except Exception as rollback_error:
            runtime.enter_maintenance(
                "DATABASE_RECOVERY_REQUIRED"
            )

            logger.error(
                "database.rollback_failed",
                module="system",
                error_type=type(
                    rollback_error
                ).__name__,
            )

            raise APIError(
                503,
                "MAINTENANCE",
                "数据库恢复失败，系统已进入安全维护状态",
            ) from None

        raise APIError(
            500,
            "STORAGE_FAILURE",
            "数据库恢复失败，已恢复原数据库",
        ) from None

    finally:
        runtime.active_restore_id = None
