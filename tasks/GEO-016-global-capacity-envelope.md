# GEO-016 — Kapazitätsmodell für Deutschland und Europa

**Status: geplant.** Abhängigkeit: GEO-009-Messbericht.

## Ziel

Eine belastbare Größenordnung für Import-, Release- und Migrationsspitzen bestimmen, bevor neue Daten beschafft oder größere Schreibvorgänge gestartet werden.

## Umfang

- Nur bestehende DB-Bestände, PBF-Dateien und kleine repräsentative räumliche Ausschnitte verwenden.
- Messgrößen getrennt erfassen: Features, Tags, Geometrien, TOAST, Tabellen-/Indexbytes, Deduplikationsquote, Release-Mitgliedschaften, WAL, Staging, Tempdateien und benötigte Aufbewahrung.
- Konfidenz-/Dichtebereiche statt linearem Einzelmultiplikator für Deutschland; Europa nur als klar gekennzeichnete Unsicherheit darstellen.
- Keine externen PBF-Downloads, Vollimporte, Datenlöschungen oder aktivierte Releases.

## Abnahmekriterien

- [ ] Vor jeder Stichprobe sind freier Platz und Spitzenbudget geprüft; bei fehlendem Headroom nur lesende Messungen.
- [ ] Schätzung beruht auf mindestens zwei vorhandenen räumlichen Ausschnitten mit offengelegten Auswahlgrenzen.
- [ ] Dauerhaftbedarf, Spitzenbedarf, Sicherheitsreserve und Abbruchschwelle getrennt ausgewiesen.
- [ ] Deutschland- und Europa-Aussagen sind mit Annahmen/Unsicherheit gekennzeichnet; keine unbelegte Präzision.
- [ ] Empfehlung für sichere Mindestreserve vor einer künftigen Migration ist nachvollziehbar.
