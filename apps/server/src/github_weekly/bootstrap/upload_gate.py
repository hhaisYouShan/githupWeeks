"""恢复上传请求体资源限制。"""

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from github_weekly.api.errors import error_response
from github_weekly.infrastructure.database.backup_validation import (
    MAX_DATABASE_BYTES,
)

MAX_ARCHIVE_BYTES = MAX_DATABASE_BYTES + 64 * 1024**2

# 为 multipart 边界及表单字段保留有限额外空间。
MAX_RESTORE_BODY_BYTES = MAX_ARCHIVE_BYTES + 1024**2


class RestoreUploadLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        max_bytes: int = MAX_RESTORE_BODY_BYTES,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != "/api/v1/backup/restore"
        ):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        content_length = request.headers.get(
            "content-length"
        )

        if content_length is not None:
            try:
                length = int(content_length)
                if length < 0:
                    raise ValueError
            except ValueError:
                response = error_response(
                    request,
                    422,
                    "VALIDATION_ERROR",
                    "请求体长度无效",
                )
                await response(scope, receive, send)
                return

            if length > self.max_bytes:
                response = error_response(
                    request,
                    413,
                    "VALIDATION_ERROR",
                    "备份上传请求超过大小限制",
                )
                await response(scope, receive, send)
                return

        received = 0
        exceeded = False
        response_started = False

        async def limited_receive() -> Message:
            nonlocal received, exceeded

            if exceeded:
                return {"type": "http.disconnect"}

            message = await receive()

            if message["type"] == "http.request":
                received += len(
                    message.get("body", b"")
                )

                if received > self.max_bytes:
                    exceeded = True
                    return {"type": "http.disconnect"}

            return message

        async def limited_send(
            message: Message,
        ) -> None:
            nonlocal response_started

            if exceeded:
                return

            if message["type"] == "http.response.start":
                response_started = True

            await send(message)

        try:
            await self.app(
                scope,
                limited_receive,
                limited_send,
            )
        except Exception:
            if not exceeded or response_started:
                raise

        if exceeded and not response_started:
            response = error_response(
                request,
                413,
                "VALIDATION_ERROR",
                "备份上传请求超过大小限制",
            )
            await response(scope, receive, send)
