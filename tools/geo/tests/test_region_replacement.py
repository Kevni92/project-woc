from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import unittest
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb


GEO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEO_ROOT))
sys.path.insert(0, str(GEO_ROOT / "release"))
import publish  # noqa: E402
from service import app as world_service  # noqa: E402


OWNER_DSN_ENV = "WOC_GEO_TEST_OWNER_DSN_FILE"
READER_DSN_ENV = "WOC_GEO_TEST_READER_DSN_FILE"
OWNER_DSN_PATH = Path(os.environ.get(OWNER_DSN_ENV, ""))
READER_DSN_PATH = Path(os.environ.get(READER_DSN_ENV, ""))
INTEGRATION_READY = OWNER_DSN_PATH.is_file() and READER_DSN_PATH.is_file()
OLDER_DATA_AS_OF = datetime(2026, 11, 28, 21, 20, 38, tzinfo=timezone.utc)
NEWER_DATA_AS_OF = datetime(2026, 11, 29, 21, 21, 19, tzinfo=timezone.utc)
STABLE_WAY_ID = "osm/W/900001/road"
REMOVED_FEATURE_ID = "osm/N/900002/poi"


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


def _tile_for(lon: float, lat: float, zoom: int = 15) -> tuple[int, int, int]:
    width = 2**zoom
    x = math.floor((lon + 180.0) / 360.0 * width)
    latitude = math.radians(lat)
    y = math.floor((1.0 - math.asinh(math.tan(latitude)) / math.pi) / 2.0 * width)
    return zoom, x, y


