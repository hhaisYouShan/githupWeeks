"""榜单队列的事务内操作。调用者持有 BEGIN IMMEDIATE，不在锁内发请求。"""

import json
from dataclasses import dataclass

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.errors import APIError
from github_weekly.api.schemas import ManualCollection, RetryRequest
from github_weekly.infrastructure.database.models import (
    CollectionPeriods,
    TaskAttempts,
    TaskEvents,
    Tasks,
    WeeklySnapshots,
)
from github_weekly.modules.scheduler import policy
from github_weekly.shared.time import new_id

logger = structlog.get_logger(__name__)
PRIORITIES = {"manual": 30, "retry": 20, "scheduled": 10, "startup": 10, "wakeup": 10}


@dataclass(frozen=True)
class Claim:
    """传给 Worker 的不可变身份，不跨协程共享数据库会话。"""

    task_id: str
    period_id: str
    attempt_id: str
    collection_type: str


def event(
    session: AsyncSession,
    task: Tasks,
    now: int,
    name: str,
    message: str,
    attempt_id: str | None = None,
    level: str = "INFO",
    **details: str | int,
) -> None:
    """只写调用方提供的业务字段，不写响应内容、请求参数或原始异常。"""
    session.add(
        TaskEvents(
            task_id=task.id,
            attempt_id=attempt_id,
            event_type=name,
            message=message,
            details_json=json.dumps(details),
            level=level,
            created_at=now,
        )
    )


async def pending(session: AsyncSession, period_id: str) -> Tasks | None:
    """同一周期至多一条等待中的采集，确认替换时可与旧执行短暂共存。"""
    return await session.scalar(
        select(Tasks).where(
            Tasks.task_type == "collection", Tasks.period_id == period_id, Tasks.status == "queued"
        )
    )


async def enqueue(
    session: AsyncSession,
    period: CollectionPeriods,
    now: int,
    trigger: str,
    *,
    parent: str | None = None,
    key: str | None = None,
    available: int | None = None,
    delayed: bool = True,
) -> Tasks:
    """排队不扣预算。业务排队与正常计划唤醒按来源区分，不使用秒数阈值。"""
    task_id = str(new_id())
    task = Tasks(
        id=task_id,
        task_type="collection",
        period_id=period.id,
        status="queued",
        trigger_type=trigger,
        priority=PRIORITIES[trigger],
        parent_task_id=parent,
        idempotency_key=key or f"auto:{task_id}",
        scheduled_at=period.scheduled_at,
        available_at=available if available is not None else now,
        payload_json=json.dumps({"delayed": delayed}),
        created_at=now,
        updated_at=now,
    )
    session.add(task)
    await session.flush()
    event(
        session, task, now, "queued", "采集已入队", trigger=trigger, available_at=task.available_at
    )
    return task


def finish(
    session: AsyncSession,
    task: Tasks,
    now: int,
    status: str,
    message: str,
    attempt: TaskAttempts | None = None,
    code: str | None = None,
    duration: int | None = None,
) -> None:
    """只允许排队撤销或在途结束，终态不可反转。"""
    if attempt is None:
        if task.status != "queued" or status != "cancelled":
            raise ValueError("未启动的任务只能取消")
    else:
        if (
            task.status != "running"
            or attempt.status != "running"
            or attempt.task_id != task.id
            or status not in {"failed", "cancelled", "interrupted", "succeeded"}
        ):
            raise ValueError("非法任务或尝试转换")
        attempt.status = status
        attempt.finished_at, attempt.duration_ms = now, duration
        attempt.error_code, attempt.error_message = code, message if code else None
    task.status, task.finished_at, task.updated_at = status, now, now
    task.error_code, task.error_message = code, message if code else None
    event(
        session,
        task,
        now,
        status,
        message,
        attempt.id if attempt else None,
        "WARNING" if code else "INFO",
        error_code=code or "",
    )


