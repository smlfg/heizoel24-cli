"""Fehlerpfade für den Detailabruf `haendler` (nicht gefunden in allen Formen)."""

from __future__ import annotations

import pytest

from support import StubServer, run_tool


def _unknown_dealer_server(status: int, content_type: str, body, headers=None) -> StubServer:
    server = StubServer()
    server.add(
        "GET",
        "/api/haendler/profil/basic/999999",
        body,
        status=status,
        content_type=content_type,
        headers=headers,
    )
    server.add(
        "GET",
        "/",
        "<!doctype html><html><body>Startseite</body></html>",
        status=200,
        content_type="text/html; charset=utf-8",
    )
    server.add(
        "GET",
        "/suche",
        "<!doctype html><html><body>Suche</body></html>",
        status=200,
        content_type="text/html; charset=utf-8",
    )
    return server


@pytest.mark.parametrize(
    "case,status,content_type,body,headers",
    [
        ("404", 404, "application/json", '{"message":"Not Found"}', None),
        ("410", 410, "application/json", '{"message":"Gone"}', None),
        (
            "302",
            302,
            "text/html; charset=utf-8",
            "<html><body>Weiterleitung zur Startseite</body></html>",
            {"Location": "/"},
        ),
        (
            "text/html",
            200,
            "text/html; charset=utf-8",
            "<!doctype html><html><body>Händlerprofil nicht verfügbar</body></html>",
            None,
        ),
    ],
    ids=["404", "410", "302", "text/html"],
)
def test_haendler_unbekannte_id_nicht_gefunden(tmp_path, case, status, content_type, body, headers):
    server = _unknown_dealer_server(status, content_type, body, headers)
    with server:
        result = run_tool(["haendler", "999999"], server.base_url, tmp_path, tty=True)
        requested = [req.path for req in server.requests]
    output = result.output
    lowered = output.lower()
    assert result.returncode == 1, f"{case}: Exit {result.returncode}\n{output}"
    assert "nicht gefunden" in lowered, f"{case}: fehlt 'nicht gefunden'\n{output}"
    assert "nächster schritt" in lowered, f"{case}: fehlt nächster Schritt\n{output}"
    assert "heizoel24" in lowered, f"{case}: nächster Schritt nennt kein Kommando\n{output}"
    assert "Traceback (most recent call last)" not in output
    assert "/api/haendler/profil/basic/999999" in requested


def test_angebote_monatlich_quelle_400_ist_klarer_hinweis(tmp_path):
    server = StubServer()
    server.add_json("POST", "/api/location/check-zipcode", True)
    server.add_json(
        "POST",
        "/api/kalkulation/berechnen",
        {"error": "Bad Request"},
        status=400,
    )
    with server:
        result = run_tool(
            ["angebote", "74072", "--zahlung", "monatlich", "--json"],
            server.base_url,
            tmp_path,
            tty=True,
        )
    assert result.returncode == 2, result.output
    assert "monatlich" in result.output.lower()
    assert "nicht angeboten" in result.output.lower()
    assert "naechster_schritt" in result.output.lower() or "nächster schritt" in result.output.lower()
    assert "Traceback (most recent call last)" not in result.output
    import re
    assert not re.search(r'"anzahl"\s*:\s*0', result.output)


def test_haendler_unbekannter_name_mit_plz_nicht_gefunden(tmp_path):
    server = StubServer()
    server.add_json("POST", "/api/location/check-zipcode", True)
    server.add_json("POST", "/api/kalkulation/berechnen", {"Items": [], "HasDefaultOffers": False})
    with server:
        result = run_tool(
            ["haendler", "Gibt Es Nicht", "--plz", "74072"],
            server.base_url,
            tmp_path,
            tty=True,
        )
    assert result.returncode == 1, result.output
    assert "nicht gefunden" in result.output.lower(), result.output
    assert "nächster schritt" in result.output.lower(), result.output
    assert "Traceback (most recent call last)" not in result.output
