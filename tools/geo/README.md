# Geo-Tools — PostGIS, Breakwater und OSM-Import

Dieses lokale Compose-Projekt stellt `woc_geo_dev` und `woc_geo_test` mit demselben PostGIS-Schema bereit. Es veröffentlicht keinen Datenbank-Port. `cli` und `test` laufen nur im internen Compose-Netz und verbinden sich über getrennte, explizite DSN-Dateien.

Das Volume heißt `woc-geo_pgdata`. Das GEO-000-Spike-Volume `woc-geo-000_pgdata` bleibt davon getrennt und wird durch diese Compose-Datei nicht eingebunden oder gelöscht. Zum Stoppen `docker compose stop` verwenden; `down -v` entfernt persistente Daten.

## Lokale Secrets anlegen

Das Python-Tool-Image verwendet `python:3.11.15-slim-bookworm@sha256:d29f48a31a8b408ed19272ca1e7b10ebae13b240a27e862d3d4217c528e2e0c3` (aufgelöster OCI-Index-Digest, Plattform `linux/amd64`: `sha256:77923445c077d8eb971b14b2b114a1d9cd4a87edb4c75654820ca4832ee8cb15`).

Im Repository-Stamm in PowerShell ausführen. Passwörter und DSNs bleiben im ignorierten Verzeichnis `tools/geo/secrets/`; DSN-Dateien enthalten die jeweiligen Zugangsdaten.

```powershell
$geoSecretDir = Join-Path (Get-Location) 'tools/geo/secrets'
New-Item -ItemType Directory -Force -Path $geoSecretDir | Out-Null
$geoUtf8NoBom = [System.Text.UTF8Encoding]::new($false)
$geoRandom = [Security.Cryptography.RandomNumberGenerator]::Create()
$geoPasswords = @{}
foreach ($geoRole in @('postgres', 'owner', 'writer', 'reader')) {
    $geoRandomBytes = [byte[]]::new(32)
    $geoRandom.GetBytes($geoRandomBytes)
    $geoPassword = [Convert]::ToBase64String($geoRandomBytes)
    $geoPasswords[$geoRole] = $geoPassword
    [IO.File]::WriteAllText((Join-Path $geoSecretDir "${geoRole}_password"), $geoPassword, $geoUtf8NoBom)
}
$geoRandom.Dispose()
$geoDsns = @{
    'woc_geo_dev_owner_dsn' = "host=db port=5432 dbname=woc_geo_dev user=woc_geo_owner password=$($geoPasswords['owner']) sslmode=disable"
    'woc_geo_test_owner_dsn' = "host=db port=5432 dbname=woc_geo_test user=woc_geo_owner password=$($geoPasswords['owner']) sslmode=disable"
    'woc_geo_test_writer_dsn' = "host=db port=5432 dbname=woc_geo_test user=woc_geo_writer password=$($geoPasswords['writer']) sslmode=disable"
    'woc_geo_test_reader_dsn' = "host=db port=5432 dbname=woc_geo_test user=woc_geo_reader password=$($geoPasswords['reader']) sslmode=disable"
}
foreach ($geoEntry in $geoDsns.GetEnumerator()) {
    [IO.File]::WriteAllText((Join-Path $geoSecretDir $geoEntry.Key), $geoEntry.Value, $geoUtf8NoBom)
}
Remove-Variable geoPasswords, geoDsns, geoEntry, geoPassword, geoRandomBytes, geoRandom
```

Die Bootstrap-Initialisierung liest die Rollenpasswörter einmalig beim ersten Start aus den Secret-Dateien. Bei einem bestehenden Volume ändern spätere Dateianpassungen die Kennwörter in PostgreSQL nicht automatisch.

## Start und Migration

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools config --quiet
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools build cli test
docker --context desktop-linux compose -f tools/geo/compose.yaml up -d --wait db
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm cli --target dev
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm cli --target test
```

`--target` ist erforderlich. Die CLI wählt keine Datenbank per Fallback und prüft Datenbankname, privaten Host und Owner-Rolle vor dem Verbinden. Sortierte `.sql`-Dateien laufen je in einer Transaktion unter einem PostgreSQL-Advisory-Lock. Dateiname und SHA-256 werden in `geo.schema_migration` registriert. Veränderte, entfernte oder übersprungene Migrationen brechen den Lauf ab.

Der Bootstrap-Administrator legt die zwei Datenbanken an und installiert PostGIS. `woc_geo_owner` führt danach dieselbe Schema-Migration in beiden Datenbanken aus. Writer und Reader erhalten nur die in GEO-001 beschriebenen Schema- und Tabellenrechte.

## Breakwater-Fixture in der Testdatenbank

Der deterministische GEO-002-Seeder liest das vorhandene World Package unter `/app/packages/breakwater` im Tool-Container schreibgeschützt ein. Er prüft die in `manifest.json` referenzierten World-, Visual- und Provenance-Dateien vor der DB-Transaktion. Die DB-Verbindung kommt ausschließlich aus einer benannten `*_DSN_FILE`-Umgebungsvariable und muss auf `woc_geo_test` mit der begrenzten Rolle `woc_geo_writer` zeigen.

Nach dem Compose-Start lässt sich die Fixture so laden und wiederholen:

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm --entrypoint python cli fixtures/seed_breakwater.py --package /app/packages/breakwater --dsn WOC_GEO_TEST_WRITER_DSN_FILE
```

