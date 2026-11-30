from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import unittest
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict


GEO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEO_ROOT))
from read import repository  # noqa: E402
from service import app as service_app  # noqa: E402


TEST_OWNER_DSN_ENV = "WOC_GEO_TEST_OWNER_DSN_FILE"
TEST_READER_DSN_ENV = "WOC_GEO_TEST_READER_DSN_FILE"
DEV_READER_DSN_ENV = "WOC_GEO_DEV_READER_DSN_FILE"
TEST_OWNER_DSN_PATH = Path(os.environ.get(TEST_OWNER_DSN_ENV, ""))
TEST_READER_DSN_PATH = Path(os.environ.get(TEST_READER_DSN_ENV, ""))
DEV_READER_DSN_PATH = Path(os.environ.get(DEV_READER_DSN_ENV, ""))
BREAKWATER_READY = TEST_OWNER_DSN_PATH.is_file() and TEST_READER_DSN_PATH.is_file()
RHEINLAND_PFALZ_READY = DEV_READER_DSN_PATH.is_file()


class _FakeConnection:
    def __init__(self) -> None:
        self.closed = False

    def __enter__(self) -> _FakeConnection:
        return self

    def __exit__(self, *_: object) -> None:
        self.closed = True


class _FakeRepository:
    def __init__(self) -> None:
        self.active_release: dict[str, object] | None = {
            "releaseId": "a" * 64,
            "dataAsOf": None,
            "attribution": [],
        }
        self.tile_result = b'{"type":"FeatureCollection","features":[]}'
        self.tile_error: Exception | None = None

    def get_active_release(self, _connection: object) -> dict[str, object] | None:
        return self.active_release

    def get_tile(
        self,
        _connection: object,
        _release_id: str,
        _z: int,
        _x: int,
        _y: int,
        _layers: list[str],
    ) -> bytes:
        if self.tile_error is not None:
            raise self.tile_error
        return self.tile_result


class _FakeConnectionFactory:
    def __init__(self, connection: _FakeConnection | None = None) -> None:
        self.connection = connection or _FakeConnection()
        self.calls = 0

    @contextmanager
    def __call__(self) -> Iterator[_FakeConnection]:
        self.calls += 1
        try:
            yield self.connection
        finally:
            self.connection.closed = True


class WorldServiceHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.geo_repository = _FakeRepository()
        self.connection_factory = _FakeConnectionFactory()
        self.client = TestClient(service_app.create_app(
            geo_repository=self.geo_repository,
            connection_factory=self.connection_factory,
        ))

    def _assert_error(self, response: object, status: int, code: str) -> None:
        self.assertEqual(response.status_code, status)
        self.assertEqual(response.json(), {"error": {"code": code}})
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_discovery_shape_and_cache_policy(self) -> None:
        response = self.client.get("/v1/world")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "releaseId": "a" * 64,
            "dataAsOf": None,
            "attribution": [],
        })
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["content-type"], "application/json")
        self.assertTrue(self.connection_factory.connection.closed)

    def test_missing_active_release_has_its_specific_error(self) -> None:
        self.geo_repository.active_release = None
        self._assert_error(self.client.get("/v1/world"), 503, "NO_ACTIVE_RELEASE")

    def test_tile_geojson_shape_content_type_and_immutable_cache(self) -> None:
        self.geo_repository.tile_result = (
            b'{"type":"FeatureCollection","features":[{"type":"Feature",'
            b'"id":"osm/N/1/poi","properties":{"layer":"poi"},"geometry":'
            b'{"type":"Point","coordinates":[7.1,50.7]}}]}'
        )
        response = self.client.get(f"/v1/world/{'a' * 64}/tiles/10/535/347?layers=poi")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/geo+json")
        self.assertEqual(response.headers["cache-control"], "public, max-age=31536000, immutable")
        self.assertEqual(response.content, self.geo_repository.tile_result)
        self.assertEqual(json.loads(response.content)["type"], "FeatureCollection")
        self.assertNotIn("access-control-allow-origin", response.headers)
        self.assertTrue(self.connection_factory.connection.closed)

    def test_invalid_path_and_layer_values_use_contract_error(self) -> None:
        release_id = "a" * 64
        invalid_urls = (
            f"/v1/world/{'A' * 64}/tiles/10/535/347?layers=poi",
            f"/v1/world/{release_id}/tiles/not-a-number/535/347?layers=poi",
            f"/v1/world/{release_id}/tiles/-1/535/347?layers=poi",
            f"/v1/world/{release_id}/tiles/9/0/0?layers=poi",
            f"/v1/world/{release_id}/tiles/19/0/0?layers=poi",
            f"/v1/world/{release_id}/tiles/10/1024/0?layers=poi",
            f"/v1/world/{release_id}/tiles/10/0/1024?layers=poi",
            f"/v1/world/{release_id}/tiles/10/535/347",
            f"/v1/world/{release_id}/tiles/10/535/347?layers=unknown",
            f"/v1/world/{release_id}/tiles/10/535/347?layers=poi,poi",
            f"/v1/world/{release_id}/tiles/10/535/347?layers=poi&layers=road",
            f"/v1/world/{release_id}/tiles/10/535/347?layers=address,building,landuse,path,poi,road,transport,water,address",
        )
        for url in invalid_urls:
            with self.subTest(url=url):
                self._assert_error(self.client.get(url), 400, "INVALID_TILE")

    def test_repository_failures_map_to_exact_contract_codes_and_close(self) -> None:
        unknown_repo = _FakeRepository()
        unknown_repo.tile_error = repository.ReleaseNotFound("a" * 64)
        unknown_client = TestClient(service_app.create_app(
            geo_repository=unknown_repo, connection_factory=_FakeConnectionFactory()
        ))
        self._assert_error(
            unknown_client.get(f"/v1/world/{'a' * 64}/tiles/10/535/347?layers=poi"),
            404,
            "RELEASE_NOT_FOUND",
        )

        dense_repo = _FakeRepository()
        dense_repo.tile_error = repository.TileTooDense("candidate", 5001, 5000)
        dense_factory = _FakeConnectionFactory()
        dense_client = TestClient(service_app.create_app(
            geo_repository=dense_repo, connection_factory=dense_factory
        ))
        self._assert_error(
            dense_client.get(f"/v1/world/{'a' * 64}/tiles/10/535/347?layers=poi"),
            422,
            "TILE_TOO_DENSE",
        )
        self.assertTrue(dense_factory.connection.closed)

        failing_repo = _FakeRepository()
        failing_repo.tile_error = psycopg.OperationalError("password and SQL must not be returned")
        failing_factory = _FakeConnectionFactory()
        failing_client = TestClient(service_app.create_app(
            geo_repository=failing_repo, connection_factory=failing_factory
        ))
        response = failing_client.get(f"/v1/world/{'a' * 64}/tiles/10/535/347?layers=poi")
        self._assert_error(response, 503, "WORLD_UNAVAILABLE")
        self.assertNotIn("password", response.text)
        self.assertNotIn("SQL", response.text)
        self.assertTrue(failing_factory.connection.closed)

    def test_connection_is_closed_when_discovery_repository_fails(self) -> None:
        failing_repo = _FakeRepository()
        failing_repo.active_release = None
        factory = _FakeConnectionFactory()

        class RaisingRepository(_FakeRepository):
            def get_active_release(self, _connection: object) -> None:
                raise psycopg.OperationalError("private connection details")

        response = TestClient(service_app.create_app(
            geo_repository=RaisingRepository(), connection_factory=factory
        )).get("/v1/world")
        self._assert_error(response, 503, "WORLD_UNAVAILABLE")
        self.assertTrue(factory.connection.closed)

    def test_connection_timeout_maps_to_world_unavailable(self) -> None:
        def timed_out_connection() -> object:
            raise psycopg.OperationalError("connection timeout with private details")

        response = TestClient(service_app.create_app(
            geo_repository=_FakeRepository(), connection_factory=timed_out_connection
        )).get("/v1/world")
        self._assert_error(response, 503, "WORLD_UNAVAILABLE")
        self.assertNotIn("private details", response.text)

    def test_reader_secret_file_and_three_second_connect_timeout(self) -> None:
        dsn = "host=db dbname=woc_geo_test user=woc_geo_reader password=secret sslmode=disable"
        fake_connection = _FakeConnection()
        with TemporaryDirectory() as temporary:
            secret_path = Path(temporary) / "reader-dsn"
            secret_path.write_text(dsn, encoding="utf-8")
            with patch.dict(os.environ, {"WOC_GEO_READER_DSN_FILE": str(secret_path)}):
                with patch.object(service_app.psycopg, "connect", return_value=fake_connection) as connect:
                    connection_context = service_app._reader_connection()
                    self.assertIs(connection_context, fake_connection)
                    connect.assert_called_once_with(dsn, connect_timeout=3)

            writer_path = Path(temporary) / "writer-dsn"
            writer_path.write_text(
                "host=db dbname=woc_geo_test user=woc_geo_writer password=secret",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"WOC_GEO_READER_DSN_FILE": str(writer_path)}):
                with self.assertRaises(RuntimeError):
                    service_app._reader_connection()


