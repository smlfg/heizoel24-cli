"""HTTP-Client für die öffentliche HeizOel24-API (nur lesende GET/POST-Aufrufe)."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests

from .errors import NetworkError, NotFoundError, SourceError, UsageError
from .parsing import (
    NEXT_STEP_HISTORY,
    NEXT_STEP_OFFERS,
    parse_check_zipcode_response,
    parse_dealer_profile,
    parse_history_page,
    parse_init_response,
    parse_link_next,
    parse_offer_page,
)

USER_AGENT = "heizoel24-cli/0.1 (+https://github.com/smlfg/heizoel24-cli)"
DEFAULT_BASE_URL = "https://www.heizoel24.de"
DEFAULT_TIMEOUT = 15.0

NEXT_STEP_DEALER = (
    "Händler-ID prüfen oder mit `heizoel24 haendler <Name> --plz <PLZ>` suchen"
)


def resolve_base_url(explicit: str | None = None) -> str:
    raw = explicit if explicit is not None else os.environ.get("HEIZOEL24_BASE_URL")
    value = (raw or DEFAULT_BASE_URL).strip()
    if not value:
        value = DEFAULT_BASE_URL
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc or any(ch.isspace() for ch in value):
        raise UsageError(
            f"Ungültige Basis-URL: {value!r}",
            "HEIZOEL24_BASE_URL als http(s)://host[:port] setzen, z. B. https://www.heizoel24.de",
        )
    return value.rstrip("/")


class ApiClient:
    def __init__(
        self,
        base_url: str | None = None,
        *,
        session: Any = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        self.base_url = resolve_base_url(base_url)
        self.timeout = timeout
        if session is None:
            session = requests.Session()
            session.headers.update(
                {
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json, application/xml;q=0.9, */*;q=0.1",
                }
            )
            session.trust_env = False
        else:
            headers = getattr(session, "headers", None)
            if isinstance(headers, dict):
                headers.setdefault("User-Agent", USER_AGENT)
        self.session = session

    def _url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if path.startswith("/"):
            return self.base_url + path
        return urljoin(self.base_url + "/", path)

    def _request(self, method: str, path_or_url: str, json_body: Any = None) -> Any:
        url = self._url(path_or_url)
        try:
            response = self.session.request(
                method,
                url,
                json=json_body,
                timeout=self.timeout,
                allow_redirects=False,
            )
        except requests.Timeout as exc:
            raise NetworkError(
                f"Zeitüberschreitung beim Abruf von {url}",
                "Internetverbindung prüfen und später erneut versuchen",
            ) from exc
        except requests.RequestException as exc:
            raise NetworkError(
                f"Quelle nicht erreichbar: {exc}",
                "Internetverbindung prüfen oder HEIZOEL24_BASE_URL prüfen und erneut versuchen",
            ) from exc
        return response

    @staticmethod
    def _content_type(response: Any) -> str:
        headers = getattr(response, "headers", {}) or {}
        for key, value in headers.items():
            if str(key).lower() == "content-type":
                return str(value)
        return ""

    @staticmethod
    def _response_text(response: Any) -> str:
        text = getattr(response, "text", None)
        if isinstance(text, str):
            return text
        content = getattr(response, "content", b"")
        if isinstance(content, bytes):
            return content.decode("utf-8", "replace")
        return ""

    def _parse_json_body(self, response: Any, *, kind: str) -> Any:
        ctype = self._content_type(response).split(";")[0].strip().lower()
        text = self._response_text(response)
        if "json" in ctype:
            try:
                return response.json()
            except Exception as exc:  # noqa: BLE001 - kaputtes JSON wird als Quellfehler gemeldet
                raise SourceError(
                    f"Antwort der Quelle für {kind} war kein gültiges JSON",
                    "Später erneut versuchen oder Eingaben prüfen",
                ) from exc
        stripped = text.lstrip()
        if stripped[:1] in ("{", "[") or stripped in ("true", "false"):
            try:
                return json.loads(text)
            except ValueError as exc:
                raise SourceError(
                    f"Antwort der Quelle für {kind} war kein gültiges JSON",
                    "Später erneut versuchen oder Eingaben prüfen",
                ) from exc
        raise SourceError(
            f"Antwort der Quelle für {kind} hatte keinen JSON-Inhalt (Content-Type: {ctype or 'fehlt'})",
            "Später erneut versuchen oder Eingaben prüfen",
        )

    def _fetch_pages(
        self,
        method: str,
        path: str,
        json_body: Any,
        extractor: Any,
    ) -> list[dict[str, Any]]:
        url = path
        seen: set[str] = set()
        collected: list[dict[str, Any]] = []
        while url:
            absolute = self._url(url)
            if absolute in seen:
                break
            seen.add(absolute)
            response = self._request(method, absolute, json_body=json_body)
            status = int(getattr(response, "status_code", 0))
            if status in (404, 410):
                raise NotFoundError(
                    f"Quelle meldet nicht gefunden (HTTP {status})",
                    "Eingaben prüfen und erneut versuchen",
                )
            if 300 <= status < 400:
                raise SourceError(
                    f"Quelle leitete unerwartet weiter (HTTP {status})",
                    "Basis-URL prüfen und erneut versuchen",
                )
            if not 200 <= status < 300:
                raise SourceError(
                    f"Quelle antwortete mit HTTP {status}",
                    "Später erneut versuchen oder Eingaben prüfen",
                    details={"status": status},
                )
            data = self._parse_json_body(response, kind="Angebote/Verlauf")
            page = extractor(data)
            collected.extend(page)
            link_header = None
            headers = getattr(response, "headers", {}) or {}
            for key, value in headers.items():
                if str(key).lower() == "link":
                    link_header = str(value)
                    break
            url = parse_link_next(link_header, absolute) or ""
        return collected

    def check_zipcode(self, zip_code: str, country_id: int) -> bool:
        response = self._request(
            "POST",
            "/api/location/check-zipcode",
            json_body={"ZipCode": zip_code, "CountryId": country_id},
        )
        status = int(getattr(response, "status_code", 0))
        if not 200 <= status < 300:
            raise SourceError(
                f"PLZ-Prüfung fehlgeschlagen (HTTP {status})",
                "PLZ und Land prüfen und erneut versuchen",
            )
        data = self._parse_json_body(response, kind="PLZ-Prüfung")
        return parse_check_zipcode_response(data)

    def get_offers(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return self._fetch_pages(
            "POST",
            "/api/kalkulation/berechnen",
            payload,
            parse_offer_page,
        )

    def get_history(self, country_id: int) -> list[dict[str, Any]]:
        return self._fetch_pages(
            "GET",
            f"/api/site/{country_id}/prices/history",
            None,
            parse_history_page,
        )

    def get_init(self, country_id: int) -> dict[str, Any]:
        response = self._request("GET", f"/api/kalkulation/init/{country_id}/1")
        status = int(getattr(response, "status_code", 0))
        if status in (404, 410):
            raise NotFoundError(
                "Sorten/Optionen für dieses Land nicht gefunden.",
                "Bitte Land prüfen und `heizoel24 sorten --land de` erneut versuchen",
            )
        if 300 <= status < 400:
            raise SourceError(
                f"Quelle leitete unerwartet weiter (HTTP {status})",
                "Basis-URL prüfen und erneut versuchen",
            )
        if not 200 <= status < 300:
            raise SourceError(
                f"Quelle antwortete für Sorten/Optionen mit HTTP {status}",
                "Bitte Land prüfen und später erneut versuchen",
            )
        data = self._parse_json_body(response, kind="Sorten/Optionen")
        return parse_init_response(data)

    def get_dealer_profile(self, dealer_id: int) -> dict[str, Any]:
        response = self._request("GET", f"/api/haendler/profil/basic/{dealer_id}")
        status = int(getattr(response, "status_code", 0))
        not_found = NotFoundError(
            f"Händler {dealer_id} nicht gefunden.",
            NEXT_STEP_DEALER,
        )
        if status in (404, 410) or 300 <= status < 400:
            raise not_found
        ctype = self._content_type(response).split(";")[0].strip().lower()
        if status == 200:
            if ctype and "json" not in ctype:
                raise not_found
            try:
                data = self._parse_json_body(response, kind="Händlerprofil")
            except SourceError as exc:
                raise not_found from exc
            return parse_dealer_profile(data, dealer_id)
        if status == 500 and "problem+json" in ctype:
            raise not_found
        raise SourceError(
            f"Quelle antwortete für das Händlerprofil mit HTTP {status}",
            "Später erneut versuchen oder Händler-ID prüfen",
        )
