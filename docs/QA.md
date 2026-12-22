# Pflicht-QA heizoel24-cli

- Datum: 2026-12-22
- Tool: `heizoel24` (Befehl über frisch installiertes pipx aus `scratch/pipx/bin`)
- Version: `heizoel24 0.1.0`
- Commit: `7e034b5` (docs(ux): UX-Gate-Bericht)
- Prüfer: unabhängige QA, keine Codeänderungen am Tool oder an `tests/harness/`
- Kurzfassung: 45/47 Prüfungen OK, 2 offene FAILs (`--zahlung monatlich` in DE/AT, `verlauf --seit/--bis` bei älteren Zeiträumen)

## Prüftabelle

| Prüfung | Befehl | Erwartet | Ergebnis (OK/FAIL) | Beleg (gekürzt) |
|---|---|---|---|---|
| Frische pipx-Installation | Log `scratch/qa/pipx-install.log` und `PATH=.../scratch/pipx/bin:$PATH heizoel24 --version` | Installation erfolgreich; Befehl im PATH; Version | OK | pipx log: `installed package heizoel24-cli 0.1.0`, App `heizoel24`; `heizoel24 0.1.0` |
| Hilfe und Version | `heizoel24 --help`; `heizoel24 --version`; `heizoel24 <befehl> --help` | Exit 0, verständliche Hilfe | OK | alle 7 Aufrufe Exit 0; 5 Unterbefehle mit Optionen und Beispielen |
| Schnellstart 1: PLZ-Angebote | pty `heizoel24 angebote 74072` (`scratch/qa/01_angebote_74072.log`) | Textausgabe, Exit 0, plausible Angebote | OK | 6 Angebote, günstigstes KLUG Energiehandel 149,34 €/100 L, 4480,35 € gesamt |
| Schnellstart 2: Stadt und Filter | pty `heizoel24 angebote Heilbronn --menge 3000 --sorte standard --zahlung rechnung --min-bewertung 95` (`02_angebote_heilbronn.log`) | Ort aufgelöst, Filter wirksam, Textausgabe, Exit 0 | OK | PLZ 74072, 9 Angebote, alle `zahlung_rechnung` true und Bewertung >= 95 |
| Schnellstart 3: Händlerprofil | pty `heizoel24 haendler 1209` (`03_haendler_1209.log`) | Profil mit Adresse, Bewertung, Sorten, Zahlungsarten | OK | KLUG Energiehandel, 74613 Öhringen, 99 % (160), Standard/Super, Profil-Link |
| Schnellstart 4: Verlauf | pty `heizoel24 verlauf --tage 30 --limit 5` (`04_verlauf.log`) | Statistik und 5 Tageszeilen, Exit 0 | OK | Zeitraum 2026-11-23 bis 2026-12-22; aktuell 155,08 €/100 L; 5 Zeilen |
| Schnellstart 5: Sorten | pty `heizoel24 sorten` (`05_sorten.log`) | Sorten, Zahlungsarten, Lieferfristen live | OK | Standard, Super, Ecotherm, OMV Vitatherm, Bio 10; 8 Zahlungsarten; 5 Lieferfristen |
| README-Beispiele watch | pty `heizoel24 watch 74072 --menge 3000 --zielpreis 150`; pty `watch 74072 --reset` (`06`, `07`) | Zielpreis-Status und Reset, Exit 0 | OK | Zielpreis erreicht 149,34 <= 150,00; Beobachtung gespeichert |
| Ortsnamen nicht aus README/UX | `angebote Stuttgart`; `angebote Freiburg`; `angebote Rosenheim --limit 1 --json` (`22_namen_live.log`) | Plausible PLZ und Angebote | OK | Stuttgart -> 70173, Freiburg -> 79098, Rosenheim -> 83022; jeweils Treffer |
| Umlaute und Tippvarianten | `angebote Muenchen` vs `München`; `Koeln` vs `Köln`; `Goettingen` vs `Göttingen`; `Luebeck` vs `Lübeck`; `Zuerich` vs `Zürich` | Gleiche PLZ und gleiche Treffer | OK | jeweils identisch: 80331, 50667, 37073, 23552, 8001 (CH abgeleitet) |
| AT/CH-Städte ohne `--land` | `angebote Wien --limit 1 --json`; `angebote Zuerich --limit 1 --json` | Land automatisch abgeleitet | OK | Wien -> 1010 at; Zuerich -> 8001 ch |
| Unbekannter Ort | pty `heizoel24 angebote Atlantis` (`13_ort_unbekannt.log`) | Exit 2, nächster Schritt, kein Traceback | OK | `Fehler: Unbekannter Ort: 'Atlantis'...`; Hinweis auf PLZ; Exit 2 |
| PLZ-Prüfung und Format | `angebote 00000 --json`; `angebote 1010 --land de --json` (`20_fehlerfaelle.log`) | Unbekannte PLZ Exit 1; falsches Format Exit 2 | OK | 00000: Exit 1 `nicht gefunden`; 1010 bei de: Exit 2 `erwartet 5 Ziffern` |
| Menge und Liter-Alias | `angebote 74072 --menge 500`; `--menge 32000`; `--liter 1500`; `--menge 499`; `--menge 32001` | Grenzen OK, ungültige Werte Exit 2 | OK | 500/32000/1500 Exit 0; 499/32001 Exit 2 mit Bereich 500–32000 |
| Sorten je Land | DE standard/super/ecotherm/vitatherm/bio10; AT schwefelfrei/super/vitatherm/bio10/schwechat; CH oeko/oeko-super (`23_filter_optionen.log`) | Alle erlaubten Werte Exit 0, Daten oder echte 0 Treffer | OK | alle 12 Aufrufe Exit 0; z. B. AT schwefelfrei 2, CH oeko 1, DE ecotherm 0 |
| Ungültige Sorte | `angebote 74072 --sorte quatsch --json` | Exit 2 mit erlaubten Werten | OK | Exit 2; `Erlaubt: standard, super, ecotherm, vitatherm, bio10` |
| Abladestellen | `angebote 74072 --abladestellen 2`, `3`, `10`; `--abladestellen 11` | Gültige Werte Exit 0; 11 Exit 2 | OK | 2/3/10 Exit 0; 11 Exit 2 `Bereich 1–10` |
| Zahlung: alle erlaubten Werte live | `angebote 74072 --zahlung P`; AT 1010; CH 8001 für bar, ec, rechnung, paypal, sepa, vorkasse, monatlich (`24_zahlung_matrix_clean.log`) | Jeder dokumentierte Filterwert liefert Exit 0 mit Angeboten oder echten 0 Treffern | FAIL | DE und AT mit `--zahlung monatlich`: Exit 3 `Quelle antwortete mit HTTP 400`; CH monatlich Exit 0 mit 0 Treffern |
| Zahlung rechnung/paypal Clientfilter | `angebote 74072 --zahlung rechnung --json`; `--zahlung paypal --json` (`19_filter_semantik.log`) | JEDER Treffer erfüllt HasInvoicePayment bzw. HasPayPalPayment | OK | rechnung 9 Treffer alle `zahlung_rechnung` true; paypal 9 Treffer alle `zahlung_paypal` true |
| Lieferfristen alle Länder | maximal, kurz, express48, express24 für DE 74072, AT 1010, CH 8001 (`25_optionen_laender_clean.log`) | Exit 0 und passende Land/PLZ-Ausgabe | OK | alle 12 Aufrufe Exit 0; z. B. DE kurz 1, AT kurz 2, CH maximal 1 |
| Schlauchlängen alle Länder | `--schlauch 40`, `60`, `80` für DE/AT/CH; `--schlauch 50` | Gültige Exit 0; 50 Exit 2 | OK | 40/60/80 alle Exit 0; 50 Exit 2 `Erlaubt: 40, 60, 80` |
| Tankwagen alle Länder | haenger, ohne-haenger, klein für DE/AT/CH; `--tankwagen gross` | Gültige Exit 0; ungültig Exit 2 | OK | 9 Aufrufe Exit 0; gross Exit 2 mit erlaubten Werten |
| Klimaneutral | `angebote 74072 --klimaneutral --json`; Roh-API-Vergleich ClimateNeutral true/false | Filter wirkt, echte 0 Treffer erlaubt | OK | CLI Exit 0 anzahl 0; Roh-API true: 0 Items, false: 6 Items |
| Länder und ungültiges Land | DE/AT/CH live; `--land fr` | Gültige Exit 0; fr Exit 2 | OK | DE/AT/CH je Treffer mit korrektem Land; fr Exit 2 `Erlaubt: de, at, ch` |
| Mindestbewertung | `angebote 74072 --min-bewertung 98` und `99`; `--min-bewertung 101` | JEDER Treffer >= Schwelle; 101 Exit 2 | OK | 98: 4 Treffer alle >= 98; 99: 3 Treffer alle >= 99; 101 Exit 2 |
| Maximalpreis | `angebote 74072 --max-preis 152` und `155`; `--max-preis -5` | JEDER Treffer <= Preis; -5 Exit 2 | OK | 152: 2 Treffer <= 152; 155: 2 Treffer <= 155; -5 Exit 2 |
| RAL-Filter | `angebote 74072 --ral --json`; kombiniert mit Bewertung/Preis | JEDER Treffer `ral` true | OK | 1 Treffer ral true; Kombination 98/160/ral ergibt 0 Treffer, alle erfüllt |
| Sortierung über ALLE Treffer | `--sort preis`, `bewertung`, `lieferzeit` über alle Treffer (`19_filter_semantik.log`) | Korrekte Reihenfolge inkl. Tie-Break | OK | Preis aufsteigend, Bewertung absteigend dann Preis, Lieferzeit aufsteigend dann Preis; 6 Treffer geprüft |
| Filter vor Limit | `angebote 74072 --min-bewertung 99 --sort preis --limit 2`; `--limit 0` | Genau 2 passende Treffer; 0 Exit 2 | OK | anzahl 2, gesamt >= 2, beide >= 99; limit 0 Exit 2 |
| Echte leere Treffer | pty `heizoel24 angebote 74072 --sorte ecotherm` (`10_leer.log`); JSON derselbe Filter | Exit 0, Text `0 Angebote`, JSON anzahl 0 | OK | Text: `0 Angebote, sortiert nach Preis`; JSON anzahl 0; Exit 0 |
| Händlerprofil per Nummer live | `heizoel24 haendler 1209 --json` | Korrektes Profil, Exit 0 | OK | ID 1209, KLUG Energiehandel, Öhringen, 99 % (160), Profil-Link |
| Händlersuche per Name live | `haendler BayWa --plz 74072`; `haendler KLUG --plz 74072`; `haendler "Wingenfeld Energie" --plz 74072` | Eindeutige Treffer, Exit 0 | OK | BayWa -> ID 1076 Biberach; KLUG -> 1209 Öhringen; Wingenfeld -> 2589 Biberach |
| Händlername mehrdeutig | `haendler Energie --plz 74072 --json` | Exit 2 mit Kandidaten und Hinweis auf ID | OK | Exit 2; Kandidaten KLUG 1209, Fritz WAHR 50, Wingenfeld 2589 |
| Händler unbekannt/fehlende PLZ | `haendler 999999`; `haendler NichtExistierend --plz 74072`; pty `haendler KLUG` (`17`, `18`) | 404/500 Exit 1, fehlende PLZ Exit 2, nächster Schritt | OK | 999999 Exit 1; NichtExistierend Exit 1; ohne --plz Exit 2; kein Traceback |
| Verlauf Länder/Tage/Statistik | `verlauf --land de/at/ch --tage 7/30/90 --limit 5/100 --json` | Korrekte Zeiträume, Sortierung neueste zuerst, Statistik über alle Gefilterten | OK | 7/30/90 Tage ergeben 7/30/90 Werte; Statistik gegen alle 30 Preise nachgerechnet; AT/CH Exit 0 |
| Verlauf `--seit`/`--bis` für ältere Zeiträume | `HEIZOEL24_HEUTE=2026-12-22 heizoel24 verlauf --seit 2026-10-01 --bis 2026-10-15 --json`; pty `26_verlauf_alter_zeitraum.log`; README `verlauf --seit 2026-11-01 --bis 2026-12-22 --limit 5` | Beide Datumsgrenzen wirken ohne versteckte 30-Tage-Kappung; mindestens 15 Werte für 01.–15.10. | FAIL | Ohne `--tage 92`: anzahl 0, zeitraum von 2026-11-23 bis 2026-10-15, Text `0 Tage: 2026-11-23 bis 2026-10-15`; mit `--tage 92` dieselbe Abfrage 15 Werte; README-Beispiel beginnt erst 2026-11-23 statt 2026-11-01 |
| Verlauf Datumsvalidierung und HEUTE | `verlauf --tage 0`; `--tage 93`; `--seit 2026-13-01`; `--seit 2026-12-10 --bis 2026-12-01`; `HEIZOEL24_HEUTE=2026-99-99`; `HEIZOEL24_HEUTE=2026-12-01 --tage 1` | Ungültig Exit 2; deterministisches Datum wirkt | OK | alle ungültigen Fälle Exit 2; HEUTE=2026-12-01 mit tage 1 liefert genau 2026-12-01 |
| Verlauf leere Liste | `verlauf --seit 2020-01-01 --bis 2020-01-05` pty (`16_verlauf_leer.log`) | Exit 0, keine Werte, kein Traceback | OK | Exit 0; Text `Keine Werte im Zeitraum.` (Zeitraumskopf siehe FAIL zu Datumsgrenzen) |
| Sorten je Land inkl. Optionen | `sorten --land de`, `at`, `ch --json`; pty `sorten`; `sorten --land xx` | Live-Optionen je Land; ungültiges Land Exit 2 | OK | DE 5 Sorten/8 Zahlungsarten; AT 5/6; CH 2/5; xx Exit 2 |
| Watch-State und Stabilität | `watch 74072 --json` zweimal; XDG-/Env-/`--state`-Pfade (`07`, State-Dateien) | State 0600, Verzeichnis 0700, stabile Signatur ohne Zeitstempel, keine falsche Änderung | OK | Datei `{"plz":"74072","land":"de","menge":3000,"sorte":"standard","best_preis_100l":149.345,"best_haendler_id":1209,"anzahl":6}`; 600; Dir 700; 2. Lauf `aenderung:false`, `veraenderungen:[]` |
| Watch Zielpreis/Reset/AT/Fehler | `watch ... --zielpreis 999/1`; `--reset`; `watch Wien --land at`; `watch 00000`; `--zielpreis -1`; `--menge 400`; `--sorte quatsch` | Zielpreis-Status korrekt; Reset; Fehler Exit 1/2 mit nächstem Schritt | OK | 999 -> ziel_erreicht true; 1 -> false; AT PLZ 1010 land at; 00000 Exit 1; ungültige Werte Exit 2 |
| JSON-Position vor/nach Unterbefehl | pty `heizoel24 --json angebote 74072 --limit 1`; pty `heizoel24 angebote 74072 --limit 1 --json` (`08`, `09`; `21_json_netz.log`) | Genau ein parsebares JSON-Objekt in beiden Stellungen | OK | beide Logs: ein JSON-Objekt, dict, anzahl 1, plz 74072 |
| JSON-Fehlerkanal und Usage-Fehler | `angebote 00000 --json`; `angebote 74072 --sorte quatsch --json`; `--json` fehlender Befehl; Netzfehler `--json` | stdout leer, stderr genau ein JSON-Objekt | OK | `stdout_bytes=0`; stderr `{"fehler":...,"naechster_schritt":...,"exit_code":...}`; kein Traceback |
| TTY-Text statt JSON | pty Logs `01`–`18` und `26`, `27` | Lesbare Textausgabe, kein JSON am Terminalanfang | OK | pty-Ausgaben enthalten Textzeilen wie `Heizöl-Angebote für 74072 (Deutschland)`; JSON nur in `08`/`09` wegen `--json` |
| Netzfehler und ungültige Basis-URL | pty `HEIZOEL24_BASE_URL=http://127.0.0.1:9 heizoel24 angebote 74072` (`12`); `--json`; `HEIZOEL24_BASE_URL='not a url'` | Exit 3 bzw. 2, Meldung mit nächstem Schritt, kein Traceback | OK | Text: `Fehler: Quelle nicht erreichbar...` und `Nächster Schritt: ...`; JSON Exit 3 stdout leer; ungültige URL Exit 2 |
| Strg+C und EOF | `timeout --preserve-status -s INT 0.3 heizoel24 angebote 74072`; derselbe mit `--json`; `angebote 74072 </dev/null` | Exit 130 mit `Abgebrochen.`, kein Traceback; EOF sauber | OK | SIGINT Exit 130, stderr `Abgebrochen.`, kein Traceback; EOF Exit 0 |
| Read-only und kein Login | Quellprüfung Endpunkte und `heizoel24 --help` | Nur lesende/datenliefernde Aufrufe, kein Login, keine Bestellung | OK | Client nutzt check-zipcode, berechnen, history, init, Profil; kein `login`-Befehl; UX09 read-only SKIP |
| Testsuiten unverändert grün | `scratch/venv/bin/pytest -q` | Alle Tests grün | OK | 113 passed in 69,57 s; `git status` vor QA-Report sauber, `tests/harness/` unverändert |

