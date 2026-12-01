# GEO-012 — Gezieltes, versioniertes Relations-Overlay

**Status: geplant.** Abhängigkeit: GEO-011. GEO-008-Abnahme bleibt separat blockiert.

## Ziel

Eine einzelne nachweislich fehlerhafte Relation korrigieren können, ohne vorhandene Quellgeometrie zu überschreiben oder alle Regionen erneut zu importieren.

## Umfang

- Ein Overlay-Datensatz ist an stabile Relation-ID, vollständigen Datenstand, korrigierte Payload-Version, Provenienz und Begründung gebunden.
- Die Korrektur wird nur angenommen, wenn GEO-011 alle erforderlichen Member und Referenzen vollständig aufgelöst hat.
- Beginne mit einem Konflikt aus GEO-008. Verwende nur vorhandene DB-Daten oder einen kleinen Extrakt aus einem bereits lokalen PBF.
- Vor dem Schreiben Speicher-/WAL-Spitzenbudget prüfen. Overlay additiv in isoliertem Testschema/Test-Release erproben.
- Den normalen Publisher unverändert auf das resultierende Kandidatenpaar anwenden. Konflikte müssen weiterhin den Aktivzeiger unverändert lassen.

## Abnahmekriterien

- [ ] Korrektur betrifft genau die ausgewählte Relation; Original-Quellpayload und frühere Releases bleiben lesbar.
- [ ] Vollständige Memberliste/Wege/Nodes, Quelle, Datenstand und Korrekturhash sind auditiert.
- [ ] Fehlende Member führen zum expliziten Status „nicht korrigierbar“ und niemals zu Teilgeometrie.
- [ ] Publisher vergleicht weiterhin Tags und kanonische Geometrie; Testkonflikt blockiert Aktivierung und Rollback.
- [ ] Kein vollständiger Regionsimport oder automatisches Weglassen strittiger Features.
