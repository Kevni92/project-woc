# GEO-004 — Datengleiche Batches veröffentlichen

**Status** IMPLEMENTIERT und abgenommen am 30.11.2026. **Abhängigkeiten** [GEO-002](GEO-002-breakwater-db-fixture.md), [GEO-003](GEO-003-osm-flex-staging.md). [Vertrag](../docs/architecture/global-world.md)

## Ziel und Umfang

Release aus ausdrücklich gewählten Snapshots erstellen, Überlappungen deterministisch zusammenführen und atomar aktivieren. In-Scope sind Publisher, Kollisionsprüfung und DB-Integrationstests. Out-of-Scope sind Downloads, HTTP, Diffs, automatische Bereinigung und Graphbau.

## Dateien und Implementierung

- `tools/geo/release/publish.py`, `tools/geo/release/publish.sql`, `tools/geo/tests/test_release.py`, `README.md`. Aufruf `publish.py --dsn <env-var-name> --batch <hash> [--batch <hash> ...]`. Zum Aktivieren eines alten Release ersetzt `--activate-existing <release-id>` die Batch-Liste. CLI gibt Release-ID und Anzahl materialisierter Zeilen aus.
- Prüfe nichtleere, eindeutige Liste bestehender Batches und höchstens einen Batch pro Region. Ein Release ist entweder OSM mit exakt gleichem `data_as_of` für alle Batches oder Breakwater mit genau einem Batch. Release-ID ist SHA-256 der UTF-8-Zeichenfolge `"geo-release-v1\n" + "\n".join(sorted(batch_ids))`. OSM-Attribution `[{"text":"© OpenStreetMap contributors","url":"https://www.openstreetmap.org/copyright"}]`, Breakwater `[]`.
- Erzeuge stabile Feature-ID aus Batch-Quelle und Quellschlüssel nach Architektur. Vergleiche eine kanonische Geometrie pro ID als `ST_AsEWKB(...,'XDR')`, Polygone vorher mit `ST_Normalize`. Für andere Typen gilt unveränderte Koordinatenreihenfolge. JSONB-Wertgleichheit für Tags. Bei Gleichheit eine Zeile aus der lexikalisch kleinsten Region (C-Kollation), bei Konflikt abbrechen und beide Regionen und die Feature-ID nennen. Nutze mengenorientierte SQL-Abfragen mit temporären Tabellen und Platzhaltern. Keine Python-Schleife über Features.
- Ein Advisory-Lock serialisiert die Veröffentlichung und Aktivierung in einer Umgebung. Innerhalb derselben Transaktion erst Release, Regionen und Features schreiben, dann `active_release` umsetzen. Bereits vorhandene Releases derselben Liste nur aktivieren. Deaktivierte Releases abfragbar halten. Aktivierung einer unbekannten ID bricht ohne Änderung ab.

## Tests und Abnahme

- [x] Nichtleere, eindeutige, bekannte Batch-Liste, höchstens ein Batch je Region, zulässige Breakwater-/OSM-Zusammenstellung und gleicher OSM-Datenstand geprüft.
- [x] Gleiche überlappende Features unter zwei Regionen ergeben eine Zeile; kanonische Polygongeometrie, JSONB-Tags und lexikalisch kleinste Region geprüft. Konflikte in Tags und Geometrie nennen beide Regionen und Feature-ID und schreiben keinen Release.
- [x] OSM-Typen mit gleicher Nummer sowie unterschiedliche Layer bleiben getrennte Feature-IDs. Batch-Listen in Gegenreihenfolge ergeben dieselbe Release-ID und unveränderte Zeilen.
- [x] Wegfall aus einem Batch lässt ein Feature aus der Nachbarregion bestehen; Wegfall aus beiden entfernt es aus dem neuen Release. Alten Release weiter abfragen und über `--activate-existing` zurückaktivieren.
- [x] Unterbrechung vor dem Zeigerwechsel rollt alle Releasezeilen zurück. Ein paralleler Leser sieht vorher weder Release-Metadaten noch Features; parallele Publisher materialisieren genau einmal.
- [x] Breakwater und Rheinland-Pfalz wurden tatsächlich als getrennte Releases in `woc_geo_test` bzw. `woc_geo_dev` veröffentlicht und aktiviert.
- [x] Vor Rheinland-Pfalz-Materialisierung verfügbaren SSD-Speicher geprüft; Dauer, DB-Größen und zusätzlicher Speicherverbrauch je Veröffentlichung gemessen.
- [x] GEO-004 Compose-Integration und GEO-002-Regressionsfälle ausgeführt; die GEO-003-Hostintegration wurde separat aktiviert und ausgeführt.

## Umsetzung und Messergebnisse

- Implementiert: `tools/geo/release/publish.py`, `publish.sql` und `tools/geo/tests/test_release.py`. Publisher-DSNs sind auf die benannten Owner-Ziele `woc_geo_dev` und `woc_geo_test` mit internem Compose-Host festgelegt. IDs, Attribution, Geometriekanonisierung, Konfliktdiagnose, Mengenmaterialisierung und Aktivzeiger sind deterministisch bzw. transaktional.
- Breakwater: Batch `8acbc2508d652d65397373f1b4e670dad48522b9dbefbf86d2553734e5d13efa`; Release `85b989b2a8b8dab6f8c14081121abf3a46011b06b98e05adac5187424774d244`; 68 Features. `woc_geo_test` war vor der Veröffentlichung 17.094.323 Byte und danach 17.233.587 Byte groß: +139.264 Byte. Ende-zu-Ende-Dauer mit Compose-Containerstart: 2.657 ms. Dieser Release ist dort aktiv.
- Rheinland-Pfalz: Batch `c8ce146183ef4c3df1c464e0fb49e94fec02978272b32fb88e50447f0cf8eba8`; Release `a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847`; 5.858.267 Features bei `data_as_of=2026-11-29T21:21:19Z`. Counts: address 1.367.847, building 2.349.072, landuse 427.631, path 516.963, poi 432.047, road 411.901, transport 271.029, water 81.777. Vor dem Insert waren auf Host-SSD `C:` 27.827.191.808 Byte frei. `woc_geo_dev` wuchs von 6.698.104.499 auf 12.050.871.987 Byte: +5.352.767.488 Byte; `geo.release_feature` einschließlich Indizes und TOAST belegt 5.352.734.720 Byte. Ende-zu-Ende-Dauer mit Compose-Containerstart: 343.442 ms. Dieser Release ist dort aktiv.
- Vor und nach den Veröffentlichungen blieben der Breakwater-Batch, der Rheinland-Pfalz-Batch und die getrennten `woc-geo_pgdata`-/`woc-geo-000_pgdata`-Volumes erhalten. Nach den Hosttests gab es keine temporären Test-Batches oder Staging-Datenbanken. Secret-Dateien blieben unverändert.
- `docker compose ... run --rm test`: 35 Tests, 29 bestanden, sechs GEO-003-Hosttests erwartungsgemäß übersprungen. Der separate Lauf `python -m unittest tools.geo.tests.test_osm_import -v` mit `WOC_GEO_OSM_IMPORT_TESTS=1`: 7/7 bestanden in 111,336 s. Die Compose-Suite wurde nach der echten Release-Aktivierung erneut ausgeführt; Breakwater blieb aktiv.
