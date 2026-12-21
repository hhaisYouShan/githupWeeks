import pytest
from httpx import ASGITransport, AsyncClient

from github_weekly.bootstrap.config import Settings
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
