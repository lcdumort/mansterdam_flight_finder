"""Shared builders so tests can create realistic report data compactly."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from flight_report.holidays import HolidayDestination
from flight_report.models import (
    AirportInfo,
    CabinClass,
    FlightOption,
    HolidayDeal,
    HolidaySearchResult,
    Leg,
    RouteSummary,
    StopFilter,
    TripParams,
)

AMS = AirportInfo("AMS", "Amsterdam Airport Schiphol")
MAN = AirportInfo("MAN", "Manchester Airport")
JFK = AirportInfo("JFK", "John F Kennedy International Airport")

DEPART = date(2027, 3, 10)
RETURN = date(2027, 3, 17)

LAYOVER_MINUTES = 60


def _legs(
    start_airport: str,
    end_airport: str,
    departure: datetime,
    leg_count: int,
    total_minutes: int,
    airline: str,
    airline_code: str,
) -> tuple[Leg, ...]:
    """Build ``leg_count`` legs whose total elapsed time equals ``total_minutes``.

    Connecting flights wait 60 minutes at each hub, so the flying time is
    ``total_minutes`` minus the layovers, split evenly over the legs.
    """
    leg_count = max(leg_count, 1)
    if leg_count == 1:
        return (
            Leg(
                airline=airline,
                airline_code=airline_code,
                flight_number=f"{airline_code} 100",
                departure_airport=start_airport,
                arrival_airport=end_airport,
                departure_time=departure,
                arrival_time=departure + timedelta(minutes=total_minutes),
                duration_minutes=total_minutes,
            ),
        )

    hubs = [code for code in ("LIS", "MAD", "FRA", "BRU") if code not in (start_airport, end_airport)]
    stops = [hubs[index % len(hubs)] for index in range(leg_count - 1)]
    airports = [start_airport, *stops, end_airport]

    flying_minutes = max(total_minutes - LAYOVER_MINUTES * (leg_count - 1), leg_count)
    base, remainder = divmod(flying_minutes, leg_count)
    durations = [base] * leg_count
    durations[-1] += remainder

    legs: list[Leg] = []
    clock = departure
    for index, minutes in enumerate(durations):
        arrival = clock + timedelta(minutes=minutes)
        legs.append(
            Leg(
                airline=airline,
                airline_code=airline_code,
                flight_number=f"{airline_code} {100 + index}",
                departure_airport=airports[index],
                arrival_airport=airports[index + 1],
                departure_time=clock,
                arrival_time=arrival,
                duration_minutes=minutes,
            )
        )
        clock = arrival + timedelta(minutes=LAYOVER_MINUTES)
    return tuple(legs)


def make_option(
    price: float | None,
    *,
    origin: str = "AMS",
    destination: str = "JFK",
    currency: str = "EUR",
    outbound_time: datetime | None = None,
    outbound_minutes: int = 420,
    outbound_legs: int = 1,
    outbound_airline: str = "KLM",
    outbound_airline_code: str = "KL",
    return_time: datetime | None = None,
    return_minutes: int = 430,
    return_legs: int = 1,
    return_airline: str = "KLM",
    return_airline_code: str = "KL",
) -> FlightOption:
    """Build a one-way option, or a round trip when ``return_time`` is given."""
    if outbound_time is None:
        outbound_time = datetime.combine(DEPART, time(9, 0))
    legs = _legs(
        origin,
        destination,
        outbound_time,
        outbound_legs,
        outbound_minutes,
        outbound_airline,
        outbound_airline_code,
    )
    return_legs_tuple: tuple[Leg, ...] = ()
    return_duration: int | None = None
    if return_time is not None:
        return_legs_tuple = _legs(
            destination,
            origin,
            return_time,
            return_legs,
            return_minutes,
            return_airline,
            return_airline_code,
        )
        return_duration = return_minutes
    return FlightOption(
        price=price,
        currency=currency,
        legs=legs,
        outbound_duration_minutes=outbound_minutes,
        return_legs=return_legs_tuple,
        return_duration_minutes=return_duration,
    )


def make_summary(
    origin: AirportInfo = AMS,
    destination: AirportInfo = JFK,
    options: Sequence[FlightOption] = (),
    *,
    currency: str = "EUR",
    unpriced_count: int = 0,
    error: str | None = None,
) -> RouteSummary:
    ordered = tuple(sorted(options, key=lambda option: option.price if option.price is not None else float("inf")))
    return RouteSummary(
        origin=origin,
        destination=destination,
        currency=currency,
        options=ordered,
        unpriced_count=unpriced_count,
        error=error,
    )


def make_params(**overrides: object) -> TripParams:
    values: dict[str, object] = {
        "depart_date": DEPART,
        "return_date": RETURN,
        "adults": 1,
        "cabin": CabinClass.ECONOMY,
        "max_stops": StopFilter.ANY,
        "currency": "EUR",
        "limit": 5,
    }
    values.update(overrides)
    return TripParams(**values)  # type: ignore[arg-type]


def round_trip_option(
    price: float | None,
    *,
    origin: str = "AMS",
    destination: str = "JFK",
    outbound_legs: int = 1,
    return_legs: int = 1,
    outbound_airline: str = "KLM",
    return_airline: str = "KLM",
    currency: str = "EUR",
) -> FlightOption:
    """Convenience wrapper: a round trip departing 10 Mar and returning 17 Mar 2027."""
    return make_option(
        price,
        origin=origin,
        destination=destination,
        currency=currency,
        outbound_time=datetime.combine(DEPART, time(9, 0)),
        return_time=datetime.combine(RETURN, time(11, 0)),
        outbound_legs=outbound_legs,
        return_legs=return_legs,
        outbound_airline=outbound_airline,
        return_airline=return_airline,
    )


HOLIDAY_ROUND_TRIP_RETURN = datetime.combine(RETURN, time(11, 0))


def make_destination(
    code: str = "KRK",
    name: str = "Krakow",
    country: str = "Poland",
    airports: Sequence[str] | None = None,
) -> HolidayDestination:
    return HolidayDestination(
        code=code,
        name=name,
        country=country,
        airports=tuple(airports) if airports is not None else (code,),
        tier=1,
    )


HOLIDAY_OUTBOUND = HOLIDAY_ROUND_TRIP_RETURN - timedelta(days=7)  # 10 Mar 2027, 11:00


def _holiday_summary(
    origin: AirportInfo,
    destination_info: AirportInfo,
    price: float | None,
    *,
    airline: str = "KLM",
    currency: str = "EUR",
    error: str | None = None,
    unpriced_count: int = 0,
    round_trip: bool = True,
    outbound_time: datetime | None = None,
    return_time: datetime | None = None,
) -> RouteSummary:
    if error is not None:
        return make_summary(origin, destination_info, [], currency=currency, error=error)
    options = []
    if price is not None:
        options.append(
            make_option(
                price,
                origin=origin.code,
                destination=destination_info.code,
                currency=currency,
                outbound_time=outbound_time or HOLIDAY_OUTBOUND,
                outbound_airline=airline,
                return_time=(return_time or HOLIDAY_ROUND_TRIP_RETURN) if round_trip else None,
                return_airline=airline,
            )
        )
    return make_summary(
        origin,
        destination_info,
        options,
        currency=currency,
        unpriced_count=unpriced_count,
    )


def make_deal(
    code: str = "KRK",
    name: str = "Krakow",
    country: str = "Poland",
    price_a: float | None = 200.0,
    price_b: float | None = 300.0,
    *,
    airline_a: str = "KLM",
    airline_b: str = "KLM",
    error_a: str | None = None,
    error_b: str | None = None,
    unpriced_a: int = 0,
    unpriced_b: int = 0,
    airports: Sequence[str] | None = None,
    currency: str = "EUR",
    round_trip: bool = True,
    outbound_a: datetime | None = None,
    outbound_b: datetime | None = None,
    return_a: datetime | None = None,
    return_b: datetime | None = None,
) -> HolidayDeal:
    """Build a holiday deal for AMS (trip_a) and MAN (trip_b).

    By default both cheapest flights depart at 11:00, land at 18:00 and return
    at 11:00 (so all timing gaps are zero). Pass ``outbound_a``/``outbound_b``
    and ``return_a``/``return_b`` to model different schedules.
    """
    destination = make_destination(code, name, country, airports)
    destination_info = AirportInfo(code=destination.code, name=destination.name)
    trip_a = _holiday_summary(
        AMS,
        destination_info,
        price_a,
        airline=airline_a,
        currency=currency,
        error=error_a,
        unpriced_count=unpriced_a,
        round_trip=round_trip,
        outbound_time=outbound_a,
        return_time=return_a,
    )
    trip_b = _holiday_summary(
        MAN,
        destination_info,
        price_b,
        airline=airline_b,
        currency=currency,
        error=error_b,
        unpriced_count=unpriced_b,
        round_trip=round_trip,
        outbound_time=outbound_b,
        return_time=return_b,
    )
    return HolidayDeal(destination=destination, trip_a=trip_a, trip_b=trip_b)


def make_holiday_result(
    deals: Sequence[HolidayDeal] = (),
    *,
    params: TripParams | None = None,
    generated_at: datetime | None = None,
) -> HolidaySearchResult:
    return HolidaySearchResult(
        origin_a=AMS,
        origin_b=MAN,
        params=params or make_params(limit=1),
        deals=tuple(deals),
        generated_at=generated_at or datetime(2027, 1, 5, 14, 30),
    )