Der Aufruf gibt die stabile Batch-ID und sortierte Counts aller Layer sowie der Navigationsknoten und -wege aus. Ein identischer Batch wird ohne weitere Inserts bestätigt; abweichende Zeilen unter derselben Identität brechen ab. Es gibt keine Adressgenerierung, keine Relationsdaten und keine Verbindung zu `woc_geo_dev`.

## Regionaler OSM-Flex-Import (GEO-003)

`import/import_region.py` prüft Größe, SHA-256, Manifest-v1-Felder und die Zeit-, Feed-URL- und Sequenzwerte aus dem PBF-Header. Das Manifest [Rheinland-Pfalz, Datenstand 2026-11-29](import/manifests/rheinland-pfalz-2026-11-29.json) referenziert das lokal von GEO-000 bereitgestellte Artefakt; die CLI lädt keine Dateien aus dem Internet.

Der Aufruf läuft auf dem Host mit Python 3.11, `osmium==4.3.0` und Docker Compose. Die `geo-import`- und `osm2pgsql`-Profile verbinden sich nur mit dem Dienst `db` des expliziten Compose-Projekts `woc-geo`. Für jeden neuen Batch entsteht dort eine separate Datenbank `woc_geo_stage_<zufällige 12 Hexzeichen>`. `geo_middle` und `geo_flex` bleiben getrennte Schemas. Der osm2pgsql-Container verwendet das digest-gepinnte Image und die festen Optionen `--create --slim --middle-schema=geo_middle --prefix=woc --output=flex --cache=768 --number-processes=2`.

Beispiel aus dem Repository-Stamm in PowerShell:

```powershell
py -3.11 -m venv build/geo-import-venv
& 'build/geo-import-venv/Scripts/python.exe' -m pip install -r tools/geo/requirements-host.txt
$env:WOC_GEO_DEV_DSN_FILE = (Resolve-Path 'tools/geo/secrets/woc_geo_dev_owner_dsn').Path
$geoPbf = Join-Path $env:LOCALAPPDATA 'ProjectWOC/GEO-000/rheinland-pfalz-latest.osm.pbf'
& 'build/geo-import-venv/Scripts/python.exe' tools/geo/import/import_region.py `
    --pbf $geoPbf `
    --manifest tools/geo/import/manifests/rheinland-pfalz-2026-11-29.json `
    --dsn WOC_GEO_DEV_DSN_FILE
