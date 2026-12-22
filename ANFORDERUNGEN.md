# Anforderungen: heizoel24-cli

## Zweck

`heizoel24` bringt Live-Heizölpreise und regionale Händlerangebote von HeizOel24 (www.heizoel24.de) ins Terminal. Hausbesitzer, Hausverwaltungen und Agenten fragen damit zum Beispiel „was kosten 3000 Liter Heizöl in Heilbronn heute?“, „welcher Händler mit mindestens 98 % Bewertung liefert auf Rechnung am günstigsten?“ oder „wie hat sich der Heizölpreis in den letzten 30 Tagen entwickelt?“ – ohne Browser, ohne Login und ohne versehentliche Bestellung.

## Nutzer-Aufgaben

1. **Angebote für Ort oder PLZ abfragen** (`angebote`): Händlerangebote für jede deutsche, österreichische oder schweizerische PLZ bzw. bekannte Stadtnamen (Umlaute und `ae/oe/ue/ss` sind egal) nach Liefermenge (500–32.000 Liter), Heizölsorte, Abladestellen, Zahlungsart, Lieferfrist, Tankwagen, Schlauchlänge und Klimaneutral-Option berechnen und clientseitig nach Bewertung, Höchstpreis, RAL und Sortierung filtern. Filter wirken vor Sortierung und `--limit`, auch über mehrere nachgeladene Antwortseiten.
2. **Händlerprofil anzeigen** (`haendler`): Profil einer Händlernummer oder eines Händlernamens (mit `--plz`) mit Adresse, Aktiv seit, Bewertung, RAL/TopTen, Sorten, Zahlungsarten und Profil-Link lesen.
3. **Preisentwicklung und Nachfrageindex abrufen** (`verlauf`): 90-Tage-Reihe für Deutschland, Österreich oder Schweiz mit clientseitigen Datumsfiltern (`--tage`, `--seit`, `--bis`), Statistik (Aktuell, Min, Max, Durchschnitt, Veränderung) und Tageswerten.
4. **Sorten und Optionen anzeigen** (`sorten`): verfügbare Heizölsorten, Zahlungsarten und Lieferfristen live aus der Konfigurations-API lesen.
5. **Preis beobachten und Alarm setzen** (`watch`): Bestpreis und Top-Angebote beobachten, Zustand unter `~/.config/heizoel24-cli/watch.json` (0600) speichern und bei Preisänderungen oder erreichtem `--zielpreis` melden. Die Watch-Signatur enthält keine volatilen Zeitstempel, damit zwei identische Aufrufe hintereinander keine falschen Änderungen melden.
6. **Maschinenlesbare Ausgabe**: `--json` vor oder nach dem Unterbefehl (auch im TTY) oder automatisch bei Pipe/Agent liefert genau ein JSON-Objekt auf stdout. Fehler mit `--json` gehen als JSON auf stderr, stdout bleibt leer.

## Nachfrage

Stand 22.12.2026 (Demand-Gate / Nachfrage-Recherche):

- `MartinStoffel/heizoel24mex` – GitHub ★ 24 (11/2026)
- `kraus-wagner/homeassistant-heizoelpreis` – GitHub ★ 7 (11/2026)
- `ltspicer/ioBroker.heizoel24-mex` – GitHub ★ 6 (11/2026)
- `ltspicer/heizoel24.mex` – GitHub ★ 5 (12/2026)
- Lücke: 0 CLI auf GitHub/PyPI/npm (`heizoel24-cli`/`heizoel-cli` 404), 0 MCP auf GitHub/Glama/Smithery, 0 bei `maschinenlesbar-org`.

Es besteht belegte Nachfrage nach HeizOel24-Daten in Automatisierungen, aber kein eigenständiges, login-freies Terminalwerkzeug dafür.

## Datenquelle

- Website: `https://www.heizoel24.de` (inoffiziell; Basis-URL per `HEIZOEL24_BASE_URL` überschreibbar)
- Länder: `de` -> `CountryId` 1 (5-stellige PLZ), `at` -> 2 (4-stellig), `ch` -> 3 (4-stellig)
- Genutzte, live lesend verifizierte JSON/XML-Endpunkte:
  - `GET /api/kalkulation/init/<country_id>/1` – Produkte, Gruppen und Parameter
  - `POST /api/location/check-zipcode` – PLZ-Prüfung (`true`/`false`)
  - `POST /api/kalkulation/berechnen` – Händlerangebote
  - `GET /api/haendler/profil/basic/<id>` – Händlerprofil
  - `GET /api/site/<country_id>/prices/history` – Tagespreise und Nachfrageindex
  - `GET /DailyPriceXml.ashx` – Tagesbestpreis-XML als optionaler Vergleich
- Eigener User-Agent `heizoel24-cli/0.1 (+https://github.com/smlfg/heizoel24-cli)`, weil `robots.txt` `Python-urllib` sperrt; `/api/` und `/DailyPriceXml.ashx` sind für `*` erlaubt.
- Alle Fixtures unter `tests/fixtures/ux/` sind aus echten Live-Antworten gekürzt und anonymisiert (Preise/Datumsreihen aus dem Mitschnitt, Händlernamen/-adressen/Bewertungstexte durch Beispielwerte ersetzt).

## Grenzen

- **Inoffiziell**: kein Vertrag mit HeizOel24, API kann sich ändern; Verhalten nur an den am 22.12.2026 live gelesenen Antworten ausgerichtet.
- **Read-only**: kein Login, keine Cookies dauerhaft speichern, keine schreibenden API-Aufrufe, niemals Bestellungen auslösen. Der gegenwärtige Dienst braucht keinen Login; Exit-Code 4 bleibt für einen späteren Auth-Fall reserviert.
- **Live nur lesend getestet**: Abfragen gegen die echte Seite waren GET/Check-/Berechnungs-POSTs ohne Bestellwirkung; alle Tests laufen gegen lokale Fake-Server bzw. Fixtures.
- **Keine Garantie auf Vollständigkeit** der Angebote oder Händlerbewertungen; Zahlen sind Momentaufnahmen der Quelle.
- **Netzwerk nötig** für Live-Daten; offline oder bei Quelle nicht erreichbar endet das Tool mit Exit 3 und nennt den nächsten Schritt.
