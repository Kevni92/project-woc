# GEO-007 — Getrennte Browser-Vorschau für Geo-Kacheln

**Status** IMPLEMENTIERT und abgenommen am 30.11.2026. **Abhängigkeit** [GEO-006](GEO-006-world-service.md). [Architektur](../docs/architecture/global-world.md)

## Ziel und Umfang

Die dynamische Geo-Bereitstellung im Browser anhand einer automatisch zum Kartenausschnitt nachgeladenen Vorschau prüfen. In-Scope sind eine lokale Vite-App und Browser-Tests. Out-of-Scope sind produktiver Spielrenderer, WASM-Worker, Spielstart, Navigation, World Studio und Basiskarten fremder Anbieter.

## Dateien und Implementierung

- `tools/geo/preview/{package.json,package-lock.json,index.html,vite.config.ts,tsconfig.json,playwright.config.ts,src/main.ts,src/world-client.ts,src/tiles.ts,src/style.css,tests/world-preview.spec.ts}` und `tools/geo/README.md`. TypeScript, vanilla HTML/CSS, MapLibre GL 6.20.0, Vite 8.4.0, Playwright 1.65.1. Keine Studio-Abhängigkeit. Vite bindet an Loopback und proxyt `/v1` unverändert zum lokalen World Service.
- Discovery läuft beim Start; die App fixiert die gelieferte `releaseId` für die Sitzung. Der aktive Rheinland-Pfalz-Release ist `a474fc9af85a5e2bf09aacfec1fed6ccf2adb11272139e70335c257a395ea847`, Datenstand `2026-11-29T21:21:19Z`. Mainz startet bei lon=8.2711, lat=49.9990, Zoom 15. URL-Parameter `lon,lat,zoom` wählen einen anderen Startpunkt. Die Quellenangabe aus Discovery bleibt am Kartenrand sichtbar.
- Bei `moveend` und Zoom lädt die App Mittelpunkt und gültige acht Nachbarkacheln der XYZ-Ebene `clamp(floor(zoom),10,18)`. X wird modulo 2^z umgebrochen; Y außerhalb des Rasters entfällt. Pro Kachel werden building, road, path und water angefragt. Kacheln erscheinen einzeln. Eine LRU-Map mit Schlüssel aus Release, Z/X/Y und Layern hält maximal 32 erfolgreiche `FeatureCollection`s. Antworten mit gleicher Feature-ID aus unterschiedlichen Kacheln bleiben als getrennte Fragmente enthalten. Vorherige Requests werden abgebrochen; eine Generation verwirft verspätete Antworten. `TILE_TOO_DENSE` fordert zum Hineinzoomen auf, andere Kachelfehler werden nach Bewegung erneut angefragt; gleichzeitige Fehlerklassen bleiben sichtbar.
- Playwright und Browser-Tests verwenden kleine lokale Fixtures im v1-HTTP-Shape. Der manuelle Lauf und die Screenshots verwenden den aktiven Rheinland-Pfalz-Release über den bestehenden Dienst. Keine Spielverbindung, keine Änderung der HTTP-Schnittstelle, der Spieleinstiegspunkte, Build-Abhängigkeiten oder des produktiven Three.js-Renderers.

## Tests und Abnahme

- [x] `npm run build`: TypeScript-Prüfung und Vite-Build erfolgreich. Vite meldet die MapLibre-JS-Datei als über 500 kB (1,08 MB unkomprimiert, rund 299 kB gzip); das ist eine Build-Warnung, kein Fehler.
- [x] `npm test`: 6 Playwright-Tests bestanden. Abgedeckt sind Zentrum, X-Umbruch, Y-Rand, Zoomgrenzen, Cache-Key und 32er-LRU-Grenze, Pan/Zoom mit neuen Anfragen, lokale Quellenangabe ohne externe Requests, `TILE_TOO_DENSE`, Wiederholung nach einem 503 sowie Verwerfen verzögerter alter Antworten.
- [x] GEO-Regression: `docker --context desktop-linux compose -f tools/geo/compose.yaml --profile tools run --rm test` lief mit 57 Tests erfolgreich (`OK`, 6 optionale GEO-003-Host-Importtests übersprungen). World-Service-, Datenbank-, Release- und Kacheltests waren enthalten.
- [x] Der Browser lud für jede reale Zoom-15-Ansicht Mittelpunkt plus acht Nachbarkacheln; alle 27 Antworten waren HTTP 200. Summen der gelieferten Kachelfragmente (gleiche IDs können über Nachbarkacheln mehrfach vorkommen):

| Ort | Gebäude | Straßen | Wege | Gewässer | Kacheln / Bytes gesamt |
|---|---:|---:|---:|---:|---:|
| Mainz | 6.323 | 2.478 | 3.777 | 26 | 9 / 3.716.524 |
| Haßloch | 10.025 | 775 | 312 | 19 | 9 / 2.986.171 |
| Daun | 1.908 | 630 | 365 | 27 | 9 / 832.233 |

- [x] Reale Zoom-10-Abfrage mit denselben vier Layern: `TILE_TOO_DENSE` trat in Mainz in 1/9, Haßloch in 2/9 und Daun in 1/9 Kacheln auf. Zusätzlich antworteten andere langsame Kacheln mit `503 WORLD_UNAVAILABLE`: Mainz 4/9, Haßloch 6/9 und Daun 8/9. Ein wiederholter Einzelabruf von Mainz `10/534/347` dauerte 3,10 bzw. 3,05 s. Das passt zum GEO-005-Statement-Limit von 3 s; der HTTP-Fehlervertrag legt die interne Ursache nicht offen. Das Dichtelimit bleibt 5.000 Kandidaten beziehungsweise 2 MiB unkomprimierte Antwort je Kachel; der Dienst kann bei langsamen Abfragen zusätzlich das 3-s-Statement-Limit erreichen.
- [x] Visuelle Prüfung: Gebäude, Straßen, Wege und Gewässer sind in allen drei Ansichten sichtbar. An den inneren Kachelübergängen ist bei Zoom 15 kein eindeutiger Straßen- oder Gewässerabriss aufgefallen. Bei 1440×900 bleibt in Mainz rechts ein schmaler Hintergrundstreifen außerhalb der geladenen 3×3-Kachelfläche sichtbar: die Kartenansicht reicht dort etwas weiter als der feste Nachbarschaftsradius. Screenshots dokumentieren den Befund:
  - [Mainz](../tools/geo/preview/screenshots/mainz.png)
  - [Haßloch](../tools/geo/preview/screenshots/hassloch.png)
  - [Daun](../tools/geo/preview/screenshots/daun.png)

Startbefehle und lokale URL stehen in [tools/geo/README.md](../tools/geo/README.md#separate-browser-vorschau-geo-007): `http://127.0.0.1:5173/`.
