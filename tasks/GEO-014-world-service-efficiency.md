# GEO-014 — HTTP-Kompression und begrenzter Connection Pool

**Status: geplant.** Abhängigkeiten: GEO-006, GEO-009.

## Ziel

Unkomprimierte Kachelübertragung reduzieren und Verbindungsaufbau amortisieren, ohne Cache-, Fehler- oder Read-Only-Verträge zu verändern.

## Umfang

- HTTP-Gzip für GeoJSON-Kacheln, `Vary: Accept-Encoding`; das 2-MiB-Limit gilt weiterhin für unkomprimiertes JSON.
- Endliches DB-Poollimit, Checkout-Timeout, korrektes Rollback/Reset bei Wiederverwendung und sauberes Shutdown.
- Bestehende `Cache-Control`-Regeln und Browser-32er-LRU beibehalten. Zusätzlichen Servercache nur aufnehmen, wenn eine begrenzte Hit-/Speichermessung Nutzen zeigt; Schlüssel müssen Release, z/x/y und Layer einschließen.
- Loopback-Benchmark mit Mainz z16 und z10-Wasser, begrenzter Parallelität und maximalen Antwortbytes.

## Abnahmekriterien

- [ ] Identische semantische GeoJSON-Daten für identity/gzip; korrekte `Content-Encoding`-/`Vary`-Header.
- [ ] Grenztest beweist, dass gzip das unkomprimierte 2-MiB-Limit nicht umgeht.
- [ ] Pool bleibt innerhalb expliziter Obergrenze; Timeout, Fehler, Cancellation und Verbindungswiederverwendung getestet.
- [ ] Keine Leserolle erhält Schreibrechte; Versionierte Tiles bleiben korrekt cachebar, Discovery/Fehler nicht.
- [ ] Latenz, CPU, RSS, Pool-Wartezeit und komprimierte/unkomprimierte Bytes werden gegenüber Baseline gemessen.
