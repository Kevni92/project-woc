# GEO-010 — Begrenzter Prototyp für Objektversionen

**Status: geplant.** Abhängigkeiten: GEO-008 bleibt blockiert; GEO-009-Messbericht.

## Ziel

Im exakt bekannten GEO-009-Ausschnitt testen, ob identische Geometrie-/Tag-Payloads genau einmal gespeichert und Releases über Mitgliedschaften darauf verweisen können, während OSM-Feature-ID, Batch-Provenienz und Konflikterkennung unverändert bleiben.

## Umfang

- Additive Tabellen/API-Probe in einer isolierten Testschema- oder Testdatenbank; keine Umstellung des bestehenden Read-/Publish-Pfads.
- Verwende nur die vorhandenen vier Crop-Batches und das 5×5-km-Fenster aus dem GEO-009-Bericht (9.140 physische Zeilen, 8.320 Mitgliedschaften, 4.160 verschiedene Payloads).
- Payload-Fingerprint aus kanonischen Tags und der bestehenden kanonischen EWKB-Regel; Hash-Gleichheit zusätzlich mit Bytegleichheit absichern.
- Separate Zeilen für stabile Feature-Identität, konkrete Payload-Version, Quellbatch/Region/Datenstand und Release-Mitgliedschaft.
- Vor Datenkopie freien Speicher prüfen. Schreibe höchstens den festgelegten Ausschnitt; protokolliere Tabellen-/Indexgröße, WAL-Spitze und Dauer. Kein Vollbackfill und keine Löschung.

## Abnahmekriterien

- [ ] Eine Payload-Version je bitgleichem Inhalt; keine Kollisionen oder stillen Überschreibungen.
- [ ] Alle 8.320 Mitgliedschaften und Batch-Provenienzen bleiben nachvollziehbar.
- [ ] Stabile Feature-IDs und vorhandene Tag-/Geometriekonflikte entsprechen dem Ausgangspfad exakt.
- [ ] Golden-Hash der sortierten Feature-Identität, Tags, Referenzen und Geometrien stimmt vor/nach Probe überein.
- [ ] Der Bericht trennt Payload-Ersparnis, Index-/Metadatenkosten, WAL und Spitzenbedarf.
- [ ] Bestehende Tabellen, Releases und aktive Zeiger bleiben unangetastet.
