# UX-Gate Bericht

- Datum: 2026-12-22
- Tool: `heizoel24`
- Repo: `smlfg/heizoel24-cli`

## Kommandos und Exit-Codes

| Kommando | Exit-Code | Ergebnis |
|---|---|---|
| `python3 tests/harness/ux_check.py . --report scratch/ux_check.md` | 0 | PASS |
| `python3 tests/harness/ux_session.py . --report scratch/ux_session.md` | 0 | PASS |

## ux_check.py

| ID | Ergebnis | Befund |
|---|---|---|
| UX00 | PASS | 7 Request(s) am Fake-Server, keine Fremdverbindung |
| UX01 | PASS | docs/UX.md: 5 Sitzungen, 0 formsteps |
| UX02 | PASS | keine Credential-Env-Variablen gefunden |
| UX03 | PASS | --help, --version und 5 Unterkommandos mit Exit 0 |
| UX04 | PASS | 5 Unterkommandos ohne Pflicht-Option statt positional |
| UX05 | PASS | 5 Sitzungen ohne JSON/Traceback im TTY |
| UX06 | PASS | Schnellstart: 5 Tool-Befehle, Installation passt |
| UX07 | PASS | keine ux-formsteps, keine schreibende Aktion |
| UX08 | PASS | keine ux-formsteps, keine schreibende Aktion |
| UX09 | SKIP | keine schreibende Sitzung |

## ux_session.py

| Sitzung | Lauf | Ergebnis | Befund |
|---|---|---|---|
| Installation und erste Preisabfrage | 1 | PASS | OK |
| Angebote nach Stadt und Filtern suchen | 1 | PASS | OK |
| Händlerprofil anzeigen | 1 | PASS | OK |
| Preisentwicklung und Trend abrufen | 1 | PASS | OK |
| Sorten und Optionen anzeigen | 1 | PASS | OK |
