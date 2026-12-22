"""Clientseitige Filter vor Limit über mindestens zwei Folgeseiten (page 1/2)."""

from __future__ import annotations

import json

from support import REPO, StubServer, fixture_json, json_response, run_tool

FIXTURE = REPO / "tests" / "fixtures" / "ux"


def parse_json(result):
    assert result.returncode == 0, result.output
    assert "Traceback (most recent call last)" not in result.output
    data = json.loads(result.stdout)
    assert isinstance(data, dict)
    return data


def history_server() -> StubServer:
    items = fixture_json("history_de.json")
    newest_first = sorted(items, key=lambda item: item["DateTime"], reverse=True)
    first_page = newest_first[:10]
    second_page = newest_first[10:]
    assert len(first_page) == 10
    assert len(second_page) > 10

    server = StubServer()

    def handler(request):
        page = int(request.query_params().get("page", ["1"])[0])
        if page == 1:
            return json_response(
                first_page,
                headers={"Link": '</api/site/1/prices/history?page=2>; rel="next"'},
            )
        if page == 2:
            return json_response(second_page)
        return json_response([], status=404)

    server.add_handler("GET", "/api/site/1/prices/history", handler)
    return server


def dates(data) -> list[str]:
    return [entry["datum"] for entry in data["werte"]]


def test_verlauf_filter_tage_limit_laedt_folgeseite_nach(tmp_path):
    with history_server() as server:
        result = run_tool(
            ["verlauf", "--tage", "30", "--limit", "15", "--json"],
            server.base_url,
            tmp_path,
        )
        pages = [req.query_params().get("page", ["1"])[0] for req in server.requests]
    data = parse_json(result)
    assert pages == ["1", "2"]
    assert len(data["werte"]) == 15
    assert data["anzahl"] == 15
    values = dates(data)
    assert len(set(values)) == 15
    assert all("2026-11-23" <= day <= "2026-12-22" for day in values)
    assert values[0] == "2026-12-22"


