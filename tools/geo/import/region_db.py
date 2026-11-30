"""Private Compose-side database phases for the regional Flex importer."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb


DATABASES = {
    "WOC_GEO_DEV_DSN_FILE": ("woc_geo_dev", "woc_geo_owner"),
    "WOC_GEO_TEST_OWNER_DSN_FILE": ("woc_geo_test", "woc_geo_owner"),
}
ADMIN_DATABASE = "postgres"
ADMIN_USER = "postgres"
OWNER_ROLE = "woc_geo_owner"
IMPORT_DIRECTORY = Path(__file__).resolve().parent
PROMOTE_SQL = IMPORT_DIRECTORY / "promote.sql"
STAGE_PATTERN = re.compile(r"^woc_geo_stage_[0-9a-f]{12}$")
BATCH_PATTERN = re.compile(r"^[0-9a-f]{64}$")
SHA_PATTERN = re.compile(r"^[0-9a-f]{64}$")
REGION_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LAYERS = ("address", "building", "landuse", "path", "poi", "road", "transport", "water")
GEOMETRY_TYPES = ("POINT", "MULTIPOINT", "LINESTRING", "MULTILINESTRING", "POLYGON", "MULTIPOLYGON")


class ImportFailure(RuntimeError):
    """A stage database, target, or snapshot failed a safety check."""


def _read_secret(variable_name: str, label: str) -> str:
    path_value = os.environ.get(variable_name)
    if not path_value:
        raise ImportFailure(f"{label}-Secretpfad fehlt.")
    try:
        value = Path(path_value).read_text(encoding="utf-8").strip()
    except OSError as error:
        raise ImportFailure(f"{label}-Secret ist nicht lesbar.") from error
    if not value:
        raise ImportFailure(f"{label}-Secret ist leer.")
    return value


def _target_dsn(environment_name: str) -> tuple[str, str, str]:
    expected = DATABASES.get(environment_name)
    if expected is None:
        raise ImportFailure("Es ist nur ein expliziter WOC-Dev- oder Test-Owner-DSN erlaubt.")
    path_value = os.environ.get(environment_name)
    if not path_value:
        raise ImportFailure(f"DSN-Dateipfad aus {environment_name} fehlt.")
    try:
        dsn = Path(path_value).read_text(encoding="utf-8").strip()
        parameters = conninfo_to_dict(dsn)
    except (OSError, psycopg.Error) as error:
        raise ImportFailure(f"DSN-Datei aus {environment_name} ist ungültig.") from error
    if (
        parameters.get("dbname") != expected[0]
        or parameters.get("user") != expected[1]
        or parameters.get("host") != "db"
        or parameters.get("port", "5432") != "5432"
    ):
        raise ImportFailure("DSN-Ziel, Host, Port oder Rolle passt nicht zum festen WOC-Compose-Ziel.")
    return dsn, expected[0], expected[1]


def _admin_dsn(database: str = ADMIN_DATABASE) -> str:
    password = _read_secret("WOC_GEO_POSTGRES_PASSWORD_FILE", "PostgreSQL-Admin")
    return make_conninfo(
        host="db", port=5432, dbname=database, user=ADMIN_USER,
        password=password, sslmode="disable",
    )


def _stage_database_name(value: str) -> str:
    if not STAGE_PATTERN.fullmatch(value):
        raise ImportFailure("Staging-Datenbankname muss woc_geo_stage_ mit zwölf Hexzeichen sein.")
    return value


def _metadata_from_json(value: str) -> dict[str, Any]:
    try:
        metadata = json.loads(value)
    except json.JSONDecodeError as error:
        raise ImportFailure("Importmetadaten sind kein gültiges JSON.") from error
    if not isinstance(metadata, dict):
        raise ImportFailure("Importmetadaten müssen ein JSON-Objekt sein.")
    required = {
        "batch_id", "region_id", "source", "pipeline_version", "sha256", "source_url",
        "size_bytes", "data_as_of", "replication_sequence", "replication_url", "license",
    }
    if set(metadata) != required:
        raise ImportFailure("Importmetadaten haben nicht exakt die erwarteten Felder.")
    if not isinstance(metadata["region_id"], str) or not REGION_PATTERN.fullmatch(metadata["region_id"]):
        raise ImportFailure("Ungültiger region_id-Slug.")
    if metadata["source"] != "osm" or metadata["pipeline_version"] != "flex-v1":
        raise ImportFailure("Nur OSM-Snapshots mit pipeline_version flex-v1 sind erlaubt.")
    if not isinstance(metadata["sha256"], str) or not SHA_PATTERN.fullmatch(metadata["sha256"]):
        raise ImportFailure("Ungültiger PBF-SHA-256.")
    if not isinstance(metadata["batch_id"], str) or not BATCH_PATTERN.fullmatch(metadata["batch_id"]):
        raise ImportFailure("Ungültige Batch-ID.")
    expected_batch_id = hashlib.sha256(
        f"{metadata['region_id']}\n{metadata['pipeline_version']}\n{metadata['sha256']}".encode("utf-8")
    ).hexdigest()
    if metadata["batch_id"] != expected_batch_id:
        raise ImportFailure("Batch-ID passt nicht zu Region, Pipeline und PBF-SHA-256.")
    if type(metadata["size_bytes"]) is not int or metadata["size_bytes"] <= 0:
        raise ImportFailure("Ungültige PBF-Größe.")
    if type(metadata["replication_sequence"]) is not int or metadata["replication_sequence"] <= 0:
        raise ImportFailure("Ungültige Replikationssequenz.")
    if metadata["license"] != "ODbL-1.0":
        raise ImportFailure("Nur ODbL-1.0 ist für OSM-Snapshots erlaubt.")
    for key in ("source_url", "replication_url"):
        if not isinstance(metadata[key], str) or not metadata[key].startswith("https://"):
            raise ImportFailure(f"{key} muss eine HTTPS-URL sein.")
    try:
        parsed_time = datetime.fromisoformat(metadata["data_as_of"].replace("Z", "+00:00"))
    except (AttributeError, ValueError) as error:
        raise ImportFailure("data_as_of ist kein gültiger ISO-8601-Zeitstempel.") from error
    if parsed_time.tzinfo is None:
        raise ImportFailure("data_as_of benötigt eine Zeitzone.")
    metadata["_data_as_of_value"] = parsed_time
    return metadata


def _batch_parameters(metadata: dict[str, Any]) -> tuple[Any, ...]:
    return (
        metadata["batch_id"], metadata["region_id"], metadata["source"],
        metadata["pipeline_version"], metadata["sha256"], metadata["source_url"],
        metadata["size_bytes"], metadata["_data_as_of_value"],
        metadata["replication_sequence"], metadata["replication_url"], metadata["license"],
    )


def _read_batch(connection: psycopg.Connection, metadata: dict[str, Any]) -> tuple[Any, ...] | None:
    return connection.execute(
        """SELECT batch_id, region_id, source, pipeline_version, sha256, source_url,
                  size_bytes, data_as_of, replication_sequence, replication_url, license, diagnostics
           FROM geo.import_batch WHERE batch_id = %s""",
        (metadata["batch_id"],),
    ).fetchone()


def _assert_metadata_matches(actual: tuple[Any, ...], metadata: dict[str, Any]) -> None:
    expected = _batch_parameters(metadata)
    if tuple(actual[:11]) != expected:
        raise ImportFailure("Ein vorhandener Batch mit derselben Identität hat abweichende Manifestmetadaten.")


def _counts_for_batch(connection: psycopg.Connection, batch_id: str) -> dict[str, Any]:
    layer_rows = connection.execute(
        """SELECT layer, count(*) FROM geo.source_feature
           WHERE batch_id = %s GROUP BY layer ORDER BY layer""",
        (batch_id,),
    ).fetchall()
    counts = {layer: 0 for layer in LAYERS}
    counts.update({layer: count for layer, count in layer_rows})
    for table, key in (("source_node", "sourceNodes"), ("source_way", "sourceWays"), ("source_relation", "sourceRelations")):
        counts[key] = connection.execute(
            sql.SQL("SELECT count(*) FROM geo.{} WHERE batch_id = %s").format(sql.Identifier(table)),
            (batch_id,),
        ).fetchone()[0]
    counts["features"] = sum(counts[layer] for layer in LAYERS)
    counts["layers"] = {layer: counts[layer] for layer in LAYERS}
    return counts


def check_existing(dsn_name: str, metadata_json: str) -> dict[str, Any]:
    dsn, expected_database, _ = _target_dsn(dsn_name)
    metadata = _metadata_from_json(metadata_json)
    with psycopg.connect(dsn, autocommit=True) as connection:
        actual_database, actual_user = connection.execute("SELECT current_database(), current_user").fetchone()
        if (actual_database, actual_user) != (expected_database, OWNER_ROLE):
            raise ImportFailure("Verbindung landete nicht auf dem expliziten WOC-Ziel als Owner.")
        row = _read_batch(connection, metadata)
        if row is None:
            return {"exists": False}
        _assert_metadata_matches(row, metadata)
        return {
            "exists": True,
            "batch_id": metadata["batch_id"],
            "counts": _counts_for_batch(connection, metadata["batch_id"]),
            "diagnostics": row[11],
        }


def create_stage(dsn_name: str, stage_db: str) -> dict[str, Any]:
    stage_db = _stage_database_name(stage_db)
    target_dsn, target_database, target_user = _target_dsn(dsn_name)
    with psycopg.connect(target_dsn, autocommit=True) as target:
        actual_database, actual_user = target.execute("SELECT current_database(), current_user").fetchone()
        if (actual_database, actual_user) != (target_database, target_user):
            raise ImportFailure("Verbindung landete nicht auf dem expliziten WOC-Ziel.")

    admin_dsn = _admin_dsn()
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        if admin.execute("SELECT current_user, current_database()").fetchone() != (ADMIN_USER, ADMIN_DATABASE):
            raise ImportFailure("Adminverbindung landete nicht auf der WOC-PostgreSQL-Instanz.")
        if admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (stage_db,)).fetchone():
            raise ImportFailure("Zufälliger Staging-Datenbankname existiert bereits; es wurde nichts verändert.")
        admin.execute(
            sql.SQL("CREATE DATABASE {} OWNER {} TEMPLATE template0 ENCODING 'UTF8'").format(
                sql.Identifier(stage_db), sql.Identifier(OWNER_ROLE)
            )
        )

    stage_admin_dsn = _admin_dsn(stage_db)
    try:
        with psycopg.connect(stage_admin_dsn, autocommit=True) as stage_admin:
            stage_admin.execute("CREATE EXTENSION postgis")
            stage_admin.execute(sql.SQL("CREATE SCHEMA geo_flex AUTHORIZATION {}").format(sql.Identifier(OWNER_ROLE)))
            stage_admin.execute(sql.SQL("CREATE SCHEMA geo_middle AUTHORIZATION {}").format(sql.Identifier(OWNER_ROLE)))
            postgis_version = stage_admin.execute("SELECT postgis_lib_version()").fetchone()[0]
    except Exception:
        # Preserve a partially prepared DB so the caller can report the exact name.
        raise
    return {"stage_database": stage_db, "target_database": target_database, "postgis_version": postgis_version}


def _geometry_is_valid(expression: str) -> str:
    return (
        f"{expression} IS NOT NULL AND NOT ST_IsEmpty({expression}) AND ST_IsValid({expression}) "
        f"AND ST_SRID({expression}) = 4326 AND ST_NDims({expression}) = 2 "
        f"AND GeometryType({expression}) IN ({', '.join(repr(kind) for kind in GEOMETRY_TYPES)})"
    )


def _routing_summary(stage: psycopg.Connection) -> dict[str, Any]:
    way_rows = stage.execute(
        f"""WITH way_info AS (
                SELECT w.osm_id, w.geom, count(*) AS reference_count, count(n.id) AS resolved_count
                FROM geo_flex.routing_way AS w
                CROSS JOIN LATERAL jsonb_array_elements_text(w.nodes) AS ref(node_key)
                LEFT JOIN geo_middle.woc_nodes AS n ON n.id = ref.node_key::bigint
                GROUP BY w.osm_id, w.geom
            )
            SELECT count(*) AS output,
                   COALESCE(sum(reference_count - resolved_count), 0)::bigint AS missing_references,
                   count(*) FILTER (WHERE resolved_count < reference_count) AS missing_ways,
                   count(*) FILTER (WHERE (geom IS NULL OR NOT ({_geometry_is_valid('geom')} AND GeometryType(geom) = 'LINESTRING'))
                                     AND resolved_count = reference_count) AS invalid_geometry_ways,
                   count(*) FILTER (WHERE resolved_count = reference_count
                                     AND {_geometry_is_valid('geom')}
                                     AND GeometryType(geom) = 'LINESTRING') AS accepted
            FROM way_info"""
    ).fetchone()
    relation_rows = stage.execute(
        """WITH relation_members AS (
                SELECT relation.osm_id, member.value->>'type' AS member_type,
                       member.value->>'key' AS member_key
                FROM geo_flex.routing_relation AS relation
                CROSS JOIN LATERAL jsonb_array_elements(relation.members) AS member(value)
            ), missing AS (
                SELECT relation_members.osm_id, relation_members.member_type
                FROM relation_members
                WHERE CASE relation_members.member_type
                    WHEN 'N' THEN NOT EXISTS (
                        SELECT 1 FROM geo_middle.woc_nodes n WHERE n.id = relation_members.member_key::bigint
                    )
                    WHEN 'W' THEN NOT EXISTS (
                        SELECT 1 FROM geo_middle.woc_ways w WHERE w.id = relation_members.member_key::bigint
                    )
                    WHEN 'R' THEN NOT EXISTS (
                        SELECT 1 FROM geo_middle.woc_rels r WHERE r.id = relation_members.member_key::bigint
                    )
                    ELSE true
                END
            )
            SELECT (SELECT count(*) FROM geo_flex.routing_relation),
                   (SELECT count(*) FROM missing),
                   (SELECT count(DISTINCT osm_id) FROM missing),
                   (SELECT count(*) FILTER (WHERE member_type = 'N') FROM missing),
                   (SELECT count(*) FILTER (WHERE member_type = 'W') FROM missing),
                   (SELECT count(*) FILTER (WHERE member_type = 'R') FROM missing)"""
    ).fetchone()
    node_count = stage.execute(
        """WITH complete_ways AS (
                SELECT w.osm_id, w.nodes
                FROM geo_flex.routing_way AS w
                CROSS JOIN LATERAL jsonb_array_elements_text(w.nodes) AS ref(node_key)
                LEFT JOIN geo_middle.woc_nodes AS n ON n.id = ref.node_key::bigint
                GROUP BY w.osm_id, w.nodes, w.geom
                HAVING count(*) >= 2 AND count(n.id) = count(*)
                   AND w.geom IS NOT NULL AND NOT ST_IsEmpty(w.geom) AND ST_IsValid(w.geom)
                   AND ST_SRID(w.geom) = 4326 AND ST_NDims(w.geom) = 2
                   AND GeometryType(w.geom) = 'LINESTRING'
            ), node_ids AS (
                SELECT ref.node_key::bigint AS id FROM complete_ways
                CROSS JOIN LATERAL jsonb_array_elements_text(complete_ways.nodes) AS ref(node_key)
                UNION
                SELECT (member.value->>'key')::bigint FROM geo_flex.routing_relation AS relation
                CROSS JOIN LATERAL jsonb_array_elements(relation.members) AS member(value)
                WHERE member.value->>'type' = 'N'
                UNION
                SELECT osm_id FROM geo_flex.routing_tagged_node
            )
            SELECT count(*) FROM (SELECT DISTINCT id FROM node_ids) wanted
            JOIN geo_middle.woc_nodes AS node ON node.id = wanted.id"""
    ).fetchone()[0]
    output = way_rows[0]
    accepted = way_rows[4]
    return {
        "waysOutput": output,
        "waysPromoted": accepted,
        "waysMissingNodeReferences": way_rows[1],
        "waysMissingNodes": way_rows[2],
        "waysInvalidGeometry": way_rows[3],
        "waysExcluded": output - accepted,
        "nodesPromoted": node_count,
        "relationsOutput": relation_rows[0],
        "relationsPromoted": relation_rows[0],
        "relationsWithMissingMembers": relation_rows[2],
        "missingRelationMembers": {
            "total": relation_rows[1], "nodes": relation_rows[3],
            "ways": relation_rows[4], "relations": relation_rows[5],
        },
    }


def inspect_stage(stage_db: str) -> dict[str, Any]:
    stage_db = _stage_database_name(stage_db)
    admin_dsn = _admin_dsn(stage_db)
    with psycopg.connect(admin_dsn, autocommit=True) as stage:
        current_database, current_user = stage.execute("SELECT current_database(), current_user").fetchone()
        if current_database != stage_db or current_user != ADMIN_USER:
            raise ImportFailure("Staging-Verbindung landete nicht in der erwarteten Datenbank.")
        table_exists = stage.execute("SELECT to_regclass('geo_flex.feature')").fetchone()[0]
        if table_exists is None:
            raise ImportFailure("Flex-Importtabelle geo_flex.feature fehlt.")
        layer_rows = stage.execute(
            f"""WITH stats AS (
                    SELECT layer, count(*) AS output,
                           count(*) FILTER (WHERE geom IS NULL) AS null_geometry,
                           count(*) FILTER (WHERE geom IS NOT NULL AND ST_IsEmpty(geom)) AS empty_geometry,
                           count(*) FILTER (WHERE geom IS NOT NULL AND NOT ST_IsEmpty(geom)
                               AND NOT ({_geometry_is_valid('geom')})) AS invalid_geometry,
                           count(*) FILTER (WHERE {_geometry_is_valid('geom')}) AS accepted
                    FROM geo_flex.feature GROUP BY layer
                ), duplicates AS (
                    SELECT layer, sum(n - 1)::bigint AS duplicate_rows
                    FROM (
                        SELECT layer, osm_type, osm_id, count(*) AS n
                        FROM geo_flex.feature GROUP BY layer, osm_type, osm_id HAVING count(*) > 1
                    ) repeated GROUP BY layer
                )
                SELECT stats.layer, stats.output, stats.null_geometry, stats.empty_geometry,
                       stats.invalid_geometry, COALESCE(duplicates.duplicate_rows, 0), stats.accepted
                FROM stats LEFT JOIN duplicates USING (layer) ORDER BY stats.layer"""
        ).fetchall()
        layer_counts: dict[str, dict[str, int]] = {
            layer: {
                "output": 0, "null": 0, "empty": 0, "invalid": 0,
                "duplicate": 0, "accepted": 0, "promoted": 0,
            }
            for layer in LAYERS
        }
        unknown_layers: list[str] = []
        for layer, output, null_geom, empty_geom, invalid_geom, duplicates, accepted in layer_rows:
            if layer not in layer_counts:
                unknown_layers.append(layer)
                continue
            layer_counts[layer] = {
                "output": output,
                "null": null_geom,
                "empty": empty_geom,
                "invalid": invalid_geom,
                "duplicate": duplicates,
                "accepted": accepted,
                "promoted": 0,
            }
        if unknown_layers:
            raise ImportFailure(f"Flex lieferte unbekannte Layer: {sorted(unknown_layers)}.")

        output_rows = sum(item["output"] for item in layer_counts.values())
        accepted_rows = sum(item["accepted"] for item in layer_counts.values())
        geometry_excluded = sum(item["null"] + item["empty"] + item["invalid"] for item in layer_counts.values())
        duplicate_rows = sum(item["duplicate"] for item in layer_counts.values())
        if accepted_rows + geometry_excluded != output_rows:
            raise ImportFailure("Flex-Zeilen stimmen nicht mit akzeptierten Zeilen plus Geometrieausschlüssen überein.")
        if duplicate_rows:
            raise ImportFailure(f"Flex hat {duplicate_rows} doppelte Schlüssel im selben Batch erzeugt.")

        invalid_keys = stage.execute(
            """SELECT count(*) FROM geo_flex.feature
               WHERE osm_type NOT IN ('N', 'W', 'R') OR osm_id <= 0 OR layer = ''"""
        ).fetchone()[0]
        if invalid_keys:
            raise ImportFailure(f"Flex hat {invalid_keys} ungültige OSM-Schlüssel ausgegeben.")

        routing = _routing_summary(stage)
        database_bytes = stage.execute("SELECT pg_database_size(current_database())").fetchone()[0]
        schema_bytes = stage.execute(
            """SELECT COALESCE(sum(pg_total_relation_size(format('%I.%I', schemaname, tablename)::regclass)), 0)::bigint
               FROM pg_tables WHERE schemaname IN ('geo_flex', 'geo_middle')"""
        ).fetchone()[0]

    return {
        "layers": layer_counts,
        "flexRows": output_rows,
        "acceptedRows": accepted_rows,
        "geometryExcludedRows": geometry_excluded,
        "duplicateRows": duplicate_rows,
        "routing": routing,
        "storage": {"stagingDatabaseBytes": database_bytes, "stagingTablesBytes": schema_bytes},
    }


def _copy_statement_map() -> dict[str, str]:
    text = PROMOTE_SQL.read_text(encoding="utf-8")
    sections = re.split(r"(?m)^-- name: ([a-z_]+)\s*$", text)
    if len(sections) < 3:
        raise ImportFailure("promote.sql enthält keine benannten COPY-Anweisungen.")
    statements = {
        sections[index]: sections[index + 1].strip()
        for index in range(1, len(sections), 2)
    }
    expected = {
        "features_source", "features_target", "nodes_source", "nodes_target",
        "ways_source", "ways_target", "relations_source", "relations_target",
    }
    if set(statements) != expected:
        raise ImportFailure("promote.sql hat nicht exakt die erwarteten vier COPY-Paare.")
    return statements


def _copy_stream(source: psycopg.Connection, target: psycopg.Connection, source_sql: str, target_sql: str) -> None:
    with source.cursor().copy(source_sql) as output_copy:
        with target.cursor().copy(target_sql) as input_copy:
            for payload in output_copy:
                input_copy.write(payload)


def _target_counts(connection: psycopg.Connection, batch_id: str) -> dict[str, Any]:
    return _counts_for_batch(connection, batch_id)


def promote(
    dsn_name: str,
    stage_db: str,
    metadata_json: str,
    performance_json: str,
    fail_after_copy: str | None = None,
) -> dict[str, Any]:
    stage_db = _stage_database_name(stage_db)
    target_dsn, target_database, _ = _target_dsn(dsn_name)
    metadata = _metadata_from_json(metadata_json)
    try:
        performance = json.loads(performance_json)
    except json.JSONDecodeError as error:
        raise ImportFailure("Importmesswerte sind kein gültiges JSON.") from error
    if not isinstance(performance, dict):
        raise ImportFailure("Importmesswerte müssen ein JSON-Objekt sein.")
    if fail_after_copy and target_database != "woc_geo_test":
        raise ImportFailure("Der Rollback-Testschalter ist ausschließlich für woc_geo_test verfügbar.")

    stage_dsn = _admin_dsn(stage_db)
    stage_result = inspect_stage(stage_db)
    copy_statements = _copy_statement_map()
    for name, statement in list(copy_statements.items()):
        if name.endswith("_source"):
            copy_statements[name] = statement.replace("__BATCH_ID__", metadata["batch_id"])

    with psycopg.connect(stage_dsn, autocommit=True) as source:
        with psycopg.connect(target_dsn, autocommit=True) as target:
            actual_database, actual_user = target.execute("SELECT current_database(), current_user").fetchone()
            if (actual_database, actual_user) != (target_database, OWNER_ROLE):
                raise ImportFailure("Zielverbindung landete nicht auf dem expliziten WOC-Ziel als Owner.")
            target_before_bytes = target.execute("SELECT pg_database_size(current_database())").fetchone()[0]
            with target.transaction():
                target.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (metadata["batch_id"],))
                existing = _read_batch(target, metadata)
                if existing is not None:
                    _assert_metadata_matches(existing, metadata)
                    return {
                        "inserted": False,
                        "batch_id": metadata["batch_id"],
                        "counts": _target_counts(target, metadata["batch_id"]),
                        "diagnostics": existing[11],
                    }

                target.execute(
                    """INSERT INTO geo.import_batch (
                           batch_id, region_id, source, pipeline_version, sha256, source_url,
                           size_bytes, data_as_of, replication_sequence, replication_url, license, diagnostics
                       ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (*_batch_parameters(metadata), Jsonb({"status": "promoting"})),
                )
                copy_order = ("features", "nodes", "ways", "relations")
                for name in copy_order:
                    _copy_stream(
                        source,
                        target,
                        copy_statements[f"{name}_source"],
                        copy_statements[f"{name}_target"],
                    )
                    if fail_after_copy == name:
                        raise ImportFailure(f"Erzwungener Testfehler nach COPY {name}.")

                counts = _target_counts(target, metadata["batch_id"])
                for layer in LAYERS:
                    stage_result["layers"][layer]["promoted"] = counts["layers"][layer]
                if counts["features"] != stage_result["acceptedRows"]:
                    raise ImportFailure("Zielzählung stimmt nicht mit den akzeptierten Flex-Zeilen überein.")
                for layer in LAYERS:
                    if counts["layers"][layer] != stage_result["layers"][layer]["accepted"]:
                        raise ImportFailure(f"Zielzählung für Layer {layer} stimmt nicht mit Flex überein.")

                target_after_bytes = target.execute("SELECT pg_database_size(current_database())").fetchone()[0]
                diagnostics = {
                    "pipelineVersion": "flex-v1",
                    "osm2pgsqlVersion": "2.3.0",
                    "layers": stage_result["layers"],
                    "flexRows": stage_result["flexRows"],
                    "acceptedRows": stage_result["acceptedRows"],
                    "geometryExcludedRows": stage_result["geometryExcludedRows"],
                    "duplicateRows": stage_result["duplicateRows"],
                    "routing": stage_result["routing"],
                    "storage": {
                        **stage_result["storage"],
                        "targetDatabaseBytesBefore": target_before_bytes,
                        "targetDatabaseBytesAfter": target_after_bytes,
                        "combinedDatabaseBytesAtPromotion": stage_result["storage"]["stagingDatabaseBytes"] + target_after_bytes,
                    },
                    "performance": performance,
                }
                target.execute(
                    "UPDATE geo.import_batch SET diagnostics = %s WHERE batch_id = %s",
                    (Jsonb(diagnostics), metadata["batch_id"]),
                )
            return {
                "inserted": True,
                "batch_id": metadata["batch_id"],
                "counts": counts,
                "diagnostics": diagnostics,
            }


