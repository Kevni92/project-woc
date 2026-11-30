from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import unittest
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.types.json import Jsonb


GEO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEO_ROOT))
from read import repository  # noqa: E402


OWNER_DSN_ENV = "WOC_GEO_TEST_OWNER_DSN_FILE"
READER_DSN_ENV = "WOC_GEO_TEST_READER_DSN_FILE"
OWNER_DSN_PATH = Path(os.environ.get(OWNER_DSN_ENV, ""))
READER_DSN_PATH = Path(os.environ.get(READER_DSN_ENV, ""))
INTEGRATION_READY = OWNER_DSN_PATH.is_file() and READER_DSN_PATH.is_file()
ALL_LAYERS = ["address", "building", "landuse", "path", "poi", "road", "transport", "water"]
TEST_TILE = (10, 512, 511)


class TileValidationTests(unittest.TestCase):
    def test_release_id_must_be_lowercase_sha256(self) -> None:
        for release_id in ("", "a" * 63, "A" * 64, "g" * 64, None):
            with self.subTest(release_id=release_id), self.assertRaises(repository.InvalidTile):
                repository._validate_release_id(release_id)

    def test_xyz_zoom_range_and_integer_bounds_are_validated(self) -> None:
        for values in (
            (9, 0, 0), (19, 0, 0), (10, -1, 0), (10, 0, -1),
            (10, 1024, 0), (10, 0, 1024), (10.0, 0, 0), (10, True, 0),
        ):
            with self.subTest(values=values), self.assertRaises(repository.InvalidTile):
                repository._validate_tile(*values)

    def test_layer_selection_is_required_unique_and_allowlisted(self) -> None:
        for layers in ([], ["building"] * 2, ["unknown"], ALL_LAYERS + ["poi"], "building"):
            with self.subTest(layers=layers), self.assertRaises(repository.InvalidTile):
                repository._validate_layers(layers)
        self.assertEqual(repository._validate_layers(["road", "building"]), ["building", "road"])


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


