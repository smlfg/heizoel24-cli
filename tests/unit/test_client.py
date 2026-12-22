"""Client- und Parser-Unit-Tests gegen die anonymisierten UX-Fixtures."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import requests

from heizoel24_cli.client import USER_AGENT, ApiClient
from heizoel24_cli.errors import NotFoundError, SourceError, UsageError
from heizoel24_cli.parsing import (
    parse_dealer_profile,
    parse_history_page,
    parse_init_response,
    parse_link_next,
    parse_offer_page,
)

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures" / "ux"


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class FakeResponse:
    def __init__(self, status=200, headers=None, payload=None, text=None):
        self.status_code = status
        self.headers = dict(headers or {})
        if text is not None:
            self._text = text
        elif payload is not None:
            self._text = json.dumps(payload, ensure_ascii=False)
        else:
            self._text = ""

    @property
    def text(self):
        return self._text

    @property
    def content(self):
        return self._text.encode("utf-8")

    def json(self):
        return json.loads(self._text)


class FakeSession:
    def __init__(self, handler):
        self.handler = handler
        self.headers = {}
        self.calls = []

    def request(self, method, url, json=None, timeout=None, allow_redirects=False):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "json": json,
                "timeout": timeout,
                "allow_redirects": allow_redirects,
            }
        )
        return self.handler(method, url, json)


def test_parse_link_next_relative_and_absolute():
    current = "http://127.0.0.1:8080/api/site/1/prices/history"
    assert (
        parse_link_next('</api/site/1/prices/history?page=2>; rel="next"', current)
        == "http://127.0.0.1:8080/api/site/1/prices/history?page=2"
    )
    assert parse_link_next(f'<{current}?page=3>; rel=next', current) == f"{current}?page=3"
    assert parse_link_next('<http://other.invalid/x>; rel="next"', current) is None
    assert parse_link_next(None, current) is None
    assert parse_link_next('<a>; rel="prev"', current) is None


def test_parse_fixtures():
    init = fixture("init_de.json")
    assert parse_init_response(init) is init
    assert parse_offer_page(fixture("berechnen_74072.json")) == fixture("berechnen_74072.json")["Items"]
    history = fixture("history_de.json")
    assert parse_history_page(history) == history
    assert parse_dealer_profile(fixture("haendler_1209.json"), 1209)["Name"] == "Muster Energie GmbH"


def test_parse_hinweis_und_kaputte_formen():
    with pytest.raises(NotFoundError, match="Zu viele Treffer"):
        parse_offer_page({"Message": "Zu viele Treffer – Suche einschränken"})
    with pytest.raises(NotFoundError, match="Eingabefehler"):
        parse_history_page({"error": "Eingabefehler – Suche einschränken"})
    with pytest.raises(SourceError):
        parse_offer_page(["falsch"])
    with pytest.raises(SourceError):
        parse_history_page("falsch")
    with pytest.raises(SourceError):
        parse_init_response({"Products": []})
    with pytest.raises(NotFoundError):
        parse_dealer_profile({"Message": "kaputt"}, 99)


def test_base_url_validierung():
    client = ApiClient(session=FakeSession(lambda *a: FakeResponse()))
    assert client.base_url == "https://www.heizoel24.de"
    with pytest.raises(UsageError):
        ApiClient(base_url="ftp://example.invalid")
    with pytest.raises(UsageError):
        ApiClient(base_url="nicht eine url")


def test_check_zipcode_gegen_fixture():
    payload = fixture("check_zipcode_74072.json")

    def handler(method, url, body):
        assert method == "POST"
        assert url.endswith("/api/location/check-zipcode")
        assert body == {"ZipCode": "74072", "CountryId": 1}
        return FakeResponse(200, {"Content-Type": "application/json"}, payload)

    session = FakeSession(handler)
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    assert client.check_zipcode("74072", 1) is True
    assert session.calls[0]["allow_redirects"] is False
    assert session.headers.get("User-Agent") in (None, USER_AGENT)


def test_get_offers_fixture_ohne_folgeseite():
    data = fixture("berechnen_74072.json")

    def handler(method, url, body):
        assert method == "POST"
        assert url == "http://127.0.0.1:1234/api/kalkulation/berechnen"
        assert body["ZipCode"] == "74072"
        return FakeResponse(200, {"Content-Type": "application/json"}, data)

    session = FakeSession(handler)
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    items = client.get_offers({"ZipCode": "74072"})
    assert len(items) == 6
    assert items[0]["Id"] == 1209


def test_get_offers_folgeseite_per_link():
    items = fixture("berechnen_74072.json")["Items"]

    def handler(method, url, body):
        if "page=2" in url:
            assert body == {"ZipCode": "74072", "Amount": 3000}
            return FakeResponse(
                200,
                {"Content-Type": "application/json"},
                {"Items": items[3:], "HasDefaultOffers": True},
            )
        return FakeResponse(
            200,
            {
                "Content-Type": "application/json",
                "Link": '</api/kalkulation/berechnen?page=2>; rel="next"',
            },
            {"Items": items[:3], "HasDefaultOffers": True},
        )

    session = FakeSession(handler)
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    combined = client.get_offers({"ZipCode": "74072", "Amount": 3000})
    assert len(combined) == len(items)
    assert [call["method"] for call in session.calls] == ["POST", "POST"]
    assert session.calls[1]["json"] == session.calls[0]["json"]


def test_get_history_folgeseite_per_link():
    items = fixture("history_de.json")

    def handler(method, url, body):
        page = 2 if "page=2" in url else 1
        if page == 1:
            return FakeResponse(
                200,
                {
                    "Content-Type": "application/json",
                    "Link": '</api/site/1/prices/history?page=2>; rel="next"',
                },
                items[:10],
            )
        return FakeResponse(200, {"Content-Type": "application/json"}, items[10:])

    session = FakeSession(handler)
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    combined = client.get_history(1)
    assert len(combined) == len(items)
    assert [call["method"] for call in session.calls] == ["GET", "GET"]


def test_get_history_quellhinweis_ist_fehler():
    session = FakeSession(
        lambda *a: FakeResponse(
            200,
            {"Content-Type": "application/json"},
            {"error": "Eingabefehler – Suche einschränken"},
        )
    )
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    with pytest.raises(NotFoundError):
        client.get_history(1)


def test_get_init_gegen_fixture():
    data = fixture("init_de.json")
    session = FakeSession(
        lambda method, url, body: FakeResponse(
            200, {"Content-Type": "application/json"}, data
        )
    )
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    assert client.get_init(1)["Products"][0]["DisplayName"] == "Standard"
    assert session.calls[0]["url"].endswith("/api/kalkulation/init/1/1")


def test_get_dealer_profile_gegen_fixture():
    data = fixture("haendler_1209.json")
    session = FakeSession(
        lambda method, url, body: FakeResponse(
            200, {"Content-Type": "application/json"}, data
        )
    )
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    profile = client.get_dealer_profile(1209)
    assert profile["Name"] == "Muster Energie GmbH"
    assert session.calls[0]["url"].endswith("/api/haendler/profil/basic/1209")


@pytest.mark.parametrize(
    "status,ctype,body",
    [
        (404, "application/json", '{"message":"Not Found"}'),
        (410, "application/json", '{"message":"Gone"}'),
        (302, "text/html", "<html>Redirect</html>"),
        (200, "text/html; charset=utf-8", "<html>Händlerprofil nicht verfügbar</html>"),
        (500, "application/problem+json", '{"title":"Fehler"}'),
    ],
)
def test_dealer_nicht_gefunden_formen(status, ctype, body):
    session = FakeSession(
        lambda method, url, b: FakeResponse(status, {"Content-Type": ctype}, text=body)
    )
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    with pytest.raises(NotFoundError) as excinfo:
        client.get_dealer_profile(999999)
    assert "nicht gefunden" in str(excinfo.value).lower()
    assert excinfo.value.exit_code == 1


def test_netzwerkfehler_wird_network_error():
    def handler(method, url, body):
        raise requests.ConnectionError("offline")

    client = ApiClient(base_url="http://127.0.0.1:1234", session=FakeSession(handler))
    with pytest.raises(Exception) as excinfo:
        client.check_zipcode("74072", 1)
    assert excinfo.value.exit_code == 3
    assert "nicht erreichbar" in str(excinfo.value).lower()


def test_nicht_json_antwort_ist_quellfehler():
    session = FakeSession(
        lambda *a: FakeResponse(
            200,
            {"Content-Type": "text/html; charset=utf-8"},
            text="<html><body>Wartung</body></html>",
        )
    )
    client = ApiClient(base_url="http://127.0.0.1:1234", session=session)
    with pytest.raises(SourceError):
        client.check_zipcode("74072", 1)
