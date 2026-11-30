# GEO-008 — Saarland als zweite Region und Snapshot-Wechsel

**Status** blockiert (reale DB-Abnahme; Quellen, Manifeste und synthetische Tests vorbereitet). **Abhängigkeiten** [GEO-003](GEO-003-osm-flex-staging.md), [GEO-006](GEO-006-world-service.md). [Update-Modell](../docs/architecture/global-world.md#update-pfad-und-skalierung)

## Ziel und Umfang

Echte Grenzüberlappung und einen ersetzenden, datengleichen Doppel-Release mit nachprüfbaren Herkunftsdaten erproben. In-Scope sind lokaler Release-Ablauf, Messung und reproduzierbarer Offline-Test. Out-of-Scope sind Planet-Import, Diffs, automatische Aktualisierung, Konfliktheuristiken und Routing-Graph.

## Dateien und Umsetzung

- `tools/geo/README.md`, `tools/geo/tests/test_region_replacement.py`, `docs/analysis/global-world-region-overlap.md`. Nutze die Import-/Publish-CLIs unverändert. Verwende das Geofabrik-Saarland-PBF und das Rheinland-Pfalz-PBF mit jeweils gleichem Header-Zeitstempel. Lade beide für zwei klar datierte gemeinsame Stände. Je PBF Anbieter-MD5, lokale SHA-256, Bytes und Header speichern. Kein Test-Download als Teil der CI.
- Publiziere zuerst Rheinland-Pfalz allein, dann beide Regionen und später beide neueren Batches. Bericht pro Release über Zahl gemeinsamer Feature-IDs, Geometrie-/Tagkonflikte, Output-Zeilen, Dauer, physische DB-Größen und IDs in einem die Grenze schneidenden Fenster um 7.30° Ost/49.48° Nord mit 20 km Seitenlänge in EPSG:25832. Vergleiche eine fortbestehende ID und mindestens einen Rand-Way mit Knoten-Referenzen. Messe SQL und HTTP separat.
- Bei Konflikten den betroffenen Typ, ID, Region, Datenstand und einen minimalen reproduzierbaren Auszug aus den Versionen protokollieren. Der Publisher behält seinen Konfliktvertrag. Demonstriere Rückkehr zum vorherigen Release und altes versioniertes HTTP-Ergebnis.

## Tatsächliche Ausführung am 30.11.2026

- Vier gemeinsame Geofabrik-Stände für den 28. und 29.11. wurden nach D: geladen. MD5, SHA-256, Bytes, Headerzeit und Replikationssequenz stimmen. Drei neue Importmanifeste wurden ergänzt; der heruntergeladene RLP-29-PBF stimmt mit dem bestehenden Importmanifest und Batch überein.
- `test_region_replacement.py` prüft synthetisch Hinzufügen und Ersetzen, genau eine Zeile für ein regionsübergreifendes Duplikat, stabile Feature-IDs, geordnete Way-Node-Referenzen, beidseitigen Wegfall, Konflikterkennung ohne Aktivzeigerwechsel, einen alten versionierten HTTP-Erfolg und die Rückaktivierung eines alten Releases.
- Vorhanden waren 25.725.407.232 Byte frei auf C:. Die Hochrechnung für drei weitere Batches und drei Release-Materialisierungen beträgt rund 27,55 GB zusätzlich, noch ohne WAL- und temporäre Dateien. Deshalb wurden die realen Datenbankimporte, Release-Aktivierungen und die Grenzvorschau nicht gestartet; der aktive Rheinland-Pfalz-Release blieb erhalten. Es wurden keine bestehenden Daten, Releases, Volumes oder Secrets entfernt oder überschrieben.
- Importdauer, reale Release-Dauer, reale gemeinsame Feature-IDs und reale Konflikte: nicht gemessen. Ebenso ist die Darstellung des Saarland-Doppel-Releases in der bestehenden Vorschau offen. Messgrundlage, Prüfsummen, Manifeste, Speicherrechnung und ausgeführte Tests stehen im [Abnahmebericht](../docs/analysis/global-world-region-overlap.md).

## Tests und Abnahme

- Automatisiert mit synthetischen Batches testen, dass Hinzufügen, Ersetzen und Rückaktivieren die IDs konservieren, grenzüberschreitende Duplikate genau einmal erscheinen und ein Konflikt den letzten aktiven Release erhält. Ein mit beiden Ständen fehlendes Objekt ist nur im neuen Release abwesend.
- Zwei reale Stände mit tatsächlichen Ergebnissen dokumentieren. Sind die gemeinsam datierten PBFs nicht mehr verfügbar oder kollidieren ihre Quellgeometrien, das konkrete Paar und den verifizierten Abbruch protokollieren. Für den positiven Doppellauf in diesem Fall zwei datengleiche regional zugeschnittene PBFs aus einem gemeinsamen Deutschland-Snapshot derselben Quelle verwenden und die Auswahlgrenzen dokumentieren.
