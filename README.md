# heizoel24-cli

Live-Heizölpreise und Händlerangebote von HeizOel24 (www.heizoel24.de) im Terminal – für Deutschland, Österreich und die Schweiz. Read-only, ohne Login und ohne Bestellungen.

## Schnellstart

```bash
pipx install git+https://github.com/smlfg/heizoel24-cli
heizoel24 angebote 74072
heizoel24 angebote Heilbronn --menge 3000 --sorte standard --zahlung rechnung --min-bewertung 95
heizoel24 verlauf --tage 30 --limit 5
```

Orte und Postleitzahlen werden positional übergeben, ebenso Händlernummern oder Namen. Alle Befehle sind read-only: `angebote`, `haendler`, `verlauf`, `sorten` und `watch` lesen nur und lösen nie eine Bestellung aus.

Die Basis-URL lässt sich für Tests oder einen lokalen Fake-Server über `HEIZOEL24_BASE_URL` überschreiben (Default `https://www.heizoel24.de`).

## Befehle

- `heizoel24 angebote <ort_oder_plz>` – regionale Händlerangebote für 500–32.000 Liter, mit Filtern nach Sorte, Zahlung, Lieferfrist, Tankwagen, Schlauch, Bewertung, Preis und RAL
- `heizoel24 haendler <id_oder_name>` – Händlerprofil mit Adresse, Bewertung, Sorten und Zahlungsarten
- `heizoel24 verlauf` – 90-Tage-Preisentwicklung und Nachfrageindex
- `heizoel24 sorten` – Sorten, Zahlungsarten und Lieferfristen je Land
- `heizoel24 watch <ort_oder_plz>` – Preisänderungen und Zielpreis-Alarm

## Tests

```bash
python3 tests/harness/ux_spec.py docs/UX.md
python3 tests/harness/ux_check.py . --spec-only
```

Das Projekt steht unter der MIT-Lizenz (Copyright smlfg).