def _checked_dsn(path: Path, *, database: str, role: str) -> str:
    dsn = path.read_text(encoding="utf-8").strip()
    parameters = conninfo_to_dict(dsn)
    if (
        parameters.get("dbname") != database
        or parameters.get("user") != role
        or parameters.get("host") != "db"
        or parameters.get("port", "5432") != "5432"
    ):
        raise AssertionError(f"Reader-Integration muss auf {database} als {role} im Compose-Netz zeigen.")
    return dsn


@unittest.skipUnless(BREAKWATER_READY, "Breakwater-HTTP-Integration läuft im GEO-Compose-Testcontainer.")
class BreakwaterWorldServiceAcceptanceTests(unittest.TestCase):
    owner_dsn: str
    reader_dsn: str
    release_id: str
    original_active_release: str | None
    switched_release: str | None

    @classmethod
    def setUpClass(cls) -> None:
        cls.owner_dsn = _checked_dsn(
            TEST_OWNER_DSN_PATH, database="woc_geo_test", role="woc_geo_owner"
        )
        cls.reader_dsn = _checked_dsn(
            TEST_READER_DSN_PATH, database="woc_geo_test", role="woc_geo_reader"
        )
        with psycopg.connect(cls.reader_dsn, connect_timeout=3) as connection:
            database, user = connection.execute("SELECT current_database(), current_user").fetchone()
            if (database, user) != ("woc_geo_test", "woc_geo_reader"):
                raise AssertionError("Breakwater-Service muss als woc_geo_reader in woc_geo_test lesen.")
            cls.original_active_release = connection.execute(
                "SELECT release_id FROM geo.active_release WHERE slot = true"
            ).fetchone()
            cls.original_active_release = cls.original_active_release[0] if cls.original_active_release else None
            privileges = connection.execute(
                """SELECT has_table_privilege(current_user, 'geo.release_feature', 'INSERT'),
                          has_table_privilege(current_user, 'geo.release_feature', 'UPDATE'),
                          has_table_privilege(current_user, 'geo.release_feature', 'DELETE')"""
            ).fetchone()
        if cls.original_active_release is None:
            raise AssertionError("woc_geo_test muss einen aktiven Breakwater-Release enthalten.")
        if privileges != (False, False, False):
            raise AssertionError("Der World Service darf keine Geo-Schreibrechte besitzen.")
        cls.release_id = cls.original_active_release
        cls.switched_release = None
        cls.client = TestClient(service_app.create_app(
            geo_repository=repository,
            connection_factory=lambda: psycopg.connect(cls.reader_dsn, connect_timeout=3),
        ))

    @classmethod
    def tearDownClass(cls) -> None:
        if not cls.switched_release:
            return
        with psycopg.connect(cls.owner_dsn, autocommit=True, connect_timeout=3) as connection:
            with connection.transaction():
                if cls.original_active_release is None:
                    connection.execute(
                        "DELETE FROM geo.active_release WHERE release_id = %s", (cls.switched_release,)
                    )
                else:
                    connection.execute(
                        """INSERT INTO geo.active_release (slot, release_id) VALUES (true, %s)
                           ON CONFLICT (slot) DO UPDATE SET release_id = EXCLUDED.release_id""",
                        (cls.original_active_release,),
                    )
                connection.execute("DELETE FROM geo.release WHERE release_id = %s", (cls.switched_release,))

    def _breakwater_tile(self) -> tuple[int, int, int]:
        with psycopg.connect(self.reader_dsn, connect_timeout=3) as connection:
            longitude, latitude = connection.execute(
                """SELECT ST_X(point), ST_Y(point)
                   FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(400000, 5500000), 25832), 4326) AS point) t"""
            ).fetchone()
        zoom = 10
        scale = 2**zoom
        tile_x = int((longitude + 180.0) / 360.0 * scale)
        radians = math.radians(latitude)
        tile_y = int((1.0 - math.asinh(math.tan(radians)) / math.pi) / 2.0 * scale)
        return zoom, tile_x, tile_y

    def test_breakwater_discovery_and_real_tile_response(self) -> None:
        world_response = self.client.get("/v1/world")
        self.assertEqual(world_response.status_code, 200)
        self.assertEqual(world_response.headers["cache-control"], "no-store")
        self.assertEqual(world_response.json(), {
            "releaseId": self.release_id,
            "dataAsOf": None,
            "attribution": [],
        })

        zoom, tile_x, tile_y = self._breakwater_tile()
        tile_response = self.client.get(
            f"/v1/world/{self.release_id}/tiles/{zoom}/{tile_x}/{tile_y}?layers=address,building,landuse,path,poi,road,transport,water"
        )
        self.assertEqual(tile_response.status_code, 200)
        self.assertEqual(tile_response.headers["content-type"], "application/geo+json")
        self.assertEqual(tile_response.headers["cache-control"], service_app.TILE_CACHE_CONTROL)
        payload = json.loads(tile_response.content)
        self.assertEqual(payload["type"], "FeatureCollection")
        self.assertEqual(len(payload["features"]), 68, f"tile={zoom}/{tile_x}/{tile_y}, release={self.release_id}")
        self.assertTrue(all(set(feature) == {"type", "id", "properties", "geometry"} for feature in payload["features"]))
        self.assertTrue(all(set(feature["properties"]) <= {"layer", "name"} for feature in payload["features"]))

    def test_unknown_release_and_valid_empty_tile_are_distinct(self) -> None:
        unknown_release = hashlib.sha256(f"unknown-service-release:{uuid.uuid4()}".encode("ascii")).hexdigest()
        unknown = self.client.get(f"/v1/world/{unknown_release}/tiles/10/0/0?layers=poi")
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(unknown.json(), {"error": {"code": "RELEASE_NOT_FOUND"}})
        empty = self.client.get(
            f"/v1/world/{self.release_id}/tiles/10/0/0?layers=poi"
        )
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json(), {"type": "FeatureCollection", "features": []})

    def test_database_density_limit_maps_to_422_without_partial_data(self) -> None:
        release_id = hashlib.sha256(f"geo-service-density-test:{uuid.uuid4()}".encode("ascii")).hexdigest()
        with psycopg.connect(self.owner_dsn, connect_timeout=3) as connection:
            with connection.transaction():
                connection.execute(
                    "INSERT INTO geo.release (release_id, data_as_of, attribution) VALUES (%s, NULL, '[]'::jsonb)",
                    (release_id,),
                )
                connection.cursor().executemany(
                    """INSERT INTO geo.release_feature (release_id, id, layer, tags, geom)
                       VALUES (%s, %s, 'poi', '{}'::jsonb, ST_SetSRID(ST_MakePoint(0.05, 0.05), 4326))""",
                    ((release_id, f"service-density/{index:05d}") for index in range(5001)),
                )

        try:
            response = self.client.get(
                f"/v1/world/{release_id}/tiles/10/512/511?layers=poi"
            )
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json(), {"error": {"code": "TILE_TOO_DENSE"}})
            self.assertEqual(response.headers["cache-control"], "no-store")
        finally:
            with psycopg.connect(self.owner_dsn, connect_timeout=3) as connection:
                with connection.transaction():
                    connection.execute(
                        "DELETE FROM geo.release_feature WHERE release_id = %s", (release_id,)
                    )
                    connection.execute("DELETE FROM geo.release WHERE release_id = %s", (release_id,))

    def test_explicit_release_stays_available_after_active_pointer_switch(self) -> None:
        zoom, tile_x, tile_y = self._breakwater_tile()
        old_url = f"/v1/world/{self.release_id}/tiles/{zoom}/{tile_x}/{tile_y}?layers=poi"
        before = self.client.get(old_url)
        self.assertEqual(before.status_code, 200)

        switched = hashlib.sha256(f"geo-service-pointer-test:{uuid.uuid4()}".encode("ascii")).hexdigest()
        type(self).switched_release = switched
        with psycopg.connect(self.owner_dsn, connect_timeout=3) as connection:
            with connection.transaction():
                connection.execute(
                    "INSERT INTO geo.release (release_id, data_as_of, attribution) VALUES (%s, NULL, '[]'::jsonb)",
                    (switched,),
                )
                connection.execute(
                    "UPDATE geo.active_release SET release_id = %s WHERE slot = true", (switched,)
                )

        current = self.client.get("/v1/world")
        after = self.client.get(old_url)
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.json()["releaseId"], switched)
        self.assertEqual(after.status_code, 200)
        self.assertEqual(after.content, before.content)
        self.assertEqual(after.headers["cache-control"], service_app.TILE_CACHE_CONTROL)


