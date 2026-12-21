"""中文介绍排队原因统计，与后台任务领取条件保持一致。"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import Tasks
from github_weekly.modules.scheduler import policy
from github_weekly.modules.settings.model_service import ModelService
from github_weekly.modules.task import enrichment

from .service import (
    KIND,
    chat_in_progress,
    pending_source_repositories,
)

if TYPE_CHECKING:
    from github_weekly.api.schemas import IntroductionWaitingReason


async def introduction_waiting_reasons(
    session: AsyncSession,
    now: int,
) -> dict[IntroductionWaitingReason, int]:
    """统计每个项目最近一次排队中的介绍任务。

    每个任务只归入一个等待原因，避免重复计数。
    不修改任务，不访问外部模型服务。
    """

    pending_sources = pending_source_repositories()

    rows = (
        await session.execute(
            select(
                Tasks.available_at,
                Tasks.repository_id.in_(
                    pending_sources
                ).label("source_pending"),
            ).where(
                Tasks.id.in_(enrichment.latest(KIND)),
                Tasks.status == "queued",
            )
        )
    ).all()

    if not rows:
        return {}

    paused = await policy.paused(session)

    _, model_reason = await ModelService.introduction_resolution(
        session,
    )

    chatting = await chat_in_progress(session)

    reasons: Counter[IntroductionWaitingReason] = Counter()

    for available_at, source_pending in rows:
        reason: IntroductionWaitingReason
        if paused:
            reason = "SYSTEM_PAUSED"
        elif available_at > now:
            reason = "QUEUED"
        elif source_pending:
            reason = "METADATA_PENDING"
        elif model_reason is not None:
            reason = model_reason
        elif chatting:
            reason = "CHAT_IN_PROGRESS"
        else:
            reason = "QUEUED"

        reasons[reason] += 1

    return dict(reasons)
