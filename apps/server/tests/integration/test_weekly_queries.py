"""正式 V1 查询通过临时 SQLite 验证。固定时钟和历史数据，不启动后台采集。"""

from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from github_weekly.api.schemas import Archive, Envelope, Weekly
from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.main import create_app
from github_weekly.modules.scheduler.policy import WEEK, finalize, new_period, scheduled_at
from github_weekly.modules.snapshot.queries import current_period
from github_weekly.shared.time import new_id

FIRST = date(2026, 12, 21)
CURRENT = FIRST + 6 * WEEK
NOW = scheduled_at(CURRENT)


@pytest.fixture
async def api(tmp_path: Path) -> AsyncIterator[tuple[Database, AsyncClient]]:
    """按周日首次启用初始化豁免周期，控制本次查询时钟为六周后的周一。"""
    db, epoch, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3",
        clock=lambda: scheduled_at(FIRST) + 6 * 86_400_000,
    )
    try:
        app = create_app(Settings(data_dir=tmp_path))
        app.state.runtime.data_epoch = epoch
        app.state.runtime.ready = True
        app.state.database = db
        app.state.clock = lambda: NOW
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            yield db, client
    finally:
        await db.close()


async def _snapshot(session: AsyncSession, week: int, names: str, ids: dict[str, str]) -> str:
    """独立准备已提交的查询样本，历史数值按周区分，最新周包含同值、零和未知。"""
    day = FIRST + week * WEEK
    stamp = scheduled_at(day)
    period = new_period(day, stamp)
    finalize(period, "success_normal", stamp + 2)
    session.add(period)
    await session.flush()
    task = str(new_id())
    data = {"id": task, "period": period.id, "stamp": stamp, "size": len(names)}
    # 样本的任务、尝试、原文和快照各在独立表中，复用同一 UUID 简化外键。
    for sql in (
        """INSERT INTO tasks (id, task_type, status, trigger_type, period_id, idempotency_key,
               payload_json, available_at, created_at, updated_at)
           VALUES (:id,
           'collection','succeeded','scheduled',:period,:id,'{}',:stamp,:stamp,:stamp)""",
        """INSERT INTO task_attempts (id, task_id, attempt_no, status, budget_kind, started_at)
           VALUES (:id,:id,1,'succeeded','none',:stamp)""",
        """INSERT INTO collection_raw_data (id, 
        attempt_id, source_url, http_status, content_encoding,
               response_body, content_hash, content_size, fetched_at, created_at)
           VALUES (:id,:id,'https://github.com/trending',200,'identity',X'00','test',1,:stamp,:stamp)""",
        """INSERT INTO weekly_snapshots (id, period_id, task_id, raw_data_id, source_url,
               captured_at, committed_at, raw_item_count, parsed_item_count, parser_version,
               collection_type, created_at)
           VALUES (:id,:period,:id,:id,'https://github.com/trending',:stamp+1,:stamp+2,
               :size,:size,'test','normal',:stamp)""",
    ):
        await session.execute(text(sql), data)
    for rank, name in enumerate(names, 1):
        await session.execute(
            text("""
            INSERT INTO weekly_snapshot_items (id, snapshot_id, repository_id, original_rank,
               original_full_name, original_url, original_language, stars_total, stars_period,
               forks_total, created_at)
            VALUES (:item,:id,:repo,:rank,:name,:name,:language,:stars,:delta,:forks,:stamp)
        """),
            {
                **data,
                "item": str(new_id()),
                "repo": ids[name],
                "name": f"org/{name}",
                "language": None if name == "b" else "Python",
                "rank": rank,
                "stars": week * 10 if rank != 4 else None,
                "delta": [None, 99, 15, 0][rank - 1],
                "forks": [4, 99, 0, 9][rank - 1],
            },
        )
    return task


