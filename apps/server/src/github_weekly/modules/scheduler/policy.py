"""北京时间采集规则。周期终态独立于排队、执行和重试计时。"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.schemas import ActionGate
from github_weekly.infrastructure.database.models import (
    CollectionPeriods,
    SystemState,
    Tasks,
    WeeklySnapshots,
)
from github_weekly.shared.time import new_id, week_start

ZONE = ZoneInfo("Asia/Shanghai")
RETRY_MINUTES = (5, 15, 30)
WEEK = timedelta(weeks=1)
# 临时验收规则：PROJECT-CTRL 确认恢复后改回 5（周六零点）。
COLLECTION_DEADLINE_DAYS = 6


def deadline_weekday() -> Literal["Saturday", "Sunday"]:
    """设置和手动采集提示与当前执行窗口一致。"""
    return "Sunday" if COLLECTION_DEADLINE_DAYS == 6 else "Saturday"


def deadline_at(monday: date) -> int:
    """北京时间周期截止，临时延长至周日零点。"""
    deadline = datetime.combine(monday + timedelta(days=COLLECTION_DEADLINE_DAYS), time.min, ZONE)
    return int(deadline.timestamp() * 1000)


def monday_of(now: int) -> date:
    """将 UTC 毫秒映射到北京时间周一。"""
    return week_start(datetime.fromtimestamp(now / 1000, UTC))


def scheduled_at(monday: date) -> int:
    """DEC-04 固定周一 09:00。"""
    return int(datetime.combine(monday, time(9), ZONE).timestamp() * 1000)


def next_scheduled_at(now: int) -> int:
    """设置页和采集概览共用下次计划时间，不含补偿与重试。"""
    monday = monday_of(now)
    scheduled = scheduled_at(monday)
    return scheduled if scheduled > now else scheduled_at(monday + WEEK)


def new_period(monday: date, now: int, *, first: bool = False) -> CollectionPeriods:
    """首次启用前没有漏采，长期离线期间仅登记已截止周期。"""
    cutoff = deadline_at(monday)
    year, week, _ = monday.isocalendar()
    return CollectionPeriods(
        id=str(new_id()),
        period_key=f"{year}-W{week:02d}",
        period_start_date=monday.isoformat(),
        scheduled_at=scheduled_at(monday),
        deadline_at=cutoff,
        is_first_period=int(first),
        status="pending" if now < cutoff else ("exempt" if first else "missed"),
        initial_auto_used=0,
        retry_used=0,
        finalized_at=now if now >= cutoff else None,
        created_at=now,
        updated_at=now,
    )


def finalize(period: CollectionPeriods, status: str, now: int) -> None:
    """DEC-75 禁止回拨或迟到的执行结果覆盖周期终态。"""
    if period.status != "pending" or status not in {
        "success_normal",
        "success_delayed",
        "exempt" if period.is_first_period else "missed",
    }:
        raise ValueError("非法周期终态转换")
    period.status = status
    period.updated_at = period.finalized_at = now
    period.next_retry_at = None


def in_window(period: CollectionPeriods, now: int) -> bool:
    """左闭右开，仅在启动前检查，已启动任务可跨截止提交。"""
    return period.status == "pending" and period.scheduled_at <= now < period.deadline_at


def retry_time(period: CollectionPeriods, now: int, retry_at: int | None) -> int | None:
    """DEC-13/74 以最近失败时刻和上游限流时间中较晚的下限为准。"""
    if period.is_first_period or period.retry_used >= len(RETRY_MINUTES):
        return None
    delay = RETRY_MINUTES[period.retry_used] * 60_000
    due = max(now + delay, retry_at or 0)
    return due if due < period.deadline_at else None


async def current(session: AsyncSession, now: int) -> CollectionPeriods | None:
    """时钟回拨至启用前时不虚构当前周期。"""
    return await session.scalar(
        select(CollectionPeriods).where(
            CollectionPeriods.period_start_date == monday_of(now).isoformat()
        )
    )


async def paused(session: AsyncSession) -> bool:
    """数据库维护门禁同样约束后台与直接业务调用。"""
    state = await session.get(SystemState, 1)
    return state is None or bool(state.maintenance_mode or state.scheduler_paused)


async def running(session: AsyncSession) -> Tasks | None:
    """数据库部分唯一索引保证最多一条执行中采集。"""
    return await session.scalar(
        select(Tasks).where(Tasks.task_type == "collection", Tasks.status == "running")
    )


async def rate_limit(session: AsyncSession) -> int:
    """上游禁发时间独立于重试计时，手动、跨周和重启也不能提前请求。"""
    return (
        await session.scalar(
            select(func.max(func.json_extract(Tasks.payload_json, "$.retry_at"))).where(
                Tasks.task_type == "collection", Tasks.error_code == "RATE_LIMITED"
            )
        )
        or 0
    )


def denied(code: str, message: str) -> ActionGate:
    """查询和实际受理使用相同的禁止原因。"""
    return ActionGate(allowed=False, reason_code=code, message=message, confirmation_required=False)


async def manual_gate(session: AsyncSession, now: int) -> ActionGate:
    """DEC-20 已成功优先于确认，跨周期旧任务只能等待，不能替换。"""
    if await paused(session):
        return denied("MAINTENANCE", "系统维护中")
    period = await current(session, now)
    if period and (
        period.status.startswith("success_")
        or await session.scalar(
            select(WeeklySnapshots.id).where(WeeklySnapshots.period_id == period.id)
        )
    ):
        return denied("COLLECTION_ALREADY_SUCCEEDED", "本周已采集")
    if not period or not in_window(period, now):
        temporary = deadline_weekday() == "Sunday"
        day = "周日" if temporary else "周六"
        note = "（临时验收规则）" if temporary else ""
        return denied(
            "COLLECTION_WINDOW_CLOSED", f"仅北京时间周一 09:00 至{day} 00:00 前可采集{note}"
        )
    if now < await rate_limit(session):
        return denied("RATE_LIMITED", "GitHub 限流中，请等待允许请求的时间")
    active = await running(session)
    confirm = active is not None and active.period_id == period.id
    return ActionGate(
        allowed=True,
        reason_code="COLLECTION_CONFIRM_REQUIRED" if confirm else None,
        message="确认停止本周在途采集并重新开始？" if confirm else None,
        confirmation_required=confirm,
    )
