# GEO-009 — Architektur- und Optimierungsspitze

Stand: 01.12.2026. Ausgangsstand war `fea309fdfdc6f91a0825d4cdcb25da9dc3d4cd39`, identisch zu `origin/main`; der erneute Fetch vor dem Commit bestätigte keine abweichenden Remote-Commits. Alle Messungen liefen lokal gegen vorhandene Daten oder begrenzte Abfragen. Es wurden keine PBFs geladen, keine Importe ausgeführt und keine bestehenden Daten, Releases, Volumes oder Secrets geändert. GEO-008 bleibt blockiert: reale gemeinsame Releases und die grenzüberschreitende Vorschau sind weiterhin nicht abgenommen.

## Ressourcen-Vorprüfung

| Ressource | Beobachtung vor den Experimenten | Grenze / Bedeutung |
|---|---:|---|
| C: frei beim ersten Preflight (30.11.) | 30.484.119.552 B (28,39 GiB) | Für jede schreibende Migration vorab neu messen; keine ausreichende Freigabe für eine Vollmigration ableiten. |
| D: frei | 76.909.260.800 B (71,63 GiB) | Bereits vorhandene Deutschland-PBFs liegen hier. |
| Persistentes Geo-DB-Volume | ca. 45,51 GB | Bestand vollständig erhalten. |
| Vorhandene Deutschland-PBFs | je Vollstand ca. 4,89 GB | Nur lokal vorhanden; kein erneuter Download. |
| Aktiver Rheinland-Pfalz-Release | 5.858.267 Features | GEO-006-Messstand. |

Die größte beobachtete Ziel-DB-Zunahme eines GEO-008-Regionalimports lag bei 7.342.145.536 B; der größte gemessene temporäre Staging-Bestand lag bei 6.667.384.499 B. Das ist eine harte Warnung für datenhaltige Experimente: selbst ein einzelner ähnlicher Import kann mehrere GiB Spitze erzeugen. Alle hier ausgeführten Experimente waren lesend und setzten höchstens begrenzte SQL-Zeitlimits. Der Relation-PBF-Suchlauf wurde auf 120 Sekunden begrenzt und schrieb weder Datenbank- noch PBF-Ausgaben.

Am 01.12.2026 wurden 30.407.823.360 B (30,41 GB) frei auf C: nachgeprüft. Das liegt weiter unter der historischen GEO-008-Schätzung von 31,15 GB dauerhaftem Zusatzbedarf und berücksichtigt keinen Spitzenbedarf. Diese Nachprüfung hat keine Daten geschrieben.

## Erfolgsaussicht und Ressourcenbudget vorab

| Versuch | Erwartete Aussagekraft | Vorab gesetzte Grenze | Ergebnis |
|---|---|---|---|
| 5×5-km-Versionen-Deduplizierung | Hoch für Payload-Redundanz in genau diesem Fenster; gering für Landeshochrechnung | Erst GiST-`EXPLAIN`, dann 10-s-SQL-Limit und 64-MiB-`work_mem`; nur vier vorhandene Batches | 2,615 s SQL; keine Schreibvorgänge |
| Drei Relationsauflösungen in vorhandenen Batches | Hoch für bekannte Konflikt-Memberlisten und Missing-Refs | Nur drei IDs, read-only, 10-s-SQL-Limit; nachfolgender Key-Lookup indexiert | fehlender Key in vorhandenen Importen in 85 ms; keine Writes |
| Fehlender Way im lokalen Voll-PBF | Niedrig bis mittel, da linearer Scan ohne vorhandenen Index | Bereits vorhandene Datei (4.893.680.620 B), höchstens 120 s, ausschließlich lesend | 20 Mio. Ways im gelesenen Präfix; Zeitlimit, kein Schluss über Restdatei |
| LOD an einem bestehenden Tile | Hoch für Größen-/Fehlerindikator an diesem Tile; gering für Zoom-Policy | Eine z16-Kachel, 332 Features, 5-s-Statementlimit | End-to-end 3,259 s; keine persistenten Änderungen |
| Gzip und Verbindungswiederverwendung | Hoch für Payload-Kompressionsquote und seriellen Connect-Overhead; gering für Parallelbetrieb | Ein 93-KB-Tile lokal im Speicher; 10 kleine `SELECT`s; keine neue Datenbanklast | 86,4 % weniger gzip-Bytes; 10 Messwiederholungen je Pfad |
| Viewport-/Deutschland-/Europa-Skalierung | GEO-007-Befund sicher reproduzierbar aus Bericht; Europa-Prognose derzeit schwach | Vorhandene Browseransicht und Messdaten; keine neuen PBFs oder Flächenabfragen | Randlücke bestätigt dokumentiert; Europa bleibt ausdrücklich ohne Schätzwert |

