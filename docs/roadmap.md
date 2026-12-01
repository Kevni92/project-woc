# Roadmap
Status 01.12.2026: P0-001, P0-002, P1-001, P1-004, P1-005, P1-006, P1-007, P1-008 sowie GEO-001 bis GEO-007 sind implementiert und laut Aufgabenprotokollen getestet. GEO-004 hat Breakwater in `woc_geo_test` und den verifizierten Rheinland-Pfalz-Batch in `woc_geo_dev` als getrennte aktive Releases veröffentlicht. GEO-005 liefert begrenzte deterministische GeoJSON-Kacheln; Mainz, Haßloch und Daun wurden auf fünf Zoomstufen gemessen. GEO-006 stellt das Read-Model über einen Compose-Loopback-Dienst bereit; HTTP-Messungen und niedrige Zoomstufen sind im Abnahmebericht festgehalten. GEO-007 ergänzt die getrennte Browser-Vorschau mit Kachelstreaming, 32er-LRU-Cache und sichtbarer Attribution; Screenshots, Zoom-15-Layerzahlen, Zoom-10-Limits und Randbefund stehen im [Abnahmebericht](../tasks/GEO-007-world-preview.md). P1-002 Abschnitt 3 (Protokoll v5 und Clientprojektionen) ist umgesetzt; der World-Studio-Inspector bleibt offen. GEO-009 ist als begrenzter Architektur-Spike dokumentiert. Weitere Aufgaben sind geplant.

| ID | Ziel | Abnahmekriterium | Status |
|---|---|---|---|
| [P0-001](../tasks/P0-001-map-prototype.md) | Interaktive Karte | Teststadt, Zoom 2D/3D, Pan, Ortsdetails | erledigt |
| [P0-002](../tasks/P0-002-dual-runtime.md) | Dual Runtime | C++-Core nativ/WASM, gemeinsamer Vertrag, Character-Leases | erledigt |
| [P1-001](../tasks/P1-001-movement.md) | Wege/Reisen | Graph, Routenvorschau, Fußreise/Ankunft | erledigt |
| [P1-004](../tasks/P1-004-map-visual-upgrade.md) | Weltkarte 2.0 | Fullscreen-HUD, Rotation, Visualformat, Gebäude/Küste/Straßen | erledigt |
| [P1-005](../tasks/P1-005-world-package-loader.md) | Kartenpakete | Breakwater und Cove ohne Neubuild nativ/WASM/Browser | erledigt |
| [P1-006](../tasks/P1-006-osm-world-importer.md) | Geodatenimport | Offline-OSM, City-v3, Natural/Island; 1×1 und 5×5 km gemessen, dichter Ausschnitt am Byte-Limit | erledigt |
| [P1-007](../tasks/P1-007-world-studio.md) | World Studio Karteneditor | Auswahl, Import, Vorschau, validierter Export und Spielstart | erledigt |
| [P1-008](../tasks/P1-008-realtime-clock-motion.md) | Echtzeit und flüssige Bewegung | 1×-Uhr, Debug-Faktor, kontinuierliche Marker entlang Hostroute, native/WASM-Parität | erledigt |
| [P1-002](../tasks/P1-002-character-routines.md) | Bewohner und Tagespläne | Datengetriebene Residents, Home/Job/Routine, Arbeit/Heimkehr; erster passender Inspector | in Arbeit; Daten, Loader, C++-Scheduler, Protokoll v5 und Clientprojektionen implementiert; Inspector offen |
| [P1-003](../tasks/P1-003-npc-behavior.md) | NPC-Verhalten | Einfache Entscheidungen, Ambient-Population, Messung; gemeinsame Actions | geplant |
| P2.1 | Erster spielbarer Auftrag | Ort/Item/Activity, Kuriermission, Einkommen, Speichern/Laden; erste Content-Editoren | geplant |
| P2.2 | Spielbarer Alltag | Shop, Essen/Trinken/Schlaf/Hygiene, einfacher wiederkehrender Lieferjob, erstes Reiseevent mit Timeout-Fallback | geplant |
| P3 | Besitz und Charakterentwicklung | Fahrzeuge/Fahrten, Immobilien, Jobs/Handel, Beziehungen, Attribute/Skills und passende Editoren | später |
| P4 | Crime-RPG-Spielbreite | Abstrakte Konflikte, fiktiver illegaler Handel/Diebstahl, Rennen, Glücksspiel/Freizeit, Utility AI, Mission-/Event-/Dialoggraphen und Minispiele | später |
| P5 | Öffentlicher Multiplayer | Auth, Rechte, Reconnect, Sicherheit, Hosting/Skalierung | zurückgestellt |
| später | Erweiterungen | Modulare 3D-Charaktere/Kleidung, komplexe Wirtschaft; Aktienhandel weit nach dem Kernspiel | zurückgestellt |

Reihenfolge: P1-007 → P1-008 → P1-002 → P1-003 → P2.1 → P2.2. Task-IDs sind nicht chronologisch. P2.1 ist der erste echte RPG-Loop (Auftrag, Reise, Übergabe, Einkommen), P2.2 baut einen wiederholbaren Lebens-/Arbeitsloop. P2.1/P2.2 sind Planungsabschnitte, konkrete Task-Dateien erst vor Umsetzung spezifizieren. Kein vollständiges Charakter-/Wirtschaftssystem als Vorbedingung. P1-008 ergänzt nur die Zeitbasis und Darstellung bestehender Bewegung; es führt keine NPC-Routinen ein.