def cleanup_stage(stage_db: str) -> dict[str, Any]:
    stage_db = _stage_database_name(stage_db)
    with psycopg.connect(_admin_dsn(), autocommit=True) as admin:
        row = admin.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = %s",
            (stage_db,),
        ).fetchone()
        if row is None:
            return {"removed": False, "stage_database": stage_db}
        owner = row[0]
        with psycopg.connect(_admin_dsn(stage_db), autocommit=True) as stage:
            flex_schema = stage.execute("SELECT to_regnamespace('geo_flex') IS NOT NULL").fetchone()[0]
            middle_schema = stage.execute("SELECT to_regnamespace('geo_middle') IS NOT NULL").fetchone()[0]
        if owner != OWNER_ROLE or not flex_schema or not middle_schema:
            raise ImportFailure("Staging-Datenbank gehört nicht zu diesem GEO-003-Lauf; sie bleibt erhalten.")
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(stage_db)))
    return {"removed": True, "stage_database": stage_db}


def duplicate_stage_feature(stage_db: str) -> dict[str, Any]:
    stage_db = _stage_database_name(stage_db)
    with psycopg.connect(_admin_dsn(stage_db), autocommit=True) as stage:
        with stage.transaction():
            stage.execute(
                """INSERT INTO geo_flex.feature (osm_type, osm_id, layer, tags, geom)
                   SELECT osm_type, osm_id, layer, tags, geom
                   FROM geo_flex.feature WHERE geom IS NOT NULL
                   ORDER BY osm_type, osm_id, layer LIMIT 1"""
            )
    return {"duplicate_inserted": True, "stage_database": stage_db}


