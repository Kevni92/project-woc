"""Seed the fictional Breakwater world package into the isolated geo test DB."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb


REGION_ID = "breakwater"
SOURCE = "breakwater"
PIPELINE_VERSION = "breakwater-v1"
SOURCE_URL = "repo:content/public/worlds/breakwater"
LICENSE = "project-fixture"
TEST_DATABASE = "woc_geo_test"
WRITER_ROLE = "woc_geo_writer"
ORIGIN_EASTING = 400_000
ORIGIN_NORTHING = 5_500_000
FIXTURE_TAG = {"fixture": "breakwater"}
LAYERS = ("address", "building", "landuse", "path", "poi", "road", "transport", "water")
SAFE_SOURCE_KEY = re.compile(r"^[A-Za-z0-9._-]+$", re.ASCII)
ENV_NAME = re.compile(r"^[A-Z_][A-Z0-9_]*_DSN_FILE$", re.ASCII)
HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$", re.ASCII)


class SeedError(RuntimeError):
    """Input or database target cannot be seeded safely."""


@dataclass(frozen=True)
class Package:
    manifest_sha256: str
    manifest_size_bytes: int
    manifest: dict[str, Any]
    world: dict[str, Any]
    visual: dict[str, Any]
    provenance: dict[str, Any]


@dataclass(frozen=True)
class PreparedFixture:
    features: tuple[dict[str, Any], ...]
    nodes: tuple[dict[str, Any], ...]
    ways: tuple[dict[str, Any], ...]
    package_sha256: str

    @property
    def batch_id(self) -> str:
        identity = f"{REGION_ID}\n{PIPELINE_VERSION}\n{self.package_sha256}"
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()

    @property
    def counts(self) -> dict[str, int]:
        counts = {layer: 0 for layer in LAYERS}
        for feature in self.features:
            counts[feature["layer"]] += 1
        counts["source_nodes"] = len(self.nodes)
        counts["source_ways"] = len(self.ways)
        return counts


def _json_object(data: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SeedError(f"{label} ist kein gültiges UTF-8-JSON.") from error
    if not isinstance(value, dict):
        raise SeedError(f"{label} muss ein JSON-Objekt enthalten.")
    return value


def _safe_package_file(root: Path, relative_path: object, expected_path: str) -> Path:
    if not isinstance(relative_path, str) or relative_path != expected_path:
        raise SeedError(f"Manifest-Dateipfad muss {expected_path!r} sein.")
    relative = Path(relative_path)
    if relative.is_absolute() or ".." in relative.parts:
        raise SeedError("Manifest enthält einen unsicheren Dateipfad.")
    file_path = root / relative
    try:
        resolved_root = root.resolve(strict=True)
        resolved_file = file_path.resolve(strict=True)
    except OSError as error:
        raise SeedError(f"Paketdatei {expected_path!r} fehlt oder ist nicht lesbar.") from error
    if resolved_root not in resolved_file.parents:
        raise SeedError("Paketdatei liegt außerhalb des World Packages.")
    return resolved_file


def read_package(package_dir: Path) -> Package:
    try:
        root = package_dir.resolve(strict=True)
        manifest_bytes = (root / "manifest.json").read_bytes()
    except OSError as error:
        raise SeedError("World Package oder manifest.json ist nicht lesbar.") from error
    manifest = _json_object(manifest_bytes, "manifest.json")
    if type(manifest.get("packageVersion")) is not int or manifest["packageVersion"] != 1:
        raise SeedError("Nicht unterstützte Paket- oder World-Schemaversion; Fixture-Version erhöhen.")
    if type(manifest.get("worldSchemaVersion")) is not int or manifest["worldSchemaVersion"] != 2:
        raise SeedError("Nicht unterstützte Paket- oder World-Schemaversion; Fixture-Version erhöhen.")
    file_entries = manifest.get("files")
    if not isinstance(file_entries, dict):
        raise SeedError("Manifest-Dateiliste fehlt.")

    loaded: dict[str, dict[str, Any]] = {}
    for role, expected_path in (("world", "world.json"), ("visual", "visual.json"), ("provenance", "provenance.json")):
        entry = file_entries.get(role)
        if not isinstance(entry, dict):
            raise SeedError(f"Manifest-Eintrag {role!r} fehlt.")
        path = _safe_package_file(root, entry.get("path"), expected_path)
        try:
            payload = path.read_bytes()
        except OSError as error:
            raise SeedError(f"Paketdatei {expected_path!r} ist nicht lesbar.") from error
        expected_size = entry.get("bytes")
        expected_hash = entry.get("sha256")
        actual_hash = hashlib.sha256(payload).hexdigest()
        if type(expected_size) is not int or expected_size != len(payload):
            raise SeedError(f"Größenabweichung bei {expected_path}.")
        if not isinstance(expected_hash, str) or not HEX_SHA256.fullmatch(expected_hash):
            raise SeedError(f"Ungültiger Manifest-SHA-256 für {expected_path}.")
        if actual_hash != expected_hash:
            raise SeedError(f"SHA-256-Abweichung bei {expected_path}.")
        loaded[role] = _json_object(payload, expected_path)

    world = loaded["world"]
    visual = loaded["visual"]
    provenance = loaded["provenance"]
    world_hash = file_entries["world"]["sha256"]
    if manifest.get("semanticHash") != world_hash:
        raise SeedError("Manifest-semanticHash stimmt nicht mit world.json überein.")
    if type(world.get("version")) is not int or world["version"] != 2 or world.get("id") != manifest.get("worldId"):
        raise SeedError("world.json entspricht nicht dem Manifestvertrag der Fixture v1.")
    if (
        type(visual.get("visualVersion")) is not int
        or visual["visualVersion"] != 1
        or visual.get("worldId") != world.get("id")
        or type(visual.get("worldVersion")) is not int
        or visual["worldVersion"] != 2
    ):
        raise SeedError("visual.json entspricht nicht dem Manifestvertrag der Fixture v1.")
    if type(provenance.get("provenanceVersion")) is not int or provenance["provenanceVersion"] != 1:
        raise SeedError("Nicht unterstütztes Provenance-Format; Fixture-Version erhöhen.")
    return Package(
        manifest_sha256=hashlib.sha256(manifest_bytes).hexdigest(),
        manifest_size_bytes=len(manifest_bytes),
        manifest=manifest,
        world=world,
        visual=visual,
        provenance=provenance,
    )


def _source_key(value: object, label: str) -> str:
    if not isinstance(value, str) or not SAFE_SOURCE_KEY.fullmatch(value):
        raise SeedError(f"Ungültige oder fehlende Quell-ID bei {label}.")
    return value


def _position(value: object, label: str) -> tuple[float | int, float | int]:
    if not isinstance(value, list) or len(value) != 2:
        raise SeedError(f"{label} muss eine [x,z]-Koordinate enthalten.")
    result: list[float | int] = []
    for coordinate in value:
        try:
            finite = math.isfinite(coordinate)
        except (OverflowError, TypeError):
            finite = False
        if isinstance(coordinate, bool) or not isinstance(coordinate, (int, float)) or not finite:
            raise SeedError(f"{label} enthält eine ungültige Koordinate.")
        result.append(coordinate)
    return result[0], result[1]


def _project(position: tuple[float | int, float | int]) -> list[float | int]:
    x, z = position
    return [ORIGIN_EASTING + x, ORIGIN_NORTHING - z]


def _line_geometry(path: object, label: str) -> dict[str, Any]:
    if not isinstance(path, list) or len(path) < 2:
        raise SeedError(f"{label} benötigt mindestens zwei Pfadpunkte.")
    projected = [_project(_position(point, label)) for point in path]
    if len({tuple(point) for point in projected}) < 2:
        raise SeedError(f"{label} benötigt mindestens zwei verschiedene Pfadpunkte.")
    return {"type": "LineString", "coordinates": projected}


def _polygon_geometry(ring: object, label: str) -> dict[str, Any]:
    if not isinstance(ring, list) or len(ring) < 3:
        raise SeedError(f"{label} benötigt mindestens drei Ringpunkte.")
    projected = [_project(_position(point, label)) for point in ring]
    if len({tuple(point) for point in projected}) < 3:
        raise SeedError(f"{label} benötigt mindestens drei verschiedene Ringpunkte.")
    if projected[0] != projected[-1]:
        projected.append(projected[0].copy())
    return {"type": "Polygon", "coordinates": [projected]}


def _point_geometry(position: object, label: str) -> dict[str, Any]:
    return {"type": "Point", "coordinates": _project(_position(position, label))}


def _tags(source: dict[str, Any], omitted: set[str]) -> dict[str, Any]:
    result = dict(FIXTURE_TAG)
    result.update({key: value for key, value in source.items() if key not in omitted})
    return result


def prepare_fixture(package: Package) -> PreparedFixture:
    world = package.world
    visual = package.visual
    features: list[dict[str, Any]] = []
    feature_keys: set[tuple[str, str, str]] = set()

    def add_feature(key_value: object, layer: str, tags: dict[str, Any], geometry: dict[str, Any], label: str) -> None:
        key = _source_key(key_value, label)
        identity = ("F", key, layer)
        if identity in feature_keys:
            raise SeedError(f"Kollision bei Feature-ID {key!r} in Layer {layer!r}.")
        feature_keys.add(identity)
        features.append({"source_key": key, "layer": layer, "tags": tags, "geom": geometry})

    for building in _object_array(world, "buildings"):
        add_feature(
            building.get("id"),
            "building",
            _tags(building, {"id", "footprint"}),
            _polygon_geometry(building.get("footprint"), f"Gebäude {building.get('id')!r}"),
            "Gebäude",
        )
    for road in _object_array(world, "roads"):
        add_feature(
            road.get("id"),
            "road",
            _tags(road, {"id", "path"}),
            _line_geometry(road.get("path"), f"Straße {road.get('id')!r}"),
            "Straße",
        )
    for location in _object_array(world, "locations"):
        key = _source_key(location.get("id"), "POI")
        poi_tags = _tags(location, {"id", "position"})
        if not isinstance(poi_tags.get("name"), str) or not poi_tags["name"]:
            raise SeedError(f"POI {key!r} hat keinen Namen.")
        add_feature(
            key,
            "poi",
            poi_tags,
            _point_geometry(location.get("position"), f"POI {key!r}"),
            "POI",
        )
    for decoration in _object_array(visual, "decorations"):
        if decoration.get("kind") != "pier":
            continue
        add_feature(
            decoration.get("id"),
            "transport",
            _tags(decoration, {"id", "polygon"}),
            _polygon_geometry(decoration.get("polygon"), f"Transportfläche {decoration.get('id')!r}"),
            "Transportfläche",
        )
    for index, polygon in enumerate(_array(world, "land"), start=1):
        add_feature(
            f"land-{index}",
            "landuse",
            {**FIXTURE_TAG, "kind": "land"},
            _polygon_geometry(polygon, f"Landfläche land-{index}"),
            "Landfläche",
        )
    for index, polygon in enumerate(_array(world, "greens"), start=1):
        add_feature(
            f"green-{index}",
            "landuse",
            {**FIXTURE_TAG, "kind": "green"},
            _polygon_geometry(polygon, f"Grünfläche green-{index}"),
            "Grünfläche",
        )
    for coast in _object_array(visual, "coasts"):
        add_feature(
            coast.get("id"),
            "water",
            _tags(coast, {"id", "path"}),
            _line_geometry(coast.get("path"), f"Wassergrenzlinie {coast.get('id')!r}"),
            "Wassergrenzlinie",
        )

    navigation = world.get("navigation")
    if not isinstance(navigation, dict):
        raise SeedError("navigation muss ein JSON-Objekt sein.")
    node_objects = _object_array(navigation, "nodes")
    edge_objects = _object_array(navigation, "edges")
    node_positions: dict[str, tuple[float | int, float | int]] = {}
    nodes: list[dict[str, Any]] = []
    for item in node_objects:
        key = _source_key(item.get("id"), "Navigationsknoten")
        if key in node_positions:
            raise SeedError(f"Kollision bei Navigationsknoten {key!r}.")
        position = _position(item.get("position"), f"Navigationsknoten {key!r}")
        node_positions[key] = position
        nodes.append({"node_key": key, "tags": dict(FIXTURE_TAG), "geom": _point_geometry(item.get("position"), f"Navigationsknoten {key!r}")})

    ways: list[dict[str, Any]] = []
    way_keys: set[str] = set()
    support_keys: set[str] = set()
    for edge in edge_objects:
        key = _source_key(edge.get("id"), "Navigationskante")
        if key in way_keys:
            raise SeedError(f"Kollision bei Navigationskante {key!r}.")
        way_keys.add(key)
        a = _source_key(edge.get("a"), f"Kante {key!r} Startknoten")
        b = _source_key(edge.get("b"), f"Kante {key!r} Endknoten")
        if a not in node_positions or b not in node_positions:
            raise SeedError(f"Kante {key!r} verweist auf einen unbekannten Endknoten.")
        path = edge.get("path")
        if not isinstance(path, list) or len(path) < 2:
            raise SeedError(f"Kante {key!r} benötigt mindestens zwei Pfadpunkte.")
        path_positions = [_position(point, f"Kante {key!r}") for point in path]
        if path_positions[0] != node_positions[a] or path_positions[-1] != node_positions[b]:
            raise SeedError(f"Falscher Pfadendpunkt bei Kante {key!r}; erwartet {a!r} → {b!r}.")
        refs = [a]
        for index, position in enumerate(path_positions[1:-1], start=1):
            support_key = f"{key}.vertex.{index}"
            _source_key(support_key, "Pfadstützpunkt")
            if support_key in node_positions or support_key in support_keys:
                raise SeedError(f"Kollision bei Pfadstützpunkt {support_key!r}.")
            support_keys.add(support_key)
            nodes.append({
                "node_key": support_key,
                "tags": dict(FIXTURE_TAG),
                "geom": {"type": "Point", "coordinates": _project(position)},
            })
            refs.append(support_key)
        refs.append(b)
        mode = edge.get("mode")
        length_mm = edge.get("lengthMm")
        if not isinstance(mode, str) or not mode or type(length_mm) is not int or length_mm <= 0:
            raise SeedError(f"Kante {key!r} benötigt mode und positive lengthMm.")
        ways.append({
            "way_key": key,
            "node_refs": refs,
            "tags": {**FIXTURE_TAG, "mode": mode, "lengthMm": length_mm},
            "geom": _line_geometry(path, f"Kante {key!r}"),
        })

    return PreparedFixture(
        features=tuple(features),
        nodes=tuple(nodes),
        ways=tuple(ways),
        package_sha256=package.manifest_sha256,
    )


def _array(value: dict[str, Any], key: str) -> list[Any]:
    result = value.get(key)
    if not isinstance(result, list):
        raise SeedError(f"{key} muss ein JSON-Array sein.")
    return result


def _object_array(value: dict[str, Any], key: str) -> list[dict[str, Any]]:
    result = _array(value, key)
    if any(not isinstance(item, dict) for item in result):
        raise SeedError(f"{key} muss ausschließlich JSON-Objekte enthalten.")
    return result


def batch_metadata(package: Package, fixture: PreparedFixture) -> dict[str, Any]:
    return {
        "batch_id": fixture.batch_id,
        "region_id": REGION_ID,
        "source": SOURCE,
        "pipeline_version": PIPELINE_VERSION,
        "sha256": package.manifest_sha256,
        "source_url": SOURCE_URL,
        "size_bytes": package.manifest_size_bytes,
        "license": LICENSE,
        "diagnostics": {"fixture": "breakwater", "fictional": True},
    }


def validate_dsn(dsn: str) -> str:
    try:
        parameters = conninfo_to_dict(dsn)
    except psycopg.ProgrammingError as error:
        raise SeedError("Ungültige DSN-Datei.") from error
    if parameters.get("dbname") != TEST_DATABASE:
        raise SeedError(f"Seeder erlaubt ausschließlich {TEST_DATABASE!r}.")
    if parameters.get("host") != "db" or parameters.get("port", "5432") != "5432":
        raise SeedError("DSN muss innerhalb des privaten Compose-Netzes auf host=db:5432 zeigen.")
    if parameters.get("user") != WRITER_ROLE:
        raise SeedError(f"Seeder benötigt die begrenzte Rolle {WRITER_ROLE!r}.")
    return dsn


def read_dsn(variable_name: str) -> str:
    if not ENV_NAME.fullmatch(variable_name):
        raise SeedError("--dsn muss den Namen einer *_DSN_FILE-Umgebungsvariable erhalten.")
    file_value = os.environ.get(variable_name)
    if not file_value:
        raise SeedError(f"DSN-Dateipfad aus {variable_name} fehlt.")
    try:
        dsn = Path(file_value).read_text(encoding="utf-8").strip()
    except OSError as error:
        raise SeedError(f"DSN-Datei aus {variable_name} ist nicht lesbar.") from error
    if not dsn:
        raise SeedError("DSN-Datei ist leer.")
    return validate_dsn(dsn)


def _geometry_payload(geometry: dict[str, Any]) -> str:
    return json.dumps(geometry, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _expected_geometry_rows(connection: psycopg.Connection, records: tuple[dict[str, Any], ...], table: str) -> list[tuple[Any, ...]]:
    payload = json.dumps(records, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if table == "feature":
        query = """SELECT source_key, layer, tags,
                          ST_AsEWKB(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(geom::text), 25832), 4326), 'XDR')
                   FROM jsonb_to_recordset(%s::jsonb) AS row(source_key text, layer text, tags jsonb, geom jsonb)
                   ORDER BY source_key COLLATE "C", layer COLLATE "C" """
    elif table == "node":
        query = """SELECT node_key, tags,
                          ST_AsEWKB(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(geom::text), 25832), 4326), 'XDR')
                   FROM jsonb_to_recordset(%s::jsonb) AS row(node_key text, tags jsonb, geom jsonb)
                   ORDER BY node_key COLLATE "C" """
    else:
        query = """SELECT way_key, node_refs, tags,
                          ST_AsEWKB(ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(geom::text), 25832), 4326), 'XDR')
                   FROM jsonb_to_recordset(%s::jsonb) AS row(way_key text, node_refs jsonb, tags jsonb, geom jsonb)
                   ORDER BY way_key COLLATE "C" """
    return connection.execute(query, (payload,)).fetchall()


def _verify_existing_batch(connection: psycopg.Connection, package: Package, fixture: PreparedFixture) -> None:
    expected_metadata = batch_metadata(package, fixture)
    actual_metadata = connection.execute(
        """SELECT batch_id, region_id, source, pipeline_version, sha256, source_url,
                  size_bytes, data_as_of, replication_sequence, replication_url, license, diagnostics
           FROM geo.import_batch WHERE batch_id = %s""",
        (fixture.batch_id,),
    ).fetchone()
    expected_metadata_tuple = (
        expected_metadata["batch_id"], expected_metadata["region_id"], expected_metadata["source"],
        expected_metadata["pipeline_version"], expected_metadata["sha256"], expected_metadata["source_url"],
        expected_metadata["size_bytes"], None, None, None, expected_metadata["license"], expected_metadata["diagnostics"],
    )
    if actual_metadata != expected_metadata_tuple:
        raise SeedError("Vorhandener Batch hat nicht dieselben unveränderlichen Metadaten.")

    actual_features = connection.execute(
        """SELECT source_key, layer, tags, ST_AsEWKB(geom, 'XDR')
           FROM geo.source_feature WHERE batch_id = %s AND source_type = 'F'
           ORDER BY source_key COLLATE "C", layer COLLATE "C" """,
        (fixture.batch_id,),
    ).fetchall()
    actual_nodes = connection.execute(
        """SELECT node_key, tags, ST_AsEWKB(geom, 'XDR') FROM geo.source_node
           WHERE batch_id = %s ORDER BY node_key COLLATE "C" """,
        (fixture.batch_id,),
    ).fetchall()
    actual_ways = connection.execute(
        """SELECT way_key, node_refs, tags, ST_AsEWKB(geom, 'XDR') FROM geo.source_way
           WHERE batch_id = %s ORDER BY way_key COLLATE "C" """,
        (fixture.batch_id,),
    ).fetchall()
    actual_relations = connection.execute(
        "SELECT count(*) FROM geo.source_relation WHERE batch_id = %s", (fixture.batch_id,)
    ).fetchone()[0]
    actual_non_fixture_types = connection.execute(
        "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND source_type <> 'F'",
        (fixture.batch_id,),
    ).fetchone()[0]
    expected_features = _expected_geometry_rows(connection, fixture.features, "feature")
    expected_nodes = _expected_geometry_rows(connection, fixture.nodes, "node")
    expected_ways = _expected_geometry_rows(connection, fixture.ways, "way")
    if (
        actual_features != expected_features
        or actual_nodes != expected_nodes
        or actual_ways != expected_ways
        or actual_relations != 0
        or actual_non_fixture_types != 0
    ):
        raise SeedError("Vorhandener Batch hat nicht exakt dieselben IDs, Attribute und Geometrien.")


def _insert_fixture(connection: psycopg.Connection, package: Package, fixture: PreparedFixture) -> None:
    metadata = batch_metadata(package, fixture)
    connection.execute(
        """INSERT INTO geo.import_batch (
               batch_id, region_id, source, pipeline_version, sha256, source_url,
               size_bytes, data_as_of, replication_sequence, replication_url, license, diagnostics
           ) VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, NULL, NULL, %s, %s)""",
        (
            metadata["batch_id"], metadata["region_id"], metadata["source"], metadata["pipeline_version"],
            metadata["sha256"], metadata["source_url"], metadata["size_bytes"], metadata["license"],
            Jsonb(metadata["diagnostics"]),
        ),
    )
    connection.cursor().executemany(
        """INSERT INTO geo.source_feature (batch_id, source_type, source_key, layer, tags, geom)
           VALUES (%s, 'F', %s, %s, %s, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 25832), 4326))""",
        (
            (fixture.batch_id, item["source_key"], item["layer"], Jsonb(item["tags"]), _geometry_payload(item["geom"])
             )
            for item in fixture.features
        ),
    )
    connection.cursor().executemany(
        """INSERT INTO geo.source_node (batch_id, node_key, tags, geom)
           VALUES (%s, %s, %s, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 25832), 4326))""",
        (
            (fixture.batch_id, item["node_key"], Jsonb(item["tags"]), _geometry_payload(item["geom"]))
            for item in fixture.nodes
        ),
    )
    connection.cursor().executemany(
        """INSERT INTO geo.source_way (batch_id, way_key, node_refs, tags, geom)
           VALUES (%s, %s, %s, %s, ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(%s), 25832), 4326))""",
        (
            (fixture.batch_id, item["way_key"], item["node_refs"], Jsonb(item["tags"]), _geometry_payload(item["geom"]))
            for item in fixture.ways
        ),
    )


def seed(package_dir: Path, dsn: str) -> PreparedFixture:
    validate_dsn(dsn)
    package = read_package(package_dir)
    fixture = prepare_fixture(package)
    with psycopg.connect(dsn, autocommit=True) as connection:
        current_database, current_user = connection.execute("SELECT current_database(), current_user").fetchone()
        if current_database != TEST_DATABASE or current_user != WRITER_ROLE:
            raise SeedError("Verbundene Datenbank oder Rolle entspricht nicht dem freigegebenen Testziel.")
        with connection.transaction():
            existing = connection.execute(
                "SELECT 1 FROM geo.import_batch WHERE batch_id = %s", (fixture.batch_id,)
            ).fetchone()
            if existing:
                _verify_existing_batch(connection, package, fixture)
            else:
                _insert_fixture(connection, package, fixture)
    return fixture


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True, help="Schreibgeschütztes World Package")
    parser.add_argument("--dsn", required=True, help="Name einer *_DSN_FILE-Umgebungsvariable")
    return parser


def main(arguments: Sequence[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    try:
        dsn = read_dsn(options.dsn)
        fixture = seed(options.package, dsn)
        print(json.dumps({"batch_id": fixture.batch_id, "counts": fixture.counts}, sort_keys=True, separators=(",", ":")))
        return 0
    except (SeedError, OSError, psycopg.Error, ValueError, OverflowError) as error:
        print(f"Breakwater-Seeding fehlgeschlagen: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
