# P1-008 — Echtzeituhr, Debug-Zeitfaktor und flüssige Bewegung

Status: IMPLEMENTIERT und geprüft (29.11.2026). Umsetzung von D032. Umfang auf Zeitbasis, bestehende Fußreisen, Protokoll und Kartenmarker beschränkt.
Abhängigkeiten: P1-001, P1-005 und bestehende Host-/Transportarchitektur.

## Ziel und Ergebnis

- Standard 1×: eine reale Sekunde entspricht einer simulierten Sekunde; ein Spieltag entspricht 24 realen Stunden. Die Startuhrzeit 08:00 und der bestehende Tag-/Nachtwechsel bleiben erhalten.
- Der C++-Host verarbeitet monotone Echtzeit in festen 100-ms-Simulationsschritten. Ein ganzzahliger Mikrosekundenakkumulator trägt Restzeit über Aufrufe und Zeitfaktorwechsel hinweg. Native Laufzeit nutzt `std::chrono::steady_clock`, der WASM-Worker `performance.now()`.
- Pause, 1×, 2×, 5×, 10× und 60× sind globale Simulationsfaktoren. Der Host prüft Presets und verwaltet den bestätigten Faktor. Es gibt keine optimistische Clientanzeige.
- 4-km/h-Fußreisen berechnen Fortschritt und Ankunft aus verstrichener Simulationszeit. Route, Startzeit, Fortschritt, Restdauer und kumulierte Punktdistanzen werden im Protokoll übertragen. `EntityArrived` entsteht einmal am ersten ausreichenden festen Schritt.
- Der Kartenrenderer extrapoliert zwischen Hostmeldungen begrenzt auf der bestätigten Routenpolylinie. Pause friert die Bewegung ein; Faktorwechsel, neue Projektion/Resync und Verbindungsverlust starten von bestätigtem Hostzustand. Die Clientdarstellung enthält keine Routing- oder Ankunftslogik.
- Protokoll v4 ersetzt die alten Ticktages-/Reiseeinheiten. Die manuelle Testuhr unterstützt reproduzierbare `tick`- und `elapse`-Eingaben.

## Abnahme und tatsächliche Testergebnisse

| Kriterium | Ergebnis |
|---|---|
| 60 reale Sekunden bei 1×, 600 simulierte Sekunden bei 10× und keine Fortschreibung bei Pause | Native CTest prüft kontrollierte Mikrosekundenabschnitte; bestanden. |
| Faktorwechsel ohne Zeitverlust, Rückwärtszeit oder unbestätigte Clientanzeige | Host-Restakkumulator- und Clientprojektionstests; Playwright prüft Pause/1×/10× über WASM und WebSocket; bestanden. |
| 400 m bei 4 km/h: 360 simulierte Sekunden, sechs reale Minuten bei 1× und sechs reale Sekunden bei 60× | Native CTest prüft Dauer, Tickgrenze, Position und genau ein Ankunftsereignis; bestanden. |
| Routenpolylinie ohne Kurvenabkürzung oder Überschwingen | Vitest prüft Position auf einzelnen Routenschenkeln und Begrenzung am Ziel; Playwright prüft Reise/Ankunft über beide Transportwege; bestanden. |
| Native CLI, WebSocket und WASM haben gleiche v4-Simulationsergebnisse | Dual-Runtime- und OSM-Transkriptfixtures; bestanden. |
| Builds und automatisierte Prüfungen | Native Build erfolgreich; CTest 1/1 bestanden. WASM-Build erfolgreich. Typecheck: 0 Fehler/0 Warnungen. Vitest: 4 Dateien, 35 Tests bestanden. Client-Build erfolgreich; Vite meldet den vorhandenen Hinweis zu einem Chunk über 500 kB. |
| Playwright einschließlich World Packages und verfügbaren OSM-Welten | 28 bestanden, 3 übersprungen. Übersprungen wurden die beiden Bremen-Nord-5-km-Transportfälle und die 5-km-Messung, da das lokale Paket nicht vorhanden war. Bremen 1 km und synthetische Natural-/Island-Pakete bestanden. |

Die abschließende Playwright-Messung für Bremen 1 km protokollierte 781.276 mm / 703.149 ms Routenlänge und -dauer; mediane Routenberechnung 2,5 ms (WASM) und 2,2 ms (WebSocket), p95 3,6 ms bzw. 2,6 ms. SwiftShader erzielte etwa 7,7 FPS in der Übersicht und 6,5 FPS in der Nahsicht. Die Messung ist ein Testlauf unter Software-Rendering und keine allgemeine Leistungszusage.

## Bekannte Grenzen

- Autoritative Zeit- und Ankunftsauflösung beträgt 100 ms; eine Ankunft erfolgt am ersten ausreichenden Simulationsschritt. Das entspricht höchstens einem Schritt über der berechneten Dauer.
- Browserhintergrunddrosselung kann Hostmeldungen und Darstellung verzögern. Beim nächsten Zeitadapterlauf verarbeitet der Host die seit dem letzten Messpunkt verstrichene monotone Zeit ohne Abschneiden. Wird der lokale Browser/Worker beendet, gibt es keinen persistierten Offline-Fortschritt.
- Native und Browserhosts sind lokale Laufzeitadapter. Accountbasierte Rollen, öffentliche Multiplayer-Berechtigungen, Offline-Fortschritt und Wiederanlauf nach Hostende sind nicht enthalten.
- Die 5-km-Bremen-Welt fehlte in der Testumgebung. Ihre OSM-Transport- und Renderfälle konnten daher nicht ausgeführt werden.

## Nicht im Umfang

NPC-Tagesabläufe, Fahrzeuge, neue Gameplay-Mechaniken, World-Studio-Erweiterungen, Kartenoptimierungen, Reiseabbruch/Umleitung, Offline-Fortschritt und öffentlicher Multiplayer.

## Geänderte Dokumentation

README, [Simulation](../docs/design/simulation.md), [Protokoll v4](../docs/architecture/protocol.md), [Roadmap](../docs/roadmap.md) und [Entscheidungslog](../docs/decisions.md) wurden mit Implementierungsstand, Laufzeitvertrag und Testergebnissen abgeglichen.
