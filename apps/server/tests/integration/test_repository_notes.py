"""项目个人备注接口专项测试，使用真实临时 SQLite 与 FastAPI 接口。"""

from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.database.models import (
    Repositories,
    RepositoryIntroductions,
    RepositoryNotes,
    RepositoryReadmes,
    Tasks,
)
from github_weekly.main import create_app
from github_weekly.modules.settings.providers import HTTPProvider
from github_weekly.shared.time import new_id, utc_ms

RID_A = str(new_id())
RID_B = str(new_id())
PRIVATE = "PRIVATE_NOTE_MUST_NOT_REACH_AI_73921"


def _repo(rid, name, gid):
    now = utc_ms()
    return Repositories(
        id=rid,
        current_full_name=f"org/{name}",
        current_owner="org",
        current_name=name,
        current_url=f"https://github.com/org/{name}",
        identity_status="confirmed",
        github_repository_id=gid,
        availability_status="available",
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
async def db(tmp_path):
    database, _, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3"
    )
    try:
        async with database.transaction(immediate=True) as session:
            session.add(_repo(RID_A, "alpha", 101))
            session.add(_repo(RID_B, "beta", 202))
        yield database
    finally:
        await database.close()


def make_client(tmp_path):
    return TestClient(
        create_app(Settings(data_dir=tmp_path)),
        base_url="http://localhost",
    )


def note_url(rid, note_id=None):
    base = f"/api/v1/repositories/{rid}/notes"
    return f"{base}/{note_id}" if note_id else base


def create(client, rid, content):
    return client.post(note_url(rid), json={"content": content})


async def test_create_note_succeeds(db, tmp_path):
    with make_client(tmp_path) as client:
        response = create(client, RID_A, "第一条备注")
        assert response.status_code == 201, response.text
        data = response.json()["data"]
        assert data["content"] == "第一条备注"
        assert data["revision"] == 0
        assert data["repository_id"] == RID_A


async def test_unfavorited_repository_allows_note(db, tmp_path):
    with make_client(tmp_path) as client:
        assert create(client, RID_A, "未收藏也能备注").status_code == 201


async def test_multiple_notes_per_repository(db, tmp_path):
    with make_client(tmp_path) as client:
        for text in ("一", "二", "三"):
            assert create(client, RID_A, text).status_code == 201
        page = client.get(note_url(RID_A)).json()["data"]
        assert page["total"] == 3


async def test_notes_isolated_between_repositories(db, tmp_path):
    with make_client(tmp_path) as client:
        create(client, RID_A, "属于 A")
        create(client, RID_B, "属于 B")
        a = client.get(note_url(RID_A)).json()["data"]
        b = client.get(note_url(RID_B)).json()["data"]
        assert [n["content"] for n in a["items"]] == ["属于 A"]
        assert [n["content"] for n in b["items"]] == ["属于 B"]


async def test_blank_content_returns_422(db, tmp_path):
    with make_client(tmp_path) as client:
        assert client.post(note_url(RID_A), json={"content": "   "}).status_code == 422


async def test_overlong_content_returns_422(db, tmp_path):
    with make_client(tmp_path) as client:
        response = client.post(note_url(RID_A), json={"content": "x" * 50001})
        assert response.status_code == 422


async def test_markdown_content_saved_verbatim(db, tmp_path):
    markdown = "# 标题\n\n- 列表\n\n```python\nprint('x')\n```\n"
    with make_client(tmp_path) as client:
        data = create(client, RID_A, markdown).json()["data"]
        assert data["content"] == markdown


async def test_update_increments_revision(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "旧内容").json()["data"]
        response = client.put(
            note_url(RID_A, note["id"]),
            json={"content": "新内容", "revision": 0},
        )
        assert response.status_code == 200, response.text
        updated = response.json()["data"]
        assert updated["content"] == "新内容"
        assert updated["revision"] == 1


