from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb


GEO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEO_ROOT / "release"))
import publish  # noqa: E402


OWNER_DSN_ENV = "WOC_GEO_TEST_OWNER_DSN_FILE"
READER_DSN_ENV = "WOC_GEO_TEST_READER_DSN_FILE"
OWNER_DSN_PATH = Path(os.environ.get(OWNER_DSN_ENV, ""))
READER_DSN_PATH = Path(os.environ.get(READER_DSN_ENV, ""))
INTEGRATION_READY = OWNER_DSN_PATH.is_file() and READER_DSN_PATH.is_file()
TEST_DATA_AS_OF = datetime(2026, 11, 29, 21, 21, 19, tzinfo=timezone.utc)


def _checked_dsn(variable_name: str, path: Path, role: str) -> str:
    dsn = path.read_text(encoding="utf-8").strip()
    parameters = conninfo_to_dict(dsn)
    if (
        parameters.get("dbname") != "woc_geo_test"
        or parameters.get("user") != role
        or parameters.get("host") != "db"
        or parameters.get("port", "5432") != "5432"
    ):
        raise AssertionError(f"{variable_name} muss auf woc_geo_test als {role} im Compose-Netz zeigen.")
    return dsn


class ReleaseIdentityTests(unittest.TestCase):
    def test_release_id_is_sorted_batch_hash_with_versioned_prefix(self) -> None:
        first = "1" * 64
        second = "a" * 64
        expected = hashlib.sha256(f"geo-release-v1\n{first}\n{second}".encode("utf-8")).hexdigest()
        self.assertEqual(publish.release_id_for([first, second]), expected)
        self.assertEqual(publish.release_id_for([second, first]), expected)

    def test_release_id_rejects_empty_duplicate_and_malformed_lists(self) -> None:
        for values in ([], ["1" * 64, "1" * 64], ["not-a-sha"]):
            with self.subTest(values=values), self.assertRaises(publish.PublishFailure):
                publish.release_id_for(values)