@pytest.fixture
async def history(api: tuple[Database, AsyncClient]) -> AsyncClient:
    """跨年榜单，连续漏采后新一期出现历史别名归并，当前周仍待采集。"""
    db, client = api
    ids = {name: str(new_id()) for name in "abcdx"}
    async with db.transaction(immediate=True) as session:
        for name, repo in ids.items():
            await session.execute(
                text("""
                INSERT INTO repositories (id, current_owner, current_full_name, current_name,
                   current_url, identity_status, availability_status, created_at, updated_at)
                VALUES (:repo, 'org', 'org/' || :name, :name, 'https://github.com/org/' || :name,
                   :status, 'unknown', 0, 0)
            """),
                {"repo": repo, "name": name, "status": "merged" if name == "x" else "provisional"},
            )
        await _snapshot(session, 1, "ab", ids)
        await _snapshot(session, 2, "xc", ids)
        for week in (3, 4, 6):
            session.add(new_period(FIRST + week * WEEK, NOW))
        task = await _snapshot(session, 5, "xabd", ids)
        await session.execute(
            text("""
            INSERT INTO repository_redirects (source_repository_id, target_repository_id,
                merge_reason, merged_at, task_id) VALUES (:old,:new,'alias',:now,:task)
        """),
            {"old": ids["x"], "new": ids["a"], "now": NOW, "task": task},
        )
        await session.execute(text("INSERT INTO favorites VALUES (:id, 17)"), {"id": ids["a"]})
        await session.execute(
            text("""
            INSERT INTO repository_metadata (id,repository_id,field_name,value_json,
                value_observed_at,fetch_status)
            VALUES (:id,:repo,'stars','999',:stamp,'succeeded')
        """),
            {"id": str(new_id()), "repo": ids["a"], "stamp": NOW},
        )
    return client


async def _weekly(client: AsyncClient, **params: str) -> Weekly:
    response = await client.get("/api/v1/weekly", params=params)
    assert response.status_code == 200, response.text
    body = Envelope[Weekly].model_validate(response.json())
    assert body.data_epoch is not None
    return body.data


async def test_empty_and_missing(api: tuple[Database, AsyncClient]) -> None:
    """无历史、空快照、日期不存在和参数错误分别返回真实状态。"""
    db, client = api
    async with db.transaction() as session:
        session.add(new_period(CURRENT, NOW))
    data = await _weekly(client)
    assert data.items == [] and data.snapshot is None and data.manual_collection.allowed
    assert data.current_period and data.current_period.project_count is None
    assert data.display_period == data.current_period
    assert (await client.get("/api/v1/periods/missed")).json()["data"]["periods"] == []
    missing = await client.get("/api/v1/weekly?period_date=2019-12-30")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "NOT_FOUND"
    assert (await client.get("/api/v1/weekly?sort=invalid")).status_code == 422


async def test_history_and_current(history: AsyncClient) -> None:
    """DEC-19/39/64/77：当前周独立、历史取当时指标、归并保留首排名且只计一次。"""
    data = await _weekly(history)
    assert data.current_period and data.current_period.period_start_date == CURRENT
    assert data.display_period and data.display_period.period_start_date == CURRENT - WEEK
    assert data.snapshot and data.snapshot.project_count == data.display_period.project_count == 3
    assert data.snapshot.captured_at == scheduled_at(CURRENT - WEEK) + 1
    assert data.previous_date == CURRENT - 2 * WEEK and data.next_date == CURRENT
    assert [
        (r.name, r.metrics.rank, r.appearance_status, r.appearance_count, r.consecutive_count)
        for r in data.items
    ] == [("a", 1, "continuous", 3, 3), ("b", 3, "again", 2, 1), ("d", 4, "first", 1, 1)]
    old = await _weekly(history, period_date="2026-12-28")
    item = old.items[0]
    assert item.id == data.items[0].id and item.favorite and item.favorited_at == 17
    assert item.appearance_status == "first" and item.appearance_count == 1
    assert item.metrics.stars_total == 10 and item.metadata_updated_at == NOW
    missing = await _weekly(history, period_date="2027-01-18")
    assert missing.display_period and missing.display_period.status == "missed"
    assert missing.snapshot is None and not missing.items
    waiting = await _weekly(history, period_date=CURRENT.isoformat())
    assert not waiting.items and waiting.next_date is None


async def test_archive(history: AsyncClient, api: tuple[Database, AsyncClient]) -> None:
    """完整归档包含豁免和待采集，漏采列表仅含两个截止未成功周期。"""
    response = await history.get("/api/v1/periods")
    archive = Envelope[Archive].model_validate(response.json()).data.periods
    assert [p.project_count for p in archive] == [None, 3, None, None, 2, 2, None]
    assert archive[-1].status == "exempt"
    response = await history.get("/api/v1/periods/missed")
    assert Envelope[Archive].model_validate(response.json()).data.periods == archive[2:4]
    async with api[0].transaction() as session:
        assert await current_period(session, scheduled_at(CURRENT - WEEK)) == archive[1]


