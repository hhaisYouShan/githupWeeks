"""数据库 Schema 安全升级与旧备份兼容性专项测试。

全部使用临时 SQLite，不接触正式数据库。
"""

import asyncio
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

import pytest

from github_weekly.infrastructure.database.backup_validation import (
    validate_archive,
)
from github_weekly.infrastructure.database.connection import Database
from github_weekly.infrastructure.database.initialize import (
    migrate_to,
    seed,
)
from github_weekly.infrastructure.database.schema_upgrade import (
    UPGRADE_FROM,
    current_revision,
    upgrade_database,
)

DB = "database/github_weekly.sqlite3"


def _db(tmp_path: Path) -> Path:
    path = tmp_path / DB
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _recovery(tmp_path: Path) -> Path:
    return tmp_path / "recovery"


def _seed_system(path: Path) -> None:
    """在独立事件循环中初始化系统状态、首周期与默认设置。"""

    async def run() -> None:
        database = Database(path)
        try:
            await seed(database, datetime.now(UTC))
        finally:
            await database.close()

    asyncio.run(run())


def _archive(db_path: Path, archive_path: Path) -> None:
    data = db_path.read_bytes()
    with closing(sqlite3.connect(str(db_path))) as conn:
        version = conn.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone()[0]
    manifest = {
        "format_version": 1,
        "schema_version": version,
        "database": "database.sqlite3",
        "size_bytes": len(data),
        "sha256": sha256(data).hexdigest(),
    }
    with ZipFile(archive_path, "w") as package:
        package.writestr("database.sqlite3", data)
        package.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))


def test_new_database_is_0005(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, "head")
    assert current_revision(path) == "0005_note_titles"


def test_real_0002_database_upgrades_safely(tmp_path: Path) -> None:
    from github_weekly.infrastructure.database.models import (
        ChatSessions,
        Favorites,
        Repositories,
    )

    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    _seed_system(path)

    async def insert_user_data() -> None:
        database = Database(path)
        try:
            async with database.transaction(immediate=True) as session:
                session.add(
                    Repositories(
                        id="repo-a",
                        current_full_name="org/a",
                        current_owner="org",
                        current_name="a",
                        current_url="https://github.com/org/a",
                        identity_status="provisional",
                        availability_status="unknown",
                        created_at=1,
                        updated_at=1,
                    )
                )
                await session.flush()
                session.add(Favorites(repository_id="repo-a", created_at=1))
                session.add(
                    ChatSessions(
                        id="session-a",
                        repository_id="repo-a",
                        title="历史会话",
                        created_at=1,
                        updated_at=1,
                    )
                )
        finally:
            await database.close()

    asyncio.run(insert_user_data())

    upgrade_database(path, _recovery(tmp_path))

    assert current_revision(path) == "0005_note_titles"
    with closing(sqlite3.connect(str(path))) as conn:
        assert (
            conn.execute("SELECT id FROM repositories WHERE id='repo-a'").fetchone()
            == ("repo-a",)
        )
        assert (
            conn.execute(
                "SELECT repository_id FROM favorites WHERE repository_id='repo-a'"
            ).fetchone()
            == ("repo-a",)
        )
        assert (
            conn.execute("SELECT id FROM chat_sessions WHERE id='session-a'").fetchone()
            == ("session-a",)
        )