@unittest.skipUnless(INTEGRATION_READY, "DB-Integration läuft im privaten GEO-Compose-Testcontainer.")
class TileReadAcceptanceTests(unittest.TestCase):
    owner_dsn: str
    reader_dsn: str
    active_release: dict[str, Any]

    @classmethod
    def setUpClass(cls) -> None:
        cls.owner_dsn = _checked_dsn(OWNER_DSN_ENV, OWNER_DSN_PATH, "woc_geo_owner")
        cls.reader_dsn = _checked_dsn(READER_DSN_ENV, READER_DSN_PATH, "woc_geo_reader")
        with psycopg.connect(cls.reader_dsn) as connection:
            cls.active_release = repository.get_active_release(connection)
            database, user = connection.execute("SELECT current_database(), current_user").fetchone()
            if (database, user) != ("woc_geo_test", "woc_geo_reader"):
                raise AssertionError("Tile-Integrationstests müssen den Test-Reader verwenden.")
        if cls.active_release is None or cls.active_release["dataAsOf"] is not None:
            raise AssertionError("woc_geo_test muss den aktiven Breakwater-Release enthalten.")
        cls.created_releases: set[str] = set()

    @classmethod
    def tearDownClass(cls) -> None:
        if not cls.created_releases:
            return
        release_ids = sorted(cls.created_releases)
        with psycopg.connect(cls.owner_dsn) as connection:
            with connection.transaction():
                connection.execute(
                    "DELETE FROM geo.release_feature WHERE release_id = ANY(%s)", (release_ids,)
                )
                connection.execute(
                    "DELETE FROM geo.release_region WHERE release_id = ANY(%s)", (release_ids,)
                )
                connection.execute("DELETE FROM geo.release WHERE release_id = ANY(%s)", (release_ids,))

    def _new_release(self, features: Sequence[tuple[str, str, dict[str, Any], str]] = ()) -> str:
        release_id = hashlib.sha256(f"geo-tile-test:{uuid.uuid4()}".encode("ascii")).hexdigest()
        self.created_releases.add(release_id)
        with psycopg.connect(self.owner_dsn) as connection:
            connection.execute(
                "INSERT INTO geo.release (release_id, data_as_of, attribution) VALUES (%s, NULL, %s)",
                (release_id, Jsonb([])),
            )
            if features:
                connection.cursor().executemany(
                    """INSERT INTO geo.release_feature (release_id, id, layer, tags, geom)
                       VALUES (%s, %s, %s, %s, ST_GeomFromText(%s, 4326))""",
                    (
                        (release_id, feature_id, layer, Jsonb(tags), wkt)
                        for feature_id, layer, tags, wkt in features
                    ),
                )
        return release_id

    def _tile(
        self,
        release_id: str,
        tile: tuple[int, int, int] = TEST_TILE,
        layers: list[str] = ALL_LAYERS,
    ) -> bytes:
        with psycopg.connect(self.reader_dsn) as connection:
            return repository.get_tile(connection, release_id, *tile, layers)

    def _set_name(self, release_id: str, feature_id: str, name: str) -> None:
        with psycopg.connect(self.owner_dsn) as connection:
            connection.execute(
                "UPDATE geo.release_feature SET tags = jsonb_build_object('name', %s::text) "
                "WHERE release_id = %s AND id = %s",
                (name, release_id, feature_id),
            )

    def test_active_breakwater_release_is_read_twice_as_identical_geojson(self) -> None:
        with psycopg.connect(self.reader_dsn) as connection:
            origin = connection.execute(
                """SELECT ST_X(point), ST_Y(point)
                   FROM (SELECT ST_Transform(ST_SetSRID(ST_MakePoint(400000, 5500000), 25832), 4326) AS point) AS t"""
            ).fetchone()
        longitude, latitude = origin
        zoom = 10
        scale = 2**zoom
        x = int((longitude + 180.0) / 360.0 * scale)
        latitude_radians = math.radians(latitude)
        y = int((1.0 - math.asinh(math.tan(latitude_radians)) / math.pi) / 2.0 * scale)

        first = self._tile(self.active_release["releaseId"], (zoom, x, y))
        second = self._tile(self.active_release["releaseId"], (zoom, x, y))
        self.assertEqual(first, second)
        payload = json.loads(first)
        self.assertEqual(payload["type"], "FeatureCollection")
        self.assertEqual(len(payload["features"]), 68)
        self.assertTrue(all(set(feature["properties"]) <= {"layer", "name"} for feature in payload["features"]))

    def test_clips_point_line_multipolygon_hole_and_excludes_lower_dimension_touch(self) -> None:
        boundary_point = "osm/N/edge/poi"
        crossing_line = "osm/W/crossing/road"
        crossing_area = "osm/R/area/water"
        touching_line = "osm/W/touch/road"
        with psycopg.connect(self.reader_dsn) as connection:
            boundary_x = connection.execute(
                "SELECT ST_XMax(ST_Transform(ST_TileEnvelope(10, 512, 511), 4326))"
            ).fetchone()[0]
        release_id = self._new_release([
            (boundary_point, "poi", {"name": "Grenzpunkt", "amenity": "bench"}, f"POINT({boundary_x!r} 0.2)"),
            (crossing_line, "road", {"name": "Grenzstraße", "highway": "residential"}, "LINESTRING(0.30 0.1, 0.40 0.1)"),
            (
                crossing_area,
                "water",
                {"name": "Teich", "water": "lake", "private": "raw-tag"},
                "MULTIPOLYGON(((0.30 0.05,0.40 0.05,0.40 0.15,0.30 0.15,0.30 0.05),"
                "(0.32 0.07,0.32 0.09,0.34 0.09,0.34 0.07,0.32 0.07)),"
                "((0.50 0.05,0.55 0.05,0.55 0.10,0.50 0.10,0.50 0.05)))",
            ),
            (touching_line, "road", {"highway": "service"}, "LINESTRING(-0.1 0.2,0 0.2)"),
        ])
        left = json.loads(self._tile(release_id, (10, 512, 511)))
        right = json.loads(self._tile(release_id, (10, 513, 511)))
        left_by_id = {feature["id"]: feature for feature in left["features"]}
        right_by_id = {feature["id"]: feature for feature in right["features"]}

        self.assertEqual(set(left_by_id), {boundary_point, crossing_line, crossing_area})
        self.assertEqual(set(right_by_id), {boundary_point, crossing_line, crossing_area})
        self.assertEqual(left_by_id[boundary_point]["geometry"], right_by_id[boundary_point]["geometry"])
        self.assertEqual(left_by_id[boundary_point]["properties"], {"layer": "poi", "name": "Grenzpunkt"})
        self.assertEqual(left_by_id[crossing_line]["properties"], {"layer": "road", "name": "Grenzstraße"})
        self.assertEqual(left_by_id[crossing_area]["properties"], {"layer": "water", "name": "Teich"})
        self.assertNotIn("private", json.dumps(left_by_id[crossing_area]))
        self.assertNotIn("tags", left_by_id[crossing_area])

        left_area = left_by_id[crossing_area]["geometry"]
        self.assertIn(left_area["type"], {"Polygon", "MultiPolygon"})
        polygons = [left_area["coordinates"]] if left_area["type"] == "Polygon" else left_area["coordinates"]
        self.assertTrue(any(len(polygon) == 2 for polygon in polygons), "Polygonloch wurde nicht erhalten.")
        for polygon in polygons:
            for index, ring in enumerate(polygon):
                twice_area = sum(
                    ring[position][0] * ring[position + 1][1]
                    - ring[position + 1][0] * ring[position][1]
                    for position in range(len(ring) - 1)
                )
                self.assertGreater(twice_area, 0) if index == 0 else self.assertLess(twice_area, 0)

        with psycopg.connect(self.reader_dsn) as connection:
            for tile_x, payload in ((512, left), (513, right)):
                for feature in payload["features"]:
                    covered = connection.execute(
                        """SELECT ST_Covers(
                               ST_Buffer(ST_Transform(ST_TileEnvelope(10, %s, 511), 4326), 1e-12),
                               ST_GeomFromGeoJSON(%s)
                           )""",
                        (tile_x, json.dumps(feature["geometry"], separators=(",", ":"))),
                    ).fetchone()[0]
                    self.assertTrue(covered, f"{feature['id']} ragt über die XYZ-Kachelgrenze.")

        roads = json.loads(self._tile(release_id, (10, 512, 511), ["road"]))
        self.assertEqual([feature["id"] for feature in roads["features"]], [crossing_line])

    def test_unknown_release_and_valid_empty_tile_are_distinct(self) -> None:
        with self.assertRaises(repository.ReleaseNotFound):
            self._tile("0" * 64)
        release_id = self._new_release([
            ("test/F/remote/poi", "poi", {"name": "weit weg"}, "POINT(40 40)"),
        ])
        self.assertEqual(self._tile(release_id), b'{"type":"FeatureCollection","features":[]}')

    def test_exact_candidate_limit_and_one_over_return_no_partial_data(self) -> None:
        features = [
            (f"test/poi/{index:05d}", "poi", {}, "POINT(0.05 0.05)")
            for index in range(5000)
        ]
        features.append(("test/building/over", "building", {}, "POINT(0.05 0.05)"))
        release_id = self._new_release(features)

        at_limit = json.loads(self._tile(release_id, layers=["poi"]))
        self.assertEqual(len(at_limit["features"]), 5000)
        self.assertEqual(
            [feature["id"] for feature in at_limit["features"]],
            sorted(feature["id"] for feature in at_limit["features"]),
        )
        with self.assertRaises(repository.TileTooDense) as raised:
            self._tile(release_id)
        self.assertEqual(raised.exception.reason, "candidate")
        self.assertEqual(raised.exception.observed, 5001)
        self.assertEqual(raised.exception.limit, 5000)

    def test_response_byte_limit_accepts_one_byte_under_and_rejects_one_over(self) -> None:
        feature_id = "test/F/large-name/poi"
        release_id = self._new_release([
            (feature_id, "poi", {"name": ""}, "POINT(0.05 0.05)"),
        ])
        base_size = len(self._tile(release_id))
        limit = repository.MAX_RESPONSE_BYTES
        self._set_name(release_id, feature_id, "x" * (limit - 1 - base_size))
        under = self._tile(release_id)
        self.assertEqual(len(under), limit - 1)

        self._set_name(release_id, feature_id, "x" * (limit + 1 - base_size))
        with self.assertRaises(repository.TileTooDense) as raised:
            self._tile(release_id)
        self.assertEqual(raised.exception.reason, "response-byte")
        self.assertEqual(raised.exception.observed, limit + 1)
        self.assertEqual(raised.exception.limit, limit)

    def test_reader_role_cannot_write_geo_data(self) -> None:
        with psycopg.connect(self.reader_dsn) as connection:
            privileges = connection.execute(
                """SELECT has_table_privilege(current_user, 'geo.release_feature', 'INSERT'),
                          has_table_privilege(current_user, 'geo.release_feature', 'UPDATE'),
                          has_table_privilege(current_user, 'geo.release_feature', 'DELETE')"""
            ).fetchone()
        self.assertEqual(privileges, (False, False, False))
