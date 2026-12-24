"""首次初始化及启动检查；不启动采集，不自动升级已有未知版本数据库。"""

import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from github_weekly.modules.scheduler.policy import new_period
from github_weekly.shared.time import new_id, utc_ms, week_start

from .connection import Database
from .schema_upgrade import current_revision, upgrade_database
from .verification import SCHEMA_REVISION, verify_database


def migration_config() -> Config:
    root = Path(__file__).resolve().parents[4]
    migrations = root / "migrations"
    for path in (
        root / "alembic.ini",
        migrations / "env.py",
        migrations / "versions" / f"{SCHEMA_REVISION}.py",
    ):
        if not path.is_file():
            raise RuntimeError(f"缺少 Alembic 文件: {path}")
    return Config(str(root / "alembic.ini"))


def migrate_to(path: Path, revision: str) -> None:
    """执行正式 Alembic 迁移到指定 revision。"""
    config = migration_config()
    config.attributes["database_path"] = path
    command.upgrade(config, revision)


def migrate_new(path: Path) -> None:
    """只对新库执行正式 Alembic 迁移到 head。"""
    migrate_to(path, "head")


async def seed(database: Database, now: datetime) -> tuple[UUID, str | None]:
    """同一事务初始化首周期、系统状态与默认设置；重启不重置预算。"""
    async with database.transaction(immediate=True) as session:
        state = (
            (
                await session.execute(
                    text(
                        "SELECT data_epoch, maintenance_mode, maintenance_reason "
                        "FROM system_state WHERE id=1"
                    )
                )
            )
            .mappings()
            .first()
        )
        if state is not None:
            return UUID(state["data_epoch"]), (
                state["maintenance_reason"] or "PERSISTED_MAINTENANCE"
            ) if state["maintenance_mode"] else None
        existing = (
            await session.execute(text("SELECT count(*) FROM collection_periods"))
        ).scalar_one()
        if existing:
            raise RuntimeError("Missing system state for existing periods")
        stamp = int(now.timestamp() * 1000)
        period = new_period(week_start(now), stamp, first=True)
        session.add(period)
        await session.flush()
        period_id, epoch = period.id, new_id()
        await session.execute(
            text("""
            INSERT INTO system_state (id,initialized_at,first_period_id,data_epoch,updated_at)
            VALUES (1,:stamp,:period,:epoch,:stamp)
        """),
            {"stamp": stamp, "period": period_id, "epoch": str(epoch)},
        )
        for key, value in {
            "theme": "system",
            "sidebar_width": None,
            "ai_panel_width": None,
            "default_chat_model_id": None,
            "introduction_model_id": None,
            "github_settings": {},
        }.items():
            await session.execute(
                text(
                    "INSERT INTO app_settings (key,value_json,updated_at) VALUES "
                    "(:key,:value,:stamp)"
                ),
                {"key": key, "value": json.dumps(value), "stamp": stamp},
            )
        return epoch, None


async def initialize_database(
    path: Path, *, clock: Callable[[], int] = utc_ms, allow_migration: bool = True
) -> tuple[Database, UUID, str | None]:
    """首次初始化或打开已验证的现有数据库。"""
    if not allow_migration:
        if not path.is_file() or await asyncio.to_thread(current_revision, path) != SCHEMA_REVISION:
            raise RuntimeError("生产数据库缺失或版本不匹配，请单独执行数据库升级")
    elif not path.exists():
        await asyncio.to_thread(migrate_new, path)
    else:
        await asyncio.to_thread(
            upgrade_database,
            path,
            path.parent.parent / "recovery",
        )
    database = Database(path)
    try:
        await verify_database(database)
        epoch, reason = await seed(database, datetime.fromtimestamp(clock() / 1000, UTC))
        return database, epoch, reason
    except BaseException:
        await database.close()
        raise


async def persist_maintenance(database: Database, reason: str | None) -> None:
    """持久化维护状态，同时暂停调度。"""
    async with database.transaction(immediate=True) as session:
        await session.execute(
            text(
                "UPDATE system_state SET maintenance_mode=:mode, "
                "maintenance_reason=:reason, scheduler_paused=:mode, "
                "updated_at=:now WHERE id=1"
            ),
            {"mode": int(reason is not None), "reason": reason, "now": utc_ms()},
        )
