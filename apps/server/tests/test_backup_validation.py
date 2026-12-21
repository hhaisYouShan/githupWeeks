import sqlite3
from collections.abc import Iterator
from contextlib import closing

import pytest

from github_weekly.infrastructure.database.backup_validation import (
    EXPECTED_HISTORY_TRIGGERS,
    validate_history_triggers,
)


@pytest.fixture
def history_database() -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(":memory:")) as db:
        for table in (
            "weekly_snapshots",
            "weekly_snapshot_items",
            "collection_raw_data",
            "task_events",
        ):
            db.execute(
                f"CREATE TABLE {table} "
                "(id INTEGER PRIMARY KEY)"
            )

        for _, sql in EXPECTED_HISTORY_TRIGGERS.values():
            db.execute(sql)

        yield db


def test_accepts_official_history_triggers(
    history_database: sqlite3.Connection,
):
    validate_history_triggers(history_database)


def test_rejects_unknown_trigger(
    history_database: sqlite3.Connection,
):
    history_database.execute(
        """
        CREATE TRIGGER unexpected_trigger
        AFTER INSERT ON weekly_snapshots
        BEGIN SELECT 1; END
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected or missing database triggers",
    ):
        validate_history_triggers(history_database)


def test_rejects_missing_protection_trigger(
    history_database: sqlite3.Connection,
):
    history_database.execute(
        "DROP TRIGGER protect_weekly_snapshots_update"
    )

    with pytest.raises(
        ValueError,
        match="Unexpected or missing database triggers",
    ):
        validate_history_triggers(history_database)


def test_rejects_modified_trigger_body(
    history_database: sqlite3.Connection,
):
    history_database.execute(
        "DROP TRIGGER protect_weekly_snapshots_update"
    )

    history_database.execute(
        """
        CREATE TRIGGER protect_weekly_snapshots_update
        BEFORE UPDATE ON weekly_snapshots
        BEGIN SELECT 1; END
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database trigger definition",
    ):
        validate_history_triggers(history_database)


def test_rejects_modified_trigger_target(
    history_database: sqlite3.Connection,
):
    history_database.execute(
        "DROP TRIGGER protect_weekly_snapshots_update"
    )

    history_database.execute(
        """
        CREATE TRIGGER protect_weekly_snapshots_update
        BEFORE UPDATE ON task_events
        BEGIN SELECT RAISE(ABORT, 'immutable history'); END
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database trigger definition",
    ):
        validate_history_triggers(history_database)


def test_rejects_modified_trigger_operation(
    history_database: sqlite3.Connection,
):
    history_database.execute(
        "DROP TRIGGER protect_weekly_snapshots_update"
    )

    history_database.execute(
        """
        CREATE TRIGGER protect_weekly_snapshots_update
        BEFORE INSERT ON weekly_snapshots
        BEGIN SELECT RAISE(ABORT, 'immutable history'); END
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database trigger definition",
    ):
        validate_history_triggers(history_database)


def test_protection_remains_effective(
    history_database: sqlite3.Connection,
):
    validate_history_triggers(history_database)

    history_database.execute(
        "INSERT INTO weekly_snapshots VALUES (1)"
    )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="immutable history",
    ):
        history_database.execute(
            "UPDATE weekly_snapshots SET id = 2"
        )

    with pytest.raises(
        sqlite3.IntegrityError,
        match="immutable history",
    ):
        history_database.execute(
            "DELETE FROM weekly_snapshots"
        )
