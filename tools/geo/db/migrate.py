"""Apply immutable, checksummed SQL migrations to an explicit local database."""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path
from typing import Sequence

import psycopg
from psycopg.conninfo import conninfo_to_dict


DATABASES = {"dev": "woc_geo_dev", "test": "woc_geo_test"}
OWNER = "woc_geo_owner"
LOCK_KEY = 0x574F4347454F
DEFAULT_MIGRATIONS = Path(__file__).resolve().parent / "migrations"


class MigrationError(RuntimeError):
    """A migration history or target cannot be applied safely."""


def read_dsn_file(path_value: str | None, label: str) -> str:
    if not path_value:
        raise MigrationError(f"{label} DSN-Dateipfad fehlt; es gibt keinen Datenbank-Fallback.")
    path = Path(path_value)
    try:
        dsn = path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise MigrationError(f"{label} DSN-Datei ist nicht lesbar: {path}") from error
    if not dsn:
        raise MigrationError(f"{label} DSN-Datei ist leer: {path}")
    return dsn


def validate_dsn(dsn: str, expected_database: str, expected_user: str = OWNER) -> dict[str, str]:
    try:
        parameters = conninfo_to_dict(dsn)
    except psycopg.ProgrammingError as error:
        raise MigrationError("Ungültige DSN-Datei.") from error

    if parameters.get("dbname") != expected_database:
        raise MigrationError(
            f"DSN-Ziel {parameters.get('dbname')!r} passt nicht zu {expected_database!r}."
        )
    if parameters.get("host") != "db":
        raise MigrationError("DB-DSN muss innerhalb des privaten Compose-Netzes auf host=db zeigen.")
    if parameters.get("port", "5432") != "5432":
        raise MigrationError("DB-DSN muss den privaten PostgreSQL-Port 5432 verwenden.")
    if parameters.get("user") != expected_user:
        raise MigrationError(f"DB-DSN muss die Rolle {expected_user!r} verwenden.")
    return parameters


def dsn_for_target(target: str) -> str:
    database = DATABASES[target]
    variable = "WOC_GEO_DEV_DSN_FILE" if target == "dev" else "WOC_GEO_TEST_DSN_FILE"
    dsn = read_dsn_file(os.environ.get(variable), target)
    validate_dsn(dsn, database)
    return dsn


def assert_connection_database(connection: psycopg.Connection, expected_database: str) -> None:
    actual_database = connection.execute("SELECT current_database()").fetchone()[0]
    if actual_database != expected_database:
        raise MigrationError(
            f"Verbindung landete auf {actual_database!r}, erwartet war {expected_database!r}."
        )


def migration_files(directory: Path) -> list[Path]:
    files = sorted(path for path in directory.glob("*.sql") if path.is_file())
    if not files:
        raise MigrationError(f"Keine SQL-Migrationen in {directory} gefunden.")
    return files


def apply_migrations(
    connection: psycopg.Connection,
    directory: Path,
    expected_database: str,
) -> list[str]:
    if not connection.autocommit:
        raise MigrationError("Migrationen benötigen eine Verbindung mit autocommit=True.")

    assert_connection_database(connection, expected_database)
    extension = connection.execute(
        "SELECT 1 FROM pg_extension WHERE extname = 'postgis'"
    ).fetchone()
    if extension is None:
        raise MigrationError(f"PostGIS ist in {expected_database!r} nicht installiert.")

    files = migration_files(directory)
    file_hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files
    }
    connection.execute("SELECT pg_advisory_lock(%s)", (LOCK_KEY,))
    applied_now: list[str] = []
    try:
        assert_connection_database(connection, expected_database)
        registry_exists = connection.execute(
            "SELECT to_regclass('geo.schema_migration')"
        ).fetchone()[0]
        if registry_exists is None:
            applied: dict[str, str] = {}
        else:
            applied = dict(
                connection.execute(
                    "SELECT name, sha256 FROM geo.schema_migration ORDER BY name"
                ).fetchall()
            )

        ordered_names = [path.name for path in files]
        removed = sorted(set(applied) - set(ordered_names))
        if removed:
            raise MigrationError(f"Migration-Rollback erkannt; registrierte Dateien fehlen: {removed}")

        applied_names = [name for name in ordered_names if name in applied]
        if ordered_names[: len(applied_names)] != applied_names:
            raise MigrationError("Migration-Historie ist nicht das Präfix der sortierten SQL-Dateien.")

        for name in applied_names:
            if applied[name] != file_hashes[name]:
                raise MigrationError(
                    f"SHA-256-Abweichung für {name}: registriert {applied[name]}, "
                    f"Datei {file_hashes[name]}."
                )

        for path in files[len(applied_names) :]:
            assert_connection_database(connection, expected_database)
            content = path.read_text(encoding="utf-8")
            digest = file_hashes[path.name]
            print(f"Wende {path.name} auf {expected_database} an.", flush=True)
            with connection.transaction():
                connection.execute(content, prepare=False)
                connection.execute(
                    "INSERT INTO geo.schema_migration (name, sha256) VALUES (%s, %s)",
                    (path.name, digest),
                )
            applied_now.append(path.name)
        return applied_now
    finally:
        connection.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=sorted(DATABASES), required=True)
    parser.add_argument(
        "--migrations-dir",
        type=Path,
        default=DEFAULT_MIGRATIONS,
        help=argparse.SUPPRESS,
    )
    return parser


def main(arguments: Sequence[str] | None = None) -> int:
    parser = build_parser()
    options = parser.parse_args(arguments)
    database = DATABASES[options.target]
    try:
        dsn = dsn_for_target(options.target)
        with psycopg.connect(dsn, autocommit=True) as connection:
            applied = apply_migrations(connection, options.migrations_dir, database)
        if applied:
            print(f"Angewendet: {', '.join(applied)}")
        else:
            print(f"{database} ist aktuell; keine Migration offen.")
        return 0
    except (MigrationError, psycopg.Error, OSError) as error:
        print(f"Migration fehlgeschlagen: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
