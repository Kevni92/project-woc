# GEO-001 — Isolierte Datenbanken und gemeinsames Schema

**Status** erledigt am 30.11.2026. **Abhängigkeit** [GEO-000](GEO-000-infrastructure-spike.md). [Vertrag](../docs/architecture/global-world.md)

## Ziel und Umfang

Zwei projektlokale PostGIS-Datenbanken, ein identischer Migrationspfad und ein getrenntes Schreib-/Leserechtemodell. In-Scope sind Compose, Initialisierung, Migration und DB-Tests. Out-of-Scope sind Geo-Daten, HTTP, Spiel und Studio.

## Dateien und Umsetzung

- Lege `tools/geo/compose.yaml`, `README.md`, `requirements.txt`, `db/migrate.py`, `db/migrations/001_initial.sql` und `tests/test_db.py` an. Python 3.11, `psycopg[binary]==3.2.12`, Tests mit `unittest`.
- Compose-Projekt `woc-geo`, eigenes Volume `pgdata`, PostGIS-Image `postgis/postgis@sha256:1ac10b2551ba84ae05db8e7da477afcd0a3fede99bcb7705da2ee157390cb095`, Datenpfad `/var/lib/postgresql/data`. Kein veröffentlichter DB-Port. CLI/Test-Runner auf demselben privaten Netzwerk. Passwörter nur über lokale Secret-Dateien, getrennte DSNs für `woc_geo_dev` und `woc_geo_test`, keine automatische DB-Auswahl per Fallback. Tests müssen Datenbankname und Test-DSN vor jeder mutierenden Operation prüfen.
- Ein dedizierter DB-Owner migriert beide DBs. Rolle `woc_geo_writer` erhält SELECT/INSERT auf Batch- und Quelltabellen sowie SELECT/INSERT und für `active_release` zusätzlich UPDATE auf Releases. Rolle `woc_geo_reader` erhält nur SELECT auf den drei Release-Tabellen `release`, `active_release`, `release_feature`. Widerrufe PUBLIC-Rechte für die drei Fachschemas und das Anlegen von Objekten durch PUBLIC. Migrations-CLI führt sortierte SQL-Dateien je in einer Transaktion unter einem Advisory-Lock aus und registriert Dateiname und SHA-256 in `geo.schema_migration(name text PRIMARY KEY, sha256 text NOT NULL)`. Abweichender Hash oder Rollback bricht den Lauf ab.
- Installiere PostGIS und lege `geo`, `world_content`, `gameplay` an. Letztere bleiben in dieser Migration leer. Alle folgenden Felder sind Pflicht, sofern nicht als optional markiert. IDs/Hashes als `text` mit Check auf 64 lowercase Hexzeichen. Region als ASCII-Slug `^[a-z0-9]+(-[a-z0-9]+)*$`. Quellschlüssel dürfen nur `[A-Za-z0-9._-]+` enthalten, OSM-Schlüssel sind positive Dezimalzahlen ohne führende Nullen. JSONB-Tags sind Objekte, Layer die acht Werte aus dem Architekturvertrag. Verwende FK ohne kaskadierende Löschungen.

| Tabelle in `geo` | Spalten und Schlüssel |
|---|---|
| `import_batch` | `batch_id` PK, `region_id`, `source` (osm/breakwater), `pipeline_version`, `sha256`, `source_url`, `size_bytes bigint` > 0, `data_as_of timestamptz` (optional), `replication_sequence bigint` (optional), `replication_url` (optional), `license`, `diagnostics jsonb` (Objekt), Zeit und Feed-Felder für OSM erforderlich |
| `source_feature` | `batch_id` FK, `source_type` (N/W/R/F), `source_key`, `layer`, `tags jsonb`, `geom geometry(Geometry,4326)`, PK (batch_id,source_type,source_key,layer) |
| `source_node` | `batch_id` FK, `node_key`, `tags jsonb`, `geom geometry(Point,4326)`, PK (batch_id,node_key) |
| `source_way` | `batch_id` FK, `way_key`, `node_refs text[]` mit ≥ 2 Elementen, `tags jsonb`, `geom geometry(LineString,4326)`, PK (batch_id,way_key) |
| `source_relation` | `batch_id` FK, `relation_key`, `members jsonb` (Array), `tags jsonb`, PK (batch_id,relation_key) |
| `release` | `release_id` PK, `data_as_of timestamptz` (optional), `attribution jsonb` (Array) |
| `release_region` | `release_id` FK, `region_id`, `batch_id` FK, PK (release_id,region_id) |
| `release_feature` | `release_id` FK, `id text COLLATE "C"`, `layer`, `tags jsonb`, `geom geometry(Geometry,4326)`, PK (release_id,id), B-Tree (release_id,layer,id), GiST (geom) |
| `active_release` | `slot boolean PRIMARY KEY DEFAULT true CHECK (slot)`, `release_id` FK |

