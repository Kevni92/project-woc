# GEO-013 — Render-only LOD und geometrische Generalisierung

**Status: geplant.** Abhängigkeit: GEO-009-Messbericht.

## Ziel

Dichte GeoJSON-Kacheln durch zoomabhängige Geometrievereinfachung für die Darstellung verkleinern, ohne fachliche, Routing- oder Release-Geometrien zu verändern.

## Umfang

- Serverseitige Projektion auf Basis einer expliziten Zoom-/Pixel-Toleranz-Tabelle; Toleranz metrisch in EPSG:3857 ableiten.
- Generalisierung vor dem Kachelschnitt nur im Read-Model ausführen.
- Keine Änderungen an Kandidatenlimit, 2-MiB-Unkomprimiert-Limit, 3-s-Limit, IDs oder Konfliktprüfung.
- Fixtures: Mainz z16 und kleine isolierte Polygon-/Linien-/Punktfälle. Mit realen Daten nur eine Tile-Stichprobe.

## Abnahmekriterien

- [ ] Source-/Release-Geometrien und Routingreferenzen sind bytegleich vor und nach Read-Requests.
- [ ] Zoom-abhängige Toleranz ist deterministisch; IDs und Dimensionen bleiben erhalten.
- [ ] Gemessener Featureverlust und Hausdorff-Fehler liegen innerhalb festgelegter Grenzen; andernfalls wird die Tile-Anfrage weiter abgelehnt.
- [ ] Einzelne kleine Features und Topologie werden mit konkreten Regressionstests abgedeckt.
- [ ] JSON-Größe, Abweichung und Laufzeit für ungeglättete und generalisierte Anfrage sind dokumentiert.
