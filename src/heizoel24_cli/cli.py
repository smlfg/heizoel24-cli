"""Befehlszeile für heizoel24: Live-Heizölpreise und Händlerangebote im Terminal."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import __version__
from .client import ApiClient
from .data import (
    COUNTRIES,
    DELIVERIES,
    PAYMENTS,
    SORTS,
    TRUCKS,
    TUBES,
    country_name,
    normalize_name,
    parse_land,
    product_id,
    product_name,
    resolve_location,
    resolve_product,
)
from .errors import NotFoundError, SourceError, ToolError, UsageError
from .formatting import format_number_de, format_rating_count, format_signed_de

_NEXT_STEP_HELP = "Mit `heizoel24 --help` die erlaubten Befehle und Optionen anzeigen"
_INT_RE = re.compile(r"^[+-]?\d+$")


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # noqa: D401 - argparse-Schnittstelle
        raise UsageError(message, _NEXT_STEP_HELP)


def _stdout_is_tty() -> bool:
    try:
        return bool(sys.stdout.isatty())
    except Exception:  # noqa: BLE001 - geschlossene/ersetzte Streams
        return False


def _parse_int(
    raw: object,
    option: str,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    text = str(raw).strip()
    if not _INT_RE.fullmatch(text):
        raise UsageError(
            f"{option} muss eine ganze Zahl sein: {raw!r}",
            f"Bitte {option} als ganze Zahl angeben{_range_hint(minimum, maximum)}",
        )
    value = int(text)
    if minimum is not None and value < minimum:
        raise UsageError(
            f"{option} muss mindestens {minimum} sein: {raw!r}",
            f"Bitte {option} im Bereich{_range_hint(minimum, maximum)} angeben",
        )
    if maximum is not None and value > maximum:
        raise UsageError(
            f"{option} darf höchstens {maximum} sein: {raw!r}",
            f"Bitte {option} im Bereich{_range_hint(minimum, maximum)} angeben",
        )
    return value


def _range_hint(minimum: int | None, maximum: int | None) -> str:
    if minimum is not None and maximum is not None:
        return f" {minimum}–{maximum}"
    if minimum is not None:
        return f" ab {minimum}"
    if maximum is not None:
        return f" bis {maximum}"
    return ""


def _parse_float(
    raw: object,
    option: str,
    *,
    minimum: float | None = None,
    exclusive_minimum: bool = False,
) -> float:
    text = str(raw).strip().replace(",", ".")
    try:
        value = float(text)
    except ValueError as exc:
        raise UsageError(
            f"{option} muss eine Zahl sein: {raw!r}",
            f"Bitte {option} als Zahl angeben, z. B. 150 oder 150,50",
        ) from exc
    if not math.isfinite(value):
        raise UsageError(
            f"{option} muss eine endliche Zahl sein: {raw!r}",
            f"Bitte {option} als endliche Zahl angeben, z. B. 150",
        )
    if minimum is not None:
        if exclusive_minimum and value <= minimum:
            raise UsageError(
                f"{option} muss größer als {minimum:g} sein: {raw!r}",
                f"Bitte {option} als positive Zahl angeben, z. B. 160",
            )
        if not exclusive_minimum and value < minimum:
            raise UsageError(
                f"{option} muss mindestens {minimum:g} sein: {raw!r}",
                f"Bitte {option} als Zahl ab {minimum:g} angeben",
            )
    return value


def _parse_choice(raw: object, allowed: dict[str, Any] | tuple[str, ...], option: str) -> str:
    keys = list(allowed.keys()) if isinstance(allowed, dict) else list(allowed)
    value = str(raw).strip().lower()
    if value not in keys:
        joined = ", ".join(keys)
        raise UsageError(
            f"Ungültiger Wert für {option}: {raw!r}. Erlaubt: {joined}",
            f"Bitte {option} mit einem erlaubten Wert angeben: {joined}",
        )
    return value


def _currency(land: str) -> str:
    return "CHF" if land == "ch" else "€"


def _per100(land: str) -> str:
    return f"{_currency(land)}/100 L"


def _maybe_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        if math.isfinite(number):
            return number
        return None
    if isinstance(value, str):
        try:
            number = float(value.strip())
        except ValueError:
            return None
        if math.isfinite(number):
            return number
    return None


def _rating_text(value: Any) -> str:
    number = _maybe_number(value)
    if number is None:
        return "–"
    if number.is_integer():
        return str(int(number))
    return format_number_de(number, 1)


def _days_text(value: Any) -> str:
    number = _maybe_number(value)
    if number is None:
        return "–"
    if number.is_integer():
        return str(int(number))
    return format_number_de(number, 1)


def _offer_config(args: argparse.Namespace, land: str) -> dict[str, Any]:
    menge = _parse_int(args.menge, "--menge", minimum=500, maximum=32000)
    sorte = resolve_product(land, args.sorte)
    abladestellen = _parse_int(args.abladestellen, "--abladestellen", minimum=1, maximum=10)
    zahlung = _parse_choice(args.zahlung, PAYMENTS, "--zahlung")
    lieferung = _parse_choice(args.lieferung, DELIVERIES, "--lieferung")
    schlauch = _parse_int(args.schlauch, "--schlauch")
    if schlauch not in TUBES:
        allowed = ", ".join(str(value) for value in TUBES)
        raise UsageError(
            f"Ungültiger Wert für --schlauch: {args.schlauch!r}. Erlaubt: {allowed}",
            f"Bitte --schlauch mit einem erlaubten Wert angeben: {allowed}",
        )
    tankwagen = _parse_choice(args.tankwagen, TRUCKS, "--tankwagen")
    min_bewertung = None
    if args.min_bewertung is not None:
        min_bewertung = _parse_int(args.min_bewertung, "--min-bewertung", minimum=0, maximum=100)
    max_preis = None
    if args.max_preis is not None:
        max_preis = _parse_float(args.max_preis, "--max-preis", minimum=0, exclusive_minimum=True)
    sortierung = _parse_choice(args.sort, SORTS, "--sort")
    limit = None
    if args.limit is not None:
        limit = _parse_int(args.limit, "--limit", minimum=1)
    return {
        "menge": menge,
        "sorte": sorte,
        "abladestellen": abladestellen,
        "zahlung": zahlung,
        "lieferung": lieferung,
        "schlauch": schlauch,
        "tankwagen": tankwagen,
        "klimaneutral": bool(args.klimaneutral),
        "min_bewertung": min_bewertung,
        "max_preis": max_preis,
        "ral": bool(args.ral),
        "sort": sortierung,
        "limit": limit,
    }


def _offer_payload(land: str, plz: str, config: dict[str, Any]) -> dict[str, Any]:
    return {
        "CountryId": COUNTRIES[land]["id"],
        "ProductGroupId": 1,
        "ZipCode": plz,
        "Amount": config["menge"],
        "Stations": config["abladestellen"],
        "Product": {
            "Id": product_id(land, config["sorte"]),
            "ClimateNeutral": bool(config["klimaneutral"]),
        },
        "Parameters": [
            {"Id": PAYMENTS[config["zahlung"]]["id"]},
            {"Id": 24},
            {"Id": DELIVERIES[config["lieferung"]]["id"]},
            {"Id": TRUCKS[config["tankwagen"]]["id"]},
            {"Id": TUBES[config["schlauch"]]["id"]},
        ],
    }


def _dedupe_offers(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[Any] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        key = item.get("Id")
        if key is not None:
            if key in seen:
                continue
            seen.add(key)
        result.append(item)
    return result


def _offer_matches(item: dict[str, Any], config: dict[str, Any]) -> bool:
    if config["min_bewertung"] is not None:
        rating = _maybe_number(item.get("Rating"))
        if rating is None or rating < config["min_bewertung"]:
            return False
    if config["max_preis"] is not None:
        price = _maybe_number(item.get("UnitPrice"))
        if price is None or price > config["max_preis"]:
            return False
    if config["ral"] and not bool(item.get("IsRAL")):
        return False
    if config["zahlung"] == "rechnung" and not bool(item.get("HasInvoicePayment")):
        return False
    if config["zahlung"] == "paypal" and not bool(item.get("HasPayPalPayment")):
        return False
    return True


def _sort_offers(items: list[dict[str, Any]], sortierung: str) -> list[dict[str, Any]]:
    inf = float("inf")

    def price(item: dict[str, Any]) -> float:
        value = _maybe_number(item.get("UnitPrice"))
        return inf if value is None else value

    if sortierung == "preis":
        return sorted(items, key=price)
    if sortierung == "bewertung":
        def key_rating(item: dict[str, Any]) -> tuple[float, float]:
            rating = _maybe_number(item.get("Rating"))
            rating_value = float("-inf") if rating is None else rating
            return (-rating_value, price(item))
        return sorted(items, key=key_rating)
    def key_delivery(item: dict[str, Any]) -> tuple[float, float]:
        days = _maybe_number(item.get("DeliveryPeriodDays"))
        return (inf if days is None else days, price(item))
    return sorted(items, key=key_delivery)


def _offer_record(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("Id"),
        "haendler": item.get("Name"),
        "preis_pro_100l": item.get("UnitPrice"),
        "netto_pro_100l": item.get("NetUnitPrice"),
        "gesamtpreis": item.get("TotalPrice"),
        "bewertung": item.get("Rating"),
        "bewertungen": item.get("RatingCount"),
        "lieferzeit_tage": item.get("DeliveryPeriodDays"),
        "ral": bool(item.get("IsRAL")),
        "topten": bool(item.get("IsTopTen")),
        "klimaneutral": bool(item.get("IsClimateNeutral")),
        "zahlung_rechnung": bool(item.get("HasInvoicePayment")),
        "zahlung_paypal": bool(item.get("HasPayPalPayment")),
        "profil_link": item.get("ProfileLink"),
    }


def _offers_json(
    plz: str,
    land: str,
    config: dict[str, Any],
    shown: list[dict[str, Any]],
    total: int,
) -> dict[str, Any]:
    return {
        "plz": plz,
        "land": land,
        "ort": country_name(land),
        "menge": config["menge"],
        "sorte": config["sorte"],
        "abladestellen": config["abladestellen"],
        "angebote": [_offer_record(item) for item in shown],
        "anzahl": len(shown),
        "gesamt": total,
        "sortierung": config["sort"],
        "filter": {
            "min_bewertung": config["min_bewertung"],
            "max_preis": config["max_preis"],
            "ral": config["ral"],
        },
    }


def _offers_text(
    plz: str,
    land: str,
    config: dict[str, Any],
    shown: list[dict[str, Any]],
    total: int,
) -> list[str]:
    currency = _currency(land)
    per100 = _per100(land)
    lines = [
        f"Heizöl-Angebote für {plz} ({country_name(land)})",
        f"Menge: {config['menge']} Liter, Sorte: {product_name(land, config['sorte'])}, "
        f"Abladestellen: {config['abladestellen']}",
    ]
    for index, item in enumerate(shown, start=1):
        name = item.get("Name") or "–"
        price = format_number_de(item.get("UnitPrice"))
        total_price = format_number_de(item.get("TotalPrice"))
        rating = _rating_text(item.get("Rating"))
        count = format_rating_count(item.get("RatingCount"))
        days = _days_text(item.get("DeliveryPeriodDays"))
        lines.append(
            f"{index}. {name} – {price} {per100}, gesamt {total_price} {currency}, "
            f"Bewertung {rating} % ({count}), Lieferung {days} Tage"
        )
    label = {"preis": "Preis", "bewertung": "Bewertung", "lieferzeit": "Lieferzeit"}[config["sort"]]
    if len(shown) == 1:
        count_text = "1 Angebot"
    else:
        count_text = f"{len(shown)} Angebote"
    if len(shown) < total:
        count_text += f" (von {total})"
    lines.append(f"{count_text}, sortiert nach {label}")
    return lines


def _default_offer_config(land: str) -> dict[str, Any]:
    return {
        "menge": 3000,
        "sorte": COUNTRIES[land]["default_product"],
        "abladestellen": 1,
        "zahlung": "bar",
        "lieferung": "maximal",
        "schlauch": 40,
        "tankwagen": "haenger",
        "klimaneutral": False,
        "min_bewertung": None,
        "max_preis": None,
        "ral": False,
        "sort": "preis",
        "limit": None,
    }


def _cmd_angebote(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    plz, land = resolve_location(args.ort, args.land)
    config = _offer_config(args, land)
    client = ApiClient()
    if not client.check_zipcode(plz, COUNTRIES[land]["id"]):
        raise NotFoundError(
            f"PLZ {plz} in {country_name(land)} nicht gefunden.",
            "Bitte eine andere PLZ oder einen bekannten Ort angeben, z. B. heizoel24 angebote 74072",
        )
    try:
        items = client.get_offers(_offer_payload(land, plz, config))
    except SourceError as exc:
        if exc.details.get("status") == 400:
            if config["zahlung"] == "monatlich":
                raise UsageError(
                    f"Zahlungsart monatlich wird für {country_name(land)} von der Quelle "
                    "bei der Angebotsberechnung nicht angeboten (HTTP 400).",
                    f"Bitte eine andere Zahlungsart wählen, z. B. --zahlung bar, oder "
                    f"`heizoel24 sorten --land {land}` prüfen",
                ) from exc
            raise UsageError(
                "Die Quelle hat die gewählte Filterkombination abgelehnt (HTTP 400).",
                "Bitte Filterkombination prüfen, z. B. --zahlung rechnung nicht mit "
                "--lieferung express48 kombinieren, oder `heizoel24 sorten` prüfen",
            ) from exc
        raise
    items = _dedupe_offers(items)
    filtered = [item for item in items if _offer_matches(item, config)]
    ordered = _sort_offers(filtered, config["sort"])
    total = len(ordered)
    shown = ordered if config["limit"] is None else ordered[: config["limit"]]
    return _offers_json(plz, land, config, shown, total), _offers_text(plz, land, config, shown, total)


def _dealer_name_list(profile: dict[str, Any], key: str, fallback_key: str) -> list[str]:
    entries = profile.get(key)
    if not isinstance(entries, list):
        return []
    names: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            name = entry.strip()
        elif isinstance(entry, dict):
            name = entry.get("DisplayName") or entry.get("Name") or entry.get("Title") or ""
            name = str(name).strip()
        else:
            name = ""
        if name:
            names.append(name)
    return names


def _dealer_fields(profile: dict[str, Any], dealer_id: int) -> dict[str, Any]:
    ratings = profile.get("Ratings")
    if not isinstance(ratings, dict):
        ratings = {}
    rating = ratings.get("TotalRating")
    if rating is None:
        rating = ratings.get("BranchRatingPercentage")
    count = ratings.get("TotalCount")
    if count is None:
        count = ratings.get("BranchRatingCount")
    return {
        "id": dealer_id,
        "name": profile.get("Name"),
        "strasse": profile.get("StreetName"),
        "plz": profile.get("ZipCode"),
        "ort": profile.get("City"),
        "aktiv_seit": profile.get("ActiveSince"),
        "aktiv_seit_text": profile.get("ActiveSinceText"),
        "bewertung": rating,
        "bewertungen": count,
        "ral": bool(profile.get("IsRAL")),
        "topten": bool(profile.get("IsTopTen")),
        "sorten": _dealer_name_list(profile, "Products", "DisplayName"),
        "zahlungsarten": _dealer_name_list(profile, "Payments", "Name"),
        "profil_link": profile.get("ProfileLink"),
    }


def _dealer_text(fields: dict[str, Any]) -> list[str]:
    lines = [f"Händler: {fields['name'] or '–'}"]
    street = fields.get("strasse") or ""
    locality = " ".join(
        part for part in (fields.get("plz") or "", fields.get("ort") or "") if part
    )
    address = ", ".join(part for part in (street, locality) if part)
    if address:
        lines.append(f"Adresse: {address}")
    since = fields.get("aktiv_seit")
    since_text = fields.get("aktiv_seit_text")
    if since:
        text = str(since)
        if since_text:
            text += f" ({since_text})"
        lines.append(f"Aktiv seit: {text}")
    rating = fields.get("bewertung")
    count = fields.get("bewertungen")
    if rating is not None or count is not None:
        lines.append(
            f"Bewertung: {_rating_text(rating)} % ({format_rating_count(count)} Bewertungen)"
        )
    lines.append(
        f"RAL-Gütezeichen: {'ja' if fields['ral'] else 'nein'}, "
        f"TopTen: {'ja' if fields['topten'] else 'nein'}"
    )
    sorten = fields.get("sorten") or []
    lines.append(f"Sorten: {', '.join(sorten) if sorten else '–'}")
    zahlungsarten = fields.get("zahlungsarten") or []
    lines.append(f"Zahlungsarten: {', '.join(zahlungsarten) if zahlungsarten else '–'}")
    if fields.get("profil_link"):
        lines.append(f"Profil: {fields['profil_link']}")
    return lines


def _dealer_candidates(items: list[dict[str, Any]]) -> list[tuple[int, str]]:
    seen: set[int] = set()
    candidates: list[tuple[int, str]] = []
    for item in items:
        dealer_id = item.get("Id")
        name = item.get("Name")
        if not isinstance(dealer_id, int) or isinstance(dealer_id, bool):
            continue
        if not isinstance(name, str) or not name.strip():
            continue
        if dealer_id in seen:
            continue
        seen.add(dealer_id)
        candidates.append((dealer_id, name.strip()))
    return candidates


def _dealer_matches(items: list[dict[str, Any]], query: str) -> list[tuple[int, str]]:
    key = normalize_name(query)
    candidates = _dealer_candidates(items)
    if not key:
        return []
    exact = [entry for entry in candidates if normalize_name(entry[1]) == key]
    if exact:
        return exact
    prefix = [entry for entry in candidates if normalize_name(entry[1]).startswith(key)]
    if prefix:
        return prefix
    return [entry for entry in candidates if key in normalize_name(entry[1])]


def _cmd_haendler(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    kennung = (args.kennung or "").strip()
    if not kennung:
        raise UsageError(
            "Händlernummer oder Händlername fehlt",
            "Bitte eine Händlernummer wie heizoel24 haendler 1209 oder einen Namen mit --plz angeben",
        )
    land = parse_land(args.land, default="de")
    client = ApiClient()
    if kennung.isascii() and kennung.isdigit():
        dealer_id = int(kennung)
        profile = client.get_dealer_profile(dealer_id)
        fields = _dealer_fields(profile, dealer_id)
        return fields, _dealer_text(fields)
    if args.plz is None:
        raise UsageError(
            f"Für die Händlersuche nach Namen {kennung!r} wird --plz benötigt",
            "Bitte --plz <PLZ> angeben, z. B. heizoel24 haendler \"Muster Energie\" --plz 74072, "
            "oder eine Händlernummer wie heizoel24 haendler 1209",
        )
    plz, resolved_land = resolve_location(args.plz, land)
    if not client.check_zipcode(plz, COUNTRIES[resolved_land]["id"]):
        raise NotFoundError(
            f"PLZ {plz} in {country_name(resolved_land)} nicht gefunden.",
            "Bitte eine andere PLZ angeben, z. B. heizoel24 haendler \"Muster Energie\" --plz 74072",
        )
    items = client.get_offers(
        _offer_payload(resolved_land, plz, _default_offer_config(resolved_land))
    )
    matches = _dealer_matches(items, kennung)
    if not matches:
        raise NotFoundError(
            f"Händler {kennung!r} in den Angeboten für {plz} nicht gefunden.",
            "Händlernamen prüfen oder die Händlernummer angeben, z. B. heizoel24 haendler 1209",
        )
    if len(matches) > 1:
        listed = ", ".join(f"{name} (ID {dealer_id})" for dealer_id, name in matches)
        raise UsageError(
            f"Händler {kennung!r} ist mehrdeutig: {listed}",
            "Bitte eine Händlernummer angeben, z. B. heizoel24 haendler <ID>",
        )
    dealer_id, _ = matches[0]
    profile = client.get_dealer_profile(dealer_id)
    fields = _dealer_fields(profile, dealer_id)
    return fields, _dealer_text(fields)


def _parse_iso_date(raw: object, source: str) -> date:
    text = str(raw).strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise UsageError(
            f"{source} muss ein Datum im Format JJJJ-MM-TT sein: {raw!r}",
            f"Bitte {source} als Datum im Format JJJJ-MM-TT angeben, z. B. 2026-12-22",
        )
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise UsageError(
            f"{source} ist kein gültiges Datum: {raw!r}",
            f"Bitte {source} als gültiges Datum im Format JJJJ-MM-TT angeben, z. B. 2026-12-22",
        ) from exc


def _resolve_heute() -> date:
    raw = os.environ.get("HEIZOEL24_HEUTE")
    if raw is None or not raw.strip():
        return date.today()
    return _parse_iso_date(raw, "HEIZOEL24_HEUTE")


def _history_entries(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for item in items:
        raw_date = item.get("DateTime")
        if not isinstance(raw_date, str):
            continue
        text = raw_date.strip()[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            continue
        try:
            day = date.fromisoformat(text)
        except ValueError:
            continue
        price = _maybe_number(item.get("Price"))
        if price is None:
            continue
        demand = _maybe_number(item.get("Demand"))
        entries.append(
            {
                "date": day,
                "datum": day.isoformat(),
                "preis": price,
                "nachfrage": demand,
            }
        )
    return entries


def _cmd_verlauf(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    land = parse_land(args.land)
    seit = _parse_iso_date(args.seit, "--seit") if args.seit is not None else None
    bis = _parse_iso_date(args.bis, "--bis") if args.bis is not None else None
    if seit is not None and bis is not None and seit > bis:
        raise UsageError(
            f"--seit ({seit.isoformat()}) liegt nach --bis ({bis.isoformat()})",
            "Bitte --seit und --bis so wählen, dass --seit nicht nach --bis liegt",
        )
    tage = (
        _parse_int(args.tage, "--tage", minimum=1, maximum=92)
        if args.tage is not None
        else None
    )
    limit = _parse_int(args.limit, "--limit", minimum=1) if args.limit is not None else None
    today = _resolve_heute()
    if tage is not None:
        lower = today - timedelta(days=tage - 1)
        if seit is not None and seit > lower:
            lower = seit
    else:
        lower = seit if seit is not None else today - timedelta(days=29)
    upper = today
    if bis is not None and bis < upper:
        upper = bis
    if lower > upper:
        raise UsageError(
            f"Der Zeitraum ist leer: Start {lower.isoformat()} liegt nach Ende {upper.isoformat()}",
            "Bitte --seit/--tage und --bis so wählen, dass der Zeitraum mindestens einen Tag umfasst",
        )
    window_days = (upper - lower).days + 1

    client = ApiClient()
    raw_items = client.get_history(COUNTRIES[land]["id"])
    entries = _history_entries(raw_items)
    filtered = [entry for entry in entries if lower <= entry["date"] <= upper]
    ordered = sorted(filtered, key=lambda entry: entry["date"])
    if ordered:
        prices = [entry["preis"] for entry in ordered]
        oldest = ordered[0]["preis"]
        newest = ordered[-1]["preis"]
        aktuell: float | None = newest
        minimum: float | None = min(prices)
        maximum: float | None = max(prices)
        durchschnitt: float | None = sum(prices) / len(prices)
        change = newest - oldest
        percent = (change / oldest * 100.0) if oldest else None
        veraenderung: dict[str, float | None] = {
            "eur": round(change, 2),
            "prozent": round(percent, 4) if percent is not None else None,
        }
    else:
        aktuell = minimum = maximum = durchschnitt = None
        veraenderung = {"eur": None, "prozent": None}

    newest_first = sorted(filtered, key=lambda entry: entry["date"], reverse=True)
    shown = newest_first if limit is None else newest_first[:limit]
    data = {
        "land": land,
        "zeitraum": {
            "von": lower.isoformat(),
            "bis": upper.isoformat(),
            "tage": window_days,
        },
        "aktuell": aktuell,
        "minimum": minimum,
        "maximum": maximum,
        "durchschnitt": durchschnitt,
        "veraenderung": veraenderung,
        "werte": [
            {
                "datum": entry["datum"],
                "preis": entry["preis"],
                "nachfrage": entry["nachfrage"],
            }
            for entry in shown
        ],
        "anzahl": len(shown),
        "gesamt": len(filtered),
    }
    lines = [f"Preisverlauf {country_name(land)} ({window_days} Tage: "
             f"{lower.isoformat()} bis {upper.isoformat()})"]
    if not ordered:
        lines.append("Keine Werte im Zeitraum.")
        return data, lines
    per100 = _per100(land)
    lines.extend(
        [
            f"Aktuell: {format_number_de(aktuell)} {per100}",
            f"Minimum: {format_number_de(minimum)} {per100}",
            f"Maximum: {format_number_de(maximum)} {per100}",
            f"Durchschnitt: {format_number_de(durchschnitt)} {per100}",
        ]
    )
    change_text = format_signed_de(veraenderung["eur"] or 0.0)
    percent_value = veraenderung["prozent"]
    percent_text = format_signed_de(percent_value) if percent_value is not None else "–"
    lines.append(f"Veränderung: {change_text} {per100} ({percent_text} %)")
    for entry in shown:
        demand = format_number_de(entry["nachfrage"])
        lines.append(
            f"{entry['datum']}: {format_number_de(entry['preis'])} {per100}, "
            f"Nachfrage {demand}"
        )
    return data, lines


def _entry_names(entries: Any, *, prefer_name: bool = False) -> list[str]:
    if not isinstance(entries, list):
        return []
    names: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            name = entry.strip()
        elif isinstance(entry, dict):
            order = ("Name", "DisplayName", "Title", "ShortName")
            if not prefer_name:
                order = ("DisplayName", "Name", "Title", "ShortName")
            name = ""
            for key in order:
                value = entry.get(key)
                if isinstance(value, str) and value.strip():
                    name = value.strip()
                    break
        else:
            name = ""
        if name and name not in names:
            names.append(name)
    return names


def _group_names(groups: Any, keys: tuple[str, ...], names: tuple[str, ...]) -> list[str]:
    if not isinstance(groups, list):
        return []
    for group in groups:
        if not isinstance(group, dict):
            continue
        key = str(group.get("Key") or "").strip()
        name = str(group.get("Name") or "").strip()
        if any(key.casefold() == item.casefold() for item in keys) or any(
            name.casefold() == item.casefold() for item in names
        ):
            return _entry_names(group.get("Parameters"), prefer_name=True)
    return []


def _cmd_sorten(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    land = parse_land(args.land)
    client = ApiClient()
    data = client.get_init(COUNTRIES[land]["id"])
    sorten = _entry_names(data.get("Products"))
    zahlungsarten = _group_names(data.get("Groups"), ("Payment",), ("Zahlungsart",))
    lieferfristen = _group_names(
        data.get("Groups"), ("TermOfDelivery",), ("Lieferfrist",)
    )
    result = {
        "land": land,
        "sorten": sorten,
        "zahlungsarten": zahlungsarten,
        "lieferfristen": lieferfristen,
    }
    lines = [f"Heizölsorten für {country_name(land)}:"]
    lines.extend(f"- {name}" for name in sorten)
    lines.append(f"Zahlungsarten: {', '.join(zahlungsarten) if zahlungsarten else '–'}")
    lines.append(f"Lieferfristen: {', '.join(lieferfristen) if lieferfristen else '–'}")
    return result, lines


def _watch_state_path(args: argparse.Namespace) -> Path:
    if args.state is not None:
        raw = str(args.state).strip()
        if not raw:
            raise UsageError(
                "--state darf nicht leer sein",
                "Bitte --state mit einem Dateipfad angeben, z. B. --state watch.json",
            )
        return Path(raw).expanduser()
    env_dir = os.environ.get("HEIZOEL24_STATE_DIR")
    if env_dir and env_dir.strip():
        base = Path(env_dir.strip()).expanduser()
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        if xdg and xdg.strip():
            base = Path(xdg.strip()).expanduser() / "heizoel24-cli"
        else:
            base = Path.home() / ".config" / "heizoel24-cli"
    return base / "watch.json"


def _load_watch_state(path: Path) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise ToolError(
            f"Watch-State konnte nicht gelesen werden: {exc}",
            "Schreibrechte/Dateipfad prüfen oder mit `heizoel24 watch <ort> --reset` neu beginnen",
            exit_code=3,
        ) from exc
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ToolError(
            "Watch-State enthält kein gültiges JSON",
            "Mit `heizoel24 watch <ort> --reset` neu beginnen",
            exit_code=3,
        ) from exc
    if not isinstance(data, dict):
        raise ToolError(
            "Watch-State hat ein unerwartetes Format",
            "Mit `heizoel24 watch <ort> --reset` neu beginnen",
            exit_code=3,
        )
    return data


def _save_watch_state(path: Path, signature: dict[str, Any]) -> None:
    parent = path.parent
    try:
        if not parent.exists():
            parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(parent, 0o700)
            except OSError:
                pass
        payload = json.dumps(signature, ensure_ascii=False) + "\n"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.chmod(path, 0o600)
    except OSError as exc:
        raise ToolError(
            f"Watch-State konnte nicht gespeichert werden: {exc}",
            "Schreibrechte prüfen oder --state auf einen beschreibbaren Pfad setzen",
            exit_code=3,
        ) from exc


def _remove_watch_state(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise ToolError(
            f"Watch-State konnte nicht gelöscht werden: {exc}",
            "Schreibrechte/Dateipfad prüfen oder --state auf einen beschreibbaren Pfad setzen",
            exit_code=3,
        ) from exc


def _watch_changes(
    previous: dict[str, Any] | None, signature: dict[str, Any]
) -> list[str]:
    if previous is None:
        return []
    changes: list[str] = []
    for key in (
        "best_preis_100l",
        "best_haendler_id",
        "anzahl",
        "plz",
        "land",
        "menge",
        "sorte",
    ):
        if previous.get(key) != signature.get(key):
            changes.append(f"{key}: {previous.get(key)} -> {signature.get(key)}")
    return changes


def _cmd_watch(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    plz, land = resolve_location(args.ort, args.land)
    menge = _parse_int(args.menge, "--menge", minimum=500, maximum=32000)
    sorte = resolve_product(land, args.sorte)
    zielpreis = None
    if args.zielpreis is not None:
        zielpreis = _parse_float(args.zielpreis, "--zielpreis", minimum=0.0)
    state_path = _watch_state_path(args)
    if args.reset:
        _remove_watch_state(state_path)
    previous = _load_watch_state(state_path)

    config = _default_offer_config(land)
    config["menge"] = menge
    config["sorte"] = sorte
    client = ApiClient()
    if not client.check_zipcode(plz, COUNTRIES[land]["id"]):
        raise NotFoundError(
            f"PLZ {plz} in {country_name(land)} nicht gefunden.",
            "Bitte eine andere PLZ oder einen bekannten Ort angeben, z. B. heizoel24 watch 74072",
        )
    items = _dedupe_offers(client.get_offers(_offer_payload(land, plz, config)))
    ordered = _sort_offers(items, "preis")
    best = ordered[0] if ordered else None
    best_price = best.get("UnitPrice") if best is not None else None
    if _maybe_number(best_price) is None:
        best_price = None
    best_id = best.get("Id") if best is not None else None
    best_name = best.get("Name") if best is not None else None
    signature: dict[str, Any] = {
        "plz": plz,
        "land": land,
        "menge": menge,
        "sorte": sorte,
        "best_preis_100l": best_price,
        "best_haendler_id": best_id,
        "anzahl": len(ordered),
    }
    changes = _watch_changes(previous, signature)
    _save_watch_state(state_path, signature)
    goal_reached = bool(
        best_price is not None
        and zielpreis is not None
        and _maybe_number(best_price) is not None
        and float(best_price) <= zielpreis
    )
    top = [
        {
            "id": item.get("Id"),
            "haendler": item.get("Name"),
            "preis_pro_100l": item.get("UnitPrice"),
        }
        for item in ordered[:3]
    ]
    data = {
        "plz": plz,
        "land": land,
        "menge": menge,
        "sorte": sorte,
        "anzahl": len(ordered),
        "best_preis_100l": best_price,
        "best_haendler_id": best_id,
        "best_haendler": best_name,
        "zielpreis": zielpreis,
        "ziel_erreicht": goal_reached,
        "aenderung": bool(changes),
        "veraenderungen": changes,
        "top": top,
    }
    per100 = _per100(land)
    lines = [
        f"Beobachtung {plz} ({country_name(land)})",
        f"Menge: {menge} Liter, Sorte: {product_name(land, sorte)}",
        f"Anzahl Angebote: {len(ordered)}",
    ]
    if best is not None:
        lines.append(
            f"Bestpreis: {format_number_de(best_price)} {per100} bei {best_name or '–'}"
        )
        if top:
            lines.append("Top-Angebote:")
            for index, item in enumerate(top, start=1):
                lines.append(
                    f"{index}. {item.get('haendler') or '–'} – "
                    f"{format_number_de(item.get('preis_pro_100l'))} {per100}"
                )
    else:
        lines.append(f"Keine Angebote für {plz} ({country_name(land)}).")
    if zielpreis is not None:
        if goal_reached:
            lines.append(
                f"Zielpreis erreicht: {format_number_de(best_price)} {per100} "
                f"<= {format_number_de(zielpreis)} {per100}"
            )
        else:
            lines.append(
                f"Zielpreis: {format_number_de(zielpreis)} {per100} (nicht erreicht)"
            )
    if changes:
        lines.append("Änderung seit der letzten Beobachtung:")
        lines.extend(f"- {change}" for change in changes)
    elif previous is not None:
        lines.append("Keine Preisänderung seit der letzten Beobachtung.")
    else:
        lines.append("Beobachtung gespeichert.")
    return data, lines


def _add_json_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--json",
        action="store_true",
        default=argparse.SUPPRESS,
        help="JSON-Ausgabe erzwingen (auch im Terminal)",
    )


def _dispatch(args: argparse.Namespace) -> tuple[dict[str, Any], list[str]]:
    if args.befehl == "angebote":
        return _cmd_angebote(args)
    if args.befehl == "haendler":
        return _cmd_haendler(args)
    if args.befehl == "verlauf":
        return _cmd_verlauf(args)
    if args.befehl == "sorten":
        return _cmd_sorten(args)
    if args.befehl == "watch":
        return _cmd_watch(args)
    raise UsageError("Unbekannter Befehl", _NEXT_STEP_HELP)


def _build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(
        prog="heizoel24",
        description="Live-Heizölpreise und Händlerangebote von HeizOel24 im Terminal "
        "(read-only, ohne Login und ohne Bestellungen).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=False,
        help="JSON-Ausgabe erzwingen (auch im Terminal)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Version anzeigen und beenden",
    )
    subparsers = parser.add_subparsers(dest="befehl", required=True)

    angebote = subparsers.add_parser(
        "angebote",
        help="Händlerangebote für PLZ oder Ort abrufen",
        description="Regionale Händlerangebote für PLZ oder bekannten Ortsnamen abrufen.",
    )
    angebote.add_argument("ort", metavar="ort_oder_plz", help="PLZ (DE 5-stellig, AT/CH 4-stellig) oder Ort")
    angebote.add_argument("--menge", "--liter", dest="menge", default=3000, metavar="N",
                          help="Liefermenge in Litern (500–32000, Default 3000)")
    angebote.add_argument("--sorte", default=None, metavar="NAME",
                          help="Heizölsorte (z. B. standard, super, ecotherm, vitatherm, bio10)")
    angebote.add_argument("--abladestellen", default=1, metavar="N",
                          help="Anzahl Abladestellen (1–10, Default 1)")
    angebote.add_argument("--zahlung", default="bar", metavar="NAME",
                          help="Zahlungsart (bar, ec, rechnung, paypal, sepa, vorkasse, monatlich)")
    angebote.add_argument("--lieferung", default="maximal", metavar="NAME",
                          help="Lieferfrist (maximal, kurz, express48, express24)")
    angebote.add_argument("--schlauch", default=40, metavar="N",
                          help="Schlauchlänge in Metern (40, 60, 80)")
    angebote.add_argument("--tankwagen", default="haenger", metavar="NAME",
                          help="Tankwagen (haenger, ohne-haenger, klein)")
    angebote.add_argument("--klimaneutral", action="store_true", default=False,
                          help="Klimaneutrale Lieferung verlangen")
    angebote.add_argument("--land", default=None, metavar="NAME",
                          help="Land (de, at, ch; Default de, bei Städtenamen abgeleitet)")
    angebote.add_argument("--min-bewertung", default=None, metavar="N",
                          help="Nur Angebote mit Bewertung ab N Prozent")
    angebote.add_argument("--max-preis", default=None, metavar="P",
                          help="Nur Angebote mit Preis pro 100 L bis P")
    angebote.add_argument("--ral", action="store_true", default=False,
                          help="Nur Angebote mit RAL-Gütezeichen")
    angebote.add_argument("--sort", default="preis", metavar="NAME",
                          help="Sortierung: preis, bewertung, lieferzeit (Default preis)")
    angebote.add_argument("--limit", default=None, metavar="N",
                          help="Maximale Anzahl ausgegebener Angebote")
    _add_json_option(angebote)

    haendler = subparsers.add_parser(
        "haendler",
        help="Händlerprofil nach Nummer oder Name anzeigen",
        description="Händlerprofil mit Adresse, Bewertung, Sorten und Zahlungsarten anzeigen.",
    )
    haendler.add_argument(
        "kennung",
        metavar="id_oder_name",
        help="Händlernummer (Ziffern) oder Händlername (dann --plz nötig)",
    )
    haendler.add_argument("--plz", default=None, metavar="PLZ",
                          help="PLZ für die Händlersuche nach Namen")
    haendler.add_argument("--land", default=None, metavar="NAME",
                          help="Land (de, at, ch; Default de)")
    _add_json_option(haendler)

    verlauf = subparsers.add_parser(
        "verlauf",
        help="Preisverlauf und Nachfrageindex anzeigen",
        description="90-Tage-Preisentwicklung und Nachfrageindex mit Statistik anzeigen.",
    )
    verlauf.add_argument("--land", default="de", metavar="NAME",
                         help="Land (de, at, ch; Default de)")
    verlauf.add_argument("--tage", default=None, metavar="N",
                         help="Tage bis heute (1–92, Default 30 ohne --seit/--bis)")
    verlauf.add_argument("--seit", default=None, metavar="JJJJ-MM-TT",
                         help="Untere Datumsgrenze einschließlich")
    verlauf.add_argument("--bis", default=None, metavar="JJJJ-MM-TT",
                         help="Obere Datumsgrenze einschließlich")
    verlauf.add_argument("--limit", default=None, metavar="N",
                         help="Maximale Anzahl Tageszeilen")
    _add_json_option(verlauf)

    sorten = subparsers.add_parser(
        "sorten",
        help="Verfügbare Heizölsorten und Optionen anzeigen",
        description="Heizölsorten, Zahlungsarten und Lieferfristen eines Landes anzeigen.",
    )
    sorten.add_argument("--land", default="de", metavar="NAME",
                        help="Land (de, at, ch; Default de)")
    _add_json_option(sorten)

    watch = subparsers.add_parser(
        "watch",
        help="Bestpreis beobachten und bei Änderung oder Zielpreis melden",
        description="Bestpreis und Top-Angebote beobachten und Zustand lokal speichern.",
    )
    watch.add_argument("ort", metavar="ort_oder_plz",
                       help="PLZ (DE 5-stellig, AT/CH 4-stellig) oder Ort")
    watch.add_argument("--zielpreis", default=None, metavar="P",
                       help="Alarm, wenn Bestpreis <= P (pro 100 L)")
    watch.add_argument("--menge", default=3000, metavar="N",
                       help="Liefermenge in Litern (500–32000, Default 3000)")
    watch.add_argument("--sorte", default=None, metavar="NAME",
                       help="Heizölsorte (z. B. standard, super, ecotherm, vitatherm, bio10)")
    watch.add_argument("--land", default=None, metavar="NAME",
                       help="Land (de, at, ch; Default de, bei Städtenamen abgeleitet)")
    watch.add_argument("--state", default=None, metavar="PFAD",
                       help="Pfad der Watch-State-Datei (Default watch.json im State-Verzeichnis)")
    watch.add_argument("--reset", action="store_true", default=False,
                       help="Bestehende Beobachtung vor der Abfrage löschen")
    _add_json_option(watch)
    return parser


def _report_error(error: ToolError, json_mode: bool) -> int:
    code = int(error.exit_code)
    if json_mode:
        payload = {
            "fehler": error.message,
            "naechster_schritt": error.next_step,
            "exit_code": code,
        }
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
    else:
        print(f"Fehler: {error.message}", file=sys.stderr)
        print(f"Nächster Schritt: {error.next_step}", file=sys.stderr)
    return code


def _run(argv: list[str], json_requested: bool) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        if isinstance(code, int):
            return code
        return 1
    except ToolError as exc:
        return _report_error(exc, json_requested or not _stdout_is_tty())

    json_mode = bool(getattr(args, "json", False)) or not _stdout_is_tty()
    try:
        data, lines = _dispatch(args)
    except ToolError as exc:
        return _report_error(exc, json_mode)
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0
    except Exception as exc:  # noqa: BLE001 - nie Traceback im Terminal
        error = SourceError(
            f"Unerwarteter Fehler: {type(exc).__name__}: {exc}",
            "Bitte Eingaben mit `heizoel24 --help` prüfen und später erneut versuchen",
        )
        return _report_error(error, json_mode)

    try:
        if json_mode:
            print(json.dumps(data, ensure_ascii=False))
        else:
            print("\n".join(lines))
    except BrokenPipeError:
        return 0
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    json_requested = "--json" in arguments
    try:
        return _run(arguments, json_requested)
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0
