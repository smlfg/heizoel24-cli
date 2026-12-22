# UX-Spec: heizoel24

`heizoel24` zeigt Live-Heizölpreise und Händlerangebote von HeizOel24 (www.heizoel24.de) im Terminal. Das Tool ist vollständig read-only: Es gibt keinen Login, keine Bestellungen und keine schreibenden API-Aufrufe. Deshalb enthält die Spec nur lesende Sitzungen (kein `ux-formsteps`); UX09 wird als read-only (SKIP) behandelt.

Alle Befehle sind so abtippbar, wie ein Mensch sie im Terminal eingibt. Ortsnamen und PLZ werden positional übergeben, Filter als lesbare Namen statt interner IDs. Der Basis-URL-Default `https://www.heizoel24.de` ist über `HEIZOEL24_BASE_URL` überschreibbar (für Fake-Server/Tests). Für deterministische Datumsfilter setzt die Testumgebung `HEIZOEL24_HEUTE=2026-12-22`.

## Meta

```ux-meta
{"tool": "heizoel24",
 "install": "pipx install git+https://github.com/smlfg/heizoel24-cli",
 "base_url_env": "HEIZOEL24_BASE_URL",
 "env": {"HEIZOEL24_HEUTE": "2026-12-22"},
 "credential_env": []}
```

## Sitzungen

### Installation und erste Preisabfrage

Nach der Installation per `pipx` fragt der Mensch direkt mit einer PLZ die günstigsten Händlerangebote ab. Die Ausgabe nennt Ort, Menge, Sorte und je Angebot Händler, Preis pro 100 Liter, Gesamtpreis, Bewertung und Lieferzeit.

```ux-session
$ pipx install git+https://github.com/smlfg/heizoel24-cli
$ heizoel24 angebote 74072
< Heizöl-Angebote für 74072 (Deutschland)
< Menge: 3000 Liter, Sorte: Standard, Abladestellen: 1
< 1. Muster Energie GmbH – 152,90 €/100 L, gesamt 4.587,00 €, Bewertung 99 % (160), Lieferung 60 Tage
< 2. Beispiel Ölhandel GmbH – 152,92 €/100 L, gesamt 4.587,60 €, Bewertung 99 % (6065), Lieferung 60 Tage
< 6 Angebote, sortiert nach Preis
! exit 0
```

### Angebote nach Stadt und Filtern suchen

Der Ort kann auch als Name positional angegeben werden (Umlaute und `ae/oe/ue/ss` sind egal). Filter werden vor der Sortierung und vor `--limit` angewendet; hier nur Angebote auf Rechnung mit mindestens 95 % Bewertung.

```ux-session
$ heizoel24 angebote Heilbronn --menge 3000 --sorte standard --zahlung rechnung --min-bewertung 95
< Heizöl-Angebote für 74072 (Deutschland)
< Menge: 3000 Liter, Sorte: Standard, Abladestellen: 1
< 1. Muster Energie GmbH – 152,90 €/100 L, gesamt 4.587,00 €, Bewertung 99 % (160), Lieferung 60 Tage
< 4. Sonnenhang Energie GmbH – 159,22 €/100 L, gesamt 4.776,60 €, Bewertung 96 % (1586), Lieferung 30 Tage
< 4 Angebote, sortiert nach Preis
! exit 0
```

### Händlerprofil anzeigen

Ein Händlerprofil wird über die Händlernummer oder den Namen (mit `--plz`) aufgerufen. Die Ausgabe zeigt Adresse, Aktiv seit, Bewertung, RAL/TopTen, Sorten, Zahlungsarten und den Profil-Link.

```ux-session
$ heizoel24 haendler 1209
< Händler: Muster Energie GmbH
< Adresse: Beispielstraße 6, 74072 Beispielstadt
< Aktiv seit: Februar 2019 (mehr als 7 Jahre)
< Bewertung: 99 % (160 Bewertungen)
< RAL-Gütezeichen: nein, TopTen: nein
< Sorten: Standard, Super
< Zahlungsarten: bar bei Lieferung, EC-Karte bei Lieferung, auf Rechnung, PayPal, monatlich, Vorkasse
< Profil: /heizoelhaendler/beispiel/74072/1209/1558-muster-energie
! exit 0
```

### Preisentwicklung und Trend abrufen

Der Preisverlauf der letzten 30 Tage zeigt Zusammenfassung (Aktuell, Min, Max, Durchschnitt, Veränderung) und die neuesten Tageswerte mit Nachfrageindex.

```ux-session
$ heizoel24 verlauf --tage 30 --limit 5
< Preisverlauf Deutschland (30 Tage: 2026-11-23 bis 2026-12-22)
< Aktuell: 155,79 €/100 L
< Minimum: 151,79 €/100 L
< Maximum: 162,04 €/100 L
< Durchschnitt: 156,17 €/100 L
< Veränderung: +1,53 €/100 L (+0,99 %)
< 2026-12-22: 155,79 €/100 L, Nachfrage 3,84
< 2026-12-21: 155,57 €/100 L, Nachfrage 23,00
< 2026-12-20: 155,90 €/100 L, Nachfrage 11,51
< 2026-12-19: 156,16 €/100 L, Nachfrage 11,04
< 2026-12-18: 156,63 €/100 L, Nachfrage 15,80
! exit 0
```

### Sorten und Optionen anzeigen

`sorten` liest die verfügbaren Heizölsorten, Zahlungsarten und Lieferfristen live aus der Konfigurations-API. Mit `--land at` oder `--land ch` erscheinen die Optionen für Österreich bzw. die Schweiz.

```ux-session
$ heizoel24 sorten
< Heizölsorten für Deutschland:
< - Standard
< - Super
< - Ecotherm
< - OMV Vitatherm
< - Bio 10
< Zahlungsarten: alle, bar bei Lieferung, EC-Karte bei Lieferung, auf Rechnung, PayPal, monatlich, SEPA-Lastschrift, Vorkasse
< Lieferfristen: maximal, kurz (3 - 10 Werktage), Express 48 Std. (Mo-Fr), Express 24 Std. (Mo-Fr), Wunschtermin
! exit 0
```

## Lesende Routen

Alle Routen, die die Sitzungen gegen den Fake-Server brauchen. Die Antworten sind aus echten Live-Antworten gekürzt und anonymisiert (Händlernamen, Adressen und Bewertungstexte durch Beispielwerte ersetzt; Preise und Datumsreihen aus dem Live-Mitschnitt).

```ux-routes
[{"method":"POST","path":"/api/location/check-zipcode","response":"tests/fixtures/ux/check_zipcode_74072.json","status":200,"content_type":"application/json"},
 {"method":"POST","path":"/api/kalkulation/berechnen","response":"tests/fixtures/ux/berechnen_74072.json","status":200,"content_type":"application/json"},
 {"method":"GET","path":"/api/haendler/profil/basic/1209","response":"tests/fixtures/ux/haendler_1209.json","status":200,"content_type":"application/json"},
 {"method":"GET","path":"/api/site/1/prices/history","response":"tests/fixtures/ux/history_de.json","status":200,"content_type":"application/json"},
 {"method":"GET","path":"/api/kalkulation/init/1/1","response":"tests/fixtures/ux/init_de.json","status":200,"content_type":"application/json"}]
```
