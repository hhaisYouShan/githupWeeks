"""用临时 SQLite、内存凭证和模拟 GitHub 验证设置 API，不启动采集或访问系统钥匙串。"""

import json
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, MockTransport, Response
from sqlalchemy import text

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.initialize import initialize_database
from github_weekly.main import create_app
from github_weekly.modules.scheduler import policy

GITHUB = "/api/v1/settings/github"
PROBE = GITHUB + "/test"
RULES = "/api/v1/settings/collection"
OVERVIEW = "/api/v1/collection/overview"
MONDAY = date(2026, 12, 21)
START = policy.scheduled_at(MONDAY)
SAVED = "test-saved-secret"
DRAFT = "test-draft-secret"
REPLACE = {"revision": 0, "token_action": "replace", "token": SAVED}


@pytest.fixture
def upstream(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """服务端仅可通过模拟传输访问 GitHub，测试客户端使用单独导入的 ASGI 客户端。"""
    data = {"resources": {"core": {"remaining": 47, "reset": 1_800_000_000}}}
    handler = Mock(return_value=Response(200, json=data))
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: AsyncClient(transport=MockTransport(handler), **kw)
    )
    return handler


@pytest.fixture
def vault() -> dict[UUID, str]:
    return {}


@pytest.fixture
async def app(tmp_path: Path, vault: dict[UUID, str]) -> AsyncIterator[FastAPI]:
    db, epoch, _ = await initialize_database(tmp_path / "settings.sqlite3", clock=lambda: START)
    try:
        app = create_app(Settings(data_dir=tmp_path))
        app.state.runtime.data_epoch = epoch
        app.state.runtime.ready = True
        app.state.database = db
        app.state.clock = lambda: START
        app.state.secrets = Mock(
            get=Mock(side_effect=vault.get),
            set=Mock(side_effect=vault.__setitem__),
            clear=Mock(side_effect=lambda key: vault.pop(key, None)),
        )
        yield app
    finally:
        await db.close()


@pytest.fixture
async def client(app: FastAPI, upstream: Mock) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as api:
        yield api


async def test_token_lifecycle(
    app: FastAPI, client: AsyncClient, vault: dict[UUID, str], upstream: Mock
) -> None:
    """保存仅持久化凭证引用，保留不改版本，过期写入不影响有效密钥。"""
    initial = {"revision": 0, "token_configured": False, "token_mask": None}
    assert (await client.get(GITHUB)).json()["data"] == initial
    saved = await client.put(GITHUB, json=REPLACE)
    masked = {"revision": 1, "token_configured": True, "token_mask": "********"}
    assert saved.status_code == 200
    assert saved.json()["data"] == masked
    assert SAVED not in saved.text
    db: Database = app.state.database
    async with db.transaction() as session:
        raw = await session.scalar(
            text("SELECT value_json FROM app_settings WHERE key='github_settings'")
        )
    assert isinstance(raw, str) and SAVED not in raw
    assert vault == {UUID(json.loads(raw)["secret_ref"]): SAVED}
    kept = await client.put(GITHUB, json={"revision": 1, "token_action": "keep"})
    assert kept.json()["data"] == masked
    stale = await client.put(GITHUB, json={**REPLACE, "token": DRAFT})
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "REVISION_CONFLICT"
    assert list(vault.values()) == [SAVED]
    updated = await client.put(GITHUB, json={**REPLACE, "revision": 1, "token": DRAFT})
    assert updated.json()["data"] == {**masked, "revision": 2}
    assert list(vault.values()) == [DRAFT]
    cleared = await client.put(GITHUB, json={"revision": 2, "token_action": "clear"})
    assert cleared.json()["data"] == {**initial, "revision": 3}
    assert (await client.get(GITHUB)).json() == cleared.json()
    assert not vault
    missing = await client.post(PROBE, json={"draft_id": str(uuid4()), "use_saved_token": True})
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "CREDENTIAL_REQUIRED"
    upstream.assert_not_called()