async def test_update_preserves_created_at(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "初始").json()["data"]
        updated = client.put(
            note_url(RID_A, note["id"]),
            json={"content": "修改", "revision": 0},
        ).json()["data"]
        assert updated["created_at"] == note["created_at"]


async def test_stale_revision_update_returns_409(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "初始").json()["data"]
        response = client.put(
            note_url(RID_A, note["id"]),
            json={"content": "修改", "revision": 99},
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "REVISION_CONFLICT"


async def test_stale_revision_delete_returns_409(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "初始").json()["data"]
        response = client.delete(
            note_url(RID_A, note["id"]), params={"revision": 99}
        )
        assert response.status_code == 409


async def test_delete_note_succeeds(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "待删除").json()["data"]
        response = client.delete(
            note_url(RID_A, note["id"]), params={"revision": 0}
        )
        assert response.status_code == 200
        assert response.json()["data"]["deleted"] is True
        assert client.get(note_url(RID_A)).json()["data"]["total"] == 0


async def test_cross_project_update_returns_404(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "A 的备注").json()["data"]
        response = client.put(
            note_url(RID_B, note["id"]),
            json={"content": "越权", "revision": 0},
        )
        assert response.status_code == 404


async def test_cross_project_delete_returns_404(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "A 的备注").json()["data"]
        response = client.delete(
            note_url(RID_B, note["id"]), params={"revision": 0}
        )
        assert response.status_code == 404


async def test_notes_ordered_by_created_at_desc(db, tmp_path):
    with make_client(tmp_path) as client:
        first = create(client, RID_A, "第一").json()["data"]
        second = create(client, RID_A, "第二").json()["data"]
        page = client.get(note_url(RID_A)).json()["data"]
        assert [n["id"] for n in page["items"]] == [second["id"], first["id"]]


async def test_stable_order_same_created_at(db, tmp_path):
    stamp = utc_ms()
    async with db.transaction(immediate=True) as session:
        for i in range(3):
            session.add(
                RepositoryNotes(
                    id=str(new_id()),
                    repository_id=RID_A,
                    content=f"同时 {i}",
                    revision=0,
                    created_at=stamp,
                    updated_at=stamp,
                )
            )
    with make_client(tmp_path) as client:
        items = client.get(note_url(RID_A)).json()["data"]["items"]
        ids = [n["id"] for n in items]
        assert ids == sorted(ids, reverse=True)


async def test_pagination_over_twenty(db, tmp_path):
    async with db.transaction(immediate=True) as session:
        now = utc_ms()
        for i in range(25):
            session.add(
                RepositoryNotes(
                    id=str(new_id()),
                    repository_id=RID_A,
                    content=f"第 {i} 条",
                    revision=0,
                    created_at=now + i,
                    updated_at=now + i,
                )
            )
    with make_client(tmp_path) as client:
        page1 = client.get(note_url(RID_A)).json()["data"]
        assert page1["total"] == 25
        assert len(page1["items"]) == 20
        page2 = client.get(note_url(RID_A), params={"page": 2}).json()["data"]
        assert len(page2["items"]) == 5


async def test_unfavorite_preserves_notes(db, tmp_path):
    with make_client(tmp_path) as client:
        create(client, RID_A, "保留的备注")
        # 收藏后再取消，仅验证备注不受影响。
        client.put(f"/api/v1/repositories/{RID_A}/favorite")
        client.delete(f"/api/v1/repositories/{RID_A}/favorite")
        assert client.get(note_url(RID_A)).json()["data"]["total"] == 1


async def _merge_source_with_note(db, target_id, target_gid, content):
    source_id = str(new_id())
    now = utc_ms()
    async with db.transaction(immediate=True) as session:
        session.add(
            Repositories(
                id=source_id,
                current_full_name="org/source",
                current_owner="org",
                current_name="source",
                current_url="https://github.com/org/source",
                identity_status="provisional",
                availability_status="unknown",
                created_at=now,
                updated_at=now,
            )
        )
        await session.flush()
        if content is not None:
            session.add(
                RepositoryNotes(
                    id=str(new_id()),
                    repository_id=source_id,
                    content=content,
                    revision=0,
                    created_at=now,
                    updated_at=now,
                )
            )
        task_id = str(new_id())
        session.add(
            Tasks(
                id=task_id,
                task_type="metadata_refresh",
                trigger_type="post_collection",
                repository_id=source_id,
                status="queued",
                idempotency_key=task_id,
                payload_json="{}",
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        await session.flush()
        from github_weekly.modules.repository.identity import confirm_identity

        target = await session.get(Repositories, target_id)
        await confirm_identity(
            session,
            source_id,
            target_gid,
            target.current_full_name,
            target.current_url,
            now + 1,
            task_id=task_id,
        )
    return source_id


async def test_merge_preserves_all_notes(db, tmp_path):
    source_id = await _merge_source_with_note(db, RID_A, 101, "归并备注")
    async with db.transaction() as session:
        rows = (
            await session.scalars(
                select(RepositoryNotes).where(
                    RepositoryNotes.repository_id == RID_A
                )
            )
        ).all()
        assert len(rows) == 1
        assert rows[0].content == "归并备注"
        assert await session.get(RepositoryNotes, str(rows[0].id)) is not None
    with make_client(tmp_path) as client:
        page = client.get(note_url(RID_A)).json()["data"]
        assert page["total"] == 1
        assert page["items"][0]["content"] == "归并备注"


async def test_old_repository_id_accesses_merged_notes(db, tmp_path):
    source_id = await _merge_source_with_note(db, RID_A, 101, "旧 ID 备注")
    with make_client(tmp_path) as client:
        page = client.get(note_url(source_id)).json()["data"]
        assert page["total"] == 1
        assert page["items"][0]["content"] == "旧 ID 备注"


async def test_merge_failure_rolls_back_notes(db, tmp_path):
    source_id = str(new_id())
    now = utc_ms()
    note_id = str(new_id())
    task_id = str(new_id())

    from github_weekly.modules.repository.identity import confirm_identity

    # 先提交备注、来源项目和任务。
    async with db.transaction(immediate=True) as session:
        session.add(
            Repositories(
                id=source_id,
                current_full_name="org/source",
                current_owner="org",
                current_name="source",
                current_url="https://github.com/org/source",
                identity_status="provisional",
                availability_status="unknown",
                created_at=now,
                updated_at=now,
            )
        )
        await session.flush()
        session.add(
            RepositoryNotes(
                id=note_id,
                repository_id=source_id,
                content="回滚备注",
                revision=0,
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            Tasks(
                id=task_id,
                task_type="metadata_refresh",
                trigger_type="post_collection",
                repository_id=source_id,
                status="queued",
                idempotency_key=task_id,
                payload_json="{}",
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )

    # 归并事务内抛出异常，触发整体回滚。
    with pytest.raises(RuntimeError, match="rollback probe"):
        async with db.transaction(immediate=True) as session:
            await confirm_identity(
                session,
                source_id,
                101,
                "org/alpha",
                "https://github.com/org/alpha",
                now + 1,
                task_id=task_id,
            )
            raise RuntimeError("rollback probe")

    async with db.transaction() as session:
        note = await session.get(RepositoryNotes, note_id)
        assert note is not None
        assert note.repository_id == source_id


async def test_note_count_in_list(db, tmp_path):
    from datetime import date

    from github_weekly.modules.scheduler.policy import WEEK, finalize, new_period, scheduled_at

    first = date(2026, 12, 21)
    async with db.transaction(immediate=True) as session:
        day = first + WEEK
        stamp = scheduled_at(day)
        period = new_period(day, stamp)
        finalize(period, "success_normal", stamp + 2)
        session.add(period)
        await session.flush()
        task = str(new_id())
        await session.execute(
            __import__("sqlalchemy").text(
                """INSERT INTO tasks (id, task_type, status, trigger_type, period_id,
                       idempotency_key, payload_json, available_at, created_at, updated_at)
                   VALUES (:id,'collection','succeeded','scheduled',:period,:id,'{}',:stamp,:stamp,:stamp)"""
            ),
            {"id": task, "period": period.id, "stamp": stamp},
        )
        await session.execute(
            __import__("sqlalchemy").text(
                """INSERT INTO task_attempts (id, task_id, attempt_no, status, budget_kind, started_at)
                   VALUES (:id,:id,1,'succeeded','none',:stamp)"""
            ),
            {"id": task, "stamp": stamp},
        )
        await session.execute(
            __import__("sqlalchemy").text(
                """INSERT INTO collection_raw_data (id, attempt_id, source_url, http_status,
                       content_encoding, response_body, content_hash, content_size, fetched_at, created_at)
                   VALUES (:id,:id,'https://github.com/trending',200,'identity',X'00','test',1,:stamp,:stamp)"""
            ),
            {"id": task, "stamp": stamp},
        )
        await session.execute(
            __import__("sqlalchemy").text(
                """INSERT INTO weekly_snapshots (id, period_id, task_id, raw_data_id, source_url,
                       captured_at, committed_at, raw_item_count, parsed_item_count,
                       parser_version, collection_type, created_at)
                   VALUES (:id,:period,:id,:id,'https://github.com/trending',:stamp+1,:stamp+2,
                       1,1,'test','normal',:stamp)"""
            ),
            {"id": task, "period": period.id, "stamp": stamp},
        )
        await session.execute(
            __import__("sqlalchemy").text(
                """INSERT INTO weekly_snapshot_items (id, snapshot_id, repository_id, original_rank,
                       original_full_name, original_url, original_language, stars_total,
                       stars_period, forks_total, created_at)
                   VALUES (:item,:id,:repo,1,'org/alpha','https://github.com/org/alpha',
                       'Python',10,2,1,:stamp)"""
            ),
            {"item": str(new_id()), "id": task, "repo": RID_A, "stamp": stamp},
        )
        for i in range(3):
            session.add(
                RepositoryNotes(
                    id=str(new_id()),
                    repository_id=RID_A,
                    content=f"备注 {i}",
                    revision=0,
                    created_at=stamp,
                    updated_at=stamp,
                )
            )

    with make_client(tmp_path) as client:
        weekly = client.get(
            "/api/v1/weekly", params={"period_date": (first + WEEK).isoformat()}
        )
        assert weekly.status_code == 200, weekly.text
        items = weekly.json()["data"]["items"]
        assert len(items) == 1
        assert items[0]["note_count"] == 3


async def test_notes_survive_restart(db, tmp_path):
    with make_client(tmp_path) as client:
        create(client, RID_A, "重启后仍在")
    await db.close()
    db, _, _ = await initialize_database(
        tmp_path / "database" / "github_weekly.sqlite3"
    )
    try:
        with make_client(tmp_path) as client:
            page = client.get(note_url(RID_A)).json()["data"]
            assert page["total"] == 1
            assert page["items"][0]["content"] == "重启后仍在"
    finally:
        await db.close()


async def test_notes_do_not_reach_introduction_ai(db, tmp_path, monkeypatch):
    from time import monotonic, sleep

    now = utc_ms()
    readme = "A local Markdown editor."
    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryNotes(
                id=str(new_id()),
                repository_id=RID_A,
                content=PRIVATE,
                revision=0,
                created_at=now,
                updated_at=now,
            )
        )
        session.add(
            RepositoryReadmes(
                repository_id=RID_A,
                content=readme,
                content_version=1,
                content_hash=__import__("hashlib").sha256(readme.encode()).hexdigest(),
                fetch_status="succeeded",
                fetched_at=now,
            )
        )
        task_id = str(new_id())
        session.add(
            Tasks(
                id=task_id,
                task_type="introduction_generate",
                trigger_type="post_collection",
                repository_id=RID_A,
                status="queued",
                idempotency_key=task_id,
                payload_json="{}",
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )

    captured = []

    async def generate(self, messages):
        captured.append(messages)
        return "这是一个本地 Markdown 编辑器，支持实时预览。"

    monkeypatch.setattr(HTTPProvider, "generate", generate)

    with make_client(tmp_path) as client:
        model = {
            "name": "测试模型",
            "provider": "ollama",
            "base_url": "http://127.0.0.1:1",
            "model_name": "test",
        }
        assert client.post("/api/v1/settings/models", json=model).status_code == 201
        deadline = monotonic() + 5
        while monotonic() < deadline:
            task = client.get(f"/api/v1/tasks/{task_id}").json()["data"]["task"]
            if task["status"] not in ("queued", "running"):
                break
            sleep(0.05)

    assert captured, "模型未被调用"
    for message in captured[0]:
        assert PRIVATE not in message["content"]


async def test_notes_do_not_reach_chat_ai(db, tmp_path):
    from github_weekly.infrastructure.database.models import (
        AiModelConfigs,
        ChatSessions,
        RepositoryMetadata,
    )
    from github_weekly.modules.ai_chat.context import build_context

    model = AiModelConfigs(
        provider="ollama", parameters_json="{}", secret_ref="模型凭证引用"
    )
    async with db.transaction(immediate=True) as session:
        session.add(
            RepositoryNotes(
                id=str(new_id()),
                repository_id=RID_A,
                content=PRIVATE,
                revision=0,
                created_at=1,
                updated_at=1,
            )
        )
        session.add(
            ChatSessions(
                id="session-a",
                repository_id=RID_A,
                title="会话",
                created_at=1,
                updated_at=1,
            )
        )
        session.add(
            RepositoryMetadata(
                id="meta-d",
                repository_id=RID_A,
                field_name="description",
                value_json='"Local editor"',
                fetch_status="succeeded",
            )
        )
        await session.flush()
        chat_session = await session.get(ChatSessions, "session-a")
        messages, _sources, _cropped, _limited = await build_context(
            session, chat_session, model, "用途？", 1
        )
    assert PRIVATE not in str(messages)


async def test_home_and_detail_hide_note_content(db, tmp_path):
    with make_client(tmp_path) as client:
        create(client, RID_A, PRIVATE)
        weekly = client.get("/api/v1/weekly")
        if weekly.status_code == 200:
            assert PRIVATE not in weekly.text
        detail = client.get(f"/api/v1/repositories/{RID_A}")
        if detail.status_code == 200:
            assert PRIVATE not in detail.text


async def test_backup_restore_preserves_notes(db, tmp_path):
    with make_client(tmp_path) as client:
        note = create(client, RID_A, "备份恢复备注").json()["data"]
        exported = client.get("/api/v1/backup/export")
        assert exported.status_code == 200
        restored = client.post(
            "/api/v1/backup/restore",
            files={"file": ("backup.zip", exported.content, "application/zip")},
            data={"confirm": "true"},
        )
        assert restored.status_code == 200, restored.text
        page = client.get(note_url(RID_A)).json()["data"]
        assert page["total"] == 1
        assert page["items"][0]["content"] == "备份恢复备注"
        assert page["items"][0]["id"] == note["id"]


async def test_note_title_and_unicode_limit(db, tmp_path):
    with make_client(tmp_path) as client:
        url = note_url(RID_A)
        body = {"title": " Orca 架构 ", "content": "中" * 49999 + "🚀"}
        note = client.post(url, json=body).json()["data"]
        assert note["title"] == "Orca 架构" and note["content"] == body["content"]
        path = note_url(RID_A, note["id"])
        assert client.put(path, json={**body, "revision": 0, "content": body["content"]+"字"}).status_code == 422
        assert client.post(url, json={**body, "title": "题"*121}).status_code == 422
        assert client.put(path, json={"content": "修改", "revision": 0}).json()["data"]["title"] == note["title"]
        assert client.put(path, json={**body, "title": "新标题", "revision": 1}).status_code == 200
        assert client.get(url).json()["data"]["items"][0]["title"] == "新标题"
