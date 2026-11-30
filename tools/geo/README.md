# GEO-001 — PostGIS-Basis

Dieses lokale Compose-Projekt stellt `woc_geo_dev` und `woc_geo_test` mit demselben PostGIS-Schema bereit. Es veröffentlicht keinen Datenbank-Port. `cli` und `test` laufen nur im internen Compose-Netz und verbinden sich über getrennte, explizite DSN-Dateien.

Das Volume heißt `woc-geo_pgdata`. Das GEO-000-Spike-Volume `woc-geo-000_pgdata` bleibt davon getrennt und wird durch diese Compose-Datei nicht eingebunden oder gelöscht. Zum Stoppen `docker compose stop` verwenden; `down -v` entfernt persistente Daten.

## Lokale Secrets anlegen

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

## Tests

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm test
```

Die Tests verwenden ausschließlich DSNs aus den Secret-Dateien. Vor jeder Testmutation prüfen sie Datenbankname, Compose-Host und erwartete Rolle. Die Tests decken die Abweisung eines fremden DSN, SRID, Primärschlüsselduplikat, Fremdschlüssel, Rollback einer fehlerhaften Migration, PostGIS-/Indexkatalog, Rollenrechte und den Marker im eigenen Test-DB-Volume ab. GEO-002 ergänzt einen sauberen Breakwater-Seed, einen idempotenten Wiederholungslauf, Hash-/Manifest-/DB-Zielablehnungen ohne Teilimport, deterministische XDR-EWKB-Prüfungen, Projektion und Navigationsreferenzen.

Der Marker wird in einem eigenen Test in `woc_geo_test` committet. Persistenz nach Neustart nachweisen:

```powershell
docker --context desktop-linux compose -f tools/geo/compose.yaml restart db
docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm -e WOC_GEO_VERIFY_MARKER=1 test
```

Beim zweiten Testlauf wird der Marker nur gelesen. Compose darf ohne `-v` beendet werden; das Volume bleibt so für lokale Wiederholungen erhalten.
