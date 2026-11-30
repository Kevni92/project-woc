from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import psycopg
from psycopg.conninfo import conninfo_to_dict

from db import migrate


TEST_DATABASE = "woc_geo_test"
DEV_DATABASE = "woc_geo_dev"
ROLE_USERS = {
    "owner": "woc_geo_owner",
    "writer": "woc_geo_writer",
    "reader": "woc_geo_reader",
}
DSN_ENV = {
    ("owner", DEV_DATABASE): "WOC_GEO_DEV_DSN_FILE",
    ("owner", TEST_DATABASE): "WOC_GEO_TEST_OWNER_DSN_FILE",
    ("writer", TEST_DATABASE): "WOC_GEO_TEST_WRITER_DSN_FILE",
    ("reader", TEST_DATABASE): "WOC_GEO_TEST_READER_DSN_FILE",
}
MARKER_ID = "f" * 64
MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "db" / "migrations"


class UnsafeDatabaseTarget(RuntimeError):
    pass


class _RollbackFixture(Exception):
    pass


def _load_dsn(role: str, expected_database: str) -> tuple[str, dict[str, str]]:
    env_name = DSN_ENV.get((role, expected_database))
    if env_name is None:
        raise UnsafeDatabaseTarget(f"Kein DSN für Rolle {role!r} und DB {expected_database!r}.")
    path_value = os.environ.get(env_name)
    if not path_value:
        raise UnsafeDatabaseTarget(f"{env_name} fehlt; es gibt keinen DSN-Fallback.")
    path = Path(path_value)
    try:
        dsn = path.read_text(encoding="utf-8").strip()
    except OSError as error:
        raise UnsafeDatabaseTarget(f"DSN-Datei ist nicht lesbar: {path}") from error
    if not dsn:
        raise UnsafeDatabaseTarget(f"DSN-Datei ist leer: {path}")
    try:
        info = conninfo_to_dict(dsn)
    except psycopg.ProgrammingError as error:
        raise UnsafeDatabaseTarget("Ungültige DSN-Datei.") from error
    expected_user = ROLE_USERS[role]
    if info.get("dbname") != expected_database:
        raise UnsafeDatabaseTarget(
            f"DSN zeigt auf {info.get('dbname')!r}, erwartet war {expected_database!r}."
        )
    if info.get("host") != "db" or info.get("port", "5432") != "5432":
        raise UnsafeDatabaseTarget("Tests erlauben ausschließlich host=db im privaten Compose-Netz.")
    if info.get("user") != expected_user:
        raise UnsafeDatabaseTarget(f"DSN verwendet nicht die erwartete Rolle {expected_user!r}.")
    return dsn, info


def _connect(role: str, database: str = TEST_DATABASE) -> psycopg.Connection:
    dsn, _ = _load_dsn(role, database)
    return psycopg.connect(dsn, autocommit=True)


def _guarded_execute(
    connection: psycopg.Connection,
    role: str,
    statement: str,
    parameters: tuple[object, ...] | None = None,
) -> psycopg.Cursor:
    """Revalidate the test target and connected identity before every test mutation."""
    _, info = _load_dsn(role, TEST_DATABASE)
    if connection.info.dbname != TEST_DATABASE or connection.info.user != info.get("user"):
        raise UnsafeDatabaseTarget("Aktive Verbindung stimmt nicht mit dem geprüften Test-DSN überein.")
    if connection.info.host != "db":
        raise UnsafeDatabaseTarget("Aktive Verbindung liegt nicht im privaten Compose-Netz.")
    if not statement.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP")):
        raise ValueError("_guarded_execute ist ausschließlich für mutierende Testbefehle vorgesehen.")
    return connection.execute(statement, parameters)


@contextmanager
def _rolled_back(connection: psycopg.Connection) -> Iterator[None]:
    try:
        with connection.transaction():
            yield
            raise _RollbackFixture()
    except _RollbackFixture:
        pass


def _new_id() -> str:
    return hashlib.sha256(uuid.uuid4().bytes).hexdigest()


