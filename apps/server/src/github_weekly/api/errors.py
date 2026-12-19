"""统一错误响应，不泄露请求内容、密钥或内部异常。"""
from uuid import UUID

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import JsonValue
from starlette.exceptions import HTTPException

from .schemas import ErrorDetail, ErrorResponse


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message


class NotImplementedAPI(APIError):
    def __init__(self) -> None:
        super().__init__(501, "NOT_IMPLEMENTED", "接口契约已定义，业务尚未实现")


def error_response(
    request: Request,
    status: int,
    code: str,
    message: str,
    details: dict[str, JsonValue] | None = None,
) -> JSONResponse:
    epoch: UUID | None = request.app.state.runtime.data_epoch
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details or {}),
        data_epoch=epoch,
    )
    return JSONResponse(status_code=status, content=body.model_dump(mode="json"))


async def api_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, APIError):
        raise exc
    return error_response(request, exc.status, exc.code, exc.message)


async def validation_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    fields: list[JsonValue] = [
        {"location": [str(x) for x in e["loc"]], "type": e["type"]}
        for e in exc.errors()
    ]
    return error_response(request, 422, "VALIDATION_ERROR", "请求参数无效", {"fields": fields})


async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, HTTPException):
        raise exc
    response = error_response(request, exc.status_code, "HTTP_ERROR", "HTTP 请求失败")
    if exc.headers:
        response.headers.update(exc.headers)
    return response
