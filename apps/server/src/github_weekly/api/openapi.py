"""扩展 OpenAPI：SSE 事件数据模型与错误码目录。"""

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from .error_codes import ERROR_CODES
from .schemas import EventData


def install_openapi(app: FastAPI) -> None:
    def schema() -> dict:
        if app.openapi_schema is not None:
            return app.openapi_schema
        result = get_openapi(title=app.title, version=app.version, routes=app.routes)
        event = EventData.model_json_schema(ref_template="#/components/schemas/{model}")
        components = result.setdefault("components", {}).setdefault("schemas", {})
        for name, definition in event.pop("$defs", {}).items():
            components.setdefault(name, definition)
        components["EventData"] = event
        for path in ("/api/v1/events", "/api/v1/generations/{generation_id}/events"):
            result["paths"][path]["get"]["x-sse-data-schema"] = {
                "$ref": "#/components/schemas/EventData"
            }
        result["x-error-codes"] = ERROR_CODES
        app.openapi_schema = result
        return result

    app.openapi = schema
