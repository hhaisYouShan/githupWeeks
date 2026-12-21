import sqlite3
from contextlib import closing

import pytest
from httpx import ASGITransport, AsyncClient

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database.restore_storage import (
    RestoreStorage,
)
from github_weekly.main import create_app


@pytest.mark.asyncio
async def test_application_recovers_installed_database(
    tmp_path,
):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        original_epoch = app.state.runtime.data_epoch
        assert app.state.runtime.ready

    source = (
        tmp_path
        / "database"
        / "github_weekly.sqlite3"
    )

    candidate = tmp_path / "candidate.sqlite3"

    with closing(sqlite3.connect(source)) as origin:
        with closing(
            sqlite3.connect(candidate)
        ) as target:
            origin.backup(target)

            target.execute(
                """
                UPDATE app_settings
                SET value_json = '"dark"'
                WHERE key = 'theme'
                """
            )
            target.commit()

    storage = RestoreStorage(
        source,
        tmp_path / "recovery",
    )

    storage.prepare(candidate)
    storage.install()

    assert storage.journal.exists()

    # 模拟上一个进程在 installed 阶段退出。
    restarted = create_app(settings)

    async with restarted.router.lifespan_context(
        restarted
    ):
        assert restarted.state.runtime.ready

        assert (
            restarted.state.runtime.data_epoch
            == original_epoch
        )

        assert not storage.journal.exists()
        assert not storage.safety.exists()
        assert not storage.staged.exists()

        async with AsyncClient(
            transport=ASGITransport(app=restarted),
            base_url="http://localhost",
        ) as client:
            response = await client.get(
                "/api/v1/system/database"
            )

            assert response.status_code == 200


@pytest.mark.asyncio
async def test_application_rejects_unknown_restore_phase(
    tmp_path,
):
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        assert app.state.runtime.ready

    storage = RestoreStorage(
        tmp_path
        / "database"
        / "github_weekly.sqlite3",
        tmp_path / "recovery",
    )

    storage._record("unknown_phase")

    restarted = create_app(settings)

    async with restarted.router.lifespan_context(
        restarted
    ):
        assert not restarted.state.runtime.ready

        assert (
            restarted.state.runtime.maintenance_reason
            == "DATABASE_RECOVERY_REQUIRED"
        )

        assert storage.journal.exists()
        assert not restarted.state.workers

        async with AsyncClient(
            transport=ASGITransport(app=restarted),
            base_url="http://localhost",
        ) as client:
            status = await client.get(
                "/api/v1/system/status"
            )

            assert status.status_code == 200

            assert status.json()["data"][
                "maintenance_mode"
            ]

            response = await client.get(
                "/api/v1/system/database"
            )

            assert response.status_code == 503
