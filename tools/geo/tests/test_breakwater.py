from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import psycopg
from psycopg.conninfo import make_conninfo


GEO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEO_ROOT / "fixtures"))
import seed_breakwater as seed  # noqa: E402


PACKAGE = Path("/app/packages/breakwater")
if not PACKAGE.is_dir():
    PACKAGE = Path(__file__).resolve().parents[3] / "content" / "public" / "worlds" / "breakwater"
DSN_ENV_NAME = "WOC_GEO_TEST_WRITER_DSN_FILE"


def _connect() -> psycopg.Connection:
    return psycopg.connect(seed.read_dsn(DSN_ENV_NAME), autocommit=True)


def _batch_id() -> str:
    package = seed.read_package(PACKAGE)
    return seed.prepare_fixture(package).batch_id


def _snapshot() -> tuple[str, dict[str, Any]]:
    """Hash sorted IDs, attributes and XDR EWKB for all rows in the test database."""
    with _connect() as connection:
        tables = {
            "batches": connection.execute(
                """SELECT batch_id, region_id, source, pipeline_version, sha256, source_url,
                          size_bytes, data_as_of::text, replication_sequence, replication_url,
                          license, diagnostics
                   FROM geo.import_batch ORDER BY batch_id COLLATE "C" """
            ).fetchall(),
            "features": connection.execute(
                """SELECT batch_id, source_type, source_key, layer, tags,
                          encode(ST_AsEWKB(geom, 'XDR'), 'hex')
                   FROM geo.source_feature
                   ORDER BY batch_id COLLATE "C", source_type COLLATE "C",
                            source_key COLLATE "C", layer COLLATE "C" """
            ).fetchall(),
            "nodes": connection.execute(
                """SELECT batch_id, node_key, tags, encode(ST_AsEWKB(geom, 'XDR'), 'hex')
                   FROM geo.source_node
                   ORDER BY batch_id COLLATE "C", node_key COLLATE "C" """
            ).fetchall(),
            "ways": connection.execute(
                """SELECT batch_id, way_key, node_refs, tags, encode(ST_AsEWKB(geom, 'XDR'), 'hex')
                   FROM geo.source_way
                   ORDER BY batch_id COLLATE "C", way_key COLLATE "C" """
            ).fetchall(),
            "relations": connection.execute(
                "SELECT batch_id, relation_key, members, tags FROM geo.source_relation ORDER BY batch_id, relation_key"
            ).fetchall(),
        }
    canonical = json.dumps(tables, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=list)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest(), tables


def _run_seed(package_dir: Path = PACKAGE, dsn_variable: str = DSN_ENV_NAME) -> tuple[int, str, str]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        result = seed.main(["--package", str(package_dir), "--dsn", dsn_variable])
    return result, stdout.getvalue(), stderr.getvalue()


