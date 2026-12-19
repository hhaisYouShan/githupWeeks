"""Alembic 迁移入口；禁止启动时 create_all。"""

import asyncio

from alembic import context

from github_weekly.bootstrap.config import Settings
from github_weekly.infrastructure.database import models
from github_weekly.infrastructure.database.connection import Database


def migrate(connection) -> None:
    """使用冻结 revision 执行迁移。"""
    context.configure(
        connection=connection, target_metadata=models.Base.metadata, render_as_batch=True
    )
    with context.begin_transaction():
        context.run_migrations()


async def online() -> None:
    """使用正式连接配置执行迁移。"""
    path = context.config.attributes.get("database_path") or (
        Settings().data_dir / "database" / "github_weekly.sqlite3"
    )
    database = Database(path)
    try:
        async with database.engine.begin() as connection:
            await connection.exec_driver_sql("BEGIN IMMEDIATE")
            await connection.run_sync(migrate)
    finally:
        await database.close()


if context.is_offline_mode():
    context.configure(url="sqlite://", target_metadata=models.Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(online())
