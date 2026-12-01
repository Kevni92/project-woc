# GEO-011 — Vollständiger Relation-Mitgliedsresolver

**Status: geplant.** Abhängigkeiten: GEO-009; nur vorhandene Imports und kleine Testausschnitte.

## Ziel

Ein deterministisches, lesendes Ergebnis für die vollständige Member-Kette einer OSM-Relation liefern, damit Regionsgrenzen nicht von zufälliger Crop-Vollständigkeit abhängen.

## Umfang

- Relation-Mitglieder durch `(member_type, member_id, sequence, role)` identifizieren und in Quellreihenfolge ausgeben.
- Ways anhand vollständiger geordneter Node-Referenzen und vorhandener Geometrie abfragen; fehlende Ways/Nodes explizit sammeln.
- Testfälle auf `1112251`, `406527` und `5664524` aus vorhandenen Batches beschränken.
- Für Way `1056700935` die Verfügbarkeit nur in bereits lokal vorhandenen PBFs prüfen. Keine Downloads und kein Full-Import.
- Noch keine Geometrie überschreiben oder veröffentlichen; keine Konfliktregel ändern.

## Abnahmekriterien

- [ ] Member-Typ, ID, Reihenfolge und Rolle sind vollständig und deterministisch.
- [ ] Fehlende Referenzen sind explizite Fehlerdaten; Teilgeometrie wird nie als vollständig markiert.
- [ ] Für die drei bekannten Konflikte stimmen Member-Inventar und Verfügbarkeitsbericht mit GEO-008 überein.
- [ ] Tests belegen Abbruch bei fehlender Referenz, falscher Rolle, doppeltem Member und geänderter Reihenfolge.
- [ ] Der Resolver ist rein lesend und benötigt keine vollständige Neuverarbeitung eines Bundeslandes.
