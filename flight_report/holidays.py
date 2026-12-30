"""Curated catalogue of European holiday destinations and search scopes.

This module is pure data — it does not import the ``flights`` package — so it
stays cheap to import and easy to test.

Each destination is a *city* (or holiday island) that travellers would book a
trip to. A destination owns one or more airports: searching London means
asking Google Flights for any of Heathrow, Gatwick, Stansted, Luton, London
City or Southend, so the price really is "the cheapest way to London".

``code`` is a short, unique display code. For single-airport cities it is the
airport's IATA code (``KRK``); for multi-airport cities it is the city's
metropolitan code (``LON``, ``PAR``, ``ROM``, ``MIL``…).

The catalogue is split into three tiers so the user can trade thoroughness
for speed:

* tier 1 — 23 classic city-break and beach destinations (``Quick``)
* tier 2 — +29 popular destinations (``Standard``)
* tier 3 — +60 more, including smaller and seasonal airports (``Thorough``)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class HolidayDestination:
    """A place to go on holiday, and the airports that serve it."""

    code: str
    """Short unique display code, e.g. ``KRK`` or ``LON``."""

    name: str
    country: str
    airports: tuple[str, ...]
    """IATA codes searched together as alternatives for this destination."""

    tier: int = 2
    """1 = Quick, 2 = Standard, 3 = Thorough."""

    @property
    def label(self) -> str:
        return f"{self.name}, {self.country}"


class HolidayScope(Enum):
    """How many European destinations to check."""

    QUICK = "quick"
    STANDARD = "standard"
    THOROUGH = "thorough"

    @property
    def label(self) -> str:
        return {
            "quick": "Quick",
            "standard": "Standard",
            "thorough": "Thorough",
        }[self.value]

    @property
    def max_tier(self) -> int:
        return {"quick": 1, "standard": 2, "thorough": 3}[self.value]

    @property
    def description(self) -> str:
        return {
            "quick": "the most popular city-break and beach destinations",
            "standard": "a broad mix of city breaks, beaches and islands",
            "thorough": "smaller airports and seasonal destinations as well",
        }[self.value]


# (code, name, country, airports, tier)
_RAW_DESTINATIONS: tuple[tuple[str, str, str, tuple[str, ...], int], ...] = (
    # ------------------------------------------------------------------
    # Tier 1 — Quick (23)
    # ------------------------------------------------------------------
    ("LON", "London", "United Kingdom", ("LHR", "LGW", "STN", "LTN", "LCY", "SEN"), 1),
    ("PAR", "Paris", "France", ("CDG", "ORY", "BVA"), 1),
    ("BCN", "Barcelona", "Spain", ("BCN",), 1),
    ("ROM", "Rome", "Italy", ("FCO", "CIA"), 1),
    ("PRG", "Prague", "Czechia", ("PRG",), 1),
    ("AMS", "Amsterdam", "Netherlands", ("AMS",), 1),
    ("BER", "Berlin", "Germany", ("BER",), 1),
    ("VIE", "Vienna", "Austria", ("VIE",), 1),
    ("LIS", "Lisbon", "Portugal", ("LIS",), 1),
    ("MAD", "Madrid", "Spain", ("MAD",), 1),
    ("MIL", "Milan", "Italy", ("MXP", "LIN", "BGY"), 1),
    ("DUB", "Dublin", "Ireland", ("DUB",), 1),
    ("CPH", "Copenhagen", "Denmark", ("CPH",), 1),
    ("BUD", "Budapest", "Hungary", ("BUD",), 1),
    ("KRK", "Krakow", "Poland", ("KRK",), 1),
    ("VCE", "Venice", "Italy", ("VCE", "TSF"), 1),
    ("ATH", "Athens", "Greece", ("ATH",), 1),
    ("NCE", "Nice", "France", ("NCE",), 1),
    ("OPO", "Porto", "Portugal", ("OPO",), 1),
    ("MUC", "Munich", "Germany", ("MUC",), 1),
    ("AGP", "Malaga", "Spain", ("AGP",), 1),
    ("PMI", "Palma de Mallorca", "Spain", ("PMI",), 1),
    ("EDI", "Edinburgh", "United Kingdom", ("EDI",), 1),
    # ------------------------------------------------------------------
    # Tier 2 — Standard (29)
    # ------------------------------------------------------------------
    ("BRU", "Brussels", "Belgium", ("BRU", "CRL"), 2),
    ("ZRH", "Zurich", "Switzerland", ("ZRH",), 2),
    ("FRA", "Frankfurt", "Germany", ("FRA",), 2),
    ("HAM", "Hamburg", "Germany", ("HAM",), 2),
    ("DUS", "Dusseldorf", "Germany", ("DUS",), 2),
    ("WAW", "Warsaw", "Poland", ("WAW", "WMI"), 2),
    ("GDN", "Gdansk", "Poland", ("GDN",), 2),
    ("VLC", "Valencia", "Spain", ("VLC",), 2),
    ("SVQ", "Seville", "Spain", ("SVQ",), 2),
    ("ALC", "Alicante", "Spain", ("ALC",), 2),
    ("TFS", "Tenerife", "Spain", ("TFS", "TFN"), 2),
    ("LPA", "Gran Canaria", "Spain", ("LPA",), 2),
    ("NAP", "Naples", "Italy", ("NAP",), 2),
    ("FLR", "Florence", "Italy", ("FLR",), 2),
    ("PSA", "Pisa", "Italy", ("PSA",), 2),
    ("MRS", "Marseille", "France", ("MRS",), 2),
    ("HEL", "Helsinki", "Finland", ("HEL",), 2),
    ("RIX", "Riga", "Latvia", ("RIX",), 2),
    ("TLL", "Tallinn", "Estonia", ("TLL",), 2),
    ("DBV", "Dubrovnik", "Croatia", ("DBV",), 2),
    ("SPU", "Split", "Croatia", ("SPU",), 2),
    ("HER", "Heraklion", "Greece", ("HER",), 2),
    ("RHO", "Rhodes", "Greece", ("RHO",), 2),
    ("JTR", "Santorini", "Greece", ("JTR",), 2),
    ("MLA", "Malta", "Malta", ("MLA",), 2),
    ("LCA", "Larnaca", "Cyprus", ("LCA",), 2),
    ("IST", "Istanbul", "Türkiye", ("IST", "SAW"), 2),
    ("AYT", "Antalya", "Türkiye", ("AYT",), 2),
    ("REK", "Reykjavik", "Iceland", ("KEF",), 2),
    # ------------------------------------------------------------------
    # Tier 3 — Thorough (60)
    # ------------------------------------------------------------------
    ("OTP", "Bucharest", "Romania", ("OTP",), 3),
    ("SOF", "Sofia", "Bulgaria", ("SOF",), 3),
    ("BEG", "Belgrade", "Serbia", ("BEG",), 3),
    ("ZAG", "Zagreb", "Croatia", ("ZAG",), 3),
    ("LJU", "Ljubljana", "Slovenia", ("LJU",), 3),
    ("BTS", "Bratislava", "Slovakia", ("BTS",), 3),
    ("GLA", "Glasgow", "United Kingdom", ("GLA", "PIK"), 3),
    ("BFS", "Belfast", "United Kingdom", ("BFS", "BHD"), 3),
    ("BRS", "Bristol", "United Kingdom", ("BRS",), 3),
    ("BHX", "Birmingham", "United Kingdom", ("BHX",), 3),
    ("MAN", "Manchester", "United Kingdom", ("MAN",), 3),
    ("ORK", "Cork", "Ireland", ("ORK",), 3),
    ("BGO", "Bergen", "Norway", ("BGO",), 3),
    ("TOS", "Tromso", "Norway", ("TOS",), 3),
    ("GOT", "Gothenburg", "Sweden", ("GOT",), 3),
    ("RVN", "Rovaniemi", "Finland", ("RVN",), 3),
    ("EIN", "Eindhoven", "Netherlands", ("EIN",), 3),
    ("LUX", "Luxembourg", "Luxembourg", ("LUX",), 3),
    ("BSL", "Basel", "Switzerland", ("BSL",), 3),
    ("GVA", "Geneva", "Switzerland", ("GVA",), 3),
    ("FUE", "Fuerteventura", "Spain", ("FUE",), 3),
    ("MAH", "Menorca", "Spain", ("MAH",), 3),
    ("BIO", "Bilbao", "Spain", ("BIO",), 3),
    ("IBZ", "Ibiza", "Spain", ("IBZ",), 3),
    ("ACE", "Lanzarote", "Spain", ("ACE",), 3),
    ("SCQ", "Santiago de Compostela", "Spain", ("SCQ",), 3),
    ("VRN", "Verona", "Italy", ("VRN",), 3),
    ("BLQ", "Bologna", "Italy", ("BLQ",), 3),
    ("CTA", "Catania", "Italy", ("CTA",), 3),
    ("PMO", "Palermo", "Italy", ("PMO",), 3),
    ("CAG", "Cagliari", "Italy", ("CAG",), 3),
    ("BRI", "Bari", "Italy", ("BRI",), 3),
    ("CGN", "Cologne", "Germany", ("CGN",), 3),
    ("STR", "Stuttgart", "Germany", ("STR",), 3),
    ("SZG", "Salzburg", "Austria", ("SZG",), 3),
    ("INN", "Innsbruck", "Austria", ("INN",), 3),
    ("KTW", "Katowice", "Poland", ("KTW",), 3),
    ("POZ", "Poznan", "Poland", ("POZ",), 3),
    ("LYS", "Lyon", "France", ("LYS",), 3),
    ("BOD", "Bordeaux", "France", ("BOD",), 3),
    ("TLS", "Toulouse", "France", ("TLS",), 3),
    ("VNO", "Vilnius", "Lithuania", ("VNO",), 3),
    ("CFU", "Corfu", "Greece", ("CFU",), 3),
    ("SKG", "Thessaloniki", "Greece", ("SKG",), 3),
    ("CHQ", "Chania", "Greece", ("CHQ",), 3),
    ("JMK", "Mykonos", "Greece", ("JMK",), 3),
    ("KGS", "Kos", "Greece", ("KGS",), 3),
    ("ZTH", "Zakynthos", "Greece", ("ZTH",), 3),
    ("BOJ", "Burgas", "Bulgaria", ("BOJ",), 3),
    ("VAR", "Varna", "Bulgaria", ("VAR",), 3),
    ("TIA", "Tirana", "Albania", ("TIA",), 3),
    ("SJJ", "Sarajevo", "Bosnia and Herzegovina", ("SJJ",), 3),
    ("TIV", "Tivat", "Montenegro", ("TIV",), 3),
    ("DLM", "Dalaman", "Türkiye", ("DLM",), 3),
    ("BJV", "Bodrum", "Türkiye", ("BJV",), 3),
    ("ADB", "Izmir", "Türkiye", ("ADB",), 3),
    ("PFO", "Paphos", "Cyprus", ("PFO",), 3),
    ("BLL", "Billund", "Denmark", ("BLL",), 3),
    ("AJA", "Ajaccio", "France", ("AJA",), 3),
    ("OLB", "Olbia", "Italy", ("OLB",), 3),
)

HOLIDAY_DESTINATIONS: tuple[HolidayDestination, ...] = tuple(
    HolidayDestination(code=code, name=name, country=country, airports=airports, tier=tier)
    for code, name, country, airports, tier in _RAW_DESTINATIONS
)

_BY_CODE: dict[str, HolidayDestination] = {destination.code: destination for destination in HOLIDAY_DESTINATIONS}


def destinations_for_scope(scope: HolidayScope) -> tuple[HolidayDestination, ...]:
    """All destinations in ``scope``, sorted by name."""
    selected = [destination for destination in HOLIDAY_DESTINATIONS if destination.tier <= scope.max_tier]
    selected.sort(key=lambda destination: destination.name)
    return tuple(selected)


def destination_by_code(code: str) -> HolidayDestination | None:
    """Look up a destination by its display code (case-insensitive)."""
    return _BY_CODE.get(code.strip().upper())


def scope_time_estimate(scope: HolidayScope) -> int:
    """Rough expected duration of a holiday scan, in seconds.

    Every destination costs two round-trip lookups (one per starting city) and
    the library caps requests at about 10 per second, with two requests per
    round trip. Measured on live searches this lands around 0.55 s per
    destination; we round up a little for safety.
    """
    count = len(destinations_for_scope(scope))
    return max(5, int(round(count * 0.6)))