def invalidate_stage_feature(stage_db: str) -> dict[str, Any]:
    stage_db = _stage_database_name(stage_db)
    with psycopg.connect(_admin_dsn(stage_db), autocommit=True) as stage:
        with stage.transaction():
            cursor = stage.execute(
                """WITH selected AS (
                       SELECT osm_type, osm_id, layer FROM geo_flex.feature
                       WHERE geom IS NOT NULL ORDER BY osm_type, osm_id, layer LIMIT 1
                   )
                   UPDATE geo_flex.feature AS feature
                   SET geom = ST_GeomFromText('POLYGON((0 0, 2 2, 0 2, 2 0, 0 0))', 4326)
                   FROM selected
                   WHERE feature.osm_type = selected.osm_type
                     AND feature.osm_id = selected.osm_id
                     AND feature.layer = selected.layer"""
            )
            if cursor.rowcount != 1:
                raise ImportFailure("Test-PBF hatte keine Flex-Geometrie für den Invaliditätscheck.")
    return {"invalidated": True, "stage_database": stage_db}


def test_snapshot(dsn_name: str, batch_id: str) -> dict[str, Any]:
    dsn, expected_database, _ = _target_dsn(dsn_name)
    if expected_database != "woc_geo_test" or not BATCH_PATTERN.fullmatch(batch_id):
        raise ImportFailure("Test-Snapshots sind nur für eine gültige Batch-ID in woc_geo_test verfügbar.")
    with psycopg.connect(dsn, autocommit=True) as connection:
        batch = connection.execute(
            "SELECT diagnostics FROM geo.import_batch WHERE batch_id = %s", (batch_id,)
        ).fetchone()
        if batch is None:
            return {"batchExists": False, "counts": {}}
        counts = _target_counts(connection, batch_id)
        features = connection.execute(
            """SELECT source_type, source_key, layer, tags, GeometryType(geom),
                      ST_IsValid(geom), ST_SRID(geom),
                      CASE GeometryType(geom)
                          WHEN 'POLYGON' THEN ST_NumInteriorRings(geom)
                          WHEN 'MULTIPOLYGON' THEN ST_NumInteriorRings(ST_GeometryN(geom, 1))
                          ELSE 0
                      END AS first_polygon_holes
               FROM geo.source_feature WHERE batch_id = %s
               ORDER BY source_type, source_key COLLATE "C", layer""",
            (batch_id,),
        ).fetchall()
        nodes = connection.execute(
            """SELECT node_key, tags, ST_X(geom), ST_Y(geom)
               FROM geo.source_node WHERE batch_id = %s ORDER BY node_key COLLATE "C" """,
            (batch_id,),
        ).fetchall()
        ways = connection.execute(
            """SELECT way_key, node_refs, tags FROM geo.source_way
               WHERE batch_id = %s ORDER BY way_key COLLATE "C" """,
            (batch_id,),
        ).fetchall()
        relations = connection.execute(
            """SELECT relation_key, members, tags FROM geo.source_relation
               WHERE batch_id = %s ORDER BY relation_key COLLATE "C" """,
            (batch_id,),
        ).fetchall()
    return {
        "batchExists": True,
        "counts": counts,
        "diagnostics": batch[0],
        "features": [list(row) for row in features],
        "nodes": [list(row) for row in nodes],
        "ways": [list(row) for row in ways],
        "relations": [list(row) for row in relations],
    }


