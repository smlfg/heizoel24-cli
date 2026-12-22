"""Lesbare Zahlen- und Datumsformatierung für die Textausgabe."""

from __future__ import annotations

import math


def format_number_de(value: object, decimals: int = 2, *, thousands: bool = True) -> str:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "–"
    if not math.isfinite(number):
        return "–"
    spec = f",.{decimals}f" if thousands else f".{decimals}f"
    text = format(abs(number), spec)
    if thousands:
        text = text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    else:
        text = text.replace(".", ",")
    if number < 0 and float(f"{abs(number):.{decimals}f}") != 0:
        text = "-" + text
    return text


def format_signed_de(value: float, decimals: int = 2) -> str:
    sign = "+" if value >= 0 else "-"
    return sign + format_number_de(abs(value), decimals)


def format_rating_count(value: object) -> str:
    try:
        return str(int(value))
    except (TypeError, ValueError):
        return "0"
