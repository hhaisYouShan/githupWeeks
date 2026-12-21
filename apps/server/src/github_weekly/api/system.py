"""system 模块接口契约，业务实现后替换明确的 501 占位。"""

from fastapi import APIRouter, Request

from .schemas import (
    Envelope,
    ErrorResponse,
    SystemStatus,
)

router = APIRouter(
    tags=["system"],
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
        501: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@router.get(
    "/system/status",
    operation_id="system_status",
    summary="系统维护状态及数据代次",
    response_model=Envelope[SystemStatus],
)
async def system_status(request: Request) -> Envelope[SystemStatus]:
    """系统维护状态及数据代次。"""
    runtime = request.app.state.runtime
    return Envelope(
        data=SystemStatus(
            data_epoch=runtime.data_epoch,
            ready=runtime.ready,
            maintenance_mode=runtime.maintenance_reason is not None,
            maintenance_reason=runtime.maintenance_reason,
            active_restore_id=request.app.state.runtime.active_restore_id,
            missing_credentials=list(
                runtime.missing_credentials
            ),
        ),
        data_epoch=runtime.data_epoch,
    )
