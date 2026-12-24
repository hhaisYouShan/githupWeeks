"""FastAPI 组合入口，基础服务与业务就绪状态分离。"""

import asyncio
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from github_weekly.api.errors import (
    APIError,
    api_error_handler,
    http_error_handler,
    validation_handler,
)
from github_weekly.api.middleware import RequestMiddleware
from github_weekly.api.openapi import install_openapi
from github_weekly.api.router import router as api_router
from github_weekly.bootstrap.config import Settings
from github_weekly.bootstrap.runtime import Runtime, prepare_directories, verify_production_paths
from github_weekly.bootstrap.request_gate import RequestGate, RestoreGateMiddleware
from github_weekly.bootstrap.upload_gate import (
    RestoreUploadLimitMiddleware,
)
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.database.restore_storage import RestoreStorage
from github_weekly.infrastructure.logging.config import configure_logging
from github_weekly.infrastructure.security.instance import InstanceLock
from github_weekly.infrastructure.security.secrets import SecretStore
from github_weekly.modules.ai_chat import generation
from github_weekly.modules.ai_introduction import service as introductions
from github_weekly.modules.scheduler import periods, policy
from github_weekly.modules.settings.github_service import SettingsService
from github_weekly.modules.settings.model_service import ModelService
from github_weekly.modules.system.router import router
from github_weekly.modules.task import enrichment, execute_collection, queue
from github_weekly.shared.time import utc_ms

logger = structlog.get_logger(__name__)


async def collection_loop(app: FastAPI, database: Database) -> None:
    """启动恢复后持续领取任务，正常计划与唤醒补偿分别处理。"""
    previous = app.state.clock()
    while app.state.runtime.ready:
        now = app.state.clock()
        scheduled = policy.scheduled_at(policy.monday_of(now))
        trigger: periods.Trigger = "poll"
        if now - previous > 5000:
            trigger = "wakeup"
        elif previous < scheduled <= now:
            trigger = "scheduled"
        previous = now
        if app.state.runtime.ready:
            try:
                async with database.transaction(immediate=True) as session:
                    await periods.schedule(session, now, trigger)
                    claim = await queue.claim(session, now)
                if claim:
                    await execute_collection(database, claim)
                    previous = app.state.clock()
            except Exception as exc:
                app.state.runtime.enter_maintenance("DATABASE_RECOVERY_REQUIRED")
                logger.error(
                    "collection.loop_failed",
                    module="collection",
                    message="调度异常，暂停采集以保护持久化状态",
                    error_type=type(exc).__name__,
                )
                return
        await asyncio.sleep(0.5)


