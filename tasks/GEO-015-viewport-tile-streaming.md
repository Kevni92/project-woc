# GEO-015 — Viewportabhängiger Kachel-Scheduler

**Status: geplant.** Abhängigkeit: GEO-007, GEO-009-Messbericht.

## Ziel

Nur Kacheln laden, die den tatsächlichen sichtbaren Viewport einschließlich kleinem Puffer schneiden, und den in GEO-007 beobachteten rechten Rand bei 1440×900 schließen.

## Umfang

- Kachelmenge aus den aktuellen MapLibre-Viewport-Ecken/BBox ableiten; XYZ-Grenzen und Projektion beachten.
- Mittelpunktnahe Kacheln zuerst, begrenzte parallele Requests, Abort alter Viewports, Generation gegen verspätete Antworten.
- Bestehenden Release-Pin, Layerwahl, Attribution, 32er-LRU, `TILE_TOO_DENSE`-Verhalten und Fehlerwiederholung erhalten.
- Kein unbeschränktes Prefetching, keine zusätzlichen fachlichen Clientregeln und keine Rendererzustandsänderungen.

## Abnahmekriterien

- [ ] Alle tatsächlich sichtbaren Pixel werden in Mainz 1440×900 bei Zoom 15 durch geladene Kacheln abgedeckt.
- [ ] Testfälle decken Rotation, Zoomwechsel, X-Umbruch, Y-Rand und kleine/große Viewports ab.
- [ ] Requestzahl/Parallelität sind begrenzt; alte Generationen werden abgebrochen oder verworfen.
- [ ] Cache- und Retry-Verhalten aus GEO-007 bleibt durch Regressionstests erhalten.
- [ ] Browser-Netzwerk-Trace zeigt keine Requests für entfernte oder ungültige Kacheln.
