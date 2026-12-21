import sqlite3
from collections.abc import Iterator
from contextlib import closing

import pytest

from github_weekly.infrastructure.database.initialize import (
    migrate_new,
)
from github_weekly.infrastructure.database.schema_validation import (
    validate_schema,
)


@pytest.fixture
def migrated_database(
    tmp_path,
) -> Iterator[sqlite3.Connection]:
    path = tmp_path / "database.sqlite3"

    migrate_new(path)

    with closing(sqlite3.connect(path)) as db:
        yield db


def test_accepts_official_schema(
    migrated_database: sqlite3.Connection,
):
    validate_schema(migrated_database)


def test_rejects_extra_table(
    migrated_database: sqlite3.Connection,
):
    migrated_database.execute(
        "CREATE TABLE unexpected_table(id INTEGER)"
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database schema definition",
    ):
        validate_schema(migrated_database)


def test_rejects_extra_index(
    migrated_database: sqlite3.Connection,
):
    migrated_database.execute(
        """
        CREATE INDEX unexpected_index
        ON app_settings(key)
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database schema definition",
    ):
        validate_schema(migrated_database)


def test_rejects_modified_view(
    migrated_database: sqlite3.Connection,
):
    migrated_database.execute(
        "DROP VIEW effective_snapshot_items"
    )

    migrated_database.execute(
        """
        CREATE VIEW effective_snapshot_items
        AS SELECT 1 AS invalid_value
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database schema definition",
    ):
        validate_schema(migrated_database)


def test_rejects_missing_index(
    migrated_database: sqlite3.Connection,
):
    row = migrated_database.execute(
        """
        SELECT name
        FROM sqlite_schema
        WHERE type = 'index'
          AND sql IS NOT NULL
          AND name NOT LIKE 'sqlite_%'
        LIMIT 1
        """
    ).fetchone()

    assert row is not None

    name = str(row[0]).replace('"', '""')

    migrated_database.execute(
        f'DROP INDEX "{name}"'
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database schema definition",
    ):
        validate_schema(migrated_database)


def test_rejects_modified_table_definition(
    migrated_database: sqlite3.Connection,
):
    migrated_database.execute(
        """
        ALTER TABLE app_settings
        ADD COLUMN unexpected_value TEXT
        """
    )

    with pytest.raises(
        ValueError,
        match="Unexpected database schema definition",
    ):
        validate_schema(migrated_database)


def test_accepts_schema_after_vacuum(
    migrated_database: sqlite3.Connection,
):
    migrated_database.commit()
    migrated_database.execute("VACUUM")

    validate_schema(migrated_database)
