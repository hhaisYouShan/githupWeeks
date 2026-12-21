"""基于正式迁移生成可信 Schema，校验外部备份结构。"""

import sqlite3
import tempfile
from contextlib import closing
from functools import lru_cache
from pathlib import Path

SchemaEntry = tuple[str, str, str, str | None]


def read_schema(
    db: sqlite3.Connection,
) -> tuple[SchemaEntry, ...]:
    """读取全部用户 Schema 对象。

    不比较 rootpage 等物理存储属性。
    保留完整 SQL 定义，不对字符串进行宽松归一化。
    """
    rows = db.execute(
        """
        SELECT type, name, tbl_name, sql
        FROM sqlite_schema
        WHERE name NOT LIKE 'sqlite_%'
        ORDER BY type, name
        """
    ).fetchall()

    return tuple(
        (kind, name, table, sql)
        for kind, name, table, sql in rows
    )


@lru_cache(maxsize=1)
def trusted_schema() -> tuple[SchemaEntry, ...]:
    """使用本地正式迁移生成当前可信参考数据库。

    只缓存不可变 Schema 数据，不缓存数据库连接，
    不访问正式业务数据库或外部凭证。
    """
    from .verification import SCHEMA_REVISION

    return trusted_schema_for(SCHEMA_REVISION)


@lru_cache(maxsize=8)
def trusted_schema_for(revision: str) -> tuple[SchemaEntry, ...]:
    """使用本地正式迁移生成指定版本的可信参考数据库。"""
    from .initialize import migrate_to

    with tempfile.TemporaryDirectory(
        prefix="ghw-schema-reference-"
    ) as temporary:
        path = Path(temporary) / "reference.sqlite3"

        migrate_to(path, revision)

        with closing(
            sqlite3.connect(
                path.resolve().as_uri()
                + "?mode=ro&immutable=1",
                uri=True,
            )
        ) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            return read_schema(db)


def validate_schema(
    db: sqlite3.Connection,
    revision: str | None = None,
) -> None:
    """拒绝与指定正式迁移不一致的数据库结构。"""
    expected = (
        trusted_schema()
        if revision is None
        else trusted_schema_for(revision)
    )
    if read_schema(db) != expected:
        raise ValueError(
            "Unexpected database schema definition"
        )
