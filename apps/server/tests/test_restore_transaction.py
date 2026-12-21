import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from github_weekly.infrastructure.database.restore_storage import (
    RestoreStorage,
)
from github_weekly.infrastructure.database.restore_transaction import (
    RestoreTransaction,
)


def create_database(path: Path, value: str) -> None:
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

    storage = RestoreStorage(database, recovery)

    return database, candidate, storage


def test_restore_transaction_commit(restore_files):
    database, candidate, storage = restore_files
    transaction = RestoreTransaction(storage)

    transaction.install(candidate)

    assert read_value(database) == "incoming"
    assert read_value(storage.safety) == "original"
    assert storage.journal.exists()

    transaction.commit()

    assert read_value(database) == "incoming"
    assert not storage.journal.exists()
    assert not storage.safety.exists()
    assert not storage.staged.exists()


def test_restore_transaction_rollback(restore_files):
    database, candidate, storage = restore_files
    transaction = RestoreTransaction(storage)

    transaction.install(candidate)
    transaction.rollback()

    assert read_value(database) == "original"
    assert not storage.journal.exists()
    assert not storage.safety.exists()
    assert not storage.staged.exists()


def test_restore_transaction_prepare_failure(
    restore_files, monkeypatch
):
    database, candidate, storage = restore_files
    transaction = RestoreTransaction(storage)

    def fail_prepare(path):
        storage._record("preparing")
        raise OSError("simulated prepare failure")

    monkeypatch.setattr(
        storage, "prepare", fail_prepare
    )

    with pytest.raises(OSError):
        transaction.install(candidate)

    transaction.rollback()

    assert read_value(database) == "original"
    assert not storage.journal.exists()


def test_restore_transaction_install_failure(
    restore_files, monkeypatch
):
    database, candidate, storage = restore_files
    transaction = RestoreTransaction(storage)

    original_install = storage.install

    def fail_install():
        original_install()
        raise OSError("simulated install failure")

    monkeypatch.setattr(
        storage, "install", fail_install
    )

    with pytest.raises(OSError):
        transaction.install(candidate)

    assert read_value(database) == "incoming"

    transaction.rollback()

    assert read_value(database) == "original"
    assert not storage.journal.exists()


def test_restore_transaction_rollback_failure(
    restore_files, monkeypatch
):
    database, candidate, storage = restore_files
    transaction = RestoreTransaction(storage)

    transaction.install(candidate)

    def fail_rollback():
        raise OSError("simulated rollback failure")

    monkeypatch.setattr(
        storage, "rollback", fail_rollback
    )

    with pytest.raises(OSError):
        transaction.rollback()

    assert transaction.started
    assert storage.journal.exists()
    assert storage.safety.exists()
    assert read_value(database) == "incoming"


def test_restore_rejects_existing_journal(
    restore_files
):
    database, candidate, storage = restore_files

    storage._record("preparing")

    transaction = RestoreTransaction(storage)

    with pytest.raises(
        RuntimeError,
        match="Unresolved restore artifacts",
    ):
        transaction.install(candidate)

    assert not transaction.started
    assert read_value(database) == "original"
    assert storage.journal.exists()


def test_restore_rejects_commit_before_install(
    restore_files
):
    _, _, storage = restore_files
    transaction = RestoreTransaction(storage)

    with pytest.raises(
        RuntimeError,
        match="Restore not started",
    ):
        transaction.commit()