@unittest.skipUnless(INTEGRATION_READY, "DB-Integration läuft im privaten GEO-Compose-Testcontainer.")
class ReleasePublisherAcceptanceTests(unittest.TestCase):
    owner_dsn: str
    reader_dsn: str
    original_active_release: str | None
    created_batches: set[str]
    created_releases: set[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls.owner_dsn = _checked_dsn(OWNER_DSN_ENV, OWNER_DSN_PATH, "woc_geo_owner")
        cls.reader_dsn = _checked_dsn(READER_DSN_ENV, READER_DSN_PATH, "woc_geo_reader")
        cls.created_batches = set()
        cls.created_releases = set()
        with psycopg.connect(cls.owner_dsn, autocommit=True) as connection:
            database, user = connection.execute("SELECT current_database(), current_user").fetchone()
            if (database, user) != ("woc_geo_test", "woc_geo_owner"):
                raise AssertionError("Release-Integrationstests dürfen nur woc_geo_test als Owner verwenden.")
            row = connection.execute("SELECT release_id FROM geo.active_release WHERE slot = true").fetchone()
            cls.original_active_release = row[0] if row else None

    @classmethod
    def tearDownClass(cls) -> None:
        if not cls.created_batches and not cls.created_releases:
            return
        with psycopg.connect(cls.owner_dsn, autocommit=True) as connection:
            with connection.transaction():
                release_ids = sorted(cls.created_releases)
                batch_ids = sorted(cls.created_batches)
                if release_ids:
                    connection.execute(
                        "DELETE FROM geo.active_release WHERE release_id = ANY(%s)", (release_ids,)
                    )
                    if cls.original_active_release is not None:
                        connection.execute(
                            "INSERT INTO geo.active_release (slot, release_id) VALUES (true, %s) "
                            "ON CONFLICT (slot) DO UPDATE SET release_id = EXCLUDED.release_id",
                            (cls.original_active_release,),
                        )
                    connection.execute(
                        "DELETE FROM geo.release_feature WHERE release_id = ANY(%s)", (release_ids,)
                    )
                    connection.execute(
                        "DELETE FROM geo.release_region WHERE release_id = ANY(%s)", (release_ids,)
                    )
                    connection.execute("DELETE FROM geo.release WHERE release_id = ANY(%s)", (release_ids,))
                if batch_ids:
                    for table in ("source_feature", "source_node", "source_way", "source_relation"):
                        connection.execute(
                            f"DELETE FROM geo.{table} WHERE batch_id = ANY(%s)", (batch_ids,)
                        )
                    connection.execute("DELETE FROM geo.import_batch WHERE batch_id = ANY(%s)", (batch_ids,))

    def _new_batch(self, region_id: str, data_as_of: datetime = TEST_DATA_AS_OF) -> str:
        batch_id = hashlib.sha256(f"geo-release-test:{uuid.uuid4()}".encode("ascii")).hexdigest()
        self.created_batches.add(batch_id)
        with psycopg.connect(self.owner_dsn) as connection:
            connection.execute(
                """INSERT INTO geo.import_batch (
                       batch_id, region_id, source, pipeline_version, sha256, source_url,
                       size_bytes, data_as_of, replication_sequence, replication_url, license, diagnostics
                   ) VALUES (%s, %s, 'osm', 'release-test-v1', %s, %s, 1, %s, %s, %s, 'ODbL-1.0', '{}'::jsonb)""",
                (
                    batch_id,
                    region_id,
                    hashlib.sha256(batch_id.encode("ascii")).hexdigest(),
                    f"https://example.invalid/{region_id}.osm.pbf",
                    data_as_of,
                    int(batch_id[:10], 16) + 1,
                    "https://example.invalid/osm/updates",
                ),
            )
        return batch_id

    def _add_feature(
        self,
        batch_id: str,
        source_type: str,
        source_key: str,
        layer: str,
        tags: dict[str, Any],
        wkt: str,
    ) -> None:
        with psycopg.connect(self.owner_dsn) as connection:
            connection.execute(
                """INSERT INTO geo.source_feature
                   (batch_id, source_type, source_key, layer, tags, geom)
                   VALUES (%s, %s, %s, %s, %s, ST_GeomFromText(%s, 4326))""",
                (batch_id, source_type, source_key, layer, Jsonb(tags), wkt),
            )

    def _publish(self, batch_ids: list[str], *, before_activate: Any | None = None) -> dict[str, Any]:
        release_id = publish.release_id_for(batch_ids)
        self.created_releases.add(release_id)
        with psycopg.connect(self.owner_dsn) as connection:
            return publish.publish_batches(
                connection, "woc_geo_test", batch_ids, before_activate=before_activate
            )

    def _active_release(self) -> str | None:
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            row = connection.execute("SELECT release_id FROM geo.active_release WHERE slot = true").fetchone()
            return row[0] if row else None

    def _release_features(self, release_id: str) -> list[tuple[Any, ...]]:
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            return connection.execute(
                '''SELECT id, layer, tags, encode(ST_AsEWKB(geom, 'XDR'), 'hex')
                   FROM geo.release_feature WHERE release_id = %s ORDER BY id COLLATE "C"''',
                (release_id,),
            ).fetchall()

    def test_overlaps_dedupe_canonically_and_types_and_layers_stay_distinct(self) -> None:
        alpha = self._new_batch("release-alpha")
        beta = self._new_batch("release-beta")
        polygon = "POLYGON((7 50, 7.01 50, 7.01 50.01, 7 50.01, 7 50))"
        reversed_polygon = "POLYGON((7 50, 7 50.01, 7.01 50.01, 7.01 50, 7 50))"
        self._add_feature(alpha, "W", "1700", "building", {"building": "yes", "name": "Haus"}, polygon)
        self._add_feature(beta, "W", "1700", "building", {"name": "Haus", "building": "yes"}, reversed_polygon)
        self._add_feature(alpha, "N", "1700", "poi", {"amenity": "bench"}, "POINT(7 50)")
        self._add_feature(alpha, "W", "1700", "road", {"highway": "residential"}, "LINESTRING(7 50, 7.01 50)")

        previous_active = self._active_release()
        result = self._publish([beta, alpha])
        self.assertEqual(result["materializedRows"], 3)
        self.assertFalse(result["activatedExisting"])
        release_id = result["releaseId"]
        rows = self._release_features(release_id)
        self.assertEqual([row[0] for row in rows], ["osm/N/1700/poi", "osm/W/1700/building", "osm/W/1700/road"])
        self.assertEqual(rows[1][2], {"building": "yes", "name": "Haus"})
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            alpha_geometry = connection.execute(
                """SELECT encode(ST_AsEWKB(geom, 'XDR'), 'hex')
                   FROM geo.source_feature WHERE batch_id = %s AND source_type = 'W'
                     AND source_key = '1700' AND layer = 'building'""",
                (alpha,),
            ).fetchone()[0]
        self.assertEqual(rows[1][3], alpha_geometry)

        # Rebuild the same list in opposite order and compare the persisted rows.
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            with connection.transaction():
                connection.execute("DELETE FROM geo.active_release WHERE release_id = %s", (release_id,))
                if previous_active is not None:
                    connection.execute(
                        "INSERT INTO geo.active_release (slot, release_id) VALUES (true, %s) "
                        "ON CONFLICT (slot) DO UPDATE SET release_id = EXCLUDED.release_id",
                        (previous_active,),
                    )
                connection.execute("DELETE FROM geo.release_feature WHERE release_id = %s", (release_id,))
                connection.execute("DELETE FROM geo.release_region WHERE release_id = %s", (release_id,))
                connection.execute("DELETE FROM geo.release WHERE release_id = %s", (release_id,))
        forward = self._publish([alpha, beta])
        self.assertEqual(forward["releaseId"], release_id)
        self.assertFalse(forward["activatedExisting"])
        self.assertEqual(self._release_features(release_id), rows)

    def test_tag_and_geometry_conflicts_report_both_regions_without_activation(self) -> None:
        old_active = self._active_release()
        alpha = self._new_batch("conflict-alpha")
        beta = self._new_batch("conflict-beta")
        for batch_id, name in ((alpha, "Nord"), (beta, "Süd")):
            self._add_feature(batch_id, "W", "1800", "road", {"highway": "primary", "name": name}, "LINESTRING(7 50, 7.01 50)")
        release_id = publish.release_id_for([alpha, beta])
        self.created_releases.add(release_id)
        with self.assertRaises(publish.PublishFailure) as error:
            self._publish([alpha, beta])
        message = str(error.exception)
        self.assertIn("osm/W/1800/road", message)
        self.assertIn("conflict-alpha", message)
        self.assertIn("conflict-beta", message)
        self.assertEqual(self._active_release(), old_active)
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            self.assertIsNone(connection.execute("SELECT 1 FROM geo.release WHERE release_id = %s", (release_id,)).fetchone())

        gamma = self._new_batch("geometry-alpha")
        delta = self._new_batch("geometry-beta")
        self._add_feature(gamma, "W", "1801", "road", {"highway": "primary"}, "LINESTRING(7 50, 7.01 50)")
        self._add_feature(delta, "W", "1801", "road", {"highway": "primary"}, "LINESTRING(7 50, 7.02 50)")
        with self.assertRaisesRegex(publish.PublishFailure, "osm/W/1801/road"):
            self._publish([gamma, delta])
        self.assertEqual(self._active_release(), old_active)

    def test_mixed_osm_data_as_of_is_rejected_before_any_release_write(self) -> None:
        alpha = self._new_batch("date-alpha")
        beta = self._new_batch("date-beta", datetime(2026, 11, 29, 21, 22, 19, tzinfo=timezone.utc))
        release_id = publish.release_id_for([alpha, beta])
        self.created_releases.add(release_id)
        with self.assertRaisesRegex(publish.PublishFailure, "denselben data_as_of"):
            self._publish([alpha, beta])
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            self.assertIsNone(connection.execute("SELECT 1 FROM geo.release WHERE release_id = %s", (release_id,)).fetchone())

    def test_missing_features_from_one_or_both_regions_and_old_release_activation(self) -> None:
        first_alpha = self._new_batch("continuity-alpha")
        first_beta = self._new_batch("continuity-beta")
        self._add_feature(first_alpha, "W", "1900", "poi", {"name": "Überlappung"}, "POINT(7 50)")
        self._add_feature(first_beta, "W", "1900", "poi", {"name": "Überlappung"}, "POINT(7 50)")
        first = self._publish([first_alpha, first_beta])
        first_release = first["releaseId"]
        self.assertEqual(first["materializedRows"], 1)

        second_alpha = self._new_batch("continuity-alpha")
        self._add_feature(second_alpha, "W", "1901", "poi", {"name": "Andere"}, "POINT(7.1 50)")
        second = self._publish([second_alpha, first_beta])
        self.assertIn("osm/W/1900/poi", [row[0] for row in self._release_features(second["releaseId"])])

        second_beta = self._new_batch("continuity-beta")
        self._add_feature(second_beta, "W", "1902", "poi", {"name": "Noch eine"}, "POINT(7.2 50)")
        third = self._publish([second_alpha, second_beta])
        self.assertNotIn("osm/W/1900/poi", [row[0] for row in self._release_features(third["releaseId"])])
        self.assertEqual(len(self._release_features(first_release)), 1)

        reactivation = subprocess.run(
            [
                sys.executable,
                str(GEO_ROOT / "release" / "publish.py"),
                "--dsn", OWNER_DSN_ENV,
                "--activate-existing", first_release,
            ],
            cwd=GEO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(reactivation.returncode, 0, reactivation.stderr)
        reactivated = json.loads(reactivation.stdout)
        self.assertTrue(reactivated["activatedExisting"])
        self.assertEqual(self._active_release(), first_release)

    def test_pre_activation_interruption_rolls_back_and_readers_see_no_partial_release(self) -> None:
        batch_id = self._new_batch("atomic-region")
        self._add_feature(batch_id, "N", "2000", "poi", {"amenity": "cafe"}, "POINT(7 50)")
        release_id = publish.release_id_for([batch_id])
        self.created_releases.add(release_id)
        old_active = self._active_release()

        class SimulatedInterruption(RuntimeError):
            pass

        def inspect_then_interrupt(candidate_release: str, inserted: int) -> None:
            self.assertEqual(candidate_release, release_id)
            self.assertEqual(inserted, 1)
            with psycopg.connect(self.reader_dsn, autocommit=True) as reader:
                self.assertEqual(
                    reader.execute("SELECT count(*) FROM geo.release WHERE release_id = %s", (release_id,)).fetchone()[0],
                    0,
                )
                active = reader.execute("SELECT release_id FROM geo.active_release WHERE slot = true").fetchone()
                self.assertEqual(active[0] if active else None, old_active)
            raise SimulatedInterruption("simulated process interruption before active pointer update")

        with psycopg.connect(self.owner_dsn) as connection:
            with self.assertRaises(SimulatedInterruption):
                publish.publish_batches(
                    connection, "woc_geo_test", [batch_id], before_activate=inspect_then_interrupt
                )
        self.assertEqual(self._active_release(), old_active)
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            self.assertIsNone(connection.execute("SELECT 1 FROM geo.release WHERE release_id = %s", (release_id,)).fetchone())
            self.assertEqual(
                connection.execute("SELECT count(*) FROM geo.release_feature WHERE release_id = %s", (release_id,)).fetchone()[0],
                0,
            )

    def test_parallel_publishers_serialize_and_materialize_once(self) -> None:
        batch_id = self._new_batch("parallel-region")
        self._add_feature(batch_id, "W", "2100", "road", {"highway": "service"}, "LINESTRING(7 50, 7.01 50)")
        release_id = publish.release_id_for([batch_id])
        self.created_releases.add(release_id)

        def run_once() -> dict[str, Any]:
            with psycopg.connect(self.owner_dsn) as connection:
                return publish.publish_batches(connection, "woc_geo_test", [batch_id])

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: run_once(), range(2)))
        self.assertEqual({result["releaseId"] for result in results}, {release_id})
        self.assertEqual([result["materializedRows"] for result in results], [1, 1])
        self.assertEqual(sum(not result["activatedExisting"] for result in results), 1)
        self.assertEqual(len(self._release_features(release_id)), 1)

    def test_unknown_existing_release_keeps_active_pointer(self) -> None:
        old_active = self._active_release()
        with psycopg.connect(self.owner_dsn) as connection:
            with self.assertRaisesRegex(publish.PublishFailure, "Unbekannter Release"):
                publish._activate_existing(connection, "woc_geo_test", "e" * 64)
        self.assertEqual(self._active_release(), old_active)

    def test_empty_duplicate_unknown_and_duplicate_region_inputs_are_rejected(self) -> None:
        with self.assertRaisesRegex(publish.PublishFailure, "Mindestens ein Batch"):
            self._publish([])

        existing_batch = self._new_batch("input-validation")
        with self.assertRaisesRegex(publish.PublishFailure, "doppelte IDs"):
            self._publish([existing_batch, existing_batch])

        unknown_batch = "d" * 64
        unknown_release = publish.release_id_for([unknown_batch])
        self.created_releases.add(unknown_release)
        with self.assertRaisesRegex(publish.PublishFailure, "Unbekannte Batch-ID"):
            self._publish([unknown_batch])

        first = self._new_batch("duplicate-region")
        second = self._new_batch("duplicate-region")
        duplicate_region_release = publish.release_id_for([first, second])
        self.created_releases.add(duplicate_region_release)
        with self.assertRaisesRegex(publish.PublishFailure, "höchstens einen Batch je Region"):
            self._publish([first, second])

        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            for release_id in (unknown_release, duplicate_region_release):
                self.assertIsNone(
                    connection.execute("SELECT 1 FROM geo.release WHERE release_id = %s", (release_id,)).fetchone()
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