## Befunde und begrenzte Experimente

### Deduplizierte Objektversionen

In einer 5×5-km-Abfrage in EPSG:25832 wurden vier vorhandene GEO-008-Crop-Batches verglichen. `EXPLAIN` zeigte den räumlichen GiST-Index; die lesende Aggregation lief mit 10-s-Statementlimit und 64-MiB-`work_mem`.

| Maß | Ergebnis |
|---|---:|
| Physische Feature-Zeilen aus den vier Batches | 9.140 |
| Release-Mitgliedschaften über beide Stände | 8.320 (4.160 je Stand) |
| Verschiedene Feature-Payloads im Ausschnitt | 4.160 |
| Geschätzte Tags+EWKB-Bytes physisch | 7.459.222 B |
| Tags+EWKB-Bytes einmal je identischem Payload | 2.519.874 B |
| Differenz dieser Payload-Bytes | 66,2 % weniger |
| Abfragezeit | 2.615 ms |

Das stützt einen Prototyp mit unveränderlichen, deduplizierten Objektversionen und separater Release-Mitgliedschaft. Die stabile fachliche Feature-ID bleibt `<source>/<type>/<key>/<layer>`; ein Payload-Hash darf sie nicht ersetzen. Provenienz (Batch, Datenstand und Region), exakte Konfliktprüfung und vollständige Geometrie bleiben erhalten. Nicht gemessen sind Index-/Tuple-Overhead, TOAST, WAL, gleichzeitige Last und landesweite Redundanz. Die 66,2 % sind keine Volumenprognose.

### Regionsübergreifende Relation-Mitglieder

Ein lesender Vergleich der drei GEO-008-Konflikte bewahrte vollständige Member-Listen und deren Reihenfolge. Die Relation `osm/R/406527/transport` hat 542 Mitglieder, davon 541 Way-Mitglieder; in der Vereinigung aller vier Crop-Batches fehlte Way `1056700935`. Ein indexierter Lookup dieser Way-ID über alle vorhandenen OSM-Import-Batches blieb leer (85 ms). Die Mitgliedslisten der ausgewählten Relationszeilen stimmten zwischen Regionen und Datenständen überein; aufgelöste Wegmengen waren dagegen unvollständig beziehungsweise unterschiedlich.

Ein kanonischer Resolver muss Mitgliedsreferenzen nach Relation-ID, Mitgliedstyp, ID, Reihenfolge und Rolle sammeln und jede Way-/Node-Referenz vollständig nachschlagen. Fehlende Referenzen müssen als expliziter Fehler erhalten bleiben; es darf keine Teilgeometrie still als kanonisch publiziert werden. Der Streaming-Suchlauf nach Way `1056700935` im bereits lokalen 4.893.680.620-B-Deutschland-PBF 261129 war auf 120 Sekunden begrenzt. Er las in diesem Fenster 20 Millionen Ways, fand im gelesenen Präfix keinen Treffer und endete am Zeitlimit; die Verfügbarkeit im restlichen PBF bleibt ungeklärt. Der Versuch schrieb weder DB- noch PBF-Ausgaben. Eine gezielte Korrektur ist machbar, wenn die vollständige Member-Kette aus bereits lokalen Daten rekonstruiert werden kann; andernfalls muss die Relation ungelöst bleiben. Ein Korrektur-Overlay sollte nur die explizit benannte Relation versionieren und Originalpayload, Referenzen, Quelle und Prüfergebnis erhalten. Es darf keinen vollständigen Reimport voraussetzen und unterliegt derselben unveränderten Publisher-Konfliktprüfung.

