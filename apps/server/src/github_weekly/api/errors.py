"""统一错误响应；未实现接口明确返回 501。"""

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .schemas import ErrorDetail, ErrorResponse


class NotImplementedAPI(Exception):
    """契约已发布，业务尚未接入。"""


async def not_implemented_handler(request: Request, exc: NotImplementedAPI) -> JSONResponse:
    return JSONResponse(status_code=501, content=ErrorResponse(error=ErrorDetail(code="NOT_IMPLEMENTED", message="接口契约已定义，业务尚未实现")).model_dump(mode="json"))


async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # 不返回原始输入，防止密钥通过校验错误泄露。
    fields = [{"location": [str(x) for x in e["loc"]], "type": e["type"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"error": {"code": "VALIDATION_ERROR", "message": "请求参数无效", "details": {"fields": fields}}, "data_epoch": None})