[Gameplay-Featurekatalog](design/gameplay.md) · [Charaktermodell](design/characters.md) · [Weltsimulation](design/simulation.md) · [World-Studio-Roadmap](design/world-studio-content.md) · [Game Content](architecture/game-content.md). Jede Mechanik erhält ein versioniertes dynamisch ladbares Format, passende Clientprojektion und bei unterstütztem Format einen kleinen Studio-Editor; kein hartcodierter Content. Editor und Game wachsen in vertikalen Schnitten.

GEO-008 hat vier gemeinsame Deutschland-Crops verifiziert und importiert. Die realen Crop-Paare enthalten drei beziehungsweise zwei Route-Geometriekonflikte; der Publisher hat sie korrekt abgewiesen. Am 01.12.2026 waren auf C: 30,41 GB frei, weiterhin weniger als die historische Schätzung von 31,15 GB dauerhaftem Zusatzbedarf und ohne Spitzenreserve. Vor allem fehlen weiterhin zwei erfolgreiche konfliktfreie Doppel-Releases und die grenzüberschreitende Vorschau-Abnahme; GEO-008 bleibt blockiert ([Bericht](analysis/global-world-region-overlap.md)).

## Globale Geografie

GEO-000 ist der regionale Infrastruktur-Spike für Rheinland-Pfalz. Folgeaufgaben setzen die Datenbank und den World Service schrittweise als zusätzlichen Kartenpfad um. Die bestehende P1/P2-Reihenfolge und das Offline-Spiel über World Packages gelten weiterhin. [Architektur](architecture/global-world.md) · [Messbericht](analysis/global-world-spike.md)

| ID | Ziel | Abnahme | Status |
|---|---|---|---|
| [GEO-000](../tasks/GEO-000-infrastructure-spike.md) | Regionaler Import-Spike | Reale Geofabrik-Daten, Messwerte, getrennte Breakwater-DB und Folgeverträge | erledigt |
| [GEO-001](../tasks/GEO-001-postgis-foundation.md) | PostGIS-Basis | Isolierte DBs, identisches Schema, Rollen und persistentes Volume | erledigt |
| [GEO-002](../tasks/GEO-002-breakwater-db-fixture.md) | Test-Fixture | Deterministisches Breakwater in PostGIS | erledigt |
| [GEO-003](../tasks/GEO-003-osm-flex-staging.md) | Regionaler Snapshot | Flex und geprüfte Übernahme in isolierter Pipeline | erledigt |
| [GEO-004](../tasks/GEO-004-geo-release.md) | Release | Überlappung deduplizieren, Konflikte abweisen, atomar aktivieren | erledigt |
| [GEO-005](../tasks/GEO-005-tile-read-model.md) | Kachelabfrage | Begrenztes und deterministisches GeoJSON je XYZ-Kachel | erledigt |
| [GEO-006](../tasks/GEO-006-world-service.md) | HTTP-Dienst | Versionierte Lese-Endpunkte, Breakwater-HTTP-Tests und Rheinland-Pfalz-Messung | erledigt |
| [GEO-007](../tasks/GEO-007-world-preview.md) | Browser-Vorschau | Dynamisches Kachelstreaming, Pan/Zoom, Client-Cache und sichtbare Attribution | erledigt |
| [GEO-008](../tasks/GEO-008-region-overlap.md) | Regionserweiterung | Saarland-Überlappung, zweiter Datenstand und Rückkehr zum vorherigen Release | blockiert (reale Route-Konflikte und SSD-Spitzenbedarf; Quellen, Importe und Regressionstests geprüft) |
| [GEO-009](../tasks/GEO-009-global-world-architecture-optimization-spike.md) | Globale Architektur und Optimierungsspitze | Begrenzte Speicher-, Relations-, LOD-, HTTP-, Pool- und Viewportmessungen mit Folgeaufgaben | erledigt |
| [GEO-010](../tasks/GEO-010-feature-version-store.md) | Deduplizierter Objektversions-Prototyp | Isolierte Stichprobe mit exakter Gleichheit, Provenienz und Spitzenbudget | geplant |
| [GEO-011](../tasks/GEO-011-relation-member-resolution.md) | Vollständiger Relation-Mitgliedsresolver | Geordnete typisierte Referenzen und explizit fehlende Mitglieder | geplant |
| [GEO-012](../tasks/GEO-012-targeted-relation-correction.md) | Gezieltes Relations-Overlay | Einzelkorrektur mit vollständigen Referenzen und unveränderter Konfliktprüfung | geplant |
| [GEO-013](../tasks/GEO-013-server-render-lod.md) | Render-only LOD | Gemessene Zoomtoleranzen ohne Änderung der Quell-/Gameplay-Geometrie | geplant |
| [GEO-014](../tasks/GEO-014-world-service-efficiency.md) | HTTP- und Verbindungsoptimierung | Gzip, begrenzter Pool und unveränderte Cache-/Antwortgrenzen | geplant |
| [GEO-015](../tasks/GEO-015-viewport-tile-streaming.md) | Viewport-Kachelscheduler | Sichtbare Fläche abdecken, mit begrenzten Requests und bestehendem LRU | geplant |
| [GEO-016](../tasks/GEO-016-global-capacity-envelope.md) | Kapazitätsmodell Deutschland/Europa | Begrenzte Messmethodik mit Unsicherheits- und Spitzenbedarf | geplant |

GEO-009 hat keine Produkt- oder Konfliktregel geändert. Folgeaufgaben GEO-010 bis GEO-016 bleiben geplant und starten nicht automatisch. [Offene Fragen](decisions.md#offene-geo-fragen)
