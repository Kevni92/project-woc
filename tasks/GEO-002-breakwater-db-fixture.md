# GEO-002 — Deterministisches Breakwater in PostGIS

**Status** geplant. **Abhängigkeit** [GEO-001](GEO-001-postgis-foundation.md). [Vertrag](../docs/architecture/global-world.md)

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
