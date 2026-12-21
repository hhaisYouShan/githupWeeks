import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from github_weekly.bootstrap import restore_service
from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.restore_transaction import (
    RestoreTransaction,
)
from github_weekly.main import create_app


@pytest.mark.asyncio
async def test_restore_rejects_unconfirmed_upload(
    tmp_path,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:

            response = await client.post(
                "/api/v1/backup/restore",
                files={
                    "file": (
                        "backup.zip",
                        b"invalid",
                        "application/zip",
                    )
                },
                data={"confirm": "false"},
            )

            assert response.status_code == 422
            assert app.state.runtime.ready
            assert not app.state.runtime.maintenance_reason


@pytest.mark.asyncio
async def test_restore_rejects_invalid_archive(
    tmp_path,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        epoch = app.state.runtime.data_epoch

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:

            response = await client.post(
                "/api/v1/backup/restore",
                files={
                    "file": (
                        "backup.zip",
                        b"invalid archive",
                        "application/zip",
                    )
                },
                data={"confirm": "true"},
            )

            assert response.status_code == 422
            assert app.state.runtime.ready
            assert app.state.runtime.data_epoch == epoch
            assert not app.state.runtime.maintenance_reason

            assert not list(
                (tmp_path / "database").glob(
                    "ghw-restore-upload-*"
                )
            )


@pytest.mark.asyncio
async def test_restore_exported_backup(
    tmp_path,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        old_epoch = app.state.runtime.data_epoch
        old_workers = list(app.state.workers)

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            timeout=30,
        ) as client:

            backup = await client.get(
                "/api/v1/backup/export"
            )

            assert backup.status_code == 200

            restored = await client.post(
                "/api/v1/backup/restore",
                files={
                    "file": (
                        "backup.zip",
                        backup.content,
                        "application/zip",
                    )
                },
                data={"confirm": "true"},
            )

            assert restored.status_code == 200, (
                restored.text
            )

            body = restored.json()

            assert body["data"]["status"] == "succeeded"
            assert body["data_epoch"] != str(old_epoch)

            assert app.state.runtime.ready
            assert app.state.runtime.maintenance_reason is None
            assert app.state.runtime.active_restore_id is None

            assert all(
                worker.done()
                for worker in old_workers
            )

            assert app.state.workers
            assert all(
                worker not in old_workers
                for worker in app.state.workers
            )

            info = await client.get(
                "/api/v1/system/database"
            )

            assert info.status_code == 200
            assert info.json()["data_epoch"] == body["data_epoch"]

            assert not (
                tmp_path
                / "recovery"
                / "restore-journal.json"
            ).exists()

            assert not list(
                (tmp_path / "database").glob(
                    "ghw-restore-upload-*"
                )
            )


@pytest.mark.asyncio
async def test_restore_lock_conflict(
    tmp_path,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        async with app.state.request_gate.restore_lock:
            async with AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://localhost",
            ) as client:

                response = await client.post(
                    "/api/v1/backup/restore",
                    files={
                        "file": (
                            "backup.zip",
                            b"invalid",
                            "application/zip",
                        )
                    },
                    data={"confirm": "true"},
                )

                assert response.status_code == 409
                assert app.state.runtime.ready


@pytest.mark.asyncio
async def test_restore_rebuild_failure_rolls_back(
    tmp_path,
    monkeypatch,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        old_epoch = app.state.runtime.data_epoch

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            timeout=30,
        ) as client:
            backup = await client.get(
                "/api/v1/backup/export"
            )
            assert backup.status_code == 200

            # 导出后修改原库，确保回滚恢复的是
            # 恢复前的原库，而不是上传的旧备份。
            async with app.state.database.transaction(
                immediate=True
            ) as session:
                await session.execute(
                    text("""
                        UPDATE app_settings
                        SET value_json = '"dark"'
                        WHERE key = 'theme'
                    """)
                )

            async def fail_rebuild(
                database,
                now,
            ):
                raise RuntimeError(
                    "simulated rebuild failure"
                )

            monkeypatch.setattr(
                restore_service,
                "rebuild_restored_state",
                fail_rebuild,
            )

            response = await client.post(
                "/api/v1/backup/restore",
                files={
                    "file": (
                        "backup.zip",
                        backup.content,
                        "application/zip",
                    )
                },
                data={"confirm": "true"},
            )

            assert response.status_code == 500
            assert response.json()["error"]["code"] == (
                "STORAGE_FAILURE"
            )

            assert app.state.runtime.ready
            assert app.state.runtime.data_epoch == old_epoch
            assert app.state.runtime.maintenance_reason is None
            assert app.state.runtime.active_restore_id is None

            async with app.state.database.transaction() as session:
                theme = await session.scalar(
                    text("""
                        SELECT value_json
                        FROM app_settings
                        WHERE key = 'theme'
                    """)
                )

            assert theme == '"dark"'

            info = await client.get(
                "/api/v1/system/database"
            )
            assert info.status_code == 200

            assert not (
                tmp_path
                / "recovery"
                / "restore-journal.json"
            ).exists()


@pytest.mark.asyncio
async def test_restore_rollback_failure_stays_in_maintenance(
    tmp_path,
    monkeypatch,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
            timeout=30,
        ) as client:
            backup = await client.get(
                "/api/v1/backup/export"
            )
            assert backup.status_code == 200

            async def fail_rebuild(
                database,
                now,
            ):
                raise RuntimeError(
                    "simulated rebuild failure"
                )

            def fail_rollback(self):
                raise OSError(
                    "simulated rollback failure"
                )

            monkeypatch.setattr(
                restore_service,
                "rebuild_restored_state",
                fail_rebuild,
            )

            monkeypatch.setattr(
                RestoreTransaction,
                "rollback",
                fail_rollback,
            )

            response = await client.post(
                "/api/v1/backup/restore",
                files={
                    "file": (
                        "backup.zip",
                        backup.content,
                        "application/zip",
                    )
                },
                data={"confirm": "true"},
            )

            assert response.status_code == 503

            assert not app.state.runtime.ready

            assert app.state.runtime.maintenance_reason == (
                "DATABASE_RECOVERY_REQUIRED"
            )

            assert app.state.runtime.active_restore_id is None

            assert (
                tmp_path
                / "recovery"
                / "restore-journal.json"
            ).exists()

            assert (
                tmp_path
                / "recovery"
                / "restore-safety.sqlite3"
            ).exists()

            info = await client.get(
                "/api/v1/system/database"
            )
            assert info.status_code == 503

            status = await client.get(
                "/api/v1/system/status"
            )
            assert status.status_code == 200
            assert status.json()["data"]["maintenance_mode"]
