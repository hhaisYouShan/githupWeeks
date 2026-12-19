"""数据库首次初始化、重启及维护状态测试。"""

from pathlib import Path

from sqlalchemy import text

from github_weekly.infrastructure.database.initialize import (
    initialize_database,
    persist_maintenance,
)


async def test_initialize_restart(tmp_path: Path) -> None:
    path = tmp_path / "database" / "github_weekly.sqlite3"
    db, epoch, reason = await initialize_database(path)
    try:
        assert reason is None
        async with db.transaction() as session:
            assert (
                await session.execute(
                    text("SELECT count(*) FROM collection_periods WHERE is_first_period=1")
                )
            ).scalar_one() == 1
            assert (
                await session.execute(text("SELECT count(*) FROM effective_snapshot_items"))
            ).scalar_one() == 0
        await persist_maintenance(db, "test")
    finally:
        await db.close()
    db, next_epoch, reason = await initialize_database(path)
    try:
        assert next_epoch == epoch
        assert reason == "test"
        async with db.transaction() as session:
            assert (
                await session.execute(text("SELECT count(*) FROM collection_periods"))
            ).scalar_one() == 1
    finally:
        await db.close()