@pytest.mark.parametrize("operation", ["get", "set", "clear", "clear_then_fail"])
async def test_credential_failure_preserves_old_config(
    app: FastAPI, client: AsyncClient, vault: dict[UUID, str], operation: str
) -> None:
    """密钥读、写或清除失败均不得泄漏异常内容或推进版本。"""
    saved = await client.put(GITHUB, json=REPLACE)
    original = vault.copy()

    def clear_then_fail(reference: UUID) -> None:
        # 模拟钥匙串已删除密钥，但返回操作结果时发生异常，需要恢复旧密钥。
        vault.pop(reference)
        raise RuntimeError(DRAFT)

    failing = getattr(app.state.secrets, "clear" if operation == "clear_then_fail" else operation)
    previous = failing.side_effect
    failing.side_effect = clear_then_fail if operation == "clear_then_fail" else RuntimeError(DRAFT)
    if operation == "get":
        failed = await client.get(GITHUB)
    elif operation == "set":
        failed = await client.put(GITHUB, json={**REPLACE, "token": DRAFT, "revision": 1})
    else:
        failed = await client.put(GITHUB, json={"revision": 1, "token_action": "clear"})
    failing.side_effect = previous
    assert failed.status_code == 500
    assert failed.json()["error"]["code"] == "STORAGE_FAILURE"
    assert DRAFT not in failed.text
    assert vault == original
    assert (await client.get(GITHUB)).json() == saved.json()


@pytest.mark.parametrize("action", ["replace", "clear"])
async def test_sqlite_rollback_preserves_secret(
    app: FastAPI, client: AsyncClient, vault: dict[UUID, str], action: str
) -> None:
    """强制 SQLite 拒绝切换凭证引用，验证旧凭证可用且没有孤立的新凭证。"""
    saved = await client.put(GITHUB, json=REPLACE)
    original = vault.copy()
    db: Database = app.state.database
    async with db.transaction(immediate=True) as session:
        await session.execute(
            text(
                "CREATE TRIGGER reject_setting BEFORE UPDATE ON app_settings "
                "WHEN OLD.key='github_settings' BEGIN SELECT RAISE(ABORT, 'write failed'); END"
            )
        )
    body = {"revision": 1, "token_action": action}
    if action == "replace":
        body["token"] = DRAFT
    assert (await client.put(GITHUB, json=body)).status_code == 500
    assert original and vault == original
    assert (await client.get(GITHUB)).json() == saved.json()


async def test_invalid_credentials_never_reach_storage_or_github(
    client: AsyncClient, vault: dict[UUID, str], upstream: Mock
) -> None:
    """拒绝空替换值、非法字符及矛盾的草稿来源。"""
    for invalid_fields in (
        {"token_action": "keep"},
        {"token_action": "clear"},
        {"token": " "},
        {"token": "a b"},
        {"revision": False},
    ):
        response = await client.put(GITHUB, json={**REPLACE, **invalid_fields})
        assert response.status_code == 422
        assert SAVED not in response.text
    invalid = await client.post(
        PROBE, json={"draft_id": str(uuid4()), "token": DRAFT, "use_saved_token": True}
    )
    assert invalid.status_code == 422
    assert DRAFT not in invalid.text
    invalid_flag = await client.post(
        PROBE, json={"draft_id": str(uuid4()), "use_saved_token": "true"}
    )
    assert invalid_flag.status_code == 422
    assert not vault
    upstream.assert_not_called()


