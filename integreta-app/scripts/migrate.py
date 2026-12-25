#!/usr/bin/env python3
"""Apply database schema migrations.

Why this file exists: Docker only runs sql/init.sql while the Postgres volume
is still empty. Once there is data in it, a table added through init.sql is
never created - silently, with no error. So every schema change lives in
sql/migrations/ and is applied from here.

Call it with no arguments to apply everything not yet applied:

    python scripts/migrate.py

Use --status to see what is and is not applied, and --dry-run
to see the plan without changing anything.
"""

import argparse
import hashlib
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.infra.config import get_settings  # noqa: E402

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "sql" / "migrations"

_CREATE_TRACKING_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    filename    TEXT        PRIMARY KEY,
    checksum    TEXT        NOT NULL,
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


class MigrationError(RuntimeError):
    pass


def checksum(content: str) -> str:
    """A fingerprint of the migration file contents.

    Used to catch a migration that was applied and then edited. Without it,
    changes to an old file would simply never run, and schemas would drift
    between environments with nobody noticing."""
    return hashlib.sha256(content.encode()).hexdigest()


def discover(directory: Path = MIGRATIONS_DIR) -> list[Path]:
    """Semua file .sql, diurutkan berdasarkan nama file.

    Penomoran di depan nama (001_, 002_, ...) itulah urutan jalannya, jadi
    penamaan bukan soal rapi-rapian."""
    if not directory.is_dir():
        raise MigrationError(f"Migration folder not found: {directory}")
    return sorted(p for p in directory.glob("*.sql") if p.is_file())


def plan(files: list[Path], applied: dict[str, str]) -> list[Path]:
    """Work out what still needs applying, checking what already was.

    :raises MigrationError: if an applied file has changed, or an applied file
        has disappeared from the folder."""
    pending = []
    for path in files:
        current = checksum(path.read_text())
        recorded = applied.get(path.name)
        if recorded is None:
            pending.append(path)
        elif recorded != current:
            raise MigrationError(
                f"{path.name} sudah terpasang tapi isinya berubah.\n"
                f"Do not edit a migration that has already run - add a new file. "
                f"Kalau perubahannya memang disengaja dan database sudah "
                f"disesuaikan manual, perbarui checksum-nya di tabel "
                f"schema_migrations."
            )

    hilang = sorted(set(applied) - {p.name for p in files})
    if hilang:
        raise MigrationError(
            "These migrations are recorded as applied but their files are gone: "
            + ", ".join(hilang)
        )
    return pending


def fetch_applied(conn) -> dict[str, str]:
    conn.execute(_CREATE_TRACKING_TABLE)
    rows = conn.execute("SELECT filename, checksum FROM schema_migrations").fetchall()
    return {name: digest for name, digest in rows}


def apply(conn, path: Path) -> None:
    """Apply one migration. The file contents and the record of it are one
    no migration can half-run and still be recorded as applied."""
    content = path.read_text()
    with conn.transaction():
        conn.execute(content)
        conn.execute(
            "INSERT INTO schema_migrations (filename, checksum) VALUES (%s, %s)",
            (path.name, checksum(content)),
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="Show the status, apply nothing")
    parser.add_argument("--dry-run", action="store_true", help="Show the plan, apply nothing")
    args = parser.parse_args(argv)

    files = discover()
    settings = get_settings()

    try:
        with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
            applied = fetch_applied(conn)

            if args.status:
                for path in files:
                    mark = "applied" if path.name in applied else "PENDING"
                    print(f"  {mark:10s} {path.name}")
                return 0

            pending = plan(files, applied)
            if not pending:
                print(f"No new migrations ({len(applied)} already applied).")
                return 0

            print(f"{len(pending)} migration(s) will be applied:")
            for path in pending:
                print("  -", path.name)
            if args.dry_run:
                print("(dry run, nothing was changed)")
                return 0

            for path in pending:
                apply(conn, path)
                print("  applied:", path.name)
    except MigrationError as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    except psycopg.Error as exc:
        print(f"Could not connect or run SQL: {exc}", file=sys.stderr)
        return 2

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
