"""Länder-, Sorten-, Options- und Ortsdaten für heizoel24."""

from __future__ import annotations

import re
import unicodedata

from .errors import UsageError

COUNTRIES: dict[str, dict] = {
    "de": {
        "id": 1,
        "name": "Deutschland",
        "plz_len": 5,
        "currency": "€",
        "default_product": "standard",
        "products": {
            "standard": {"id": 1, "name": "Standard"},
            "super": {"id": 2, "name": "Super"},
            "ecotherm": {"id": 16, "name": "Ecotherm"},
            "vitatherm": {"id": 19, "name": "OMV Vitatherm"},
            "bio10": {"id": 4, "name": "Bio 10"},
        },
    },
    "at": {
        "id": 2,
        "name": "Österreich",
        "plz_len": 4,
        "currency": "€",
        "default_product": "schwefelfrei",
        "products": {
            "schwefelfrei": {"id": 6, "name": "Schwefelfrei"},
            "super": {"id": 8, "name": "Super"},
            "vitatherm": {"id": 19, "name": "OMV Vitatherm"},
            "bio10": {"id": 9, "name": "Bio 10"},
            "schwechat": {"id": 7, "name": "Schwechat 2000"},
        },
    },
    "ch": {
        "id": 3,
        "name": "Schweiz",
        "plz_len": 4,
        "currency": "CHF",
        "default_product": "oeko",
        "products": {
            "oeko": {"id": 12, "name": "Ökoheizöl"},
            "oeko-super": {"id": 14, "name": "Ökoheizöl Super"},
        },
    },
}

PAYMENTS: dict[str, dict] = {
    "bar": {"id": 6, "name": "bar bei Lieferung"},
    "ec": {"id": 4, "name": "EC-Karte bei Lieferung"},
    "rechnung": {"id": 30, "name": "auf Rechnung"},
    "paypal": {"id": 476, "name": "PayPal"},
    "sepa": {"id": 3, "name": "SEPA-Lastschrift"},
    "vorkasse": {"id": 10, "name": "Vorkasse"},
    "monatlich": {"id": 23, "name": "monatlich"},
}

DELIVERIES: dict[str, dict] = {
    "maximal": {"id": 5, "name": "maximal"},
    "kurz": {"id": 15, "name": "kurz (3 - 10 Werktage)"},
    "express48": {"id": 1, "name": "Express 48 Std. (Mo-Fr)"},
    "express24": {"id": 31, "name": "Express 24 Std. (Mo-Fr)"},
}

TRUCKS: dict[str, dict] = {
    "haenger": {"id": 11, "name": "mit Hänger"},
    "ohne-haenger": {"id": 13, "name": "ohne Hänger"},
    "klein": {"id": 12, "name": "max. 10 t"},
}

TUBES: dict[int, dict] = {
    40: {"id": 9, "name": "bis 40m"},
    60: {"id": 7, "name": "bis 60m"},
    80: {"id": 8, "name": "bis 80m"},
}

SORTS = ("preis", "bewertung", "lieferzeit")


