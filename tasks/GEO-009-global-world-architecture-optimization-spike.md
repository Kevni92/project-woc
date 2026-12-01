# GEO-009 — Global World Architecture & Optimization Spike

**Status: erledigt (Analyse und begrenzte Experimente).** GEO-008 bleibt **blockiert** bis zwei konfliktfreie reale Doppel-Releases und die grenzüberschreitende Darstellung erfolgreich abgenommen sind. GEO-009 nimmt diese Abnahme nicht vorweg.

## Ziel

Die nächste skalierbare Architektur für globale Geo-Daten mit Messungen aus vorhandenen lokalen PBFs und Datenbeständen eingrenzen und kleine Folgeaufgaben ableiten. Alle Änderungen an bestehenden Daten und Releases bleiben außerhalb des Umfangs.

## Umfang und Schutzgrenzen

- Nur bereits vorhandene Rheinland-Pfalz-/Saarland-PBFs, Datenbankbestände und kleine räumliche Ausschnitte verwenden.
- Keine Downloads, Vollimporte, Löschungen, Secret-Änderungen oder Änderungen aktiver Releases.
- Konflikterkennung, kanonischer Geometrievergleich und bestehende 5.000-Kandidaten-/2-MiB-/3-s-Grenzen bleiben unverändert.
- Vor schreibenden Folgeexperimenten freien SSD-Platz, relationale Spitzenbelegung, WAL, temporäre Dateien und Rollback-Bedarf messen. Bei unzureichendem Platz ausschließlich lesend berichten.
- Detaillierte Messergebnisse, Grenzen und Ressourcenbedarf: [GEO-009-Messbericht](../docs/analysis/global-world-optimization.md).

## Untersuchte Bereiche

- Unveränderliche deduplizierte Feature-Payload-Versionen mit separater Release-Mitgliedschaft, stabiler fachlicher ID und vollständiger Provenienz.
- Kanonische Relation-Auflösung anhand typisierter, geordneter Referenzen einschließlich Rollen; fehlende Mitglieder bleiben Konflikte.
- Gezielte Korrektur einer einzelnen Relation über versioniertes Overlay, ohne Originaldaten zu überschreiben oder alle Regionen neu zu importieren.
- Additive, in kleinen Transaktionen messbare Migration; vorhandene Tabellen und aktive Releases parallel erhalten.
- Server-Lod/Generalisierung ausschließlich für die Darstellung.
- HTTP-Gzip, Cache-Verhalten und begrenztes Connection Pooling.
- Tatsächliche Viewport-Kachelauswahl statt fixer 3×3-Nachbarschaft.
- Vorsichtige Kapazitätseinordnung für Deutschland/Europa ohne neue Datenbeschaffung.

## Abnahme

- [x] Ressourcen-Vorprüfung und sichere Obergrenzen der Experimente dokumentiert.
- [x] Stichprobenmessung zur Payload-Deduplizierung, ohne Tabellen oder aktive Daten zu verändern.
- [x] Relation-Mitglieder/fehlende Referenzen aus bestehenden Batches geprüft; Konfliktprüfung blieb unverändert.
- [x] LOD-Auswirkung für ein reales Tile und Kompressions-/Verbindungs-Mikrobenchmarks dokumentiert.
- [x] Bestehende HTTP-Cache- und Browser-LRU-Verträge sowie GEO-007-Viewportlücke ausgewertet.
- [x] Skalierungseinschätzung mit Unsicherheit und Grenzen festgehalten.
- [x] GEO-010 bis GEO-016 als kleine, abgegrenzte Folgeaufgaben angelegt; nicht begonnen.
- [x] Roadmap und Entscheidungslog aktualisiert.
- [x] Bestehende Daten, Releases, Volumes und Secrets erhalten; keine neuen PBFs geladen.

## Folgeaufgaben

1. [GEO-010 — Objektversionen und Release-Mitgliedschaften](GEO-010-feature-version-store.md)
2. [GEO-011 — Vollständiger Relation-Mitgliedsresolver](GEO-011-relation-member-resolution.md)
3. [GEO-012 — Gezieltes Relations-Overlay](GEO-012-targeted-relation-correction.md)
4. [GEO-013 — Render-only LOD](GEO-013-server-render-lod.md)
5. [GEO-014 — HTTP-Kompression und Connection Pool](GEO-014-world-service-efficiency.md)
6. [GEO-015 — Viewportabhängiger Kachel-Scheduler](GEO-015-viewport-tile-streaming.md)
7. [GEO-016 — Kapazitätsmodell Deutschland/Europa](GEO-016-global-capacity-envelope.md)

## Grenzen

Die 5×5-km-Deduplizierungsquote, ein einzelnes Mainz-Tile und serielle lokale Verbindungs-Mikrobenchmarks sind keine Deutschland-/Europa-Prognose. Es wurde keine Datenbankmigration und keine echte Relation-Reparatur ausgeführt. GEO-008 bleibt bis zur realen Abnahme blockiert.
