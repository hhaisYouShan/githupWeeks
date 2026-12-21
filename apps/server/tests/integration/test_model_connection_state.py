"""AI 模型草稿连接测试与正式保存状态。"""

from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

from fastapi.testclient import TestClient

from github_weekly.bootstrap.config import Settings
from github_weekly.main import create_app
from github_weekly.modules.settings.providers import HTTPProvider


MODELS = "/api/v1/settings/models"


def _draft():
    return {
        "name": "本地测试模型",
        "provider": "ollama",
        "base_url": "http://127.0.0.1:11434",
        "model_name": "qwen2.5",
        "enabled": True,
        "parameters": {},
        "key_action": "keep",
    }


def _test_connection(client, draft, model_id=None):
    draft_id = str(uuid4())

    payload = {
        "draft": draft,
        "draft_id": draft_id,
    }

    if model_id is not None:
        payload["model_id"] = model_id

    response = client.post(
        f"{MODELS}/test",
        json=payload,
    )

    assert response.status_code == 200, response.text

    result = response.json()["data"]

    assert result["draft_id"] == draft_id
    assert result["success"] is True

    return draft_id


def _create(client, draft):
    response = client.post(
        MODELS,
        json=draft,
    )

    assert response.status_code == 201, response.text

    return response.json()["data"]


def test_create_without_test_is_untested(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        row = _create(client, _draft())

        assert row["connection_status"] == "untested"
        assert row["tested_at"] is None


def test_tested_model_persists_success(
    tmp_path: Path,
    monkeypatch,
):
    probe = AsyncMock(return_value=None)

    monkeypatch.setattr(
        HTTPProvider,
        "test_connection",
        probe,
    )

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        draft = _draft()
        draft_id = _test_connection(client, draft)

        row = _create(
            client,
            {
                **draft,
                "tested_draft_id": draft_id,
            },
        )

        assert row["connection_status"] == "succeeded"
        assert row["tested_at"] is not None

        saved_id = row["id"]

        models = client.get(MODELS)

        assert models.status_code == 200

        persisted = next(
            item
            for item in models.json()["data"]
            if item["id"] == saved_id
        )

        assert persisted["connection_status"] == "succeeded"

        probe.assert_awaited_once()


def test_changed_draft_invalidates_previous_test(
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.setattr(
        HTTPProvider,
        "test_connection",
        AsyncMock(return_value=None),
    )

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        draft = _draft()

        draft_id = _test_connection(client, draft)

        row = _create(
            client,
            {
                **draft,
                "model_name": "different-model",
                "tested_draft_id": draft_id,
            },
        )

        assert row["connection_status"] == "untested"
        assert row["tested_at"] is None


def test_forged_test_id_is_not_accepted(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        row = _create(
            client,
            {
                **_draft(),
                "tested_draft_id": str(uuid4()),
            },
        )

        assert row["connection_status"] == "untested"


def test_update_after_successful_test(
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.setattr(
        HTTPProvider,
        "test_connection",
        AsyncMock(return_value=None),
    )

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        draft = _draft()
        row = _create(client, draft)

        updated = {
            **draft,
            "model_name": "qwen2.5:7b",
        }

        draft_id = _test_connection(
            client,
            updated,
            row["id"],
        )

        response = client.put(
            f"{MODELS}/{row['id']}",
            json={
                "revision": row["revision"],
                "draft": {
                    **updated,
                    "tested_draft_id": draft_id,
                },
            },
        )

        assert response.status_code == 200, response.text

        saved = response.json()["data"]

        assert saved["connection_status"] == "succeeded"
        assert saved["tested_at"] is not None


def test_update_without_new_test_resets_status(
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.setattr(
        HTTPProvider,
        "test_connection",
        AsyncMock(return_value=None),
    )

    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        draft = _draft()
        draft_id = _test_connection(client, draft)

        row = _create(
            client,
            {
                **draft,
                "tested_draft_id": draft_id,
            },
        )

        assert row["connection_status"] == "succeeded"

        response = client.put(
            f"{MODELS}/{row['id']}",
            json={
                "revision": row["revision"],
                "draft": {
                    **draft,
                    "model_name": "another-model",
                },
            },
        )

        assert response.status_code == 200, response.text

        saved = response.json()["data"]

        assert saved["connection_status"] == "untested"
        assert saved["tested_at"] is None


def test_first_enabled_model_becomes_default(tmp_path: Path):
    app = create_app(Settings(data_dir=tmp_path))

    with TestClient(
        app,
        base_url="http://localhost",
    ) as client:
        row = _create(client, _draft())

        response = client.get(
            f"{MODELS}/selection",
        )

        assert response.status_code == 200, response.text

        selection = response.json()["data"]

        assert selection["default_chat_model_id"] == row["id"]


def test_saved_connection_status_survives_restart(
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.setattr(
        HTTPProvider,
        "test_connection",
        AsyncMock(return_value=None),
    )

    settings = Settings(data_dir=tmp_path)

    with TestClient(
        create_app(settings),
        base_url="http://localhost",
    ) as client:
        draft = _draft()
        draft_id = _test_connection(client, draft)

        row = _create(
            client,
            {
                **draft,
                "tested_draft_id": draft_id,
            },
        )

        model_id = row["id"]
        tested_at = row["tested_at"]

        assert row["connection_status"] == "succeeded"

    with TestClient(
        create_app(settings),
        base_url="http://localhost",
    ) as client:
        response = client.get(
            f"{MODELS}/{model_id}",
        )

        assert response.status_code == 200, response.text

        restored = response.json()["data"]

        assert restored["connection_status"] == "succeeded"
        assert restored["tested_at"] == tested_at
