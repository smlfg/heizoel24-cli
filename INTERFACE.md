# Interface: heizoel24

Kommando: `heizoel24`. Alle Unterbefehle sind read-only, ohne Login und ohne Bestellungen. Hilfe und Version enden mit Exit 0.

## Aufruf

```text
heizoel24 [--json] [--version] [--help] <befehl> ...
heizoel24 <befehl> ... [--json]
```

`--json` gilt an jeder Stelle: vor und nach dem Unterbefehl. Im JSON-Modus (explizites `--json` oder stdout ist kein TTY) steht bei Erfolg genau ein JSON-Objekt auf stdout. Bei Fehlern bleibt stdout leer und stderr enthält ein JSON-Objekt `{"fehler": "...", "naechster_schritt": "...", "exit_code": N}`. Im Terminal-Textmodus gehen Fehler als `Fehler: ...` und `Nächster Schritt: ...` auf stderr. Prompts und Fortschritt gehen nie auf stdout. Auch Usage-/Argumentfehler liefern im JSON-Modus ein JSON-Objekt und keinen Traceback.

## Globale Optionen und Env

| Option / Env | Bedeutung |
|---|---|
| `--json` | JSON-Ausgabe erzwingen (vor oder nach dem Unterbefehl) |
| `--version` | Version auf stdout, Exit 0 |
| `--help`, `<befehl> --help` | Hilfe, Exit 0 |
| `HEIZOEL24_BASE_URL` | Basis-URL der Quelle, Default `https://www.heizoel24.de` (für Fake-Server/Tests) |
| `HEIZOEL24_HEUTE` | Test-/Deterministisches „heute“ im Format `JJJJ-MM-TT` (nur für `verlauf`/`watch`-Zeitfilter; ungültig -> Exit 2) |
| `HEIZOEL24_STATE_DIR` | Verzeichnis für die Watch-State-Datei, Default `$XDG_CONFIG_HOME/heizoel24-cli` bzw. `~/.config/heizoel24-cli` |

State-Pfad: `$HEIZOEL24_STATE_DIR/watch.json` (Default `~/.config/heizoel24-cli/watch.json`), Datei mit Rechten 0600, Verzeichnis 0700. `--state PFAD` überschreibt den Dateipfad direkt. Der Aufruf sendet immer den User-Agent `heizoel24-cli/0.1 (+https://github.com/smlfg/heizoel24-cli)`.

## Exit-Codes

| Code | Bedeutung |
|---|---|
| 0 | Erfolg, auch bei echten 0 Treffern (Quelle meldet ausdrücklich keine Treffer) |
| 1 | Nicht gefunden / fachlicher Fehler (unbekannte PLZ, unbekannter Händler, Händler mehrdeutig, Quellhinweis statt Ergebnissen), immer mit `nicht gefunden` und nächstem Schritt |
| 2 | Usage-/Eingabefehler: fehlende/ungültige Argumente, Filterwert außerhalb der Wertemenge, Menge < 500 oder > 32.000, ungültiges Datum/Format, unbekannter Ort |
| 3 | Netzwerk- oder Quellfehler (Verbindung, Timeout, unerwarteter Status, unparsebare Antwort) mit nächstem Schritt |
| 4 | Login/Auth nötig (reserviert; der Dienst ist derzeit login-frei) |
| 130 | Abbruch per Strg+C, ohne Traceback |

„Nicht gefunden“ umfasst für Detail-/Datenabrufe alle Formen: HTTP 404, HTTP 410, 30x-Redirect auf Such-/Startseite und HTTP 200 mit falschem Inhaltstyp (z. B. `text/html` statt JSON). Für `haendler` gilt zusätzlich die bekannte Live-Antwort HTTP 500 mit `application/problem+json` als nicht gefunden (Exit 1).

## Unterbefehl `angebote <ort_oder_plz>`

Positional: 5-stellige PLZ für `de`, 4-stellige PLZ für `at`/`ch`, oder bekannter Ortsname (Groß-/Kleinschreibung, Umlaute und `ae/oe/ue/ss` egal; z. B. Heilbronn, München/Muenchen, Köln/Koeln, Düsseldorf/Duesseldorf, Nürnberg/Nuernberg, Würzburg/Wuerzburg, Münster/Muenster, Göttingen/Goettingen, Lübeck/Luebeck, Berlin, Hamburg, Frankfurt, Stuttgart, Leipzig, Dresden, Hannover, Bremen, Wien, Graz, Linz, Salzburg, Innsbruck, Zürich/Zuerich, Bern, Basel, Genf). Unbekannter Ortsname -> Exit 2 mit Hinweis, eine PLZ anzugeben.

