"""读取不可变的周榜指标和最终项目身份，不触发采集或资料更新。"""

import json
from collections import Counter
from datetime import date
from hashlib import sha256
from typing import Literal
from uuid import UUID

from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.schemas import (
    AppearanceCounts,
    Introduction,
    LanguageCount,
    Metrics,
    Period,
    Repository,
    Snapshot,
    Weekly,
)
from github_weekly.modules.scheduler.policy import manual_gate, monday_of

Appearance = Literal["all", "first", "continuous", "again"]
Sort = Literal["rank", "stars_period", "stars_total", "forks_total"]


async def periods(
    session: AsyncSession, *, day: date | None = None, missed: bool = False
) -> list[Period]:
    """按日期倒序读取已登记周期。无快照时数量未知，首次豁免不算漏采。"""
    rows = await session.execute(
        text("""
            SELECT p.id, p.period_key, p.period_start_date, p.scheduled_at, p.deadline_at,
                   p.status, p.is_first_period, p.initial_auto_used, p.retry_used,
                   p.next_retry_at, p.finalized_at, s.id AS snapshot_id,
                   CASE WHEN s.id IS NOT NULL THEN COUNT(i.id) END AS project_count
            FROM collection_periods p
            LEFT JOIN weekly_snapshots s ON s.period_id = p.id
            LEFT JOIN effective_snapshot_items i ON i.snapshot_id = s.id
            WHERE (:day IS NULL OR p.period_start_date = :day)
              AND (:missed = 0 OR (p.status = 'missed' AND p.is_first_period = 0 AND s.id IS NULL))
            GROUP BY p.id
            ORDER BY p.period_start_date DESC
        """),
        {"day": day.isoformat() if day else None, "missed": missed},
    )
    return [Period.model_validate(row) for row in rows.mappings()]


async def current_period(session: AsyncSession, now: int) -> Period | None:
    """按北京时间定位本周，回拨时不能把数据库中日期最晚的周期当成本周。"""
    return next(iter(await periods(session, day=monday_of(now))), None)


def _repository(row: RowMapping, day: date) -> Repository:
    """DEC-39/79：展示最新身份和已有资料，排名及三项数值始终来自指定快照。"""
    count, streak = row["appearances"], row["streak"]
    description = (
        row["description"] if row["description"] is not None else row["original_description"]
    )
    description_hash = sha256((description or "").encode()).hexdigest()
    return Repository(
        id=row["effective_repository_id"],
        github_repository_id=row["github_repository_id"],
        owner=row["current_owner"],
        name=row["current_name"],
        full_name=row["current_full_name"],
        url=row["current_url"],
        avatar_url=row["avatar_url"],
        description=description,
        language=row["language"] or row["original_language"],
        license=row["license"],
        topics=json.loads(row["topics"] or "[]"),
        availability=row["availability_status"],
        metadata_updated_at=row["observed_at"],
        introduction=Introduction(
            content=row["content"],
            content_version=row["content_version"] or 0,
            generation_status=row["generation_status"] or "pending",
            stale=bool(
                row["content"]
                and (
                    row["source_readme_hash"] != row["content_hash"]
                    or row["source_description_hash"] not in (None, description_hash)
                )
            ),
            generated_at=row["generated_at"],
            error_code=row["error_code"] if row["configured"] else "MODEL_NOT_CONFIGURED",
            active_task_id=row["intro_task_id"] if row["configured"] else None,
        ),
        metrics=Metrics(
            rank=row["original_rank"],
            stars_total=row["stars_total"],
            forks_total=row["forks_total"],
            stars_period=row["stars_period"],
            period_date=day,
        ),
        favorite=row["favorited_at"] is not None,
        favorited_at=row["favorited_at"],
        note_count=row["note_count"],
        appearance_count=count,
        consecutive_count=streak,
        appearance_status="first" if count == 1 else "continuous" if streak > 1 else "again",
        last_seen_date=day,
    )