`source_feature` erhält GiST auf `geom`. Geometriespalten akzeptieren nur 2D, nichtleere gültige Geometrien, bei Feature-Tabellen nur Point/MultiPoint, LineString/MultiLineString und Polygon/MultiPolygon. Syntaktische Prüfungen auf Quellformat, die Batch-Daten benötigen, sind beim Import durchzuführen.

## Tests und Abnahme

- Frischer Compose-Start, beide DBs migrieren, nochmals migrieren und gleicher Katalog der Fachtabellen anhand eines sortierten Schema-Dumps ohne Owner/ACL. PostGIS und alle Indizes im Katalog nachweisbar.
- Negativtests für fremden Test-DSN, ungültigen SRID, Duplikat, FK und Rollback einer fehlerhaften Migration. DB-Leser kann die Release-Tabelle abfragen, keine Quelltabellen, weder schreiben noch DDL ausführen.
- Markerzeile in eigener Testtransaktion, nach Compose-Neustart mit demselben Volume noch vorhanden. Keine mutierende Operation auf externe Ressourcen, kein veröffentlichter DB-Port.

## Abnahme

- [x] Frischer Start des Compose-Projekts `woc-geo`; `woc_geo_dev` und `woc_geo_test` mit demselben Migrationspfad initialisiert und beide Migrationen wiederholt ausgeführt.
- [x] Schema-only-Dumps mit `pg_dump --no-owner --no-privileges` verglichen. Nach Ausschluss der pro Dump zufälligen `\restrict`-/`\unrestrict`-Zeilen sind beide 389 Zeilen lang und haben denselben SHA-256: `ed3f40e14d099479cd89324201330f24e4a650a70e1446263d8206f024145748`.
- [x] PostGIS 3.6.4 und 13 Geo-Indizes in jeder Datenbank katalogisiert; GiST für `source_feature.geom` und `release_feature.geom`, B-Tree für `(release_id, layer, id)`.
- [x] `unittest`: 15/15 erfolgreich, einschließlich fremdem Test-DSN, SRID, Duplikat, FK, fehlerhaftem Migrations-Rollback, Hashabweichung, entfernter Migration und Leser-/Schreiberrechten.
- [x] Markerzeile im Testlauf committet, Compose-Datenbank mit demselben Volume neu gestartet und die 15 Tests mit `WOC_GEO_VERIFY_MARKER=1` erneut erfolgreich ausgeführt.
- [x] Compose-Konfiguration ohne veröffentlichten DB-Port; privates internes Netzwerk. Das bestehende GEO-000-Volume `woc-geo-000_pgdata` blieb separat und vorhanden.

## Ergebnis

- Implementiert: `tools/geo/compose.yaml`, lokaler Python-Tool-Container, Bootstrap der beiden Datenbanken und Rollen über lokale Secret-Dateien, checksummierte transaktionale Migration sowie gemeinsames PostGIS-Schema und `unittest`-Suite.
- Beide Datenbanken verwenden PostGIS `3.6.4`. Die wiederholte Migration meldete jeweils „keine Migration offen“. Die Migrationshistorie registriert Dateiname und SHA-256; geänderte oder entfernte Migrationen werden abgewiesen.
- Die Writer-/Reader-Rechte und PUBLIC-Widerrufe werden durch DB-Tests geprüft. `world_content` und `gameplay` bleiben leer.
- Das neue GEO-001-Volume heißt `woc-geo_pgdata`. Das GEO-000-Volume wurde weder eingebunden noch gestartet, geändert oder gelöscht; `docker volume inspect` zeigte es vor und nach der Umsetzung weiterhin unter `woc-geo-000_pgdata`.
- DB-Tests liefen ausschließlich über die Compose-internen Test-DSNs für `woc_geo_test`; Dev-DSN wird nur im Negativtest auf Abweisung geprüft. Geo-Datenimport, HTTP, Spiel und Studio blieben unberührt.
