# GEO-008 — Saarland als zweite Region und Snapshot-Wechsel

**Status** geplant. **Abhängigkeiten** [GEO-003](GEO-003-osm-flex-staging.md), [GEO-006](GEO-006-world-service.md). [Update-Modell](../docs/architecture/global-world.md#update-pfad-und-skalierung)

## Ziel und Umfang

Echte Grenzüberlappung und einen ersetzenden, datengleichen Doppel-Release mit nachprüfbaren Herkunftsdaten erproben. In-Scope sind lokaler Release-Ablauf, Messung und reproduzierbarer Offline-Test. Out-of-Scope sind Planet-Import, Diffs, automatische Aktualisierung, Konfliktheuristiken und Routing-Graph.

## Dateien und Umsetzung

- `tools/geo/README.md`, `tools/geo/tests/test_region_replacement.py`, `docs/analysis/global-world-region-overlap.md`. Nutze die Import-/Publish-CLIs unverändert. Verwende das Geofabrik-Saarland-PBF und das Rheinland-Pfalz-PBF mit jeweils gleichem Header-Zeitstempel. Lade beide für zwei klar datierte gemeinsame Stände. Je PBF Anbieter-MD5, lokale SHA-256, Bytes und Header speichern. Kein Test-Download als Teil der CI.
- Publiziere zuerst Rheinland-Pfalz allein, dann beide Regionen und später beide neueren Batches. Bericht pro Release über Zahl gemeinsamer Feature-IDs, Geometrie-/Tagkonflikte, Output-Zeilen, Dauer, physische DB-Größen und IDs in einem die Grenze schneidenden Fenster um 7.30° Ost/49.48° Nord mit 20 km Seitenlänge in EPSG:25832. Vergleiche eine fortbestehende ID und mindestens einen Rand-Way mit Knoten-Referenzen. Messe SQL und HTTP separat.
- Bei Konflikten den betroffenen Typ, ID, Region, Datenstand und einen minimalen reproduzierbaren Auszug aus den Versionen protokollieren. Der Publisher behält seinen Konfliktvertrag. Demonstriere Rückkehr zum vorherigen Release und altes versioniertes HTTP-Ergebnis.

## Tests und Abnahme

- Automatisiert mit synthetischen Batches testen, dass Hinzufügen, Ersetzen und Rückaktivieren die IDs konservieren, grenzüberschreitende Duplikate genau einmal erscheinen und ein Konflikt den letzten aktiven Release erhält. Ein mit beiden Ständen fehlendes Objekt ist nur im neuen Release abwesend.
- Zwei reale Stände mit tatsächlichen Ergebnissen dokumentieren. Sind die gemeinsam datierten PBFs nicht mehr verfügbar oder kollidieren ihre Quellgeometrien, das konkrete Paar und den verifizierten Abbruch protokollieren. Für den positiven Doppellauf in diesem Fall zwei datengleiche regional zugeschnittene PBFs aus einem gemeinsamen Deutschland-Snapshot derselben Quelle verwenden und die Auswahlgrenzen dokumentieren.
