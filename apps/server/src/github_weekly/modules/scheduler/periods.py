"""启动、唤醒和定时检查。仅补记过去的空缺，绝不以本周内容回填。"""

import json
from datetime import date
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    CollectionPeriods,
    TaskAttempts,
    Tasks,
    WeeklySnapshots,
)
from github_weekly.modules.scheduler import policy
from github_weekly.modules.task import queue

Trigger = Literal["startup", "wakeup", "scheduled", "restore", "poll"]


async def recover(session: AsyncSession, now: int, *, restored: bool) -> None:
    """DEC-75/90 先核对提交事实，恢复检查不启动旧队列。"""
    active = await session.scalars(
        select(Tasks).where(
            Tasks.task_type == "collection", Tasks.status.in_(("running", "queued"))
        )
    )
    for task in active:
        if task.status == "queued":
            if restored:
                queue.finish(session, task, now, "cancelled", "恢复后不立即执行旧队列")
            elif task.trigger_type == "scheduled":
                task.payload_json = json.dumps({"delayed": True})
            continue
        attempt = (
            await session.scalars(select(TaskAttempts).where(TaskAttempts.task_id == task.id))
        ).one()
        snapshot = await session.scalar(
            select(WeeklySnapshots).where(WeeklySnapshots.task_id == task.id)
        )
        if snapshot:
            attempt.committed_at = snapshot.committed_at
            queue.finish(session, task, now, "succeeded", "重启核对已提交快照", attempt)
        else:
            queue.finish(
                session, task, now, "interrupted", "恢复时发现未完成执行", attempt, "INTERRUPTED"
            )


async def reconcile(session: AsyncSession, now: int) -> CollectionPeriods | None:
    """先决算旧周期，再从最后登记周补齐至本周，避免重启重置首次标志。"""
    active = await policy.running(session)
    for period in await session.scalars(
        select(CollectionPeriods).where(CollectionPeriods.status == "pending")
    ):
        # 仅调整当前未决算周期；历史终态与快照不变。
        if period.period_start_date == policy.monday_of(now).isoformat():
            cutoff = policy.deadline_at(date.fromisoformat(period.period_start_date))
            if period.deadline_at != cutoff:
                period.deadline_at = cutoff
                period.updated_at = now
        snapshot = await session.scalar(
            select(WeeklySnapshots).where(WeeklySnapshots.period_id == period.id)
        )
        if snapshot:
            policy.finalize(period, f"success_{snapshot.collection_type}", snapshot.committed_at)
        elif now < period.deadline_at:
            continue
        elif active and active.period_id == period.id:
            # DEC-36 旧周运行中仍可提交，只有未启动的替代任务过期。
            pass
        else:
            policy.finalize(period, "exempt" if period.is_first_period else "missed", now)
        waiting = await queue.pending(session, period.id)
        if waiting:
            queue.finish(session, waiting, now, "cancelled", "已截止或已有快照，取消排队")
    latest = (
        await session.scalars(
            select(CollectionPeriods.period_start_date)
            .order_by(CollectionPeriods.period_start_date.desc())
            .limit(1)
        )
    ).one()
    monday = date.fromisoformat(latest) + policy.WEEK
    while monday <= policy.monday_of(now):
        session.add(policy.new_period(monday, now))
        monday += policy.WEEK
    return await policy.current(session, now)


async def schedule(session: AsyncSession, now: int, trigger: Trigger) -> Tasks | None:
    """只有独立触发事件可补偿。普通轮询只检查窗口和已持久化的队列。"""
    if await policy.paused(session):
        return None
    if trigger in {"startup", "restore"}:
        await recover(session, now, restored=trigger == "restore")
    period = await reconcile(session, now)
    if (
        trigger in {"poll", "restore"}
        or not period
        or period.is_first_period
        or not policy.in_window(period, now)
        or period.retry_used >= len(policy.RETRY_MINUTES)
        or await queue.pending(session, period.id)
    ):
        return None
    active = await policy.running(session)
    if active and active.period_id == period.id:
        return None
    previous = await session.scalar(
        select(Tasks)
        .where(
            Tasks.task_type == "collection",
            Tasks.period_id == period.id,
            Tasks.started_at.is_not(None),
        )
        .order_by(Tasks.started_at.desc(), Tasks.id)
        .limit(1)
    )
    due = max(now, period.next_retry_at or 0, await policy.rate_limit(session))
    if previous and previous.status == "failed" and previous.trigger_type != "manual":
        # 没有排入重试队列通常意味着计划时间已经越过截止；重启也不能绕过。
        due = max(
            due,
            previous.finished_at + policy.RETRY_MINUTES[period.retry_used] * 60_000
            if previous.finished_at is not None
            else now,
        )
    if due >= period.deadline_at:
        return None
    return await queue.enqueue(
        session,
        period,
        now,
        trigger,
        available=due,
        parent=previous.id if previous else None,
        delayed=bool(active or previous or trigger != "scheduled" or due > now),
    )
