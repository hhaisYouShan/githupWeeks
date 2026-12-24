"""恢复前离线校验；不修改运行中的数据库。"""

import json
import sqlite3
import stat
import time
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from .verification import SCHEMA_REVISION
from .schema_validation import (
    trusted_schema_for,
    validate_schema,
)

MAX_DATABASE_BYTES = 8 * 1024**3
MAX_MANIFEST_BYTES = 64 * 1024

SUPPORTED_SCHEMA_VERSIONS = (
    "0002_effective_items",
    "0003_repository_notes",
    "0004_readme_translations",
    SCHEMA_REVISION,
)

# 与正式 Alembic 迁移中的不可变历史保护触发器保持一致。
_PROTECTED_HISTORY_TABLES = (
    "weekly_snapshots",
    "weekly_snapshot_items",
    "collection_raw_data",
    "task_events",
)

EXPECTED_HISTORY_TRIGGERS = {
    f"protect_{table}_{operation.lower()}": (
        table,
        (
            f"CREATE TRIGGER protect_{table}_{operation.lower()} "
            f"BEFORE {operation} ON {table} "
            "BEGIN SELECT RAISE(ABORT, 'immutable history'); END"
        ),
    )
    for table in _PROTECTED_HISTORY_TABLES
    for operation in ("UPDATE", "DELETE")
}


def validate_history_triggers(
    db: sqlite3.Connection,
) -> None:
    """严格校验正式 Schema 的历史数据保护触发器。

    拒绝未知、缺失及被篡改的触发器。
    不执行来自备份数据库的触发器 SQL。
    """
    rows = db.execute(
        """
        SELECT name, tbl_name, sql
        FROM sqlite_schema
        WHERE type = 'trigger'
        """
    ).fetchall()

    actual = {
        name: (table, sql)
        for name, table, sql in rows
    }

    if actual.keys() != EXPECTED_HISTORY_TRIGGERS.keys():
        raise ValueError(
            "Unexpected or missing database triggers"
        )

    for name, expected in EXPECTED_HISTORY_TRIGGERS.items():
        expected_table, expected_sql = expected
        actual_table, actual_sql = actual[name]

        if (
            actual_table != expected_table
            or actual_sql != expected_sql
        ):
            raise ValueError(
                "Unexpected database trigger definition"
            )


def validate_archive(archive: Path, destination: Path, schema_version: str) -> None:
    """接受当前版本及上一正式版本备份；失败时删除不完整的候选库。"""
    created = False
    try:
        with ZipFile(archive) as package:
            entries = package.infolist()
            if len(entries) != 2 or {entry.filename for entry in entries} != {
                "manifest.json", "database.sqlite3"
            }:
                raise ValueError("Invalid archive members")
            for entry in entries:
                mode = stat.S_IFMT(entry.external_attr >> 16)
                if mode not in (0, stat.S_IFREG) or entry.flag_bits & 1:
                    raise ValueError("Invalid archive member type")
            manifest_info = package.getinfo("manifest.json")
            database_info = package.getinfo("database.sqlite3")
            if manifest_info.file_size > MAX_MANIFEST_BYTES:
                raise ValueError("Manifest too large")
            if not 0 < database_info.file_size <= MAX_DATABASE_BYTES:
                raise ValueError("Database size exceeds limit")
            with package.open(manifest_info) as stream:
                manifest = json.loads(stream.read(MAX_MANIFEST_BYTES + 1))
            manifest_version = (
                manifest.get("schema_version")
                if isinstance(manifest, dict)
                else None
            )
            if not isinstance(manifest, dict) or (
                type(manifest.get("format_version")) is not int
                or manifest["format_version"] != 1
                or manifest_version not in SUPPORTED_SCHEMA_VERSIONS
                or manifest.get("database") != "database.sqlite3"
                or type(manifest.get("size_bytes")) is not int
                or manifest["size_bytes"] != database_info.file_size
            ):
                raise ValueError("Incompatible backup manifest")
            digest = sha256()
            total = 0
            with package.open(database_info) as source, destination.open("xb") as target:
                created = True
                while chunk := source.read(1024 * 1024):
                    total += len(chunk)
                    if total > database_info.file_size or total > MAX_DATABASE_BYTES:
                        raise ValueError("Unexpected decompressed size")
                    digest.update(chunk)
                    target.write(chunk)
            if total != database_info.file_size or digest.hexdigest() != manifest.get("sha256"):
                raise ValueError("Backup checksum mismatch")
        _validate_database(destination, manifest_version, manifest_version)
        if manifest_version != SCHEMA_REVISION:
            from .initialize import migrate_to

            migrate_to(destination, SCHEMA_REVISION)
            _validate_database(
                destination,
                SCHEMA_REVISION,
                SCHEMA_REVISION,
            )
    except BaseException:
        if created:
            destination.unlink(missing_ok=True)
        raise


def _validate_database(
    path: Path,
    revision: str,
    expected_alembic_version: str,
) -> None:
    """按指定版本校验结构、完整性及凭证隔离。"""
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        deadline = time.monotonic() + 120
        db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10000)
        objects = db.execute(
            "SELECT name, type FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
        ).fetchall()
        tables = {name for name, kind in objects if kind == "table"}
        if tables != _schema_tables_and_views(revision)[0]:
            raise ValueError("Unexpected database tables")
        if {name for name, kind in objects if kind == "view"} != _schema_tables_and_views(revision)[1]:
            raise ValueError("Unexpected database views")
        validate_history_triggers(db)
        validate_schema(db, revision)
        if db.execute("SELECT 1 FROM ai_model_configs WHERE secret_ref IS NOT NULL LIMIT 1").fetchone():
            raise ValueError("Imported model credential reference")
        if db.execute(
            "SELECT 1 FROM app_settings WHERE key='github_settings' "
            "AND json_extract(value_json, '$.secret_ref') IS NOT NULL"
        ).fetchone():
            raise ValueError("Imported GitHub credential reference")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Invalid database integrity")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Invalid database foreign keys")
        if db.execute("SELECT version_num FROM alembic_version").fetchall() != [(expected_alembic_version,)]:
            raise ValueError("Incompatible database schema")
        if db.execute("SELECT count(*) FROM system_state WHERE id=1").fetchone() != (1,):
            raise ValueError("Missing system state")


def _schema_tables_and_views(revision: str) -> tuple[set[str], set[str]]:
    entries = trusted_schema_for(revision)
    tables = {name for kind, name, _, _ in entries if kind == "table"}
    views = {name for kind, name, _, _ in entries if kind == "view"}
    return tables, views
