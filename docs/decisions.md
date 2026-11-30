# Entscheidungen und offene Fragen

| ID | Status | Inhalt |
|---|---|---|
| D001 | VORGABE | Browser-Singleplayer; Multiplayer später möglich |
| D002 | VORGABE | TypeScript + Three.js, HTML/CSS, kein React/Angular |
| D003 | VORGABE | Karte als Spielfeld, Nahsicht geometrisches 3D, Fernsicht 2D |
| D004 | VORGABE | RPG, Orte, Inventar, Besitz, Reisen, Textmissionen, NPC-Alltag, 24h-Rhythmus |
| D005 | REVIDIERT | Svelte 5 + Vite, Vitest/Playwright, IndexedDB bleiben Entwürfe; mitt nicht als autoritativer Game-Bus |
| D006 | REVIDIERT | TypeScript-Core ersetzt durch portablen C++-Core; Command/Event und ECS-inspirierter Zuschnitt bleiben Entwürfe |
| D007 | ENTWURF | Kleine fiktive Stadt, handgebaute Testdaten, lokales metrisches Wegenetz |
| D008 | REVIDIERT | 24 reale Minuten pro Spieltag durch Echtzeitvorgabe D032 ersetzt; kein Offline-Fortschritt bleibt separater Entwurf |
| D009 | REVIDIERT | P0 um Dual-Runtime-Vertragsschnitt erweitert, P1 Simulation, P2 erster RPG-Loop |
| D010 | REVIDIERT | Native Server-Testanwendung und logische Mehrclientfähigkeit früh; öffentlicher Multiplayer, große Welt und komplexe Wirtschaft zurückgestellt |
| D011 | VORGABE | Gemeinsamer C++-Simulationskern für WASM im Browser und native Anwendung; Server via WebSocket |
| D012 | VORGABE | Einheitliche flexible Client-Schnittstelle, mehrere logische Clients pro Simulation, steuerbare persistente Charaktere |
| D013 | VORGABE | Unterschiedliche Simulationstiefen: übernehmbare Bewohner mit Alltag, Beziehungen, Besitz, Finanzen, Attributen vs. einfache Passanten |
| D014 | ENTWURF | C++23, CMake, Emscripten, Boost.Asio/Beast, JSON, dedizierter Worker, native CLI und Server |
| D015 | ENTWURF | Exklusive Character-Lease, maximal eine je Session, atomarer Wechsel und Autonomie bei Freigabe |
| D016 | ENTWURF | Ambient/Resident/Featured; semantische Tiefe getrennt von zeitlicher Auflösung |
| D017 | ENTWURF | Identischer asynchroner versionierter Nachrichtenvertrag, Snapshots/Deltas, semantische Paritätstests |
| D018 | IMPLEMENTIERT | P0-002, 2026-11-27. C++23 mit CMake und Emscripten aus derselben Codebasis. Nativer Loopback-Host mit Boost.Asio/Beast, Worker mit schmaler C-ABI und gemeinsame v1-JSON-Nachrichten mit nlohmann/json. Debug-Client in TypeScript, Svelte 5 und Vite. Umgesetzter Teilumfang von D005, D014 und D017. |
| D019 | IMPLEMENTIERT | P0-002, 2026-11-27. Eine exklusive Lease pro Session und Charakter, atomarer Wechsel und sofortige Freigabe mit Zustandskontinuität im laufenden Host. Unter den drei Testfiguren sind zwei übernehmbare Bewohner und ein Ambient-Passant. Prototypischer Teilumfang von D015 und D016. |
| D020 | IMPLEMENTIERT | P0-001, 2026-11-27. Breakwater verwendet eine gemeinsame versionierte JSON-Kartendefinition in lokalen x/z-Metern. Three.js rendert die Geografie in einer orthografischen Szene mit kontinuierlichem Übergang zwischen Top-down und geneigter Nahansicht. HTML-Marker, Steuerrechte und Tag-/Nachtpalette folgen der bestehenden SimulationClient-Projektion in beiden Transportmodi. Breakwater und die Zoomschwellen sind Prototypwerte. |
| D021 | ENTWURF | P1 in Bewegung, Charakterroutinen und NPC-Verhalten aufteilen. Erste Reisen nur zu Fuß zu bekannten Orten; 4 km/h, vorhandener Takt, keine Umleitung während Reise. Host validiert gemeinsame Kartendaten und Routing. |
| D022 | IMPLEMENTIERT | P1-001, 2026-11-27. Breakwater-Content v2 mit explizitem Fußwegenetz und separaten Ortszugängen. Gemeinsames C++-Routing per Dijkstra bei 4 km/h im vorhandenen Takt. Reisen überdauern Steuerungswechsel und Disconnect im laufenden Host. Protokoll v2 prüft die Content-Kompatibilität und ersetzt die positions- und geldändernde Testaktion durch echte Reisebefehle mit äquivalenten Vertragsregressionen. |
| D023 | VORGABE | 27.11.2026: Full-Viewport-Karte mit überlagerter UI, 360°-Rotation, dezente Dächer/Fenster ohne Balkone, Strand/Stege/Wassertiefenfarbverläufe und organischere Straßen. Semantische Weltplatzierung getrennt von Renderdetails, generatorfähiges Format. |
| D024 | ENTWURF | Separate Visual-JSON und Theme auf Basis bestehender Content-Version 2; keine semantische Änderung für P1-004. OrthographicCamera mit unabhängiger Yaw, kartografische Palette, vereinfachte Gebäudeprofile, Depth-Textur/Farbrampe. P1-004 vor P1-002. |
| D025 | IMPLEMENTIERT | P1-004, 2026-11-27. Breakwater nutzt Welt v2, Visual-Sidecar v1 und Coastal-Theme v1. Ein orthografischer Kamerapfad steuert unabhängigen Azimut und Zoomneigung. Der Renderer bündelt Geometrie nach Farbrollen, verankert die Wasserfarbrampe in der Welt und hält den Host als Quelle für Wege, Spielzeit und Charaktere. Die Weltdatei und der Protokollvertrag bleiben kompatibel. |
| D026 | VORGABE | Separates lokales World Studio, echte Geodaten, Rechteck-/Freihandauswahl, optional Ozean außerhalb, Export von zur Laufzeit ladbaren Karten für native/WASM/Client. |
| D027 | ENTWURF | Manifest-Paket mit bestehenden City/Visual/Theme-Schemas, Revision/Hash, Runtime-Init; MapLibre/Terra Draw + Python-GIS-Importer. P1-005 → P1-006 → P1-007 vor NPC-Routinen. |
| D028 | VORGABE | World Studio langfristig modularer Gameplay-Editor für Gebäude/Orte, Charaktere, Missionen, Events, Items/Waffen, Fahrzeuge, Eigenschaften und Funktionalitäten. Konkrete Inhalte dynamisch bei Host-/Clientstart laden, nicht einkompilieren. Kartengenerator zuerst. |
| D029 | ENTWURF | Versionierte Gameplay-Module, getrennte Definition/Initialzustand/Save, typisierte deklarative Trigger/Bedingungen/Effekte, generische Engine-Handler, erweiterbarer Paketmanifest-Vertrag. Keine freie Scripting-Engine oder vollständige Editor-Suite im Karten-MVP. |
| D030 | IMPLEMENTIERT | P1-005, 2026-11-27. Hosts laden World Package v1 mit City v2 und geprüften SHA-256-Dateihashes. `World` besitzt die unveränderliche Definition. WASM bindet Ports und Uhr nach dem Init. Der Browser lädt Darstellungsdaten über HTTP und prüft `Welcome` v3 gegen Welt-ID, Schema, Revision und semantischen Hash. Die Selektoren sind `breakwater` und `cove`. |
| D031 | IMPLEMENTIERT | Beschluss vom 27.11.2026. P1-006 liefert den reproduzierbaren Offline-Importer mit metrischer AOI, Natural/Island, City v3, Visual v2, konservativem Fußgraph, Test-Spawns, Provenance und OSM-Attribution. Paket v1 trägt beide Versionskombinationen. Das ursprüngliche 8-MiB-Limit je Welt- und Visualdatei gilt nach den Bremer Messläufen weiter. [Abnahme und Messungen](../tasks/P1-006-osm-world-importer.md) |
| D032 | VORGABE | 27.11.2026: Echtzeit 1× als Standard, Simulationsgeschwindigkeit im Debug-Menü manuell verstellbar, Bewegung flüssig statt Sekundensprüngen. Umsetzung in P1-008 ist unter D036 dokumentiert. |
| D033 | VORGABE | 27.11.2026: Lebens-/Crime-RPG-Sandbox mit Attributen, Skills, Persönlichkeit, Beziehungen, Bedürfnissen, Activities, Missionen, Jobs, Events, Wirtschaft, Fahrzeugen, Besitz, Konflikten und später Appearance; datengetriebene World-Studio-Editoren. Bei ausbleibender Spielerantwort Event automatisch anhand Charakterdaten entscheiden. |
| D034 | ENTWURF | Erstes Gameplay-Modell und Wertebereiche in Charakter-/Gameplay-Konzept; P1-008 vor NPC-Routinen, P2.1 Kurier-Kernloop, P2.2 Alltag/Shop/Jobvorlage/Reiseevent; Engine und Studio in vertikalen Schnitten. Kein finales Balancing. Aktienhandel weit später. |
| D035 | IMPLEMENTIERT | P1-007, 27.11.2026. Separates lokales Svelte-5-/MapLibre-/Terra-Draw-Studio mit FastAPI-Loopback-Backend und dem unveränderten P1-006-Importer als abbrechbarem Prozess. Versionierte Draft-Projekte, Jobdaten und validierte Exporte sind getrennt; der bestehende Paketloader und Three.js-Renderer dienen der Vorschau. Keine neue Paketversion, kein öffentlicher Dienst und keine Gameplay-Editoren. [Abnahme](../tasks/P1-007-world-studio.md) |
| D036 | IMPLEMENTIERT | P1-008, 29.11.2026. D032 umgesetzt: monotone Echtzeit mit 100-ms-Festschritt und Restakkumulator, globaler hostbestätigter Faktor 0/1/2/5/10/60, 4-km/h-Reisen aus verstrichener Simulationszeit und Markeranimation auf der Hostroute. Zum damaligen Stand trug Protokoll v4 Uhr, Zeitfaktor und Reisezeit; Native und WASM teilten denselben C++-Kern. NPC-Routinen und Gameplay-Erweiterungen waren noch nicht enthalten. Tatsächliche Build- und Testergebnisse sowie Grenzen stehen im [P1-008-Abnahmebericht](../tasks/P1-008-realtime-clock-motion.md). |

