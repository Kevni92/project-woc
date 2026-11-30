"""Publish an explicit, deterministic set of regional snapshots atomically."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Sequence

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb


DATABASES = {
    "WOC_GEO_DEV_DSN_FILE": "woc_geo_dev",
    "WOC_GEO_TEST_OWNER_DSN_FILE": "woc_geo_test",
}
OWNER = "woc_geo_owner"
LOCK_KEY = int.from_bytes(hashlib.sha256(b"project-woc-geo-release-v1").digest()[:8], "big", signed=True)
RELEASE_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SQL_PATH = Path(__file__).with_name("publish.sql")
OSM_ATTRIBUTION = [{
    "text": "© OpenStreetMap contributors",
    "url": "https://www.openstreetmap.org/copyright",
}]


class PublishFailure(RuntimeError):
    """The requested batch set cannot be published safely."""


def _load_queries(path: Path = SQL_PATH) -> dict[str, str]:
    queries: dict[str, list[str]] = {}
    active_name: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- name: "):
            active_name = line.removeprefix("-- name: ").strip()
            if not active_name or active_name in queries:
                raise PublishFailure("publish.sql enthält einen leeren oder doppelten Abfragenamen.")
            queries[active_name] = []
        elif active_name is not None:
            queries[active_name].append(line)
    loaded = {name: "\n".join(lines).strip() for name, lines in queries.items()}
    if not loaded or any(not query for query in loaded.values()):
        raise PublishFailure("publish.sql enthält eine leere oder fehlende Abfrage.")
    return loaded


QUERIES = _load_queries()


def _read_dsn(variable_name: str) -> tuple[str, str]:
    expected_database = DATABASES.get(variable_name)
    if expected_database is None:
        raise PublishFailure("Es ist nur ein expliziter WOC-Dev- oder Test-Owner-DSN erlaubt.")
    path_value = os.environ.get(variable_name)
    if not path_value:
        raise PublishFailure(f"DSN-Dateipfad aus {variable_name} fehlt.")
    try:
        dsn = Path(path_value).read_text(encoding="utf-8").strip()
        parameters = conninfo_to_dict(dsn)
    except (OSError, psycopg.Error) as error:
        raise PublishFailure(f"DSN-Datei aus {variable_name} ist ungültig oder nicht lesbar.") from error
    if (
        parameters.get("dbname") != expected_database
        or parameters.get("user") != OWNER
        or parameters.get("host") != "db"
        or parameters.get("port", "5432") != "5432"
    ):
        raise PublishFailure("DSN-Ziel, Host, Port oder Rolle passt nicht zum festen WOC-Compose-Ziel.")
    return dsn, expected_database


def release_id_for(batch_ids: Sequence[str]) -> str:
    if not batch_ids:
        raise PublishFailure("Mindestens ein Batch muss ausdrücklich angegeben werden.")
    if len(set(batch_ids)) != len(batch_ids):
        raise PublishFailure("Die Batch-Liste enthält doppelte IDs.")
    if any(not RELEASE_PATTERN.fullmatch(batch_id) for batch_id in batch_ids):
        raise PublishFailure("Batch-IDs müssen aus 64 Kleinbuchstaben-Hexzeichen bestehen.")
    identity = "geo-release-v1\n" + "\n".join(sorted(batch_ids))
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _assert_connection(connection: psycopg.Connection, expected_database: str) -> None:
    database, user = connection.execute("SELECT current_database(), current_user").fetchone()
    if (database, user) != (expected_database, OWNER):
        raise PublishFailure("Verbindung landete nicht auf dem expliziten WOC-Ziel als Owner.")


def _activate_existing(connection: psycopg.Connection, expected_database: str, release_id: str) -> dict[str, Any]:
    if not RELEASE_PATTERN.fullmatch(release_id):
        raise PublishFailure("Release-ID muss aus 64 Kleinbuchstaben-Hexzeichen bestehen.")
    with connection.transaction():
        _assert_connection(connection, expected_database)
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        if connection.execute(QUERIES["read_release"], (release_id,)).fetchone() is None:
            raise PublishFailure(f"Unbekannter Release {release_id}; die aktive Welt blieb unverändert.")
        connection.execute(QUERIES["activate_release"], (release_id,))
        count = connection.execute(QUERIES["count_release_features"], (release_id,)).fetchone()[0]
    return {"releaseId": release_id, "materializedRows": count, "activatedExisting": True}


def publish_batches(
    connection: psycopg.Connection,
    expected_database: str,
    batch_ids: Sequence[str],
    *,
    before_activate: Any | None = None,
) -> dict[str, Any]:
    release_id = release_id_for(batch_ids)
    with connection.transaction():
        _assert_connection(connection, expected_database)
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        connection.execute(QUERIES["create_input_table"])
        connection.cursor().executemany(
            "INSERT INTO pg_temp.geo_release_input_batch (batch_id) VALUES (%s)",
            ((batch_id,) for batch_id in batch_ids),
        )
        batch_rows = connection.execute(QUERIES["read_input_batches"]).fetchall()
        found_ids = {row[0] for row in batch_rows}
        missing_ids = sorted(set(batch_ids) - found_ids)
        if missing_ids:
            raise PublishFailure(f"Unbekannte Batch-ID(s): {', '.join(missing_ids)}.")

        if len({row[1] for row in batch_rows}) != len(batch_rows):
            raise PublishFailure("Ein Release darf höchstens einen Batch je Region enthalten.")
        sources = {row[2] for row in batch_rows}
        if sources == {"osm"}:
            data_as_of_values = {row[3] for row in batch_rows}
            if None in data_as_of_values or len(data_as_of_values) != 1:
                raise PublishFailure("Alle OSM-Batches müssen denselben data_as_of-Zeitpunkt haben.")
            data_as_of = next(iter(data_as_of_values))
            attribution = OSM_ATTRIBUTION
        elif sources == {"breakwater"} and len(batch_rows) == 1 and batch_rows[0][3] is None:
            data_as_of = None
            attribution = []
        else:
            raise PublishFailure("Ein Release ist entweder gleichzeitiger OSM-Stand oder genau ein Breakwater-Batch.")

        existing_release = connection.execute(QUERIES["read_release"], (release_id,)).fetchone()
        if existing_release is not None:
            existing_regions = connection.execute(QUERIES["read_release_regions"], (release_id,)).fetchall()
            expected_regions = sorted((row[1], row[0]) for row in batch_rows)
            if (
                existing_regions != expected_regions
                or existing_release[0] != data_as_of
                or existing_release[1] != attribution
            ):
                raise PublishFailure(f"Release-ID {release_id} existiert mit abweichendem Inhalt.")
            connection.execute(QUERIES["activate_release"], (release_id,))
            count = connection.execute(QUERIES["count_release_features"], (release_id,)).fetchone()[0]
            return {"releaseId": release_id, "materializedRows": count, "activatedExisting": True}

        if len(batch_rows) > 1:
            conflict = connection.execute(QUERIES["find_conflict"]).fetchone()
            if conflict is not None:
                feature_id, regions = conflict
                raise PublishFailure(
                    f"Feature-Konflikt {feature_id} zwischen Regionen {', '.join(regions)}."
                )

        connection.execute(
            QUERIES["insert_release"],
            (release_id, data_as_of, Jsonb(attribution)),
        )
        connection.execute(QUERIES["insert_release_regions"], (release_id,))
        insert_query = (
            "insert_release_features_single" if len(batch_rows) == 1
            else "insert_release_features_multiple"
        )
        inserted = connection.execute(QUERIES[insert_query], (release_id,)).rowcount
        if before_activate is not None:
            before_activate(release_id, inserted)
        connection.execute(QUERIES["activate_release"], (release_id,))
        return {"releaseId": release_id, "materializedRows": inserted, "activatedExisting": False}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn", required=True, help="Name of an explicit *_DSN_FILE environment variable")
    parser.add_argument("--batch", action="append", default=[], help="64-character batch SHA-256 (repeatable)")
    parser.add_argument("--activate-existing", help="Activate an earlier release by its 64-character ID")
    return parser


def main(arguments: Sequence[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    try:
        dsn, expected_database = _read_dsn(options.dsn)
        if options.activate_existing:
            if options.batch:
                raise PublishFailure("--activate-existing ersetzt die Batch-Liste.")
            with psycopg.connect(dsn) as connection:
                result = _activate_existing(connection, expected_database, options.activate_existing)
        else:
            release_id_for(options.batch)
            with psycopg.connect(dsn) as connection:
                result = publish_batches(connection, expected_database, options.batch)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except (PublishFailure, psycopg.Error, OSError) as error:
        print(f"Veröffentlichung fehlgeschlagen: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
