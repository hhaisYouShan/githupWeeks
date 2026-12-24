"""真实临时 SQLite 数据库迁移及约束测试。"""

import asyncio
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.models import Base
from github_weekly.infrastructure.database.verification import verify_database


@pytest.fixture
def migrated(tmp_path, monkeypatch):
    """隔离迁移，绝不操作用户数据库。"""
    monkeypatch.setenv("GHW_DATA_DIR", str(tmp_path))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.upgrade(config, "head")
    return tmp_path / "database" / "github_weekly.sqlite3"


async def test_schema(migrated):
    db = Database(migrated)
    try:
        await verify_database(db)
        async with db.engine.connect() as conn:
            names = await conn.run_sync(lambda c: inspect(c).get_table_names())
            assert set(names) == set(Base.metadata.tables) | {"alembic_version"}
            assert len(Base.metadata.tables) == 25
            assert (await conn.execute(text("PRAGMA foreign_keys"))).scalar() == 1
            assert (await conn.execute(text("PRAGMA journal_mode"))).scalar() == "wal"
            for name, table in Base.metadata.tables.items():
                columns = await conn.run_sync(lambda c, name=name: inspect(c).get_columns(name))
                assert {col["name"] for col in columns} == set(table.columns.keys())
    finally:
        await db.close()


async def test_rollback_and_json(migrated):
    db = Database(migrated)
    try:
        with pytest.raises(RuntimeError):
            async with db.transaction(immediate=True) as session:
                await session.execute(
                    text(
                        "INSERT INTO app_settings (key,value_json,updated_at) VALUES "
                        "('theme','1',0)"
                    )
                )
                raise RuntimeError("rollback")
        async with db.transaction() as session:
            assert (await session.execute(text("SELECT count(*) FROM app_settings"))).scalar() == 0
        with pytest.raises(IntegrityError):
            async with db.transaction() as session:
                await session.execute(
                    text(
                        "INSERT INTO app_settings (key,value_json,updated_at) VALUES "
                        "('theme','invalid',0)"
                    )
                )
    finally:
        await db.close()


async def test_foreign_key(migrated):
    db = Database(migrated)
    try:
        with pytest.raises(IntegrityError):
            async with db.transaction() as session:
                await session.execute(text("INSERT INTO favorites VALUES ('missing',0)"))
    finally:
        await db.close()


async def test_concurrent_unique(migrated):
    db = Database(migrated)

    async def insert():
        try:
            async with db.transaction(immediate=True) as session:
                await session.execute(
                    text(
                        "INSERT INTO app_settings (key,value_json,updated_at) VALUES "
                        "('theme','1',0)"
                    )
                )
            return True
        except IntegrityError:
            return False

    try:
        assert sorted(await asyncio.gather(insert(), insert())) == [False, True]
    finally:
        await db.close()