def _insert_batch(connection: psycopg.Connection, batch_id: str | None = None) -> str:
    batch_id = batch_id or _new_id()
    _guarded_execute(
        connection,
        "writer",
        """INSERT INTO geo.import_batch (
               batch_id, region_id, source, pipeline_version, sha256, source_url,
               size_bytes, license, diagnostics
           ) VALUES (%s, 'test-region', 'breakwater', 'test-1', %s,
                     'https://example.invalid/geo-test', 1, 'test-only', '{}'::jsonb)""",
        (batch_id, _new_id()),
    )
    return batch_id


def _schema_signature(connection: psycopg.Connection) -> tuple[tuple[object, ...], ...]:
    rows: list[tuple[object, ...]] = []
    rows.extend(
        connection.execute(
            """SELECT n.nspname, c.relname, a.attnum, a.attname,
                      format_type(a.atttypid, a.atttypmod), a.attnotnull,
                      pg_get_expr(d.adbin, d.adrelid), coll.collname
               FROM pg_class c
               JOIN pg_namespace n ON n.oid = c.relnamespace
               JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
               LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
               LEFT JOIN pg_collation coll ON coll.oid = a.attcollation
               WHERE n.nspname IN ('geo', 'world_content', 'gameplay')
                 AND c.relkind IN ('r', 'p')
               ORDER BY n.nspname, c.relname, a.attnum"""
        ).fetchall()
    )
    rows.extend(
        connection.execute(
            """SELECT n.nspname, c.relname, con.conname, con.contype,
                      pg_get_constraintdef(con.oid, true)
               FROM pg_constraint con
               JOIN pg_class c ON c.oid = con.conrelid
               JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname IN ('geo', 'world_content', 'gameplay')
               ORDER BY n.nspname, c.relname, con.conname"""
        ).fetchall()
    )
    rows.extend(
        connection.execute(
            """SELECT schemaname, tablename, indexname, indexdef
               FROM pg_indexes
               WHERE schemaname IN ('geo', 'world_content', 'gameplay')
               ORDER BY schemaname, tablename, indexname"""
        ).fetchall()
    )
    return tuple(rows)