| Option | Werte / Default | Wirkung |
|---|---|---|
| `--menge N` / `--liter N` | Ganzzahl 500–32000, Default 3000 | Liefermenge in Litern |
| `--sorte NAME` | Default `standard`; `de`: standard, super, ecotherm, vitatherm, bio10; `at`: schwefelfrei, super, vitatherm, bio10, schwechat; `ch`: oeko, oeko-super | Heizölsorte (API-Produkt-ID wird intern gewählt) |
| `--abladestellen N` | Ganzzahl 1–10, Default 1 | Anzahl Abladestellen |
| `--zahlung NAME` | bar (Default), ec, rechnung, paypal, sepa, vorkasse, monatlich | Zahlungsart; `rechnung`/`paypal` werden zusätzlich clientseitig über `HasInvoicePayment`/`HasPayPalPayment` erzwungen. Lehnt die Quelle `monatlich` bei der Berechnung ab (HTTP 400), endet der Aufruf sauber mit Exit 2 und Hinweis auf andere Zahlungsarten |
| `--lieferung NAME` | maximal (Default), kurz, express48, express24 | Lieferfrist |
| `--schlauch N` | 40 (Default), 60, 80 | Schlauchlänge in Metern |
| `--tankwagen NAME` | haenger (Default), ohne-haenger, klein | Tankwagengröße |
| `--klimaneutral` | Flag, Default aus | Klimaneutral-Option |
| `--land NAME` | de (Default), at, ch | Land; bei eindeutig AT/CH-Städtenamen ohne `--land` passend abgeleitet |
| `--min-bewertung N` | Ganzzahl 0–100 | Clientseitig `Rating >= N` |
| `--max-preis P` | positive Zahl | Clientseitig `UnitPrice <= P` (€ bzw. CHF/100 L) |
| `--ral` | Flag | Clientseitig nur `IsRAL == true` |
| `--sort NAME` | preis (Default), bewertung, lieferzeit | Sortierung: Preis aufsteigend; Bewertung absteigend dann Preis; Lieferzeit aufsteigend dann Preis |
| `--limit N` | Ganzzahl >= 1, Default alle | Maximale Ausgabetreffer nach Filter und Sortierung |
| `--json` | global | JSON-Ausgabe |

Ablauf: Filterwerte und Format validieren (Exit 2) -> PLZ per `POST /api/location/check-zipcode` prüfen (`false` = Exit 1 „nicht gefunden“) -> `POST /api/kalkulation/berechnen` -> optionalen Folgeseiten über HTTP-Header `Link: <url>; rel="next"` methodengleich nachladen -> alle clientseitigen Filter anwenden -> sortieren -> `--limit`. Ein Quellhinweis im 200-Body statt erwarteter `Items` (z. B. „zu viele Treffer“, „Suche einschränken“, Eingabefehler) ist ein Fehler (Exit != 0 mit nächstem Schritt), nie `anzahl: 0`. Echte leere `Items` nach bestandener PLZ-Prüfung sind Exit 0 mit `anzahl: 0`.

Textausgabe:
```text
Heizöl-Angebote für 74072 (Deutschland)
Menge: 3000 Liter, Sorte: Standard, Abladestellen: 1
1. Muster Energie GmbH – 152,90 €/100 L, gesamt 4.587,00 €, Bewertung 99 % (160), Lieferung 60 Tage
6 Angebote, sortiert nach Preis
```

JSON:
```json
{"plz":"74072","land":"de","ort":"Deutschland","menge":3000,"sorte":"standard","abladestellen":1,
 "angebote":[{"id":1209,"haendler":"Muster Energie GmbH","preis_pro_100l":152.9,"netto_pro_100l":128.49,
  "gesamtpreis":4587.0,"bewertung":99,"bewertungen":160,"lieferzeit_tage":60,"ral":false,"topten":false,
  "klimaneutral":false,"zahlung_rechnung":true,"zahlung_paypal":true,"profil_link":"/heizoelhaendler/..."}],
 "anzahl":1,"gesamt":6,"sortierung":"preis","filter":{"min_bewertung":null,"max_preis":null,"ral":false}}
```