| D037 | ENTWURF | 29.11.2026: P1-002 ist spezifiziert: zwei versionierte Character-/Initial-State-Module im bestehenden World Package, Gameplay-Hash in Welcome v5, expliziter Legacy-Modus für bisherige modulfreie Karten, feste tägliche Arbeits-/Schlaffenster, Neuplanung nach Ankunft/Freigabe, kleiner Resident-Inspector. Arbeitsweg beginnt im MVP am Schichtbeginn; keine Lohnzahlung, keine Nachtschicht, kein Reiseabbruch. Details und Abnahme in [P1-002](../tasks/P1-002-character-routines.md). Kein finales Balancing. |
| D038 | IMPLEMENTIERT | P1-002-Daten-/Loader-Schnitt: Character- und Initial-State-Modulpaar mit überprüfter Gameplay-Identität, variabler Population und Legacy-Adapter. Der Gameplay-Hash basiert auf verifizierten Moduldeskriptoren; siehe [P1-002](../tasks/P1-002-character-routines.md). |
| D039 | IMPLEMENTIERT | P1-002-Scheduler im C++-Core: Tagesfenster, Arbeits-/Heimreisen, Aktivitäten und Lease-Unterbrechung auf der vorhandenen Uhr und Bewegungsoperation. |
| D040 | IMPLEMENTIERT | P1-002 Abschnitt 3: Protokoll v5 vergleicht Welt- und Gameplay-Hash, projiziert öffentliche Aktivität/Tier und private Residents-Daten pro Session und ersetzt private Daten bei Lease-Wechsel, Freigabe und Resync. Kartenpopover und Debugger zeigen Activity und kontrollierte Charakterdaten; v1–v4 bleiben Historie, v4 wird abgelehnt. Der World-Studio-Inspector bleibt offen. |
| D041 | VORGABE | 30.11.2026: Globale Geografie über PostgreSQL/PostGIS, vorab importierte Regionen und dynamische Bereitstellung durch einen World Service. GEO-000 beginnt mit Rheinland-Pfalz. Die frühere Zurückstellung großer Welten in D010 gilt für diese Infrastruktur nicht mehr. Vorhandene World Packages und Native/WASM bleiben während der Migration funktionsfähig. |
| D042 | ENTWURF | 30.11.2026: Regionale Snapshots mit gemeinsamem Datenstand, stabile OSM-Identität mit Feature-Layer, atomar aktivierter Lese-Release und getrennte Speicherung von Originalgeografie, Overrides und Spielstand. Erste Weitergabe als begrenzte GeoJSON-XYZ-Kacheln. Versions- und Integrationsvertrag in [Globale Spielwelt](architecture/global-world.md). |
| D043 | IMPLEMENTIERT | 30.11.2026: GEO-000 hat einen isolierten Rheinland-Pfalz-Vollimport mit osm2pgsql Flex und eine separate deterministische Breakwater-Datenbank ausgeführt. Persistenz, GiST-Abfragen und Referenzqualität sind im [Messbericht](analysis/global-world-spike.md) dokumentiert. PostGIS-Produktionsschema, Publikation und World Service sind GEO-Folgetasks. |
| D044 | IMPLEMENTIERT | 30.11.2026: GEO-001 richtet getrennte lokale PostGIS-Datenbanken mit identischer checksummierter Migration, eigenem Owner sowie begrenzten Writer-/Reader-Rechten ein. `woc-geo_pgdata` ist vom GEO-000-Spike-Volume getrennt. Testbefunde und Grenzen stehen in [GEO-001](../tasks/GEO-001-postgis-foundation.md); Datenimport und World Service bleiben Folgetasks. |

