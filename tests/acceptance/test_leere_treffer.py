"""Echte leere Treffer vs. Quellhinweis im 200-Body vs. ungültiger Filterwert."""

from __future__ import annotations

import json
import re

import pytest

from support import StubServer, run_tool


def assert_json_error(result, *, forbidden_anzahl_zero: bool = True):
    combined = result.output
    lowered = combined.lower()
    assert result.returncode != 0, f"unerwartet Exit 0\n{combined}"
    assert "Traceback (most recent call last)" not in combined
    assert "nächster schritt" in lowered or "naechster_schritt" in lowered, combined
    if forbidden_anzahl_zero:
        assert not re.search(r'"anzahl"\s*:\s*0', combined), combined


def _offers_server(items, *, hint: bool = False) -> StubServer:
    server = StubServer()
    server.add_json("POST", "/api/location/check-zipcode", True)
    if hint:
        server.add_json(
            "POST",
            "/api/kalkulation/berechnen",
            {"Message": "Zu viele Treffer – Suche einschränken"},
        )
    else:
        server.add_json(
            "POST",
            "/api/kalkulation/berechnen",
            {"Items": items, "HasDefaultOffers": False},
        )
    return server


def _history_server(body) -> StubServer:
    server = StubServer()
    server.add_json("GET", "/api/site/1/prices/history", body)
    return server


# (a) echte "keine Treffer"-Antworten der Quelle -> Exit 0, anzahl 0


def test_angebote_echte_leere_trefferliste(tmp_path):
    server = _offers_server([])
    with server:
        result = run_tool(["angebote", "74072", "--json"], server.base_url, tmp_path)
    assert result.returncode == 0, result.output
    data = json.loads(result.stdout)
    assert data["anzahl"] == 0
    assert data["angebote"] == []


def test_verlauf_echte_leere_trefferliste(tmp_path):
    server = _history_server([])
    with server:
        result = run_tool(["verlauf", "--json"], server.base_url, tmp_path)
    assert result.returncode == 0, result.output
    data = json.loads(result.stdout)
    assert data["anzahl"] == 0
    assert data["werte"] == []


def test_watch_echte_leere_trefferliste(tmp_path):
    server = _offers_server([])
    with server:
        result = run_tool(["watch", "74072", "--json"], server.base_url, tmp_path / "home")
    assert result.returncode == 0, result.output
    data = json.loads(result.stdout)
    assert data["anzahl"] == 0
    assert "keine neuen" not in result.output.lower()
    assert not re.search(r'"anzahl"\s*:\s*[1-9]', result.output)


# (b) Quellhinweis im 200-Body statt Ergebnissen -> Fehler, nie anzahl 0


def test_angebote_quellhinweis_im_200_body_ist_fehler(tmp_path):
    server = _offers_server([], hint=True)
    with server:
        result = run_tool(["angebote", "74072", "--json"], server.base_url, tmp_path)
    assert_json_error(result)
    assert "zu viele treffer" in result.output.lower() or "suche einschr" in result.output.lower()


def test_verlauf_quellhinweis_im_200_body_ist_fehler(tmp_path):
    server = _history_server({"error": "Eingabefehler – Suche einschränken"})
    with server:
        result = run_tool(["verlauf", "--json"], server.base_url, tmp_path)
    assert_json_error(result)


def test_watch_quellhinweis_im_200_body_ist_fehler(tmp_path):
    server = _offers_server([], hint=True)
    with server:
        result = run_tool(["watch", "74072", "--json"], server.base_url, tmp_path / "home")
    assert_json_error(result)
    assert "keine neuen" not in result.output.lower()


# (c) ungültiger Filterwert mit fester Wertemenge/Format -> Exit 2, kein Request


@pytest.mark.parametrize(
    "args",
    [
        ["angebote", "74072", "--sorte", "quark", "--json"],
        ["angebote", "74072", "--zahlung", "bitcoin", "--json"],
        ["angebote", "74072", "--land", "xx", "--json"],
        ["angebote", "74072", "--menge", "100", "--json"],
        ["angebote", "74072", "--sort", "zufall", "--json"],
        ["verlauf", "--tage", "999", "--json"],
        ["verlauf", "--seit", "2026-13-99", "--json"],
    ],
)
def test_ungueltiger_filterwert_ist_usage_fehler(tmp_path, args):
    with _offers_server([]) as server:
        result = run_tool(args, server.base_url, tmp_path)
        requests = list(server.requests)
    assert result.returncode == 2, result.output
    assert "Traceback (most recent call last)" not in result.output
    assert not re.search(r'"anzahl"\s*:\s*0', result.output)
    assert requests == []


def test_unbekannter_ortsname_ist_usage_fehler_mit_plz_hinweis(tmp_path):
    with _offers_server([]) as server:
        result = run_tool(["angebote", "Atlantis", "--json"], server.base_url, tmp_path)
        requests = list(server.requests)
    assert result.returncode == 2, result.output
    assert "plz" in result.output.lower()
    assert "Traceback (most recent call last)" not in result.output
    assert requests == []
