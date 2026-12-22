"""Fehlerklassen mit festen Exit-Codes und nächstem Schritt."""

from __future__ import annotations

from typing import Any


class ToolError(Exception):
    exit_code = 3

    def __init__(
        self,
        message: str,
        next_step: str,
        *,
        exit_code: int | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.next_step = next_step
        if exit_code is not None:
            self.exit_code = exit_code
        self.details = details or {}


class NotFoundError(ToolError):
    exit_code = 1

    def __init__(
        self,
        message: str,
        next_step: str = "Bitte eine andere PLZ oder einen bekannten Ort angeben, z. B. heizoel24 angebote 74072",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, next_step, details=details)


class UsageError(ToolError):
    exit_code = 2

    def __init__(
        self,
        message: str,
        next_step: str = "Mit `heizoel24 --help` die erlaubten Befehle und Optionen anzeigen",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, next_step, details=details)


class NetworkError(ToolError):
    exit_code = 3

    def __init__(
        self,
        message: str,
        next_step: str = "Internetverbindung prüfen und erneut versuchen (Basis-URL per HEIZOEL24_BASE_URL änderbar)",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, next_step, details=details)


class SourceError(ToolError):
    exit_code = 3

    def __init__(
        self,
        message: str,
        next_step: str = "Später erneut versuchen oder die Eingaben mit `heizoel24 --help` prüfen",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, next_step, details=details)


class AuthError(ToolError):
    exit_code = 4

    def __init__(
        self,
        message: str,
        next_step: str = "Der Dienst ist login-frei; später erneut versuchen",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, next_step, details=details)
