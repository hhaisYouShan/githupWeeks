import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from uuid import uuid4
from zipfile import ZipFile

import keyring
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from github_weekly.api.backup import _build_export
from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.security.encrypted_store import EncryptedStore, VaultError
from github_weekly.infrastructure.security.secrets import SecretStore
from github_weekly.main import create_app


@pytest.fixture
def key(tmp_path):
    path = tmp_path / "key"
    path.write_bytes(os.urandom(32))
    return path


def test_keyring(tmp_path, monkeypatch):
    backend = Mock()
    for name in ("get_password", "set_password", "delete_password"):
        monkeypatch.setattr(keyring, name, getattr(backend, name))
    backend.get_password.return_value = "fake"
    ref = uuid4()
    store = SecretStore(tmp_path)
    store.set(ref, "fake")
    assert store.get(ref) == "fake"
    store.clear(ref)
    backend.set_password.assert_called_once_with(store.service, str(ref), "fake")
    backend.delete_password.assert_called_once_with(store.service, str(ref))


def test_restart_and_crud(tmp_path, key):
    def reopen():
        return SecretStore(tmp_path, vault=EncryptedStore(tmp_path / "vault", key))

    ref = uuid4()
    reopen().set(ref, "fake")
    assert reopen().get(ref) == "fake"
    reopen().set(ref, "changed")
    assert reopen().get(ref) == "changed"
    reopen().clear(ref)
    assert reopen().get(ref) is None


@pytest.mark.parametrize("failure", ["missing", "wrong", "short", "damaged"])
def test_fail_closed(failure, tmp_path, key):
    directory = tmp_path / "vault"
    vault = EncryptedStore(directory, key)
    vault.update(uuid4(), "test-only-value")
    if failure == "missing":
        key.unlink()
    elif failure == "wrong":
        key.write_bytes(os.urandom(32))
    elif failure == "short":
        key.write_bytes(b"bad")
    else:
        vault.path.write_bytes(vault.path.read_bytes()[:-1])
    before = vault.path.read_bytes()
    with pytest.raises(VaultError) as error:
        EncryptedStore(directory, key)
    assert "test-only-value" not in str(error.value)
    assert vault.path.read_bytes() == before


def test_concurrent_updates(tmp_path, key):
    directory = tmp_path / "vault"
    refs = [uuid4() for _ in range(24)]

    def put(ref):
        vault = EncryptedStore(directory, key)
        vault.update(ref, str(ref))
        assert vault.get(ref) == str(ref)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(put, refs))
    vault = EncryptedStore(directory, key)
    assert all(vault.get(ref) == str(ref) for ref in refs)


def test_write_failure(tmp_path, key, monkeypatch):
    vault = EncryptedStore(tmp_path / "vault", key)
    ref = uuid4()
    vault.update(ref, "before")
    monkeypatch.setattr(os, "replace", Mock(side_effect=OSError))
    with pytest.raises(OSError):
        vault.update(ref, "after")
    assert vault.get(ref) == "before"


@pytest.mark.parametrize("hosts", [["*"], ["*.example"], [], ["ok", "*"]])
def test_invalid_hosts(hosts):
    with pytest.raises(ValidationError):
        Settings(trusted_hosts=hosts)


def test_production(tmp_path, key, monkeypatch):
    root = tmp_path / "data"
    directory = tmp_path / "credentials"
    for name, value in {
        "ENVIRONMENT": "production",
        "DATA_DIR": root,
        "MASTER_KEY_FILE": key,
        "SECRET_BACKEND": "encrypted_file",
        "CREDENTIALS_DIR": directory,
        "TRUSTED_HOSTS": '["weekly.local"]',
    }.items():
        monkeypatch.setenv("GHW_" + name, str(value))
    from github_weekly.infrastructure.database.initialize import migrate_new

    migrate_new(root / "database/github_weekly.sqlite3")
    app = create_app(Settings())
    ref = uuid4()
    with TestClient(app, base_url="http://weekly.local:8088") as client:
        health = "/api/system/health"
        status = "/api/v1/system/status"
        assert client.get(health).json()["status"] == "alive"
        assert (
            client.get(
                health, headers={"host": "unknown", "x-forwarded-host": "weekly.local"}
            ).status_code
            == 400
        )
        assert client.get(status).json()["data"]["ready"]
        app.state.secrets.set(ref, "dummy-private-token")
        db = root / "database/github_weekly.sqlite3"
        assert db.is_file()
        output = tmp_path / "export"
        output.mkdir()
        with ZipFile(_build_export(db, output)) as archive:
            assert set(archive.namelist()) == {"database.sqlite3", "manifest.json"}
            for name in archive.namelist():
                assert b"dummy-private-token" not in archive.read(name)
                assert key.read_bytes() not in archive.read(name)
        app.state.runtime.enter_maintenance("DATABASE_RECOVERY_REQUIRED")
        state = client.get(status).json()["data"]
        assert state["maintenance_mode"] and not state["ready"]
        assert client.get(health).status_code == 200
    assert all(task.done() for task in app.state.workers)
    second = create_app(Settings())
    with TestClient(second, base_url="http://weekly.local"):
        assert second.state.secrets.get(ref) == "dummy-private-token"


def test_no_fallback(tmp_path):
    bad = tmp_path / "not-a-directory"
    bad.write_text("blocked")
    with (
        pytest.raises(OSError),
        TestClient(create_app(Settings(environment="production", data_dir=bad))),
    ):
        pass


def test_sigterm_shutdown(tmp_path):
    """Exercise Uvicorn's real signal handler without binding a network port."""
    import subprocess
    import sys

    script = """
import asyncio, os, signal
import uvicorn
from github_weekly.main import app
from github_weekly.infrastructure.database.initialize import migrate_new
migrate_new(app.state.data_root / "database/github_weekly.sqlite3")
from github_weekly.infrastructure.security.instance import InstanceLock

async def run():
    server = uvicorn.Server(uvicorn.Config(app, lifespan="on"))
    task = asyncio.create_task(server.serve(sockets=[]))
    while not server.started:
        if task.done():
            raise RuntimeError("startup failed")
        await asyncio.sleep(0.01)
    assert app.state.runtime.ready
    os.kill(os.getpid(), signal.SIGTERM)
    await task
    assert not app.state.runtime.ready and app.state.database is None
    assert all(worker.done() for worker in app.state.workers)
    lock = InstanceLock(app.state.data_root / "runtime/instance.lock")
    lock.acquire()
    lock.close()

# Uvicorn replays the signal after restoring the previous handler.
signal.signal(signal.SIGTERM, lambda *_: None)
asyncio.run(run())
"""
    subprocess.run(
        [sys.executable, "-c", script],
        env={
            **os.environ,
            "GHW_DATA_DIR": str(tmp_path),
            "GHW_ENVIRONMENT": "production",
            "GHW_SECRET_BACKEND": "keyring",
            "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring",
        },
        check=True,
        timeout=20,
    )


@pytest.mark.asyncio
async def test_production_never_migrates(tmp_path):
    from github_weekly.infrastructure.database.initialize import initialize_database, migrate_to
    from github_weekly.infrastructure.database.schema_upgrade import current_revision
    import asyncio

    path = tmp_path / "database/github_weekly.sqlite3"
    with pytest.raises(RuntimeError):
        await initialize_database(path, allow_migration=False)
    assert not path.exists()
    await asyncio.to_thread(migrate_to, path, "0004_readme_translations")
    with pytest.raises(RuntimeError):
        await initialize_database(path, allow_migration=False)
    assert current_revision(path) == "0004_readme_translations"
