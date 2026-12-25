"""Command line for administration tasks that run as the system actor.

    python -m modrik.cli init-db                       create or upgrade the schema (Alembic) and seed configuration + permissions
    python -m modrik.cli import-dataset <csv path>     one-time import of the primary dataset (verifies its SHA-256)
    python -m modrik.cli recompute                     recompute scores, levels and recommendations for all students
    python -m modrik.cli create-user <username> <role> "<full name>" [--department <id>]
    python -m modrik.cli serve [--port 8000]           run the API server (uvicorn)
"""
import argparse
import json
import sys
from pathlib import Path
from alembic import command
from alembic.config import Config
from .config import get_settings, ROOT, DATASET_SHA256
from .db.session import make_engine, make_session_factory
from .security.principal import SYSTEM


def alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "modrik" / "db" / "migrations"))
    return cfg


def init_db(settings=None):
    settings = settings or get_settings()
    if settings.database_url.startswith("sqlite:///"):
        Path(settings.database_url.replace("sqlite:///", "", 1)).parent.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(), "head")
    from .services.seed import ensure_seed
    engine = make_engine(settings.database_url)
    with make_session_factory(engine)() as db:
        out = ensure_seed(db)
        db.commit()
    engine.dispose()
    return out


def _status(settings, backup_dir, max_age_hours) -> int:
    """Read-only report used by the deployment scripts. Exit code 0 only if the database exists, is at the current schema,
    passes SQLite's checks, and a recent backup exists."""
    from . import backup as bkp
    problems = []
    report = {"environment": settings.env, "auth_mode": settings.auth_mode}
    try:
        path = bkp.sqlite_path(settings.database_url)
    except bkp.BackupError as exc:
        print(json.dumps({**report, "error": str(exc)}, indent=2)); return 1
    report["database"] = str(path)
    if not path.exists():
        problems.append("database file not found (run init-db)")
    else:
        facts = bkp.inspect_db(path)
        _, head = bkp.known_revisions()
        report.update(schema_revision=facts["schema_revision"], schema_head=head, counts=facts["counts"],
                      integrity=facts["integrity"], foreign_key_violations=facts["foreign_key_violations"], size_mb=round(path.stat().st_size / 1048576, 1))
        if facts["schema_revision"] != head:
            problems.append(f"schema is at {facts['schema_revision']}, expected {head} (run init-db)")
        if facts["integrity"] != "ok" or facts["foreign_key_violations"]:
            problems.append("database integrity check failed")
    folder = Path(backup_dir) if backup_dir else bkp.default_dir(settings.database_url)
    nb = bkp.newest_backup(folder)
    report["backup_folder"] = str(folder); report["newest_backup"] = nb
    if nb is None:
        problems.append("no backup found")
    elif nb["age_hours"] > max_age_hours:
        problems.append(f"newest backup is {nb['age_hours']} hours old (limit {max_age_hours})")
    report["problems"] = problems
    print(json.dumps(report, indent=2))
    return 0 if not problems else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="modrik")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db")
    imp = sub.add_parser("import-dataset"); imp.add_argument("path"); imp.add_argument("--sha256", default=DATASET_SHA256)
    sub.add_parser("recompute")
    cu = sub.add_parser("create-user"); cu.add_argument("username"); cu.add_argument("role"); cu.add_argument("full_name")
    cu.add_argument("--department", type=int, default=None); cu.add_argument("--email", default=None)
    sv = sub.add_parser("serve"); sv.add_argument("--host", default="127.0.0.1"); sv.add_argument("--port", type=int, default=8000)
    bk = sub.add_parser("backup"); bk.add_argument("--out", default=None, help="folder for the backup (default data/backups)")
    vb = sub.add_parser("verify-backup"); vb.add_argument("file")
    rs = sub.add_parser("restore"); rs.add_argument("file"); rs.add_argument("--yes", action="store_true", help="really replace the database")
    pb = sub.add_parser("prune-backups"); pb.add_argument("--dir", default=None); pb.add_argument("--keep-days", type=int, required=True)
    pb.add_argument("--keep-min", type=int, default=3, help="always keep at least this many newest backups (default 3)")
    st = sub.add_parser("status", help="read-only health report; exit code 0 when healthy"); st.add_argument("--backup-dir", default=None)
    st.add_argument("--max-backup-age-hours", type=float, default=36.0)
    a = p.parse_args(argv)
    settings = get_settings()

    if a.cmd == "status":
        return _status(settings, a.backup_dir, a.max_backup_age_hours)
    if a.cmd == "prune-backups":
        from . import backup as bkp
        try:
            folder = a.dir or bkp.default_dir(settings.database_url)
            print(json.dumps(bkp.prune_backups(folder, a.keep_days, a.keep_min), indent=2))
            return 0
        except bkp.BackupError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    if a.cmd in ("backup", "verify-backup", "restore"):
        from . import backup as bkp
        try:
            if a.cmd == "backup":
                m = bkp.backup_database(settings.database_url, a.out)
                print(json.dumps({k: m[k] for k in ("path", "sha256", "size_bytes", "schema_revision", "counts", "created_at")}, indent=2))
            elif a.cmd == "verify-backup":
                print(json.dumps(bkp.verify_backup(a.file), indent=2))
            else:
                info = bkp.verify_backup(a.file)
                if not a.yes:
                    print(json.dumps({"would_restore": info, "database": settings.database_url}, indent=2))
                    print("\nNothing was changed. Stop the MODRIK server, then repeat with --yes to replace the database.\n"
                          "A safety backup of the current database is made first.", file=sys.stderr)
                    return 2
                out = bkp.restore_database(settings.database_url, a.file)
                if out["needs_upgrade"]:
                    command.upgrade(alembic_config(), "head")
                    out["upgraded_to_head"] = True
                print(json.dumps(out, indent=2))
            return 0
        except bkp.BackupError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

    if a.cmd == "init-db":
        print(json.dumps({"database": settings.database_url, **init_db(settings)}, indent=2))
        return 0
    if a.cmd == "serve":
        import uvicorn
        uvicorn.run("modrik.api.app:create_app", factory=True, host=a.host, port=a.port, workers=1)
        return 0

    engine = make_engine(settings.database_url)
    with make_session_factory(engine)() as db:
        try:
            if a.cmd == "import-dataset":
                from .services.importer import import_dataset
                report = import_dataset(db, SYSTEM, a.path, a.sha256)
                db.commit()
                print(json.dumps(report, indent=2, default=str))
            elif a.cmd == "recompute":
                from .services.engagement import recompute_all
                from .services import audit
                summary = recompute_all(db, SYSTEM)
                audit.log(db, SYSTEM, "data.recompute", "students", None, summary)
                db.commit()
                print(json.dumps(summary, indent=2))
            elif a.cmd == "create-user":
                from .services.users import create_user
                out = create_user(db, SYSTEM, username=a.username, full_name=a.full_name, role=a.role,
                                  department_id=a.department, email=a.email)
                db.commit()
                print(json.dumps(out, indent=2, default=str))
                print("\nThe temporary password above is shown only once and must be changed at first login.", file=sys.stderr)
        except Exception as exc:
            db.rollback()
            print(f"error: {exc}", file=sys.stderr)
            return 1
        finally:
            engine.dispose()    # release the database file (matters on Windows, and when commands run in one process)
    return 0


if __name__ == "__main__":
    sys.exit(main())