```

Eine erfolgreiche Zielübernahme kopiert Flex-Projektionen mit binärem PostgreSQL-COPY aus der Staging-Datenbank in **eine** Zieltransaktion. Erst nach dem Commit entfernt die CLI genau die von diesem Lauf angelegte Staging-Datenbank. Bei Import-, Prüf- oder COPY-Fehlern bleibt der Staging-Name in der Fehlermeldung zur Diagnose erhalten; es gibt keinen Cleanup-Aufruf für vorhandene Batches oder andere Datenbanken. Das persistente Compose-Volume wird nicht entfernt.

Die Projektion enthält vollständige OSM-Tags und WGS84-Geometrien in `address, building, landuse, path, poi, road, transport, water`. Routingways behalten ihre Knoten-ID-Folge. Die CLI liest deren Knotenpositionen und Knotenmitglieder ausgewählter Relationen aus dem osm2pgsql-Middle, ergänzt markierte Knotentags aus Flex und speichert IDs als Dezimaltext. Unvollständige Wege werden ausgeschlossen und gezählt; unvollständige Relationen behalten ihr vollständiges, geordnetes Mitgliedsarray und werden gezählt.

Jeder Layer erhält Diagnosewerte für Flex-Ausgabe, NULL-, Leer-, ungültige und doppelte Zeilen sowie Übernahme. Dazu kommen Routingreferenzen, Datenbankgrößen und während osm2pgsql im 5-Sekunden-Takt erfasste Container-Speicherstände. Ein identischer Batch prüft die unveränderlichen Manifestmetadaten und liefert die gespeicherten Counts/Diagnosen ohne zusätzliche Zeilen. Abweichende Metadaten mit derselben Batch-ID werden zurückgewiesen.

## Geo-Releases veröffentlichen (GEO-004)

`release/publish.py` materialisiert nur ausdrücklich angegebene, bereits übernommene Batches. Eine Breakwater-Datenbank erhält genau einen Breakwater-Batch; OSM-Releases dürfen höchstens einen Batch je Region und nur Batches mit identischem `data_as_of` enthalten. Veröffentlichungen und Reaktivierungen verwenden `woc_geo_owner` in einer gemeinsamen Transaktion und einem Advisory-Lock. `--activate-existing` ersetzt die Batchliste.

Beispiele aus der Repository-Wurzel in PowerShell; in der Testdatenbank wird Breakwater, in der Dev-Datenbank OSM veröffentlicht:

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm --entrypoint python cli `
    /app/release/publish.py --dsn WOC_GEO_TEST_OWNER_DSN_FILE --batch <breakwater-batch-id>
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm --entrypoint python cli `
    /app/release/publish.py --dsn WOC_GEO_DEV_DSN_FILE --batch <osm-batch-id>
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm --entrypoint python cli `
    /app/release/publish.py --dsn WOC_GEO_DEV_DSN_FILE --activate-existing <release-id>
```

Die Release-ID ist SHA-256 über `geo-release-v1\n` und die sortierten Batch-IDs. Feature-IDs folgen `<source>/<type>/<key>/<layer>`. Überlappende Features mit gleichen JSONB-Tags und kanonischer Geometrie liefern eine Zeile aus der lexikalisch kleinsten Region; widersprüchliche Tags oder Geometrien stoppen den gesamten Release mit ID und beiden Regionen. Die CLI gibt Release-ID und Zeilenzahl als JSON aus. Batch- und Volume-Daten bleiben erhalten.

## Read-only-Kachelabfragen (GEO-005)

`read/repository.py` stellt `get_active_release(connection)` und `get_tile(connection, release_id, z, x, y, layers)` bereit. Der Aufrufer verwendet die Rolle `woc_geo_reader` und übergibt eine Verbindung ohne offene Transaktion. Jeder Aufruf öffnet eine read-only Transaktion mit `SET LOCAL statement_timeout = '3s'`; der Repository-Code führt keine Schreiboperationen aus. `get_active_release` liefert die Metadaten im v1-Shape oder `None`. `get_tile` liefert kompakte UTF-8-GeoJSON-Bytes oder `ReleaseNotFound`, `TileTooDense` bzw. `InvalidTile`.

Kachelparameter und 1–8 Layer werden gegen den Read-only-Vertrag validiert. Die SQL-Abfrage sucht zuerst höchstens 5.001 bbox-/Layer-Kandidaten für den angefragten Release, bevor sie schneidet. Erst bis einschließlich 5.000 Kandidaten erfolgen exaktes Clipping, Dimensionsfilterung und GeoJSON-Serialisierung. Features werden nach stabiler ID geordnet; die Antwort enthält nur `layer` und optional `name` sowie höchstens 2 MiB unkomprimiertes JSON. Die HTTP-Endpunkte bleiben GEO-006 vorbehalten.

## World Service (GEO-006)

Der optionale Compose-Service bietet nur `GET /v1/world` und `GET /v1/world/{releaseId}/tiles/{z}/{x}/{y}?layers=building,road`. Er nutzt dasselbe GEO-005-Repository, pro HTTP-Anfrage eine neue Verbindung mit `connect_timeout=3` und ausschließlich die Rolle `woc_geo_reader`. Das Defaultprofil liest `woc_geo_dev`; Tests gegen Breakwater lesen `woc_geo_test`. PostgreSQL bleibt ohne Host-Port. Der HTTP-Port ist nur an `127.0.0.1:8780` gebunden.

Nur falls `woc_geo_dev_reader_dsn` noch fehlt, kann die lokale Secret-Datei aus dem bereits vorhandenen Reader-Passwort ergänzt werden. Der Befehl bricht ab, wenn die Datei bereits existiert, und gibt das Passwort nicht aus:

```powershell
$geoSecretDir = Join-Path (Get-Location) 'tools/geo/secrets'
$geoUtf8NoBom = [System.Text.UTF8Encoding]::new($false)
$geoDevReaderDsnPath = Join-Path $geoSecretDir 'woc_geo_dev_reader_dsn'
if (Test-Path -LiteralPath $geoDevReaderDsnPath) { throw 'Dev-Reader-DSN existiert bereits und wird nicht überschrieben.' }
$geoReaderPassword = [IO.File]::ReadAllText((Join-Path $geoSecretDir 'reader_password')).Trim()
$geoDevReaderDsn = "host=db port=5432 dbname=woc_geo_dev user=woc_geo_reader password=$geoReaderPassword sslmode=disable"
[IO.File]::WriteAllText($geoDevReaderDsnPath, $geoDevReaderDsn, $geoUtf8NoBom)
Remove-Variable geoSecretDir, geoUtf8NoBom, geoDevReaderDsnPath, geoReaderPassword, geoDevReaderDsn
```

Der Dienst startet unabhängig vom Spiel:

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile service config --quiet
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile service up -d --build --wait world-service
Invoke-RestMethod http://127.0.0.1:8780/v1/world
```