def _write_world_and_manifest(root: Path, world: dict[str, Any]) -> None:
    world_bytes = (json.dumps(world, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (root / "world.json").write_bytes(world_bytes)
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(world_bytes).hexdigest()
    manifest["files"]["world"]["bytes"] = len(world_bytes)
    manifest["files"]["world"]["sha256"] = digest
    manifest["semanticHash"] = digest
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


class BreakwaterFixtureTests(unittest.TestCase):
    def test_clean_database_seed_is_deterministic_and_repeatable(self) -> None:
        fixture = seed.prepare_fixture(seed.read_package(PACKAGE))
        with _connect() as connection:
            current_database, current_user = connection.execute("SELECT current_database(), current_user").fetchone()
            self.assertEqual((current_database, current_user), ("woc_geo_test", "woc_geo_writer"))
            existing = connection.execute(
                "SELECT 1 FROM geo.import_batch WHERE batch_id = %s", (fixture.batch_id,)
            ).fetchone()

        before_hash, _ = _snapshot()
        first_result, first_stdout, first_stderr = _run_seed()
        self.assertEqual(first_result, 0, first_stderr)
        first_output = json.loads(first_stdout)
        self.assertEqual(first_output["batch_id"], fixture.batch_id)
        self.assertEqual(first_output["counts"], fixture.counts)
        after_first_hash, _ = _snapshot()
        second_result, second_stdout, second_stderr = _run_seed()
        self.assertEqual(second_result, 0, second_stderr)
        self.assertEqual(json.loads(second_stdout), first_output)
        after_second_hash, _ = _snapshot()
        self.assertEqual(after_second_hash, after_first_hash)
        if existing is None:
            self.assertNotEqual(after_first_hash, before_hash)
        else:
            self.assertEqual(after_first_hash, before_hash)

    def test_features_metadata_and_geometries_meet_fixture_contract(self) -> None:
        batch_id = _batch_id()
        with _connect() as connection:
            batch = connection.execute(
                """SELECT region_id, source, pipeline_version, sha256, source_url, size_bytes,
                          data_as_of, replication_sequence, replication_url, license, diagnostics
                   FROM geo.import_batch WHERE batch_id = %s""",
                (batch_id,),
            ).fetchone()
            package = seed.read_package(PACKAGE)
            self.assertEqual(
                batch,
                ("breakwater", "breakwater", "breakwater-v1", package.manifest_sha256,
                 "repo:content/public/worlds/breakwater", package.manifest_size_bytes,
                 None, None, None, "project-fixture", {"fixture": "breakwater", "fictional": True}),
            )
            self.assertEqual(
                connection.execute(
                    """SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND layer = 'poi'
                       AND source_type = 'F' AND tags ? 'name'""",
                    (batch_id,),
                ).fetchone()[0],
                6,
            )
            self.assertEqual(connection.execute(
                "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND source_type <> 'F'", (batch_id,)
            ).fetchone()[0], 0)
            self.assertGreater(connection.execute(
                "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND layer = 'building'", (batch_id,)
            ).fetchone()[0], 0)
            self.assertGreater(connection.execute(
                "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND layer = 'road'", (batch_id,)
            ).fetchone()[0], 0)
            self.assertGreater(connection.execute(
                "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND layer = 'landuse'", (batch_id,)
            ).fetchone()[0], 0)
            self.assertGreater(connection.execute(
                "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND layer = 'water'", (batch_id,)
            ).fetchone()[0], 0)
            self.assertGreater(connection.execute(
                "SELECT count(*) FROM geo.source_feature WHERE batch_id = %s AND layer = 'transport'", (batch_id,)
            ).fetchone()[0], 0)
            landuse_ids = connection.execute(
                """SELECT source_key FROM geo.source_feature WHERE batch_id = %s AND layer = 'landuse'
                   ORDER BY source_key COLLATE "C" """,
                (batch_id,),
            ).fetchall()
            self.assertEqual([row[0] for row in landuse_ids], ["green-1", "green-2", "green-3", "green-4", "green-5", "land-1"])
            self.assertEqual(connection.execute(
                """SELECT count(*) FROM geo.source_feature WHERE batch_id = %s
                   AND (ST_SRID(geom) <> 4326 OR NOT ST_IsValid(geom) OR ST_IsEmpty(geom)
                        OR tags->>'fixture' <> 'breakwater')""",
                (batch_id,),
            ).fetchone()[0], 0)
            self.assertEqual(connection.execute(
                """SELECT count(*) FROM geo.source_node WHERE batch_id = %s
                   AND (ST_SRID(geom) <> 4326 OR NOT ST_IsValid(geom) OR ST_IsEmpty(geom))""",
                (batch_id,),
            ).fetchone()[0], 0)
            self.assertEqual(connection.execute(
                """SELECT count(*) FROM geo.source_way WHERE batch_id = %s
                   AND (ST_SRID(geom) <> 4326 OR NOT ST_IsValid(geom) OR ST_IsEmpty(geom))""",
                (batch_id,),
            ).fetchone()[0], 0)
            self.assertEqual(connection.execute(
                """SELECT count(*) FROM geo.source_way w
                   CROSS JOIN LATERAL unnest(w.node_refs) AS ref
                   WHERE w.batch_id = %s AND NOT EXISTS (
                     SELECT 1 FROM geo.source_node n WHERE n.batch_id = w.batch_id AND n.node_key = ref)""",
                (batch_id,),
            ).fetchone()[0], 0)
            self.assertEqual(connection.execute(
                "SELECT count(*) FROM geo.source_relation WHERE batch_id = %s", (batch_id,)
            ).fetchone()[0], 0)

            # A positive x moves east; a positive z moves south (decreasing northing).
            terminal_xy = connection.execute(
                """SELECT ST_X(geom), ST_Y(geom), ST_SRID(geom)
                   FROM geo.source_feature WHERE batch_id = %s AND source_key = 'terminal' AND layer = 'poi'""",
                (batch_id,),
            ).fetchone()
            expected_xy = connection.execute(
                """SELECT ST_X(projected), ST_Y(projected) FROM (
                     SELECT ST_Transform(ST_SetSRID(ST_MakePoint(400425, 5499726), 25832), 4326) AS projected
                   ) AS point"""
            ).fetchone()
            self.assertEqual(terminal_xy[2], 4326)
            self.assertAlmostEqual(terminal_xy[0], expected_xy[0], places=12)
            self.assertAlmostEqual(terminal_xy[1], expected_xy[1], places=12)

            polygon = connection.execute(
                """SELECT ST_SRID(geom), ST_Area(geom::geography),
                          ST_NPoints(ST_ExteriorRing(geom)),
                          ST_X(ST_PointN(ST_ExteriorRing(geom), 1)) = ST_X(ST_PointN(ST_ExteriorRing(geom), ST_NPoints(ST_ExteriorRing(geom)))),
                          ST_Y(ST_PointN(ST_ExteriorRing(geom), 1)) = ST_Y(ST_PointN(ST_ExteriorRing(geom), ST_NPoints(ST_ExteriorRing(geom))))
                   FROM geo.source_feature WHERE batch_id = %s AND source_key = 'north-01' AND layer = 'building'""",
                (batch_id,),
            ).fetchone()
            self.assertEqual(polygon[0], 4326)
            self.assertGreater(polygon[1], 0)
            self.assertEqual(polygon[2], 5)
            self.assertEqual(polygon[3:], (True, True))

            way = connection.execute(
                """SELECT node_refs, tags->>'mode', (tags->>'lengthMm')::integer,
                          ST_NPoints(geom), ST_SRID(geom)
                   FROM geo.source_way WHERE batch_id = %s AND way_key = 'west-avenue-02'""",
                (batch_id,),
            ).fetchone()
            self.assertEqual(way, (["j-n257-n421", "west-avenue-02.vertex.1", "west-avenue-02.vertex.2", "j-n245-n222"], "foot", 201337, 4, 4326))
            support_node = connection.execute(
                """SELECT ST_X(geom), ST_Y(geom), tags->>'fixture' FROM geo.source_node
                   WHERE batch_id = %s AND node_key = 'west-avenue-02.vertex.1'""",
                (batch_id,),
            ).fetchone()
            expected_support = connection.execute(
                """SELECT ST_X(projected), ST_Y(projected) FROM (
                     SELECT ST_Transform(ST_SetSRID(ST_MakePoint(399747, 5500397), 25832), 4326) AS projected
                   ) AS point"""
            ).fetchone()
            self.assertAlmostEqual(support_node[0], expected_support[0], places=12)
            self.assertAlmostEqual(support_node[1], expected_support[1], places=12)
            self.assertEqual(support_node[2], "breakwater")

    def test_invalid_manifest_hash_target_collisions_and_endpoints_do_not_write(self) -> None:
        before_hash, _ = _snapshot()
        with tempfile.TemporaryDirectory(prefix="woc-geo-breakwater-negative-") as temporary:
            root = Path(temporary)

            malformed = root / "malformed"
            shutil.copytree(PACKAGE, malformed)
            (malformed / "manifest.json").write_text("{invalid", encoding="utf-8")
            result, _, stderr = _run_seed(malformed)
            self.assertEqual(result, 1)
            self.assertIn("manifest.json", stderr)

            wrong_hash = root / "wrong-hash"
            shutil.copytree(PACKAGE, wrong_hash)
            original_world = (wrong_hash / "world.json").read_bytes()
            changed_world = original_world.replace(b'"version": 2', b'"version": 3', 1)
            self.assertNotEqual(changed_world, original_world)
            (wrong_hash / "world.json").write_bytes(changed_world)
            result, _, stderr = _run_seed(wrong_hash)
            self.assertEqual(result, 1)
            self.assertIn("SHA-256", stderr)

            wrong_size = root / "wrong-size"
            shutil.copytree(PACKAGE, wrong_size)
            wrong_size_manifest_path = wrong_size / "manifest.json"
            wrong_size_manifest = json.loads(wrong_size_manifest_path.read_text(encoding="utf-8"))
            wrong_size_manifest["files"]["world"]["bytes"] += 1
            wrong_size_manifest_path.write_text(
                json.dumps(wrong_size_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            result, _, stderr = _run_seed(wrong_size)
            self.assertEqual(result, 1)
            self.assertIn("Größenabweichung", stderr)

            collision = root / "collision"
            shutil.copytree(PACKAGE, collision)
            collision_world = json.loads((collision / "world.json").read_text(encoding="utf-8"))
            collision_world["navigation"]["nodes"].append(dict(collision_world["navigation"]["nodes"][0]))
            _write_world_and_manifest(collision, collision_world)
            result, _, stderr = _run_seed(collision)
            self.assertEqual(result, 1)
            self.assertIn("Kollision", stderr)

            wrong_endpoint = root / "wrong-endpoint"
            shutil.copytree(PACKAGE, wrong_endpoint)
            endpoint_world = json.loads((wrong_endpoint / "world.json").read_text(encoding="utf-8"))
            endpoint_world["navigation"]["edges"][0]["path"][0][0] += 1
            _write_world_and_manifest(wrong_endpoint, endpoint_world)
            result, _, stderr = _run_seed(wrong_endpoint)
            self.assertEqual(result, 1)
            self.assertIn("Falscher Pfadendpunkt", stderr)

            dsn = seed.read_dsn(DSN_ENV_NAME)
            dev_dsn = make_conninfo(dsn, dbname="woc_geo_dev")
            unsafe_dsn_path = root / "unsafe_dsn"
            unsafe_dsn_path.write_text(dev_dsn, encoding="utf-8")
            with patch.dict(os.environ, {"WOC_GEO_UNSAFE_DSN_FILE": str(unsafe_dsn_path)}):
                result, _, stderr = _run_seed(PACKAGE, "WOC_GEO_UNSAFE_DSN_FILE")
            self.assertEqual(result, 1)
            self.assertIn("ausschließlich 'woc_geo_test'", stderr)

        after_hash, _ = _snapshot()
        self.assertEqual(after_hash, before_hash)


if __name__ == "__main__":
    unittest.main()
