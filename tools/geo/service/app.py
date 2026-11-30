"""Versioned HTTP surface for the GEO-005 read repository."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, ContextManager

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from psycopg.conninfo import conninfo_to_dict

from read import repository


WORLD_CACHE_CONTROL = "no-store"
TILE_CACHE_CONTROL = "public, max-age=31536000, immutable"
DECIMAL_PATH_SEGMENT = re.compile(r"[0-9]+", re.ASCII)


def _reader_connection() -> ContextManager[psycopg.Connection[Any]]:
    """Open one connection using only the configured reader secret file."""
    secret_path = os.environ.get("WOC_GEO_READER_DSN_FILE")
    if not secret_path:
        raise RuntimeError("WOC_GEO_READER_DSN_FILE ist nicht konfiguriert.")
    dsn = Path(secret_path).read_text(encoding="utf-8").strip()
    if not dsn:
        raise RuntimeError("Reader-Secret ist leer.")
    if conninfo_to_dict(dsn).get("user") != "woc_geo_reader":
        raise RuntimeError("Die Geo-HTTP-Verbindung muss die Reader-Rolle verwenden.")
    return psycopg.connect(dsn, connect_timeout=3)


def _error(status_code: int, code: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code}},
        headers={"Cache-Control": WORLD_CACHE_CONTROL},
    )


def _decimal_segment(value: str) -> int:
    if not DECIMAL_PATH_SEGMENT.fullmatch(value):
        raise repository.InvalidTile("XYZ-Pfadsegmente müssen nichtnegative Dezimalzahlen sein.")
    try:
        return int(value, 10)
    except ValueError as error:
        raise repository.InvalidTile("XYZ-Pfadsegment ist ungültig.") from error


def create_app(
    *,
    geo_repository: Any = repository,
    connection_factory: Callable[[], ContextManager[Any]] = _reader_connection,
) -> FastAPI:
    """Create the HTTP app with injectable repository and connection factory."""
    application = FastAPI(
        title="WOC World Service",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @application.get("/v1/world")
    def get_world() -> Response:
        try:
            with connection_factory() as connection:
                world = geo_repository.get_active_release(connection)
        except Exception:
            return _error(503, "WORLD_UNAVAILABLE")
        if world is None:
            return _error(503, "NO_ACTIVE_RELEASE")
        return JSONResponse(content=world, headers={"Cache-Control": WORLD_CACHE_CONTROL})

    @application.get("/v1/world/{release_id}/tiles/{z}/{x}/{y}")
    def get_tile(release_id: str, z: str, x: str, y: str, request: Request) -> Response:
        try:
            path_values = (_decimal_segment(z), _decimal_segment(x), _decimal_segment(y))
            layer_values = request.query_params.getlist("layers")
            if len(layer_values) != 1:
                raise repository.InvalidTile("layers muss genau einmal angegeben werden.")
            layers = layer_values[0].split(",")
            repository._validate_release_id(release_id)
            repository._validate_tile(*path_values)
            layers = repository._validate_layers(layers)
            with connection_factory() as connection:
                payload = geo_repository.get_tile(connection, release_id, *path_values, layers)
        except repository.InvalidTile:
            return _error(400, "INVALID_TILE")
        except repository.ReleaseNotFound:
            return _error(404, "RELEASE_NOT_FOUND")
        except repository.TileTooDense:
            return _error(422, "TILE_TOO_DENSE")
        except Exception:
            return _error(503, "WORLD_UNAVAILABLE")
        return Response(
            content=payload,
            media_type="application/geo+json",
            headers={"Cache-Control": TILE_CACHE_CONTROL},
        )

    return application


app = create_app()
