"""请求关联、维护门禁及安全日志。仅记录路由模板，不记录 URL 参数或正文。"""

from time import monotonic
from uuid import uuid4

import structlog
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from .errors import error_response

logger = structlog.get_logger(__name__)


class RequestMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = str(uuid4())
        start = monotonic()
        tokens = structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            path = request.url.path
            allowed = path in {
                "/api/system/health",
                "/api/v1/system/status",
                "/api/v1/events",
                "/api/v1/restores",
                "/api/v1/restores/preview",
            } or path.startswith("/api/v1/restores/")
            if (
                request.app.state.runtime.maintenance_reason
                and path.startswith("/api/")
                and not allowed
            ):
                response = error_response(request, 503, "MAINTENANCE", "系统维护中")
            else:
                try:
                    response = await call_next(request)
                except Exception as exc:
                    logger.error(
                        "http.failed",
                        module="system",
                        message="请求处理失败",
                        error_type=type(exc).__name__,
                    )
                    response = error_response(request, 500, "INTERNAL_ERROR", "服务内部错误")
            response.headers["X-Request-ID"] = request_id
            route = request.scope.get("route")
            logger.info(
                "http.completed",
                module="system",
                message="请求结束",
                method=request.method,
                route=getattr(route, "path", "unmatched"),
                status=response.status_code,
                duration_ms=round((monotonic() - start) * 1000),
            )
            return response
        finally:
            structlog.contextvars.reset_contextvars(**tokens)