def start_workers(
    app: FastAPI,
    database: Database,
) -> list[asyncio.Task[None]]:
    """先完成服务构造，再启动后台任务。"""

    workers: list[asyncio.Task[None]] = []

    runtime = app.state.runtime
    runtime.ready = False

    # 服务构造失败时不得启动任何 Worker。
    models = ModelService(
        database,
        app.state.secrets,
    )

    chat = generation.ChatService(
        database,
        models,
    )

    settings = SettingsService(
        database,
        app.state.secrets,
    )

    app.state.chat = chat
    app.state.models = models

    try:
        workers.append(
            asyncio.create_task(
                collection_loop(app, database)
            )
        )

        workers.append(
            asyncio.create_task(
                introductions.worker(
                    database,
                    models,
                    runtime,
                )
            )
        )

        for manual in (False, True):
            workers.append(
                asyncio.create_task(
                    enrichment.worker(
                        database,
                        settings,
                        runtime,
                        manual=manual,
                    )
                )
            )

    except BaseException:
        runtime.ready = False
        chat.close_admission()

        for worker in workers:
            worker.cancel()

        raise

    # 同步函数执行期间没有 await，
    # 新任务正常情况下尚未进入业务循环。
    runtime.ready = True

    return workers


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    root = config.data_dir.resolve()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        prepare_directories(root)
        if config.environment == "production":
            verify_production_paths(root)
        lock = InstanceLock(root / "runtime" / "instance.lock")
        lock.acquire()
        workers: list[asyncio.Task[None]] = []
        app.state.workers = workers
        database: Database | None = None
        try:
            configure_logging(config.log_level, root / "logs")
            # 实例锁已持有，不存在其他合法实例的活动上传或下载。
            # 只清理传输临时目录，不触碰恢复日志、安全副本及暂存数据库。
            for pattern in ("ghw-export-*", "ghw-restore-upload-*"):
                for directory in (root / "database").glob(pattern):
                    if directory.is_dir() and not directory.is_symlink():
                        try:
                            await asyncio.to_thread(
                                shutil.rmtree, directory
                            )
                        except OSError:
                            logger.warning(
                                "backup.cleanup_failed",
                                module="system",
                            )
            vault = None
            if config.secret_backend == "encrypted_file":
                from github_weekly.infrastructure.security.encrypted_store import EncryptedStore

                if config.master_key_file is None:
                    raise RuntimeError("缺少主密钥配置")
                vault = EncryptedStore(
                    config.credentials_dir or root / "secrets", config.master_key_file
                )
            app.state.secrets = SecretStore(root, vault=vault)
            logger.info("system.started", module="system", message="基础服务启动")
            app.state.database = None
            try:
                storage = RestoreStorage(
                    root / "database" / "github_weekly.sqlite3", root / "recovery"
                )
                await asyncio.to_thread(storage.recover_at_startup)
                database, epoch, reason = await initialize_database(
                    root / "database" / "github_weekly.sqlite3",
                    allow_migration=config.environment != "production",
                )
                app.state.database = database
                app.state.runtime.data_epoch = epoch
                if reason:
                    app.state.runtime.enter_maintenance(reason)
            except Exception as exc:
                app.state.runtime.enter_maintenance("DATABASE_RECOVERY_REQUIRED")
                logger.error(
                    "database.startup_failed",
                    module="system",
                    message="数据库启动检查失败",
                    error_type=type(exc).__name__,
                )
            if database is not None and not app.state.runtime.maintenance_reason:
                try:
                    async with database.transaction(immediate=True) as session:
                        await periods.schedule(session, app.state.clock(), "startup")
                        await enrichment.recover(session, utc_ms())
                        await introductions.recover(session, utc_ms())
                        await generation.recover(session)
                except Exception as exc:
                    app.state.runtime.enter_maintenance("DATABASE_RECOVERY_REQUIRED")
                    logger.error(
                        "collection.recovery_failed",
                        module="collection",
                        message="采集启动恢复失败",
                        error_type=type(exc).__name__,
                    )
                else:
                    try:
                        workers.extend(
                            start_workers(app, database)
                        )
                    except Exception as exc:
                        app.state.runtime.enter_maintenance(
                            "DATABASE_RECOVERY_REQUIRED"
                        )
                        logger.error(
                            "system.worker_start_failed",
                            module="system",
                            error_type=type(exc).__name__,
                        )
            yield
        finally:
            app.state.runtime.ready = False
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)
            logger.info("system.stopped", module="system", message="基础服务停止")
            try:
                database = app.state.database
                if database is not None:
                    try:
                        if hasattr(app.state, "chat"):
                            await app.state.chat.shutdown()
                    finally:
                        await database.close()
                app.state.database = None
            finally:
                lock.close()

    app = FastAPI(title="GitHub Weekly", version="0.1.0", lifespan=lifespan)
    app.state.runtime = Runtime()
    app.state.request_gate = RequestGate()
    app.state.clock = utc_ms
    app.state.start_workers = start_workers
    app.state.data_root = root
    app.add_middleware(RequestMiddleware)
    app.add_middleware(RestoreUploadLimitMiddleware)
    app.add_middleware(RestoreGateMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.trusted_hosts, www_redirect=False)
    app.include_router(router)
    app.include_router(api_router)
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    install_openapi(app)
    return app


app = create_app()
