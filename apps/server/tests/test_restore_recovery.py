import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from github_weekly.infrastructure.database.restore_storage import (
    RestoreStorage,
)


def create_database(
    path: Path,
    value: str,
) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.execute(
            "CREATE TABLE example(value TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO example VALUES (?)",
            (value,),
        )
        db.commit()


def read_value(path: Path) -> str:
    with closing(sqlite3.connect(path)) as db:
        return str(
            db.execute(
                "SELECT value FROM example"
            ).fetchone()[0]
        )


@pytest.fixture
def restore_files(tmp_path):
    database = tmp_path / "current.sqlite3"
    candidate = tmp_path / "candidate.sqlite3"
    recovery = tmp_path / "recovery"
    recovery.mkdir()

    create_database(database, "original")
    create_database(candidate, "incoming")

    return (
        database,
        candidate,
        RestoreStorage(database, recovery),
    )


@pytest.mark.parametrize(
    ("phase", "expected"),
    [
        ("preparing", "original"),
        ("prepared", "original"),
        ("replacing", "original"),
        ("installed", "original"),
        ("rolling_back", "original"),
        ("rolled_back", "original"),
        ("finalized", "incoming"),
    ],
)
def test_recover_each_journal_phase(
    restore_files,
    phase,
    expected,
):
    database, candidate, storage = restore_files

    if phase == "preparing":
        storage._record("preparing")

    elif phase == "prepared":
        storage.prepare(candidate)

    elif phase == "replacing":
        storage.prepare(candidate)
        storage._record("replacing")

        # 模拟文件已替换但 installed 日志尚未写入。
        storage._replace(storage.staged)

    else:
        storage.prepare(candidate)
        storage.install()

        if phase == "rolling_back":
            storage._record("rolling_back")

        elif phase == "rolled_back":
            storage.rollback()

        elif phase == "finalized":
            storage._record("finalized")

    # 使用新的实例模拟进程重新启动。
    restarted = RestoreStorage(
        database,
        storage.recovery,
    )

    restarted.recover_at_startup()

    assert read_value(database) == expected

    assert not restarted.journal.exists()
    assert not restarted.safety.exists()
    assert not restarted.staged.exists()

    # 验证重复启动的幂等性。
    restarted.recover_at_startup()

    assert read_value(database) == expected


def test_rejects_unknown_journal_phase(
    restore_files,
):
    database, _, storage = restore_files

    storage._record("unknown_phase")

    with pytest.raises(
        RuntimeError,
        match="Unknown restore journal phase",
    ):
        storage.recover_at_startup()

    assert storage.journal.exists()
    assert read_value(database) == "original"


def test_rejects_corrupted_safety_database(
    restore_files,
):
    database, candidate, storage = restore_files

    storage.prepare(candidate)
    storage.install()

    storage.safety.write_bytes(
        b"invalid sqlite database"
    )

    with pytest.raises(sqlite3.DatabaseError):
        storage.recover_at_startup()

    assert storage.journal.exists()
    assert storage.safety.exists()
    assert read_value(database) == "incoming"


def test_rejects_untracked_recovery_artifacts(
    restore_files,
):
    database, _, storage = restore_files

    create_database(storage.safety, "unknown")

    with pytest.raises(
        RuntimeError,
        match="Untracked restore artifacts",
    ):
        storage.recover_at_startup()

    assert storage.safety.exists()
    assert read_value(database) == "original"


def test_recovers_finalized_partial_cleanup(
    restore_files,
):
    database, candidate, storage = restore_files

    storage.prepare(candidate)
    storage.install()
    storage._record("finalized")

    # 模拟提交后安全副本已经删除，
    # 但恢复日志尚未清理时进程退出。
    storage.safety.unlink()

    storage.recover_at_startup()

    assert read_value(database) == "incoming"
    assert not storage.journal.exists()
    assert not storage.staged.exists()