Der Service-Container hängt am internen Datenbanknetz und zusätzlich an einem eigenen Compose-Bridge-Netz für die lokale Portweiterleitung. Er erhält nur Dev- und Test-Reader-DSNs. Tests und Messungen für Breakwater, Rheinland-Pfalz, HTTP-p50/p95, Antwortgrößen und layerreduzierte Abfragen stehen in [GEO-006](../../tasks/GEO-006-world-service.md).

## Separate Browser-Vorschau (GEO-007)

Die Vorschau ist eine eigenständige Vite-App. Sie verändert weder die World-Service-HTTP-Schnittstelle noch den Spielclient oder dessen Three.js-Renderer. Vite bindet an Loopback und leitet `/v1` unverändert an den bestehenden Dienst weiter. Es werden keine externen Kartenkacheln geladen.

In PowerShell zuerst im Repository-Stamm den vorhandenen Service starten:

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile service up -d --build --wait world-service
```

Danach in einem zweiten PowerShell-Fenster die Vorschau starten:

```powershell
Set-Location tools/geo/preview
npm ci
npm run dev
```

Die lokale URL ist **http://127.0.0.1:5173/**. Standardmäßig öffnet sich Mainz. Andere Orte lassen sich direkt per URL wählen:

- Mainz: `http://127.0.0.1:5173/?lon=8.2711&lat=49.9990&zoom=15`
- Haßloch: `http://127.0.0.1:5173/?lon=8.2589&lat=49.3622&zoom=15`
- Daun: `http://127.0.0.1:5173/?lon=6.8294&lat=50.1975&zoom=15`

Bei jedem abgeschlossenen Pan oder Zoom fixiert die App die beim Start entdeckte Release-ID und fragt die Mittelpunktkachel samt gültigen Nachbarn der Zoomstufe `clamp(floor(zoom), 10, 18)` ab. Fertige Kacheln erscheinen einzeln, Antworten vorheriger Ansichten werden abgebrochen und verworfen. Bis zu 32 erfolgreiche Antworten liegen als LRU-Cache im Browser. `TILE_TOO_DENSE` zeigt einen Zoomhinweis; bei anderen Fehlern löst eine Kartenbewegung einen neuen Versuch aus. Die Quellenangabe aus Discovery bleibt am Kartenrand sichtbar.

Build- und Browser-Abnahmetests aus `tools/geo/preview`:

```powershell
npm run build
npm test
```

Playwright verwendet lokale Antworten im vorhandenen HTTP-Vertragsformat; die im GEO-007-Abnahmeprotokoll verlinkten Screenshots stammen dagegen aus der echten Loopback-Vorschau mit dem aktiven Rheinland-Pfalz-Release.