### Speicheroptimierte Migration

Der aktuelle Pfad hält Feature-Payloads je Quell-Batch in `geo.source_feature` und kopiert vollständige Tags sowie Geometrien in `geo.release_feature`. Veröffentlichung prüft Konflikte vor der Materialisierung. Damit entstehen unabhängig voneinander Kosten durch Snapshot-Wiederholungen, Release-Wiederholungen, Indizes und Staging/WAL.

Die risikoarme Richtung ist eine additive Schattenmigration: immutable Payload-Tabelle mit eindeutiger Inhaltsversion, separater stabiler Feature-Identität, unveränderliche Batch-/Regions-Provenienz und kleine Release-Mitgliedschaftstabelle. Bestehende Tabellen und aktive Zeiger bleiben parallel lesbar; Umstellung passiert erst nach Zeilen-, Hash-, Geometrie- und Konfliktgleichheit auf einem begrenzten Ausschnitt. Die Migration muss in kleinen Transaktionen mit messbarem WAL-/Plattenbudget laufen und darf erst nach gesondertem Rollback-Plan den Leseweg wechseln. Es wurde hier keine Migration begonnen.

### Serverseitige Generalisierung / LOD

Ein einzelnes bestehendes Mainz-z16-Tile (`16/34269/22228`, aktiver RLP-Release, alle 8 Layer) wurde lesend mit `ST_SimplifyPreserveTopology` in EPSG:3857 untersucht. Vereinfachung erfolgte nur für Messung und GeoJSON-Bytes, vor dem Clipping.

| Toleranz | Features | Geometriebytes | Größenänderung | Max. Hausdorff-Abweichung | p95-Abweichung |
|---:|---:|---:|---:|---:|---:|
| 0 m | 332 | 60.019 B | Referenz | 0 m | 0 m |
| 2 m | 332 | 53.348 B | −11,1 % | 1,945 m | 1,627 m |
| 10 m | 331 | 46.192 B | −23,0 % | 26,786 m | 8,538 m |

Die Ein-Tile-Ausführung dauerte end-to-end 3.259 ms; SQL-only-Zeit wurde in diesem Lauf nicht separat erfasst. Zehn Meter verlieren mindestens ein Feature und können hohe lokale Abweichungen erzeugen. LOD ist daher nur als render-only, zoomabhängige Geometrieprojektion sinnvoll; Gameplay-, Routing- und Konfliktgeometrie bleibt exakt. Kleine Fixtures brauchen Tests für IDs, Geometrietypen, Dimensionsbeibehaltung, Feature-Verlust, Fehlergrenzen, Dichtelimit und deterministische Ergebnisse.

### HTTP-Kompression und Cache

Gegen den bestehenden Loopback-Service lieferte das Mainz-z16-Tile HTTP 200 mit 93.406 Body-Bytes und bereits heute `Cache-Control: public, max-age=31536000, immutable`. Trotz `Accept-Encoding: gzip` gab es weder `Content-Encoding` noch `Vary`. Derselbe Body ließ sich lokal mit gzip-Level 6 auf 12.708 B komprimieren (0,136 Verhältnis; 86,4 % weniger Übertragungsbytes). Das war eine lokale In-Memory-Kompression, keine Messung der Service-CPU.

Die Browser-Vorschau hat bereits einen 32er-LRU-Cache; versionierte HTTP-Kacheln sind dauerhaft browser-cachebar. Serverseitige Cache-Hit-Rate und Speicherbedarf wurden nicht gemessen. Erst ein begrenzter Test mit Release-ID plus z/x/y/Layer als Schlüssel, Byte-Limit und Eviction kann beurteilen, ob ein zusätzlicher Service-Cache sinnvoll ist. Kompression muss `Vary: Accept-Encoding` korrekt setzen und das 2-MiB-Vertragslimit weiterhin auf unkomprimiertes JSON anwenden.

