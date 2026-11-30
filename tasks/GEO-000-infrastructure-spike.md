# GEO-000 — Global World Infrastructure & Import Spike

**Status** erledigt am 30.11.2026. **Basis** `ece283b20692d051b5fc392b0ad79d3ec0df4416` auf `main` und `origin/main`. Abhängigkeiten sind die bestehenden Weltpakete und ein lokales Linux-Container-Backend.

## Ziel und Umfang

Mit einem realen regionalen Datenimport klären, welche Geografie-, Topologie- und Performance-Eigenschaften ein PostGIS-basierter World Service voraussetzen kann. Rheinland-Pfalz ist die erste Importregion. In-Scope sind die lokale WOC-Umgebung, Datenbeschaffung, Flex-Import, Qualität und Benchmark, Breakwater als getrennte Datenbank-Fixture, Lizenz und technische Planung. Out-of-Scope sind produktive Implementierungen in Spiel, Controller, Protokoll und Studio sowie Veröffentlichung.

## Abnahme

- [x] Lokales `main` per Fast-Forward mit `origin/main` abgeglichen. Aktuelle Architektur, Entscheidungen und World-Studio-Verträge geprüft.
- [x] Windows und das Linux-Container-Backend geprüft, eigene Compose-Umgebung mit persistentem Volume gestartet und Images per Digest fixiert.
- [x] Rheinland-Pfalz-PBF von Geofabrik heruntergeladen. Anbieter-MD5, lokale SHA-256, Datum im PBF und Feed-Sequenz geprüft und dokumentiert.
- [x] Regionalen Flex-Import und Mengen, Dauer, Speicher, RAM, Datenqualität, Indizes und Abfragen von 500 m bis 20 km dokumentiert.
- [x] Deterministische Breakwater-Fixture per isolierter Datenbank mit identischem Geo-Anwendungsschema und bestehende native/WASM-Verträge geprüft.
- [x] Skalierungs-, Deduplizierungs-, Update-, Lizenz- und Persistenzgrenzen entworfen.
- [x] Ausführbare Folgeaufgaben in [Roadmap](../docs/roadmap.md#globale-geografie) und die Vorgabe samt Grenzen im [Entscheidungslog](../docs/decisions.md) erfasst.

## Ergebnis

Der Import erzeugte 5.858.351 Feature-Zeilen in PostgreSQL 17.11/PostGIS 3.6.4. osm2pgsql 2.3.0 benötigte 668 s. Zwei Breakwater-Seeds lieferten identische Fingerabdrücke. Beide Datenbanken behielten ihre Zeilenzahlen über einen Compose-Neustart hinweg. CTest 1/1, Vitest 39/39 und der vollständige Playwright-Lauf 31/31 waren erfolgreich.

Ergebnisse, lokale Befehle und Messgrenzen stehen im [Spike-Bericht](../docs/analysis/global-world-spike.md). Die [Architektur](../docs/architecture/global-world.md) ist die Spezifikation für separat beauftragte Folgearbeiten.