def test_verlauf_filter_seit_bis_limit_laedt_folgeseite_nach(tmp_path):
    with history_server() as server:
        result = run_tool(
            [
                "verlauf",
                "--seit",
                "2026-11-23",
                "--bis",
                "2026-11-27",
                "--limit",
                "3",
                "--json",
            ],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert len(data["werte"]) == 3
    values = dates(data)
    assert len(set(values)) == 3
    assert all("2026-11-23" <= day <= "2026-11-27" for day in values)


def test_verlauf_filter_bis_limit_laedt_folgeseite_nach(tmp_path):
    with history_server() as server:
        result = run_tool(
            ["verlauf", "--bis", "2026-11-30", "--limit", "5", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert len(data["werte"]) == 5
    values = dates(data)
    assert len(set(values)) == 5
    assert all("2026-11-23" <= day <= "2026-11-30" for day in values)


def test_verlauf_explizite_seit_bis_ohne_tage_nicht_gekappt(tmp_path):
    with history_server() as server:
        result = run_tool(
            [
                "verlauf",
                "--seit",
                "2026-10-01",
                "--bis",
                "2026-10-15",
                "--json",
            ],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert data["zeitraum"] == {"von": "2026-10-01", "bis": "2026-10-15", "tage": 15}
    assert data["gesamt"] == 15
    assert data["anzahl"] == 15
    values = dates(data)
    assert min(values) == "2026-10-01"
    assert max(values) == "2026-10-15"


def test_verlauf_readme_zeitraum_ohne_tage_ab_seit(tmp_path):
    with history_server() as server:
        result = run_tool(
            [
                "verlauf",
                "--seit",
                "2026-11-01",
                "--bis",
                "2026-12-22",
                "--limit",
                "5",
                "--json",
            ],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert data["zeitraum"]["von"] == "2026-11-01"
    assert data["anzahl"] == 5
    values = dates(data)
    assert values[0] == "2026-12-22"
    assert all(day >= "2026-11-01" for day in values)


def test_verlauf_tage_und_seit_nutzt_spaetere_grenze(tmp_path):
    with history_server() as server:
        result = run_tool(
            ["verlauf", "--tage", "30", "--seit", "2026-10-01", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert data["zeitraum"] == {"von": "2026-11-23", "bis": "2026-12-22", "tage": 30}
    assert data["gesamt"] == 30


def test_verlauf_ohne_filter_limit_groesser_erste_seite_eindeutig(tmp_path):
    with history_server() as server:
        result = run_tool(
            ["verlauf", "--tage", "92", "--limit", "15", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    values = dates(data)
    assert len(values) == 15
    assert len(set(values)) == 15


def offers_by_id():
    data = fixture_json("berechnen_74072.json")
    return {item["Id"]: item for item in data["Items"]}


def offers_server(first_ids: list[int], second_ids: list[int]) -> StubServer:
    offers = offers_by_id()
    first_page = [offers[item_id] for item_id in first_ids]
    second_page = [offers[item_id] for item_id in second_ids]

    server = StubServer()
    server.add_json("POST", "/api/location/check-zipcode", True)

    def handler(request):
        page = int(request.query_params().get("page", ["1"])[0])
        if request.body:
            json.loads(request.body.decode("utf-8"))
        if page == 1:
            return json_response(
                {"Items": first_page, "HasDefaultOffers": True},
                headers={"Link": '</api/kalkulation/berechnen?page=2>; rel="next"'},
            )
        if page == 2:
            return json_response({"Items": second_page, "HasDefaultOffers": True})
        return json_response({"Items": [], "HasDefaultOffers": False}, status=404)

    server.add_handler("POST", "/api/kalkulation/berechnen", handler)
    return server


def test_angebote_min_bewertung_limit_ueber_zwei_seiten(tmp_path):
    server = offers_server([1003, 1004, 1006], [1209, 1002, 1005])
    with server:
        result = run_tool(
            ["angebote", "74072", "--min-bewertung", "98", "--limit", "3", "--json"],
            server.base_url,
            tmp_path,
        )
        pages = [req.query_params().get("page", ["1"])[0] for req in server.requests if req.path.endswith("berechnen")]
    data = parse_json(result)
    assert pages == ["1", "2"]
    assert len(data["angebote"]) == 3
    assert data["anzahl"] == 3
    assert all(item["bewertung"] >= 98 for item in data["angebote"])


def test_angebote_max_preis_limit_ueber_zwei_seiten(tmp_path):
    server = offers_server([1006, 1005], [1209, 1002, 1003, 1004])
    with server:
        result = run_tool(
            ["angebote", "74072", "--max-preis", "160", "--limit", "2", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert len(data["angebote"]) == 2
    assert data["anzahl"] == 2
    assert all(item["preis_pro_100l"] <= 160 for item in data["angebote"])


def test_angebote_ral_limit_ueber_zwei_seiten(tmp_path):
    server = offers_server([1209, 1002, 1004, 1005, 1006], [1003])
    with server:
        result = run_tool(
            ["angebote", "74072", "--ral", "--limit", "1", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert len(data["angebote"]) == 1
    assert data["angebote"][0]["ral"] is True


def test_angebote_zahlung_rechnung_limit_ueber_zwei_seiten(tmp_path):
    server = offers_server([1005, 1006], [1209, 1002, 1003, 1004])
    with server:
        result = run_tool(
            ["angebote", "74072", "--zahlung", "rechnung", "--limit", "3", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert len(data["angebote"]) == 3
    assert all(item["zahlung_rechnung"] is True for item in data["angebote"])


def test_angebote_zahlung_paypal_limit_ueber_zwei_seiten(tmp_path):
    server = offers_server([1005], [1209, 1002, 1003, 1004, 1006])
    with server:
        result = run_tool(
            ["angebote", "74072", "--zahlung", "paypal", "--limit", "2", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    assert len(data["angebote"]) == 2
    assert all(item["zahlung_paypal"] is True for item in data["angebote"])


def test_angebote_filter_sort_limit_reihenfolge(tmp_path):
    server = offers_server([1006, 1005], [1209, 1002, 1003, 1004])
    with server:
        result = run_tool(
            [
                "angebote",
                "74072",
                "--min-bewertung",
                "95",
                "--sort",
                "bewertung",
                "--limit",
                "3",
                "--json",
            ],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    ratings = [item["bewertung"] for item in data["angebote"]]
    assert len(ratings) == 3
    assert ratings == sorted(ratings, reverse=True)
    assert all(rating >= 95 for rating in ratings)


def test_angebote_ohne_filter_limit_groesser_erste_seite_eindeutig(tmp_path):
    server = offers_server([1209, 1002], [1003, 1004, 1005, 1006])
    with server:
        result = run_tool(
            ["angebote", "74072", "--limit", "5", "--json"],
            server.base_url,
            tmp_path,
        )
    data = parse_json(result)
    ids = [item["id"] for item in data["angebote"]]
    assert len(ids) == 5
    assert len(set(ids)) == 5
