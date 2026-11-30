# Transportneutraler Simulationsvertrag

Status. Worker und WebSocket verwenden Protokoll v5. v5 ergänzt den Gameplay-Hash im Handshake sowie öffentliche Aktivitäts-/Stufenprojektionen und private Residents-Daten. v1–v4 bleiben historische Verträge; ein v4-Client wird vom v5-Host mit `UNSUPPORTED_VERSION` abgewiesen. Die Ablehnung verwendet bei Version 1–4 weiterhin die jeweilige angefragte Envelope-Version.

## Client und Transport

`SimulationClient` bietet `connect`, `disconnect`, `sendCommand`, `requestSnapshot`, `subscribe`, `acquireCharacter`, `releaseCharacter`, `previewRoute`, `moveTo` und `setTimeFactor`. Aufrufe mit Ergebnis sind asynchron. Beide Browseradapter transportieren dieselben UTF-8-JSON-Nachrichten. Jeder WebSocket und jeder MessagePort besitzt eine Hostverbindung. Erst `Hello` erzeugt eine logische Session für die Lebensdauer der Verbindung.

## Wire-Format v5

Eine WebSocket-Textnachricht beziehungsweise Worker-Nachricht enthält genau ein JSON-Objekt. Schemas und Fixtures dokumentieren Felder, Typen und Laufzeitparität. [Anfragen](../../protocol/client-v5.schema.json) · [Antworten](../../protocol/server-v5.schema.json) · [Anfragehistorie v4](../../protocol/client-v4.schema.json) · [Antworten v4](../../protocol/server-v4.schema.json) · [Breakwater](../../protocol/fixtures/dual-runtime.json) · [Cove](../../protocol/fixtures/cove-runtime.json)

| Richtung | Nachrichten |
|---|---|
| Client → Host | `Hello`, `Command`, `RoutePreview`, `SnapshotRequest` |
| Host → Client | `Welcome`, `CommandResult`, `RoutePreviewResult`, `Snapshot`, `Delta`, `Error` |

Jede Anfrage enthält `protocolVersion: 5`, `type`, `requestId` und `payload`. IDs sind 1–64 ASCII-Zeichen aus `A–Z`, `a–z`, `0–9`, `_` und `-`. Zulässige Request-Felder sind abschließend. Der WebSocket-Adapter beendet die Verbindung bei Binärnachrichten oder Eingaben über 4.096 Bytes; der Worker meldet bei zu großen Nachrichten `INVALID_MESSAGE`.

`Hello` und `SnapshotRequest` haben einen leeren Payload. `Welcome` liefert `sessionId`, `worldId`, `worldSchemaVersion`, `worldRevision`, `semanticHash`, `gameplayHash` und Fähigkeiten. v5 kündigt `CharacterControl`, `FootTravel`, `SnapshotDelta`, `TimedTravel`, `DebugTimeControl` und `CharacterRoutines` an. Der Browser vergleicht Welt- und Gameplay-Identität mit dem bereits verifizierten World Package, bevor er den initialen Snapshot annimmt. Dieser folgt auf `Welcome` ohne `requestId`; ein angeforderter Snapshot erhält seine Request-ID. [World Package](world-package.md)

## Autoritative Uhr und Debugsteuerung

`Command` mit `action: "SetTimeFactor"` benötigt `factor` und keine Charakter-ID. Erlaubt sind ausschließlich `0`, `1`, `2`, `5`, `10` und `60`; `0` bedeutet Pause. Der Host validiert jeden Wert, aktualisiert den Faktor für die gesamte Simulation und quittiert den Command. Ungültige Faktoren erhalten `INVALID_TIME_FACTOR`. Die Änderung wird erst mit der Hostprojektion als bestätigt angezeigt. Alle Charaktere und Reisen verwenden dieselbe Uhr.

Snapshot und Delta tragen `simulationTimeMs`, `gameTimeMs`, `gameMinutes` und `timeFactor`. `simulationTimeMs` zählt die verstrichene Simulationszeit seit Hoststart. `gameTimeMs` startet bei 08:00 an Tag 1 und läuft mit der Simulation; `gameMinutes` wird daraus abgeleitet. `worldTick` zählt feste 100-ms-Simulationsschritte. Echtzeit wird außerhalb des Wire-Vertrags über monotone Hostuhren akkumuliert. CLI- und manuelle Hostuhren können Zeit über `elapse` mit realen Mikrosekunden reproduzierbar vorgeben; `tick` entspricht 100 ms realer Zeit unter dem aktuellen Faktor.

## Steuerübernahme und Reisen

`Command` für Charakteraktionen erwartet `action` und `characterId`; `MoveTo` benötigt zusätzlich `locationId`. Der Host prüft Charakterexistenz, Übernehmbarkeit, exklusive Lease und Ziel. Jede Session kann einen Charakter steuern. Ein erfolgreicher Wechsel gibt die alte Lease atomar frei; ein abgelehnter Wechsel lässt sie bestehen. `ReleaseCharacter` und Disconnect lösen die Lease sofort. Position, Bargeld und laufende Reise bleiben im Host erhalten. Der Ambient-Passant ist nicht übernehmbar.

