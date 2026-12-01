# GEO-008 — Saarland als zweite Region und Snapshot-Wechsel

**Status blockiert (01.12.2026):** Die regionalen Quellen, Manifeste und acht Quell-Batches sind vorhanden. Der Publisher weist fünf reale grenzüberschreitende Route-Geometriekonflikte ab. Die reale Abnahme mit konfliktfreien Doppel-Releases und grenzüberschreitender Vorschau wurde nicht erfolgreich durchgeführt. Ein vollständiger korrigierter Reimport und zwei Doppel-Releases benötigen historisch geschätzt mindestens 31,15 GB dauerhaft zusätzlichen Speicher; die aktuelle Vorprüfung zeigt 30.407.823.360 B (30,41 GB) frei auf C:, noch ohne WAL, temporäre SQL-Dateien und Reserve. **Abhängigkeiten** [GEO-003](GEO-003-osm-flex-staging.md), [GEO-006](GEO-006-world-service.md). [Update-Modell](../docs/architecture/global-world.md#update-pfad-und-skalierung)

## Ziel und Umfang

Echte Grenzüberlappung und einen ersetzenden, datengleichen Doppel-Release mit nachprüfbaren Herkunftsdaten erproben. In-Scope sind lokaler Release-Ablauf, Messung und reproduzierbarer Offline-Test. Out-of-Scope sind Planet-Import, Diffs, automatische Aktualisierung, Konfliktheuristiken und Routing-Graph.

## Dateien und Umsetzung

- Die Import- und Publish-CLIs blieben unverändert. Vier zusätzliche Manifeste beschreiben die regionalen Crops aus den gemeinsamen Geofabrik-Deutschland-Snapshots vom 28. und 29.11.; Anbieter-MD5, SHA-256, Größe, Header, Sequenz und Zuschnittgrenzen stehen im [Abnahmebericht](../docs/analysis/global-world-region-overlap.md).
- Die Geofabrik-Regional-PBFs und die vier Crops wurden importiert. Der Rheinland-Pfalz-Release 261128 wurde einzeln erstellt und aktiviert; danach wurde der bestehende Rheinland-Pfalz-Release 261129 reaktiviert.
- Die synthetische Abnahme in test_region_replacement.py prüft Hinzufügen und Ersetzen, genau eine Zeile für ein regionsübergreifendes Duplikat, stabile Feature-IDs, geordnete Way-Node-Referenzen, beidseitigen Wegfall, Konflikterkennung ohne Aktivzeigerwechsel, einen alten versionierten HTTP-Erfolg und die Rückaktivierung eines alten Releases.

## Tatsächliche Ausführung am 30.11.2026

- Vor Beginn wurde main auf origin/main synchronisiert; beide standen auf 5a6d2ed66d5a13a4900af73531af0b4a9376bf63.
- Die vier offiziellen Geofabrik-Regional-PBFs wurden für zwei gemeinsame Datenstände geladen und gegen Anbieter-MD5, lokale SHA-256, Bytes und Header geprüft.
- Weil der erste doppelte Regional-Release beim Feature osm/R/10038796/transport mit einem Geometriekonflikt abbrach, wurden vier regionale Crops aus zwei vollständigen Deutschland-PBFs desselben Anbieters erstellt. Die vier Crop-Manifeste bestanden import_region.verify_pbf. Alle vier Crops wurden mit der unveränderten GEO-003-CLI importiert; keine Staging-Datenbank blieb zurück.
- Die Crop-Paare teilen 103307 IDs am 28.11. und 103346 IDs am 29.11. Es gab keine Tagkonflikte, aber drei beziehungsweise zwei Konflikte der Geometrie für Route-Relationen im Layer transport. Die Publisher-Transaktion für den Doppel-Release 261128 brach bei osm/R/1112251/transport ab und änderte den aktiven Release nicht. Der 261129-Doppel-Release wurde nach dem bereits belegten Konflikt nicht gestartet. Ein Weglassen der strittigen Saarland-Objekte hätte die teils verkürzte Rheinland-Pfalz-Geometrie bevorzugt und wurde nicht vorgenommen.
- Die 20-km-Abfrage um 7,30° Ost / 49,48° Nord auf den Quell-Batches fand je Stand 5355 gemeinsame IDs ohne Konflikte im Fenster. osm/W/1001174644/road behält über beide Regionen und Stände dieselbe Geometrie, dieselben Tags und dieselben zwei geordneten Knotenreferenzen. Eine Materialisierung dieser Grenz-IDs in einem Doppel-Release konnte nicht gemessen werden.
- Nach dem Wechsel zurück blieb der alte versionierte HTTP-Release mit HTTP 200 abfragbar. Die Vorschau wurde gebaut und die sechs Playwright-Fixturetests bestanden. Die visuelle Grenzprüfung mit gleichzeitig geladenem Saarland-Release bleibt offen.
- C: hat aktuell 30484119552 Byte frei; D: hat 76909260800 Byte frei. Die dauerhafte Hochrechnung für vier korrigierte Crop-Batches und zwei deduplizierte Doppel-Releases beträgt 31,15 GB, noch ohne WAL, temporäre SQL-Dateien und Sicherheitsreserve. Das übersteigt den freien SSD-Platz bereits um rund 0,67 GB. Es wurden keine bestehenden Daten, Releases, Volumes oder Secrets entfernt, verschoben oder ersetzt. Einzelwerte stehen im [Abnahmebericht](../docs/analysis/global-world-region-overlap.md).

## Tests und Abnahme

- Compose-Akzeptanz-/Regressionstests: 58 Tests, 52 bestanden und 6 vorgesehene GEO-003-Hosttests übersprungen.
- GEO-003-Hostintegration separat: 7/7 bestanden.
- Browser-Vorschau-Build erfolgreich; Playwright-Fixturetests 6/6 bestanden.
- Synthetische Tests bestätigen Deduplizierung, stabile IDs, Wegreferenzen, Konflikt-Rollback, altes HTTP-Ergebnis und Rückaktivierung.
- Echte Geofabrik-Daten, Header, vier Crop-Manifeste und Importe wurden geprüft. Echte gemeinsame Features und Konflikte wurden gemessen und protokolliert.
- Blockiert bleiben zwei erfolgreiche reale Doppel-Releases mit gemessener Materialisierung sowie der darauf basierende visuelle Grenztest. Die Messung von SQL auf Quell-Batches ersetzt keine Release-Abnahme. Bei unzureichendem Speicher bleiben alle vorhandenen Daten erhalten.