async def test_probe_keeps_credentials_and_collection_state(
    client: AsyncClient, vault: dict[UUID, str], upstream: Mock
) -> None:
    """草稿、匿名和已保存凭证彼此隔离，测试不保存配置、不改变采集计划。"""
    saved = await client.put(GITHUB, json=REPLACE)
    overview = (await client.get(OVERVIEW)).json()
    for options, auth in [
        ({"token": DRAFT}, f"Bearer {DRAFT}"),
        ({"use_saved_token": False}, None),
        ({"use_saved_token": True}, f"Bearer {SAVED}"),
    ]:
        draft = str(uuid4())
        response = await client.post(PROBE, json={"draft_id": draft, **options})
        assert response.status_code == 200
        assert DRAFT not in response.text and SAVED not in response.text
        data = response.json()["data"]
        assert data["success"] and data["draft_id"] == draft
        assert data["rate_limit_remaining"] == 47
        assert data["rate_limit_reset_at"] == 1_800_000_000_000
        request = upstream.call_args.args[0]
        assert str(request.url) == "https://api.github.com/rate_limit"
        assert request.headers.get("Authorization") == auth
    assert upstream.call_count == 3
    assert list(vault.values()) == [SAVED]
    assert (await client.get(GITHUB)).json() == saved.json()
    assert (await client.get(OVERVIEW)).json() == overview


@pytest.mark.parametrize(
    "status,remaining,code",
    [
        (401, 40, "UPSTREAM_FORBIDDEN"),
        (403, 40, "UPSTREAM_FORBIDDEN"),
        (403, 0, "RATE_LIMITED"),
        (429, 0, "RATE_LIMITED"),
        (502, 40, "UPSTREAM_HTTP_ERROR"),
        (200, 40, "UPSTREAM_HTTP_ERROR"),
    ],
)
async def test_probe_http_failures(
    client: AsyncClient, upstream: Mock, status: int, remaining: int, code: str
) -> None:
    """区分授权失败、限流和无效响应，不将上游正文返回给页面。"""
    upstream.return_value = Response(
        status,
        text=DRAFT,
        headers={"X-RateLimit-Remaining": str(remaining), "X-RateLimit-Reset": "1800000000"},
    )
    draft = str(uuid4())
    response = await client.post(PROBE, json={"draft_id": draft, "token": DRAFT})
    assert response.status_code == 200 and DRAFT not in response.text
    data = response.json()["data"]
    assert not data["success"] and data["draft_id"] == draft
    assert data["error_code"] == code
    assert data["rate_limit_remaining"] == remaining
    assert data["rate_limit_reset_at"] == 1_800_000_000_000


@pytest.mark.parametrize(
    "error,code",
    [
        (httpx.ReadTimeout(DRAFT), "UPSTREAM_TIMEOUT"),
        (httpx.ConnectError(DRAFT), "UPSTREAM_UNAVAILABLE"),
    ],
)
async def test_probe_network_failures(
    client: AsyncClient, upstream: Mock, error: httpx.RequestError, code: str
) -> None:
    """网络异常不回显敏感错误文本。"""
    upstream.side_effect = error
    response = await client.post(PROBE, json={"draft_id": str(uuid4())})
    assert response.status_code == 200 and DRAFT not in response.text
    assert response.json()["data"]["error_code"] == code


@pytest.mark.parametrize("days,effective", [(5, "Saturday"), (6, "Sunday")])
async def test_rules_follow_scheduler_and_are_read_only(
    client: AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch, days: int, effective: str
) -> None:
    """正式与临时截止均取实际调度策略，周一 09:00 整即开始展示下周计划。"""
    monkeypatch.setattr(policy, "COLLECTION_DEADLINE_DAYS", days)
    for now, expected in [(START - 1, START), (START, policy.scheduled_at(MONDAY + policy.WEEK))]:
        app.state.clock = lambda now=now: now
        response = await client.get(RULES)
        assert response.status_code == 200
        assert response.json()["data"] == {
            "timezone": "Asia/Shanghai",
            "scheduled_weekday": "Monday",
            "scheduled_time": "09:00",
            "deadline_weekday": "Saturday",
            "effective_deadline_weekday": effective,
            "deadline_time": "00:00",
            "retry_minutes": [5, 15, 30],
            "next_scheduled_at": expected,
        }
        assert (await client.get(OVERVIEW)).json()["data"]["next_scheduled_at"] == expected
    assert (await client.put(RULES, json={})).status_code == 405
