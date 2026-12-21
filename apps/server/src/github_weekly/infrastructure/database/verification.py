"""数据库版本及完整性检查。"""

from sqlalchemy import inspect, text

from .connection import Database
from .models import Base

SCHEMA_REVISION = "0003_repository_notes"


async def verify_database(database: Database) -> None:
    """拒绝未迁移、版本不符或完整性异常的数据库。"""
    async with database.engine.connect() as connection:
        revision = (
            await connection.execute(text("SELECT version_num FROM alembic_version"))
        ).scalar_one()
        if revision != SCHEMA_REVISION:
            raise RuntimeError("Unsupported database schema revision")
        if (await connection.execute(text("PRAGMA integrity_check"))).scalars().all() != ["ok"]:
            raise RuntimeError("Database integrity check failed")
        if (await connection.execute(text("PRAGMA foreign_key_check"))).first() is not None:
            raise RuntimeError("Database foreign key check failed")

        def check_schema(sync_connection) -> None:
            inspector = inspect(sync_connection)
            if set(inspector.get_table_names()) != set(Base.metadata.tables) | {"alembic_version"}:
                raise RuntimeError("Unexpected database tables")
            for name, table in Base.metadata.tables.items():
                if {c["name"] for c in inspector.get_columns(name)} != set(table.columns.keys()):
                    raise RuntimeError("Unexpected database columns")
            if "effective_snapshot_items" not in inspector.get_view_names():
                raise RuntimeError("Missing effective identity view")

        await connection.run_sync(check_schema)
        if (
            await connection.execute(
                text("""
            SELECT 1 FROM repository_redirects r
            JOIN repository_redirects next ON next.source_repository_id=r.target_repository_id
            LIMIT 1
        """)
            )
        ).first() is not None:
            raise RuntimeError("Non-flattened repository redirects")
