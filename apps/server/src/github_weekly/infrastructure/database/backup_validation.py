"""恢复前离线校验；不修改运行中的数据库。"""

import json
import sqlite3
import stat
import time
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from .models import Base

MAX_DATABASE_BYTES = 8 * 1024**3
MAX_MANIFEST_BYTES = 64 * 1024


def validate_archive(archive: Path, destination: Path, schema_version: str) -> None:
    """仅接受当前格式及当前 Schema；失败时删除不完整的候选库。"""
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
            if not isinstance(manifest, dict) or (
                type(manifest.get("format_version")) is not int
                or manifest["format_version"] != 1
                or manifest.get("schema_version") != schema_version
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
        with closing(sqlite3.connect(destination.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            deadline = time.monotonic() + 120
            db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10000)
            objects = db.execute(
                "SELECT name, type FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
            ).fetchall()
            tables = {name for name, kind in objects if kind == "table"}
            if tables != set(Base.metadata.tables) | {"alembic_version"}:
                raise ValueError("Unexpected database tables")
            if {name for name, kind in objects if kind == "view"} != {"effective_snapshot_items"}:
                raise ValueError("Unexpected database views")
            if any(kind == "trigger" for _, kind in objects):
                raise ValueError("Unexpected database triggers")
            for name, table in Base.metadata.tables.items():
                columns = db.execute("SELECT name FROM pragma_table_xinfo(?)", (name,)).fetchall()
                if {column[0] for column in columns} != set(table.columns.keys()):
                    raise ValueError("Unexpected database columns")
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
            if db.execute("SELECT version_num FROM alembic_version").fetchall() != [(schema_version,)]:
                raise ValueError("Incompatible database schema")
            if db.execute("SELECT count(*) FROM system_state WHERE id=1").fetchone() != (1,):
                raise ValueError("Missing system state")
    except BaseException:
        if created:
            destination.unlink(missing_ok=True)
        raise