async def test_filters_and_sort(history: AsyncClient) -> None:
    """P01-E04/05/06：按未筛选榜计数，交集筛选，未知置尾，同值沿用原排名。"""
    for sort, ranks in [
        ("rank", [1, 3, 4]),
        ("stars_total", [1, 3, 4]),
        ("stars_period", [3, 4, 1]),
        ("forks_total", [4, 1, 3]),
    ]:
        assert [r.metrics.rank for r in (await _weekly(history, sort=sort)).items] == ranks
    for appearance, language, names in [
        ("first", "Python", ["d"]),
        ("continuous", "Python", ["a"]),
        ("again", "unknown", ["b"]),
        ("again", "Python", []),
    ]:
        data = await _weekly(history, appearance=appearance, language=language)
        assert [r.name for r in data.items] == names
        assert data.counts.model_dump() == {"all": 3, "first": 1, "continuous": 1, "again": 1}
        assert {v.language: v.count for v in data.languages} == {"Python": 2, None: 1}


async def test_collection_claim_recovery_and_budget(tmp_path: Path) -> None:
    """独立库验证实际领取扣预算、并发门禁及重启恢复。"""
    from github_weekly.infrastructure.database.models import CollectionPeriods, TaskAttempts, Tasks
    from github_weekly.modules.scheduler import periods, policy
    from github_weekly.modules.task import queue

    start = scheduled_at(FIRST)
    db, _, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3", clock=lambda: start
    )
    now = scheduled_at(FIRST + WEEK)
    try:
        async with db.transaction(immediate=True) as session:
            task = await periods.schedule(session, now, "scheduled")
            assert task is not None
            period = await policy.current(session, now)
            assert period is not None
            assert period.initial_auto_used == 0
            claimed = await queue.claim(session, now)
            assert claimed is not None
            assert period.initial_auto_used == 1
            assert period.retry_used == 0
            assert await queue.claim(session, now) is None
        async with db.transaction(immediate=True) as session:
            await periods.recover(session, now + 1000, restored=False)
            old = await session.get(Tasks, claimed.task_id)
            attempt = await session.get(TaskAttempts, claimed.attempt_id)
            assert old is not None and old.status == "interrupted"
            assert attempt is not None and attempt.status == "interrupted"
            retry = await periods.schedule(session, now + 1000, "startup")
            assert retry is not None
            next_claim = await queue.claim(session, now + 1000)
            assert next_claim is not None
            period = await session.get(CollectionPeriods, claimed.period_id)
            assert period is not None and period.retry_used == 1
            assert period.initial_auto_used == 1
    finally:
        await db.close()


async def test_collection_transaction_rollback(tmp_path: Path) -> None:
    """写事务失败后任务领取及预算必须一起回滚。"""
    from github_weekly.infrastructure.database.models import Tasks
    from github_weekly.modules.scheduler import periods, policy
    from github_weekly.modules.task import queue

    start = scheduled_at(FIRST)
    db, _, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3", clock=lambda: start
    )
    now = scheduled_at(FIRST + WEEK)
    try:
        async with db.transaction(immediate=True) as session:
            task = await periods.schedule(session, now, "scheduled")
            assert task is not None
            task_id = task.id
        with pytest.raises(RuntimeError, match="rollback probe"):
            async with db.transaction(immediate=True) as session:
                assert await queue.claim(session, now) is not None
                raise RuntimeError("rollback probe")
        async with db.transaction(immediate=True) as session:
            task = await session.get(Tasks, task_id)
            period = await policy.current(session, now)
            assert task is not None and task.status == "queued"
            assert period is not None and period.initial_auto_used == 0
            assert period.retry_used == 0
            assert await queue.claim(session, now) is not None
    finally:
        await db.close()


