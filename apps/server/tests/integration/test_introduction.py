"""真实 SQLite 和后台队列，仅替换模型输出。"""

from hashlib import sha256
from time import monotonic, sleep
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.database.models import (
    Repositories,
    RepositoryIntroductions,
    RepositoryReadmes,
    Tasks,
)
from github_weekly.main import create_app
from github_weekly.modules.settings.providers import HTTPProvider
from github_weekly.shared.time import new_id, utc_ms

RID, AUTO = str(new_id()), str(new_id())
REGENERATE = f"/api/v1/repositories/{RID}/introduction/regenerate"
RETRY = "/api/v1/collection/introductions/retry"
MODEL = {
    "name": "测试模型",
    "provider": "ollama",
    "base_url": "http://127.0.0.1:1",
    "model_name": "test",
}
README = "A local Markdown editor for writers with live preview and full text search."
HASH = sha256(README.encode()).hexdigest()
INTRO = (
    "这是一款面向写作者的本地 Markdown 编辑器，支持实时预览和全文搜索。"
    "用户可以边写边查看排版效果，也可以快速定位文档中的关键词。"
)


@pytest.fixture
async def db(tmp_path):
    db, _, _ = await initialize_database(tmp_path / "database" / "github_weekly.sqlite3")
    now = utc_ms()
    try:
        async with db.transaction() as session:
            session.add(
                Repositories(
                    id=RID,
                    current_full_name="org/editor",
                    current_owner="org",
                    current_name="editor",
                    current_url="https://github.com/org/editor",
                    identity_status="confirmed",
                    github_repository_id=10,
                    availability_status="available",
                    created_at=now,
                    updated_at=now,
                )
            )
            await session.flush()
            session.add(
                RepositoryReadmes(
                    repository_id=RID,
                    content=README,
                    content_version=1,
                    content_hash=HASH,
                    fetch_status="succeeded",
                    fetched_at=now,
                )
            )
            session.add(
                Tasks(
                    id=AUTO,
                    task_type="introduction_generate",
                    trigger_type="post_collection",
                    repository_id=RID,
                    status="queued",
                    idempotency_key=AUTO,
                    payload_json="{}",
                    available_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
        yield db
    finally:
        await db.close()


def wait_for_task(client, task_id, expected="succeeded"):
    deadline = monotonic() + 5
    while True:
        task = client.get(f"/api/v1/tasks/{task_id}").json()["data"]["task"]
        if task["status"] not in ("queued", "running") or monotonic() >= deadline:
            assert task["status"] == expected, task
            return task
        sleep(0.05)


async def test_first_model_auto_generation_and_failed_retry(db, tmp_path, monkeypatch):
    updated = INTRO.replace("写作者", "文档作者")
    generate = AsyncMock(side_effect=[INTRO, "  ", updated])
    monkeypatch.setattr(HTTPProvider, "generate", generate)
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        body = {"idempotency_key": str(new_id())}
        denied = client.post(REGENERATE, json=body)
        assert (
            denied.status_code == 409 and denied.json()["error"]["code"] == "MODEL_NOT_CONFIGURED"
        )
        assert client.get(f"/api/v1/tasks/{AUTO}").json()["data"]["task"]["status"] == "queued"
        generate.assert_not_awaited()

        assert client.post("/api/v1/settings/models", json=MODEL).status_code == 201
        wait_for_task(client, AUTO)
        async with db.transaction() as session:
            original = await session.get(RepositoryIntroductions, RID)
            assert original.content == INTRO and original.content_version == 1

        response = client.post(REGENERATE, json=body)
        assert response.status_code == 202
        manual = response.json()["data"]["task_id"]
        assert client.post(REGENERATE, json=body).json()["data"]["task_id"] == manual
        wait_for_task(client, manual, "failed")
        async with db.transaction() as session:
            failed = await session.get(RepositoryIntroductions, RID)
            assert failed.generation_status == "failed" and failed.content == INTRO
            assert failed.content_version == 1 and failed.generated_at == original.generated_at

        retry = client.post(RETRY, json={"idempotency_key": str(new_id())})
        assert retry.status_code == 202
        [retry_id] = retry.json()["data"]["task_ids"]
        assert wait_for_task(client, retry_id)["parent_task_id"] == manual
        assert (
            client.post(RETRY, json={"idempotency_key": str(new_id())}).json()["data"]["task_ids"]
            == []
        )
        assert generate.await_count == 3
        async with db.transaction() as session:
            saved = await session.get(RepositoryIntroductions, RID)
            assert saved.content == updated and saved.content_version == 2


async def test_readme_changed_during_generation_preserves_source_hash(db, tmp_path, monkeypatch):
    app = create_app(Settings(data_dir=tmp_path))

    async def generate(self, messages):
        async with app.state.database.transaction(immediate=True) as session:
            row = await session.get(RepositoryReadmes, RID)
            row.content = README + " Now supports image export."
            row.content_hash = sha256(row.content.encode()).hexdigest()
            row.content_version += 1
        return INTRO

    monkeypatch.setattr(HTTPProvider, "generate", generate)
    with TestClient(app, base_url="http://localhost") as client:
        assert client.post("/api/v1/settings/models", json=MODEL).status_code == 201
        wait_for_task(client, AUTO)
        async with db.transaction() as session:
            saved = await session.get(RepositoryIntroductions, RID)
            assert saved.content == INTRO and saved.source_readme_hash == HASH
            assert (
                saved.source_readme_hash != (await session.get(RepositoryReadmes, RID)).content_hash
            )


async def test_repeat_appearance_reuses_old_introduction(db, tmp_path, monkeypatch):
    async with db.transaction() as session:
        session.add(
            RepositoryIntroductions(
                repository_id=RID,
                content=INTRO,
                content_version=1,
                generation_status="succeeded",
                source_readme_hash="older",
                updated_at=utc_ms(),
            )
        )
    generate = AsyncMock()
    monkeypatch.setattr(HTTPProvider, "generate", generate)
    with TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost") as client:
        assert client.post("/api/v1/settings/models", json=MODEL).status_code == 201
        wait_for_task(client, AUTO, "cancelled")
        generate.assert_not_awaited()
        async with db.transaction() as session:
            saved = await session.get(RepositoryIntroductions, RID)
            assert saved.content == INTRO and saved.source_readme_hash == "older"


async def test_overview_waiting_without_model(
    db,
    tmp_path,
    monkeypatch,
):
    generate = AsyncMock(return_value=INTRO)
    monkeypatch.setattr(HTTPProvider, "generate", generate)

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        response = client.get("/api/v1/collection/overview")

        assert response.status_code == 200, response.text

        data = response.json()["data"]

        assert data["introductions"]["queued"] == 1

        assert data["introduction_waiting_reasons"] == {
            "MODEL_NOT_CONFIGURED": 1,
        }

        assert sum(
            data["introduction_waiting_reasons"].values()
        ) == data["introductions"]["queued"]

        generate.assert_not_awaited()


async def test_overview_resumes_existing_task_after_model_saved(
    db,
    tmp_path,
    monkeypatch,
):
    generate = AsyncMock(return_value=INTRO)
    monkeypatch.setattr(HTTPProvider, "generate", generate)

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        before = client.get("/api/v1/collection/overview")

        assert before.status_code == 200
        assert before.json()["data"][
            "introduction_waiting_reasons"
        ] == {
            "MODEL_NOT_CONFIGURED": 1,
        }

        original = client.get(f"/api/v1/tasks/{AUTO}")

        assert original.status_code == 200
        assert original.json()["data"]["task"]["status"] == "queued"

        created = client.post(
            "/api/v1/settings/models",
            json=MODEL,
        )

        assert created.status_code == 201, created.text

        # 必须由已有任务自动继续，禁止通过重建任务完成。
        wait_for_task(client, AUTO)

        after = client.get("/api/v1/collection/overview")

        assert after.status_code == 200

        data = after.json()["data"]

        assert data["introductions"]["queued"] == 0
        assert data["introductions"]["succeeded"] == 1
        assert data["introduction_waiting_reasons"] == {}

        generate.assert_awaited_once()

        async with db.transaction() as session:
            saved = await session.get(
                RepositoryIntroductions,
                RID,
            )

            assert saved is not None
            assert saved.content == INTRO
            assert saved.generation_status == "succeeded"
            assert saved.source_readme_hash == HASH


async def test_invalid_introduction_still_fails(
    db,
    tmp_path,
    monkeypatch,
):
    generate = AsyncMock(return_value="invalid english output")
    monkeypatch.setattr(HTTPProvider, "generate", generate)

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        created = client.post(
            "/api/v1/settings/models",
            json=MODEL,
        )

        assert created.status_code == 201

        wait_for_task(client, AUTO, "failed")

        async with db.transaction() as session:
            saved = await session.get(
                RepositoryIntroductions,
                RID,
            )

            assert saved is not None
            assert saved.generation_status == "failed"
            assert saved.error_code == "INVALID_INTRODUCTION"
            assert not saved.content


async def test_future_introduction_is_normally_queued(
    db,
):
    from github_weekly.modules.ai_introduction.waiting import (
        introduction_waiting_reasons,
    )

    now = utc_ms()

    async with db.transaction(immediate=True) as session:
        task = await session.get(Tasks, AUTO)
        assert task is not None

        task.available_at = now + 60_000

    async with db.transaction() as session:
        reasons = await introduction_waiting_reasons(
            session,
            now,
        )

        assert reasons == {"QUEUED": 1}


async def test_metadata_task_blocks_introduction(
    db,
):
    from github_weekly.modules.ai_introduction.waiting import (
        introduction_waiting_reasons,
    )

    now = utc_ms()
    metadata_id = str(new_id())

    async with db.transaction(immediate=True) as session:
        session.add(
            Tasks(
                id=metadata_id,
                task_type="metadata_refresh",
                trigger_type="post_collection",
                repository_id=RID,
                status="queued",
                idempotency_key=metadata_id,
                payload_json="{}",
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )

    async with db.transaction() as session:
        reasons = await introduction_waiting_reasons(
            session,
            now,
        )

        assert reasons == {"METADATA_PENDING": 1}
        assert sum(reasons.values()) == 1


async def test_system_paused_waiting_reason(
    db,
    monkeypatch,
):
    from github_weekly.modules.ai_introduction import waiting

    monkeypatch.setattr(
        waiting.policy,
        "paused",
        AsyncMock(return_value=True),
    )

    async with db.transaction() as session:
        reasons = await waiting.introduction_waiting_reasons(
            session,
            utc_ms(),
        )

        assert reasons == {"SYSTEM_PAUSED": 1}


async def test_chat_priority_waiting_reason(
    db,
    monkeypatch,
):
    from unittest.mock import Mock

    from github_weekly.modules.ai_introduction import waiting

    monkeypatch.setattr(
        waiting.policy,
        "paused",
        AsyncMock(return_value=False),
    )

    monkeypatch.setattr(
        waiting.ModelService,
        "introduction_resolution",
        AsyncMock(return_value=(Mock(), None)),
    )

    monkeypatch.setattr(
        waiting,
        "chat_in_progress",
        AsyncMock(return_value=True),
    )

    async with db.transaction() as session:
        reasons = await waiting.introduction_waiting_reasons(
            session,
            utc_ms(),
        )

        assert reasons == {"CHAT_IN_PROGRESS": 1}


async def test_unavailable_model_waiting_reason(
    db,
    monkeypatch,
):
    from github_weekly.modules.ai_introduction import waiting

    monkeypatch.setattr(
        waiting.policy,
        "paused",
        AsyncMock(return_value=False),
    )

    monkeypatch.setattr(
        waiting.ModelService,
        "introduction_resolution",
        AsyncMock(return_value=(None, "MODEL_UNAVAILABLE")),
    )

    async with db.transaction() as session:
        reasons = await waiting.introduction_waiting_reasons(
            session,
            utc_ms(),
        )

        assert reasons == {"MODEL_UNAVAILABLE": 1}


async def test_introduction_revision_changes_after_regeneration(
    db,
    tmp_path,
    monkeypatch,
):
    updated = INTRO.replace("写作者", "文档作者")

    generate = AsyncMock(
        side_effect=[INTRO, updated],
    )

    monkeypatch.setattr(
        HTTPProvider,
        "generate",
        generate,
    )

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        created = client.post(
            "/api/v1/settings/models",
            json=MODEL,
        )

        assert created.status_code == 201

        wait_for_task(client, AUTO)

        before = client.get(
            "/api/v1/collection/overview",
        )

        assert before.status_code == 200

        first = before.json()["data"]

        assert first["introduction_revision"] > 0

        response = client.post(
            REGENERATE,
            json={
                "idempotency_key": str(new_id()),
            },
        )

        assert response.status_code == 202, response.text

        task_id = response.json()["data"]["task_id"]

        wait_for_task(client, task_id)

        after = client.get(
            "/api/v1/collection/overview",
        )

        assert after.status_code == 200

        second = after.json()["data"]

        assert (
            second["introductions"]
            == first["introductions"]
        )

        assert (
            second["introduction_revision"]
            > first["introduction_revision"]
        )

        assert generate.await_count == 2

        async with db.transaction() as session:
            saved = await session.get(
                RepositoryIntroductions,
                RID,
            )

            assert saved is not None
            assert saved.content == updated
