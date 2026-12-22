# heizoel24-cli

Live-Heizölpreise und Händlerangebote von HeizOel24 (www.heizoel24.de) im Terminal – für Deutschland, Österreich und die Schweiz. Read-only, ohne Login und ohne Bestellungen.

## Schnellstart

```bash
pipx install git+https://github.com/smlfg/heizoel24-cli
heizoel24 angebote 74072
heizoel24 angebote Heilbronn --menge 3000 --sorte standard --zahlung rechnung --min-bewertung 95
heizoel24 haendler 1209
heizoel24 verlauf --tage 30 --limit 5
heizoel24 sorten
```

## Befehle und Beispiele

- `heizoel24 angebote <ort_oder_plz>` – regionale Händlerangebote für 500–32.000 Liter. Orte als PLZ oder Name, Filter vor Sortierung und Limit:
  - `heizoel24 angebote 74072 --menge 3000 --sorte standard --abladestellen 1`
  - `heizoel24 angebote Muenchen --sort bewertung --limit 5`
  - `heizoel24 angebote Wien --land at --zahlung rechnung --ral`
  - `heizoel24 angebote Zuerich --land ch --sorte oeko-super --max-preis 140`
  - Optionen: `--menge`/`--liter`, `--sorte`, `--abladestellen`, `--zahlung`, `--lieferung`, `--schlauch`, `--tankwagen`, `--klimaneutral`, `--land`, `--min-bewertung`, `--max-preis`, `--ral`, `--sort`, `--limit`
- `heizoel24 haendler <id_oder_name>` – Händlerprofil mit Adresse, Bewertung, RAL/TopTen, Sorten, Zahlungsarten und Profil-Link:
  - `heizoel24 haendler 1209`
  - `heizoel24 haendler Muster --plz 74072`
- `heizoel24 verlauf` – 90-Tage-Preisentwicklung und Nachfrageindex:
  - `heizoel24 verlauf --land de --tage 30 --limit 10`
  - `heizoel24 verlauf --seit 2026-11-01 --bis 2026-12-22 --limit 5`
- `heizoel24 sorten` – verfügbare Sorten, Zahlungsarten und Lieferfristen je Land:
  - `heizoel24 sorten --land at`
- `heizoel24 watch <ort_oder_plz>` – Bestpreis beobachten und bei Änderung oder Zielpreis melden:
  - `heizoel24 watch 74072 --menge 3000 --zielpreis 150`
  - `heizoel24 watch 74072 --reset`

## Ausgabe und JSON

Im Terminal erscheint lesbare Textausgabe. Mit `--json` – vor oder nach dem Unterbefehl, auch im TTY – oder automatisch, wenn stdout kein Terminal ist (Pipe/Agent), steht genau ein JSON-Objekt auf stdout. Fehler im JSON-Modus gehen als JSON auf stderr, stdout bleibt leer. Jeder Fehler nennt den nächsten Schritt; kein Traceback bei Fehlern, EOF oder Strg+C.

## Konfiguration

| Variable / Option | Bedeutung |
|---|---|
| `HEIZOEL24_BASE_URL` | Basis-URL der Quelle, Default `https://www.heizoel24.de` (für Fake-Server/Tests) |
| `HEIZOEL24_HEUTE` | Deterministisches „heute“ im Format `JJJJ-MM-TT` für Datumsfilter (Tests) |
| `HEIZOEL24_STATE_DIR` | Verzeichnis der Watch-State-Datei, Default `$XDG_CONFIG_HOME/heizoel24-cli` bzw. `~/.config/heizoel24-cli` |
| `--state PFAD` | Watch-State-Datei direkt setzen (Default `watch.json`, Rechte 0600) |
| `--version`, `--help` | Version bzw. Hilfe, Exit 0 |

## Exit-Codes

| Code | Bedeutung |
|---|---|
| 0 | Erfolg, auch bei echten 0 Treffern |
| 1 | Nicht gefunden / fachlicher Fehler (unbekannte PLZ oder Händler, Quellhinweis statt Ergebnissen), mit `nicht gefunden` und nächstem Schritt |
| 2 | Usage-/Eingabefehler (ungültige Filterwerte, Menge außerhalb 500–32.000, unbekannter Ort, ungültiges Datum) |
| 3 | Netzwerk- oder Quellfehler |
| 4 | Login/Auth nötig (reserviert; Dienst ist login-frei) |
| 130 | Abbruch per Strg+C |

## Hinweis

Dieses Werkzeug ist **inoffiziell** und nicht mit HeizOel24 verbunden. Es liest ausschließlich öffentliche Daten (Live-Erkundung nur lesend am 22.12.2026), speichert keine Cookies dauerhaft, loggt sich nicht ein und löst niemals Bestellungen aus. Preise und Verfügbarkeiten sind Momentaufnahmen der Quelle; maßgeblich sind die Angaben des Händlers.

## Tests

```bash
python3 tests/harness/ux_check.py . --spec-only
pytest -q tests/acceptance
```

## Lizenz

MIT – siehe [LICENSE](LICENSE), Copyright smlfg.
