"""system 模块接口契约，业务实现后替换明确的 501 占位。"""

import structlog

from fastapi import APIRouter, Request

from github_weekly.bootstrap.credential_status import (
    get_missing_credentials,
)

from .schemas import (
    Envelope,
    ErrorResponse,
    SystemStatus,
)

logger = structlog.get_logger(__name__)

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
async def system_status(
    request: Request,
) -> Envelope[SystemStatus]:
    """系统维护状态、数据代次及当前凭证缺失状态。"""

    state = request.app.state
    runtime = state.runtime
    gate = state.request_gate

    # 状态接口在维护期间必须保持可用。
    # 仅在数据库就绪时读取凭证配置。
    if (
        runtime.ready
        and runtime.maintenance_reason is None
        and state.database is not None
    ):
        database = state.database
        epoch = runtime.data_epoch

        # system/status 原本不参与请求排空。
        # 新增数据库访问必须主动登记，
        # 防止恢复流程关闭正在使用的数据库。
        gate.enter()

        try:
            missing = await get_missing_credentials(
                database,
                state.secrets,
            )

            if (
                runtime.ready
                and runtime.maintenance_reason is None
                and runtime.data_epoch == epoch
                and state.database is database
            ):
                runtime.missing_credentials = missing

        except Exception as exc:
            # 状态接口不能因凭证存储异常而不可用。
            # 保留上一次已知结果，不伪造凭证存在状态。
            logger.warning(
                "system.credential_status_failed",
                module="system",
                error_type=type(exc).__name__,
            )

        finally:
            gate.leave()

    return Envelope(
        data=SystemStatus(
            data_epoch=runtime.data_epoch,
            ready=runtime.ready,
            maintenance_mode=(
                runtime.maintenance_reason is not None
            ),
            maintenance_reason=runtime.maintenance_reason,
            active_restore_id=runtime.active_restore_id,
            missing_credentials=list(
                runtime.missing_credentials
            ),
        ),
        data_epoch=runtime.data_epoch,
    )
