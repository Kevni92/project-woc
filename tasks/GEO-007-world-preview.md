# GEO-007 — Getrennte Browser-Vorschau für Geo-Kacheln

**Status** geplant. **Abhängigkeit** [GEO-006](GEO-006-world-service.md). [Architektur](../docs/architecture/global-world.md)

## Ziel und Umfang

Die dynamische Geo-Bereitstellung im Browser anhand einer automatisch zum Kartenausschnitt nachgeladenen Vorschau prüfen. In-Scope sind eine lokale Vite-App und Browser-Tests. Out-of-Scope sind produktiver Spielrenderer, WASM-Worker, Spielstart, Navigation, World Studio und Basiskarten fremder Anbieter.

## Dateien und Implementierung

- `tools/geo/preview/{package.json,package-lock.json,index.html,vite.config.ts,tsconfig.json,src/main.ts,src/world-client.ts,src/tiles.ts,tests/world-preview.spec.ts}` und `tools/geo/README.md`. TypeScript, vanilla HTML/CSS, MapLibre GL 6.20.0, Vite 8.4.0, Playwright 1.65.1. Keine Studio-Abhängigkeit. Vite bindet an Loopback und proxyt `/v1` zum lokalen World Service.
- Lade Discovery beim Start, fixiere `releaseId` für die Sitzung. Initial Mainz lon=8.2711 lat=49.9990, Kartenzoom 15. Initialpunkt im Test über `lon,lat,zoom` als URL-Parameter änderbar. Zeige sichtbare Quellenangaben aus Discovery dauerhaft am Kartenrand. Hintergrundfarbfläche, Geometrie als GeoJSON-Quelle mit Fill/Line/Circle-Layern. Keine externen Tiles.
- Bei `moveend` und Zoom lade Mittelpunkt und acht Nachbarkacheln der XYZ-Ebene `clamp(floor(zoom),10,18)`. X modulo 2^z, Y außerhalb verwerfen. Fordere building, road, path, water an. Verwende `Map<requestKey, FeatureCollection>` mit zuletzt benutzten höchstens 32 erfolgreichen Kacheln. Key enthält Release, Z/X/Y und Layer. Alte Anfragen via AbortController abbrechen, Generation von Ergebnissen prüfen. Beiträge aus verschiedenen Kacheln mit derselben ID als getrennte Kachelfragmente behalten. Byte-Limit-Fehler zeigt einen Hinweis für höheren Zoom, andere Fehler erlauben Wiederholung nach Bewegung.
- Keine Datenverbindung zum Spiel. Keine Änderung an bestehenden Paketstart-Parametern, Build-Abhängigkeiten oder Artefakten des Spiels.

## Tests und Abnahme

- Rechenfälle Zentrum, x-Wrap, y-Grenzen, Zoomgrenzen, Cache-Key und alte verzögerte Antwort mit Testdaten abdecken. Playwright prüft nach Pan/Zoom andere Kachelanfragen, sichtbare Attribution und Reaktion auf `TILE_TOO_DENSE`.
- Ein manueller Lauf mit aktiver Rheinland-Pfalz-Region zeigt mindestens Straße, Gebäude und Wasser. Automatisierte Browser-Tests verwenden kleine lokale Fixtures und den World-Service-HTTP-Vertrag.
