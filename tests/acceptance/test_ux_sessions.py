"""Akzeptanztests aus den Sitzungen in docs/UX.md (gegen den Fake-Server)."""

from __future__ import annotations

from pathlib import Path

from support import REPO, FakeServer, load_ux_spec, run_tool

SPEC = load_ux_spec()


def run_ux(args: list[str], home: Path, *, tty: bool = True):
    with FakeServer(SPEC, REPO) as server:
        result = run_tool(args, server.base_url, home, tty=tty)
        requests = list(server.requests)
    assert "Traceback (most recent call last)" not in result.output
    return result, requests


def test_sitzung1_installation_und_erste_preisabfrage(tmp_path):
    result, requests = run_ux(["angebote", "74072"], tmp_path)
    assert result.returncode == 0, result.output
    assert "Heizöl-Angebote für 74072 (Deutschland)" in result.output
    assert "Menge: 3000 Liter, Sorte: Standard, Abladestellen: 1" in result.output
    assert "1. Muster Energie GmbH – 152,90 €/100 L" in result.output
    assert "gesamt 4.587,00 €" in result.output
    assert "Bewertung 99 % (160)" in result.output
    assert "Lieferung 60 Tage" in result.output
    assert "2. Beispiel Ölhandel GmbH – 152,92 €/100 L" in result.output
    assert "6 Angebote, sortiert nach Preis" in result.output
    assert any(req.path == "/api/location/check-zipcode" for req in requests)
    assert any(req.path == "/api/kalkulation/berechnen" for req in requests)


def test_sitzung2_angebote_nach_stadt_und_filtern(tmp_path):
    result, requests = run_ux(
        [
            "angebote",
            "Heilbronn",
            "--menge",
            "3000",
            "--sorte",
            "standard",
            "--zahlung",
            "rechnung",
            "--min-bewertung",
            "95",
        ],
        tmp_path,
    )
    assert result.returncode == 0, result.output
    assert "Heizöl-Angebote für 74072 (Deutschland)" in result.output
    assert "Menge: 3000 Liter, Sorte: Standard, Abladestellen: 1" in result.output
    assert "Muster Energie GmbH" in result.output
    assert "Sonnenhang Energie GmbH – 159,22 €/100 L" in result.output
    assert "4 Angebote, sortiert nach Preis" in result.output
    assert "Grosshandel Musterstadt AG" not in result.output
    assert "Sparöl Handels GmbH" not in result.output
    berechnen = [req for req in requests if req.path == "/api/kalkulation/berechnen"]
    assert berechnen
    assert "74072" in berechnen[0].raw_body.decode("utf-8")


def test_sitzung3_haendlerprofil_anzeigen(tmp_path):
    result, requests = run_ux(["haendler", "1209"], tmp_path)
    assert result.returncode == 0, result.output
    assert "Händler: Muster Energie GmbH" in result.output
    assert "Adresse: Beispielstraße 6, 74072 Beispielstadt" in result.output
    assert "Aktiv seit: Februar 2019 (mehr als 7 Jahre)" in result.output
    assert "Bewertung: 99 % (160 Bewertungen)" in result.output
    assert "RAL-Gütezeichen: nein, TopTen: nein" in result.output
    assert "Sorten: Standard, Super" in result.output
    assert "Zahlungsarten: bar bei Lieferung, EC-Karte bei Lieferung, auf Rechnung, PayPal, monatlich, Vorkasse" in result.output
    assert "Profil: /heizoelhaendler/beispiel/74072/1209/1558-muster-energie" in result.output
    assert any(req.path == "/api/haendler/profil/basic/1209" for req in requests)


def test_sitzung4_preisentwicklung_und_trend(tmp_path):
    result, requests = run_ux(["verlauf", "--tage", "30", "--limit", "5"], tmp_path)
    assert result.returncode == 0, result.output
    assert "Preisverlauf Deutschland (30 Tage: 2026-11-23 bis 2026-12-22)" in result.output
    assert "Aktuell: 155,79 €/100 L" in result.output
    assert "Minimum: 151,79 €/100 L" in result.output
    assert "Maximum: 162,04 €/100 L" in result.output
    assert "Durchschnitt: 156,17 €/100 L" in result.output
    assert "Veränderung: +1,53 €/100 L (+0,99 %)" in result.output
    assert "2026-12-22: 155,79 €/100 L, Nachfrage 3,84" in result.output
    assert "2026-12-21: 155,57 €/100 L, Nachfrage 23,00" in result.output
    assert "2026-12-18: 156,63 €/100 L, Nachfrage 15,80" in result.output
    assert "2026-12-17" not in result.output
    assert any(req.path == "/api/site/1/prices/history" for req in requests)


def test_sitzung5_sorten_und_optionen(tmp_path):
    result, requests = run_ux(["sorten"], tmp_path)
    assert result.returncode == 0, result.output
    assert "Heizölsorten für Deutschland:" in result.output
    for sorte in ("Standard", "Super", "Ecotherm", "OMV Vitatherm", "Bio 10"):
        assert f"- {sorte}" in result.output
    assert "Zahlungsarten: alle, bar bei Lieferung, EC-Karte bei Lieferung, auf Rechnung, PayPal, monatlich, SEPA-Lastschrift, Vorkasse" in result.output
    assert "Lieferfristen: maximal, kurz (3 - 10 Werktage), Express 48 Std. (Mo-Fr), Express 24 Std. (Mo-Fr), Wunschtermin" in result.output
    assert any(req.path == "/api/kalkulation/init/1/1" for req in requests)


def test_hilfe_und_version(tmp_path):
    with FakeServer(SPEC, REPO) as server:
        help_result = run_tool(["--help"], server.base_url, tmp_path, tty=False)
        version_result = run_tool(["--version"], server.base_url, tmp_path, tty=False)
    assert help_result.returncode == 0
    assert "angebote" in help_result.output
    assert version_result.returncode == 0
    assert version_result.output.strip()
