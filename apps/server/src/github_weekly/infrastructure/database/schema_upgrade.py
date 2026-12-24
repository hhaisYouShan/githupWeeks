"""受控的旧版数据库 Schema 升级。

只允许已验证的 0002、0003、0004 升级到当前版本。
全新数据库仍使用 migrate_new 迁移到 head。
已为最新版本时跳过；未知版本一律拒绝。

升级在隔离候选副本中执行，使用独立的迁移日志
（与用户主动恢复的日志分离），失败时保留可打开的
原库，崩溃后下次启动可恢复。
"""

import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from .schema_validation import read_schema, trusted_schema_for
from .verification import SCHEMA_REVISION

UPGRADE_FROM = "0002_effective_items"


def current_revision(path: Path) -> str:
    with closing(
        sqlite3.connect(
            path.resolve().as_uri() + "?mode=ro",
            uri=True,
        )
    ) as db:
        rows = db.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchall()
        if len(rows) != 1:
            raise RuntimeError(
                "Unsupported database schema revision"
            )
        return rows[0][0]


def _integrity(path: Path) -> None:
    with closing(
        sqlite3.connect(
            path.resolve().as_uri() + "?mode=ro",
            uri=True,
        )
    ) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("Database integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise RuntimeError("Database foreign key check failed")


def _verify_schema(path: Path, revision: str) -> None:
    with closing(
        sqlite3.connect(
            path.resolve().as_uri() + "?mode=ro&immutable=1",
            uri=True,
        )
    ) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if read_schema(db) != trusted_schema_for(revision):
            raise ValueError(
                "Unexpected database schema definition"
            )


class SchemaUpgradeStorage:
    """独立的迁移日志，避免与用户主动恢复混淆。"""

    def __init__(self, database: Path, recovery: Path) -> None:
        self.database = database
        self.recovery = recovery
        self.journal = recovery / "migrate-journal.json"
        self.safety = recovery / "migrate-safety.sqlite3"
        self.staged = recovery / "migrate-staged.sqlite3"

    def _record(self, phase: str) -> None:
        temporary = self.journal.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump({"version": 1, "phase": phase}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.journal)

    def prepare(self, candidate: Path) -> None:
        if any(
            p.exists()
            for p in (self.journal, self.safety, self.staged)
        ):
            raise RuntimeError("Unresolved migration artifacts")
        self._record("preparing")
        try:
            with closing(
                sqlite3.connect(
                    self.database.resolve().as_uri() + "?mode=ro",
                    uri=True,
                )
            ) as source:
                with closing(sqlite3.connect(self.safety)) as target:
                    source.backup(target)
                    target.execute("PRAGMA journal_mode=DELETE")
            _integrity(self.safety)
            shutil.copyfile(candidate, self.staged)
            _integrity(self.staged)
            self._record("prepared")
        except BaseException:
            raise

    def install(self) -> None:
        if (
            not self.journal.exists()
            or not self.safety.exists()
            or not self.staged.exists()
        ):
            raise RuntimeError("Migration not prepared")
        self._record("replacing")
        for suffix in ("-wal", "-shm", "-journal"):
            Path(str(self.database) + suffix).unlink(missing_ok=True)
        os.replace(self.staged, self.database)
        _integrity(self.database)
        self._record("installed")

    def rollback(self) -> None:
        if not self.journal.exists():
            raise RuntimeError("No pending migration")
        _integrity(self.safety)
        self._record("rolling_back")
        shutil.copyfile(self.safety, self.staged)
        os.replace(self.staged, self.database)
        _integrity(self.database)
        self._record("rolled_back")

    def finish(self) -> None:
        state = json.loads(self.journal.read_text(encoding="utf-8"))
        if state.get("phase") not in ("installed", "rolled_back"):
            raise RuntimeError("Migration not finalized")
        self._record("finalized")
        for path in (self.safety, self.staged):
            path.unlink(missing_ok=True)
        self.journal.unlink()

    def recover_at_startup(self) -> None:
        if not self.journal.exists():
            if self.safety.exists() or self.staged.exists():
                raise RuntimeError("Untracked migration artifacts")
            return
        state = json.loads(self.journal.read_text(encoding="utf-8"))
        if state.get("version") != 1:
            raise RuntimeError("Unknown migration journal version")
        phase = state.get("phase")
        if phase in ("preparing", "prepared", "finalized", "rolled_back"):
            _integrity(self.database)
            self._record("finalized")
            for path in (self.safety, self.staged):
                path.unlink(missing_ok=True)
            self.journal.unlink()
        elif phase in ("replacing", "installed", "rolling_back"):
            self.rollback()
            self.finish()
        else:
            raise RuntimeError("Unknown migration journal phase")


def _migrate_candidate(candidate: Path, revision: str) -> None:
    from .initialize import migrate_to

    migrate_to(candidate, revision)


def upgrade_database(path: Path, recovery: Path) -> None:
    """受控升级 0002/0003/0004 → 0005；已是最新或未知版本按规则处理。"""
    revision = current_revision(path)

    if revision == SCHEMA_REVISION:
        return

    if revision not in (UPGRADE_FROM, "0003_repository_notes", "0004_readme_translations"):
        raise RuntimeError("Unsupported database schema revision")

    recovery.mkdir(parents=True, exist_ok=True)
    storage = SchemaUpgradeStorage(path, recovery)
    storage.recover_at_startup()

    # 崩溃恢复可能已回滚或完成，重新读取版本。
    revision = current_revision(path)
    if revision == SCHEMA_REVISION:
        return
    if revision not in (UPGRADE_FROM, "0003_repository_notes", "0004_readme_translations"):
        raise RuntimeError("Unsupported database schema revision")

    _integrity(path)
    _verify_schema(path, revision)

    candidate = path.with_name(path.name + ".upgrade-candidate")
    try:
        with closing(
            sqlite3.connect(
                path.resolve().as_uri() + "?mode=ro",
                uri=True,
            )
        ) as source:
            with closing(sqlite3.connect(candidate)) as target:
                source.backup(target)

        _migrate_candidate(candidate, SCHEMA_REVISION)
        _integrity(candidate)
        _verify_schema(candidate, SCHEMA_REVISION)

        storage.prepare(candidate)
        storage.install()
        storage.finish()
    finally:
        candidate.unlink(missing_ok=True)
