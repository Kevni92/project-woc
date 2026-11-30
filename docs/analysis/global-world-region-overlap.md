# GEO-008 — Abnahmebericht: Regionsüberlappung

**Stand 30.11.2026:** Quellen, vier zugeschnittene PBFs, Manifeste und Importe sind geprüft. Der Publisher hat die realen Konflikte korrekt abgewiesen. Ein konfliktfreier Doppel-Release und dessen Kartenvorschau sind blockiert: Die zwei Quellstände enthalten insgesamt fünf widersprüchliche Route-Geometrien; eine fachlich vollständige Korrektur mit erneuten Importen und Releases überschreitet bereits ohne temporären Speicher den freien Platz auf C:. Es wurden keine bestehenden Daten, Releases, Volumes oder Secrets gelöscht oder ersetzt.

## Synchronisierung und Zustand

- Vor Beginn wurde main mit origin/main abgeglichen. Beide zeigten auf 5a6d2ed66d5a13a4900af73531af0b4a9376bf63 (test(geo): prepare GEO-008 region overlap).
- Zu Beginn war in woc_geo_dev der Rheinland-Pfalz-Release a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847 aktiv, Stand 2026-11-29T21:21:19Z.
- Am Ende blieb derselbe Release aktiv. Der erfolgreiche Rheinland-Pfalz-Einzelrelease für den 28.11. und beide vorangegangenen Konfliktabbrüche sind nachvollziehbar dokumentiert. Fehlgeschlagene Veröffentlichungen hinterließen weder Release noch Aktivzeigeränderung.
- Die vier Deutschland-Crops wurden als neue, unveränderliche Import-Batches erhalten. Auch die zuvor vorhandenen regionalen Batches und der Rheinland-Pfalz-Release vom 28.11. blieben erhalten. Nach den Imports gab es keine zurückgelassene woc_geo_stage_*-Datenbank.

## Geofabrik-Quellen und Prüfsummen

Zuerst wurden die offiziellen Rheinland-Pfalz- und Saarland-PBFs für zwei gemeinsam datierte Stände geladen und einschließlich Anbieter-MD5 und Header geprüft. Als die regionalen Dateien beim gemeinsamen Release kollidierten, wurden die vier positiven Vergleichsartefakte aus zwei Deutschland-Snapshots derselben Geofabrik-Quelle erzeugt.

| Regionalquelle | Datenstand UTC | Sequenz | Bytes | Anbieter-MD5 | Lokale SHA-256 | Download |
|---|---|---:|---:|---|---|---:|
| Rheinland-Pfalz 261128 | 2026-11-28 21:20:38 | 4978 | 277104852 | cd9860a80cdf7241256b33a06cf6c13e | 3dca060617a0ae2798b6038a8c87fc9c04f544deb1663df98e24bf1383aaac7c | 101,384 ms |
| Saarland 261128 | 2026-11-28 21:20:38 | 4978 | 55212356 | dcf5111a9a28a5db0015abf6bd19c45a | f6694190c466bb159052e3583437c772a37a23280cada8774e5b7a0f1c6eba95 | 18,854 ms |
| Rheinland-Pfalz 261129 | 2026-11-29 21:21:19 | 4979 | 277174648 | 24e8176ab6d8dfdd13df9a8350cc247c | 3b044a6fd51d3f1a77d94ac1be5f33cee5664d26955e9203b33396d4beeaf83e | 101,384 ms |
| Saarland 261129 | 2026-11-29 21:21:19 | 4979 | 55227031 | 5f9ae551b3ac8584e524244df4a36e9d | 4f8828ba99bd42c3b702a319fbcfaa4866ecc82682c5dee06ec936e02474050c | 48,388 ms |

Die regionalen Replikations-URLs sind je Bundesland verschieden; Zeitstempel und Sequenz stimmen pro Datum überein. Die Anbieter-MD5-Werte wurden gegen die Geofabrik-.md5-Dateien geprüft. Für diese Dateien waren die regionalen Manifeste bereits vorhanden oder wurden im Arbeitsstand ergänzt.

