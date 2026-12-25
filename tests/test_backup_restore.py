import contextlib
import io
import json
import os
import sqlite3
import tempfile
import shutil
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from alembic import command
from sqlalchemy import select
from modrik import backup, cli
from modrik.db.models import Student, User
from modrik.security.principal import SYSTEM
from modrik.services import users as user_service
from .support import TempDB, seed_small

T0 = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)


@contextlib.contextmanager
def conn(path):
    """sqlite3 connections used as context managers do not close themselves; an open handle would lock the file on Windows."""
    c = sqlite3.connect(path)
    try:
        yield c
    finally:
        c.close()


class BackupRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tdb = TempDB()
        with self.tdb.session() as db:
            seed_small(db)
        con = sqlite3.connect(self.tdb.path)            # real installations are Alembic-managed: record the schema revision
        con.execute("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        con.execute("INSERT INTO alembic_version VALUES (?)", (backup.known_revisions()[1],))
        con.commit(); con.close()
        self.out = Path(tempfile.mkdtemp(prefix="modrik_bk_"))

    def tearDown(self):
        self.tdb.close()
        shutil.rmtree(self.out, ignore_errors=True)

    def edit(self, attendance=11.0, new_user="late_user"):
        with self.tdb.session() as db:
            db.get(Student, "S0006").attendance = attendance
            if new_user:
                user_service.create_user(db, SYSTEM, username=new_user, full_name="Late User", role="instructor")
            db.commit()

    def attendance(self):
        with self.tdb.session() as db:
            return db.get(Student, "S0006").attendance

    def usernames(self):
        with self.tdb.session() as db:
            return sorted(db.scalars(select(User.username)))

    def test_backup_creates_a_verified_file_with_manifest(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        p = Path(m["path"])
        self.assertEqual(p.name, "modrik-backup-20261120-100000.db"); self.assertTrue(p.exists()); self.assertTrue(Path(str(p) + ".json").exists())
        self.assertEqual(m["counts"]["students"], 6); self.assertEqual(m["counts"]["users"], 4); self.assertEqual(m["integrity"], "ok")
        self.assertEqual(m["sha256"], backup.sha256_file(p)); self.assertTrue(m["contains_password_hashes"])
        v = backup.verify_backup(p)
        self.assertTrue(v["ok"]); self.assertEqual(v["counts"], m["counts"])
        self.assertEqual([x.name for x in self.out.iterdir() if x.name.endswith(".tmp")], [])      # no temp files left behind
        again = backup.backup_database(self.tdb.url, self.out, now=T0)                            # same second: never overwrites
        self.assertEqual(Path(again["path"]).name, "modrik-backup-20261120-100000-2.db"); self.assertTrue(p.exists())
        self.assertTrue(backup.verify_backup(again["path"])["ok"])

    def test_backup_works_while_the_database_is_open_for_writing(self):
        with self.tdb.session() as db:
            db.get(Student, "S0001").attendance = 51.0       # an open, uncommitted write transaction elsewhere
            db.flush()
            m = backup.backup_database(self.tdb.url, self.out, now=T0)
            db.rollback()
        with conn(m["path"]) as con:
            self.assertEqual(con.execute("SELECT attendance FROM students WHERE student_id='S0001'").fetchone()[0], 52.0)   # committed state only

    def test_restore_round_trip_returns_to_the_backed_up_state(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        self.edit()
        self.assertEqual(self.attendance(), 11.0); self.assertIn("late_user", self.usernames())
        self.tdb.engine.dispose()                              # "stop the server": release the database file
        out = backup.restore_database(self.tdb.url, m["path"], safety_dir=self.out, now=T0 + timedelta(minutes=5))
        self.assertEqual(out["counts"]["users"], 4); self.assertIsNotNone(out["safety_backup"])
        self.assertEqual(self.attendance(), 70.0); self.assertNotIn("late_user", self.usernames())
        # the safety backup kept the state that was just replaced, so a restore is itself reversible
        with conn(out["safety_backup"]) as con:
            self.assertEqual(con.execute("SELECT attendance FROM students WHERE student_id='S0006'").fetchone()[0], 11.0)
        self.assertTrue(backup.verify_backup(out["safety_backup"])["ok"])
        self.tdb.engine.dispose()
        backup.restore_database(self.tdb.url, out["safety_backup"], safety_dir=self.out, now=T0 + timedelta(minutes=6))
        self.assertEqual(self.attendance(), 11.0)

    def test_restore_over_a_destroyed_database_keeps_the_old_file_and_recovers(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        self.tdb.engine.dispose()
        Path(self.tdb.path).write_bytes(os.urandom(4096))                   # the live file is garbage
        out = backup.restore_database(self.tdb.url, m["path"], safety_dir=self.out, now=T0 + timedelta(minutes=1))
        self.assertTrue(Path(out["safety_backup"]).exists() and "raw" in out["safety_backup"])     # the damaged file was kept, not lost
        self.assertEqual(backup.inspect_db(Path(self.tdb.path))["counts"]["students"], 6)

    def test_restore_into_a_missing_database_creates_it(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        new_url = "sqlite:///" + (self.out / "fresh" / "new.db").as_posix()
        out = backup.restore_database(new_url, m["path"], safety_dir=self.out)
        self.assertIsNone(out["safety_backup"])
        self.assertEqual(backup.inspect_db(self.out / "fresh" / "new.db")["counts"]["students"], 6)

    def test_tampered_backup_is_refused_and_live_data_untouched(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        self.edit()
        data = bytearray(Path(m["path"]).read_bytes()); data[len(data) // 2] ^= 0xFF
        Path(m["path"]).write_bytes(bytes(data))
        with self.assertRaisesRegex(backup.BackupError, "SHA-256"):
            backup.verify_backup(m["path"])
        with self.assertRaises(backup.BackupError):
            backup.restore_database(self.tdb.url, m["path"], safety_dir=self.out)
        self.assertEqual(self.attendance(), 11.0)

    def test_missing_or_altered_manifest_is_refused(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        mp = Path(m["path"] + ".json")
        good = json.loads(mp.read_text())
        mp.write_text(json.dumps({**good, "counts": {**good["counts"], "students": 7}}))
        with self.assertRaisesRegex(backup.BackupError, "manifest"):
            backup.verify_backup(m["path"])
        mp.unlink()
        with self.assertRaisesRegex(backup.BackupError, "manifest not found"):
            backup.verify_backup(m["path"])
        with self.assertRaises(backup.BackupError):
            backup.verify_backup(self.out / "nothing.db")

    def test_backup_from_a_newer_schema_is_refused(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        con = sqlite3.connect(m["path"]); con.execute("UPDATE alembic_version SET version_num='9999'"); con.commit(); con.close()
        mp = Path(m["path"] + ".json"); man = json.loads(mp.read_text())
        man.update(sha256=backup.sha256_file(m["path"]), schema_revision="9999"); mp.write_text(json.dumps(man))
        with self.assertRaisesRegex(backup.BackupError, "not known"):
            backup.verify_backup(m["path"])

    def test_restore_refuses_while_the_database_is_in_use(self):
        m = backup.backup_database(self.tdb.url, self.out, now=T0)
        self.edit()
        other = sqlite3.connect(self.tdb.path)
        other.execute("BEGIN IMMEDIATE")                      # another program is writing
        try:
            with self.assertRaisesRegex(backup.BackupError, "in use"):
                backup.restore_database(self.tdb.url, m["path"], safety_dir=self.out)
        finally:
            other.rollback(); other.close()
        self.assertEqual(self.attendance(), 11.0)             # untouched

    def test_only_sqlite_is_supported(self):
        for url in ("postgresql://u:p@localhost/modrik", "sqlite://"):
            with self.assertRaises(backup.BackupError):
                backup.backup_database(url, self.out)


class BackupCliTests(unittest.TestCase):
    """The commands an administrator actually runs, on a database built by the real migrations."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="modrik_cli_"))
        self.db = self.dir / "live.db"
        self.old = {k: os.environ.get(k) for k in ("MODRIK_DATABASE_URL", "MODRIK_ENV", "MODRIK_AUTH_MODE")}
        os.environ.update(MODRIK_DATABASE_URL="sqlite:///" + self.db.as_posix(), MODRIK_ENV="test")
        os.environ.pop("MODRIK_AUTH_MODE", None)
        cli.init_db()

    def tearDown(self):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def add_user(self, name):
        code, out, _ = self.run_cli("create-user", name, "instructor", "Some Person")
        self.assertEqual(code, 0, out)

    def users(self):
        with conn(self.db) as con:
            return sorted(r[0] for r in con.execute("SELECT username FROM users"))

    def test_backup_verify_restore_commands(self):
        self.add_user("before_backup")
        code, out, _ = self.run_cli("backup", "--out", str(self.dir / "bk"))
        self.assertEqual(code, 0); info = json.loads(out)
        self.assertEqual(info["counts"]["users"], 1)
        code, out, _ = self.run_cli("verify-backup", info["path"])
        self.assertEqual((code, json.loads(out)["ok"]), (0, True))
        self.add_user("after_backup")
        self.assertEqual(self.users(), ["after_backup", "before_backup"])
        code, out, err = self.run_cli("restore", info["path"])                  # no --yes: describes, changes nothing
        self.assertEqual(code, 2); self.assertIn("Nothing was changed", err); self.assertEqual(self.users(), ["after_backup", "before_backup"])
        code, out, err = self.run_cli("restore", info["path"], "--yes")
        self.assertEqual(code, 0, err); res = json.loads(out)
        self.assertEqual(self.users(), ["before_backup"]); self.assertTrue(Path(res["safety_backup"]).exists())
        code, _, err = self.run_cli("restore", str(self.dir / "missing.db"), "--yes")
        self.assertEqual(code, 1); self.assertIn("not found", err)

    def test_restoring_an_older_backup_upgrades_the_schema(self):
        old = self.dir / "old.db"
        os.environ["MODRIK_DATABASE_URL"] = "sqlite:///" + old.as_posix()
        command.upgrade(cli.alembic_config(), "0001")                            # a database from before authentication existed
        code, out, _ = self.run_cli("backup", "--out", str(self.dir / "bk"))
        self.assertEqual(code, 0); path = json.loads(out)["path"]
        self.assertEqual(json.loads(out)["schema_revision"], "0001")
        os.environ["MODRIK_DATABASE_URL"] = "sqlite:///" + self.db.as_posix()
        code, out, err = self.run_cli("restore", path, "--yes")
        self.assertEqual(code, 0, err); self.assertTrue(json.loads(out)["upgraded_to_head"])
        with conn(self.db) as con:
            _, head = backup.known_revisions()
            self.assertEqual(con.execute("SELECT version_num FROM alembic_version").fetchone()[0], head)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)     # a 0002 table now exists



