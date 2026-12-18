"""FastAPI 组合入口；当前仅提供基础服务存活检查，不宣称业务就绪。"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from github_weekly.api.errors import NotImplementedAPI, not_implemented_handler, validation_handler
from github_weekly.api.router import router as api_router
from starlette.middleware.trustedhost import TrustedHostMiddleware

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.logging.config import configure_logging
from github_weekly.modules.system.router import router

logger = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """构建应用实例，测试可注入隔离的数据目录。"""
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """初始化运行目录及日志，退出时记录生命周期。"""
        configure_logging(config.log_level, config.data_dir / "logs")
        logger.info("system.started", module="system", message="基础服务启动")
        try:
            yield
        finally:
            logger.info("system.stopped", module="system", message="基础服务停止")

    app = FastAPI(title="GitHub Weekly", version="0.1.0", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    app.include_router(router)
    app.include_router(api_router)
    app.add_exception_handler(NotImplementedAPI, not_implemented_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    return app


app = create_app()
