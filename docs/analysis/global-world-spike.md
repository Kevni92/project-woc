# GEO-000 — Rheinland-Pfalz in PostGIS

Datum 30.11.2026. Git-Basis `ece283b20692d051b5fc392b0ad79d3ec0df4416`. [Auftrag](../../tasks/GEO-000-infrastructure-spike.md) · [Zielarchitektur](../architecture/global-world.md)

## Lokale Infrastruktur

| Komponente | Beobachtung |
|---|---|
| Windows | Windows 11 Pro x64, Build 26200.9974 aus `wsl --version`, Build 26200 via CIM |
| CPU | Intel Core i7-8750H, 6 Kerne, 12 Threads, `HypervisorPresent=true`. Prozessor-CIM meldete VirtualizationFirmwareEnabled=false, WSL2 und die Docker-Engine liefen praktisch. |
| RAM | 17.050.177.536 B physisch (15,88 GiB), etwa 3,28 GiB sichtbar frei beim ersten Windows-CIM-Aufruf. Docker-VM 8.261.341.184 B (7,69 GiB), 12 vCPUs. |
| Platten | NTFS C: beim Start 54.134.157.312 B frei, D: 88.087.367.680 B frei. C: liegt auf einer Samsung-NVMe-SSD, D: auf einer HGST-HDD. Die Docker-WSL-VHDX liegt unter dem lokalen AppData-Verzeichnis auf C:. |
| Tools | WSL 2.7.10.0, Kernel 6.18.33.2. Docker Desktop 4.83.0.234302, Docker Engine/CLI 29.6.2, Compose 5.3.1. curl 8.22.0, Python 3.11.9, Node 26.0.0, CMake 4.4.1. |
| DB | PostgreSQL 17.11 (Debian), PostGIS 3.6.4, GEOS 3.14.1, PROJ 9.8.1, JIT aus. |
| Import | osm2pgsql 2.3.0 mit Flex und Slim-Middle, PyOsmium 4.3.0 für den Dateiheader. |

`docker version` scheiterte zuerst an der fehlenden Named Pipe `dockerDesktopLinuxEngine`. `docker desktop start --timeout 55` startete die vorhandene Installation erfolgreich. Administratorrechte, manuelle Freigabe und Neustart waren entbehrlich. Die gepinnten Images stellten PostgreSQL/PostGIS und osm2pgsql bereit. `psql` und `osm2pgsql` waren zuvor auf dem Windows-PATH nicht vorhanden. Der Docker-Kontext zeigte eine bestehende Penpot-Umgebung mit eigener PostgreSQL-15-Datenbank. Der Spike nutzte ein neues internes Netzwerk, keinen Host-Port, eigene Secrets und das persistente Volume `woc-geo-000_pgdata`. Die gestarteten WOC-Befehle adressierten nur das eigene Compose-Projekt. Die Penpot-DB meldete während des Imports um 09:34 Uhr Berliner Zeit einen geordneten Fast-Shutdown mit Exit 0 und ohne OOM-Kill.

