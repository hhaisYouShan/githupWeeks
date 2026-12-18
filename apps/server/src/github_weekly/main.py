"""FastAPI 组合入口，基础服务与业务就绪状态分离。"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from github_weekly.api.errors import APIError, api_error_handler, http_error_handler, validation_handler
from github_weekly.api.middleware import RequestMiddleware
from github_weekly.api.router import router as api_router
from github_weekly.bootstrap.config import Settings
from github_weekly.bootstrap.runtime import Runtime, prepare_directories
from github_weekly.infrastructure.logging.config import configure_logging
from github_weekly.infrastructure.security.instance import InstanceLock
from github_weekly.infrastructure.security.secrets import SecretStore
from github_weekly.modules.system.router import router

logger = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    root = config.data_dir.resolve()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        prepare_directories(root)
        lock = InstanceLock(root / "runtime" / "instance.lock")
        lock.acquire()
        try:
            configure_logging(config.log_level, root / "logs")
            app.state.secrets = SecretStore(root)
            logger.info("system.started", module="system", message="基础服务启动")
            yield
        finally:
            app.state.runtime.ready = False
            logger.info("system.stopped", module="system", message="基础服务停止")
            lock.close()

    app = FastAPI(title="GitHub Weekly", version="0.1.0", lifespan=lifespan)
    app.state.runtime = Runtime()
    app.add_middleware(RequestMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    app.include_router(router)
    app.include_router(api_router)
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    return app


app = create_app()