Die lesende Anfrage `RoutePreview` akzeptiert `characterId` und `locationId` und setzt die eigene Lease voraus. `RoutePreviewResult` enthält bei Erfolg IDs, `positionRevision` und `route`. Die Route enthält geordnete `edgeIds`, x/z-`points` in Metern, `pointProgressMm` als kumulierte Hostdistanz je Punkt, `distanceMm` und `durationMs`. Bei identischem Start und Ziel liefert die Vorschau einen Punkt und Dauer null. `MoveTo` validiert Position, Rechte und Ziel erneut und berechnet die Route aus dem aktuellen Zustand.

Die Gehgeschwindigkeit beträgt vorerst 4 km/h. `durationMs` ist die aufgerundete simulierte Reisedauer. Der Host berechnet `progressMm` aus der seit `startTimeMs` tatsächlich verstrichenen Simulationszeit und begrenzt den Wert auf die Routendistanz. `remainingMs` ist die simulierte Restdauer. Öffentliche Charakterübersichten und die private Projektion `controlled` liefern während der Reise dieselbe Routen- und Zeitbasis. Der Renderer darf zwischen Nachrichten begrenzt entlang dieser Hostpolyline extrapolieren; er ändert weder Position noch Ankunft.

Fachliche Ablehnungen erscheinen im Resultat mit `accepted: false` und `code`. Reiseziele können `LOCATION_NOT_FOUND`, `UNREACHABLE`, `ALREADY_TRAVELING` oder bei Distanz null `ALREADY_AT_LOCATION` ergeben. `Error` enthält Protokollfehler und bei lesbarer ID die Request-ID. Jedes `CommandResult` enthält die Weltrevision des Ergebnisses. Der Host speichert die letzten 64 Command-Ergebnisse je Session. Dieselbe Request-ID mit denselben Argumenten wiederholt keine Mutation; andere Argumente unter einer gespeicherten ID ergeben `REQUEST_ID_REUSED`.

## Projektion und Synchronisierung

Jede Hostnachricht hat pro Verbindung eine fortlaufende `streamSeq` und den aktuellen `worldTick`. Snapshot und Delta enthalten Weltrevision, absolute `gameMinutes`, beide Millisekunden-Zeitwerte, bestätigten `timeFactor` und öffentliche Charakterübersichten. Eine Übersicht enthält ID, Name, Position in lokalen Metern, Übernehmbarkeit, Belegung, Status (`Idle`, `Traveling`, `AtLocation`), Activity (`Idle`, `Traveling`, `Working`, `Sleeping`), Tier (`Resident`, `Ambient`) und öffentliches `travel` oder `null`. Ambient-Figuren verwenden nur `Idle`/`Traveling`; bei kontrollierten Figuren ist Activity ebenfalls `Idle` oder `Traveling`. Der Reiseplan enthält Ziel-ID, `startTimeMs`, `progressMm`, `remainingMs` und dieselbe Route wie die Vorschau. Die private Projektion `controlled` enthält ID, Bargeld, Kontostand, `positionRevision`, aktuellen Zugang als `locationId`, Reiseplan, Wohnort, Job und Arbeitszeit, Schlafzeit, Attribute und Beziehungs-IDs. JSON-Zähler und Geld liegen im sicheren Ganzzahlbereich.

Snapshots ersetzen die Projektion vollständig. Deltas enthalten `baseRevision` und nur veränderte öffentliche Charakterübersichten; private Steuerungsdaten und Uhr/Faktor werden vollständig ersetzt. Ein Wechsel ersetzt die private Projektion mit dem neu kontrollierten Charakter, Freigabe setzt sie auf `null`. Legacy-Charaktere ohne Gameplay-Metadaten liefern für Kontostand, Wohnort, Job, Schlaf und Attribute `null`, Beziehungen als leere Liste. Öffentliche Übersichten enthalten keine privaten Charakterfelder. Der Browser-WASM-Modus erhält Gameplay-Module zum Initialisieren des lokalen Hosts; dies ist keine Vertraulichkeitsgrenze. Der Client wendet Deltas nur bei lückenloser `streamSeq` und passender Basis an. Bei Abweichungen behält er den letzten konsistenten Stand, fordert einmal je Wiederherstellung einen Snapshot an und ersetzt den Stand atomar. Routenvorschauen gelten für dieselbe Session, denselben Snapshot, Ort, kontrollierten Charakter und dieselbe `positionRevision`. Neue Verbindungen erhalten eine neue Session und einen frischen Snapshot. Ausstehende Anfragen scheitern beim Disconnect; ein Reconnect wiederholt keine mutierenden Commands.

## Spätere Erweiterungen

`SubscriptionUpdate`, `Ping`/`Pong`, `PublicEvent` und accountbasierte Berechtigungen bleiben Entwürfe. Version, Stream-Sequenz, Weltrevision, Positionsrevision und Tick erfüllen getrennte Aufgaben. Die Lückenerkennung verwendet Stream-Sequenz und Basisrevision. [P1-001](../../tasks/P1-001-movement.md) · [P1-008](../../tasks/P1-008-realtime-clock-motion.md)
