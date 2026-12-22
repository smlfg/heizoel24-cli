"""Fehlervertrag, Hilfe/Version und robuste Zustands-/Watch-Helfer."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from heizoel24_cli import cli
from heizoel24_cli.errors import UsageError
from heizoel24_cli.formatting import format_number_de, format_signed_de


def _json_error(capsys):
    captured = capsys.readouterr()
    assert captured.out == ""
    payload = json.loads(captured.err)
    assert set(payload) == {"fehler", "naechster_schritt", "exit_code"}
    assert "Traceback (most recent call last)" not in captured.err
    return payload


def test_hilfe_und_version_exit_null(capsys):
    assert cli.main(["--version"]) == 0
    version_out = capsys.readouterr().out
    assert "heizoel24" in version_out and "0.1.0" in version_out

    assert cli.main(["--help"]) == 0
    help_out = capsys.readouterr().out
    for command in ("angebote", "haendler", "verlauf", "sorten", "watch"):
        assert command in help_out

    for command in ("angebote", "haendler", "verlauf", "sorten", "watch"):
        assert cli.main([command, "--help"]) == 0
        assert capsys.readouterr().out


@pytest.mark.parametrize(
    "argv,expected_code",
    [
        ([], 2),
        (["gibtsnicht", "--json"], 2),
        (["angebote", "74072", "--sorte", "quark", "--json"], 2),
        (["angebote", "74072", "--menge", "499", "--json"], 2),
        (["angebote", "Atlantis", "--json"], 2),
        (["angebote", "74072", "--max-preis", "nan", "--json"], 2),
        (["haendler", "Gibt Es Nicht", "--json"], 2),
        (["verlauf", "--tage", "999", "--json"], 2),
        (["verlauf", "--seit", "2026-13-99", "--json"], 2),
        (["watch", "74072", "--state", "   ", "--json"], 2),
    ],
)
def test_usage_fehler_als_json_auf_stderr(capsys, argv, expected_code):
    assert cli.main(argv) == expected_code
    payload = _json_error(capsys)
    assert payload["exit_code"] == expected_code
    assert payload["naechster_schritt"]


def test_textfehler_nennen_naechsten_schritt(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_stdout_is_tty", lambda: True)
    assert cli.main(["angebote", "Atlantis"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Fehler:" in captured.err
    assert "Nächster Schritt:" in captured.err
    assert "PLZ" in captured.err
    assert "Traceback" not in captured.err


def test_ungueltige_heute_env_ist_usage_fehler(monkeypatch, capsys):
    monkeypatch.setenv("HEIZOEL24_HEUTE", "22.12.2026")
    assert cli.main(["verlauf", "--json"]) == 2
    payload = _json_error(capsys)
    assert "HEIZOEL24_HEUTE" in payload["fehler"]


def test_ungueltige_base_url_ist_usage_fehler(monkeypatch, capsys):
    monkeypatch.setenv("HEIZOEL24_BASE_URL", "ftp://example.invalid")
    assert cli.main(["angebote", "74072", "--json"]) == 2
    payload = _json_error(capsys)
    assert "Basis-URL" in payload["fehler"]


def test_strg_c_ohne_traceback(monkeypatch, capsys):
    def interrupt(_args):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "_dispatch", interrupt)
    assert cli.main(["angebote", "74072"]) == 130
    captured = capsys.readouterr()
    assert "Abgebrochen" in captured.err
    assert "Traceback" not in captured.err


def test_unerwarteter_fehler_ohne_traceback(monkeypatch, capsys):
    def boom(_args):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(cli, "_dispatch", boom)
    assert cli.main(["angebote", "74072", "--json"]) == 3
    payload = _json_error(capsys)
    assert payload["exit_code"] == 3


def test_watch_state_pfad_und_rechte(tmp_path, monkeypatch):
    monkeypatch.delenv("HEIZOEL24_STATE_DIR", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    args = cli._build_parser().parse_args(["watch", "74072"])
    path = cli._watch_state_path(args)
    assert path == tmp_path / "config" / "heizoel24-cli" / "watch.json"

    signature = {
        "plz": "74072",
        "land": "de",
        "menge": 3000,
        "sorte": "standard",
        "best_preis_100l": 152.9,
        "best_haendler_id": 1209,
        "anzahl": 6,
    }
    cli._save_watch_state(path, signature)
    assert cli._load_watch_state(path) == signature
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert "timestamp" not in stored and "zeitpunkt" not in stored

    cli._remove_watch_state(path)
    assert cli._load_watch_state(path) is None
    cli._remove_watch_state(path)


def test_zahlenformatierung():
    assert format_number_de(4587.0) == "4.587,00"
    assert format_number_de(152.9, thousands=False) == "152,90"
    assert format_signed_de(1.53) == "+1,53"
    assert format_signed_de(-0.9918) == "-0,99"


def test_city_und_land_validierung(tmp_path, monkeypatch, capsys):
    from heizoel24_cli import data

    assert data.resolve_location("Muenchen", None) == ("80331", "de")
    assert data.resolve_location("Zuerich", None) == ("8001", "ch")
    assert data.resolve_location("Wien", None) == ("1010", "at")
    with pytest.raises(UsageError):
        data.resolve_location("Atlantis", None)
    with pytest.raises(UsageError):
        data.resolve_location("1010", "de")
    with pytest.raises(UsageError):
        data.resolve_product("ch", "standard")
