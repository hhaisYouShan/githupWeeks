"""统一 UTC 毫秒与北京时间周期日期。"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo


def utc_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def new_id() -> UUID:
    return uuid4()


def week_start(now: datetime) -> date:
    if now.tzinfo is None:
        raise ValueError("必须提供带时区时间")
    local = now.astimezone(ZoneInfo("Asia/Shanghai")).date()
    return local - timedelta(days=local.weekday())
