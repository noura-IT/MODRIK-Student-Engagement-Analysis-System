"""Database backup, verification and restore (SQLite).

A backup is a consistent copy made with SQLite's online backup API (safe while the server is running), plus a manifest
file next to it (`<name>.json`) holding the SHA-256, size, schema revision, row counts and creation time. A backup
contains everything in the database, including password hashes and personal fields: store it as confidentially as the
database itself.

Restore replaces the database file after verifying the backup (hash, integrity, foreign keys, schema revision known
to this program, counts equal to the manifest), after taking a safety backup of the current database, and only when
no other program is using it. For PostgreSQL deployments use pg_dump and pg_restore instead."""
import hashlib
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy.engine import make_url
from . import __version__

COUNT_TABLES = ("students", "users", "engagement_scores", "recommendations", "audit_log")
FORMAT = 1


class BackupError(Exception):
    """A backup, verification or restore step failed; the message says why and nothing was changed unless stated."""


def sqlite_path(url: str) -> Path:
    u = make_url(url)
    if u.get_backend_name() != "sqlite":
        raise BackupError("backup and restore commands support SQLite only; for PostgreSQL use pg_dump and pg_restore")
    if not u.database or u.database == ":memory:":
        raise BackupError("the database is not a file")
    return Path(u.database)


def default_dir(url: str) -> Path:
    """Backups live in a `backups` folder next to the database file (data/backups for a normal installation)."""
    return sqlite_path(url).parent / "backups"


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _connect_ro(path: Path):
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    return con


def inspect_db(path: Path) -> dict:
    """Read-only facts about a database file: schema revision, integrity, foreign-key violations, row counts."""
    try:
        con = _connect_ro(path)
    except sqlite3.Error as exc:
        raise BackupError(f"cannot open {path.name}: {exc}")
    try:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        rev = con.execute("SELECT version_num FROM alembic_version").fetchone()[0] if "alembic_version" in tables else None
        counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COUNT_TABLES if t in tables}
    except sqlite3.Error as exc:
        raise BackupError(f"{path.name} is not a readable MODRIK database: {exc}")
    finally:
        con.close()
    return {"integrity": integrity, "foreign_key_violations": len(fk), "schema_revision": rev, "counts": counts}


def known_revisions() -> tuple:
    from alembic.script import ScriptDirectory
    from .cli import alembic_config
    sd = ScriptDirectory.from_config(alembic_config())
    return {r.revision for r in sd.walk_revisions()}, sd.get_current_head()


def _copy_db(src: Path, dst: Path):
    s = _connect_ro(src)
    d = sqlite3.connect(dst)
    try:
        s.backup(d)
    finally:
        d.close(); s.close()


def backup_database(url: str, out_dir=None, now=None, label: str = "backup", require_clean: bool = True) -> dict:
    """require_clean=False keeps the copy even if the source fails its integrity or foreign-key checks (used for the
    safety copy made before a restore, because a damaged database is exactly when you need the old state preserved)."""
    src = sqlite_path(url)
    if not src.exists():
        raise BackupError(f"database file not found: {src}")
    out = Path(out_dir) if out_dir else default_dir(url)
    out.mkdir(parents=True, exist_ok=True)
    now = now or datetime.now(timezone.utc)
    stem = f"modrik-{label}-{now.strftime('%Y%m%d-%H%M%S')}"
    name, n = f"{stem}.db", 1
    while (out / name).exists():            # never overwrite an existing backup
        n += 1
        name = f"{stem}-{n}.db"
    final = out / name
    fd, tmp = tempfile.mkstemp(prefix=".modrik-backup-", suffix=".tmp", dir=out)
    os.close(fd)
    tmp = Path(tmp)
    try:
        _copy_db(src, tmp)
        facts = inspect_db(tmp)
        if require_clean and (facts["integrity"] != "ok" or facts["foreign_key_violations"]):
            raise BackupError(f"the source database failed its integrity check ({facts['integrity']}, {facts['foreign_key_violations']} foreign-key problems); no backup was kept")
        os.replace(tmp, final)
    finally:
        if tmp.exists():
            tmp.unlink()
    manifest = {"format": FORMAT, "file": name, "created_at": now.isoformat(), "app_version": __version__, "kind": label,
                "sha256": sha256_file(final), "size_bytes": final.stat().st_size, "schema_revision": facts["schema_revision"],
                "counts": facts["counts"], "integrity": facts["integrity"], "foreign_key_violations": facts["foreign_key_violations"],
                "contains_password_hashes": True}
    Path(str(final) + ".json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return {**manifest, "path": str(final)}


def _backups_in(folder: Path, kind: str = "backup") -> list:
    """Backup files of one kind in a folder, newest first (by the time recorded in the file name, then modification time)."""
    files = [p for p in folder.glob(f"modrik-{kind}-*.db") if p.is_file()]
    return sorted(files, key=lambda p: (p.stem, p.stat().st_mtime), reverse=True)


def newest_backup(folder, now=None):
    folder = Path(folder)
    if not folder.is_dir():
        return None
    files = _backups_in(folder)
    if not files:
        return None
    now = now or datetime.now(timezone.utc)
    p = files[0]
    age = now - datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)
    return {"file": p.name, "age_hours": round(age.total_seconds() / 3600, 1)}


