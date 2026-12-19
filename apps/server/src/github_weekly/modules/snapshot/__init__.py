"""正式快照事务，网络获取在事务外完成。"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.infrastructure.database.models import (
    CollectionPeriods,
    CollectionRawData,
    Repositories,
    RepositoryNames,
    TaskAttempts,
    Tasks,
    WeeklySnapshotItems,
    WeeklySnapshots,
)
from github_weekly.infrastructure.github.trending import TRENDING_URL
from github_weekly.modules.collection.service import ValidatedCollection
from github_weekly.modules.scheduler import policy
from github_weekly.modules.task import queue
from github_weekly.shared.time import new_id


async def commit_collection(
    session: AsyncSession,
    claim: queue.Claim,
    result: ValidatedCollection,
    raw_id: str,
    now: int,
) -> bool:
    """调用者持有写事务；取消优先于尚未提交的结果。"""
    task = await session.get(Tasks, claim.task_id)
    attempt = await session.get(TaskAttempts, claim.attempt_id)
    period = await session.get(CollectionPeriods, claim.period_id)
    raw = await session.get(CollectionRawData, raw_id)
    if (
        task is None
        or attempt is None
        or period is None
        or raw is None
        or task.status != "running"
        or attempt.status != "running"
        or attempt.task_id != task.id
        or task.period_id != period.id
        or raw.attempt_id != attempt.id
        or raw.content_hash != result.response.content_hash
    ):
        raise ValueError("采集事务身份不一致")
    if task.cancel_requested_at is not None:
        queue.finish(session, task, now, "cancelled", "采集已取消", attempt)
        return False
    if period.status != "pending" or await policy.paused(session):
        raise ValueError("当前不允许提交快照")
    if await session.scalar(
        select(WeeklySnapshots.id).where(WeeklySnapshots.period_id == period.id)
    ):
        raise ValueError("周期快照已存在")
    parsed = result.parsed
    if not parsed.items or parsed.raw_count != parsed.parsed_count:
        raise ValueError("采集数量校验失败")
    snapshot_id = str(new_id())
    session.add(
        WeeklySnapshots(
            id=snapshot_id,
            period_id=period.id,
            task_id=task.id,
            raw_data_id=raw.id,
            source_url=TRENDING_URL,
            captured_at=raw.fetched_at,
            committed_at=now,
            raw_item_count=parsed.raw_count,
            parsed_item_count=parsed.parsed_count,
            parser_version="1",
            collection_type=claim.collection_type,
            created_at=now,
        )
    )
    await session.flush()
    repository_ids: list[str] = []
    for item in parsed.items:
        owner, name = item.full_name.split("/", 1)
        normalized = item.full_name.lower()
        # 无数字身份时只复用临时身份，不凭名称合并已确认的不同项目。
        repo = await session.scalar(
            select(Repositories).where(
                Repositories.identity_status == "provisional",
                func.lower(Repositories.current_full_name) == normalized,
            )
        )
        if repo is None:
            repo = Repositories(
                id=str(new_id()),
                current_full_name=item.full_name,
                current_owner=owner,
                current_name=name,
                current_url=item.url,
                identity_status="provisional",
                availability_status="unknown",
                created_at=now,
                updated_at=now,
            )
            session.add(repo)
            await session.flush()
        alias = await session.scalar(
            select(RepositoryNames).where(
                RepositoryNames.repository_id == repo.id,
                RepositoryNames.normalized_name == normalized,
            )
        )
        if alias is None:
            session.add(
                RepositoryNames(
                    id=str(new_id()),
                    repository_id=repo.id,
                    full_name=item.full_name,
                    normalized_name=normalized,
                    owner=owner,
                    name=name,
                    first_seen_at=raw.fetched_at,
                    last_seen_at=raw.fetched_at,
                )
            )
        else:
            alias.last_seen_at = max(alias.last_seen_at, raw.fetched_at)
        session.add(
            WeeklySnapshotItems(
                id=str(new_id()),
                snapshot_id=snapshot_id,
                repository_id=repo.id,
                original_rank=item.rank,
                original_full_name=item.full_name,
                original_url=item.url,
                original_description=item.description,
                original_language=item.language,
                stars_total=item.stars_total,
                forks_total=item.forks_total,
                stars_period=item.stars_period,
                created_at=now,
            )
        )
        repository_ids.append(repo.id)
    attempt.committed_at = now
    policy.finalize(period, f"success_{claim.collection_type}", now)
    queue.finish(
        session,
        task,
        now,
        "succeeded",
        "快照提交成功",
        attempt,
        duration=max(0, now - attempt.started_at),
    )
    queue.dispatch(session, task, snapshot_id, repository_ids, now)
    await session.flush()
    return True
