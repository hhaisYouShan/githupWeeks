"""数据库版本及完整性检查。"""

from sqlalchemy import text

from .connection import Database

SCHEMA_REVISION = "0001_weekly"


async def verify_database(database: Database) -> None:
    """拒绝未迁移、版本不符或完整性异常的数据库。"""
    async with database.engine.connect() as connection:
        revision = (await connection.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
        if revision != SCHEMA_REVISION:
            raise RuntimeError("Unsupported database schema revision")
        if (await connection.execute(text("PRAGMA integrity_check"))).scalars().all() != ["ok"]:
            raise RuntimeError("Database integrity check failed")
        if (await connection.execute(text("PRAGMA foreign_key_check"))).first() is not None:
            raise RuntimeError("Database foreign key check failed")