### Connection Pooling

Zehn lokale `SELECT release_id FROM geo.active_release`-Transaktionen im Service-Container ergaben:

| Pfad | p50 | p95 / max |
|---|---:|---:|
| Verbindung pro Anfrage öffnen/schließen | 11,061 ms | 11,487 ms |
| Eine Verbindung seriell wiederverwenden | 0,833 ms | 1,589 ms |

Das sind Mikrobenchmarks ohne gleichzeitige Nutzer, Pool-Warteschlange oder Tile-SQL; `psycopg_pool` ist im Service-Image nicht installiert. Ein begrenzter Pool kann den Verbindungsaufwand reduzieren, aber die bisherige Tile-p50 von rund 104 ms macht die gemessene Einsparung alleine nicht zum Engpassnachweis. Ein Pool braucht feste Obergrenze, Checkout-Timeout, saubere Transaktions-/Rollback-Wiederverwendung und Abbruchtests.

### Viewportabhängiges Kachel-Streaming

Der bestehende Client fordert nach `moveend` Mittelpunkt plus acht Nachbarn an, bricht vorherige Requests ab, ignoriert veraltete Generationen und cached maximal 32 erfolgreiche Antworten. GEO-007s echte 1440×900-Mainz-Ansicht zeigte rechts einen schmalen nicht geladenen Randstreifen. Zielkacheln aus dem tatsächlichen Viewport-Polygon beziehungsweise dessen gepuffertem sichtbaren Bounds-Polygon beheben den gemessenen Fehler genauer als ein festes 3×3-Fenster. Ein Scheduler muss trotzdem gültige XYZ-Grenzen, begrenzte Parallelität/Queue, Priorität nahe Sichtmitte, Abort, Generationen und LRU beibehalten; Overzoom und unkontrolliertes Vorladen vermeiden.

### Deutschland- und Europa-Skalierung

Der gemessene Rheinland-Pfalz-Import des ca. 299,9-MB-Crops wuchs um 7,34 GB in der Ziel-DB. Eine naive lineare Multiplikation auf den vorhandenen 4,89-GB-Deutschland-PBF käme auf rund 120 GB pro Vollstand, noch vor Staging, WAL, parallelen Releases und Sicherheitsreserve. Diese Zahl ist ausdrücklich nur eine Warnung: Crop und Voll-PBF sind keine kontrollierte Dichteprobe, und die gemessene Payload-Deduplizierung könnte Snapshot-/Release-Kopien reduzieren. Die 5×5-km-Stichprobe reicht nicht für eine belastbare Hochrechnung. Für Europa liegt keine vorhandene länderübergreifende Messbasis vor; Zahlen ohne zusätzliche lokale PBFs oder abgeschlossene Stichproben wären erfunden. GEO-016 soll eine begrenzte Kapazitätsmethodik auf vorhandenen Daten festlegen, nicht neue Länder laden.

## Schlussfolgerungen und Folgeaufgaben

1. Zuerst eine additive, begrenzte Versionierungs-/Mitgliedschaftsprobe samt genauer Speicherbuchführung; kein Vollumbau oder Löschmigration.
2. Relation-Mitglieder anhand kompletter typisierter Referenzen auflösen. Unvollständigkeit bleibt ein harter Konflikt. Danach einzelne explizite Korrekturen als versionierte Overlays prüfen.
3. Render-LOD, HTTP-Kompression/Pool und Viewport-Scheduler sind getrennte, messbare Folgearbeiten; keine dieser Optimierungen verändert Konfliktregeln oder fachliche Geometrie.
4. Deutschland-/Europa-Prognosen erst nach gemessener Dichte, Duplikatquote, Indizes, TOAST, WAL, Staging und gewünschter Release-Aufbewahrung veröffentlichen.

Die daraus abgeleiteten kleinen Implementierungsaufgaben GEO-010 bis GEO-016 sind in `tasks/` geplant. Sie werden hier nicht gestartet.
