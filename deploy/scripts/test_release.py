"""No SSH, Docker or production files. Test real state and configuration updates."""

import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import weekly_release as w


class Releases(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        base = Path.cwd()
        for name in ["ROOT", "CONFIG", "STATE", "PENDING", "BACKUPS"]:
            self.mock(name, base if name == "ROOT" else base / name)
        w.CONFIG.write_text(f"WEB_VERSION=old\nAPI_VERSION=old\nDATA_DIR={base}\n")
        w.db_path().parent.mkdir()
        with sqlite3.connect(w.db_path()) as db:
            db.execute("create table alembic_version(version_num text)")
            db.execute("insert into alembic_version values ('0005')")
        for s in w.SERVICES:
            Path(f"github-weekly-{s}-new.tar.gz").touch()
        self.cmd = self.mock("cmd", return_value="0005")
        self.up = self.mock("compose", return_value="")
        self.health = self.mock("health")
        self.mock("inspect", side_effect=lambda tag: tag)
        self.state = w.baseline()

    def mock(self, name, *args, **kw):
        p = patch.object(w, name, *args, **kw)
        self.addCleanup(p.stop)
        return p.start()

    def test_drill(self):
        self.mock("backup", side_effect=AssertionError)
        self.mock("backup_report")
        w.drill(self.state, "1.0.1", "1.0.1")
        for s in w.SERVICES:
            self.assertTrue(self.state[s]["versions"]["1.0.0"]["protected"])
            self.assertEqual(self.state[s]["current"], "1.0.0")
        self.assertEqual(self.state["web"]["previous"], "1.0.1")
        self.assertEqual(len(self.state["history"]), 2)
        with self.assertRaises(RuntimeError):
            w.drill(self.state, "1.0.1", "1.0.1")

    def test_drill_no_confirmation(self):
        with self.assertRaises(RuntimeError):
            w.drill(self.state, "1.0.1", "-")
        self.up.assert_not_called()

    def test_api_drift_rolls_back(self):
        self.mock("api_identity", side_effect=["before", "after"])
        with self.assertRaisesRegex(RuntimeError, "后端实例"):
            w.drill(self.state, "1.0.1", "1.0.1")
        self.assertEqual(self.state["web"]["current"], "1.0.0")
        self.assertIn("WEB_VERSION=old", w.CONFIG.read_text())

    def test_independent(self):
        self.mock("backup", side_effect=AssertionError)
        w.release(self.state, "deploy-api", "1.2.0", ["api"])
        w.release(self.state, "rollback-api", "-", ["api"])
        self.assertEqual(self.state["api"]["current"], "1.0.0")
        self.assertIn("1.2.0", self.state["api"]["versions"])
        self.assertNotIn("web", self.up.call_args.args)
        self.assertEqual(w.revision(), "0005")

    def test_web_does_not_read_db(self):
        self.mock("revision", side_effect=AssertionError)
        w.release(self.state, "deploy-web", "1.2.0", ["web"])
        Path("github-weekly-web-new.tar.gz").rename("github-weekly-web-next.tar.gz")
        w.release(self.state, "deploy-web", "1.2.1", ["web"])
        w.release(self.state, "rollback-web", "1.2.0", ["web"])
        self.assertIn("WEB_VERSION=new", w.CONFIG.read_text())
        self.assertIn("API_VERSION=old", w.CONFIG.read_text())

    def test_mismatch(self):
        self.cmd.return_value = "0006"
        before = w.CONFIG.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "不兼容"):
            w.release(self.state, "deploy-all", "1.2.1", w.SERVICES)
        self.up.assert_not_called()
        self.assertEqual(before, w.CONFIG.read_bytes())

    def test_failure(self):
        before = w.CONFIG.read_bytes()
        self.up.side_effect = [RuntimeError("unhealthy"), "ok"]
        with self.assertRaisesRegex(RuntimeError, "unhealthy"):
            w.release(self.state, "deploy-all", "1.2.1", w.SERVICES)
        self.assertEqual(before, w.CONFIG.read_bytes())
        self.assertEqual(self.up.call_count, 2)
        self.assertFalse(w.PENDING.exists())

    def test_keep(self):
        block = {
            "versions": {str(i): {"protected": i == 1} for i in range(9)},
            "current": "0",
            "previous": "2",
        }
        self.assertEqual(w.expired(block), ["3"])

    def test_backup(self):
        w.backup()
        path = next(w.BACKUPS.glob("*.sqlite3"))
        with sqlite3.connect(path) as db:
            self.assertEqual(
                db.execute("select * from alembic_version").fetchall(), [("0005",)]
            )

    def test_pending(self):
        w.PENDING.touch()
        with self.assertRaisesRegex(RuntimeError, "上次发布"):
            w.main("deploy-web", "1.2.0", "web", "-")
        self.up.assert_not_called()

    def test_upgrade_needs_consent(self):
        w.record(self.state)
        with self.assertRaisesRegex(RuntimeError, "明确确认"):
            w.main("db-upgrade", "1.2.0", "api", "-")
        self.up.assert_not_called()


if __name__ == "__main__":
    unittest.main()
