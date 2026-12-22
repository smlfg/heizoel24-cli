"""Reine Parser für Antworten der HeizOel24-API und Link-Header."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlsplit

from .errors import NotFoundError, SourceError

NEXT_STEP_OFFERS = (
    "Bitte Suche/Filter einschränken oder eine andere PLZ/einen anderen Ort angeben, "
    "z. B. heizoel24 angebote 74072"
)
NEXT_STEP_HISTORY = (
    "Bitte Zeitraum/Land prüfen und erneut versuchen, z. B. heizoel24 verlauf --tage 30"
)


def extract_hint(data: Any) -> str | None:
    """Hilfetext aus einer API-Fehlermeldung im 200-Body holen."""
    if not isinstance(data, dict):
        return None
    for key in ("Message", "message", "Error", "error", "Fehler", "fehler", "Detail", "detail"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def parse_link_next(link_header: str | None, current_url: str) -> str | None:
    """URL aus HTTP-Header `Link: <...>; rel="next"` lesen."""
    if not link_header:
        return None
    for part in split_link_header(link_header):
        match = re.match(r"\s*<([^>]+)>\s*(.*)$", part)
        if not match:
            continue
        target, params = match.groups()
        rels: list[str] = []
        for param in params.split(";"):
            key, _, value = param.partition("=")
            if key.strip().lower() != "rel":
                continue
            value = value.strip().strip('"').strip("'")
            rels.extend(token.lower() for token in value.split())
        if "next" not in rels:
            continue
        resolved = urljoin(current_url, target.strip())
        current = urlsplit(current_url)
        candidate = urlsplit(resolved)
        if (current.scheme, current.netloc) != (candidate.scheme, candidate.netloc):
            return None
        return resolved
    return None


def split_link_header(header: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    start = 0
    in_quotes = False
    for index, char in enumerate(header):
        if char == '"':
            in_quotes = not in_quotes
        elif not in_quotes:
            if char == "<":
                depth += 1
            elif char == ">" and depth:
                depth -= 1
            elif char == "," and depth == 0:
                parts.append(header[start:index].strip())
                start = index + 1
    tail = header[start:].strip()
    if tail:
        parts.append(tail)
    return [part for part in parts if part]


def parse_offer_page(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict):
        items = data.get("Items")
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
        hint = extract_hint(data)
        if hint:
            raise NotFoundError(
                f"Quellhinweis statt Angeboten: {hint}",
                NEXT_STEP_OFFERS,
            )
        raise NotFoundError(
            "Antwort der Quelle enthielt keine gültige Angebotsliste",
            NEXT_STEP_OFFERS,
        )
    raise SourceError(
        "Antwort der Quelle für Angebote war kein JSON-Objekt",
        NEXT_STEP_OFFERS,
    )


def parse_history_page(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        hint = extract_hint(data)
        if hint:
            raise NotFoundError(
                f"Quellhinweis statt Preisverlauf: {hint}",
                NEXT_STEP_HISTORY,
            )
        raise NotFoundError(
            "Antwort der Quelle für den Preisverlauf war kein gültiges Listenformat",
            NEXT_STEP_HISTORY,
        )
    raise SourceError(
        "Antwort der Quelle für den Preisverlauf war kein JSON",
        NEXT_STEP_HISTORY,
    )


def parse_init_response(data: Any) -> dict[str, Any]:
    if isinstance(data, dict):
        products = data.get("Products")
        groups = data.get("Groups")
        if isinstance(products, list) and isinstance(groups, list):
            return data
        hint = extract_hint(data)
        if hint:
            raise NotFoundError(
                f"Quellhinweis statt Sorten/Optionen: {hint}",
                "Bitte Land prüfen und `heizoel24 sorten --land de` erneut versuchen",
            )
    raise SourceError(
        "Antwort der Quelle für Sorten/Optionen war kein gültiges JSON-Objekt",
        "Bitte Land prüfen und `heizoel24 sorten --land de` erneut versuchen",
    )


def parse_dealer_profile(data: Any, dealer_id: Any) -> dict[str, Any]:
    if isinstance(data, dict) and isinstance(data.get("Name"), str) and data.get("Name").strip():
        return data
    raise NotFoundError(
        f"Händler {dealer_id} nicht gefunden.",
        "Händler-ID prüfen oder mit `heizoel24 haendler <Name> --plz <PLZ>` suchen",
    )


def parse_check_zipcode_response(data: Any) -> bool:
    if isinstance(data, bool):
        return data
    raise SourceError(
        "PLZ-Prüfung der Quelle lieferte kein true/false",
        "Bitte PLZ prüfen und erneut versuchen, z. B. heizoel24 angebote 74072",
    )