def normalize_name(text: str) -> str:
    value = text.strip().lower()
    value = (
        value.replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", value)


_CITY_DATA: list[tuple[tuple[str, ...], str, str]] = [
    # Deutschland (Auswahl der Groß- und wichtigen Städte)
    (("Berlin",), "10115", "de"),
    (("Hamburg",), "20095", "de"),
    (("München", "Muenchen"), "80331", "de"),
    (("Köln", "Koeln"), "50667", "de"),
    (("Frankfurt", "Frankfurt am Main", "Frankfurt/Main"), "60311", "de"),
    (("Stuttgart",), "70173", "de"),
    (("Düsseldorf", "Duesseldorf"), "40213", "de"),
    (("Leipzig",), "04109", "de"),
    (("Dortmund",), "44135", "de"),
    (("Essen",), "45127", "de"),
    (("Bremen",), "28195", "de"),
    (("Dresden",), "01067", "de"),
    (("Hannover", "Hanover"), "30159", "de"),
    (("Nürnberg", "Nuernberg"), "90402", "de"),
    (("Duisburg",), "47051", "de"),
    (("Bochum",), "44787", "de"),
    (("Wuppertal",), "42103", "de"),
    (("Bielefeld",), "33602", "de"),
    (("Bonn",), "53111", "de"),
    (("Münster", "Muenster"), "48143", "de"),
    (("Mannheim",), "68159", "de"),
    (("Karlsruhe",), "76133", "de"),
    (("Augsburg",), "86150", "de"),
    (("Wiesbaden",), "65183", "de"),
    (("Mönchengladbach", "Moenchengladbach"), "41061", "de"),
    (("Gelsenkirchen",), "45879", "de"),
    (("Braunschweig",), "38100", "de"),
    (("Chemnitz",), "09111", "de"),
    (("Kiel",), "24103", "de"),
    (("Aachen",), "52062", "de"),
    (("Halle", "Halle (Saale)", "Halle/Saale"), "06108", "de"),
    (("Magdeburg",), "39104", "de"),
    (("Freiburg", "Freiburg im Breisgau"), "79098", "de"),
    (("Krefeld",), "47798", "de"),
    (("Mainz",), "55116", "de"),
    (("Lübeck", "Luebeck"), "23552", "de"),
    (("Erfurt",), "99084", "de"),
    (("Oberhausen",), "46045", "de"),
    (("Rostock",), "18055", "de"),
    (("Kassel",), "34117", "de"),
    (("Hagen",), "58095", "de"),
    (("Saarbrücken", "Saarbruecken"), "66111", "de"),
    (("Hamm",), "59065", "de"),
    (("Potsdam",), "14467", "de"),
    (("Ludwigshafen", "Ludwigshafen am Rhein"), "67059", "de"),
    (("Mülheim", "Mülheim an der Ruhr"), "45468", "de"),
    (("Oldenburg",), "26122", "de"),
    (("Osnabrück", "Osnabrueck"), "49074", "de"),
    (("Leverkusen",), "51373", "de"),
    (("Heidelberg",), "69115", "de"),
    (("Solingen",), "42651", "de"),
    (("Neuss",), "41460", "de"),
    (("Darmstadt",), "64283", "de"),
    (("Paderborn",), "33098", "de"),
    (("Regensburg",), "93047", "de"),
    (("Ingolstadt",), "85049", "de"),
    (("Würzburg", "Wuerzburg"), "97070", "de"),
    (("Fürth", "Fuerth"), "90762", "de"),
    (("Wolfsburg",), "38440", "de"),
    (("Offenbach", "Offenbach am Main"), "63065", "de"),
    (("Ulm",), "89073", "de"),
    (("Heilbronn",), "74072", "de"),
    (("Pforzheim",), "75172", "de"),
    (("Göttingen", "Goettingen"), "37073", "de"),
    (("Trier",), "54290", "de"),
    (("Jena",), "07743", "de"),
    (("Siegen",), "57072", "de"),
    (("Hildesheim",), "31134", "de"),
    (("Cottbus",), "03046", "de"),
    (("Schwerin",), "19053", "de"),
    (("Esslingen", "Esslingen am Neckar"), "73728", "de"),
    (("Bamberg",), "96047", "de"),
    (("Bayreuth",), "95444", "de"),
    (("Aschaffenburg",), "63739", "de"),
    (("Koblenz",), "56068", "de"),
    (("Flensburg",), "24937", "de"),
    (("Neubrandenburg",), "17033", "de"),
    (("Aalen",), "73430", "de"),
    (("Reutlingen",), "72764", "de"),
    (("Tübingen", "Tuebingen"), "72070", "de"),
    (("Friedrichshafen",), "88045", "de"),
    (("Konstanz",), "78462", "de"),
    (("Lüneburg", "Lueneburg"), "21335", "de"),
    (("Marburg",), "35037", "de"),
    (("Gießen", "Giessen"), "35390", "de"),
    (("Wetzlar",), "35578", "de"),
    (("Passau",), "94032", "de"),
    (("Landshut",), "84028", "de"),
    (("Rosenheim",), "83022", "de"),
    (("Kempten",), "87435", "de"),
    (("Schweinfurt",), "97421", "de"),
    (("Erlangen",), "91054", "de"),
    (("Kaiserslautern",), "67655", "de"),
    (("Ludwigsburg",), "71638", "de"),
    (("Göppingen", "Goeppingen"), "73033", "de"),
    (("Schwäbisch Hall", "Schwaebisch Hall"), "74523", "de"),
    (("Bad Mergentheim",), "97980", "de"),
    # Österreich
    (("Wien", "Vienna"), "1010", "at"),
    (("Graz",), "8010", "at"),
    (("Linz",), "4020", "at"),
    (("Salzburg",), "5020", "at"),
    (("Innsbruck",), "6020", "at"),
    (("Klagenfurt",), "9020", "at"),
    (("Villach",), "9500", "at"),
    (("Wels",), "4600", "at"),
    (("St. Pölten", "St Poelten", "Sankt Pölten"), "3100", "at"),
    (("Bregenz",), "6900", "at"),
    (("Eisenstadt",), "7000", "at"),
    # Schweiz
    (("Zürich", "Zuerich", "Zurich"), "8001", "ch"),
    (("Bern", "Berne"), "3011", "ch"),
    (("Basel",), "4001", "ch"),
    (("Genf", "Geneve", "Genève"), "1201", "ch"),
    (("Lausanne",), "1003", "ch"),
    (("Luzern",), "6003", "ch"),
    (("St. Gallen", "St Gallen", "Sankt Gallen"), "9000", "ch"),
    (("Winterthur",), "8400", "ch"),
    (("Lugano",), "6900", "ch"),
    (("Biel", "Biel/Bienne"), "2502", "ch"),
    (("Chur",), "7000", "ch"),
    (("Sion",), "1950", "ch"),
]

CITY_MAP: dict[str, tuple[str, str]] = {}
for _names, _plz, _land in _CITY_DATA:
    for _name in _names:
        CITY_MAP[normalize_name(_name)] = (_plz, _land)


def parse_land(value: str | None, default: str = "de") -> str:
    if value is None:
        return default
    land = value.strip().lower()
    if land not in COUNTRIES:
        raise UsageError(
            f"Ungültiges Land: {value!r}. Erlaubt: de, at, ch",
            "Bitte --land de, --land at oder --land ch angeben",
        )
    return land


def country_name(land: str) -> str:
    return COUNTRIES[land]["name"]


def resolve_location(value: str, land_option: str | None) -> tuple[str, str]:
    """Ort/PLZ in (PLZ, Land) auflösen, ohne Anfrage an die Quelle."""
    raw = (value or "").strip()
    if not raw:
        raise UsageError(
            "Ort oder PLZ fehlt",
            "Bitte eine PLZ oder einen bekannten Ort angeben, z. B. heizoel24 angebote 74072",
        )
    explicit_land = parse_land(land_option, default="") if land_option is not None else None
    if raw.isascii() and raw.isdigit():
        land = explicit_land or "de"
        expected = COUNTRIES[land]["plz_len"]
        if len(raw) != expected:
            raise UsageError(
                f"Ungültige PLZ {raw!r} für {country_name(land)}: erwartet {expected} Ziffern",
                f"Bitte eine {expected}-stellige PLZ angeben, z. B. heizoel24 angebote "
                + ("74072" if land == "de" else "1010"),
            )
        return raw, land
    key = normalize_name(raw)
    if key and key in CITY_MAP:
        plz, city_land = CITY_MAP[key]
        if explicit_land is not None and explicit_land != city_land:
            raise UsageError(
                f"Ort {raw!r} liegt in {country_name(city_land)}, nicht in {country_name(explicit_land)}",
                f"Bitte --land {city_land} verwenden oder eine PLZ im gewählten Land angeben",
            )
        return plz, city_land
    raise UsageError(
        f"Unbekannter Ort: {raw!r}. Bitte eine PLZ angeben (DE 5-stellig, AT/CH 4-stellig).",
        "Bitte eine PLZ angeben, z. B. heizoel24 angebote 74072, oder einen bekannten Ort wie Heilbronn, Wien oder Zuerich",
    )


def resolve_product(land: str, sorte: str | None) -> str:
    products = COUNTRIES[land]["products"]
    if sorte is None:
        return COUNTRIES[land]["default_product"]
    value = sorte.strip().lower()
    if value not in products:
        allowed = ", ".join(products.keys())
        raise UsageError(
            f"Ungültige Sorte für {country_name(land)}: {sorte!r}. Erlaubt: {allowed}",
            f"Bitte eine erlaubte Sorte wählen, z. B. --sorte {COUNTRIES[land]['default_product']}",
        )
    return value


def product_name(land: str, sorte: str) -> str:
    return COUNTRIES[land]["products"][sorte]["name"]


def product_id(land: str, sorte: str) -> int:
    return COUNTRIES[land]["products"][sorte]["id"]
