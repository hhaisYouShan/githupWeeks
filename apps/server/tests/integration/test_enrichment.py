"""用临时库和真实后台任务验证资料与 README，仅替换 GitHub 请求。"""

import asyncio
import json
from threading import Event
from time import monotonic, sleep
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.infrastructure.database.models import Repositories, RepositoryMetadata, Tasks
from github_weekly.infrastructure.github import repository
from github_weekly.main import create_app
from github_weekly.shared.time import new_id, utc_ms

RID, AUTO = str(new_id()), str(new_id())
README = f"/api/v1/repositories/{RID}/readme"
URL = "https://github.com/org/repo"


@pytest.fixture
async def db(tmp_path):
    database, _, _ = await initialize_database(tmp_path / "database" / "github_weekly.sqlite3")
    try:
        yield database
    finally:
        await database.close()


async def worker(db, tmp_path, kind="readme_refresh", *, old_topics=False):
    now = utc_ms()
    async with db.transaction() as session:
        session.add(
            Repositories(
                id=RID,
                current_full_name="org/repo",
                current_owner="org",
                current_name="repo",
                current_url=URL,
                identity_status="provisional",
                availability_status="unknown",
                created_at=now,
                updated_at=now,
            )
        )
        await session.flush()
        session.add(
            Tasks(
                id=AUTO,
                task_type=kind,
                repository_id=RID,
                trigger_type="post_collection",
                status="queued",
                idempotency_key=AUTO,
                payload_json="{}",
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        if old_topics:
            session.add(
                RepositoryMetadata(
                    id=RID,
                    repository_id=RID,
                    field_name="topics",
                    fetch_status="succeeded",
                    value_json='["old"]',
                    value_observed_at=1,
                )
            )
    return TestClient(create_app(Settings(data_dir=tmp_path)), base_url="http://localhost")


def wait_task(client, task_id, status="succeeded"):
    until = monotonic() + 5
    while True:
        task = client.get(f"/api/v1/tasks/{task_id}").json()["data"]["task"]
        if task["status"] not in ("queued", "running") or monotonic() >= until:
            assert task["status"] == status, task
            return task
        sleep(0.05)


def refresh(client):
    response = client.post(README + "/refresh", json={"idempotency_key": str(new_id())})
    assert response.status_code == 202, response.text
    return response.json()["data"]["task_id"]


def file(content):
    return repository.ReadmeFile(content, "README.md", "main", URL + "/blob/main/README.md")


async def test_readme_versions_and_cache(db, tmp_path, monkeypatch):
    failed = repository.GitHubFetchError("failed", "UPSTREAM_TIMEOUT")
    missing = repository.GitHubFetchError("not_found", "README_NOT_FOUND")
    fetch = AsyncMock(side_effect=[file("one"), file("one"), file("two"), failed, missing])
    monkeypatch.setattr(repository, "fetch_readme", fetch)
    with await worker(db, tmp_path) as client:
        wait_task(client, AUTO)
        original = client.get(README).json()["data"]
        assert original["content_version"] == 1
        wait_task(client, refresh(client))
        same = client.get(README).json()["data"]
        assert same["content_version"] == 1 and same["fetched_at"] == original["fetched_at"]
        wait_task(client, refresh(client))
        updated = client.get(README).json()["data"]
        assert updated["content_version"] == 2 and updated["markdown"] == "two"
        wait_task(client, refresh(client), "failed")
        cached = client.get(README).json()["data"]
        assert cached["fetch_status"] == "failed" and cached["usable_for_chat"]
        for key in ("markdown", "content_version", "fetched_at"):
            assert cached[key] == updated[key]
        wait_task(client, refresh(client), "failed")
        history = client.get(README).json()["data"]
        assert history["markdown"] == "two" and not history["usable_for_chat"]


async def test_manual_refresh_overrides_inflight_auto(db, tmp_path, monkeypatch):
    started, release = Event(), Event()

    async def fetch(*args, **kwargs):
        if started.is_set():
            return file("manual")
        started.set()
        await asyncio.to_thread(release.wait, 10)
        return file("late")

    monkeypatch.setattr(repository, "fetch_readme", fetch)
    with await worker(db, tmp_path) as client:
        assert started.wait(5)
        try:
            wait_task(client, refresh(client))
        finally:
            release.set()
        wait_task(client, AUTO, "cancelled")
        saved = client.get(README).json()["data"]
        assert saved["markdown"] == "manual" and saved["content_version"] == 1


@pytest.fixture
def metadata():
    return {
        "id": 123,
        "full_name": "org/repo",
        "html_url": URL,
        "description": "project",
        "owner": {"avatar_url": "https://avatars.githubusercontent.com/u/1"},
        "language": "Python",
        "license": {"spdx_id": "MIT"},
        "default_branch": "main",
        "homepage": None,
        "stargazers_count": 12,
        "forks_count": 1,
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-02T00:00:00Z",
        "topics": ["new"],
    }


async def test_partial_metadata_retry(db, tmp_path, monkeypatch, metadata):
    partial = {k: v for k, v in metadata.items() if k != "topics"}
    fetch = AsyncMock(side_effect=[partial, partial, metadata])
    monkeypatch.setattr(repository, "fetch_metadata", fetch)
    with await worker(db, tmp_path, "metadata_refresh", old_topics=True) as client:
        assert wait_task(client, AUTO, "failed")["error_code"] == "METADATA_PARTIAL"
        overview = "/api/v1/collection/overview"
        assert client.get(overview).json()["data"]["metadata"]["partial"] == 1
        async with db.transaction() as session:
            topics = await session.get(RepositoryMetadata, RID)
            assert topics.fetch_status == "failed" and topics.value_observed_at == 1
            assert json.loads(topics.value_json) == ["old"]
            license_value = await session.scalar(
                select(RepositoryMetadata.value_json).where(
                    RepositoryMetadata.field_name == "license"
                )
            )
            assert json.loads(license_value) == "MIT"
            assert (await session.get(Repositories, RID)).github_repository_id == 123
        body = {"idempotency_key": str(new_id())}
        result = client.post("/api/v1/collection/metadata/retry", json=body)
        [retry] = result.json()["data"]["task_ids"]
        assert wait_task(client, retry, "failed")["parent_task_id"] == AUTO
        assert client.post("/api/v1/collection/metadata/retry", json=body).json() == result.json()
        assert not wait_task(client, AUTO, "failed")["retry"]["allowed"]
        single = client.post(
            f"/api/v1/tasks/{retry}/retry", json={"idempotency_key": str(new_id())}
        )
        assert wait_task(client, single.json()["data"]["task_id"])["parent_task_id"] == retry
        assert client.get(overview).json()["data"]["metadata"]["partial"] == 0
        async with db.transaction() as session:
            assert json.loads((await session.get(RepositoryMetadata, RID)).value_json) == ["new"]


async def test_repeat_appearance_refreshes_existing_project(db, tmp_path, monkeypatch, metadata):
    known, readme = str(new_id()), str(new_id())
    app = await worker(db, tmp_path, "metadata_refresh")
    async with db.transaction() as session:
        session.add(
            Repositories(
                id=known,
                github_repository_id=123,
                identity_status="confirmed",
                current_full_name="org/repo",
                current_owner="org",
                current_name="repo",
                current_url=URL,
                availability_status="available",
                created_at=1,
                updated_at=1,
            )
        )
        session.add(
            Tasks(
                id=readme,
                task_type="readme_refresh",
                repository_id=RID,
                trigger_type="post_collection",
                status="queued",
                idempotency_key=readme,
                available_at=utc_ms(),
                created_at=utc_ms(),
                updated_at=utc_ms(),
                payload_json="{}",
            )
        )
    monkeypatch.setattr(repository, "fetch_metadata", AsyncMock(return_value=metadata))
    monkeypatch.setattr(repository, "fetch_readme", AsyncMock(return_value=file("new README")))
    with app as client:
        assert wait_task(client, AUTO)["repository_id"] == known
        assert wait_task(client, readme)["repository_id"] == known
        assert client.get(README).json()["data"]["markdown"] == "new README"
