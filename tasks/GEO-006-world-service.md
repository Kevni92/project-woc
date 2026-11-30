# GEO-006 — Lokaler World Service v1

**Status** IMPLEMENTIERT und abgenommen am 30.11.2026. **Abhängigkeit** [GEO-005](GEO-005-tile-read-model.md). [HTTP-Vertrag](../docs/architecture/global-world.md#read-only-vertrag-v1)

## Ziel und Umfang

Den Geo-Lesevertrag über HTTP bereitstellen und mit der separaten Fixture abnehmen. In-Scope sind Loopback-Dienst, Reader-Verbindung, Fehlermapping und HTTP-Tests. Out-of-Scope sind Serverhosting, öffentlicher Zugriff, Upload, Tiles im Spielrenderer und Simulationsprotokoll.

## Dateien und Umsetzung

- `service/app.py` injiziert das bestehende `read.repository` aus GEO-005. `service/__main__.py` startet Uvicorn; `requirements.txt` pinnt FastAPI 0.115.12, Uvicorn 0.34.2 und httpx 0.28.1. Das gemeinsame Tool-Image verwendet `python:3.11.15-slim-bookworm@sha256:d29f48a31a8b408ed19272ca1e7b10ebae13b240a27e862d3d4217c528e2e0c3`; der aufgelöste linux/amd64-Manifest-Digest `sha256:77923445c077d8eb971b14b2b114a1d9cd4a87edb4c75654820ca4832ee8cb15` ist in `tools/geo/README.md` vermerkt.
- Es gibt nur `GET /v1/world` und `GET /v1/world/{releaseId}/tiles/{z}/{x}/{y}`. Pfad-/Querywerte laufen manuell durch die GEO-005-Validatoren. Eine explizite Release-ID fällt nie auf den aktiven Release zurück. Discovery und Fehler verwenden `Cache-Control: no-store`; erfolgreiche versionierte Kacheln sind mit `public, max-age=31536000, immutable` cachebar. GeoJSON-Antworten tragen `application/geo+json`. FastAPI-Dokumentationsrouten sind deaktiviert.
- Pro Request wird eine neue Verbindung aus der Secret-Datei `WOC_GEO_READER_DSN_FILE` mit `connect_timeout=3` geöffnet und wieder geschlossen. Die App verweigert DSNs, deren Rolle nicht `woc_geo_reader` ist. Compose gibt dem Service ausschließlich Dev-/Test-Reader-DSNs; Writer- und Owner-Secrets sind nicht am Service konfiguriert. `woc_geo_dev_reader_dsn` wurde lokal aus dem bestehenden Reader-Passwort ergänzt; keine vorhandene Secret-Datei wurde ersetzt.
- Compose-Profil `service` bindet `127.0.0.1:8780` und hängt den Service an das interne DB-Netz sowie ein eigenes Bridge-Netz. PostgreSQL hat weiterhin keinen veröffentlichten Host-Port. Die Datenbank- und Kachelverträge sowie XYZ-Grenzen blieben unverändert.

## Tests und Abnahme

- [x] `docker compose ... --profile tools --profile service build cli test world-service` und `config --quiet` für beide Profile erfolgreich.
- [x] Vollständige GEO-Suite in `woc_geo_test`: 57 Tests, `OK (skipped=6)`; die sechs übersprungenen Tests sind die separat opt-in-geschalteten GEO-003-Host-Importtests. Enthalten sind 13 World-Service-Tests mit `TestClient` und PostgreSQL.
- [x] Durchgängige HTTP-Aufrufe über Compose-Ports für Breakwater (`woc_geo_test`) und Rheinland-Pfalz (`woc_geo_dev`). Discovery/Attribution, GeoJSON-Shape, Content-Type, Cache-Header, unbekannter Release, gültig leere Kachel, ungültige Pfad-/Layerwerte, Verbindungs-Timeout, fehlender aktiver Release und 5.001-Kandidaten-Dichtelimit geprüft.
- [x] Der Breakwater-Release `85b989b2a8b8dab6f8c14081121abf3a46011b06b98e05adac5187424774d244` liefert 68 Features. Der Test schaltet den aktiven Zeiger temporär auf einen anderen Release, liest die explizit versionierte Breakwater-Kachel unverändert weiter und stellt anschließend den ursprünglichen Zeiger wieder her. Der Reader meldet sich als `woc_geo_reader`; INSERT/UPDATE/DELETE auf `geo.release_feature` sind nicht erlaubt.
- [x] Rheinland-Pfalz liefert `dataAsOf=2026-11-29T21:21:19Z`, OSM-Attribution samt Lizenzlink und die Mainz-z16-Kachel mit 332 Features. Ein realer Dichtelimit-Aufruf liefert exakt `422 TILE_TOO_DENSE` ohne Teildaten.
- [x] Die vorhandenen aktiven Releases nach dem vollständigen Testlauf sind Breakwater mit 68 Features in `woc_geo_test` und Rheinland-Pfalz in `woc_geo_dev` mit 5.858.267 Features. Der GEO-001-Markerrelease bleibt in `woc_geo_test`; beide Volumes und bestehende Secret-Dateien blieben erhalten. Temporäre Test-Releases wurden bereinigt.

### HTTP-Messungen

Messung am 30.11.2026 über die lokal veröffentlichten Compose-HTTP-Ports, mit `Accept-Encoding: identity`, drei Warmups und jeweils 20 Wiederholungen. Antwortgrößen sind die unkomprimierten HTTP-Bodybytes. p50/p95 verwenden den nächsten Rang der 20 sortierten Messwerte; Werte sind lokale Beobachtungen, keine CI-Grenzwerte.

| Release / Ort | z/x/y | Layer | HTTP / Features | Bytes | p50 ms | p95 ms |
|---|---:|---|---:|---:|---:|---:|
| Breakwater | 10/533/348 | alle 8 | 200 / 68 | 24.930 | 44,019 | 60,930 |
| Breakwater | 10/533/348 | poi | 200 / 6 | 1.122 | 42,813 | 53,144 |
| Breakwater | 10/533/348 | road | 200 / 13 | 5.659 | 49,867 | 65,712 |
| Rheinland-Pfalz, Mainz | 16/34269/22228 | alle 8 | 200 / 332 | 93.406 | 104,481 | 179,774 |
| Rheinland-Pfalz, Mainz | 10/535/347 | water | 200 / 1.720 | 634.232 | 393,181 | 421,827 |
| Rheinland-Pfalz, Mainz | 11/1070/694 | water | 200 / 346 | 166.990 | 204,080 | 229,186 |
| Rheinland-Pfalz, Mainz | 12/2141/1389 | water | 200 / 137 | 60.510 | 157,007 | 181,945 |

Der RLP-z16-Lauf enthielt einen einzelnen 1.364-ms-Ausreißer; der p95-Wert blieb bei 179,774 ms. Bei z10 ergaben die All-Layer-Abfrage sowie einzelne `poi`, `road`, `landuse`, `building`, `path`, `transport` und `address` jeweils `422 TILE_TOO_DENSE` (35-Byte-Fehlerbody). Die layerreduzierte Wasserabfrage blieb von z10 bis z12 unter dem Kandidaten- und Antwortlimit. z10 ist die untere Zoomgrenze des unveränderten v1-Vertrags. Die Werte zeigen, dass reine Layerreduktion je nach Datenverteilung nicht immer genügt; die Wasserreihe liefert Messpunkte für spätere Generalisierung/LOD-Entscheidungen, ohne hier einen neuen Vertrag festzulegen.
