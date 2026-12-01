# Digitaler Zwilling der Modellbahn

Python ≥ 3.10, nur Standardbibliothek. Alle Befehle im Verzeichnis `Digital-twin-mini-hsb` ausführen.

## Beispiel starten

```bash
python3 -m twin --plan examples/fork/plan.xml --session examples/fork/session.json --input examples/fork/fahrt_b.jsonl --samples examples/fork/samples.json --html fahrtbericht.html
```

Der synthetische Auftrag führt nach A. Die Weiche meldet „gerade“, Rocrail reserviert A. Bei Sekunde 4 meldet der Sensor b1 die Einfahrt auf B. Auf stdout erscheint eine JSON-Zeile mit `finding=off_route` und dem auslösenden Ereignis. Der Bericht lässt sich lokal im Browser öffnen. Ändert man in einer Kopie der Sitzung das Ziel auf B, ergibt dieselbe Fahrt am zweiten B-Melder `arrived`. Alle Zahlen im Beispiel sind Testdaten.

## Eigene Sitzung

- `--plan` ist die aktuelle Rocrail-plan.xml. Das Modell liest Blöcke, Seiten, Fahrstraßen, Weichenbefehle und die je Fahrstraße konfigurierten Enter-/In-Melder. Nicht unterstützte Regeln sind im Modell unter `Layout.warnings` zugänglich. Sensoren ohne ID werden anhand von Interface, Bus und Adresse aufgelöst, wenn eindeutig.
- `--session` verwendet das Format von `examples/fork/session.json`. Unter `trains` alle am Test beteiligten Loks mit physisch bestätigtem Startblock angeben. `exit_side` ist die Ausfahrseite (+, − als ASCII-Minus, oder ?). Normale Durchfahrt verlässt einen Block auf der Gegenseite. Nach Umsetzen oder Richtungswechsel eine neue Sitzung mit bestätigter Orientierung beginnen.
- `goal` löst die deterministische Suche mit minimaler Anzahl an Fahrstraßen aus. Alternativ legt `paths` zulässige Wege als Liste von Listen exakter Fahrstraßen-IDs fest. Bei Gleichstand entscheidet die Reihenfolge der IDs lexikografisch. `metric: "seconds"` verwendet nur Kanten mit Referenzzeiten für die betreffende Lok und Fahrstufe. Ein automatisch berechneter Weg muss für den Versuch auch als Soll vereinbart worden sein.
- Physisch verifizierte zusätzliche Verbindungen zwischen existierenden Blöcken können in der Sitzung unter `physical_routes` stehen. Beispiel: `{"id":"extra","start":"Start","end":"B","departure":"+","arrival":"-","enter":"b1","in":"b2"}`. Diese Verbindung ist nur für die Ortsschätzung zugelassen.
- `sensor_levels` enthält am Start bekannte Melderzustände als JSON-Booleans. Bei nicht eingetragenen Meldern wird die erste Aktivmeldung als Ereignis verarbeitet. Einen Startsnapshot deshalb vorher erfassen und seine Meldungen vom Fahrtstrom abgrenzen. Wiederholte gleichbleibende Pegel werden zusammengefasst.
- `--input` akzeptiert Rocrail-Logs mit XML-Längenheader (Reihenfolge, ohne Einzelzeit), JSONL mit einer XML-Nachricht pro Zeile oder `-` für JSONL auf stdin. Bei JSONL bedeutet `t` gemessene Sekunden auf derselben monotonen Uhr während einer Sitzung. Ohne Einzelzeit `t` weglassen. Gleiche Empfangszeiten sind erlaubt. Ein späterer MQTT-Adapter kann nach Verifikation der Topics/Payloads denselben Eingang bedienen.
- `--samples` ist optional. Für jede unabhängig beschriftete Fahrt werden die gemessenen Zeiten IN(Start) und IN(Ziel), die exakte Fahrstraße, die Lok und deren Fahrstufe eingetragen. Das Modul berechnet Anzahl, Median, Maximum und Stichprobenstreuung. Ab zwei vergleichbaren Durchfahrten kann es beim Überschreiten des bisherigen Maximums plus `margin_s` warnen. Das ist eine vorläufige Schwelle. Nur bei bekanntem IN-Zeitpunkt (`start_in_time` optional in derselben Zeitbasis) und passendem Fahrprofil auswerten. Geschwindigkeitsänderungen unterbrechen die Vergleichbarkeit bis zur nächsten Referenzpassage.
- `<tick/>` wertet ein Zeitfenster auch während einer Meldepause aus. `<gap/>` markiert eine Aufzeichnungslücke. Eine unaufklärbare positive Meldung oder zu viele mögliche Zuordnungen lassen die Ortsschätzung für die Sitzung auf „unbekannt“ wechseln. Zur Fortsetzung einen neuen beobachteten Startzustand angeben.

