# GEO-005 — Begrenzte GeoJSON-Kachelabfrage

**Status** geplant. **Abhängigkeit** [GEO-004](GEO-004-geo-release.md). [Read-only-Vertrag](../docs/architecture/global-world.md#read-only-vertrag-v1)

## Ziel und Umfang

Pro Release eine deterministische, begrenzte XYZ-Abfrage bereitstellen. In-Scope sind SQL, parametrisiertes DB-Repository, Integrationstests und Abfragepläne. Out-of-Scope sind HTTP, Browser, Diffs, MVT und Rendering.

## Dateien und Implementierung

- `tools/geo/read/repository.py`, `read/tile.sql`, `tests/test_tile_query.py`, `README.md`. Methoden `get_active_release(connection)` und `get_tile(connection, release_id, z, x, y, layers)`. Gibt aktive Metadaten oder `None` zurück. `get_tile` liefert UTF-8-GeoJSON-Bytes oder typisierte Fehler `ReleaseNotFound`, `TileTooDense`, `InvalidTile`. Reader-Rolle aus GEO-001.
- Verwende `SET LOCAL statement_timeout = '3s'` in einer read-only Transaktion. Validate ID/Tile/Layer anhand des Vertrags. Parametrisiere alle Werte. Abfrage beginnt bei Request-Release und verwendeten Layern. GiST-Vorauswahl `geom && ST_Transform(ST_TileEnvelope(z,x,y),4326)` mit `LIMIT 5001` in materialisierter CTE, Prüfung vor exakter Operation. Bei 5001 Kandidaten keine Teilantwort.
- Exakter Schnitt in 4326. Entferne leere Ergebnisse und extrahiere Komponenten der Ursprungsdimension mit `ST_CollectionExtract`, dabei für Polygonflächen RFC-7946-Windung per `ST_ForcePolygonCCW`. Serialisiere mit 15 Nachkommastellen über `ST_AsGeoJSON(geom,15,0)`. Sortiere nach ID in C-Kollation. Pro ID ein Feature, Multi-Geometrien in einer Zeile. Ausgabe enthält nur die vereinbarten Properties. Baue die kompakten UTF-8-Bytes in Python aus Einzelzeilen auf und stoppe vor Überschreiten von 2 MiB. Leere, gültige Kachel ist eine leere FeatureCollection.

## Tests und Abnahme

- Breakwater-Release und künstliche Randgeometrien mit Punkt, Linie, Multipolygon und Loch prüfen. ID über benachbarte Kacheln gleich, Geometrie innerhalb der jeweiligen Grenzen, Berührung ohne Ursprungsdimension ausgeschlossen. Unbekannte ID, leere Kachel und ungültige Eingabe getrennt nachweisen.
- Genau 5.000 bzw. 5.001 Kandidaten und Ausgabe bis knapp unter/bis über 2 MiB testen. Deterministische Bytes bei wiederholter Abfrage, keine Roh-Tags oder Routing-Payload im Ergebnis.
- `EXPLAIN (ANALYZE, BUFFERS)` für mindestens eine selektive reale Rheinland-Pfalz-Kachel mit Stand und Geometrieanzahl protokollieren. GiST-Indizierung bei selektiver Abfrage nachweisen. Kein zeitabhängiger CI-Performance-Grenzwert.
