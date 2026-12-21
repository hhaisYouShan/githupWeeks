import json
import pytest
import sqlite3
from contextlib import closing
from hashlib import sha256
from zipfile import ZipFile

from github_weekly.api.backup import _build_export


def test_export_preserves_committed_wal_data_and_removes_references(tmp_path):
    source = tmp_path / "source.sqlite3"
    output = tmp_path / "export"
    output.mkdir()
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("""
            CREATE TABLE alembic_version(version_num TEXT);
            INSERT INTO alembic_version VALUES ('test');
            CREATE TABLE ai_model_configs(secret_ref TEXT);
            INSERT INTO ai_model_configs VALUES ('model-reference');
            CREATE TABLE app_settings(key TEXT, value_json TEXT);
            INSERT INTO app_settings VALUES
                ('github_settings', '{"secret_ref":"github-reference","other":true}');
            CREATE TABLE example(value TEXT);
        """)
        db.commit()
        db.execute("INSERT INTO example VALUES ('committed')")
        db.commit()
        archive = _build_export(source, output)
        assert db.execute("SELECT secret_ref FROM ai_model_configs").fetchone() == (
            "model-reference",
        )
        with ZipFile(archive) as package:
            assert set(package.namelist()) == {"manifest.json", "database.sqlite3"}
            assert package.testzip() is None
            manifest = json.loads(package.read("manifest.json"))
            payload = package.read("database.sqlite3")
        assert manifest["sha256"] == sha256(payload).hexdigest()
        assert manifest["size_bytes"] == len(payload)
        restored = tmp_path / "exported.sqlite3"
        restored.write_bytes(payload)
        with closing(sqlite3.connect(restored)) as copy:
            assert copy.execute("SELECT value FROM example").fetchone() == ("committed",)
            assert copy.execute("SELECT secret_ref FROM ai_model_configs").fetchone() == (None,)
            value = copy.execute("SELECT value_json FROM app_settings").fetchone()[0]
            assert json.loads(value) == {"other": True}
            assert copy.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


@pytest.mark.asyncio
async def test_export_response_cleans_on_send_failure(tmp_path):
    import tempfile

    import pytest

    from github_weekly.api.backup import ExportResponse

    temporary = tempfile.TemporaryDirectory(dir=tmp_path)
    from pathlib import Path

    directory = Path(temporary.name)
    archive = directory / "backup.zip"
    archive.write_bytes(b"test")
    response = ExportResponse(archive, temporary)

    async def receive():
        return {"type": "http.disconnect"}

    async def send(message):
        raise OSError("simulated disconnect")

    with pytest.raises(OSError):
        await response(
            {"type": "http", "method": "GET", "headers": [], "extensions": {}},
            receive,
            send,
        )
    assert not directory.exists()
