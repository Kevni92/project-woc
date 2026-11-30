# GEO-005 — Begrenzte GeoJSON-Kachelabfrage

**Status** IMPLEMENTIERT und abgenommen am 30.11.2026. **Abhängigkeit** [GEO-004](GEO-004-geo-release.md). [Read-only-Vertrag](../docs/architecture/global-world.md#read-only-vertrag-v1)

## Ziel und Umfang

Pro Release eine deterministische, begrenzte XYZ-Abfrage bereitstellen. In-Scope sind SQL, parametrisiertes DB-Repository, Integrationstests und Abfragepläne. Out-of-Scope sind HTTP, Browser, Diffs, MVT und Rendering.

## Implementierung

- `tools/geo/read/repository.py` und `read/tile.sql` stellen `get_active_release(connection)` sowie `get_tile(connection, release_id, z, x, y, layers)` bereit. Die Funktionen verlangen eine Verbindung ohne offene Transaktion, starten eine read-only Transaktion und setzen `SET LOCAL statement_timeout = '3s'`. Der Reader darf nur auf Release-Metadaten und -Projektion zugreifen.
- Release-ID, XYZ-Bereich und 1–8 eindeutige Allowlist-Layer werden vor dem SQL-Aufruf validiert; sämtliche Werte werden parametrisiert. Die materialisierte Kandidatenabfrage beginnt beim angefragten Release und begrenzt bbox-/Layertreffer mit `LIMIT 5001`. Erst bei höchstens 5.000 Kandidaten folgen Schnitt und GeoJSON-Konvertierung.
- Der Schnitt erfolgt in 4326. `ST_CollectionExtract` behält die ursprüngliche Dimension, leere Ergebnisse entfallen und Polygonringe werden mit `ST_ForcePolygonCCW` orientiert. `ST_AsGeoJSON(geom,15,0)` liefert die Geometrie. Die Python-Schicht sortiert per C-Kollation geordnete Einzel-Features kompakt und stoppt vor mehr als 2 MiB UTF-8. Exportiert werden ausschließlich stabile Feature-ID, `layer` und optional `name`.
- `ReleaseNotFound`, `TileTooDense` und `InvalidTile` bilden die Fehlerfälle ohne Teilantwort ab. Eine gültige leere Kachel ist eine leere FeatureCollection. Es war keine Migration erforderlich; vorhandene Leserrechte decken beide aktiven Release-Datenbanken ab.
- `tools/geo/Dockerfile`, `tools/geo/README.md` und `tools/geo/tests/test_tile_query.py` ergänzen Image, Nutzung und Integrationstests.

## Abnahmetests

- [x] Aktiver Breakwater-Release liefert 68 Features; wiederholte Kachelbytes sind identisch. Unbekannter Release und gültige leere Kachel sind getrennt geprüft.
- [x] Punkt, Linie, Multipolygon mit Loch, gemeinsam berührte Kachelgrenze und Geometrie-Clipping sind geprüft. Eine Linie, deren Schnitt nur eine Punktberührung ist, entfällt wegen der Ursprungsdimension.
- [x] Layerfilter, C-sortierte stabile IDs, Polygonwindung und Beschränkung auf die vereinbarten Properties sind geprüft.
- [x] Genau 5.000 Kandidaten sind erfolgreich; 5.001 erzeugen `TileTooDense` ohne Teilantwort.
- [x] Eine Antwort mit 2 MiB − 1 Byte ist erfolgreich; 2 MiB + 1 Byte erzeugt `TileTooDense` ohne Teilantwort.
- [x] Der Test-Reader kann keine Geo-Daten schreiben. Der vollständige Geo-Testlauf wurde ausgeführt: 44 Tests insgesamt, davon 38 bestanden und 6 GEO-003-Hosttests erwartungsgemäß übersprungen.
- [x] Selektiver realer Rheinland-Pfalz-Plan wurde mit `EXPLAIN (ANALYZE, BUFFERS)` geprüft und verwendet `release_feature_geom_gix`.

Gezielte GEO-005-Suite: 9/9 bestanden in 1,643 s. Vollständige Suite `docker compose -f tools/geo/compose.yaml --profile tools run --rm test`: 44 Tests ausgeführt, 38 bestanden, 6 übersprungen, 0 fehlgeschlagen in 4,396 s. Die sechs übersprungenen Fälle sind die nur im GEO-003-Host-Virtualenv aktivierten Importtests.

## Vollständige Kachelmessungen

Ein Messlauf am 30.11.2026 verwendete den vorhandenen aktiven Rheinland-Pfalz-Release `a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847` (`data_as_of=2026-11-29T21:21:19Z`) in `woc_geo_dev`, den DB-Reader und alle acht Layer `address,building,landuse,path,poi,road,transport,water`. Je Ort wurde die XYZ-Kachel um das angegebene Stadtzentrum auf z=10, 12, 14, 16 und 18 vollständig abgefragt. Dauer ist die gemessene Repository-Aufrufzeit nach dem Öffnen der DB-Verbindung; es ist ein einzelner Lauf bei bereits gewärmtem DB-Cache und ohne CI-Grenzwert. Erfolgreiche Featurezahlen zählen GeoJSON-Features nach dem Clipping. Bei Kandidatenlimit gibt es bewusst keine Feature-Teilzahl und keine Antwortbytes; `5.001` ist der LIMIT-5001-Nachweis (`>5.000`), nicht die Gesamtzahl aller Treffer.

| Ort (Mittelpunkt lon, lat) | z | x/y | Dauer (ms) | Features | Antwortbytes | Dichtelimit |
|---|---:|---:|---:|---:|---:|---|
| Mainz (8,247252; 49,992862) | 10 | 535 / 347 | 235,414 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Mainz | 12 | 2.141 / 1.389 | 32,953 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Mainz | 14 | 8.567 / 5.557 | 21,718 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Mainz | 16 | 34.269 / 22.228 | 49,860 | 332 | 93.406 | — |
| Mainz | 18 | 137.077 / 88.912 | 41,130 | 22 | 6.221 | — |
| Haßloch (8,258023; 49,362314) | 10 | 535 / 350 | 86,745 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Haßloch | 12 | 2.141 / 1.400 | 22,551 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Haßloch | 14 | 8.567 / 5.601 | 12,391 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Haßloch | 16 | 34.271 / 22.405 | 43,619 | 781 | 212.028 | — |
| Haßloch | 18 | 137.085 / 89.622 | 33,310 | 73 | 20.306 | — |
| Daun (6,829420; 50,197100) | 10 | 531 / 346 | 40,073 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Daun | 12 | 2.125 / 1.385 | 15,215 | — | — | Kandidaten: 5.001 (>5.000), keine Antwort |
| Daun | 14 | 8.502 / 5.542 | 152,070 | 3.640 | 1.112.295 | — |
| Daun | 16 | 34.011 / 22.170 | 52,944 | 623 | 166.825 | — |
| Daun | 18 | 136.045 / 88.681 | 30,993 | 64 | 17.320 | — |

In diesem Lauf trat kein 2-MiB-Antwortlimit auf. Bei z=10/12 sowie in Mainz und Haßloch auch z=14 begrenzte ausschließlich das Kandidatenlimit die vollständige Antwort. Daun z=14 war mit 3.640 Features und 1.112.295 Byte die größte erfolgreiche Kachel.

### Abfrageplan

Für Mainz z=16 (`x=34269, y=22228`, gleicher Release und gleiche Layer) zählte der bbox-Vorfilter 570 Kandidaten. `EXPLAIN (ANALYZE, BUFFERS)` des vollständigen Read-Model-SQL verwendete einen `Bitmap Index Scan on release_feature_geom_gix` mit `Index Cond: (geom && tile.geom_4326)`. Alle 570 Kandidaten wurden geclippt; 238 leere Ursprungsdimensionsergebnisse entfielen, 332 Features blieben. Der Plan meldete 5.375 shared-buffer hits und 42,510 ms Ausführungszeit. Die separat gemessene vollständige Repository-Antwort für dieselbe Kachel benötigte 118,571 ms und 93.406 Byte.

## Erhalt der vorhandenen Daten

Nach Tests und Messungen blieben in `woc_geo_test` Breakwater `85b989b2a8b8dab6f8c14081121abf3a46011b06b98e05adac5187424774d244` mit 68 Features und in `woc_geo_dev` Rheinland-Pfalz mit 5.858.267 Features aktiv. Die Testdatenbank enthält weiterhin den bestehenden GEO-001-Markerrelease; temporäre Kachel-Testreleases wurden anhand ihrer zufälligen Test-IDs bereinigt. Die GEO-004-Regressionstests stellten ihren vorherigen aktiven Zeiger nach temporären Publisher-Tests wieder her. GEO-005 schaltete keine Releases um; Migrationen, Volumes und Secrets blieben unverändert.