async def test_collection_snapshot_atomicity(tmp_path: Path) -> None:
    """故障注入验证快照事务回滚，原始响应独立保留；样本不是实网验收。"""
    from hashlib import sha256

    from github_weekly.infrastructure.database.models import (
        CollectionPeriods,
        CollectionRawData,
        TaskAttempts,
        Tasks,
        WeeklySnapshots,
    )
    from github_weekly.infrastructure.github.trending import TrendingResponse
    from github_weekly.modules.collection.parser import ParsedTrending, TrendingItem
    from github_weekly.modules.collection.service import ValidatedCollection, archive_response
    from github_weekly.modules.scheduler import periods, policy
    from github_weekly.modules.snapshot import commit_collection
    from github_weekly.modules.task import queue

    start = scheduled_at(FIRST)
    db, _, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3", clock=lambda: start
    )
    now = scheduled_at(FIRST + WEEK)
    try:
        async with db.transaction(immediate=True) as session:
            assert await periods.schedule(session, now, "scheduled") is not None
            claimed = await queue.claim(session, now)
            assert claimed is not None
        body = b"transaction fixture"
        response = TrendingResponse(
            body=body,
            fetched_at=now,
            content_type="text/html",
            content_hash=sha256(body).hexdigest(),
            status=200,
        )
        item = TrendingItem(
            rank=1,
            full_name="example/project",
            url="https://github.com/example/project",
            description=None,
            language=None,
            stars_total=10,
            forks_total=1,
            stars_period=2,
        )
        result = ValidatedCollection(
            response=response, parsed=ParsedTrending(raw_count=1, parsed_count=1, items=(item,))
        )
        raw_id = await archive_response(db, claimed.attempt_id, response)
        with pytest.raises(RuntimeError, match="rollback probe"):
            async with db.transaction(immediate=True) as session:
                assert await commit_collection(session, claimed, result, raw_id, now + 1)
                raise RuntimeError("rollback probe")
        async with db.transaction(immediate=True) as session:
            task = await session.get(Tasks, claimed.task_id)
            attempt = await session.get(TaskAttempts, claimed.attempt_id)
            period = await session.get(CollectionPeriods, claimed.period_id)
            assert task is not None and task.status == "running"
            assert attempt is not None and attempt.status == "running"
            assert attempt.committed_at is None
            assert period is not None and period.status == "pending"
            assert await session.get(CollectionRawData, raw_id) is not None
            assert (
                await session.execute(text("SELECT COUNT(*) FROM weekly_snapshots"))
            ).scalar_one() == 0
            assert (
                await session.execute(text("SELECT COUNT(*) FROM weekly_snapshot_items"))
            ).scalar_one() == 0
            assert (await session.execute(text("SELECT COUNT(*) FROM tasks"))).scalar_one() == 1
            assert await commit_collection(session, claimed, result, raw_id, now + 2)
        async with db.transaction() as session:
            task = await session.get(Tasks, claimed.task_id)
            period = await policy.current(session, now)
            attempt = await session.get(TaskAttempts, claimed.attempt_id)
            assert task is not None and task.status == "succeeded"
            assert period is not None and period.status == "success_normal"
            assert attempt is not None and attempt.status == "succeeded"
            assert attempt.committed_at == now + 2
            snapshot = (await session.scalars(select(WeeklySnapshots))).one()
            assert snapshot.raw_data_id == raw_id
            assert snapshot.task_id == claimed.task_id
    finally:
        await db.close()