Am 30.11.2026 lief die Vorschau in Mainz, Haßloch und Daun je mit neun erfolgreichen Zoom-15-Kacheln. Gebäude, Straßen, Wege und Gewässer wurden in allen drei Ausschnitten dargestellt. Die echten Screenshots und die Layer-Summen liegen im [GEO-007-Abnahmeprotokoll](../../tasks/GEO-007-world-preview.md#tests-und-abnahme): [Mainz](preview/screenshots/mainz.png), [Haßloch](preview/screenshots/hassloch.png), [Daun](preview/screenshots/daun.png). Bei Zoom 10 wurden zusätzlich echte `TILE_TOO_DENSE`- und `WORLD_UNAVAILABLE`-Antworten beobachtet; Einzelheiten und Kachelgrenzenbefund stehen ebenfalls im Abnahmeprotokoll.

## Regionsüberlappung (GEO-008)

Die offiziellen Geofabrik-PBFs für Rheinland-Pfalz und Saarland wurden für die gemeinsamen Stände `2026-11-28T21:20:38Z` und `2026-11-29T21:21:19Z` geladen und mit Anbieter-MD5, SHA-256, Größe und Header geprüft. Nach einem Konflikt im ersten gemeinsamen Regional-Release wurden vier regionale Crops aus zwei Deutschland-Snapshots derselben Quelle erstellt. Auch diese vier Manifeste und Header wurden geprüft. Quellen, Prüfsummen, Auswahlpolygone und Manifestpfade sind im [GEO-008-Bericht](../../docs/analysis/global-world-region-overlap.md) festgehalten.

Alle vier Deutschland-Crops wurden in woc_geo_dev importiert. Die Paare teilen 103307 beziehungsweise 103346 Feature-IDs, aber drei beziehungsweise zwei Route-Relationen haben unterschiedliche Geometrien. Der unveränderte Publisher weist diese Paare ab. Rheinland-Pfalz 261128 wurde allein veröffentlicht; anschließend wurde der vorhandene Rheinland-Pfalz-Release 261129 wieder aktiviert. Der aktive Release ist weiterhin `a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847`.

Ein fachlich vollständiger korrigierter Reimport und zwei Doppel-Releases benötigen geschätzt mindestens 31,15 GB dauerhaft zusätzlichen Platz; auf C: sind 30,48 GB frei, noch ohne WAL, temporäre Dateien und Sicherheitsreserve. Es wurden keine vorhandenen Daten, Releases, Volumes oder Secrets gelöscht oder verschoben. Der synthetische Test `test_region_replacement.py` deckt Deduplizierung, stabile IDs, Konflikt-Rollback, Wegreferenzen, alte HTTP-Kacheln und Rückaktivierung ab. Die echte Doppel-Release-Materialisierung und visuelle Grenzvorschau bleiben wegen der Konflikte und des SSD-Spitzenbedarfs offen.

## Tests

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm test
```

Die Tests verwenden ausschließlich DSNs aus den Secret-Dateien. Vor jeder Testmutation prüfen sie Datenbankname, Compose-Host und erwartete Rolle. Die Tests decken die Abweisung eines fremden DSN, SRID, Primärschlüsselduplikat, Fremdschlüssel, Rollback einer fehlerhaften Migration, PostGIS-/Indexkatalog, Rollenrechte und den Marker im eigenen Test-DB-Volume ab. GEO-002 ergänzt einen sauberen Breakwater-Seed, einen idempotenten Wiederholungslauf, Hash-/Manifest-/DB-Zielablehnungen ohne Teilimport, deterministische XDR-EWKB-Prüfungen, Projektion und Navigationsreferenzen. GEO-004 prüft Deduplizierung, Konflikte, Eingabevalidierung, Datenstand, Rückkehr zu alten Releases, Leser-Isolation, parallele Publisher und stabile IDs.

Der Marker wird in einem eigenen Test in `woc_geo_test` committet. Persistenz nach Neustart nachweisen:

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml restart db
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm -e WOC_GEO_VERIFY_MARKER=1 test
```

Beim zweiten Testlauf wird der Marker nur gelesen. Compose darf ohne `-v` beendet werden; das Volume bleibt so für lokale Wiederholungen erhalten.

Die GEO-003-PBF-Integrationstests erzeugen in einem temporären Verzeichnis einen kleinen synthetischen PBF mit erzwungenen Feed-Headern und führen ihn durch dieselbe CLI und das gepinnte osm2pgsql-Image. Sie laufen mit dem Host-Virtualenv aus dem GEO-003-Abschnitt und setzen `WOC_GEO_TEST_OWNER_DSN_FILE` auf die lokale Datei `tools/geo/secrets/woc_geo_test_owner_dsn`. Die Test-Batches werden nach jedem Test aus `woc_geo_test` entfernt; die Breakwater-Fixture bleibt bestehen.

Host-Integrationstests aus dem Repository-Stamm in PowerShell ausführen:

```powershell
$env:WOC_GEO_OSM_IMPORT_TESTS = '1'
$env:WOC_GEO_TEST_OWNER_DSN_FILE = (Resolve-Path 'tools/geo/secrets/woc_geo_test_owner_dsn').Path
& 'build/geo-import-venv/Scripts/python.exe' -m unittest tools.geo.tests.test_osm_import -v
Remove-Item Env:WOC_GEO_OSM_IMPORT_TESTS, Env:WOC_GEO_TEST_OWNER_DSN_FILE
```