- DB-Image `postgis/postgis:17-3.6` → `postgis/postgis@sha256:1ac10b2551ba84ae05db8e7da477afcd0a3fede99bcb7705da2ee157390cb095`.
- Import-Image `iboates/osm2pgsql:2.3.0` → `iboates/osm2pgsql@sha256:dc176e9c58cef8dc1ff70c9b3aeb2e680eadeb1f08c6d3ddb17263555221e7be`. [Docker-Installationshinweise von osm2pgsql](https://osm2pgsql.org/doc/install/docker.html)

## Quelle und Integrität

| Feld | Wert |
|---|---|
| Quelle | Geofabrik-Extrakt Rheinland-Pfalz von OpenStreetMap |
| Download | 30.11.2026, `latest` leitete auf `rheinland-pfalz-261129.osm.pbf` um |
| Datenstand | **2026-11-29T21:21:19Z**, direkt aus dem PBF-Header |
| Feed | Geofabrik Rheinland-Pfalz, Sequenz **4979**, Feed-State mit identischem Zeitstempel |
| Extrakt-BBox | 6.1088490° E, 48.9637650° N bis 8.5112279° E, 50.9440440° N |
| Größe | **277.174.648 B** (264,33 MiB) |
| Anbieter-MD5 | `24e8176ab6d8dfdd13df9a8350cc247c`, vor und nach Download identisch mit lokaler MD5 |
| Lokale SHA-256 | `3b044a6fd51d3f1a77d94ac1be5f33cee5664d26955e9203b33396d4beeaf83e` |
| PBF-Generator | osmium/1.16.0 |

Die MD5 ist ein Abgleich mit der per HTTPS gelieferten Anbieterprüfsumme. Die lokale SHA-256 fixiert das tatsächlich importierte Artefakt für Wiederholungen. Der HTTP-Header meldete 2026-11-30T00:45:38Z als letzte Dateiänderung. [Geofabrik Rheinland-Pfalz](https://download.geofabrik.de/europe/germany/rheinland-pfalz.html) · [Download](https://download.geofabrik.de/europe/germany/rheinland-pfalz-latest.osm.pbf) · [Anbieter-MD5](https://download.geofabrik.de/europe/germany/rheinland-pfalz-latest.osm.pbf.md5) · [Feed-State](https://download.geofabrik.de/europe/germany/rheinland-pfalz/updates/state.txt)

## Ausführung

Fremde Arbeitsdaten unter `.playwright-mcp/` wurden beim Fast-Forward vorgefunden. Die Spike-Dateien liegen unter `%LOCALAPPDATA%\ProjectWOC\GEO-000`. Sie umfassen `compose.yaml`, digestgebundene Image-Variablen, die Flex-Konfiguration und Wrapper, Geofabrik-Eingaben mit HTTP-Headern, QA/Benchmark-Skripte, Fixture-Generator und Rohlogs. Das Passwort liegt in einer eigenen lokalen Secret-Datei.

Die folgenden Infrastrukturprüfungen liefen aus der Repository-Wurzel.

```powershell
git status --short --branch
git fetch origin main
git merge --ff-only origin/main
git rev-parse HEAD origin/main
wsl.exe --status
wsl.exe --list --verbose
wsl.exe --version
docker version
docker compose version
docker desktop start --timeout 55
docker --context desktop-linux ps
docker --context desktop-linux pull postgis/postgis:17-3.6
docker --context desktop-linux pull iboates/osm2pgsql:2.3.0
docker --context desktop-linux image inspect postgis/postgis:17-3.6
docker --context desktop-linux image inspect iboates/osm2pgsql:2.3.0
```

Die folgenden Befehle liefen im lokalen Spike-Verzeichnis.

```powershell
$base = 'https://download.geofabrik.de/europe/germany/rheinland-pfalz'
curl.exe --fail --location --retry 3 --silent --show-error --dump-header md5-before.headers --output rlp.before.md5 "$base-latest.osm.pbf.md5"
curl.exe --fail --location --retry 3 --silent --show-error --dump-header rlp.headers --output rheinland-pfalz-latest.osm.pbf "$base-latest.osm.pbf"
curl.exe --fail --location --retry 3 --silent --show-error --dump-header md5-after.headers --output rlp.after.md5 "$base-latest.osm.pbf.md5"
Get-FileHash rheinland-pfalz-latest.osm.pbf -Algorithm MD5
Get-FileHash rheinland-pfalz-latest.osm.pbf -Algorithm SHA256
curl.exe -fsSL --max-time 20 "$base-updates/state.txt"
docker --context desktop-linux compose config --quiet
docker --context desktop-linux compose up -d --wait db
docker --context desktop-linux compose exec -T db psql -X -v ON_ERROR_STOP=1 -U woc -d woc_rlp -c 'SELECT version(), postgis_full_version();' -c 'CREATE SCHEMA IF NOT EXISTS geo_spike; CREATE SCHEMA IF NOT EXISTS geo_middle;'
docker --context desktop-linux compose run --rm --no-deps importer --create --slim --middle-schema=geo_middle --prefix=spike --output=flex --style=/spike/flex.lua --host=db --username=woc --database=woc_rlp --cache=768 --number-processes=2 /spike/rheinland-pfalz-latest.osm.pbf
```

`pbf_header.py` aus dem Spike-Verzeichnis wurde mit `build/osm-venv/Scripts/python.exe` aus dem Repository ausgeführt. Ein erster Header-Leseversuch scheiterte am Methodennamen `boxes()`, der korrigierte Aufruf verwendet `box()`. Der programmatische Abgleich der drei MD5-Werte erfolgte vor dem Import. Der erste Import brach wegen des unbekannten Flex-Spaltentyps `int8[]` ab. Wegknoten werden seither als JSONB-Array in Originalreihenfolge gespeichert. Der osm2pgsql-Middle hält separat native Knoten-/Weg-/Relationsreferenzen. [Flex-Dokumentation](https://osm2pgsql.org/doc/manual.html#the-flex-output)

## Auswahl und Datenqualität

Die Flex-Konfiguration verwendet ein gemeinsames `geo_spike.feature` mit `osm_type` N/W/R, `osm_id bigint`, `layer`, vollständigen `tags jsonb` und `geometry(Geometry,4326)`. Ein OSM-Objekt kann beispielsweise zugleich Gebäude, Adresse und POI sein. Das Schema enthält zusätzlich `routing_way` (geordnete Node-IDs, Tags, Liniengeometrie), `routing_relation` (geordnete typisierte Referenzen und Rollen mit Tags) sowie `routing_tagged_node` (Knotengeometrie und Tags, etwa Barriere oder Zugang). Ungemarkte Wegknoten standen im Slim-Middle zur Verfügung.

| Layer | Filter und Geometrie |
|---|---|
| Gebäude | `building` oder `building:part` ungleich `no`, geschlossene Wege und Flächenrelationen |
| Straßen und Wege | `highway`-Achsen ohne `area=yes`. Walk-/Rad-/Trailklassen separat: footway, path, cycleway, bridleway, pedestrian, steps, track, corridor. |
| POI | amenity, shop, tourism, leisure, historic, office, healthcare, craft oder emergency auf Punkten, Flächen oder Linien |
| Adressen | Vorhandenes `addr:*`, einschließlich Hausnummern und Interpolation auf Punkten, Flächen oder Linien |
| Landnutzung | landuse, Park, Naturschutz und ausgewählte natural-Flächentags wie Wald, Gebüsch, Gras, Feuchtgebiet, Heide und Sand |
| Gewässer | water, waterway, natural water/coastline oder landuse reservoir/basin auf Punkten, Linien oder Flächen |
| Verkehr | Bahn, Public Transport, Aeroway, Fähren, Piers, Parken, Busstopps, Barrieren, Highway-Flächen und Route-Relationen |

Mit den importierten Routing-Zutaten kann später ein Graph konstruiert werden. Zugangsbewertung, Auto-/Fußprofile, adressbezogene Relationstypen, Zusammenführung von Building Parts und Datenvollständigkeit für geschnittene Relationen waren außerhalb des Klassifikations- und Messschnitts. Es wurde keine Ocean-Geometrie aus Küstenlinien konstruiert. Die PBF-BBox und über Extraktgrenzen reichende OSM-Objekte beschreiben keine administrative Abgrenzung. [Geofabrik-Extraktregeln](https://download.geofabrik.de/technical.html)

### Import, Speicher und RAM

| Messung | Ergebnis |
|---|---:|
| osm2pgsql bis fertige DB-Indizes | **668 s** (11 min 8 s), Exit 0 |
| Compose-Wrapper inklusive Start und Ende des Importcontainers | 673,63 s (11 min 14 s) |
| Einlesen des PBF | 486 s, davon 240 s für Nodes, 200 s für Ways und 46 s für Relationen |
| Quellobjekte gelesen | 26.527.134 Nodes, 4.100.817 Ways, 48.829 Relationen |
| DB-Größe `pg_database_size(woc_rlp)` | 6.205.257.395 B (5,78 GiB), initial 16.225.971 B |
| Flex-Schema, Tabellen inkl. Indizes/TOAST | 3.036.782.592 B (2,83 GiB), davon 492.691.456 B Indizes |
| Slim-Middle, Tabellen inkl. Indizes/TOAST | 3.148.775.424 B (2,93 GiB), davon 890.019.840 B Indizes |
| PGDATA im Volume direkt nach Import | 7.322.036.879 B (6,82 GiB) scheinbare Dateigröße inkl. WAL und Clusterdateien laut `du -sb` (initial 112.145.968 B) |
| Importcontainer, cgroup `memory.peak` | 424.361.984 B (404,70 MiB), Limit 2 GiB |
| DB-Container, cgroup `memory.peak` | 3.229.405.184 B (3,01 GiB), bei Limit 3 GiB, `memory.current` direkt nach Import 2.904.399.872 B |

RAM-Werte enthalten auch den jeweiligen cgroup-Dateicache. Die Peaks wurden getrennt erfasst. Der DB-Container erreichte sein Limit (`memory.events max=91533`), beide Container meldeten `oom=0` und `oom_kill=0`. Shared Buffers und Maintenance Work Mem waren je 256 MiB, `max_parallel_maintenance_workers=1`. Das Ändern von `--cache`, Parallelität oder WAL-Tuning war außerhalb dieses einen realen Messlaufs. Andere Docker-Dienste waren zu Beginn aktiv. Der erste Browser-Testlauf überlappte den Beginn des Imports.

### Mengen, Geometrien und Routing

| Layer | Zeilen | Davon Geometrie NULL |
|---|---:|---:|
| Gebäude | 2.349.072 | 0 |
| Straßen | 411.901 | 0 |
| Wege | 516.963 | 0 |
| POIs | 432.052 | 5 |
| Adressen | 1.367.848 | 1 |
| Landnutzung | 427.635 | 4 |
| Gewässer | 81.777 | 0 |
| Verkehrsinfrastruktur | 271.103 | 74 |
| **Gesamt** | **5.858.351** | **84** |

`COUNT(DISTINCT (osm_type, osm_id))` ergab 4.510.999 Quellgegenstände. Der zusammengesetzte Feature-Schlüssel aus Typ, ID und Layer hatte keine doppelten Zeilen. Alle `tags` waren JSON-Objekte. Für die 5.858.267 vorhandenen Geometrien ergaben `ST_IsEmpty`, `ST_IsValidDetail` und `ST_SRID` null leere, ungültige oder SRID-falsche Geometrien. osm2pgsql kann ungültige oder nicht erzeugbare Geometrien als NULL ausgeben. Die 84 NULL-Zeilen belegen fehlende Geometrien im Output. Eine Ursachenklassifikation pro betroffener Relation wurde nicht durchgeführt. [Geometriegültigkeit in osm2pgsql](https://osm2pgsql.org/doc/manual.html#geometry-validity)

7.255 Gebäude hatten `height`, 131.120 hatten `building:levels`. Der Löwenanteil benötigt bei gewünschter Höhenvisualisierung also eine spätere Defaultregel. 1.348.884 Adresszeilen hatten `addr:housenumber`, 1.352.477 `addr:street`, 26 `addr:interpolation`. 112.600 POI-Zeilen hatten `name`. Dies misst Tag-Präsenz in der Projektion. Wertebereiche und geografische Vollständigkeit brauchen eigene Prüfungen.

Die Routing-Vorstufe enthielt 947.225 Ways mit mindestens zwei Node-IDs und genau so vielen Geometriestützpunkten wie Referenzen. Alle Linien waren vorhanden und gültig. Darunter hatten 75.881 `oneway`, 58.956 `access`, 24.066 `layer`, 21.210 `bridge` und 5.355 `tunnel`. Dazu kamen 225.416 markierte Routing-Nodes und 24.206 Relationen mit nichtleeren Mitgliedslisten. Bei 12.587 von 12.682 Restrictions konnten die geprüften Rollen `from`, `to` und `via` vollständig auf einen Routing-Way oder einen via-Node im Middle aufgelöst werden. Die Fehlermengen 52/48/22 je Rolle überlappen. Diese Referenzprüfung deckt noch keine Profilregeln, Durchgängigkeit oder korrekt interpretierte Restriction-Semantik ab.

Im Katalog standen 14 Indizes in `geo_spike` und `geo_middle`. Darunter sind drei räumliche GiST-Indizes auf `feature.geom`, `routing_way.geom` und `routing_tagged_node.geom`, ein B-Tree auf Feature-OSM-Typ/ID, Primärschlüssel für die Routingtabellen und GIN-Middle-Indizes für die Mitgliedersuche. Der vollständige Index- und Qualitätsscan lief über `qa.sql`.

## Abfragebenchmark in PostGIS

Mittelpunkte in WGS84 lon/lat sind Mainz 8.2711/49.9990 und Daun 6.8299/50.1972. Die Quadrate wurden in EPSG:25832 erzeugt, auf Kanten von maximal 50 m segmentiert und in 4326 transformiert. Die Messung deckt die Daten ab, die innerhalb des jeweiligen Fensters im Extrakt vorliegen. Das Mainzer 20-km-Fenster reicht über die Landesgrenze.

Je Kandidat liefen `geom && box` und `ST_Intersects(geom, box)`. **Count** zählt alle Treffer. **Encode** sortiert dieselbe Treffermenge nach `osm_type, osm_id, layer` und summiert für maximal 1.000 Treffer die UTF-8-Bytes von `ST_AsGeoJSON(geom,6)`. Die Auswahl bevorzugt Node-IDs und enthält je nach Fenster auch sehr lange Linien. Encode misst die Geometrien ohne Clipping, GeoJSON-Wrapper oder HTTP. `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)` lief je Fall elfmal, nach einer separaten Layerzählung. Die Tabelle zeigt SQL-Execution-Time der letzten zehn Läufe als Median und p95 (Nearest Rank). Planung und Netzaufwand sind davon getrennt. Dieser Ablauf misst Warm-Cache-Verhalten. Der letzte Lauf jedes Falls hatte null Shared Reads.

| Zentrum | Quadrat | Treffer | Count p50/p95 ms | Encode p50/p95 ms | Geometrie-Bytes im Encode | GiST-Plan |
|---|---:|---:|---:|---:|---:|---|
| Mainz | 0,5 × 0,5 km | 3.150 | 31,65 / 37,17 | 33,63 / 35,54 | 50.703 | Index Scan |
| Mainz | 1 × 1 km | 9.289 | 37,02 / 58,59 | 42,69 / 44,06 | 50.771 | Index Scan |
| Mainz | 5 × 5 km | 70.843 | 96,82 / 103,21 | 116,10 / 138,07 | 50.805 | Bitmap |
| Mainz | 10 × 10 km | 150.408 | 105,03 / 121,38 | 126,45 / 132,69 | 50.772 | Bitmap |
| Mainz | 20 × 20 km | 233.245 | 192,63 / 213,24 | 236,48 / 297,16 | 50.746 | Bitmap |
| Daun | 0,5 × 0,5 km | 906 | 17,89 / 20,75 | 35,35 / 37,73 | 2.154.664 | Index Scan |
| Daun | 1 × 1 km | 2.604 | 20,47 / 22,07 | 40,74 / 41,12 | 2.623.992 | Index Scan |
| Daun | 5 × 5 km | 8.564 | 26,70 / 27,61 | 32,84 / 36,45 | 50.755 | Index Scan |
| Daun | 10 × 10 km | 24.023 | 53,25 / 72,01 | 64,28 / 69,79 | 50.766 | Index Scan |
| Daun | 20 × 20 km | 76.000 | 116,92 / 125,73 | 134,28 / 163,51 | 50.759 | Bitmap |

Alle zehn Paare verwendeten `feature_geom_idx`, bei breiteren Fenstern teils mit parallelem Bitmap Heap Scan. Die einzelnen Planungsmediane reichten von 0,25 bis 0,82 ms. Im letzten Count-Lauf für Mainz 20 km wurden 13.514 Shared Buffers getroffen, für Daun 20 km 6.303. Bei Daun 500 m entfielen 2.009.305 der 2.154.664 Bytes auf 61 Verkehrsgeometrien. Eine gesonderte Abfrage mit `ST_Intersection(geom, box)` reduzierte die Summe für dieselben 906 Treffer auf **141.770 B**, darunter 21.663 B Verkehr. Die Kombination aus räumlichem Schnitt und Zeilen-/Bytelimit ist deshalb Teil von [GEO-005](../../tasks/GEO-005-tile-read-model.md). Komplette GeoJSON-Features, HTTP und Renderkosten wurden hier nicht gemessen.

## Separate Breakwater-Datenbank

`woc_breakwater_test` wurde im selben WOC-Cluster mit eigener DB und eigenem PostGIS aus `template0` angelegt. `pg_dump --schema-only --no-owner --no-privileges --schema=geo_spike --restrict-key=Geo000Breakwater` lieferte für die Anwendungs-Tabellen und ihre Indizes byteidentisches DDL (SHA-256 `95f12f819e10b9bd7f3043322fed773e43c7faf47e14cea37da2bc1bcc73e484`). `geo_middle` ist die OSM-interne Importstufe und Teil der Regional-DB.

Der Seed prüfte Manifest, Paketdateien und Modulfingerabdrücke. Er verwendete einen festen, künstlichen EPSG:25832-Ursprung (400.000 m Ost/5.500.000 m Nord) und die Achsenzuordnung x→Ost, z→Süd. Für diesen Prototyp füllt er numerische OSM-kompatible Spalten mit kollisionsgeprüften 63-Bit-Ableitungen aus den Paket-IDs. Die geplante Quell-ID hat stattdessen einen eigenen Namensraum. Die DB-Seed-Daten repräsentieren das Geografieschema. Gameplay-Module bleiben beim World Package.

Zwei frische Seeds nach `TRUNCATE` ausschließlich innerhalb der eigenen Test-DB ergaben denselben SHA-256 der sortierten IDs, Tags, Knotenreferenzen und XDR-EWKB `79ffece781520d7ad1ab5c74621e5afe4f7c465d06612bf210c3e42a331fca3e`. Beide lieferten 68 Features (40 Gebäude, 13 Straßen, 6 POIs, 6 Land-/Grünflächen, 2 Piers, 1 Küstenlinie), 78 Routing-Ways und 87 Routing-Nodes. Alle Geometrien waren gültig. Keine Wegreferenz blieb unaufgelöst. Nach `docker compose stop db` und `docker compose up -d --wait db` lieferte dasselbe Volume weiterhin 5.858.351 bzw. 68 Feature-Zeilen. Der WOC-DB-Container wurde am Ende gestoppt. Das persistente Volume und der PBF bleiben für Wiederholungen verfügbar.

### Befehle und Rohdaten

Nach erfolgreichem Import liefen die folgenden Befehle im Spike-Verzeichnis mit `$package` als absolutem Pfad zu `content/public/worlds/breakwater` im Repository:

```powershell
docker --context desktop-linux compose exec -T db sh -c 'cat /sys/fs/cgroup/memory.peak; cat /sys/fs/cgroup/memory.current; cat /sys/fs/cgroup/memory.events; du -sb /var/lib/postgresql/data'
Get-Content qa.sql -Raw | docker --context desktop-linux compose exec -T db psql -X -v ON_ERROR_STOP=1 -U woc -d woc_rlp -f -
python breakwater.py $package
python bench.py
python diagnostics.py
docker --context desktop-linux compose stop db
docker --context desktop-linux compose up -d --wait db
docker --context desktop-linux compose exec -T db psql -XAt -v ON_ERROR_STOP=1 -U woc -d woc_rlp -c 'SELECT count(*) FROM geo_spike.feature;'
docker --context desktop-linux compose exec -T db psql -XAt -v ON_ERROR_STOP=1 -U woc -d woc_breakwater_test -c 'SELECT count(*) FROM geo_spike.feature;'
docker --context desktop-linux compose stop db
```

`import.log`, `import-timing.txt`, `qa.log`, `bench.csv`, `bench-plans.json`, `diagnostics.log`, `breakwater.log` und `persistence.log` enthalten die lokalen Nachweise. Die Zusatzabfrage für Clipping wurde nach einem fehlenden CTE-Spaltenalias korrigiert und erfolgreich wiederholt.

## Regression des bisherigen Spiels

Aus der Repository-Wurzel liefen:

```powershell
cmake --build --preset native
ctest --preset native
cmake --build --preset wasm
npm.cmd --prefix client run typecheck
npm.cmd --prefix client test
npm.cmd --prefix client run build
npm.cmd --prefix client run test:e2e -- --workers=1
npm.cmd --prefix client run test:e2e -- --workers=1 --grep 'wasm matches the native CLI contract fixture'
$env:WOC_OSM_WORLDS = (Resolve-Path -LiteralPath 'build/osm-worlds-final').Path
npm.cmd --prefix client run test:e2e -- --workers=1
```

Beide vorhandenen CMake-Buildziele liefen erfolgreich. Nativ war keine Übersetzung nötig, das WASM-Ziel kopierte die bereits gebauten Artefakte. CTest 1/1 zweimal erfolgreich, Typecheck mit 0 Fehlern/0 Warnungen, Vitest 39/39, Vite-Produktionsbuild mit der Chunk-Größenwarnung für `MapView`. Der erste Playwright-Lauf während der Infrastruktureinrichtung hatte 19 Erfolge, 11 aufgrund fehlender Fixture-Variable übersprungene Fälle und einen 30-s-Timeout beim nativen CLI-Vergleich mit WASM. Der isolierte Wiederholungstest bei gestoppter WOC-DB bestand in 1,4 s Testzeit. Der vollständige Folgelauf mit den vorhandenen OSM-Paketen bestand alle 31 Playwright-Tests in 5,9 min. Das umfasst Breakwater, Cove, synthetische OSM-Fixtures und zwei Bremer Exporte über WASM und WebSocket. Das lokale Testprotokoll liegt in `e2e-semantic-regression.log`.

## Skalierung und Aktualisierung

- Regionaler Vollimport in parallelen Staging-Batches macht Herkunft und Wiederholungen unabhängig. Veröffentlichte Releases dürfen weiterhin lesbar bleiben. Bei gleich datierten Nachbarregionen nach OSM-Typ, ID und Layer deduplizieren. Shape- und Tag-Konflikte blockieren den Release und brauchen einen reproduzierbaren Quellvergleich.
- Geofabrik-Feed-Sequenzen sind regional. Bei Append pro Region einen getrennten persistenten Middle und die komplette Sequenzkette bewahren. Eine Extraktgrenzänderung kann Features aus einem Feed entfernen, die global fortbestehen. Neue Regionen und Vollaktualisierungen können mit dem Snapshot-Verfahren eingeführt werden. Ein appendbasierter Pfad muss erst identischen Output wie der Vollimport und sichere Wiederaufnahme nach Fehlern beweisen. [Geofabrik-Replikation](https://download.geofabrik.de/technical.html)
- OSM-Schlüssel regionen- und revisionsunabhängig halten. Ein Großobjekt kann auf mehreren Ausschnitten sichtbar sein, behält jedoch seine ID. Nach einem OSM-Split oder Merge kann die Quell-ID wechseln. Ein verlorener Quellbezug wird diagnostiziert. Spielbesitz und Figuren bleiben an eigenständigen WOC-IDs.
- Die Fallzahlen und SQL-Zeiten einer Region messen keinen Planet-Import. Gemeinsame Releases mit Saarland, ihre physischen Kosten und ihr Konfliktverhalten sind in GEO-008 vorgesehen. Routenaufbau und Ende-zu-Ende-Kachellatenz benötigen eigene Abnahme.

## ODbL und Provenance

Geofabrik stellt einen OSM-Auszug bereit. Der lokale Import für die Untersuchung bleibt intern. Für öffentliche Verwendung und Weitergabe die genaue Form des Ergebnisses dokumentieren. Öffentliche interaktive Karten zeigen `© OpenStreetMap contributors` mit Lizenzlink an der Karte. Datenbankweitergabe braucht die ODbL-Lizenzhinweise. Bei öffentlicher Verwendung einer abgeleiteten Datenbank oder eines Produced Work daraus ist die Ableitung nach ODbL § 4.4 unter Share-alike zu behandeln und gemäß § 4.6 als Datenbank oder vollständiger Änderungssatz samt Verfahren anzubieten. Eine Produced Work kann unabhängig lizenziert werden. Wiederholte kleine Auskünfte können zusammengenommen einen wesentlichen Auszug bilden. Eine frei nutzbare Kachel-API braucht daher eine Prüfung ihrer konkret übertragenen Daten und der Distributionsform. [OSM Copyright](https://www.openstreetmap.org/copyright) · [ODbL §§ 4.2–4.6](https://opendatacommons.org/licenses/odbl/1-0/) · [OSMF-Attribution](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines)

Originaldaten, unabhängige fiktionale Overrides und persistenter Gameplay-Zustand bekommen getrennte Schemas, Schreibrechte und Herkunft. Ein Override, der eine OSM-Geometrie oder Daten systematisch aus OSM übernimmt, ist gesondert auf Ableitung zu prüfen. Technische Trennung erleichtert den Nachweis unabhängiger Inhalte. Die konkrete Veröffentlichung und ihre Zusammenstellung bestimmen die Lizenzpflichten. [OSMF Community Guidelines](https://osmfoundation.org/wiki/Licence/Community_Guidelines)
