"""离线恢复文件事务。调用者必须持有实例锁并排空所有数据库使用者。"""

import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _sync_file(path: Path) -> None:
    with path.open("rb") as stream:
        os.fsync(stream.fileno())


def _verify(path: Path) -> None:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity check failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("Database foreign key check failed")


class RestoreStorage:
    """日志存在即禁止正常启动，直至完成恢复或安全回滚。"""

    def __init__(self, database: Path, recovery: Path) -> None:
        self.database = database
        self.recovery = recovery
        self.journal = recovery / "restore-journal.json"
        self.safety = recovery / "restore-safety.sqlite3"
        self.staged = database.with_name("restore-staged.sqlite3")

    def _record(self, phase: str) -> None:
        temporary = self.journal.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump({"version": 1, "phase": phase}, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.journal)
        _sync_directory(self.recovery)

    def prepare(self, candidate: Path) -> None:
        """创建内部安全快照；不清除凭证引用，以便原样回滚。"""
        if any(p.exists() for p in (self.journal, self.safety, self.staged)):
            raise RuntimeError("Unresolved restore artifacts")
        _verify(candidate)
        current_size = sum(
            p.stat().st_size for p in (
                self.database, Path(str(self.database) + "-wal")
            ) if p.exists()
        )
        incoming = candidate.stat().st_size
        reserve = 64 * 1024**2
        if self.database.parent.stat().st_dev == self.recovery.stat().st_dev:
            if shutil.disk_usage(self.recovery).free < current_size + 2 * incoming + reserve:
                raise OSError("Insufficient restore disk space")
        elif (
            shutil.disk_usage(self.recovery).free < current_size + reserve
            or shutil.disk_usage(self.database.parent).free < 2 * incoming + reserve
        ):
            raise OSError("Insufficient restore disk space")
        self._record("preparing")
        try:
            with closing(sqlite3.connect(self.database.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                with closing(sqlite3.connect(self.safety)) as target:
                    source.backup(target)
                    target.execute("PRAGMA journal_mode=DELETE")
            _verify(self.safety)
            _sync_file(self.safety)
            _sync_directory(self.recovery)
            shutil.copyfile(candidate, self.staged)
            _verify(self.staged)
            _sync_file(self.staged)
            _sync_directory(self.database.parent)
            self._record("prepared")
        except BaseException:
            # preparing 阶段从未修改原库；保留日志供启动恢复。
            raise

    def _replace(self, source: Path) -> None:
        # 仅在所有连接已关闭后调用；旧 WAL 不得应用到新库。
        for suffix in ("-wal", "-shm", "-journal"):
            Path(str(self.database) + suffix).unlink(missing_ok=True)
        os.replace(source, self.database)
        _sync_directory(self.database.parent)
        _verify(self.database)

    def install(self) -> None:
        if not self.journal.exists() or not self.safety.exists() or not self.staged.exists():
            raise RuntimeError("Restore not prepared")
        self._record("replacing")
        self._replace(self.staged)
        self._record("installed")

    def rollback(self) -> None:
        """回滚可重试，安全快照保留至恢复日志持久化清除。"""
        if not self.journal.exists():
            raise RuntimeError("No pending restore")
        _verify(self.safety)
        self._record("rolling_back")
        shutil.copyfile(self.safety, self.staged)
        _sync_file(self.staged)
        self._replace(self.staged)
        self._record("rolled_back")

    def finish(self) -> None:
        """仅在上层数据库及服务验证通过后调用。"""
        state = json.loads(self.journal.read_text(encoding="utf-8"))
        if state.get("phase") not in ("installed", "rolled_back"):
            raise RuntimeError("Restore not finalized")
        self._record("finalized")
        self._cleanup_finalized()

    def _cleanup_finalized(self) -> None:
        self.safety.unlink(missing_ok=True)
        self.staged.unlink(missing_ok=True)
        _sync_directory(self.recovery)
        _sync_directory(self.database.parent)
        self.journal.unlink()
        _sync_directory(self.recovery)

    def recover_at_startup(self) -> None:
        """实例锁内、打开数据库之前执行；未知阶段保持维护。"""
        if not self.journal.exists():
            if self.safety.exists() or self.staged.exists():
                raise RuntimeError("Untracked restore artifacts")
            return
        state = json.loads(self.journal.read_text(encoding="utf-8"))
        if state.get("version") != 1:
            raise RuntimeError("Unknown restore journal version")
        phase = state.get("phase")
        if phase in ("preparing", "prepared", "finalized", "rolled_back"):
            _verify(self.database)
            self._record("finalized")
            self._cleanup_finalized()
        elif phase in ("replacing", "installed", "rolling_back"):
            self.rollback()
            self.finish()
        else:
            raise RuntimeError("Unknown restore journal phase")
