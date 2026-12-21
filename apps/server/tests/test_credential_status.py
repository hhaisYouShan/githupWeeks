import json
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from github_weekly.bootstrap.config import Settings
from github_weekly.bootstrap.credential_status import (
    credential_exists,
    get_missing_credentials,
)
from github_weekly.infrastructure.security.secrets import (
    SecretStore,
)
from github_weekly.main import create_app


@pytest.mark.asyncio
async def test_missing_reference_does_not_read_keyring(
    tmp_path,
    monkeypatch,
):
    secrets = SecretStore(tmp_path)

    def unexpected_read(reference):
        pytest.fail(
            "Missing reference must not access Keyring"
        )

    monkeypatch.setattr(
        secrets,
        "get",
        unexpected_read,
    )

    assert not await credential_exists(
        secrets,
        None,
    )


@pytest.mark.asyncio
async def test_invalid_reference_is_missing(
    tmp_path,
):
    secrets = SecretStore(tmp_path)

    assert not await credential_exists(
        secrets,
        "invalid-uuid",
    )


@pytest.mark.asyncio
async def test_keyring_failure_is_missing(
    tmp_path,
    monkeypatch,
):
    secrets = SecretStore(tmp_path)

    def fail_read(reference):
        raise RuntimeError(
            "simulated Keyring failure"
        )

    monkeypatch.setattr(
        secrets,
        "get",
        fail_read,
    )

    assert not await credential_exists(
        secrets,
        uuid4(),
    )


@pytest.mark.asyncio
async def test_github_credential_status_updates(
    tmp_path,
    monkeypatch,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        database = app.state.database
        reference = uuid4()
        stored = {}

        monkeypatch.setattr(
            app.state.secrets,
            "get",
            lambda identifier: stored.get(identifier),
        )

        assert "github_token" in (
            await get_missing_credentials(
                database,
                app.state.secrets,
            )
        )

        async with database.transaction(
            immediate=True
        ) as session:
            await session.execute(
                text("""
                    UPDATE app_settings
                    SET value_json = :value
                    WHERE key = 'github_settings'
                """),
                {
                    "value": json.dumps(
                        {
                            "secret_ref": str(reference)
                        }
                    )
                },
            )

        # 仅有引用但没有实际密钥，
        # 仍然必须提示缺少凭证。
        assert "github_token" in (
            await get_missing_credentials(
                database,
                app.state.secrets,
            )
        )

        stored[reference] = "test-only-token"

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:
            response = await client.get(
                "/api/v1/system/status"
            )

            assert response.status_code == 200

            assert "github_token" not in (
                response.json()["data"][
                    "missing_credentials"
                ]
            )

            assert "test-only-token" not in response.text

            stored.clear()

            response = await client.get(
                "/api/v1/system/status"
            )

            assert response.status_code == 200

            assert "github_token" in (
                response.json()["data"][
                    "missing_credentials"
                ]
            )


@pytest.mark.asyncio
async def test_status_does_not_read_database_in_maintenance(
    tmp_path,
    monkeypatch,
):
    app = create_app(
        Settings(data_dir=tmp_path)
    )

    async with app.router.lifespan_context(app):
        from github_weekly.api import system

        async def unexpected_read(database, secrets):
            pytest.fail(
                "Maintenance status must not read database"
            )

        monkeypatch.setattr(
            system,
            "get_missing_credentials",
            unexpected_read,
        )

        app.state.runtime.missing_credentials = [
            "github_token"
        ]

        app.state.runtime.enter_maintenance(
            "DATABASE_RECOVERY_REQUIRED"
        )

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://localhost",
        ) as client:
            response = await client.get(
                "/api/v1/system/status"
            )

            assert response.status_code == 200

            data = response.json()["data"]

            assert data["maintenance_mode"]
            assert not data["ready"]

            assert data["missing_credentials"] == [
                "github_token"
            ]

            assert app.state.request_gate.active == 0


@pytest.mark.asyncio
async def test_missing_credentials_recomputed_after_restart(
    tmp_path,
):
    settings = Settings(data_dir=tmp_path)

    first = create_app(settings)

    async with first.router.lifespan_context(first):
        assert first.state.runtime.ready

    restarted = create_app(settings)

    async with restarted.router.lifespan_context(
        restarted
    ):
        async with AsyncClient(
            transport=ASGITransport(app=restarted),
            base_url="http://localhost",
        ) as client:
            response = await client.get(
                "/api/v1/system/status"
            )

            assert response.status_code == 200

            assert "github_token" in (
                response.json()["data"][
                    "missing_credentials"
                ]
            )
