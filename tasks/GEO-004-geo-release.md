# GEO-004 — Datengleiche Batches veröffentlichen

**Status** geplant. **Abhängigkeiten** [GEO-002](GEO-002-breakwater-db-fixture.md), [GEO-003](GEO-003-osm-flex-staging.md). [Vertrag](../docs/architecture/global-world.md)

## Ziel und Umfang

Release aus ausdrücklich gewählten Snapshots erstellen, Überlappungen deterministisch zusammenführen und atomar aktivieren. In-Scope sind Publisher, Kollisionsprüfung und DB-Integrationstests. Out-of-Scope sind Downloads, HTTP, Diffs, automatische Bereinigung und Graphbau.

## Dateien und Implementierung

- `tools/geo/release/publish.py`, `tools/geo/release/publish.sql`, `tools/geo/tests/test_release.py`, `README.md`. Aufruf `publish.py --dsn <env-var-name> --batch <hash> [--batch <hash> ...]`. Zum Aktivieren eines alten Release ersetzt `--activate-existing <release-id>` die Batch-Liste. CLI gibt Release-ID und Anzahl materialisierter Zeilen aus.
- Prüfe nichtleere, eindeutige Liste bestehender Batches und höchstens einen Batch pro Region. Ein Release ist entweder OSM mit exakt gleichem `data_as_of` für alle Batches oder Breakwater mit genau einem Batch. Release-ID ist SHA-256 der UTF-8-Zeichenfolge `"geo-release-v1\n" + "\n".join(sorted(batch_ids))`. OSM-Attribution `[{"text":"© OpenStreetMap contributors","url":"https://www.openstreetmap.org/copyright"}]`, Breakwater `[]`.
- Erzeuge stabile Feature-ID aus Batch-Quelle und Quellschlüssel nach Architektur. Vergleiche eine kanonische Geometrie pro ID als `ST_AsEWKB(...,'XDR')`, Polygone vorher mit `ST_Normalize`. Für andere Typen gilt unveränderte Koordinatenreihenfolge. JSONB-Wertgleichheit für Tags. Bei Gleichheit eine Zeile aus der lexikalisch kleinsten Region (C-Kollation), bei Konflikt abbrechen und beide Regionen und die Feature-ID nennen. Nutze mengenorientierte SQL-Abfragen mit temporären Tabellen und Platzhaltern. Keine Python-Schleife über Features.
- Ein Advisory-Lock serialisiert die Veröffentlichung und Aktivierung in einer Umgebung. Innerhalb derselben Transaktion erst Release, Regionen und Features schreiben, dann `active_release` umsetzen. Bereits vorhandene Releases derselben Liste nur aktivieren. Deaktivierte Releases abfragbar halten. Aktivierung einer unbekannten ID bricht ohne Änderung ab.

## Tests und Abnahme

- Gleiche Features unter zwei Regionen ergeben genau eine Zeile, unterschiedliche Tags/Geometrie oder Datum erzeugen keinen Release. Verschiedene OSM-Typen mit gleicher Nummer und verschiedene Layer kollidieren nicht.
- Eingabelisten in Gegenreihenfolge liefern gleiche ID und Byte-/Zeilengleichheit. Wegfall aus einem neuen regionalen Batch lässt das aus der Nachbarregion kommende Feature bestehen. Wegfall aus beiden entfernt es im neuen Release. Alten Release weiter abfragen und zurückaktivieren.
- Unterbrechung vor Zeigerwechsel und parallele Publisher testen. Kein Leser sieht Teilinhalte. Die aktive Testwelt und eine echte Einzelregion können unabhängig veröffentlicht werden.
