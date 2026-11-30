# GEO-002 — Deterministisches Breakwater in PostGIS

**Status** erledigt am 30.11.2026. **Abhängigkeit** [GEO-001](GEO-001-postgis-foundation.md). [Vertrag](../docs/architecture/global-world.md)

## Ziel und Umfang

Die vorhandene Breakwater-Fixture unabhängig von Internet und OSM unter demselben Geo-Schema wie echte Regionen laden. In-Scope sind Fixture-Projektion und DB-Integrationstests. Out-of-Scope sind Paket-/Gameplay-Änderungen, Änderungen an Legacy-Tests und Release-Veröffentlichung.

## Dateien und Schnittstellen

`tools/geo/fixtures/seed_breakwater.py`, `tools/geo/tests/test_breakwater.py`, `tools/geo/README.md`. CLI `seed_breakwater.py --package <dir> --dsn <env-var-name>` mit `woc_geo_test` als einziger zulässiger DB. Lies `content/public/worlds/breakwater` schreibgeschützt. Prüfe die Größen und SHA-256 der benötigten World-/Visual-/Provenance-Dateien gegen das Manifest vor der Transaktion. Nutze Python 3.11 und die DB-API aus GEO-001.

## Implementierung

- Batch `region_id=breakwater`, `source=breakwater`, `pipeline_version=breakwater-v1`, `source_url=repo:content/public/worlds/breakwater`, `license=project-fixture`, `sha256` des Manifests und `size_bytes` seiner UTF-8-Datei. Feed/Zeit bleiben `NULL`. `batch_id` ist SHA-256 der UTF-8-Zeichenfolge `region_id + "\n" + pipeline_version + "\n" + sha256`.
- Projektion `ST_Transform` von EPSG:25832 zu 4326 mit absichtlich festem Testursprung E=400000, N=5500000. Punkt aus City-v2 `[x,z]` wird `[400000+x,5500000-z]`. Polygonringe schließen, Koordinaten und Tags parametrisiert schreiben. Fixture als fiktiv kennzeichnen.
- Gebäude nach `buildings[].id`/Footprint, Straßen nach `roads[].id`/Path, POIs nach `locations[].id`/Position und Transportpolygone aus `visual.decorations[]` mit `kind=pier`. `land[]` und `greens[]` als Landnutzung mit expliziten `land-1`, `green-1` usw. in gegenwärtiger Paketreihenfolge. Ein geändertes Eingabeformat erfordert eine neue Fixture-Version. `visual.coasts[]` als Wassergrenzlinien, keine künstlichen Adressen. Quelltyp F, POI-Tags enthalten `name`, übrige Tags mindestens `fixture=breakwater`.
- `navigation.nodes` mit bestehender ID in `source_node`. Je Kante `navigation.edges[]` ein `source_way` mit ID, originaler Richtung a→b, `mode` und `lengthMm` in Tags. Innere Pfadstützpunkte als eigene `source_node` mit `<edge-id>.vertex.<index-1-basiert>`. Reihenfolge der `node_refs` ist a, innere Stützen, b. Vor Import Kollisionen und falsche Endpunkte ablehnen. Keine Relationsdaten erfinden.
- Insert in einer Transaktion. Bei bereits vorhandenem Batch gleicher Identität erfolgreich ohne zusätzliche Zeilen. Ausgabe aus Batch-ID und deterministischen Counts pro Layer.

## Tests und Abnahme

- Zweimal seeden sowie ein Clean-DB-Seed. Vergleiche sortierte IDs, Attribute und `ST_AsEWKB(geom,'XDR')` per SHA-256. Prüfe Stichpunkte einschließlich x-Ost/z-Süd, Polygon und Pfadstützpunkt. Jeder Weg verweist auf auflösbare Knoten.
- Kaputtes Manifest, Hash oder nicht zugelassene DB ergeben einen Fehler ohne Teilimport. Fixture enthält sechs POIs, mindestens ein Gebäude, eine Straße, Landnutzung, Wassergrenze und Transportfläche. Geometrien gültig und SRID 4326.
- Bestehende Paketdateien und native/WASM-Vertragstests für Breakwater/Cove bleiben separat lauffähig.

