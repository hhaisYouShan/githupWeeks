"""系统基础存活接口。"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api/system", tags=["system"])


class HealthResponse(BaseModel):
    """存活状态与业务就绪状态分离。"""

    status: Literal["alive"] = "alive"
    ready: bool = False


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """仅确认 HTTP 服务存活；数据库与业务模块尚未接入。"""
    return HealthResponse()
