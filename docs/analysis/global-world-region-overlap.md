# GEO-008 — Abnahme und Speicher-Blocker

**Stand 30.11.2026:** Die Quellartefakte und synthetischen Vertragsfälle sind geprüft. Reale Importe, Release-Aktivierungen und die Grenzvorschau sind wegen des erwarteten SSD-Bedarfs blockiert. Es wurden keine bestehenden Releases, Volumes oder Secrets gelöscht oder ersetzt.

## Synchronisierung und Ausgangszustand

- `main` war nach `git fetch origin` mit `origin/main` synchron: `HEAD...origin/main` ergab `0 0` bei `4fbbbde`.
- `woc_geo_dev` enthielt den bestehenden Rheinland-Pfalz-Batch `c8ce146183ef4c3df1c464e0fb49e94fec02978272b32fb88e50447f0cf8eba8`; aktiv war Release `a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847` mit `data_as_of=2026-11-29T21:21:19Z`.
- Die vorgesehene Testdatenbank blieb nach den Tests beim Breakwater-Release `85b989b2a8b8dab6f8c14081121abf3a46011b06b98e05adac5187424774d244`. Synthetische GEO-008-Batches und -Releases wurden entfernt; es blieben keine `woc_geo_stage_*`-Datenbanken zurück.

## Geofabrik-Artefakte

Die Dateien wurden von den unten genannten Geofabrik-URLs in `D:\ProjectWOC\GEO-008-2026-11-30` geladen. Der Ordner liegt auf D:; die PBFs wurden nicht ins Repository übernommen. Provider-MD5 wurde gegen die jeweilige `.md5`-Datei und die lokal berechnete SHA-256 zusätzlich gegen ein GEO-003-Importmanifest geprüft.

| Region / Dateistand | `data_as_of` (UTC) | Sequenz | Bytes | Provider-MD5 | Lokale SHA-256 |
|---|---|---:|---:|---|---|
| Rheinland-Pfalz / 261128 | `2026-11-28T21:20:38Z` | 4978 | 277104852 | `cd9860a80cdf7241256b33a06cf6c13e` | `3dca060617a0ae2798b6038a8c87fc9c04f544deb1663df98e24bf1383aaac7c` |
| Saarland / 261128 | `2026-11-28T21:20:38Z` | 4978 | 55212356 | `dcf5111a9a28a5db0015abf6bd19c45a` | `f6694190c466bb159052e3583437c772a37a23280cada8774e5b7a0f1c6eba95` |
| Rheinland-Pfalz / 261129 | `2026-11-29T21:21:19Z` | 4979 | 277174648 | `24e8176ab6d8dfdd13df9a8350cc247c` | `3b044a6fd51d3f1a77d94ac1be5f33cee5664d26955e9203b33396d4beeaf83e` |
| Saarland / 261129 | `2026-11-29T21:21:19Z` | 4979 | 55227031 | `5f9ae551b3ac8584e524244df4a36e9d` | `4f8828ba99bd42c3b702a319fbcfaa4866ecc82682c5dee06ec936e02474050c` |

