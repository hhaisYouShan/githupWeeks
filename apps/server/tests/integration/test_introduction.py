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