## Zählung

- Geprüft: 47
- OK: 45
- FAIL: 2
- Offene FAILs: 2

## Offene FAILs

1. `--zahlung monatlich` ist in `INTERFACE.md` und `heizoel24 angebote --help` als gültiger Filterwert genannt, liefert aber in Deutschland und Österreich für jede geprüfte PLZ/Menge HTTP 400 der Quelle (Exit 3, `Quelle antwortete mit HTTP 400`, kein Angebot). Beleg: `angebote 74072 --zahlung monatlich` und `angebote 1010 --land at --zahlung monatlich`, `scratch/qa/24_zahlung_matrix_clean.log`, `scratch/qa/27_zahlung_monatlich_fail.log`. Erwartet: Filter liefert Angebote oder wird als für das Land nicht verfügbar sauber behandelt (nicht als Quellfehler).
2. `verlauf --seit`/`--bis` wirken bei Zeiträumen, die vor den letzten 30 Tagen liegen, nicht wie dokumentiert, weil der Default `--tage 30` immer die untere Grenze überschreibt. `HEIZOEL24_HEUTE=2026-12-22 heizoel24 verlauf --seit 2026-10-01 --bis 2026-10-15` liefert 0 Werte und den widersprüchlichen Kopf `0 Tage: 2026-11-23 bis 2026-10-15`, obwohl dieselbe Abfrage mit `--tage 92` 15 Werte liefert. Auch das README-Beispiel `--seit 2026-11-01 --bis 2026-12-22` beginnt still erst am 2026-11-23. Beleg: `scratch/qa/26_verlauf_alter_zeitraum.log`. Erwartet: explizite Datumsgrenzen gelten ohne versteckte Default-Kappung, oder ungültige/leere Fenster werden klar gemeldet.