@unittest.skipUnless(INTEGRATION_READY, "DB-Integration laeuft im privaten GEO-Compose-Testcontainer.")
class RegionReplacementAcceptanceTests(unittest.TestCase):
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
                raise AssertionError("Region-Replacement-Tests duerfen nur woc_geo_test als Owner verwenden.")
            row = connection.execute(
                "SELECT release_id FROM geo.active_release WHERE slot = true"
            ).fetchone()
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
                        "DELETE FROM geo.active_release WHERE release_id = ANY(%s)",
                        (release_ids,),
                    )
                    if cls.original_active_release is not None:
                        connection.execute(
                            "INSERT INTO geo.active_release (slot, release_id) VALUES (true, %s) "
                            "ON CONFLICT (slot) DO UPDATE SET release_id = EXCLUDED.release_id",
                            (cls.original_active_release,),
                        )
                    connection.execute(
                        "DELETE FROM geo.release_feature WHERE release_id = ANY(%s)",
                        (release_ids,),
                    )
                    connection.execute(
                        "DELETE FROM geo.release_region WHERE release_id = ANY(%s)",
                        (release_ids,),
                    )
                    connection.execute("DELETE FROM geo.release WHERE release_id = ANY(%s)", (release_ids,))
                if batch_ids:
                    for table in ("source_feature", "source_node", "source_way", "source_relation"):
                        connection.execute(
                            f"DELETE FROM geo.{table} WHERE batch_id = ANY(%s)", (batch_ids,)
                        )
                    connection.execute(
                        "DELETE FROM geo.import_batch WHERE batch_id = ANY(%s)", (batch_ids,)
                    )

    def _new_batch(self, region_id: str, data_as_of: datetime) -> str:
        batch_id = hashlib.sha256(f"geo008:{uuid.uuid4()}".encode("ascii")).hexdigest()
        self.created_batches.add(batch_id)
        source_hash = hashlib.sha256(f"source:{batch_id}".encode("ascii")).hexdigest()
        with psycopg.connect(self.owner_dsn) as connection:
            connection.execute(
                """INSERT INTO geo.import_batch (
                       batch_id, region_id, source, pipeline_version, sha256, source_url,
                       size_bytes, data_as_of, replication_sequence, replication_url, license, diagnostics
                   ) VALUES (%s, %s, 'osm', 'geo008-test-v1', %s, %s, 1, %s, %s, %s, 'ODbL-1.0', '{}'::jsonb)""",
                (
                    batch_id,
                    region_id,
                    source_hash,
                    f"https://example.invalid/{region_id}/{batch_id}.osm.pbf",
                    data_as_of,
                    int(batch_id[:10], 16) + 1,
                    f"https://example.invalid/{region_id}/updates",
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

    def _add_boundary_way(self, batch_id: str, *, name: str = "Grenzweg", end_lon: float = 7.301) -> None:
        with psycopg.connect(self.owner_dsn) as connection:
            connection.execute(
                """INSERT INTO geo.source_node (batch_id, node_key, tags, geom)
                   VALUES (%s, '910001', '{}'::jsonb, ST_GeomFromText('POINT(7.3 49.48)', 4326)),
                          (%s, '910002', '{}'::jsonb, ST_GeomFromText('POINT(7.301 49.4805)', 4326))""",
                (batch_id, batch_id),
            )
            connection.execute(
                """INSERT INTO geo.source_way (batch_id, way_key, node_refs, tags, geom)
                   VALUES (%s, '900001', %s, %s, ST_GeomFromText(%s, 4326))""",
                (
                    batch_id,
                    ["910001", "910002"],
                    Jsonb({"highway": "primary", "name": name}),
                    f"LINESTRING(7.3 49.48, {end_lon} 49.4805)",
                ),
            )
        self._add_feature(
            batch_id,
            "W",
            "900001",
            "road",
            {"highway": "primary", "name": name},
            f"LINESTRING(7.3 49.48, {end_lon} 49.4805)",
        )

    def _publish(self, batch_ids: list[str]) -> dict[str, Any]:
        release_id = publish.release_id_for(batch_ids)
        self.created_releases.add(release_id)
        with psycopg.connect(self.owner_dsn) as connection:
            return publish.publish_batches(connection, "woc_geo_test", batch_ids)

    def _release_ids(self, release_id: str) -> list[str]:
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            return connection.execute(
                "SELECT id FROM geo.release_feature WHERE release_id = %s ORDER BY id COLLATE \"C\"",
                (release_id,),
            ).fetchall()

    def _active_release(self) -> str | None:
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            row = connection.execute(
                "SELECT release_id FROM geo.active_release WHERE slot = true"
            ).fetchone()
            return row[0] if row else None

    @contextmanager
    def _reader_connection(self) -> Iterator[psycopg.Connection[Any]]:
        with psycopg.connect(self.reader_dsn) as connection:
            yield connection

    def test_realistic_replacement_flow_keeps_identity_and_old_http_release(self) -> None:
        rlp_old = self._new_batch("rheinland-pfalz", OLDER_DATA_AS_OF)
        saarland_old = self._new_batch("saarland", OLDER_DATA_AS_OF)
        self._add_boundary_way(rlp_old)
        self._add_boundary_way(saarland_old)
        self._add_feature(
            rlp_old, "N", "900002", "poi", {"amenity": "cafe", "name": "Alte Station"},
            "POINT(7.3004 49.4801)",
        )
        self._add_feature(
            saarland_old, "N", "900002", "poi", {"name": "Alte Station", "amenity": "cafe"},
            "POINT(7.3004 49.4801)",
        )

        single = self._publish([rlp_old])
        single_release = single["releaseId"]
        self.assertIn((STABLE_WAY_ID,), self._release_ids(single_release))

        dual = self._publish([rlp_old, saarland_old])
        old_dual_release = dual["releaseId"]
        old_ids = self._release_ids(old_dual_release)
        self.assertEqual(old_ids.count((STABLE_WAY_ID,)), 1)
        self.assertEqual(old_ids.count((REMOVED_FEATURE_ID,)), 1)
        self.assertEqual(self._active_release(), old_dual_release)

        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            for batch_id in (rlp_old, saarland_old):
                refs = connection.execute(
                    "SELECT node_refs FROM geo.source_way WHERE batch_id = %s AND way_key = '900001'",
                    (batch_id,),
                ).fetchone()
                self.assertEqual(refs[0], ["910001", "910002"])

        rlp_new = self._new_batch("rheinland-pfalz", NEWER_DATA_AS_OF)
        saarland_new = self._new_batch("saarland", NEWER_DATA_AS_OF)
        self._add_boundary_way(rlp_new, name="Neuer Grenzweg", end_lon=7.3012)
        self._add_boundary_way(saarland_new, name="Neuer Grenzweg", end_lon=7.3012)
        newer = self._publish([rlp_new, saarland_new])
        newer_release = newer["releaseId"]
        newer_ids = self._release_ids(newer_release)
        self.assertEqual(newer_ids, [(STABLE_WAY_ID,)])
        self.assertIn((STABLE_WAY_ID,), old_ids)
        self.assertNotIn((REMOVED_FEATURE_ID,), newer_ids)
        self.assertEqual(self._active_release(), newer_release)

        zoom, x, y = _tile_for(7.3005, 49.4802)
        application = world_service.create_app(connection_factory=self._reader_connection)
        with TestClient(application) as client:
            response = client.get(
                f"/v1/world/{old_dual_release}/tiles/{zoom}/{x}/{y}?layers=road"
            )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["Cache-Control"], "public, max-age=31536000, immutable")
        self.assertIn(STABLE_WAY_ID, [feature["id"] for feature in response.json()["features"]])

        rlp_conflict = self._new_batch("rheinland-pfalz", NEWER_DATA_AS_OF)
        saarland_conflict = self._new_batch("saarland", NEWER_DATA_AS_OF)
        self._add_boundary_way(rlp_conflict, name="Variante A")
        self._add_boundary_way(saarland_conflict, name="Variante B")
        conflict_release = publish.release_id_for([rlp_conflict, saarland_conflict])
        self.created_releases.add(conflict_release)
        with self.assertRaises(publish.PublishFailure) as error:
            self._publish([rlp_conflict, saarland_conflict])
        message = str(error.exception)
        self.assertIn(STABLE_WAY_ID, message)
        self.assertIn("rheinland-pfalz", message)
        self.assertIn("saarland", message)
        self.assertEqual(self._active_release(), newer_release)
        with psycopg.connect(self.owner_dsn, autocommit=True) as connection:
            self.assertIsNone(
                connection.execute(
                    "SELECT 1 FROM geo.release WHERE release_id = %s", (conflict_release,)
                ).fetchone()
            )

        reactivation = subprocess.run(
            [
                sys.executable,
                str(GEO_ROOT / "release" / "publish.py"),
                "--dsn", OWNER_DSN_ENV,
                "--activate-existing", old_dual_release,
            ],
            cwd=GEO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(reactivation.returncode, 0, reactivation.stderr)
        self.assertTrue(json.loads(reactivation.stdout)["activatedExisting"])
        self.assertEqual(self._active_release(), old_dual_release)


if __name__ == "__main__":
    unittest.main(verbosity=2)
