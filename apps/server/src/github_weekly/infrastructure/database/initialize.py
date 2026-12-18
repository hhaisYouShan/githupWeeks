"""首次初始化及启动检查；不启动采集，不自动升级已有未知版本数据库。"""
import asyncio
import json
from datetime import datetime, time, timedelta, UTC
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from github_weekly.shared.time import new_id, utc_ms, week_start
from .connection import Database
from .verification import verify_database

ZONE = ZoneInfo("Asia/Shanghai")


def migrate_new(path: Path) -> None:
    config = Config(str(Path(__file__).resolve().parents[4] / "alembic.ini"))
    config.attributes["database_path"] = path
    command.upgrade(config, "head")


async def seed(database: Database, now: datetime) -> tuple[UUID, str | None]:
    """同一事务初始化首周期、系统状态与默认设置；重启不重置预算。"""
    async with database.transaction(immediate=True) as session:
        state = (await session.execute(text("SELECT data_epoch, maintenance_mode, maintenance_reason FROM system_state WHERE id=1"))).mappings().first()
        if state is not None:
            return UUID(state["data_epoch"]), (state["maintenance_reason"] or "PERSISTED_MAINTENANCE") if state["maintenance_mode"] else None
        existing = (await session.execute(text("SELECT count(*) FROM collection_periods"))).scalar_one()
        if existing:
            raise RuntimeError("Missing system state for existing periods")
        monday = week_start(now)
        start = datetime.combine(monday, time(9), ZONE)
        deadline = datetime.combine(monday + timedelta(days=5), time(0), ZONE)
        stamp = int(now.timestamp() * 1000)
        period_id, epoch = str(new_id()), new_id()
        await session.execute(text("""
            INSERT INTO collection_periods
            (id,period_key,period_start_date,scheduled_at,deadline_at,status,is_first_period,created_at,updated_at,finalized_at)
            VALUES (:id,:day,:day,:start,:deadline,:status,1,:stamp,:stamp,:finalized)
        """), {"id":period_id,"day":monday.isoformat(),"start":int(start.timestamp()*1000),
                "deadline":int(deadline.timestamp()*1000),"status":"exempt" if now >= deadline else "pending",
                "stamp":stamp,"finalized":stamp if now >= deadline else None})
        await session.execute(text("""
            INSERT INTO system_state (id,initialized_at,first_period_id,data_epoch,updated_at)
            VALUES (1,:stamp,:period,:epoch,:stamp)
        """), {"stamp":stamp,"period":period_id,"epoch":str(epoch)})
        for key, value in {"theme":"system","sidebar_width":None,"ai_panel_width":None,
                           "default_chat_model_id":None,"introduction_model_id":None,
                           "github_settings":{}}.items():
            await session.execute(text("INSERT INTO app_settings (key,value_json,updated_at) VALUES (:key,:value,:stamp)"),
                                  {"key":key,"value":json.dumps(value),"stamp":stamp})
        return epoch, None


async def initialize_database(path: Path) -> tuple[Database, UUID, str | None]:
    if not path.exists():
        await asyncio.to_thread(migrate_new, path)
    database = Database(path)
    try:
        await verify_database(database)
        epoch, reason = await seed(database, datetime.now(UTC))
        return database, epoch, reason
    except BaseException:
        await database.close()
        raise


async def persist_maintenance(database: Database, reason: str | None) -> None:
    async with database.transaction(immediate=True) as session:
        await session.execute(text("UPDATE system_state SET maintenance_mode=:mode, maintenance_reason=:reason, scheduler_paused=:mode, updated_at=:now WHERE id=1"),
                              {"mode":int(reason is not None),"reason":reason,"now":utc_ms()})
