"""正式周榜和周期归档接口，所有读操作仅访问本地持久化数据。"""

from datetime import date

from fastapi import APIRouter, Request
from sqlalchemy import text

from github_weekly.infrastructure.database.connection import Database
from github_weekly.modules.snapshot import queries

from .errors import APIError
from .schemas import Archive, Envelope, ErrorResponse, Weekly


def _ready_database(request: Request) -> Database:
    """未启动或未完成恢复时，不访问未初始化的数据库。"""
    database = getattr(request.app.state, "database", None)
    if not request.app.state.runtime.ready or database is None:
        raise APIError(503, "MAINTENANCE", "系统尚未就绪")
    return database


router = APIRouter(
    tags=["weekly"],
    responses={code: {"model": ErrorResponse} for code in (400, 404, 409, 422, 429, 500, 503)},
)


@router.get(
    "/weekly",
    operation_id="weekly",
    summary="默认最新有效榜单或指定周期；unknown 表示未知语言",
    response_model=Envelope[Weekly],
)
async def weekly(
    request: Request,
    period_date: date | None = None,
    appearance: queries.Appearance = "all",
    language: str | None = None,
    sort: queries.Sort = "rank",
) -> Envelope[Weekly]:
    """日期取北京时间周一。已登记但没有快照时仍返回周期状态和手动入口。"""
    database = _ready_database(request)
    async with database.transaction() as session:
        # 多次 SELECT 要看到同一版本，避免穿插 Worker 提交造成数量和明细不符。
        await session.execute(text("BEGIN"))
        data = await queries.weekly(
            session, request.app.state.clock(), period_date, appearance, language, sort
        )
    if data is None:
        raise APIError(404, "NOT_FOUND", "该榜单周期不存在")
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


async def _archive(request: Request, *, missed: bool) -> Envelope[Archive]:
    database = _ready_database(request)
    async with database.transaction() as session:
        data = Archive(periods=await queries.periods(session, missed=missed))
    return Envelope(data=data, data_epoch=request.app.state.runtime.data_epoch)


@router.get(
    "/periods", operation_id="periods", summary="完整归档周期", response_model=Envelope[Archive]
)
async def periods(request: Request) -> Envelope[Archive]:
    """按日期倒序返回完整归档周期，含待采集和首次豁免。"""
    return await _archive(request, missed=False)


@router.get(
    "/periods/missed",
    operation_id="missed_periods",
    summary="漏采周期",
    response_model=Envelope[Archive],
)
async def missed_periods(request: Request) -> Envelope[Archive]:
    """仅返回已确认的漏采周期。"""
    return await _archive(request, missed=True)