class GeoDatabaseTests(unittest.TestCase):
    def test_catalog_matches_dev_database(self) -> None:
        with _connect("owner", DEV_DATABASE) as dev, _connect("owner") as test:
            self.assertEqual(_schema_signature(dev), _schema_signature(test))

    def test_world_content_and_gameplay_schemas_are_empty(self) -> None:
        with _connect("owner") as connection:
            tables = connection.execute(
                """SELECT n.nspname, count(c.oid)
                   FROM pg_namespace n
                   LEFT JOIN pg_class c ON c.relnamespace = n.oid AND c.relkind IN ('r', 'p')
                   WHERE n.nspname IN ('world_content', 'gameplay')
                   GROUP BY n.nspname
                   ORDER BY n.nspname"""
            ).fetchall()
            self.assertEqual(tables, [("gameplay", 0), ("world_content", 0)])

    def test_foreign_test_dsn_is_rejected_before_connection(self) -> None:
        foreign_dsn, _ = _load_dsn("owner", DEV_DATABASE)
        with self.assertRaises(migrate.MigrationError):
            migrate.validate_dsn(foreign_dsn, TEST_DATABASE)

    def test_invalid_srid_is_rejected(self) -> None:
        with _connect("writer") as connection:
            with _rolled_back(connection):
                batch_id = _insert_batch(connection)
                with self.assertRaises(psycopg.Error):
                    with connection.transaction():
                        _guarded_execute(
                            connection,
                            "writer",
                            """INSERT INTO geo.source_feature
                               (batch_id, source_type, source_key, layer, tags, geom)
                               VALUES (%s, 'F', 'srid-test', 'poi', '{}'::jsonb,
                                       ST_GeomFromText('POINT(0 0)', 3857))""",
                            (batch_id,),
                        )

    def test_duplicate_primary_key_is_rejected(self) -> None:
        with _connect("writer") as connection:
            with _rolled_back(connection):
                batch_id = _new_id()
                _insert_batch(connection, batch_id)
                with self.assertRaises(psycopg.errors.UniqueViolation):
                    with connection.transaction():
                        _insert_batch(connection, batch_id)

    def test_foreign_key_to_missing_batch_is_rejected(self) -> None:
        with _connect("writer") as connection:
            with _rolled_back(connection):
                with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                    with connection.transaction():
                        _guarded_execute(
                            connection,
                            "writer",
                            """INSERT INTO geo.source_feature
                               (batch_id, source_type, source_key, layer, tags, geom)
                               VALUES (%s, 'F', 'missing-batch', 'poi', '{}'::jsonb,
                                       ST_GeomFromText('POINT(0 0)', 4326))""",
                            ("0" * 64,),
                        )

    def test_failed_migration_rolls_back_ddl_and_registry(self) -> None:
        dsn, _ = _load_dsn("owner", TEST_DATABASE)
        with tempfile.TemporaryDirectory(prefix="woc-geo-migration-") as temporary:
            migrations_dir = Path(temporary)
            for path in MIGRATIONS_DIR.glob("*.sql"):
                (migrations_dir / path.name).write_bytes(path.read_bytes())
            (migrations_dir / "002_broken.sql").write_text(
                "CREATE TABLE geo.geo_rollback_probe (id integer);\n"
                "SELECT 1 / 0;\n",
                encoding="utf-8",
            )
            with psycopg.connect(dsn, autocommit=True) as connection:
                with self.assertRaises(psycopg.Error):
                    migrate.apply_migrations(connection, migrations_dir, TEST_DATABASE)
                self.assertIsNone(
                    connection.execute("SELECT to_regclass('geo.geo_rollback_probe')").fetchone()[0]
                )
                self.assertFalse(
                    connection.execute(
                        "SELECT EXISTS (SELECT 1 FROM geo.schema_migration WHERE name = '002_broken.sql')"
                    ).fetchone()[0]
                )

    def test_changed_migration_hash_is_rejected(self) -> None:
        dsn, _ = _load_dsn("owner", TEST_DATABASE)
        with tempfile.TemporaryDirectory(prefix="woc-geo-hash-") as temporary:
            migrations_dir = Path(temporary)
            for path in MIGRATIONS_DIR.glob("*.sql"):
                (migrations_dir / path.name).write_bytes(path.read_bytes())
            initial = migrations_dir / "001_initial.sql"
            initial.write_text(initial.read_text(encoding="utf-8") + "\n-- changed\n", encoding="utf-8")
            with psycopg.connect(dsn, autocommit=True) as connection:
                with self.assertRaises(migrate.MigrationError):
                    migrate.apply_migrations(connection, migrations_dir, TEST_DATABASE)

    def test_removed_applied_migration_is_rejected_as_rollback(self) -> None:
        dsn, _ = _load_dsn("owner", TEST_DATABASE)
        with tempfile.TemporaryDirectory(prefix="woc-geo-rollback-") as temporary:
            migrations_dir = Path(temporary)
            (migrations_dir / "002_future.sql").write_text(
                "SELECT 1;\n", encoding="utf-8"
            )
            with psycopg.connect(dsn, autocommit=True) as connection:
                with self.assertRaisesRegex(migrate.MigrationError, "Rollback"):
                    migrate.apply_migrations(connection, migrations_dir, TEST_DATABASE)

    def test_postgis_and_spatial_indexes_are_in_catalog(self) -> None:
        with _connect("owner") as connection:
            extension = connection.execute(
                "SELECT extversion FROM pg_extension WHERE extname = 'postgis'"
            ).fetchone()
            self.assertIsNotNone(extension)
            indexes = dict(
                connection.execute(
                    """SELECT i.indexname, am.amname
                       FROM pg_indexes i
                       JOIN pg_namespace n ON n.nspname = i.schemaname
                       JOIN pg_class c ON c.relnamespace = n.oid AND c.relname = i.indexname
                       JOIN pg_am am ON am.oid = c.relam
                       WHERE i.schemaname = 'geo'"""
                ).fetchall()
            )
            self.assertEqual(indexes["source_feature_geom_gix"], "gist")
            self.assertEqual(indexes["release_feature_geom_gix"], "gist")
            self.assertEqual(indexes["release_feature_release_layer_id_idx"], "btree")

    def test_writer_has_only_the_declared_write_privileges(self) -> None:
        with _connect("owner") as connection:
            privileges = connection.execute(
                """SELECT
                     has_table_privilege('woc_geo_writer', 'geo.import_batch', 'SELECT'),
                     has_table_privilege('woc_geo_writer', 'geo.import_batch', 'INSERT'),
                     has_table_privilege('woc_geo_writer', 'geo.source_feature', 'INSERT'),
                     has_table_privilege('woc_geo_writer', 'geo.release', 'INSERT'),
                     has_table_privilege('woc_geo_writer', 'geo.active_release', 'UPDATE'),
                     has_table_privilege('woc_geo_writer', 'geo.source_feature', 'UPDATE'),
                     has_table_privilege('woc_geo_writer', 'geo.source_feature', 'DELETE')"""
            ).fetchone()
            self.assertEqual(privileges, (True, True, True, True, True, False, False))

    def test_public_has_no_feature_schema_or_database_create_privilege(self) -> None:
        with _connect("owner") as connection:
            schema_privilege = connection.execute(
                """SELECT EXISTS (
                     SELECT 1
                     FROM pg_namespace n,
                          LATERAL aclexplode(COALESCE(n.nspacl, acldefault('n', n.nspowner))) a
                     WHERE n.nspname IN ('geo', 'world_content', 'gameplay')
                       AND a.grantee = 0
                       AND a.privilege_type IN ('USAGE', 'CREATE')
                   )"""
            ).fetchone()[0]
            database_create = connection.execute(
                """SELECT EXISTS (
                     SELECT 1
                     FROM pg_database d,
                          LATERAL aclexplode(COALESCE(d.datacl, acldefault('d', d.datdba))) a
                     WHERE d.datname = current_database()
                       AND a.grantee = 0
                       AND a.privilege_type = 'CREATE'
                   )"""
            ).fetchone()[0]
            self.assertFalse(schema_privilege)
            self.assertFalse(database_create)

    def test_marker_is_committed_or_verified_in_test_database(self) -> None:
        verify_only = os.environ.get("WOC_GEO_VERIFY_MARKER") == "1"
        with _connect("writer") as connection:
            if not verify_only:
                with connection.transaction():
                    _guarded_execute(
                        connection,
                        "writer",
                        """INSERT INTO geo.release (release_id, attribution)
                           VALUES (%s, '[]'::jsonb) ON CONFLICT (release_id) DO NOTHING""",
                        (MARKER_ID,),
                    )
            marker = connection.execute(
                "SELECT attribution FROM geo.release WHERE release_id = %s",
                (MARKER_ID,),
            ).fetchone()
            self.assertIsNotNone(marker, "Der persistente Marker fehlt in woc_geo_test.")
            self.assertEqual(marker[0], [])

    def test_reader_can_select_only_the_release_projection(self) -> None:
        with _connect("reader") as connection:
            for query in (
                "SELECT count(*) FROM geo.release",
                "SELECT count(*) FROM geo.active_release",
                "SELECT count(*) FROM geo.release_feature",
            ):
                with self.subTest(query=query):
                    self.assertIsNotNone(_guarded_read(connection, "reader", query))
            for query in (
                "SELECT count(*) FROM geo.source_feature",
                "SELECT count(*) FROM geo.release_region",
            ):
                with self.subTest(query=query), self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    _guarded_read(connection, "reader", query)

    def test_reader_cannot_write_or_create_objects(self) -> None:
        with _connect("reader") as connection:
            with connection.transaction():
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    with connection.transaction():
                        _guarded_execute(
                            connection,
                            "reader",
                            "INSERT INTO geo.release (release_id, attribution) VALUES (%s, '[]'::jsonb)",
                            (_new_id(),),
                        )
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    with connection.transaction():
                        _guarded_execute(
                            connection,
                            "reader",
                            "CREATE TABLE geo.reader_ddl_forbidden (id integer)",
                        )


def _guarded_read(
    connection: psycopg.Connection,
    role: str,
    statement: str,
) -> psycopg.Cursor:
    _, info = _load_dsn(role, TEST_DATABASE)
    if connection.info.dbname != TEST_DATABASE or connection.info.user != info.get("user"):
        raise UnsafeDatabaseTarget("Aktive Verbindung stimmt nicht mit dem geprüften Test-DSN überein.")
    if connection.info.host != "db":
        raise UnsafeDatabaseTarget("Aktive Verbindung liegt nicht im privaten Compose-Netz.")
    return connection.execute(statement)


if __name__ == "__main__":
    unittest.main()
