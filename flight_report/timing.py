"""Meet-up timing: when each traveller leaves, lands and returns.

Two people flying to the same destination care about more than price: do they
land at roughly the same time, and do they have to get up at wildly different
times to reach their departure airport? This module turns the two cheapest
itineraries into those comparisons.

All times are the local times Google Flights reports for the respective
airports. "Be at the airport" is the outbound departure time minus
:data:`AIRPORT_BUFFER_MINUTES` (two hours by default).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import FlightOption

#: How long before departure you want to be at the airport (minutes).
AIRPORT_BUFFER_MINUTES = 120


def airport_arrival_time(departure: datetime) -> datetime:
    """The time to be at the airport for a flight: the check-in buffer before departure."""
    return departure - timedelta(minutes=AIRPORT_BUFFER_MINUTES)


def _gap_minutes(first: datetime | None, second: datetime | None) -> int | None:
    if first is None or second is None:
        return None
    return int(abs((first - second).total_seconds()) // 60)


def _earlier(
    first: datetime | None,
    second: datetime | None,
    first_code: str,
    second_code: str,
) -> str | None:
    """Which of the two moments is earlier, as an origin code (``None`` if equal/unknown)."""
    if first is None or second is None or first == second:
        return None
    return first_code if first < second else second_code


@dataclass(frozen=True)
class MeetupTiming:
    """Scheduling comparison between two travellers' cheapest itineraries.

    The ``*_a`` fields belong to the traveller starting in ``origin_a`` and the
    ``*_b`` fields to the traveller starting in ``origin_b``.
    """

    origin_a: str
    origin_b: str
    depart_a: datetime | None = None
    depart_b: datetime | None = None
    be_at_airport_a: datetime | None = None
    be_at_airport_b: datetime | None = None
    arrive_a: datetime | None = None
    arrive_b: datetime | None = None
    arrival_airport_a: str | None = None
    arrival_airport_b: str | None = None
    return_depart_a: datetime | None = None
    return_depart_b: datetime | None = None
    return_airport_a: str | None = None
    return_airport_b: str | None = None

    @property
    def airport_gap_minutes(self) -> int | None:
        """How far apart the times are when each traveller must be at their departure airport."""
        return _gap_minutes(self.be_at_airport_a, self.be_at_airport_b)

    @property
    def airport_earlier(self) -> str | None:
        """Whose airport time is earlier (``None`` when both are the same)."""
        return _earlier(self.be_at_airport_a, self.be_at_airport_b, self.origin_a, self.origin_b)

    @property
    def arrival_gap_minutes(self) -> int | None:
        """How far apart the two arrival times at the destination are."""
        return _gap_minutes(self.arrive_a, self.arrive_b)

    @property
    def arrival_earlier(self) -> str | None:
        """Who lands at the destination earlier (``None`` when both land at the same time)."""
        return _earlier(self.arrive_a, self.arrive_b, self.origin_a, self.origin_b)

    @property
    def return_gap_minutes(self) -> int | None:
        """How far apart the two return departures from the destination are."""
        return _gap_minutes(self.return_depart_a, self.return_depart_b)

    @property
    def return_earlier(self) -> str | None:
        """Whose return flight leaves the destination earlier (``None`` when simultaneous)."""
        return _earlier(self.return_depart_a, self.return_depart_b, self.origin_a, self.origin_b)


def timing_for_options(
    origin_a: str,
    origin_b: str,
    option_a: FlightOption | None,
    option_b: FlightOption | None,
) -> MeetupTiming | None:
    """Build the :class:`MeetupTiming` for two travellers' selected flights.

    Returns ``None`` if either traveller has no flight. Return-flight gaps are
    left as ``None`` for one-way options.
    """
    if option_a is None or option_b is None:
        return None
    if not option_a.legs or not option_b.legs:
        return None

    depart_a = option_a.legs[0].departure_time
    depart_b = option_b.legs[0].departure_time
    return_a = option_a.return_legs
    return_b = option_b.return_legs
    return MeetupTiming(
        origin_a=origin_a,
        origin_b=origin_b,
        depart_a=depart_a,
        depart_b=depart_b,
        be_at_airport_a=airport_arrival_time(depart_a),
        be_at_airport_b=airport_arrival_time(depart_b),
        arrive_a=option_a.legs[-1].arrival_time,
        arrive_b=option_b.legs[-1].arrival_time,
        arrival_airport_a=option_a.legs[-1].arrival_airport,
        arrival_airport_b=option_b.legs[-1].arrival_airport,
        return_depart_a=return_a[0].departure_time if return_a else None,
        return_depart_b=return_b[0].departure_time if return_b else None,
        return_airport_a=return_a[0].departure_airport if return_a else None,
        return_airport_b=return_b[0].departure_airport if return_b else None,
    )