async def test_manual_collection_updates_weekly(
    api: tuple[Database, AsyncClient], monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    from github_weekly.infrastructure.github import trending
    from github_weekly.modules import task
    from github_weekly.modules.collection import service
    from github_weekly.modules.task import queue

    html = b'<article class="Box-row"><h2><a href="/Org/Repo">Repo</a></h2></article>'

    async def request_once(_client: httpx.AsyncClient) -> trending.TrendingResponse:
        transport = httpx.MockTransport(
            lambda _: httpx.Response(200, headers={"Content-Type": "text/html"}, content=html)
        )
        async with httpx.AsyncClient(transport=transport) as fake:
            return await trending.fetch_trending(fake)

    monkeypatch.setattr(service, "fetch_trending", request_once)
    monkeypatch.setattr(service, "utc_ms", lambda: NOW + 1)
    monkeypatch.setattr(trending, "utc_ms", lambda: NOW + 1)
    monkeypatch.setattr(task, "utc_ms", lambda: NOW + 2)
    db, client = api
    async with db.transaction() as session:
        session.add(new_period(CURRENT, NOW))
    before = await _weekly(client)
    assert before.snapshot is None and before.items == []
    response = await client.post("/api/v1/collection/run", json={"idempotency_key": str(new_id())})
    assert response.status_code == 202, response.text
    async with db.transaction(immediate=True) as session:
        claim = await queue.claim(session, NOW)
    assert claim is not None and claim.task_id == response.json()["data"]["task_id"]
    await task.execute_collection(db, claim)
    after = await _weekly(client)
    assert after.snapshot is not None
    assert [item.name for item in after.items] == ["Repo"]
    result = await client.get(f"/api/v1/tasks/{claim.task_id}")
    assert result.status_code == 200 and result.json()["data"]["task"]["status"] == "succeeded"
    detail = await client.get(
        "/api/v1/repositories/resolve", params={"owner": "Org", "name": "Repo"}
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["data"]["repository"]["id"] == str(after.items[0].id)


async def test_identity_confirmation_and_conflict(api):
    from sqlalchemy import select

    from github_weekly.infrastructure.database.models import Repositories, RepositoryNames
    from github_weekly.modules.repository.identity import IdentityConflict, confirm_identity

    db, _ = api
    async with db.transaction(immediate=True) as session:
        repo_id = str(new_id())
        session.add(
            Repositories(
                id=repo_id,
                current_full_name="Org/Old",
                current_owner="Org",
                current_name="Old",
                current_url="https://github.com/Org/Old",
                identity_status="provisional",
                availability_status="unknown",
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.add(
            RepositoryNames(
                id=str(new_id()),
                repository_id=repo_id,
                full_name="Org/Old",
                normalized_name="org/old",
                owner="Org",
                name="Old",
                first_seen_at=NOW,
                last_seen_at=NOW,
            )
        )
        await session.flush()
        result = await confirm_identity(
            session, repo_id, 123, "New/Repo", "https://github.com/New/Repo", NOW + 1
        )
        assert result == repo_id
        repo = await session.get(Repositories, repo_id)
        assert repo is not None
        assert repo.github_repository_id == 123
        assert repo.identity_status == "confirmed"
        assert repo.current_full_name == "New/Repo"
        names = (
            await session.scalars(
                select(RepositoryNames.full_name).where(RepositoryNames.repository_id == repo_id)
            )
        ).all()
        assert set(names) == {"Org/Old", "New/Repo"}
        with pytest.raises(IdentityConflict):
            await confirm_identity(
                session, repo_id, 456, "New/Repo", "https://github.com/New/Repo", NOW + 2
            )
        assert repo.github_repository_id == 123

        reused_id = str(new_id())
        session.add(
            Repositories(
                id=reused_id,
                current_full_name="New/Repo",
                current_owner="New",
                current_name="Repo",
                current_url="https://github.com/New/Repo",
                identity_status="provisional",
                availability_status="unknown",
                created_at=NOW + 3,
                updated_at=NOW + 3,
            )
        )
        await session.flush()
        result = await confirm_identity(
            session, reused_id, 456, "New/Repo", "https://github.com/New/Repo", NOW + 4
        )
        assert result == reused_id
        assert repo.github_repository_id == 123
        reused = await session.get(Repositories, reused_id)
        assert reused is not None and reused.github_repository_id == 456


async def test_identity_merge_preserves_history_and_user_data(api):
    from github_weekly.infrastructure.database.models import (
        ChatSessions, Favorites, Repositories, RepositoryRedirects, WeeklySnapshotItems,
    )
    from github_weekly.modules.repository.identity import confirm_identity

    db, client = api
    ids = {name: str(new_id()) for name in "ab"}
    chat_id = str(new_id())
    async with db.transaction(immediate=True) as session:
        for name in "ab":
            session.add(Repositories(
                id=ids[name], current_full_name=f"org/{name}", current_owner="org",
                current_name=name, current_url=f"https://github.com/org/{name}",
                identity_status="provisional", availability_status="unknown",
                created_at=NOW, updated_at=NOW,
            ))
        await session.flush()
        task_id = await _snapshot(session, 5, "ab", ids)
        await confirm_identity(session, ids["b"], 123, "org/b", "https://github.com/org/b", NOW)
        session.add_all([
            Favorites(repository_id=ids["a"], created_at=10),
            Favorites(repository_id=ids["b"], created_at=20),
            ChatSessions(
                id=chat_id,
                repository_id=ids["a"],
                title="项目归并前的历史会话",
                created_at=10,
                updated_at=10,
            ),
        ])
        await session.flush()
        result = await confirm_identity(
            session, ids["a"], 123, "org/b", "https://github.com/org/b", NOW + 1,
            task_id=task_id,
        )
        assert result == ids["b"]
        source = await session.get(Repositories, ids["a"])
        redirect = await session.get(RepositoryRedirects, ids["a"])
        assert source is not None and source.identity_status == "merged"
        assert redirect is not None and redirect.target_repository_id == ids["b"]
        assert redirect.task_id == task_id
        favorite = await session.get(Favorites, ids["b"])
        assert favorite is not None and favorite.created_at == 10
        assert await session.get(Favorites, ids["a"]) is None
        chat = await session.get(ChatSessions, chat_id)
        assert chat is not None and chat.repository_id == ids["b"]
        assert chat.title == "项目归并前的历史会话"
        assert chat.created_at == 10
        assert chat.updated_at == 10
        original = (await session.scalars(select(WeeklySnapshotItems).where(
            WeeklySnapshotItems.repository_id == ids["a"]
        ))).all()
        assert len(original) == 1 and original[0].original_rank == 1

        target_original = (
            await session.scalars(
                select(WeeklySnapshotItems).where(
                    WeeklySnapshotItems.repository_id == ids["b"]
                )
            )
        ).all()

        assert len(target_original) == 1
        assert target_original[0].original_rank == 2

    weekly = await _weekly(client, period_date=str(FIRST + 5 * WEEK))
    assert len(weekly.items) == 1
    assert str(weekly.items[0].id) == ids["b"]
    assert weekly.items[0].metrics.rank == 1
