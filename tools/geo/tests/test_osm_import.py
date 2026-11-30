"""GEO-003 Flex import acceptance tests.

Run the integration class on the host with WOC_GEO_OSM_IMPORT_TESTS=1 and the
Python 3.11 environment from tools/geo/README.md. The Compose test service still
runs the ordinary database regression suite without depending on Docker-in-Docker.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from typing import Any

try:
    import osmium
except ImportError:
    osmium = None


TEST_FILE = Path(__file__).resolve()
TOOL_ROOT = next(
    parent for parent in TEST_FILE.parents
    if (parent / "import" / "import_region.py").is_file()
)
ROOT = next((parent for parent in TOOL_ROOT.parents if (parent / ".git").exists()), TOOL_ROOT)
IMPORT_MODULE_PATH = TOOL_ROOT / "import" / "import_region.py"
SPEC = importlib.util.spec_from_file_location("woc_geo_import_region", IMPORT_MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
IMPORTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(IMPORTER)
DB_DSN_NAME = "WOC_GEO_TEST_OWNER_DSN_FILE"
INTEGRATION_ENABLED = os.environ.get("WOC_GEO_OSM_IMPORT_TESTS") == "1"
INTEGRATION_READY = (
    INTEGRATION_ENABLED
    and Path(os.environ.get(DB_DSN_NAME, "")).is_file()
    and shutil.which("docker") is not None
    and sys.version_info[:2] == (3, 11)
    and osmium is not None
)


def _test_region() -> str:
    return f"test-{uuid.uuid4().hex[:12]}"


def _write_fixture(path: Path, timestamp: str, sequence: int) -> None:
    if osmium is None:
        raise RuntimeError("Die PBF-Fixture benötigt osmium==4.3.0 im Host-Virtualenv.")
    header = osmium.io.Header()
    header.set("osmosis_replication_timestamp", timestamp)
    header.set("osmosis_replication_sequence_number", str(sequence))
    header.set("osmosis_replication_base_url", "https://example.invalid/osm/updates")
    writer = osmium.SimpleWriter(path, header=header, overwrite=True)

    coordinates: dict[int, tuple[float, float]] = {
        1: (7.000, 50.000), 2: (7.010, 50.000), 3: (7.020, 50.000),
        4: (7.010, 49.990), 5: (7.010, 50.010),
        6: (7.001, 50.001), 7: (7.003, 50.001), 8: (7.003, 50.003), 9: (7.001, 50.003),
        30: (7.025, 50.005), 31: (7.028, 50.005), 32: (7.028, 50.008), 33: (7.025, 50.008),
        40: (7.030, 50.000), 41: (7.040, 50.010), 42: (7.040, 50.000), 43: (7.030, 50.010),
        50: (7.050, 50.000), 51: (7.070, 50.000), 52: (7.070, 50.020), 53: (7.050, 50.020),
        54: (7.056, 50.006), 55: (7.064, 50.006), 56: (7.064, 50.014), 57: (7.056, 50.014),
        60: (7.080, 50.000), 61: (7.084, 50.000), 62: (7.084, 50.004), 63: (7.080, 50.004),
        70: (7.090, 50.000), 71: (7.100, 50.000),
        80: (7.030, 50.020),
    }
    node_tags = {
        1: {"barrier": "gate", "access": "private"},
        80: {"amenity": "bench", "addr:housenumber": "4", "addr:street": "Teststraße"},
    }
    for node_id in sorted(coordinates):
        writer.add_node(
            osmium.osm.mutable.Node(
                id=node_id,
                location=coordinates[node_id],
                tags=node_tags.get(node_id, {}),
            )
        )

    ways = [
        (100, [1, 2], {"highway": "primary", "name": "Teststraße"}),
        (101, [4, 5], {"highway": "footway", "surface": "gravel"}),
        (102, [2, 3], {"highway": "primary", "name": "Teststraße"}),
        (103, [6, 7, 8, 9, 6], {"highway": "tertiary", "junction": "roundabout"}),
        (104, [1, 2], {"addr:interpolation": "odd", "addr:street": "Teststraße", "addr:from": "1", "addr:to": "4"}),
        (105, [30, 31, 32, 33, 30], {"building": "yes", "name": "Testhaus"}),
        (106, [40, 41, 42, 43, 40], {"building": "yes", "name": "Invalides Testgebäude"}),
        (107, [50, 51, 52, 53, 50], {"natural": "wood"}),
        (108, [50, 51, 52, 53, 50], {}),
        (109, [54, 55, 56, 57, 54], {}),
        (110, [60, 61, 62, 63, 60], {"highway": "pedestrian", "area": "yes"}),
        (111, [70, 71], {"railway": "rail", "name": "Testbahn"}),
        (300, [1, 9000, 3], {"highway": "path", "name": "Weg mit fehlendem Knoten"}),
        (301, [9998, 9999], {"highway": "path", "name": "Weg ohne Knotenpositionen"}),
    ]
    for way_id, node_refs, tags in ways:
        writer.add_way(osmium.osm.mutable.Way(id=way_id, nodes=node_refs, tags=tags))

    relations = [
        (800, [("w", 108, "outer"), ("w", 109, "inner")], {"type": "multipolygon", "natural": "water", "water": "pond", "name": "Testteich"}),
        (900, [("w", 100, "forward"), ("n", 80, "stop"), ("w", 101, "backward"), ("w", 100, "backward")], {"type": "route", "route": "bus", "name": "Testbus"}),
        (901, [("w", 100, "from"), ("n", 2, "via"), ("w", 102, "to")], {"type": "restriction", "restriction": "no_left_turn"}),
        (902, [("w", 300, "forward"), ("n", 9997, "stop"), ("w", 9998, "missing")], {"type": "route", "route": "bus", "name": "Unvollständige Route"}),
        (903, [("w", 100, "from"), ("w", 102, "to")], {"type": "connectivity", "connectivity": "lanes=1|2"}),
        (904, [("w", 100, "sign")], {"type": "destination_sign", "destination": "Zentrum"}),
        (905, [("r", 900, "route")], {"type": "route_master", "route_master": "bus"}),
    ]
    for relation_id, members, tags in relations:
        writer.add_relation(osmium.osm.mutable.Relation(id=relation_id, members=members, tags=tags))
    writer.close()


def _write_manifest(pbf_path: Path, manifest_path: Path, region_id: str, timestamp: str, sequence: int) -> dict[str, Any]:
    manifest = {
        "regionId": region_id,
        "sourceUrl": f"https://example.invalid/extracts/{region_id}.osm.pbf",
        "sha256": hashlib.sha256(pbf_path.read_bytes()).hexdigest(),
        "sizeBytes": pbf_path.stat().st_size,
        "dataAsOf": timestamp,
        "replicationUrl": "https://example.invalid/osm/updates",
        "replicationSequence": sequence,
        "license": "ODbL-1.0",
        "manifestVersion": 1,
    }
    manifest_path.write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    return manifest


def _last_json(stdout: str) -> dict[str, Any]:
    for line in reversed(stdout.splitlines()):
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            continue
    raise AssertionError(f"Kein JSON-Ergebnis in CLI-Ausgabe gefunden: {stdout[-1000:]}")


@unittest.skipUnless(INTEGRATION_READY, "Host-Integration läuft nur mit GEO-003-Host-Virtualenv und WOC_GEO_OSM_IMPORT_TESTS=1.")
class OSMFlexImportAcceptanceTests(unittest.TestCase):
    timestamp = "2026-11-30T12:00:00Z"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        IMPORTER._run_compose(["build", "geo-import"])

    def setUp(self) -> None:
        self.temp_directory = tempfile.TemporaryDirectory(prefix="woc-geo-003-")
        self.addCleanup(self.temp_directory.cleanup)
        self.directory = Path(self.temp_directory.name)
        self.pbf_path = self.directory / "fixture.osm.pbf"
        self.manifest_path = self.directory / "manifest.json"
        self.region_id = _test_region()
        self.sequence = 9000 + int(uuid.uuid4().hex[:5], 16)
        _write_fixture(self.pbf_path, self.timestamp, self.sequence)
        self.manifest = _write_manifest(
            self.pbf_path, self.manifest_path, self.region_id, self.timestamp, self.sequence
        )
        self.metadata = IMPORTER.verify_pbf(self.pbf_path, self.manifest_path)

    def _cli_command(self, manifest_path: Path | None = None) -> list[str]:
        return [
            sys.executable, str(IMPORT_MODULE_PATH),
            "--pbf", str(self.pbf_path),
            "--manifest", str(manifest_path or self.manifest_path),
            "--dsn", DB_DSN_NAME,
        ]

    def _run_cli(self, manifest_path: Path | None = None) -> tuple[subprocess.CompletedProcess[str], dict[str, Any] | None]:
        result = subprocess.run(
            self._cli_command(manifest_path), cwd=ROOT, capture_output=True, text=True, check=False
        )
        return result, _last_json(result.stdout) if result.returncode == 0 else None

    def _phase(self, arguments: list[str], capture_json: bool = True) -> dict[str, Any]:
        return IMPORTER._geo_import(arguments, capture_json=capture_json)

    def _cleanup_batch(self) -> None:
        self._phase(["test-cleanup-batch", "--dsn", DB_DSN_NAME, "--batch-id", self.metadata["batch_id"]])

    def _cleanup_stage(self, stage_db: str) -> None:
        self._phase(["cleanup", "--stage-db", stage_db])

    def _stage_only(self) -> tuple[str, dict[str, Any]]:
        stage_db = f"woc_geo_stage_{uuid.uuid4().hex[:12]}"
        self._phase(["prepare", "--dsn", DB_DSN_NAME, "--stage-db", stage_db])
        pbf_mount = f"{self.pbf_path.resolve()}:/input/region.osm.pbf:ro"
        command = IMPORTER.compose_prefix() + [
            "run", "--rm", "--no-deps", "--volume", pbf_mount,
            "osm2pgsql", "--create", "--slim", "--middle-schema=geo_middle",
            "--prefix=woc", "--schema=geo_flex", "--output=flex", "--cache=768",
            "--number-processes=2", "--style=/app/import/flex.lua",
            f"--database={stage_db}", "--host=db", "--username=woc_geo_owner",
            "/input/region.osm.pbf",
        ]
        environment = os.environ.copy()
        environment["WOC_GEO_STAGE_DATABASE"] = stage_db
        measurement = IMPORTER._stream_process(command, environment)
        return stage_db, {
            "osm2pgsqlDurationMs": measurement[0],
            "peakOsm2pgsqlContainerBytes": measurement[1],
            "peakPostgresContainerBytes": measurement[2],
            "dockerStatsSampleIntervalSeconds": 5,
        }

    def test_header_checksum_and_feed_mismatch_rejected_before_import(self) -> None:
        corrupted = dict(self.manifest)
        corrupted["sha256"] = "0" * 64
        corrupted_path = self.directory / "wrong-hash.json"
        corrupted_path.write_text(json.dumps(corrupted), encoding="utf-8")
        with self.assertRaises(IMPORTER.ImportErrorDetail):
            IMPORTER.verify_pbf(self.pbf_path, corrupted_path)

        wrong_sequence = dict(self.manifest)
        wrong_sequence["replicationSequence"] += 1
        wrong_sequence_path = self.directory / "wrong-sequence.json"
        wrong_sequence_path.write_text(json.dumps(wrong_sequence), encoding="utf-8")
        with self.assertRaises(IMPORTER.ImportErrorDetail):
            IMPORTER.verify_pbf(self.pbf_path, wrong_sequence_path)

        no_header_path = self.directory / "no-feed.osm.pbf"
        _write_fixture(no_header_path, self.timestamp, self.sequence)
        no_header_manifest = self.directory / "no-feed.json"
        changed = dict(self.manifest)
        changed["sha256"] = hashlib.sha256(no_header_path.read_bytes()).hexdigest()
        changed["sizeBytes"] = no_header_path.stat().st_size
        no_header_manifest.write_text(json.dumps(changed), encoding="utf-8")
        # Rewrite only the header with missing feed values to exercise the PBF check.
        no_feed_writer = osmium.SimpleWriter(no_header_path, overwrite=True)
        no_feed_writer.close()
        changed["sha256"] = hashlib.sha256(no_header_path.read_bytes()).hexdigest()
        changed["sizeBytes"] = no_header_path.stat().st_size
        no_header_manifest.write_text(json.dumps(changed), encoding="utf-8")
        with self.assertRaises(IMPORTER.ImportErrorDetail):
            IMPORTER.verify_pbf(no_header_path, no_header_manifest)

    def test_flex_layers_topology_geometry_diagnostics_and_idempotence(self) -> None:
        result, payload = self._run_cli()
        self.assertEqual(result.returncode, 0, msg=result.stderr[-3000:])
        assert payload is not None
        self.assertEqual(payload["status"], "imported")
        self.assertTrue(payload["stagingDatabaseRemoved"])
        self.addCleanup(self._cleanup_batch)

        diagnostic = payload["diagnostics"]
        layer_counts = diagnostic["layers"]
        for layer in ("address", "building", "landuse", "path", "poi", "road", "transport", "water"):
            self.assertGreater(layer_counts[layer]["output"], 0, msg=layer)
        self.assertGreater(layer_counts["building"]["invalid"] + layer_counts["building"]["null"], 0)
        self.assertEqual(
            diagnostic["acceptedRows"] + diagnostic["geometryExcludedRows"], diagnostic["flexRows"]
        )
        routing = diagnostic["routing"]
        self.assertGreaterEqual(routing["waysMissingNodes"], 1)
        self.assertGreaterEqual(routing["waysMissingNodeReferences"], 1)
        self.assertGreaterEqual(routing["relationsWithMissingMembers"], 1)
        self.assertGreaterEqual(routing["missingRelationMembers"]["total"], 2)
        self.assertGreater(routing["nodesPromoted"], 0)

        snapshot = self._phase(["test-snapshot", "--dsn", DB_DSN_NAME, "--batch-id", self.metadata["batch_id"]])
        self.assertTrue(snapshot["batchExists"])
        feature_index = {(row[0], row[1], row[2]): row for row in snapshot["features"]}
        # OSM tags and IDs are unchanged; a closed roundabout remains a line.
        roundabout = feature_index[("W", "103", "road")]
        self.assertEqual(roundabout[3]["junction"], "roundabout")
        self.assertEqual(roundabout[4], "LINESTRING")
        interpolation = feature_index[("W", "104", "address")]
        self.assertEqual(interpolation[3]["addr:interpolation"], "odd")
        self.assertEqual(feature_index[("N", "80", "poi")][3]["amenity"], "bench")
        self.assertEqual(feature_index[("W", "110", "transport")][4], "POLYGON")
        water = feature_index[("R", "800", "water")]
        self.assertEqual(water[6], 4326)
        self.assertEqual(water[7], 1)

        way_rows = {row[0]: row for row in snapshot["ways"]}
        self.assertEqual(way_rows["103"][1], ["6", "7", "8", "9", "6"])
        self.assertNotIn("300", way_rows)
        self.assertNotIn("301", way_rows)
        # The road/path geometries cross at the same coordinate but share no OSM node.
        self.assertEqual(way_rows["100"][1], ["1", "2"])
        self.assertEqual(way_rows["101"][1], ["4", "5"])
        self.assertTrue(set(way_rows["100"][1]).isdisjoint(way_rows["101"][1]))
        node_rows = {row[0]: row for row in snapshot["nodes"]}
        self.assertEqual(node_rows["1"][1]["barrier"], "gate")

        relation_rows = {row[0]: row for row in snapshot["relations"]}
        self.assertEqual(
            relation_rows["900"][1],
            [
                {"type": "W", "key": "100", "role": "forward"},
                {"type": "N", "key": "80", "role": "stop"},
                {"type": "W", "key": "101", "role": "backward"},
                {"type": "W", "key": "100", "role": "backward"},
            ],
        )
        self.assertEqual(relation_rows["901"][1][1], {"type": "N", "key": "2", "role": "via"})
        self.assertIn("903", relation_rows)
        self.assertIn("904", relation_rows)
        self.assertIn("905", relation_rows)
        self.assertEqual(relation_rows["902"][1][1]["key"], "9997")

        # Identical Batch-ID is a no-op, including all persisted diagnostics and row counts.
        counts_before = snapshot["counts"]
        repeated, repeated_payload = self._run_cli()
        self.assertEqual(repeated.returncode, 0, msg=repeated.stderr[-3000:])
        assert repeated_payload is not None
        self.assertEqual(repeated_payload["status"], "already-imported")
        self.assertEqual(repeated_payload["counts"], counts_before)
        self.assertEqual(repeated_payload["diagnostics"], diagnostic)

        conflicting_manifest = dict(self.manifest)
        conflicting_manifest["sourceUrl"] = "https://example.invalid/changed-source.osm.pbf"
        conflict_path = self.directory / "conflicting-manifest.json"
        conflict_path.write_text(json.dumps(conflicting_manifest), encoding="utf-8")
        conflict, _ = self._run_cli(conflict_path)
        self.assertNotEqual(conflict.returncode, 0)
        self.assertIn("abweichende Manifestmetadaten", conflict.stderr)

    def test_parallel_duplicate_batch_promotes_once(self) -> None:
        command = self._cli_command()
        processes = [
            subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for _ in range(2)
        ]
        results = [process.communicate(timeout=180) + (process.returncode,) for process in processes]
        for stdout, stderr, returncode in results:
            self.assertEqual(returncode, 0, msg=stderr[-3000:])
        payloads = [_last_json(stdout) for stdout, _, _ in results]
        self.assertEqual(sorted(payload["status"] for payload in payloads), ["already-imported", "imported"])
        self.addCleanup(self._cleanup_batch)
        snapshot = self._phase(["test-snapshot", "--dsn", DB_DSN_NAME, "--batch-id", self.metadata["batch_id"]])
        self.assertTrue(snapshot["batchExists"])
        layer_names = ("address", "building", "landuse", "path", "poi", "road", "transport", "water")
        self.assertEqual(snapshot["counts"]["features"], sum(snapshot["counts"][layer] for layer in layer_names))

    def test_duplicate_flex_key_is_rejected_and_stage_retained_until_cleanup(self) -> None:
        stage_db, _ = self._stage_only()
        try:
            self._phase(["test-duplicate-feature", "--stage-db", stage_db])
            with self.assertRaises(IMPORTER.ImportErrorDetail):
                self._phase(["inspect", "--stage-db", stage_db])
        finally:
            self._cleanup_stage(stage_db)

    def test_invalid_geometry_is_counted_and_excluded_from_promote(self) -> None:
        stage_db, performance = self._stage_only()
        try:
            self._phase(["test-invalid-feature", "--stage-db", stage_db])
            stage_counts = self._phase(["inspect", "--stage-db", stage_db])
            self.assertGreater(
                sum(layer["invalid"] for layer in stage_counts["layers"].values()), 0
            )
            self.assertEqual(
                stage_counts["acceptedRows"] + stage_counts["geometryExcludedRows"], stage_counts["flexRows"]
            )
            promoted = self._phase([
                "promote", "--dsn", DB_DSN_NAME, "--stage-db", stage_db,
                "--metadata-json", json.dumps(self.metadata, sort_keys=True, separators=(",", ":")),
                "--performance-json", json.dumps(performance, sort_keys=True, separators=(",", ":")),
            ])
            self.assertTrue(promoted["inserted"])
            self.assertEqual(promoted["counts"]["features"], stage_counts["acceptedRows"])
            self.addCleanup(self._cleanup_batch)
        finally:
            self._cleanup_stage(stage_db)

    def test_copy_failure_rolls_back_batch_and_all_features(self) -> None:
        stage_db, performance = self._stage_only()
        try:
            arguments = [
                "promote", "--dsn", DB_DSN_NAME, "--stage-db", stage_db,
                "--metadata-json", json.dumps(self.metadata, sort_keys=True, separators=(",", ":")),
                "--performance-json", json.dumps(performance, sort_keys=True, separators=(",", ":")),
                "--test-fail-after-copy", "features",
            ]
            with self.assertRaises(IMPORTER.ImportErrorDetail):
                self._phase(arguments)
            snapshot = self._phase(["test-snapshot", "--dsn", DB_DSN_NAME, "--batch-id", self.metadata["batch_id"]])
            self.assertFalse(snapshot["batchExists"])
        finally:
            self._cleanup_stage(stage_db)


class ManifestValidationTests(unittest.TestCase):
    def test_manifest_rejects_unknown_or_missing_fields(self) -> None:
        valid = {
            "regionId": "sample-region",
            "sourceUrl": "https://example.invalid/file.osm.pbf",
            "sha256": "a" * 64,
            "sizeBytes": 1,
            "dataAsOf": "2026-11-30T12:00:00Z",
            "replicationUrl": "https://example.invalid/updates",
            "replicationSequence": 1,
            "license": "ODbL-1.0",
            "manifestVersion": 1,
        }
        self.assertEqual(IMPORTER.validate_manifest(valid), valid)
        with self.assertRaises(IMPORTER.ImportErrorDetail):
            IMPORTER.validate_manifest({**valid, "unused": True})
        with self.assertRaises(IMPORTER.ImportErrorDetail):
            IMPORTER.validate_manifest({key: value for key, value in valid.items() if key != "license"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
