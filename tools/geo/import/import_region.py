"""Verify a regional PBF and promote its deterministic osm2pgsql Flex snapshot."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import urlsplit

import psycopg
from psycopg.conninfo import conninfo_to_dict


IMPORT_SCRIPT_PATH = Path(__file__).resolve()
REPOSITORY_ROOT = next(
    (parent for parent in IMPORT_SCRIPT_PATH.parents if (parent / ".git").exists()),
    IMPORT_SCRIPT_PATH.parents[1],
)
COMPOSE_FILE = REPOSITORY_ROOT / "tools" / "geo" / "compose.yaml"
EXPECTED_MANIFEST_KEYS = {
    "regionId",
    "sourceUrl",
    "sha256",
    "sizeBytes",
    "dataAsOf",
    "replicationUrl",
    "replicationSequence",
    "license",
    "manifestVersion",
}
REGION_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
STAGE_PATTERN = re.compile(r"^woc_geo_stage_[0-9a-f]{12}$")
DSN_TARGETS = {
    "WOC_GEO_DEV_DSN_FILE": ("woc_geo_dev", "woc_geo_owner"),
    "WOC_GEO_TEST_OWNER_DSN_FILE": ("woc_geo_test", "woc_geo_owner"),
}
PIPELINE_VERSION = "flex-v1"
OSM2PGSQL_CACHE_MIB = 768
OSM2PGSQL_PROCESSES = 2
MEMORY_SAMPLE_SECONDS = 5


class ImportErrorDetail(RuntimeError):
    """A source, manifest, or controlled Compose operation is invalid."""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ImportErrorDetail(f"JSON-Datei ist nicht lesbar oder ungültig: {path}") from error
    if not isinstance(value, dict):
        raise ImportErrorDetail("Das Manifest muss ein JSON-Objekt sein.")
    return value


def _parse_timestamp(value: object, label: str) -> datetime:
    if not isinstance(value, str):
        raise ImportErrorDetail(f"{label} muss ein ISO-8601-Zeitstempel sein.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ImportErrorDetail(f"{label} ist kein gültiger ISO-8601-Zeitstempel.") from error
    if parsed.tzinfo is None:
        raise ImportErrorDetail(f"{label} muss eine Zeitzone enthalten.")
    return parsed.astimezone(timezone.utc)


def _validate_https_url(value: object, label: str) -> None:
    if not isinstance(value, str):
        raise ImportErrorDetail(f"{label} muss eine HTTPS-URL sein.")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ImportErrorDetail(f"{label} muss eine HTTPS-URL ohne Zugangsdaten sein.")


def validate_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    if set(manifest) != EXPECTED_MANIFEST_KEYS:
        missing = sorted(EXPECTED_MANIFEST_KEYS - set(manifest))
        unknown = sorted(set(manifest) - EXPECTED_MANIFEST_KEYS)
        raise ImportErrorDetail(f"Manifest v1 hat unpassende Felder (fehlend={missing}, unbekannt={unknown}).")

    region_id = manifest["regionId"]
    if not isinstance(region_id, str) or not REGION_PATTERN.fullmatch(region_id):
        raise ImportErrorDetail("regionId muss ein ASCII-Slug sein.")
    _validate_https_url(manifest["sourceUrl"], "sourceUrl")
    _validate_https_url(manifest["replicationUrl"], "replicationUrl")

    if not isinstance(manifest["sha256"], str) or not SHA256_PATTERN.fullmatch(manifest["sha256"]):
        raise ImportErrorDetail("sha256 muss aus 64 kleingeschriebenen Hexzeichen bestehen.")
    if type(manifest["sizeBytes"]) is not int or manifest["sizeBytes"] <= 0:
        raise ImportErrorDetail("sizeBytes muss eine positive Ganzzahl sein.")
    _parse_timestamp(manifest["dataAsOf"], "dataAsOf")
    if type(manifest["replicationSequence"]) is not int or manifest["replicationSequence"] <= 0:
        raise ImportErrorDetail("replicationSequence muss eine positive Ganzzahl sein.")
    if manifest["license"] != "ODbL-1.0":
        raise ImportErrorDetail("Für OSM-Snapshots muss license ODbL-1.0 sein.")
    if type(manifest["manifestVersion"]) is not int or manifest["manifestVersion"] != 1:
        raise ImportErrorDetail("Nur manifestVersion 1 wird unterstützt.")
    return manifest


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_pbf(pbf_path: Path, manifest_path: Path) -> dict[str, Any]:
    if not pbf_path.is_file():
        raise ImportErrorDetail(f"PBF-Datei wurde nicht gefunden: {pbf_path}")
    manifest = validate_manifest(_read_json(manifest_path))
    try:
        if importlib.metadata.version("osmium") != "4.3.0":
            raise ImportErrorDetail("Der Import benötigt exakt osmium==4.3.0 für den PBF-Header.")
        import osmium
    except ImportError as error:
        raise ImportErrorDetail("osmium==4.3.0 kann nicht importiert werden; installiere requirements-host.txt.") from error

    actual_size = pbf_path.stat().st_size
    actual_sha = file_sha256(pbf_path)
    if actual_size != manifest["sizeBytes"]:
        raise ImportErrorDetail(f"PBF-Größe passt nicht zum Manifest ({actual_size} statt {manifest['sizeBytes']} Byte).")
    if actual_sha != manifest["sha256"]:
        raise ImportErrorDetail("PBF-SHA-256 passt nicht zum Manifest.")

    reader = None
    try:
        reader = osmium.io.Reader(str(pbf_path))
        header = reader.header()
        replication_timestamp = header.get("osmosis_replication_timestamp")
        replication_sequence = header.get("osmosis_replication_sequence_number")
        replication_url = header.get("osmosis_replication_base_url")
    except Exception as error:
        raise ImportErrorDetail("PBF-Header konnte nicht gelesen werden.") from error
    finally:
        if reader is not None:
            reader.close()

    if not replication_timestamp or not replication_sequence or not replication_url:
        raise ImportErrorDetail("PBF-Header enthält nicht alle drei Replikationswerte.")
    if _parse_timestamp(replication_timestamp, "PBF-Replikationszeit") != _parse_timestamp(
        manifest["dataAsOf"], "dataAsOf"
    ):
        raise ImportErrorDetail("dataAsOf stimmt nicht mit dem PBF-Header überein.")
    try:
        parsed_sequence = int(replication_sequence)
    except (TypeError, ValueError) as error:
        raise ImportErrorDetail("PBF-Replikationssequenz ist keine Ganzzahl.") from error
    if parsed_sequence != manifest["replicationSequence"]:
        raise ImportErrorDetail("replicationSequence stimmt nicht mit dem PBF-Header überein.")
    if replication_url != manifest["replicationUrl"]:
        raise ImportErrorDetail("replicationUrl stimmt nicht mit dem PBF-Header überein.")

    batch_id = hashlib.sha256(
        f"{manifest['regionId']}\n{PIPELINE_VERSION}\n{manifest['sha256']}".encode("utf-8")
    ).hexdigest()
    return {
        "batch_id": batch_id,
        "region_id": manifest["regionId"],
        "source": "osm",
        "pipeline_version": PIPELINE_VERSION,
        "sha256": manifest["sha256"],
        "source_url": manifest["sourceUrl"],
        "size_bytes": manifest["sizeBytes"],
        "data_as_of": _parse_timestamp(manifest["dataAsOf"], "dataAsOf").isoformat().replace("+00:00", "Z"),
        "replication_sequence": manifest["replicationSequence"],
        "replication_url": manifest["replicationUrl"],
        "license": manifest["license"],
    }


def validate_target_dsn(environment_name: str) -> tuple[str, str]:
    expected = DSN_TARGETS.get(environment_name)
    if expected is None:
        raise ImportErrorDetail("--dsn erlaubt nur WOC_GEO_DEV_DSN_FILE oder WOC_GEO_TEST_OWNER_DSN_FILE.")
    path_value = os.environ.get(environment_name)
    if not path_value:
        raise ImportErrorDetail(f"Der lokale Dateipfad aus {environment_name} fehlt.")
    try:
        dsn = Path(path_value).read_text(encoding="utf-8").strip()
        parameters = conninfo_to_dict(dsn)
    except (OSError, psycopg.Error) as error:
        raise ImportErrorDetail(f"Die DSN-Datei aus {environment_name} ist nicht lesbar.") from error
    if (
        parameters.get("dbname") != expected[0]
        or parameters.get("user") != expected[1]
        or parameters.get("host") != "db"
        or parameters.get("port", "5432") != "5432"
    ):
        raise ImportErrorDetail(f"Die DSN-Datei aus {environment_name} passt nicht zum festen WOC-Ziel.")
    return expected


def compose_prefix() -> list[str]:
    return [
        "docker", "--context", "desktop-linux", "compose",
        "--project-name", "woc-geo", "--file", str(COMPOSE_FILE), "--profile", "import",
    ]


def _run_compose(arguments: list[str], *, capture_json: bool = False, env: dict[str, str] | None = None) -> Any:
    command = compose_prefix() + arguments
    try:
        result = subprocess.run(
            command,
            cwd=REPOSITORY_ROOT,
            env=env,
            check=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=capture_json,
        )
    except OSError as error:
        raise ImportErrorDetail("Docker Compose konnte nicht gestartet werden.") from error
    if result.returncode != 0:
        if capture_json:
            if result.stdout:
                print(result.stdout, end="", file=sys.stderr)
            if result.stderr:
                print(result.stderr, end="", file=sys.stderr)
        raise ImportErrorDetail(f"Docker-Compose-Befehl schlug fehl (Exit {result.returncode}).")
    if not capture_json:
        return None
    for line in reversed(result.stdout.splitlines()):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    raise ImportErrorDetail("Die WOC-Importphase gab kein JSON-Ergebnis zurück.")


def _geo_import(arguments: list[str], *, capture_json: bool = False, env: dict[str, str] | None = None) -> Any:
    return _run_compose(
        ["run", "--rm", "geo-import", *arguments],
        capture_json=capture_json,
        env=env,
    )


def _unit_bytes(value: str) -> int | None:
    match = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?i?B)", value, re.IGNORECASE)
    if not match:
        return None
    amount = float(match.group(1))
    unit = match.group(2).lower()
    powers = {"b": 0, "kb": 1, "kib": 1, "mb": 2, "mib": 2, "gb": 3, "gib": 3, "tb": 4, "tib": 4}
    power = powers.get(unit)
    if power is None:
        return None
    return int(amount * (1024 ** power))


def _container_ids(service: str) -> list[str]:
    command = [
        "docker", "--context", "desktop-linux", "ps", "--quiet",
        "--filter", "label=com.docker.compose.project=woc-geo",
        "--filter", f"label=com.docker.compose.service={service}",
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _sample_service_memory(service: str) -> int:
    ids = _container_ids(service)
    if not ids:
        return 0
    result = subprocess.run(
        [
            "docker", "--context", "desktop-linux", "stats", "--no-stream",
            "--format", "{{.MemUsage}}", *ids,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return 0
    return sum(_unit_bytes(line.split("/", 1)[0]) or 0 for line in result.stdout.splitlines())


def _stream_process(command: list[str], env: dict[str, str]) -> tuple[int, int, int]:
    try:
        process = subprocess.Popen(
            command,
            cwd=REPOSITORY_ROOT,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as error:
        raise ImportErrorDetail("Der osm2pgsql-Compose-Lauf konnte nicht gestartet werden.") from error

    output_queue: queue.Queue[str | None] = queue.Queue()

    def read_output() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            output_queue.put(line)
        output_queue.put(None)

    output_thread = threading.Thread(target=read_output, daemon=True)
    output_thread.start()
    started = time.monotonic()
    next_sample = started
    peak_import_bytes = 0
    peak_database_bytes = 0
    reader_done = False
    while process.poll() is None or not reader_done:
        now = time.monotonic()
        if now >= next_sample:
            peak_import_bytes = max(peak_import_bytes, _sample_service_memory("osm2pgsql"))
            peak_database_bytes = max(peak_database_bytes, _sample_service_memory("db"))
            next_sample = now + MEMORY_SAMPLE_SECONDS
        try:
            line = output_queue.get(timeout=0.2)
            if line is None:
                reader_done = True
            else:
                print(line, end="", flush=True)
        except queue.Empty:
            pass
    output_thread.join()
    if process.stdout is not None:
        process.stdout.close()
    duration = time.monotonic() - started
    return_code = process.wait()
    if return_code != 0:
        raise ImportErrorDetail(f"osm2pgsql brach mit Exit {return_code} ab.")
    return int(duration * 1000), peak_import_bytes, peak_database_bytes


def run_import(pbf_path: Path, manifest_path: Path, dsn_name: str) -> dict[str, Any]:
    pipeline_started = time.monotonic()
    target_database, _ = validate_target_dsn(dsn_name)
    metadata = verify_pbf(pbf_path, manifest_path)
    metadata_json = json.dumps(metadata, ensure_ascii=True, sort_keys=True, separators=(",", ":"))

    _run_compose(["config", "--quiet"])
    _run_compose(["up", "-d", "--wait", "db"])
    _run_compose(["build", "geo-import"])

    existing = _geo_import(
        ["existing", "--dsn", dsn_name, "--metadata-json", metadata_json], capture_json=True
    )
    if existing.get("exists"):
        return {
            "status": "already-imported",
            "targetDatabase": target_database,
            "batchId": metadata["batch_id"],
            "counts": existing["counts"],
            "diagnostics": existing["diagnostics"],
            "stagingDatabase": None,
            "stagingDatabaseRemoved": True,
        }

    stage_database = f"woc_geo_stage_{uuid.uuid4().hex[:12]}"
    stage_created = False
    try:
        _geo_import(["prepare", "--dsn", dsn_name, "--stage-db", stage_database])
        stage_created = True

        pbf_mount = f"{pbf_path.resolve()}:/input/region.osm.pbf:ro"
        osm2pgsql_command = compose_prefix() + [
            "run", "--rm", "--no-deps", "--volume", pbf_mount,
            "osm2pgsql",
            "--create", "--slim", "--middle-schema=geo_middle", "--prefix=woc",
            "--schema=geo_flex", "--output=flex", f"--cache={OSM2PGSQL_CACHE_MIB}",
            f"--number-processes={OSM2PGSQL_PROCESSES}", "--style=/app/import/flex.lua",
            f"--database={stage_database}", "--host=db", "--username=woc_geo_owner",
            "/input/region.osm.pbf",
        ]
        child_environment = os.environ.copy()
        child_environment["WOC_GEO_STAGE_DATABASE"] = stage_database
        duration_ms, peak_import_bytes, peak_database_bytes = _stream_process(
            osm2pgsql_command, child_environment
        )
        performance = {
            "osm2pgsqlDurationMs": duration_ms,
            "peakOsm2pgsqlContainerBytes": peak_import_bytes,
            "peakPostgresContainerBytes": peak_database_bytes,
            "dockerStatsSampleIntervalSeconds": MEMORY_SAMPLE_SECONDS,
        }
        promoted = _geo_import(
            [
                "promote", "--dsn", dsn_name, "--stage-db", stage_database,
                "--metadata-json", metadata_json,
                "--performance-json", json.dumps(performance, sort_keys=True, separators=(",", ":")),
            ],
            capture_json=True,
        )
        elapsed_ms = int((time.monotonic() - pipeline_started) * 1000)
        cleanup_warning = None
        try:
            _geo_import(["cleanup", "--stage-db", stage_database])
            stage_created = False
        except ImportErrorDetail as error:
            cleanup_warning = str(error)
        return {
            "status": "imported" if promoted.get("inserted") else "already-imported",
            "targetDatabase": target_database,
            "batchId": metadata["batch_id"],
            "counts": promoted["counts"],
            "diagnostics": promoted["diagnostics"],
            "stagingDatabase": stage_database if stage_created else None,
            "stagingDatabaseRemoved": not stage_created,
            "stagingCleanupWarning": cleanup_warning,
            "pipelineDurationMs": elapsed_ms,
        }
    except Exception as error:
        if stage_created:
            raise ImportErrorDetail(f"{error} Staging-Datenbank zur Diagnose erhalten: {stage_database}.") from error
        raise


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pbf", type=Path, required=True, help="Lokal bereitgestellter und verifizierter PBF-Snapshot")
    parser.add_argument("--manifest", type=Path, required=True, help="Manifest v1 zum PBF-Snapshot")
    parser.add_argument("--dsn", required=True, help="Name einer expliziten *_DSN_FILE-Umgebungsvariable")
    return parser


def main(arguments: Sequence[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    try:
        result = run_import(options.pbf, options.manifest, options.dsn)
    except (ImportErrorDetail, OSError, ValueError, KeyError) as error:
        print(f"GEO-003-Import fehlgeschlagen: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
