"""基础设施测试，不依赖外部模型或 GitHub。"""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.security.instance import InstanceLock
from github_weekly.main import create_app
from github_weekly.shared.time import week_start


def test_lifespan_and_maintenance(tmp_path: Path) -> None:
    app = create_app(Settings(data_dir=tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        assert (tmp_path / "runtime" / "instance.lock").exists()
        response = client.get("/api/v1/system/status")
        assert response.status_code == 200
        assert response.json()["data"]["ready"] is True
        assert response.json()["data"]["maintenance_mode"] is False
        assert response.json()["data"]["data_epoch"] is not None
        assert client.get("/api/v1/weekly").status_code == 200
        assert response.headers["X-Request-ID"]
        app.state.runtime.enter_maintenance("test")
        assert client.get("/api/v1/weekly").status_code == 503
        status = client.get("/api/v1/system/status").json()["data"]
        assert status["maintenance_mode"] is True
        assert status["ready"] is False
        app.state.runtime.leave_maintenance()
        status = client.get("/api/v1/system/status").json()["data"]
        assert status["maintenance_mode"] is False
        assert status["ready"] is False
        assert client.get("/api/v1/weekly").status_code == 503
    assert app.state.runtime.ready is False


def test_lifespan_initialization_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fail_initialize(path: Path) -> None:
        raise RuntimeError("test database initialization failure")

    monkeypatch.setattr("github_weekly.main.initialize_database", fail_initialize)
    app = create_app(Settings(data_dir=tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        response = client.get("/api/v1/system/status")
        assert response.status_code == 200
        status = response.json()["data"]
        assert status["ready"] is False
        assert status["maintenance_mode"] is True
        assert status["maintenance_reason"] == "DATABASE_RECOVERY_REQUIRED"
        assert status["data_epoch"] is None
        assert client.get("/api/v1/weekly").status_code == 503
        assert app.state.database is None


def test_instance_lock(tmp_path: Path) -> None:
    first = InstanceLock(tmp_path / "instance.lock")
    second = InstanceLock(tmp_path / "instance.lock")
    first.acquire()
    try:
        with pytest.raises(OSError):
            second.acquire()
    finally:
        first.close()
    second.acquire()
    second.close()


def test_week_boundary() -> None:
    assert week_start(datetime(2026, 12, 20, 16, tzinfo=UTC)) == date(2026, 12, 21)
