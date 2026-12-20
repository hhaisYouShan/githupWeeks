"""README 问答使用独立 SQLite 和真实后台任务，仅替换模型流。"""

import asyncio
import json
from hashlib import sha256
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.database.models import (
    ChatMessages,
    Repositories,
    RepositoryReadmes,
)
from github_weekly.main import create_app
from github_weekly.modules.settings.providers import HTTPProvider, ProviderError
from github_weekly.modules.task import queue
from github_weekly.shared.time import new_id, utc_ms

README = "Start the editor with editor --preview."
HASH = sha256(README.encode()).hexdigest()
QUESTION = "如何启动预览？"


@pytest.fixture
async def chat(tmp_path):
    db, _, _ = await initialize_database(tmp_path / "database" / "github_weekly.sqlite3")
    rid, now = str(new_id()), utc_ms()
    try:
        async with db.transaction() as session:
            session.add(
                Repositories(
                    id=rid,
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
                    repository_id=rid,
                    content=README,
                    content_version=1,
                    content_hash=HASH,
                    fetch_status="succeeded",
                    fetched_at=now,
                    source_url="https://github.com/org/editor/blob/main/README.md",
                )
            )
    finally:
        await db.close()

    app = create_app(Settings(data_dir=tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        model = {
            "name": "测试模型",
            "provider": "ollama",
            "base_url": "http://127.0.0.1:1",
            "model_name": "test",
        }
        assert client.post("/api/v1/settings/models", json=model).status_code == 201
        created = client.post(f"/api/v1/repositories/{rid}/sessions", json={})
        assert created.status_code == 201
        yield client, f"/api/v1/sessions/{created.json()['data']['id']}", app.state.database


def submit(client, path, body):
    response = client.post(path, json=body)
    assert response.status_code == 202, response.text
    return f"/api/v1/generations/{response.json()['data']['id']}"


def wait_for(client, path, status):
    deadline = monotonic() + 5
    while True:
        generation = client.get(path).json()["data"]
        if generation["status"] not in ("queued", "running") or monotonic() >= deadline:
            assert generation["status"] == status, generation
            return generation
        if status == generation["status"] == "running" and generation["partial_content"]:
            return generation
        sleep(0.03)


def test_readme_stream_idempotency_and_failed_regeneration(chat, monkeypatch):
    client, session, db = chat
    seen = []

    async def stream(self, messages):
        async with db.transaction() as conn:
            saved = await conn.scalar(
                select(ChatMessages.content).where(ChatMessages.role == "user")
            )
        seen.append((saved, any(README in msg["content"] for msg in messages)))
        yield "运行 "
        if len(seen) > 1:
            raise ProviderError("UPSTREAM_UNAVAILABLE", "模型断流")
        yield "editor --preview"

    monkeypatch.setattr(HTTPProvider, "stream", stream)
    messages = f"{session}/messages"
    body = {"content": QUESTION, "idempotency_key": str(new_id())}
    path = submit(client, messages, body)
    assert submit(client, messages, body) == path
    done = wait_for(client, path, "succeeded")
    assert seen == [(QUESTION, True)]
    assert done["partial_content"] == "运行 editor --preview"
    [source] = [s for s in done["sources"] if s["source_type"] == "readme"]
    assert source["included"] and not source["truncated"] and source["content_hash"] == HASH

    events = client.get(f"{path}/events").text.splitlines()
    assert events.count("event: terminal") == 1
    data = [json.loads(line[5:]) for line in events if line.startswith("data:")]
    assert data[-1]["generation"] == done

    user, answer = client.get(messages).json()["data"]["items"]
    assert user["content"] == QUESTION and answer["content"] == done["partial_content"]
    assert source in answer["sources"]
    retry = f"{messages}/{answer['id']}/regenerate"
    failed = submit(client, retry, {"idempotency_key": str(new_id())})
    assert wait_for(client, failed, "failed")["partial_content"] == "运行 "
    _, preserved = client.get(messages).json()["data"]["items"]
    for key in ("id", "status", "content", "model_name", "sources", "active_generation_id"):
        assert preserved[key] == answer[key]


def test_stop_stream_and_delete_session(chat, monkeypatch):
    client, session, _ = chat

    async def stream(self, messages):
        for _ in range(100):
            yield "片段"
            await asyncio.sleep(0.05)

    monkeypatch.setattr(HTTPProvider, "stream", stream)
    body = {"content": QUESTION, "idempotency_key": str(new_id())}
    path = submit(client, f"{session}/messages", body)
    partial = wait_for(client, path, "running")["partial_content"]
    assert partial
    assert client.post(f"{path}/stop").status_code == 200
    assert wait_for(client, path, "stopped")["partial_content"].startswith(partial)
    assert client.delete(session).status_code == 200
    assert client.get(session).status_code == 404


def test_stopped_answer_survives_retry_and_delete_during_generation(chat, monkeypatch):
    client, session, _ = chat

    async def stream(self, messages):
        yield "回答未完"
        await asyncio.sleep(10)

    monkeypatch.setattr(HTTPProvider, "stream", stream)
    messages = f"{session}/messages"
    path = submit(client, messages, {"content": QUESTION, "idempotency_key": str(new_id())})
    wait_for(client, path, "running")
    client.post(f"{path}/stop")
    saved = client.get(messages).json()["data"]["items"]
    retry = f"{messages}/{saved[-1]['id']}/regenerate"
    path = submit(client, retry, {"idempotency_key": str(new_id())})
    wait_for(client, path, "running")
    assert client.get(messages).json()["data"]["items"] == saved
    assert client.delete(session).status_code == 200
    assert client.get(path).status_code == 404


def test_invalid_questions_are_not_saved_or_sent(chat, monkeypatch):
    client, session, _ = chat
    calls = []

    async def stream(self, messages):
        calls.append(messages)
        yield " "

    monkeypatch.setattr(HTTPProvider, "stream", stream)
    messages = f"{session}/messages"
    for question in ("  ", "过长" * 5000):
        body = {"content": question, "idempotency_key": str(new_id())}
        assert client.post(messages, json=body).status_code == 422
    assert not client.get(messages).json()["data"]["items"]
    assert not calls
    path = submit(client, messages, {"content": QUESTION, "idempotency_key": str(new_id())})
    assert wait_for(client, path, "failed")["error_code"] == "INCOMPLETE_RESPONSE"


def test_save_failure_rolls_back_question_or_preserves_previous_answer(chat, monkeypatch):
    client, session, _ = chat
    messages = f"{session}/messages"
    body = {"content": QUESTION, "idempotency_key": str(new_id())}
    calls = []

    async def stream(self, messages):
        calls.append(messages)
        yield f"回答 {len(calls)}"

    def fail_write(*args, **kwargs):
        raise RuntimeError("模拟写入失败")

    monkeypatch.setattr(HTTPProvider, "stream", stream)
    with monkeypatch.context() as patch:
        patch.setattr(queue, "event", fail_write)
        assert client.post(messages, json=body).status_code == 500
    assert not calls and not client.get(messages).json()["data"]["items"]
    wait_for(client, submit(client, messages, body), "succeeded")
    saved = client.get(messages).json()["data"]["items"]
    finish = queue.finish

    def fail_success(db, task, now, status, *args):
        if status == "succeeded":
            fail_write()
        finish(db, task, now, status, *args)

    monkeypatch.setattr(queue, "finish", fail_success)
    retry = f"{messages}/{saved[-1]['id']}/regenerate"
    path = submit(client, retry, {"idempotency_key": str(new_id())})
    assert wait_for(client, path, "failed")["error_code"] == "SAVE_FAILED"
    assert client.get(messages).json()["data"]["items"] == saved