def prune_backups(folder, keep_days: int, keep_min: int = 3, now=None) -> dict:
    """Delete regular backups (and their manifests) older than keep_days, but never the newest `keep_min`, and never
    pre-restore safety copies. Returns what was kept and removed."""
    if keep_days < 1 or keep_min < 1:
        raise BackupError("keep_days and keep_min must be at least 1")
    folder = Path(folder)
    now = now or datetime.now(timezone.utc)
    files = _backups_in(folder)
    removed, kept = [], []
    for i, p in enumerate(files):
        age_days = (now - datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)).total_seconds() / 86400
        if i >= keep_min and age_days > keep_days:
            p.unlink()
            m = Path(str(p) + ".json")
            if m.exists():
                m.unlink()
            removed.append(p.name)
        else:
            kept.append(p.name)
    return {"kept": kept, "removed": removed}


def verify_backup(backup_path) -> dict:
    p = Path(backup_path)
    if not p.is_file():
        raise BackupError(f"backup file not found: {p}")
    mpath = Path(str(p) + ".json")
    if not mpath.is_file():
        raise BackupError(f"manifest not found ({mpath.name}); a backup without its manifest cannot be verified")
    try:
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
    except ValueError:
        raise BackupError("the manifest is not valid JSON")
    if manifest.get("format") != FORMAT:
        raise BackupError(f"unsupported backup format {manifest.get('format')!r}")
    if sha256_file(p) != str(manifest.get("sha256", "")).upper():
        raise BackupError("the backup file does not match its recorded SHA-256 (it was changed or damaged)")
    facts = inspect_db(p)
    if facts["integrity"] != "ok":
        raise BackupError(f"the backup fails SQLite's integrity check: {facts['integrity']}")
    if facts["foreign_key_violations"]:
        raise BackupError(f"the backup has {facts['foreign_key_violations']} foreign-key violations")
    revisions, head = known_revisions()
    if facts["schema_revision"] not in revisions:
        raise BackupError(f"the backup's schema revision {facts['schema_revision']!r} is not known to this version of MODRIK (it may be newer); update MODRIK first")
    if facts["counts"] != manifest.get("counts") or facts["schema_revision"] != manifest.get("schema_revision"):
        raise BackupError("the backup's contents do not match its manifest")
    return {"ok": True, "file": p.name, "schema_revision": facts["schema_revision"], "current_head": head,
            "needs_upgrade": facts["schema_revision"] != head, "counts": facts["counts"], "created_at": manifest.get("created_at"),
            "sha256": manifest["sha256"]}


def _assert_not_in_use(target: Path):
    con = sqlite3.connect(target, timeout=0.5)
    try:
        con.execute("BEGIN EXCLUSIVE")
        con.execute("ROLLBACK")
    except sqlite3.OperationalError:
        raise BackupError("the database is in use by another program; stop the MODRIK server and try again. Nothing was changed")
    except sqlite3.DatabaseError:
        pass          # the file is damaged ("not a database"): that is what a restore is for, and it is not locked by anyone
    finally:
        con.close()


def restore_database(url: str, backup_path, safety_dir=None, now=None) -> dict:
    target = sqlite_path(url)
    info = verify_backup(backup_path)                               # refuses anything not fully verified
    safety = None
    if target.exists():
        _assert_not_in_use(target)
        try:
            safety = backup_database(url, safety_dir or default_dir(url), now=now, label="pre-restore", require_clean=False)
        except (BackupError, sqlite3.Error):
            # too damaged for the backup API: keep the raw file so the old state is never lost
            import shutil
            raw = Path(safety_dir or default_dir(url)); raw.mkdir(parents=True, exist_ok=True)
            dest = raw / f"modrik-pre-restore-raw-{(now or datetime.now(timezone.utc)).strftime('%Y%m%d-%H%M%S')}.db"
            shutil.copy2(target, dest)
            safety = {"path": str(dest)}
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".modrik-restore-", suffix=".tmp", dir=target.parent)
    os.close(fd)
    tmp = Path(tmp)
    try:
        _copy_db(Path(backup_path), tmp)
        facts = inspect_db(tmp)
        if facts["integrity"] != "ok" or facts["counts"] != info["counts"]:
            raise BackupError("the restored copy did not verify; the live database was not touched")
        try:
            os.replace(tmp, target)
        except PermissionError:
            raise BackupError("the database file is locked by another program; stop the MODRIK server and try again. Nothing was changed")
        for ext in ("-wal", "-shm", "-journal"):
            side = Path(str(target) + ext)
            if side.exists():
                side.unlink()
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"restored_from": Path(backup_path).name, "database": str(target), "schema_revision": info["schema_revision"],
            "needs_upgrade": info["needs_upgrade"], "counts": info["counts"],
            "safety_backup": safety["path"] if safety else None}


