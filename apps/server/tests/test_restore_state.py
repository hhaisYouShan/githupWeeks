from uuid import UUID

import pytest
from sqlalchemy import text

from github_weekly.bootstrap.restore_state import (
    rebuild_restored_state,
)
from github_weekly.bootstrap.runtime import Runtime
from github_weekly.infrastructure.database.initialize import (
    initialize_database,
)


@pytest.mark.asyncio
async def test_restore_rotates_epoch(tmp_path):
    database, old_epoch, _ = await initialize_database(
        tmp_path / "database.sqlite3"
    )

    try:
        epoch, missing = await rebuild_restored_state(
            database,
            1797840000000,
        )

        assert isinstance(epoch, UUID)
        assert epoch != old_epoch
        assert "github_token" in missing

        async with database.transaction() as session:
            stored = await session.scalar(
                text(
                    "SELECT data_epoch "
                    "FROM system_state WHERE id=1"
                )
            )

        assert stored == str(epoch)
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_restore_clears_historical_maintenance(
    tmp_path,
):
    database, _, _ = await initialize_database(
        tmp_path / "database.sqlite3"
    )

    try:
        async with database.transaction(
            immediate=True
        ) as session:
            await session.execute(
                text("""
                    UPDATE system_state
                    SET maintenance_mode=1,
                        maintenance_reason='OLD_MAINTENANCE',
                        scheduler_paused=1
                    WHERE id=1
                """)
            )

        await rebuild_restored_state(
            database,
            1797840000000,
        )

        async with database.transaction() as session:
            state = (
                await session.execute(
                    text("""
                        SELECT maintenance_mode,
                               maintenance_reason,
                               scheduler_paused
                        FROM system_state
                        WHERE id=1
                    """)
                )
            ).one()

        assert tuple(state) == (0, None, 0)
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_restore_does_not_create_tasks(tmp_path):
    database, _, _ = await initialize_database(
        tmp_path / "database.sqlite3"
    )

    try:
        await rebuild_restored_state(
            database,
            1797840000000,
        )

        async with database.transaction() as session:
            count = await session.scalar(
                text("SELECT count(*) FROM tasks")
            )

        assert count == 0
    finally:
        await database.close()


def test_runtime_credentials_are_not_shared():
    first = Runtime()
    second = Runtime()

    first.missing_credentials.append("github_token")

    assert second.missing_credentials == []
