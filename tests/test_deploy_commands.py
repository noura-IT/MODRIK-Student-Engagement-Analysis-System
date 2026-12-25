import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from modrik import backup, cli

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def make(folder: Path, name: str, age_days: float):
    p = folder / name
    p.write_bytes(b"x")
    Path(str(p) + ".json").write_text("{}")
    t = (NOW - timedelta(days=age_days)).timestamp()
    os.utime(p, (t, t))
    return p


class PruneTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="modrik_prune_"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_old_backups_are_removed_but_the_newest_are_always_kept(self):
        safety = make(self.dir, "modrik-pre-restore-20260101-000000.db", 300)    # safety copies are never touched
        for age in (0.5, 1, 2, 10, 20, 40):
            d = NOW - timedelta(days=age)
            make(self.dir, f"modrik-backup-{d.strftime('%Y%m%d-%H%M%S')}.db", age)
        out = backup.prune_backups(self.dir, keep_days=7, keep_min=3, now=NOW)
        self.assertEqual(len(out["kept"]), 3); self.assertEqual(len(out["removed"]), 3)      # 10, 20 and 40 days old go
        self.assertTrue(safety.exists())
        self.assertEqual([p for p in self.dir.glob("*.db.json") if not p.name.startswith("modrik-pre")].__len__(), 3)   # manifests follow
        out = backup.prune_backups(self.dir, keep_days=1, keep_min=2, now=NOW)               # still keeps the newest two
        self.assertEqual(len(out["kept"]), 2)
        with self.assertRaises(backup.BackupError):
            backup.prune_backups(self.dir, keep_days=0)

    def test_newest_backup_age(self):
        self.assertIsNone(backup.newest_backup(self.dir))
        make(self.dir, "modrik-backup-20261130-000000.db", 1.5)
        self.assertEqual(backup.newest_backup(self.dir, now=NOW)["age_hours"], 36.0)


class StatusCommandTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="modrik_status_"))
        self.db = self.dir / "s.db"
        self.old = {k: os.environ.get(k) for k in ("MODRIK_DATABASE_URL", "MODRIK_ENV", "MODRIK_AUTH_MODE")}
        os.environ.update(MODRIK_DATABASE_URL="sqlite:///" + self.db.as_posix(), MODRIK_ENV="test")
        os.environ.pop("MODRIK_AUTH_MODE", None)

    def tearDown(self):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_status_reports_each_problem_and_goes_green_when_fixed(self):
        code, out, _ = self.run_cli("status")
        self.assertEqual(code, 1); self.assertIn("database file not found", json.loads(out)["problems"][0])
        cli.init_db()
        code, out, _ = self.run_cli("status")
        r = json.loads(out)
        self.assertEqual(code, 1); self.assertEqual(r["problems"], ["no backup found"])         # database fine, no backup yet
        self.assertEqual(r["schema_revision"], r["schema_head"]); self.assertEqual(r["integrity"], "ok")
        self.assertEqual(self.run_cli("backup")[0], 0)
        code, out, _ = self.run_cli("status")
        self.assertEqual((code, json.loads(out)["problems"]), (0, []))
        self.assertEqual(self.run_cli("status", "--max-backup-age-hours=-1")[0], 1)            # a backup older than the limit is a problem

    def test_prune_command(self):
        self.run_cli("init-db"); self.assertEqual(self.run_cli("backup")[0], 0)
        code, out, _ = self.run_cli("prune-backups", "--keep-days", "30")
        self.assertEqual(code, 0); self.assertEqual(len(json.loads(out)["kept"]), 1)
        self.assertEqual(self.run_cli("prune-backups", "--keep-days", "0")[0], 1)