@unittest.skipUnless(RHEINLAND_PFALZ_READY, "Rheinland-Pfalz-HTTP-Integration läuft mit dev-Reader-Secret.")
class RheinlandPfalzWorldServiceAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.reader_dsn = _checked_dsn(
            DEV_READER_DSN_PATH, database="woc_geo_dev", role="woc_geo_reader"
        )
        cls.client = TestClient(service_app.create_app(
            geo_repository=repository,
            connection_factory=lambda: psycopg.connect(cls.reader_dsn, connect_timeout=3),
        ))

    def test_osm_release_attribution_and_real_mainz_tile(self) -> None:
        world_response = self.client.get("/v1/world")
        self.assertEqual(world_response.status_code, 200)
        world = world_response.json()
        self.assertEqual(world_response.headers["cache-control"], "no-store")
        self.assertIsInstance(world["releaseId"], str)
        self.assertRegex(world["releaseId"], r"^[0-9a-f]{64}$")
        self.assertEqual(world["dataAsOf"], "2026-11-29T21:21:19Z")
        self.assertIn(
            {"text": "© OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright"},
            world["attribution"],
        )

        response = self.client.get(
            f"/v1/world/{world['releaseId']}/tiles/16/34269/22228?layers=address,building,landuse,path,poi,road,transport,water"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/geo+json")
        self.assertEqual(response.headers["cache-control"], service_app.TILE_CACHE_CONTROL)
        payload = response.json()
        self.assertEqual(payload["type"], "FeatureCollection")
        self.assertEqual(len(payload["features"]), 332)
        self.assertTrue(all(set(feature["properties"]) <= {"layer", "name"} for feature in payload["features"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