def cleanup_test_batch(dsn_name: str, batch_id: str) -> dict[str, Any]:
    dsn, expected_database, _ = _target_dsn(dsn_name)
    if expected_database != "woc_geo_test" or not BATCH_PATTERN.fullmatch(batch_id):
        raise ImportFailure("Test-Batches dürfen nur mit gültiger ID aus woc_geo_test entfernt werden.")
    with psycopg.connect(dsn, autocommit=True) as connection:
        with connection.transaction():
            batch = connection.execute(
                "SELECT source, region_id FROM geo.import_batch WHERE batch_id = %s FOR UPDATE",
                (batch_id,),
            ).fetchone()
            if batch is None:
                return {"removed": False, "batch_id": batch_id}
            if batch[0] != "osm" or not batch[1].startswith("test-"):
                raise ImportFailure("Nur synthetische GEO-003-Test-Batches mit test-Region-ID dürfen entfernt werden.")
            for table in ("source_feature", "source_node", "source_way", "source_relation"):
                connection.execute(
                    sql.SQL("DELETE FROM geo.{} WHERE batch_id = %s").format(sql.Identifier(table)),
                    (batch_id,),
                )
            connection.execute("DELETE FROM geo.import_batch WHERE batch_id = %s", (batch_id,))
    return {"removed": True, "batch_id": batch_id}