## Unterbefehl `haendler <kennung>`

Positional: Händlernummer (Ziffern) oder Händlername. Für die Namenssuche ist `--plz <plz>` nötig; sie sucht exakt, dann per Präfix/Teilwort (normalisiert, Umlaute egal) unter den Angeboten der PLZ. Kein Treffer -> Exit 1 „nicht gefunden“ mit nächstem Schritt; mehrere Treffer -> Exit 2 mit Kandidaten und Hinweis auf Händlernummer. Option `--land de|at|ch` (Default `de`) wählt die PLZ-Prüfung/Berechnung für die Namenssuche.

Detailabruf: `GET /api/haendler/profil/basic/<id>`. 404, 410, 30x, 200 mit falschem Inhaltstyp sowie 500 `application/problem+json` -> Exit 1 mit `nicht gefunden` und nächstem Schritt; kein Exit 0, kein Traceback.

Textausgabe:
```text
Händler: Muster Energie GmbH
Adresse: Beispielstraße 6, 74072 Beispielstadt
Aktiv seit: Februar 2019 (mehr als 7 Jahre)
Bewertung: 99 % (160 Bewertungen)
RAL-Gütezeichen: nein, TopTen: nein
Sorten: Standard, Super
Zahlungsarten: bar bei Lieferung, EC-Karte bei Lieferung, auf Rechnung, PayPal, monatlich, Vorkasse
Profil: /heizoelhaendler/beispiel/74072/1209/1558-muster-energie
```

JSON: `{"id":1209,"name":"...","strasse":"...","plz":"74072","ort":"...","aktiv_seit":"Februar 2019","aktiv_seit_text":"mehr als 7 Jahre","bewertung":99,"bewertungen":160,"ral":false,"topten":false,"sorten":["Standard","Super"],"zahlungsarten":["..."],"profil_link":"/..."}`.

## Unterbefehl `verlauf`

| Option | Werte / Default | Wirkung |
|---|---|---|
| `--land NAME` | de (Default), at, ch | Länderreihe (`CountryId` 1/2/3) |
| `--tage N` | Ganzzahl 1–92, Default 30 (nur ohne `--seit`) | Clientseitiger Datumsfilter ab `HEUTE - (N-1)` bis heute; explizites `--seit` ohne `--tage` gilt ungekappt |
| `--seit JJJJ-MM-TT` | ISO-Datum | Untere Grenze einschließlich (mit `--tage` wird die spätere Grenze verwendet) |
| `--bis JJJJ-MM-TT` | ISO-Datum | Obere Grenze einschließlich |
| `--limit N` | Ganzzahl >= 1, Default alle | Maximale Zahl der Tageszeilen in der Tabelle |
| `--json` | global | JSON-Ausgabe |

Quelle: `GET /api/site/<country_id>/prices/history`, optional Folgeseiten per `Link: <url>; rel="next"`. Filter (`--tage`, `--seit`, `--bis`) wirken vor Statistik/Sortierung/`--limit`; Statistik über alle gefilterten Werte, Tabelle neueste zuerst, auf `--limit` begrenzt. Echte leere Liste -> Exit 0 mit `anzahl: 0`; Quellhinweis oder Nicht-Liste im 200-Body -> Exit != 0 mit nächstem Schritt, nie `anzahl: 0`. Ungültiges Datumsformat/`seit > bis` -> Exit 2.

Textausgabe (Beispiel `--tage 30 --limit 5`):
```text
Preisverlauf Deutschland (30 Tage: 2026-11-23 bis 2026-12-22)
Aktuell: 155,79 €/100 L
Minimum: 151,79 €/100 L
Maximum: 162,04 €/100 L
Durchschnitt: 156,17 €/100 L
Veränderung: +1,53 €/100 L (+0,99 %)
2026-12-22: 155,79 €/100 L, Nachfrage 3,84
```