| Gemeinsamer Deutschland-Snapshot | Datenstand UTC | Sequenz | Bytes | Anbieter-MD5 | Lokale SHA-256 | Download |
|---|---|---:|---:|---|---|---:|
| [germany-261128.osm.pbf](https://download.geofabrik.de/europe/germany/germany-261128.osm.pbf) | 2026-11-28 21:20:38 | 4983 | 4892948708 | ac012068cbbdf1220734080f8ab20305 | 753b937b1c622aaca3ff4f1276353807044531808f560e0c464fcace8a39539f | 2,301,567 ms |
| [germany-261129.osm.pbf](https://download.geofabrik.de/europe/germany/germany-261129.osm.pbf) | 2026-11-29 21:21:19 | 4984 | 4893680620 | b77772d456a56ac9cf76e7a53c76ead8 | 2ce628e6a2a72f67af0e6928cc7359086bb4e8689aa782e42cedac67671d48b2 | 2,256,132 ms |

Die beiden Quell-PBFs nennen dieselbe Geofabrik-Replikations-URL für Deutschland. Für jeden Crop wurden Größe, lokale SHA-256 und Replikationswerte erneut mit import_region.verify_pbf gegen sein Manifest geprüft; alle vier Aufrufe waren erfolgreich. Die Manifeste stehen in [Rheinland-Pfalz 261128](../../tools/geo/import/manifests/rheinland-pfalz-2026-11-28-germany-crop.json), [Saarland 261128](../../tools/geo/import/manifests/saarland-2026-11-28-germany-crop.json), [Rheinland-Pfalz 261129](../../tools/geo/import/manifests/rheinland-pfalz-2026-11-29-germany-crop.json) und [Saarland 261129](../../tools/geo/import/manifests/saarland-2026-11-29-germany-crop.json).

## Zuschnitt und Import

Die Auswahlpolygone liegen unter D:/ProjectWOC/GEO-008-2026-11-30; ihre SHA-256-Werte sind Rheinland-Pfalz 8222bacc71e3869cec661a457452c8c311a42a1afa0979d561ba6dc0ca8b4c9e und Saarland 8040526158183567be67d876d9a3a88d21b82aeb0913d54d66c2cd2eae75fa03. Der Zuschnitt lief mit osmium-tool 1.15.0, Strategie smart und den ausgewählten Relationstypen multipolygon,route.

| Datenstand / Region | Crop-Bytes | Crop-SHA-256 | Zuschnittdauer | Max. RAM |
|---|---:|---|---:|---:|
| 261128 Rheinland-Pfalz | 299831481 | 83eec46915685491edc92afbcb1c7fc2094d50d1b135ef54dbdab6c2ca761343 | 541,116 ms | 4,768 MB |
| 261128 Saarland | 62555889 | b750ffa8adbd2fd75122c937bb815d76b8a56ea018cac2c9bfea02bc745242ef | 319,258 ms | 4,756 MB |
| 261129 Rheinland-Pfalz | 299853572 | 2c914d761ad6c059d77f94d75c84e448264b49abe84c4b6be8e9b25e572515b5 | 323,431 ms | 4,796 MB |
| 261129 Saarland | 62567105 | c3d790e7a0b5f7564a3a722dcf0fda88e029bff62a2749e66b85350d76c6c2e8 | 351,540 ms | 4,764 MB |

Alle vier Crops wurden durch die unveränderte GEO-003-Import-CLI übernommen. Es gab keine doppelten oder ungültigen Flex-Zeilen; ausschließlich NULL-Geometrien wurden wie vorgesehen gezählt und ausgeschlossen.

| Datenstand / Region | Batch-ID | Übernommene Features | Geometrieausschlüsse | osm2pgsql / Pipeline / Host | Ziel-DB-Zuwachs | Staging-DB |
|---|---|---:|---:|---:|---:|---:|
| 261128 Rheinland-Pfalz | ac6e190cda0b7c86f1cb23e30981e862a0946a9e7a8328218fa366deb714ce23 | 6100825 | 69 | 378,811 / 1,293,546 / 1,296,952 ms | 7,342,145,536 B | 6,666,131,123 B |
| 261128 Saarland | 1ce40d31977d74150576b8603a2f03224151802257ca9af01ef0ce8bf34b81bb | 1366192 | 14 | 58,719 / 240,469 / 246,274 ms | 1,512,603,648 B | 1,433,171,635 B |
| 261129 Rheinland-Pfalz | eb61bb2233da1a827de158b1e708b317032b445cafca6765e779a9b953776905 | 6102523 | 71 | 481,562 / 1,411,640 / 1,415,087 ms | 7,340,146,688 B | 6,667,384,499 B |
| 261129 Saarland | 740af2f39d88fc40197ae2bdf42ee4e0ca891b519df6eeb61c44c27af265aa7b | 1366359 | 14 | 52,640 / 245,703 / 255,442 ms | 1,512,013,824 B | 1,433,253,555 B |

Die Staging-Datenbanken wurden nach jeder erfolgreichen Promotion entfernt. Die vier Imports vergrößerten die Ziel-Datenbank zusammen um **17,706,909,696 Byte**. Der größte gemessene temporäre Staging-Bestand war **6,667,384,499 Byte**.

Auch die ursprünglichen Regional-PBFs wurden direkt über dieselbe CLI importiert. Rheinland-Pfalz 261129 war bereits vorhanden und wurde nicht erneut importiert.

| Regional-PBF | Übernommene Features | osm2pgsql-Dauer | Pipeline-Dauer |
|---|---:|---:|---:|
| Rheinland-Pfalz 261128 | 5856274 | 968,359 ms | 1,620,015 ms |
| Saarland 261128 | 1290187 | 60,593 ms | 182,218 ms |
| Saarland 261129 | 1290330 | 50,890 ms | 177,703 ms |

Die erste gemeinsame Veröffentlichung dieser Regional-Batches wurde beim Feature osm/R/10038796/transport abgewiesen. Der vorhandene Rheinland-Pfalz-261129-Batch ist c8ce146183ef4c3df1c464e0fb49e94fec02978272b32fb88e50447f0cf8eba8.

## Deduplizierung, Identität und reale Konflikte

Für die beiden Deutschland-Crop-Paare wurden gleiche Quell-IDs, Tags und kanonische Geometrien mit derselben EWKB-Regel wie im Publisher verglichen. Der Datenbankvergleich dauerte für 261128 **456,697 ms** und für 261129 **45,576 ms**.

| Stand | Features RLP | Features Saarland | Gemeinsame Feature-IDs | Tagkonflikte | Geometriekonflikte |
|---|---:|---:|---:|---:|---:|
| 261128 | 6100825 | 1366192 | 103307 | 0 | 3 |
| 261129 | 6102523 | 1366359 | 103346 | 0 | 2 |

Der gemeinsame ID-Schlüssel bleibt osm/<Typ>/<OSM-ID>/<Layer>. Die gemeinsamen IDs sind damit stabil, aber drei beziehungsweise zwei gleiche Feature-IDs haben zwischen den Regionen unterschiedliche Geometrien. Die Tags und geordneten Relationen-Mitgliedslisten dieser Fälle stimmen überein; die extrahierten Mitgliedswege sind unvollständig oder unterscheiden sich. Der unveränderte Publisher muss sie deshalb ablehnen.

| Datenstand | Konflikt-ID | RLP-Geometrie: Punkte/Teile, MD5 der kanonischen EWKB | Saarland-Geometrie: Punkte/Teile, MD5 der kanonischen EWKB |
|---|---|---|---|
| 261128 | osm/R/1112251/transport | 8 / 3, ad982b0a0351076fa1947d45e42ac8c2 | 31 / 10, d027e873c89a3fc1feaf20fdc3eccb5d |
| 261128 und 261129 | osm/R/406527/transport | 5876 / 541, 9806348500b090882dc2b2b43ed569bf | 843 / 100, 3aea5150fd61cd53ffa4dd8bc78ee656 |
| 261128 und 261129 | osm/R/5664524/transport | 57 / 14, 67ae18840e658f29050b16abe8048fb6 | 65 / 15, 96aeee317ce8ff4eaae44688f0e9c03b |

Bei Relation 1112251 sind in beiden Crops dieselben 15 Mitglieder und zehn Way-Mitglieder verzeichnet. Im Rheinland-Pfalz-Batch stehen jedoch nur drei dieser zehn Wege zur Geometrieauflösung bereit; im Saarland-Batch sind alle zehn vorhanden. Die beiden anderen Konflikte weisen ebenfalls unterschiedliche Teilmengen von Mitgliedswegen auf. Damit ist der konkrete Konflikt reproduzierbar; ein Weglassen der Saarland-Features würde die unvollständige Rheinland-Pfalz-Geometrie als scheinbar kanonisch festschreiben und wurde nicht vorgenommen.

### Grenzfenster und stabile Way-Referenzen

Das Fenster ist ein Quadrat mit **20 km Seitenlänge** um 7,30° Ost / 49,48° Nord, im EPSG:25832 erzeugt und für den Featurevergleich nach WGS84 transformiert. Die Zahlen unten wurden auf den vier importierten Batches berechnet, nicht auf einem noch nicht existierenden Doppel-Release. Beide Stände lieferten dieselben Fensterwerte; dort gab es keine Tag- oder Geometriekonflikte.

| Layer | RLP-Zeilen je Stand | Saarland-Zeilen je Stand | Gemeinsame IDs je Stand |
|---|---:|---:|---:|
| address | 16542 | 13250 | 157 |
| building | 33475 | 27504 | 464 |
| landuse | 6246 | 2901 | 457 |
| path | 5012 | 4440 | 1283 |
| poi | 2938 | 3356 | 139 |
| road | 5621 | 5145 | 1976 |
| transport | 2221 | 1917 | 824 |
| water | 438 | 354 | 55 |
| **Summe gemeinsamer IDs** |  |  | **5355** |

Der Query-Lauf für Counts und gemeinsame Fenster-IDs dauerte **6,519 ms**; der separate Konfliktvergleich im Fenster dauerte **4,045 ms**. Als stabile Beispiel-ID wurde osm/W/1001174644/road gefunden. Ihre zwei geordneten Knotenreferenzen lauten 1558249780, 9241312950; Tags, Geometrie-EWKB und Referenzfolge stimmen in beiden Regionen und über beide Datenstände überein. Das belegt stabile Quellidentität auf Batch-Ebene. Die Materialisierung dieser IDs in einem echten Doppel-Release konnte wegen des Konflikts nicht gemessen werden.

## Release-Wechsel, HTTP und Kartenvorschau

| Vorgang | Ergebnis | Dauer / Zeilen |
|---|---|---|
| Rheinland-Pfalz allein, Stand 261128 | Release e54dfbb2d62a6a0b7826d784d658948b35990668070fb65993575bd88742257a erstellt und aktiviert | 5856274 Zeilen; Erstellungsdauer in der CLI-Aufzeichnung nicht separat erhalten |
| Rückkehr zum bestehenden Rheinland-Pfalz-Release 261129 | a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847 wieder aktiviert | 56,078 ms; 5858267 materialisierte Zeilen |
| Doppelrelease aus ursprünglichen Regional-PBFs | Konflikt osm/R/10038796/transport, Transaktion zurückgerollt | kein Release, keine Aktivierung |
| Doppelrelease der Crops für 261128 | Konflikt osm/R/1112251/transport, Transaktion zurückgerollt | 112,486 ms; kein Release, keine Aktivierung |
| Doppelrelease der Crops für 261129 | wegen zweier bereits nachgewiesener Geometriekonflikte nicht gestartet | kein Release, keine Aktivierung |

Nach dem Wechsel blieb der alte versionierte Rheinland-Pfalz-HTTP-Release abfragbar: Die Kachelantworten waren HTTP 200; gemessene Antwortzeiten waren 224 ms und 133 ms. Die vorhandene Browser-Vorschau ließ sich produktiv bauen; ihre sechs Playwright-Fixturetests bestanden. Die visuelle Saarland-Grenzabnahme ist **offen**, weil kein konfliktfreier gemeinsamer Release existiert. Dafür wurde kein Screenshot als erfolgreiche Grenzvorschau ausgegeben.

## SSD-Bedarf und konkreter Blocker

| Messpunkt | C: frei | D: frei |
|---|---:|---:|
| Vor den Crop-Imports | 49,311,956,992 B (45,93 GiB) | 76,909,260,800 B (71,63 GiB) |
| Nach Imports und Tests, aktuell | 30,484,119,552 B (28,39 GiB) | 76,909,260,800 B (71,63 GiB) |

Das persistente Docker-Volume woc-geo_pgdata belegt aktuell **45,51 GB**; pg_database_size(woc_geo_dev) beträgt **44,352,665,267 Byte**. Die vier erfolgreichen Crop-Imports kosteten zusammen 17,706,909,696 Byte Ziel-DB-Speicher. Für vier vollständige korrigierte Crop-Batches ist auf Basis dieser Messung erneut mit rund 17,71 GB zu planen. Die zwei deduplizierten Doppel-Releases hätten zusammen voraussichtlich 14,729,246 Zeilen. Aus den vorhandenen 11,714,541 Release-Zeilen und der gemessenen Größe der Release-Tabelle einschließlich Indizes ergibt sich dafür eine Schätzung von rund **13,44 GB**.

Damit beträgt der geschätzte **dauerhafte Zusatzbedarf 31,15 GB**. C: hat aktuell nur **30,48 GB** frei: Schon die dauerhafte Hochrechnung übersteigt den freien Platz um rund **0,67 GB**. Ausgehend vom aktuellen Datenbank-Volume mit 45,51 GB würde es für die zwei neuen Releases auf ungefähr **76,66 GB** anwachsen. WAL, temporäre SQL-Dateien und Sicherheitsreserve sind darin nicht enthalten; die erneuten Imports benötigen außerdem ein temporäres Staging-DB neben der Ziel-DB (bisher bis 6,67 GB gemessen). Die tatsächliche Spitze wäre höher und nicht sicher ausführbar. Die vollständigen Deutschland-PBFs, Regionspolygone und Crop-Artefakte liegen auf D:. Es wurden keine vorhandenen Daten, Releases, Volumes oder Secrets gelöscht, verschoben oder verkleinert.

## Tests und verbleibende Abnahme

- Compose-Akzeptanz-/Regressionstests: **58 Tests, 52 bestanden, 6 vorgesehene GEO-003-Hosttests übersprungen**.
- GEO-003-Hostintegration separat: **7/7 bestanden**.
- Vorschau-Build: erfolgreich, Ausgabe nach D:. Vite meldete nur den bestehenden Chunkgrößenhinweis.
- Vorschau-Playwright-Fixturetests: **6/6 bestanden**.
- Der Publisher-Konfliktvertrag blieb unverändert. Der synthetische GEO-008-Test bestätigt Deduplizierung genau einmal, stabile IDs und Way-Node-Referenzen, Wegfall im neueren Stand, Konflikt-Rollback, alten versionierten HTTP-Erfolg und Reaktivierung.

Offen bleiben der vollständige Relation-member-Zuschnitt ohne widersprüchliche Geometrien, die zwei erfolgreichen realen Doppel-Releases mit gemessener Materialisierung, die release-basierte 20-km-Abfrage und der visuelle Grenztest in der bestehenden Vorschau. Die Imports werden erst nach ausreichendem SSD-Speicher fortgesetzt; bestehende Daten bleiben dabei erhalten.
