# GEO-006 — Lokaler World Service v1

**Status** geplant. **Abhängigkeit** [GEO-005](GEO-005-tile-read-model.md). [HTTP-Vertrag](../docs/architecture/global-world.md#read-only-vertrag-v1)

## Ziel und Umfang

Den Geo-Lesevertrag über HTTP bereitstellen und mit der separaten Fixture abnehmen. In-Scope sind Loopback-Dienst, Reader-Verbindung, Fehlermapping und HTTP-Tests. Out-of-Scope sind Serverhosting, öffentlicher Zugriff, Upload, Tiles im Spielrenderer und Simulationsprotokoll.

## Dateien und Umsetzung

- `tools/geo/service/app.py`, `service/__main__.py`, `tests/test_service.py`, `requirements.txt`, `compose.yaml`, `README.md`. FastAPI 0.115.12, uvicorn 0.34.2, httpx 0.28.1 gemäß Studio-Versionen in separater Umgebung. Read-Repository aus GEO-005 injizieren. Start lokal über Compose-Profil `service` mit Portbindung `127.0.0.1:8780`. Der Dienst nutzt zusätzlich zum internen DB-Netz ein eigenes Netz für die lokale Portweiterleitung. Python-Basisimage aus exakt aufgelöstem Python-3.11-Patch-Tag per Digest pinnen und in README protokollieren.
- Implementiere ausschließlich `GET /v1/world` und `GET /v1/world/{releaseId}/tiles/{z}/{x}/{y}`. Pfad-/Querywerte manuell an den Vertragsvalidator übergeben, damit FastAPI-Validierungsfehler nicht vom vereinbarten Status/Format abweichen. Kein Fallback auf den jeweils aktiven Release bei einer expliziten ID. Mappe Repo-Fehler und keinen aktiven Release exakt wie im Architekturvertrag. Fehler- und Discovery-Antworten verwenden `Cache-Control: no-store`, erfolgreiche Kacheln sind unveränderlich cachebar.
- Pro Request eine DB-Leseverbindung mit `connect_timeout=3` und Timeout aus GEO-005. Schließe Verbindung bei Erfolg und Fehler. Keine DSNs, Tracebacks oder SQL-Texte in HTTP-Antworten. Reader-Secret aus lokaler Secret-Datei. Kein CORS-Wildcard und kein Zugriff auf die Writer-Verbindung.

## Tests und Abnahme

- HTTP-Tests mit `TestClient` und separat mit PostgreSQL-Fixture. Prüfe Status, Content-Type, Cache, Response-Shape und Fehlercodes inklusive ungültiger Tilewerte, leerer/unbekannter Kachel, DB-Timeout, deaktiviertem Release und Dichtelimit. Korrekte Attribution für OSM-Release und leeres Array für Breakwater.
- Durchgängiger Lauf mit Breakwater in `woc_geo_test`, eine versionierte Antwort auch nach Umschalten des aktiven Zeigers und Read-only-DB-Rechte nachweisen. Standard-Spielstart braucht weiterhin keinen Dienst.
- Messen und dokumentieren von unkomprimierten Bytes und HTTP-p50/p95 für reale Kacheln mit mindestens 10 Wiederholungen nach Warmup sowie einen protokollierten Dichtelimit-Fall. Messwerte sind Ergebnis, kein zeitabhängiger CI-Grenzwert.
