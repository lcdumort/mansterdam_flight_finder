"""Airport catalogue built from the ``flights`` package data."""

from __future__ import annotations

from functools import lru_cache

from fli.models import Airport, display_name

from .models import AirportInfo


@lru_cache(maxsize=1)
def load_airports() -> tuple[AirportInfo, ...]:
    """All airports known to the ``flights`` package, sorted by IATA code."""
    airports = [AirportInfo(code=member.name, name=display_name(member)) for member in Airport]
    airports.sort(key=lambda airport: airport.code)
    return tuple(airports)


@lru_cache(maxsize=1)
def _index() -> dict[str, AirportInfo]:
    return {airport.code: airport for airport in load_airports()}


def airport_codes() -> list[str]:
    """IATA codes for every known airport, sorted alphabetically."""
    return [airport.code for airport in load_airports()]


def get_airport(code: str) -> AirportInfo | None:
    """Look up an airport by IATA code (case-insensitive)."""
    return _index().get(code.strip().upper())


def index_of(code: str) -> int | None:
    """Position of ``code`` in :func:`airport_codes`, or ``None`` if unknown."""
    try:
        return airport_codes().index(code.upper())
    except ValueError:
        return None
