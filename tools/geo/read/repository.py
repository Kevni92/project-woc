"""Read-only deterministic XYZ tile queries over published geography."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from itertools import chain
from pathlib import Path
from typing import Any, Iterator

import psycopg
from psycopg.pq import TransactionStatus


ALLOWED_LAYERS = frozenset({
    "address", "building", "landuse", "path", "poi", "road", "transport", "water",
})
MIN_ZOOM = 10
MAX_ZOOM = 18
MAX_CANDIDATES = 5000
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
RELEASE_PATTERN = re.compile(r"^[0-9a-f]{64}$", re.ASCII)
SQL_PATH = Path(__file__).with_name("tile.sql")
EMPTY_COLLECTION_PREFIX = b'{"type":"FeatureCollection","features":['
EMPTY_COLLECTION_SUFFIX = b"]}"


class InvalidTile(ValueError):
    """The release ID, XYZ coordinate, or layer selection violates the read contract."""


class ReleaseNotFound(LookupError):
    """The requested immutable release does not exist."""

    def __init__(self, release_id: str) -> None:
        self.release_id = release_id
        super().__init__(f"Unbekannter Geo-Release {release_id}.")


class TileTooDense(RuntimeError):
    """The candidate or serialized response limit would be exceeded."""

    def __init__(self, reason: str, observed: int, limit: int) -> None:
        self.reason = reason
        self.observed = observed
        self.limit = limit
        super().__init__(f"Kachel überschreitet {reason}-Limit: {observed} > {limit}.")


def _load_queries(path: Path = SQL_PATH) -> dict[str, str]:
    queries: dict[str, list[str]] = {}
    active_name: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("-- name: "):
            active_name = line.removeprefix("-- name: ").strip()
            if not active_name or active_name in queries:
                raise RuntimeError("tile.sql enthält einen leeren oder doppelten Abfragenamen.")
            queries[active_name] = []
        elif active_name is not None:
            queries[active_name].append(line)
    loaded = {name: "\n".join(lines).strip() for name, lines in queries.items()}
    if set(loaded) != {"active_release", "tile_features"} or any(not sql for sql in loaded.values()):
        raise RuntimeError("tile.sql enthält eine leere oder fehlende Abfrage.")
    return loaded


QUERIES = _load_queries()


@contextmanager
def _read_only_transaction(connection: psycopg.Connection[Any]) -> Iterator[None]:
    if connection.info.transaction_status is not TransactionStatus.IDLE:
        raise RuntimeError("Geo-Read-Model benötigt eine Verbindung ohne offene Transaktion.")
    with connection.transaction():
        connection.execute("SET TRANSACTION READ ONLY")
        connection.execute("SET LOCAL statement_timeout = '3s'")
        yield


def _validate_release_id(release_id: object) -> str:
    if not isinstance(release_id, str) or not RELEASE_PATTERN.fullmatch(release_id):
        raise InvalidTile("Release-ID muss aus 64 Kleinbuchstaben-Hexzeichen bestehen.")
    return release_id


def _validate_tile(z: object, x: object, y: object) -> tuple[int, int, int]:
    if any(not isinstance(value, int) or isinstance(value, bool) for value in (z, x, y)):
        raise InvalidTile("XYZ-Koordinaten müssen ganze Zahlen sein.")
    if z < MIN_ZOOM or z > MAX_ZOOM:
        raise InvalidTile(f"Zoom muss zwischen {MIN_ZOOM} und {MAX_ZOOM} liegen.")
    if x < 0 or y < 0 or x >= 2**z or y >= 2**z:
        raise InvalidTile("XYZ-Koordinate liegt außerhalb des Zoomrasters.")
    return z, x, y


def _validate_layers(layers: object) -> list[str]:
    if not isinstance(layers, Sequence) or isinstance(layers, (str, bytes)):
        raise InvalidTile("Layer müssen als Liste übergeben werden.")
    selected = list(layers)
    if not 1 <= len(selected) <= 8:
        raise InvalidTile("Es müssen 1 bis 8 Layer angegeben werden.")
    if any(not isinstance(layer, str) or layer not in ALLOWED_LAYERS for layer in selected):
        raise InvalidTile("Layer enthält einen unbekannten Wert.")
    if len(set(selected)) != len(selected):
        raise InvalidTile("Layer dürfen nicht doppelt vorkommen.")
    return sorted(selected)


def _iso_utc(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def get_active_release(connection: psycopg.Connection[Any]) -> dict[str, Any] | None:
    """Return active release metadata in the v1 world shape, or ``None``."""
    with _read_only_transaction(connection):
        row = connection.execute(QUERIES["active_release"]).fetchone()
    if row is None:
        return None
    release_id, data_as_of, attribution = row
    return {
        "releaseId": release_id,
        "dataAsOf": _iso_utc(data_as_of),
        "attribution": attribution,
    }


def _encode_feature(
    feature_id: str,
    layer: str,
    name: str | None,
    geometry_json: str,
) -> bytes:
    properties: dict[str, str] = {"layer": layer}
    if name is not None:
        properties["name"] = name
    feature_header = {
        "type": "Feature",
        "id": feature_id,
        "properties": properties,
    }
    header_bytes = json.dumps(
        feature_header,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return header_bytes[:-1] + b',"geometry":' + geometry_json.encode("utf-8") + b"}"


def get_tile(
    connection: psycopg.Connection[Any],
    release_id: str,
    z: int,
    x: int,
    y: int,
    layers: Sequence[str],
) -> bytes:
    """Return a complete deterministic UTF-8 GeoJSON FeatureCollection."""
    selected_release = _validate_release_id(release_id)
    zoom, tile_x, tile_y = _validate_tile(z, x, y)
    selected_layers = _validate_layers(layers)

    parts = [EMPTY_COLLECTION_PREFIX]
    feature_count = 0
    serialized_size = len(EMPTY_COLLECTION_PREFIX) + len(EMPTY_COLLECTION_SUFFIX)
    with _read_only_transaction(connection):
        with connection.cursor(name="geo_tile_read") as cursor:
            cursor.execute(
                QUERIES["tile_features"],
                (selected_release, zoom, tile_x, tile_y, selected_layers),
            )
            first = cursor.fetchone()
            if first is None:
                raise RuntimeError("Kachelabfrage lieferte keine Zusammenfassungszeile.")
            release_exists, candidate_count = first[:2]
            if not release_exists:
                raise ReleaseNotFound(selected_release)
            if candidate_count > MAX_CANDIDATES:
                raise TileTooDense("candidate", candidate_count, MAX_CANDIDATES)

            for row in chain((first,), cursor):
                feature_id, layer, name, geometry_json = row[2:]
                if feature_id is None:
                    continue
                feature_bytes = _encode_feature(feature_id, layer, name, geometry_json)
                observed_size = serialized_size + len(feature_bytes) + (1 if feature_count else 0)
                if observed_size > MAX_RESPONSE_BYTES:
                    raise TileTooDense("response-byte", observed_size, MAX_RESPONSE_BYTES)
                if feature_count:
                    parts.append(b",")
                parts.append(feature_bytes)
                serialized_size = observed_size
                feature_count += 1
    parts.append(EMPTY_COLLECTION_SUFFIX)
    return b"".join(parts)