Quelle je Region: [Rheinland-Pfalz-Verzeichnis](https://download.geofabrik.de/europe/germany/rheinland-pfalz/) · [Saarland-Verzeichnis](https://download.geofabrik.de/europe/germany/saarland/). Die Header beider Regionen stimmen pro Stichtag exakt in UTC-Zeitstempel und Sequenz überein; die Replikations-URLs sind regionsspezifisch.

Alle vier PBFs bestanden `import_region.verify_pbf`: Größe, SHA-256, Manifestfelder, Headerzeit, Sequenz und Feed-URL stimmen. Neue Manifeste sind [Rheinland-Pfalz 261128](../../tools/geo/import/manifests/rheinland-pfalz-2026-11-28.json), [Saarland 261128](../../tools/geo/import/manifests/saarland-2026-11-28.json) und [Saarland 261129](../../tools/geo/import/manifests/saarland-2026-11-29.json). Das bestehende [Rheinland-Pfalz-Manifest 261129](../../tools/geo/import/manifests/rheinland-pfalz-2026-11-29.json) enthält dieselbe SHA-256, Größe und denselben Header wie das datierte Downloadartefakt. Seine `sourceUrl` und unveränderliche Batch-Metadaten wurden nicht geändert; der bestehende Batch kann für den späteren Doppel-Release wiederverwendet werden.

Die parallelen Downloads dauerten je Datei 101,384 s (Rheinland-Pfalz 261128), 101,384 s (Rheinland-Pfalz 261129), 18,854 s (Saarland 261128) und 48,388 s (Saarland 261129). Zusammen umfassen die PBFs 664718887 Byte. D: hatte vorab 88087433216 Byte frei und danach 87422701568 Byte.

## SSD-Bedarf

Vor Downloads und Importen waren auf der SSD C: `25725407232` Byte frei. Die vier PBFs liegen ausschließlich auf D:; sie haben den freien SSD-Platz daher nicht nennenswert belegt. Das bestehende Volume `woc-geo_pgdata` belegt 13,12 GB, `woc_geo_dev` selbst 12051019443 Byte. Die frühere GEO-003-Messung weist für einen RLP-Import eine Ziel-DB von 6697776819 Byte und für den RLP-Einzelrelease `geo.release_feature` einschließlich Indizes/TOAST 5352734720 Byte aus.

Für den angeforderten Ablauf sind gegenüber dem vorhandenen Stand voraussichtlich drei neue Batch-Projektionen nötig (RLP 261128, Saarland 261128 und Saarland 261129) sowie drei zusätzliche materialisierte Releases (RLP allein 261128, beide Regionen 261128 und beide Regionen 261129). Eine Kapazitätsplanung anhand der gemessenen RLP-Größen und der realen PBF-Byteverhältnisse ergibt:

| Zusätzlicher Inhalt | Geschätzte Bytes |
|---|---:|
| RLP-Batch 261128 | 6696090236 |
| Saarland-Batch 261128 | 1334176992 |
| Saarland-Batch 261129 | 1334531606 |
| RLP-Einzelrelease 261128 | 5351386835 |
| Doppel-Release 261128 | 6417635488 |
| Doppel-Release 261129 | 6419266773 |
| **Geschätzter dauerhafter Zusatzbedarf** | **27553087930** |

Die Saarland- und Doppelrelease-Werte sind Hochrechnungen aus PBF-Byteverhältnissen, keine Messwerte aus einem Import. Sie liegen bereits rund 1,83 GB über dem vorab freien SSD-Platz; WAL, temporäre SQL-Dateien und der osm2pgsql-Stagingbestand sind darin nicht enthalten. Als zusätzliche Referenz ließ der vorangegangene RLP-Import während der Promotion 6178166451 Byte Staging-DB neben der Ziel-DB liegen. Der erwartete Bedarf passt damit nicht auf C:. `woc_geo_pgdata` und andere Volumes wurden nicht entfernt oder verschoben, um Platz zu schaffen.

## Nicht ausgeführte reale Abnahme

- Es wurde keiner der drei neuen Batches in `woc_geo_dev` importiert. GEO-008-Importdauer und tatsächlicher Spitzenverbrauch: **nicht gemessen**. Der vorherige GEO-003-RLP-Lauf mit anderem Stand dauerte 26 min 10 s Ende-zu-Ende; das ist nur ein Vergleichswert.
- Es wurden keine GEO-008-Releases erstellt oder aktiviert. GEO-008-Release-Dauer und reale gemeinsame Feature-IDs: **nicht gemessen**. Es gibt daher auch keine reale Konfliktzahl. Der aktive RLP-Release blieb unverändert.
- Der bestehende HTTP-Endpunkt lieferte am Grenzmittelpunkt `7.30° E, 49.48° N` aus dem aktiven RLP-Release `a474…` eine Kachel mit einem Road-Feature. Eine Saarland-Überlappung lässt sich ohne Doppel-Release nicht visuell prüfen; die echte Grenzvorschau ist **nicht abgenommen**.
- Der synthetische Integrationstest prüft denselben Publisher-Vertrag in `woc_geo_test`: eine gemeinsame Way-ID erscheint in RLP-Einzel- und Doppelrelease genau einmal, die ID bleibt beim Ersetzen erhalten, Wegreferenzen bleiben geordnet, beidseitiger Wegfall entfernt die ID im neueren Release, ein Tagkonflikt nennt beide Regionen und erhält den aktiven Release, ein alter versionierter HTTP-Release bleibt abfragbar und kann reaktiviert werden.

## Ausgeführte Tests

- `docker ... compose --profile tools run --rm test`: 58 Tests, 52 bestanden, 6 GEO-003-Hosttests erwartungsgemäß übersprungen.
- GEO-003-Hostintegration mit dem Import-Virtualenv: 7/7 bestanden.
- `npm run build -- --outDir D:/ProjectWOC/GEO-008-2026-11-30/preview-dist`: erfolgreich.
- `npm test -- --output=D:/ProjectWOC/GEO-008-2026-11-30/preview-test-results`: 6/6 Playwright-Fixturetests bestanden.

Die Laufzeiten und echten Konfliktbefunde für Datenbankimport, Release-Wechsel und Grenzvorschau bleiben offen, bis auf C: genügend freier Speicher bereitsteht.