def _dispatch(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="phase", required=True)

    existing_parser = subparsers.add_parser("existing")
    existing_parser.add_argument("--dsn", required=True)
    existing_parser.add_argument("--metadata-json", required=True)

    prepare_parser = subparsers.add_parser("prepare")
    prepare_parser.add_argument("--dsn", required=True)
    prepare_parser.add_argument("--stage-db", required=True)

    inspect_parser = subparsers.add_parser("inspect")
    inspect_parser.add_argument("--stage-db", required=True)

    promote_parser = subparsers.add_parser("promote")
    promote_parser.add_argument("--dsn", required=True)
    promote_parser.add_argument("--stage-db", required=True)
    promote_parser.add_argument("--metadata-json", required=True)
    promote_parser.add_argument("--performance-json", required=True)
    promote_parser.add_argument("--test-fail-after-copy", choices=("features", "nodes", "ways", "relations"))

    cleanup_parser = subparsers.add_parser("cleanup")
    cleanup_parser.add_argument("--stage-db", required=True)

    duplicate_parser = subparsers.add_parser("test-duplicate-feature")
    duplicate_parser.add_argument("--stage-db", required=True)

    invalid_parser = subparsers.add_parser("test-invalid-feature")
    invalid_parser.add_argument("--stage-db", required=True)

    snapshot_parser = subparsers.add_parser("test-snapshot")
    snapshot_parser.add_argument("--dsn", required=True)
    snapshot_parser.add_argument("--batch-id", required=True)

    cleanup_batch_parser = subparsers.add_parser("test-cleanup-batch")
    cleanup_batch_parser.add_argument("--dsn", required=True)
    cleanup_batch_parser.add_argument("--batch-id", required=True)

    options = parser.parse_args(arguments)
    try:
        if options.phase == "existing":
            result = check_existing(options.dsn, options.metadata_json)
        elif options.phase == "prepare":
            result = create_stage(options.dsn, options.stage_db)
        elif options.phase == "inspect":
            result = inspect_stage(options.stage_db)
        elif options.phase == "promote":
            result = promote(
                options.dsn, options.stage_db, options.metadata_json,
                options.performance_json, options.test_fail_after_copy,
            )
        elif options.phase == "cleanup":
            result = cleanup_stage(options.stage_db)
        elif options.phase == "test-duplicate-feature":
            result = duplicate_stage_feature(options.stage_db)
        elif options.phase == "test-invalid-feature":
            result = invalidate_stage_feature(options.stage_db)
        elif options.phase == "test-snapshot":
            result = test_snapshot(options.dsn, options.batch_id)
        else:
            result = cleanup_test_batch(options.dsn, options.batch_id)
    except (ImportFailure, OSError, psycopg.Error, ValueError, KeyError) as error:
        print(f"GEO-003-Datenbankphase fehlgeschlagen: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(_dispatch())