## Abnahme

- [x] Vor dem ersten GEO-002-Seed waren die Importtabellen in `woc_geo_test` leer. Der GEO-001-Persistenzmarker in `geo.release` blieb erhalten. Clean-Seed erfolgreich; Wiederholungsläufe lieferten dasselbe Ergebnis ohne zusätzliche Zeilen.
- [x] Sortierte IDs, Attribute und XDR-EWKB ergeben denselben SHA-256 vor und nach der Wiederholung: `dcf24831ee5bdd07da5abe469b56f478a5f7d282a97c016569f7c2e088aa4719`.
- [x] Projektion, geschlossener Gebäude-Polygonring, innerer Pfadstützpunkt, ursprüngliche Wegreihenfolge und Auflösbarkeit sämtlicher `node_refs` geprüft.
- [x] Beschädigtes Manifest, falsche Dateigröße, World-Hashabweichung, nicht zugelassene DB, kollidierende IDs und falsche Pfadendpunkte abgewiesen; Snapshot blieb unverändert.
- [x] Sechs POIs sowie Gebäude, Straßen, Landnutzung, Wassergrenze und Transportflächen geprüft; alle Feature-, Knoten- und Weggeometrien sind gültig und SRID 4326.
- [x] Paketdateien gegen Manifestgrößen und SHA-256 nach dem Seed erneut geprüft. Beide GEO-000-/GEO-001-Volumes vorhanden; DB-Container und GEO-001-Volume blieben bestehen.
- [x] Native CTest, WASM-Build, Client-Typprüfung/Vitest/Vite-Build und Breakwater-/Cove-Browserverträge in WASM und WebSocket ausgeführt.

## Ergebnis

- Implementiert: `tools/geo/fixtures/seed_breakwater.py`, Integrationstests in `tools/geo/tests/test_breakwater.py`, schreibgeschützter Package-Mount in Compose und Seeder-Kopie im GEO-Tool-Image. `tools/geo/README.md` dokumentiert den Aufruf über `WOC_GEO_TEST_WRITER_DSN_FILE`.
- Batch-ID `8acbc2508d652d65397373f1b4e670dad48522b9dbefbf86d2553734e5d13efa`; Manifest-SHA-256 `bb9d82add99b6f1333022d28043be420ae703d6570fb6aa6033fa0d5717dc0dc`, Manifestgröße 1.635 Byte. Counts: `building=40`, `landuse=6`, `poi=6`, `road=13`, `transport=2`, `water=1`, `source_nodes=87`, `source_ways=78`; übrige Layer jeweils 0.
- `docker compose ... run --rm test`: 18/18 erfolgreich (3 GEO-002, 15 GEO-001). Zwei explizite CLI-Läufe lieferten dieselbe Batch-ID und Counts. PostGIS meldet Version 3.6.
- `cmake --build --preset native` erfolgreich; `ctest --preset native`: 1/1. `cmake --build --preset wasm` erfolgreich und aktuell. Client: Typprüfung ohne Fehler/Warnungen, Vitest 39/39, Vite-Build erfolgreich; Vite meldet den bereits großen MapView-Chunk über 500 kB.
- Playwright: 20 bestanden, 11 optionale OSM-Tests übersprungen, da `WOC_OSM_WORLDS` nicht gesetzt war. Enthalten sind die WASM-/WebSocket-Transkriptverträge für Breakwater und Cove. Ergebnisse lagen unter `build/geo-002-regression-playwright`; bestehende `client/test-results` blieben unberührt.
- `world.json`, `visual.json` und `provenance.json` blieben unverändert und stimmen weiterhin mit dem Manifest überein. Es wurden keine World Packages, Secret-Dateien, Datenbanken oder Docker-Volumes gelöscht oder neu erstellt. GEO-003 und Folgeaufgaben bleiben geplant.