def test_repeated_startup_does_not_remigrate(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    recovery = _recovery(tmp_path)
    upgrade_database(path, recovery)
    # 已为最新版本时直接跳过，不产生迁移产物。
    upgrade_database(path, recovery)
    assert current_revision(path) == "0005_note_titles"
    assert not (recovery / "migrate-journal.json").exists()


def test_unknown_revision_rejected(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    with closing(sqlite3.connect(str(path))) as conn:
        conn.execute("UPDATE alembic_version SET version_num='9999_unknown'")
        conn.commit()
    with pytest.raises(RuntimeError):
        upgrade_database(path, _recovery(tmp_path))


def test_corrupt_database_rejected(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    path.write_bytes(b"this is not a sqlite database")
    with pytest.raises(Exception):
        upgrade_database(path, _recovery(tmp_path))


def test_migration_failure_preserves_original(
    tmp_path: Path, monkeypatch
) -> None:
    import github_weekly.infrastructure.database.schema_upgrade as schema_upgrade

    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    with closing(sqlite3.connect(str(path))) as conn:
        conn.execute(
            """INSERT INTO repositories (id, current_owner, current_full_name,
                   current_name, current_url, identity_status, availability_status,
                   created_at, updated_at)
               VALUES ('repo-a','org','org/a','a','https://github.com/org/a',
                   'provisional','unknown',1,1)"""
        )
        conn.commit()

    def boom(*args, **kwargs):
        raise RuntimeError("injected migration failure")

    monkeypatch.setattr(schema_upgrade, "_migrate_candidate", boom)

    with pytest.raises(RuntimeError, match="injected migration failure"):
        upgrade_database(path, _recovery(tmp_path))

    assert current_revision(path) == UPGRADE_FROM
    with closing(sqlite3.connect(str(path))) as conn:
        assert (
            conn.execute(
                "SELECT id FROM repositories WHERE id='repo-a'"
            ).fetchone()
            == ("repo-a",)
        )


def test_0002_backup_restores(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    _seed_system(path)
    archive = tmp_path / "old-backup.zip"
    _archive(path, archive)
    candidate = tmp_path / "candidate.sqlite3"
    validate_archive(archive, candidate, "0005_note_titles")
    with closing(sqlite3.connect(str(candidate))) as conn:
        assert (
            conn.execute("SELECT version_num FROM alembic_version").fetchone()
            == ("0005_note_titles",)
        )
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_schema WHERE type='table'"
            )
        }
        assert "repository_notes" in tables


@pytest.mark.parametrize("revision", ["0003_repository_notes", "0004_readme_translations", "head"])
def test_backup_restores(tmp_path: Path, revision: str) -> None:
    path = _db(tmp_path)
    migrate_to(path, revision)
    _seed_system(path)
    archive = tmp_path / "new-backup.zip"
    _archive(path, archive)
    candidate = tmp_path / "candidate.sqlite3"
    validate_archive(archive, candidate, "0005_note_titles")
    with closing(sqlite3.connect(str(candidate))) as conn:
        assert (
            conn.execute("SELECT version_num FROM alembic_version").fetchone()
            == ("0005_note_titles",)
        )


def test_forged_schema_rejected(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    with closing(sqlite3.connect(str(path))) as conn:
        conn.execute(
            "CREATE TRIGGER forged_trigger BEFORE UPDATE ON repositories "
            "BEGIN SELECT 1; END"
        )
        conn.commit()
    with pytest.raises((ValueError, RuntimeError)):
        upgrade_database(path, _recovery(tmp_path))
    # 拒绝后原库仍可打开，保持 0002。
    assert current_revision(path) == UPGRADE_FROM


def test_credentials_preserved_after_upgrade(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    with closing(sqlite3.connect(str(path))) as conn:
        conn.execute(
            """INSERT INTO ai_model_configs (id, name, provider, base_url,
                   model_name, secret_ref, enabled, parameters_json, revision,
                   connection_status, created_at, updated_at)
               VALUES ('model-a','测试','ollama','http://127.0.0.1:1','test',
                   'keyring-ref',1,'{}',0,'untested',1,1)"""
        )
        conn.commit()
    upgrade_database(path, _recovery(tmp_path))
    with closing(sqlite3.connect(str(path))) as conn:
        row = conn.execute(
            "SELECT secret_ref FROM ai_model_configs WHERE id='model-a'"
        ).fetchone()
        assert row == ("keyring-ref",)


def test_interrupted_upgrade_recovers(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    recovery = _recovery(tmp_path)
    recovery.mkdir(parents=True)
    (recovery / "migrate-journal.json").write_text(
        json.dumps({"version": 1, "phase": "preparing"})
    )
    upgrade_database(path, recovery)
    assert current_revision(path) == "0005_note_titles"
    assert not (recovery / "migrate-journal.json").exists()


@pytest.mark.parametrize("modified", [False, True])
def test_original_0002_view(tmp_path: Path, modified: bool) -> None:
    path = _db(tmp_path)
    migrate_to(path, UPGRADE_FROM)
    with closing(sqlite3.connect(path)) as db:
        sql = db.execute(
            "SELECT sql FROM sqlite_schema WHERE name='effective_snapshot_items'"
        ).fetchone()[0]
        original = sql.replace("SELECT i.*,\n                COALESCE", "SELECT i.*, COALESCE")
        assert original != sql
        db.execute("DROP VIEW effective_snapshot_items")
        db.execute(original.replace("identity_rank = 1", "identity_rank = 2") if modified else original)
    if modified:
        with pytest.raises(ValueError, match="Unexpected database schema"):
            upgrade_database(path, _recovery(tmp_path))
        assert current_revision(path) == UPGRADE_FROM
    else:
        upgrade_database(path, _recovery(tmp_path))
        assert current_revision(path) == "0005_note_titles"


def test_0004_notes_keep_content_and_revision(tmp_path: Path) -> None:
    path = _db(tmp_path)
    migrate_to(path, "0004_readme_translations")
    with closing(sqlite3.connect(path)) as db:
        db.execute("""INSERT INTO repositories
            (id,current_full_name,current_owner,current_name,current_url,
             identity_status,availability_status,created_at,updated_at)
            VALUES ('r','org/r','org','r','https://github.com/org/r','provisional','unknown',1,1)""")
        db.execute("""INSERT INTO repository_notes
            (id,repository_id,content,revision,created_at,updated_at)
            VALUES ('n','r','旧备注',3,10,15)""")
        db.commit()
    upgrade_database(path, _recovery(tmp_path))
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("""SELECT id,repository_id,title,content,revision,created_at,updated_at
            FROM repository_notes""").fetchone() == ("n", "r", "", "旧备注", 3, 10, 15)