async def _items(session: AsyncSession, snapshot_id: UUID, day: date) -> list[Repository]:
    """DEC-19/52/77：仅统计截至目标周的有效快照，归并后同一项目只计首排名。"""
    # 按时间倒序同时给有效榜及项目出现记录编号。首次缺席后，项目编号永远
    # 小于同期有效榜编号，因此编号相等的次数就是截至目标周的连续次数。
    rows = await session.execute(
        text("""
            WITH weeks AS (
                SELECT s.id, ROW_NUMBER() OVER (ORDER BY p.period_start_date DESC) AS week_no
                FROM weekly_snapshots s JOIN collection_periods p ON p.id = s.period_id
                WHERE p.period_start_date <= :day
            ), sightings AS (
                SELECT i.effective_repository_id, w.week_no,
                       ROW_NUMBER() OVER (
                           PARTITION BY i.effective_repository_id ORDER BY w.week_no
                       ) AS seen_no
                FROM effective_snapshot_items i JOIN weeks w ON w.id = i.snapshot_id
            ), stats AS (
                SELECT effective_repository_id, COUNT(*) AS appearances,
                       SUM(week_no = seen_no) AS streak
                FROM sightings GROUP BY effective_repository_id
            ), metadata AS (
                SELECT repository_id, MAX(value_observed_at) AS observed_at,
                       MAX(CASE WHEN field_name = 'topics' THEN value_json END) AS topics,
                       MAX(CASE WHEN field_name = 'description'
                                THEN json_extract(value_json, '$') END) AS description,
                       MAX(CASE WHEN field_name = 'language'
                                THEN json_extract(value_json, '$') END) AS language,
                       MAX(CASE WHEN field_name = 'avatar_url'
                                THEN json_extract(value_json, '$') END) AS avatar_url,
                       MAX(CASE WHEN field_name = 'license'
                                THEN json_extract(value_json, '$') END) AS license
                FROM repository_metadata GROUP BY repository_id
            )
            SELECT i.*, r.github_repository_id, r.current_owner, r.current_name,
                   r.current_full_name, r.current_url, r.availability_status,
                   m.observed_at, m.avatar_url, m.license, m.topics, m.description, m.language,
                   f.created_at AS favorited_at,
                   (
                       SELECT COUNT(*)
                       FROM repository_notes n
                       WHERE n.repository_id = r.id
                   ) AS note_count,
                   a.content, a.content_version, a.generation_status, a.generated_at,
                   a.error_code, a.source_readme_hash, a.source_description_hash,
                   CASE WHEN d.fetch_status != 'not_found' THEN d.content_hash END AS content_hash,
                   EXISTS (SELECT 1 FROM app_settings s
                           JOIN ai_model_configs c ON c.id = json_extract(s.value_json, '$')
                           WHERE s.key IN ('introduction_model_id', 'default_chat_model_id')
                             AND c.enabled = 1) AS configured,
                   (SELECT t.id FROM tasks t WHERE t.repository_id = r.id
                    AND t.task_type = 'introduction_generate' AND t.status IN ('queued','running')
                    ORDER BY t.priority DESC, t.created_at LIMIT 1) AS intro_task_id,
                   v.appearances, v.streak
            FROM effective_snapshot_items i
            JOIN stats v USING (effective_repository_id)
            JOIN repositories r ON r.id = i.effective_repository_id
            LEFT JOIN metadata m ON m.repository_id = r.id
            LEFT JOIN favorites f ON f.repository_id = r.id
            LEFT JOIN repository_introductions a ON a.repository_id = r.id
            LEFT JOIN repository_readmes d ON d.repository_id = r.id
            WHERE i.snapshot_id = :snapshot
            ORDER BY i.original_rank, r.id
        """),
        {"day": day.isoformat(), "snapshot": str(snapshot_id)},
    )
    return [_repository(row, day) for row in rows.mappings()]


async def weekly(
    session: AsyncSession,
    now: int,
    period_date: date | None,
    appearance: Appearance,
    language: str | None,
    sort: Sort,
) -> Weekly | None:
    """DEC-64：本周状态与展示周期独立。仅指定日期未登记时返回不存在。"""
    archive = await periods(session)
    by_day = {p.period_start_date: p for p in archive}
    current = by_day.get(monday_of(now))
    display = next((p for p in archive if p.snapshot_id), current)
    if period_date is not None:
        display = by_day.get(period_date)
        if display is None:
            return None

    snapshot = None
    items: list[Repository] = []
    if display and display.snapshot_id:
        row = (
            (
                await session.execute(
                    text("""
                SELECT id, period_id, captured_at, committed_at, collection_type
                FROM weekly_snapshots WHERE id = :id
            """),
                    {"id": str(display.snapshot_id)},
                )
            )
            .mappings()
            .one()
        )
        items = await _items(session, display.snapshot_id, display.period_start_date)
        snapshot = Snapshot(project_count=len(items), **row)

    # P01-E04：所有计数都按未筛选的有效榜计算。排名已升序，稳定排序保留同值次序。
    languages = Counter(item.language for item in items)
    counts = Counter(item.appearance_status for item in items)
    filtered = [
        item
        for item in items
        if (appearance == "all" or item.appearance_status == appearance)
        and (language is None or (item.language or "unknown") == language)
    ]
    if sort != "rank":

        def by_metric(item: Repository) -> tuple[bool, int]:
            value: int | None = getattr(item.metrics, sort)
            return value is None, -value if value is not None else 0

        filtered.sort(key=by_metric)

    day = display.period_start_date if display else None
    return Weekly(
        current_period=current,
        display_period=display,
        snapshot=snapshot,
        items=filtered,
        languages=[LanguageCount(language=k, count=v) for k, v in languages.items()],
        counts=AppearanceCounts(
            all=len(items),
            first=counts["first"],
            continuous=counts["continuous"],
            again=counts["again"],
        ),
        previous_date=max((d for d in by_day if day and d < day), default=None),
        next_date=min((d for d in by_day if day and d > day), default=None),
        manual_collection=await manual_gate(session, now),
    )
