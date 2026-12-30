"""Adapter around the ``flights`` package (Python import name: ``fli``).

The ``flights`` package talks directly to Google Flights' internal API and
returns pydantic ``FlightResult`` objects. This module converts those into our
own small, dependency-free models (:class:`~flight_report.models.FlightOption`)
and normalises the library's quirks:

* round trips are returned as ``(outbound, return)`` tuples whose return row
  carries the total price for that exact pairing;
* ``price`` can be ``None`` for some rows (e.g. premium cabins);
* every failure mode is wrapped in :class:`FlightSearchError`.
"""

from __future__ import annotations

from typing import Any

from fli.models import (
    Airport,
    FlightSearchFilters,
    FlightSegment,
    MaxStops,
    PassengerInfo,
    SeatType,
    SortBy,
    TripType,
    display_name,
)
from fli.search import SearchFlights

from .models import CabinClass, FlightOption, Leg, SearchQuery, StopFilter

_CABIN_TO_FLI = {
    CabinClass.ECONOMY: SeatType.ECONOMY,
    CabinClass.PREMIUM_ECONOMY: SeatType.PREMIUM_ECONOMY,
    CabinClass.BUSINESS: SeatType.BUSINESS,
    CabinClass.FIRST: SeatType.FIRST,
}

_STOPS_TO_FLI = {
    StopFilter.ANY: MaxStops.ANY,
    StopFilter.NON_STOP: MaxStops.NON_STOP,
    StopFilter.ONE_STOP: MaxStops.ONE_STOP_OR_FEWER,
    StopFilter.TWO_STOPS: MaxStops.TWO_OR_FEWER_STOPS,
}

_MAX_ERROR_LENGTH = 300


class FlightSearchError(RuntimeError):
    """Raised when a Google Flights lookup fails."""


def _friendly_error(exc: Exception) -> str:
    message = " ".join(str(exc).split()) or exc.__class__.__name__
    if len(message) > _MAX_ERROR_LENGTH:
        message = message[: _MAX_ERROR_LENGTH - 1].rstrip() + "…"
    return message


def _airport(code: str) -> Airport:
    try:
        return Airport[code.upper()]
    except KeyError as exc:
        raise FlightSearchError(f"Unknown airport code: {code!r}") from exc


def build_filters(query: SearchQuery) -> FlightSearchFilters:
    """Translate a :class:`SearchQuery` into the library's filter model.

    When the query lists several destination airports (e.g. all London
    airports), Google Flights treats them as alternatives and returns the
    cheapest way to reach any of them — in both directions for round trips.
    """
    params = query.params
    origin = _airport(query.origin)
    destinations = [_airport(code) for code in query.destination_codes]
    if origin in destinations:
        raise FlightSearchError("The starting city and destination must be different")

    destination_choices = [[destination, 0] for destination in destinations]
    trip_type = TripType.ROUND_TRIP if params.return_date is not None else TripType.ONE_WAY
    try:
        segments = [
            FlightSegment(
                departure_airport=[[origin, 0]],
                arrival_airport=destination_choices,
                travel_date=params.depart_date.isoformat(),
            )
        ]
        if params.return_date is not None:
            segments.append(
                FlightSegment(
                    departure_airport=destination_choices,
                    arrival_airport=[[origin, 0]],
                    travel_date=params.return_date.isoformat(),
                )
            )
        return FlightSearchFilters(
            trip_type=trip_type,
            passenger_info=PassengerInfo(adults=params.adults),
            flight_segments=segments,
            stops=_STOPS_TO_FLI[params.max_stops],
            seat_type=_CABIN_TO_FLI[params.cabin],
            sort_by=SortBy.CHEAPEST,
        )
    except ValueError as exc:
        raise FlightSearchError(_friendly_error(exc)) from exc


def _airport_code(value: Any) -> str:
    return str(getattr(value, "name", value))


def _airline_name(airline: Any) -> str:
    try:
        return display_name(airline)
    except Exception:  # pragma: no cover - defensive, library internals may change
        return str(getattr(airline, "value", airline))


def _to_leg(leg: Any) -> Leg:
    return Leg(
        airline=_airline_name(leg.airline),
        airline_code=str(getattr(leg.airline, "name", "")),
        flight_number=str(leg.flight_number),
        departure_airport=_airport_code(leg.departure_airport),
        arrival_airport=_airport_code(leg.arrival_airport),
        departure_time=leg.departure_datetime,
        arrival_time=leg.arrival_datetime,
        duration_minutes=int(leg.duration),
    )


def _to_option(outbound: Any, inbound: Any | None, default_currency: str) -> FlightOption:
    if inbound is not None:
        # The outbound row's price is the cheapest total for that outbound
        # only. The return row returned for the selected outbound carries the
        # total price for this specific outbound + return pairing, so prefer
        # it and fall back to the outbound price if it has no price.
        price = inbound.price if inbound.price is not None else outbound.price
        currency = inbound.currency or outbound.currency
    else:
        price = outbound.price
        currency = outbound.currency

    return FlightOption(
        price=float(price) if price is not None else None,
        currency=(currency or default_currency).upper(),
        legs=tuple(_to_leg(leg) for leg in outbound.legs),
        outbound_duration_minutes=int(outbound.duration),
        return_legs=tuple(_to_leg(leg) for leg in inbound.legs) if inbound is not None else (),
        return_duration_minutes=int(inbound.duration) if inbound is not None else None,
    )


def convert_results(raw: Any, *, default_currency: str = "EUR") -> list[FlightOption]:
    """Convert the library's search output into sorted :class:`FlightOption`s."""
    if not raw:
        return []

    options: list[FlightOption] = []
    for item in raw:
        if isinstance(item, tuple):
            if not item:
                continue
            outbound = item[0]
            inbound = item[1] if len(item) > 1 else None
            options.append(_to_option(outbound, inbound, default_currency))
        else:
            options.append(_to_option(item, None, default_currency))

    # Cheapest first; itineraries without a price go last.
    options.sort(key=lambda option: (option.price is None, option.price if option.price is not None else 0.0))
    return options


class GoogleFlightsSearcher:
    """Runs one Google Flights lookup through the ``flights`` package.

    A fresh ``SearchFlights`` client is created per lookup when no client is
    injected, because the library documents its client as stateful and not
    thread-safe. The searcher itself is therefore safe to share between
    threads as long as ``client`` is not provided.
    """

    def __init__(self, client: SearchFlights | None = None) -> None:
        self._client = client

    def search(self, query: SearchQuery) -> list[FlightOption]:
        """Return every itinerary found for ``query``, cheapest first."""
        params = query.params
        try:
            filters = build_filters(query)
            client = self._client if self._client is not None else SearchFlights()
            raw = client.search(
                filters,
                top_n=params.limit,
                currency=params.currency,
                language=params.language,
            )
        except FlightSearchError:
            raise
        except Exception as exc:  # noqa: BLE001 - the scraper raises many exception types
            raise FlightSearchError(_friendly_error(exc)) from exc
        return convert_results(raw, default_currency=params.currency)