async def manual(
    session: AsyncSession,
    body: ManualCollection | RetryRequest,
    now: int,
    parent: str | None = None,
) -> Tasks:
    """DEC-20 同锁复核确认对象，先持久化取消请求，新任务只能在旧执行结束后领取。"""
    key = f"manual:{body.idempotency_key}"
    existing = await session.scalar(select(Tasks).where(Tasks.idempotency_key == key))
    if existing:
        if existing.parent_task_id != parent:
            raise APIError(409, "CONFLICT", "幂等键已用于另一操作")
        return existing
    period = await policy.current(session, now)
    if parent:
        source = await session.get(Tasks, parent)
        if source is None:
            raise APIError(404, "TASK_NOT_FOUND", "任务不存在")
        if (
            source.task_type != "collection"
            or source.status not in {"failed", "interrupted"}
            or (not period or source.period_id != period.id)
        ):
            raise APIError(409, "CONFLICT", "仅可重试当前周期失败或中断的采集")
    gate = await policy.manual_gate(session, now)
    if not gate.allowed or not period:
        code = gate.reason_code or "CONFLICT"
        raise APIError(
            {"RATE_LIMITED": 429, "MAINTENANCE": 503}.get(code, 409),
            code,
            gate.message or "当前不可采集",
        )
    active = await policy.running(session)
    if gate.confirmation_required and active:
        if str(body.replace_running_task_id) != active.id:
            raise APIError(409, "COLLECTION_CONFIRM_REQUIRED", "请确认停止当前采集")
        active.cancel_requested_at = active.updated_at = now
    elif body.replace_running_task_id:
        raise APIError(409, "CONFLICT", "原采集状态已变化，请刷新")
    waiting = await pending(session, period.id)
    if waiting:
        if waiting.trigger_type == "manual":
            raise APIError(409, "COLLECTION_RUNNING", "手动采集已排队")
        finish(session, waiting, now, "cancelled", "手动采集替代自动任务")
    period.next_retry_at, period.updated_at = None, now
    return await enqueue(session, period, now, "manual", key=key, parent=parent)


async def claim(session: AsyncSession, now: int) -> Claim | None:
    """TX-01 按优先级领取，实际启动时才扣自动机会，并在同一事务写尝试。"""
    if await policy.paused(session) or await policy.running(session):
        return None
    task = await session.scalar(
        select(Tasks)
        .where(Tasks.task_type == "collection", Tasks.status == "queued", Tasks.available_at <= now)
        .order_by(Tasks.priority.desc(), Tasks.available_at, Tasks.created_at, Tasks.id)
        .limit(1)
    )
    if not task or not task.period_id:
        return None
    period = await session.get(CollectionPeriods, task.period_id)
    if (
        not period
        or period.status != "pending"
        or now >= period.deadline_at
        or (
            await session.scalar(
                select(WeeklySnapshots.id).where(WeeklySnapshots.period_id == task.period_id)
            )
        )
    ):
        finish(session, task, now, "cancelled", "周期已结束或快照已存在")
        return None
    if not policy.in_window(period, now) or now < await policy.rate_limit(session):
        return None
    kind = "none"
    if task.trigger_type != "manual":
        if period.is_first_period or period.retry_used >= len(policy.RETRY_MINUTES):
            finish(session, task, now, "cancelled", "无可用自动预算")
            return None
        if period.initial_auto_used or task.trigger_type == "retry" or period.retry_used:
            period.retry_used += 1
            kind = "retry"
        else:
            period.initial_auto_used = 1
            kind = "initial"
    period.next_retry_at, period.updated_at = None, now
    task.status, task.started_at, task.updated_at = "running", now, now
    attempt = TaskAttempts(
        id=str(new_id()),
        task_id=task.id,
        attempt_no=1,
        budget_kind=kind,
        budget_consumed=int(kind != "none"),
        started_at=now,
        status="running",
    )
    session.add(attempt)
    await session.flush()
    event(
        session,
        task,
        now,
        "started",
        "开始采集",
        attempt.id,
        budget=kind,
        retry_used=period.retry_used,
    )
    normal = (
        task.trigger_type == "scheduled"
        and kind == "initial"
        and not json.loads(task.payload_json).get("delayed", True)
    )
    return Claim(task.id, period.id, attempt.id, "normal" if normal else "delayed")


def dispatch(
    session: AsyncSession, task: Tasks, snapshot_id: str, repository_ids: list[str], now: int
) -> None:
    """TX-02 可靠派发。独立消费者后续执行资料、README、介绍资格检查及备份。"""
    jobs: list[tuple[str, str | None]] = [("backup", None)]
    jobs.extend(
        (kind, rid)
        for rid in repository_ids
        for kind in ("metadata_refresh", "readme_refresh", "introduction_generate")
    )
    for kind, repo_id in jobs:
        session.add(
            Tasks(
                id=str(new_id()),
                task_type=kind,
                trigger_type="post_collection",
                status="queued",
                period_id=task.period_id,
                repository_id=repo_id,
                parent_task_id=task.id,
                available_at=now,
                created_at=now,
                updated_at=now,
                payload_json=json.dumps({"snapshot_id": snapshot_id}),
                idempotency_key=f"{snapshot_id}:{kind}:{repo_id}",
            )
        )