## Offene GEO-Fragen

1. Ab welchen Objektzahlen und Aufbewahrungsfristen benötigen Releases geteilte Tabellen, Partitionierung oder vorab berechnete LODs? GEO-005/006/008 liefern Messwerte.
2. Sind gleich datierte Nachbarextrakte an den Grenzen in der Praxis ausreichend vollständig und konsistent? GEO-008 prüft eine echte Überlappung. Diffs bleiben bis zu einem Gleichheitstest mit dem Vollimport zurückgestellt.
3. Wie werden erlaubte Wege und lokale Simulationskoordinaten über Regions- und Projektionsgrenzen an einen fest gepinnten Release gebunden? Vor Integration in C++/WASM einen eigenen Vertrag spezifizieren.
4. Welche Informationen werden öffentlich weitergegeben, und wie stehen ODbL-Ableitung, unabhängige Inhalte und Bereitstellungsform zueinander? Vor Veröffentlichung am konkreten Release prüfen. [Lizenzanalyse](analysis/global-world-spike.md#odbl-und-provenance)

## Offene Produktfragen
1. Setting: fiktive US-Küstenstadt, europäische Stadt oder frei erfundene Geografie?
2. Kartenaufbau: von Hand erstellt, prozedural oder importierte Geodaten? Für P0 handgebauter Entwurf.
3. Reisegefühl: Echtzeitstandard und Debug-Faktoren entschieden (D032/D036); konkrete Abbruch-/Umleitungsregeln, Wartekomfort und Hintergrund-/Offline-Verhalten bleiben offen.
4. Spielerrolle: freies kriminelles/legales Sandbox-RPG oder stärker geführte Karriere?
5. Wie groß soll der endgültige Detailgrad bei NPC-Alltag, Wirtschaft und Beziehungen sein? Nach P2 iterieren.
6. Öffentlicher Multiplayer: Authentifizierung, gemeinsame Stadt, Zugriffspolitik und Disconnect-Fristen; nicht vor P2 finalisieren.
7. Charakterauswahl: alle geeigneten Residents frei wählbar oder account-/rollenbasierte Beschränkungen? Beobachtermodus?
8. Event-Fallback bei ausbleibender Eingabe entschieden (D033); darüber hinaus automatische Routinehandlungen, Fristen, Verpflichtungen und Unterbrechungsregeln noch offen.
9. Wann darf ein Ambient-Passant zu einem übernehmbaren Bewohner werden? Wie viele dauerhafte Residents pro Stadt? Erst nach Profiling festlegen.

REVIDIERT bezeichnet ersetzte frühere Entwürfe; aktuelle Vorgaben D011–D013 haben Vorrang. Entscheidungen nicht stillschweigend als beschlossen markieren. Bei Zustimmung Datum, Kontext und Auswirkungen ergänzen. Revidierte Entscheidungen nachvollziehbar kennzeichnen.