JSON: `{"land":"de","zeitraum":{"von":"2026-11-23","bis":"2026-12-22","tage":30},"aktuell":155.79,"minimum":151.79,"maximum":162.04,"durchschnitt":156.17299999999997,"veraenderung":{"eur":1.53,"prozent":0.9918},"werte":[{"datum":"2026-12-22","preis":155.79,"nachfrage":3.8367346938775513}],"anzahl":5,"gesamt":30}`.

## Unterbefehl `sorten`

Option `--land de|at|ch` (Default `de`). Quelle: `GET /api/kalkulation/init/<country_id>/1`. Textausgabe:
```text
Heizölsorten für Deutschland:
- Standard
- Super
- Ecotherm
- OMV Vitatherm
- Bio 10
Zahlungsarten: alle, bar bei Lieferung, EC-Karte bei Lieferung, auf Rechnung, PayPal, monatlich, SEPA-Lastschrift, Vorkasse
Lieferfristen: maximal, kurz (3 - 10 Werktage), Express 48 Std. (Mo-Fr), Express 24 Std. (Mo-Fr), Wunschtermin
```
JSON: `{"land":"de","sorten":["Standard",...],"zahlungsarten":["alle",...],"lieferfristen":["maximal",...]}`. Quellhinweis/Nicht-JSON -> Exit != 0 mit nächstem Schritt.

## Unterbefehl `watch <ort_oder_plz>`

Beobachtet Bestpreis/Top-Angebote wie `angebote` (Default Zahlung bar, Lieferung maximal, Schlauch 40 m, Tankwagen mit Hänger, 1 Abladestelle, kein Klimaneutral), speichert die stabile Signatur in der State-Datei und meldet Änderungen.

| Option | Werte / Default | Wirkung |
|---|---|---|
| `--zielpreis P` | Zahl >= 0 | Alarm, wenn Bestpreis <= P (€ bzw. CHF/100 L) |
| `--menge N` | Ganzzahl 500–32000, Default 3000 | Liefermenge |
| `--sorte NAME` | wie `angebote`, Default standard | Heizölsorte |
| `--land NAME` | de (Default), at, ch | Land |
| `--state PFAD` | Default `$HEIZOEL24_STATE_DIR/watch.json` | State-Datei (0600) |
| `--reset` | Flag | Bestehende Beobachtung vor der Abfrage löschen |
| `--json` | global | JSON-Ausgabe |

Die gespeicherte Signatur enthält nur stabile Felder: `plz`, `land`, `menge`, `sorte`, `best_preis_100l`, `best_haendler_id`, `anzahl` (keine Zeitstempel). Zwei identische Aufrufe direkt hintereinander melden `aenderung: false` und `veraenderungen: []`. Text enthält keine Formulierung „keine neuen“. Echte leere Angebotsliste -> Exit 0 mit `anzahl: 0`; Quellhinweis -> Exit != 0 mit nächstem Schritt, nie `anzahl: 0`.

JSON: `{"plz":"74072","land":"de","menge":3000,"sorte":"standard","anzahl":6,"best_preis_100l":152.9,"best_haendler_id":1209,"best_haendler":"Muster Energie GmbH","zielpreis":null,"ziel_erreicht":false,"aenderung":false,"veraenderungen":[],"top":[{"id":1209,"haendler":"Muster Energie GmbH","preis_pro_100l":152.9}]}`.

## Fehler- und Folgeseitenregeln (Zusammenfassung)

- Clientseitige Filter (Datum, Bewertung, Preis, RAL, Zahlung Rechnung/PayPal) werden vor Sortierung und `--limit` erzwungen. Bei `Link: <url>; rel="next"` werden Folgeseiten methodengleich nachgeladen (POST mit demselben Body), bis `--limit` passende Treffer erreicht sind oder die Quelle endet. Ohne `Link`-Header ist die Antwort die einzige Seite.
- Jeder Filterwert mit fester Wertemenge oder Format wird vor jedem Request geprüft; ungültig -> Exit 2 mit erlaubten Werten, nie `anzahl: 0`.
- Ein 200-Body mit Hinweistext (z. B. „zu viele Treffer“, „Suche einschränken“, „Eingabefehler“) statt erwarteter Liste ist ein Fehler mit nächstem Schritt, nie eine leere Trefferliste. Bei `watch` wird dann keine Änderung/„keine neuen“ gemeldet.
- Keine Tracebacks bei Fehlern, EOF oder Strg+C.