## Datenfluss und Stand

| Modul | Implementierung | Übergabe |
|---|---|---|
| 1 Erfassung | capture.py, events.py | Empfangene XML-Nachrichten, Reihenfolge und verfügbare Zeit |
| 2 Replay | events.py | Event pro Nachricht an Twin.step |
| 3 Topologie | topology.py | Gerichtete Fahrstraßen mit Seiten und Sensorrollen |
| 4 Lokalisierung | localization.py | Gemeinsame mögliche Zugzustände aus den bisherigen Flanken |
| 5 Kalibrierung | timing.py | Referenzzeitprofile pro Lok, Fahrstraße und Fahrstufe |
| 6 Sollweg | planning.py | Festgelegte Wege oder berechnete Fahrstraßenfolge |
| 7 Diagnose | diagnosis.py, engine.py | Wegbefund, Zeitüberschreitung und Datenqualität |
| 8 Ausgabe | report.py, __main__.py | JSON-Zustandsänderungen sowie optionaler HTML-Fahrtbericht mit Blockschema |
| 9 Reaktion | reaction.py | Bei belegter Wegabweichung ein Vorschlag. Mit --simulate-approval quittiert ihn ein Simulator. |

`candidates` nennt den zuletzt mit den Beobachtungen vereinbaren Block, die Ausfahrseite, die Phase und den letzten Melder. Zwischen Sensoren beschreibt `possible_routes` die möglichen Fahrstraßen. Das Modell setzt keine kontinuierliche Position voraus. Bei mehreren Loks bleiben mögliche Zuordnungen gemeinsam erhalten. Ein passender Melder auf einem falschen Ast belegt eine Wegabweichung nur relativ zur verifizierten Topologie, Startaufstellung und Sensorzuordnung. Die mechanische Ursache bleibt offen.

## Passiver Versuch am Laborserver

```bash
python3 -m twin.capture SERVERNAME sitzung.jsonl --port 8051
```

Vor der Fahrt starten und mit Strg+C beenden. Der Empfänger verwendet die im Laborprojekt beschriebene TCP-Verbindung mit NUL-terminierten XML-Frames. Er speichert XML-Nutzlast, monotone Empfangszeit und UTC-Zeit und erzeugt bei Leerlauf Zeitmarken. Nachrichten aus demselben Empfangspuffer teilen sich einen Zeitstempel. Ein unerwartetes Verbindungsende markiert eine Lücke. Serveradresse, Port und tatsächliches Framing vor Ort durch einen kurzen Mitschnitt prüfen. MQTT-Topics und physische Steuerbefehle sind offene Integrationspunkte.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Die bestehende AP1-Auswertung und ihre JSON-Dateien können weiterhin separat verwendet werden. Ihre interpolierten Zeiten eignen sich für den Altvergleich. Für das neue Zeitmodell sind unabhängig beschriftete Durchfahrten mit gemessenen Einzelzeiten vorgesehen.
