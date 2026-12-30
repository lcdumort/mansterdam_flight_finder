"""Core data models for the flight comparison report.

These models are deliberately independent from the ``fli`` (``flights``)
package so the report logic can be tested and reused without any network
access.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from statistics import median

from .holidays import HolidayDestination
from .timing import MeetupTiming, timing_for_options

_TIE_EPSILON = 0.005  # fares are in whole currency units; treat < half a cent as a tie


class CabinClass(Enum):
    """Cabin classes offered by Google Flights."""

    ECONOMY = "Economy"
    PREMIUM_ECONOMY = "Premium economy"
    BUSINESS = "Business"
    FIRST = "First"

    @property
    def label(self) -> str:
        return self.value


class StopFilter(Enum):
    """Maximum number of stops to allow on each direction."""

    ANY = "Any number of stops"
    NON_STOP = "Non-stop only"
    ONE_STOP = "1 stop or fewer"
    TWO_STOPS = "2 stops or fewer"

    @property
    def label(self) -> str:
        return self.value


@dataclass(frozen=True)
class AirportInfo:
    """A single airport, identified by its IATA code."""

    code: str
    name: str

    @property
    def label(self) -> str:
        """Label used in dropdowns, e.g. ``AMS · Amsterdam Airport Schiphol``."""
        return f"{self.code} · {self.name}"

    @property
    def long_name(self) -> str:
        """Human sentence label, e.g. ``Amsterdam Airport Schiphol (AMS)``."""
        return f"{self.name} ({self.code})"


@dataclass(frozen=True)
class TripParams:
    """Everything that defines *how* and *when* we travel.

    The same params are used for both starting cities so the comparison is
    apples-to-apples.
    """

    depart_date: date
    return_date: date | None = None
    adults: int = 1
    cabin: CabinClass = CabinClass.ECONOMY
    max_stops: StopFilter = StopFilter.ANY
    currency: str = "EUR"
    limit: int = 5
    language: str = "en"

    def __post_init__(self) -> None:
        if self.return_date is not None and self.return_date < self.depart_date:
            raise ValueError("Return date cannot be before the departure date")
        if not 1 <= self.adults <= 9:
            raise ValueError("Number of adults must be between 1 and 9")
        if not 1 <= self.limit <= 10:
            raise ValueError("Number of options to compare must be between 1 and 10")
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError(f"Invalid currency code: {self.currency!r}")

    @property
    def is_round_trip(self) -> bool:
        return self.return_date is not None


@dataclass(frozen=True)
class SearchQuery:
    """One lookup: an origin airport, one or more destination airports, trip params.

    ``destination`` is the primary (or display) code. When a city has several
    airports, ``destination_airports`` lists all of them; Google Flights then
    returns the cheapest option across those airports.
    """

    origin: str
    destination: str
    params: TripParams
    destination_airports: tuple[str, ...] | None = None

    @property
    def destination_codes(self) -> tuple[str, ...]:
        """The airport codes to search as the destination."""
        if self.destination_airports:
            return tuple(self.destination_airports)
        return (self.destination,)


@dataclass(frozen=True)
class Leg:
    """A single flown segment (one take-off and one landing)."""

    airline: str
    airline_code: str
    flight_number: str
    departure_airport: str
    arrival_airport: str
    departure_time: datetime
    arrival_time: datetime
    duration_minutes: int


@dataclass(frozen=True)
class FlightOption:
    """One bookable itinerary: outbound legs plus optional return legs."""

    price: float | None
    currency: str
    legs: tuple[Leg, ...]
    outbound_duration_minutes: int
    return_legs: tuple[Leg, ...] = ()
    return_duration_minutes: int | None = None

    @property
    def is_round_trip(self) -> bool:
        return bool(self.return_legs)

    @property
    def outbound_stops(self) -> int:
        return max(len(self.legs) - 1, 0)

    @property
    def return_stops(self) -> int:
        return max(len(self.return_legs) - 1, 0)

    @property
    def total_duration_minutes(self) -> int:
        return self.outbound_duration_minutes + (self.return_duration_minutes or 0)

    @staticmethod
    def _airlines(legs: tuple[Leg, ...]) -> tuple[str, ...]:
        names: list[str] = []
        for leg in legs:
            if leg.airline not in names:
                names.append(leg.airline)
        return tuple(names)

    @property
    def outbound_airlines(self) -> tuple[str, ...]:
        return self._airlines(self.legs)

    @property
    def return_airlines(self) -> tuple[str, ...]:
        return self._airlines(self.return_legs)

    @property
    def airlines(self) -> tuple[str, ...]:
        names = list(self._airlines(self.legs))
        for name in self._airlines(self.return_legs):
            if name not in names:
                names.append(name)
        return tuple(names)

    @property
    def outbound_airports(self) -> tuple[str, ...]:
        """Every airport touched on the outbound journey, in order."""
        return (self.legs[0].departure_airport, *(leg.arrival_airport for leg in self.legs))

    @property
    def return_airports(self) -> tuple[str, ...]:
        """Every airport touched on the return journey, in order."""
        if not self.return_legs:
            return ()
        return (
            self.return_legs[0].departure_airport,
            *(leg.arrival_airport for leg in self.return_legs),
        )


@dataclass(frozen=True)
class RouteSummary:
    """What we found for one origin → destination pair."""

    origin: AirportInfo
    destination: AirportInfo
    currency: str
    options: tuple[FlightOption, ...] = ()
    unpriced_count: int = 0
    error: str | None = None

    @property
    def priced_options(self) -> tuple[FlightOption, ...]:
        return tuple(option for option in self.options if option.price is not None)

    @property
    def has_results(self) -> bool:
        return bool(self.priced_options)

    @property
    def problem_text(self) -> str | None:
        """Human-readable reason when this route has no usable results."""
        if self.error:
            return f"Search failed: {self.error}"
        if self.has_results:
            return None
        if self.unpriced_count:
            return "Google Flights returned flights but no prices for this search"
        return "No flights found for these dates and filters"

    @property
    def prices(self) -> tuple[float, ...]:
        return tuple(float(option.price) for option in self.priced_options if option.price is not None)

    @property
    def cheapest(self) -> FlightOption | None:
        priced = self.priced_options
        if not priced:
            return None
        return min(priced, key=lambda option: option.price if option.price is not None else float("inf"))

    @property
    def cheapest_price(self) -> float | None:
        cheapest = self.cheapest
        return float(cheapest.price) if cheapest is not None and cheapest.price is not None else None

    @property
    def cheapest_nonstop(self) -> FlightOption | None:
        """Cheapest itinerary that is non-stop in both directions."""
        nonstop = [
            option
            for option in self.priced_options
            if option.outbound_stops == 0 and option.return_stops == 0
        ]
        if not nonstop:
            return None
        return min(nonstop, key=lambda option: option.price if option.price is not None else float("inf"))

    @property
    def lowest_price(self) -> float | None:
        prices = self.prices
        return min(prices) if prices else None

    @property
    def highest_price(self) -> float | None:
        prices = self.prices
        return max(prices) if prices else None

    @property
    def average_price(self) -> float | None:
        prices = self.prices
        return sum(prices) / len(prices) if prices else None

    @property
    def median_price(self) -> float | None:
        prices = self.prices
        return float(median(prices)) if prices else None

    @property
    def option_count(self) -> int:
        return len(self.priced_options)


@dataclass(frozen=True)
class ComparisonReport:
    """The full report: fares from two origins to the same destination."""

    route_a: RouteSummary
    route_b: RouteSummary
    params: TripParams
    generated_at: datetime

    @property
    def routes(self) -> tuple[RouteSummary, RouteSummary]:
        return (self.route_a, self.route_b)

    @property
    def destination(self) -> AirportInfo:
        return self.route_a.destination

    @property
    def is_comparable(self) -> bool:
        return self.route_a.has_results and self.route_b.has_results

    @property
    def cheaper(self) -> RouteSummary | None:
        """The route with the lower cheapest fare, or ``None`` on a tie / no data."""
        if not self.is_comparable:
            return None
        price_a = self.route_a.cheapest_price
        price_b = self.route_b.cheapest_price
        assert price_a is not None and price_b is not None
        if abs(price_a - price_b) < _TIE_EPSILON:
            return None
        return self.route_a if price_a < price_b else self.route_b

    @property
    def pricier(self) -> RouteSummary | None:
        cheaper = self.cheaper
        if cheaper is None:
            return None
        return self.route_b if cheaper is self.route_a else self.route_a

    @property
    def is_tie(self) -> bool:
        return self.is_comparable and self.cheaper is None

    @property
    def price_difference(self) -> float | None:
        """Absolute difference between the two cheapest fares."""
        if not self.is_comparable:
            return None
        price_a = self.route_a.cheapest_price
        price_b = self.route_b.cheapest_price
        assert price_a is not None and price_b is not None
        return abs(price_a - price_b)

    @property
    def price_difference_pct(self) -> float | None:
        """How much cheaper (in %) the cheaper origin is vs the pricier one.

        Expressed relative to the pricier fare, e.g. 414 vs 512 → 19.1%.
        """
        difference = self.price_difference
        pricier = self.pricier
        if difference is None or pricier is None or pricier.cheapest_price is None or pricier.cheapest_price <= 0:
            return None
        return difference / pricier.cheapest_price * 100.0

    @property
    def trip_total(self) -> float | None:
        """Combined price when both travellers fly: cheapest A + cheapest B."""
        if not self.is_comparable:
            return None
        price_a = self.route_a.cheapest_price
        price_b = self.route_b.cheapest_price
        assert price_a is not None and price_b is not None
        return price_a + price_b

    @property
    def timing(self) -> MeetupTiming | None:
        """Meet-up timing (airport times, arrivals, return departures) of the cheapest fares."""
        return timing_for_options(
            self.route_a.origin.code,
            self.route_b.origin.code,
            self.route_a.cheapest,
            self.route_b.cheapest,
        )


@dataclass(frozen=True)
class HolidayDeal:
    """One candidate holiday: a destination priced from both starting cities.

    The total price of the trip is the cheapest fare from city A plus the
    cheapest fare from city B — e.g. €200 from Amsterdam + €300 from
    Manchester = €500.
    """

    destination: HolidayDestination
    trip_a: RouteSummary
    trip_b: RouteSummary

    @property
    def cheapest_a(self) -> float | None:
        return self.trip_a.cheapest_price

    @property
    def cheapest_b(self) -> float | None:
        return self.trip_b.cheapest_price

    @property
    def total_price(self) -> float | None:
        """The combined trip price, or ``None`` if either city has no fare."""
        price_a = self.cheapest_a
        price_b = self.cheapest_b
        if price_a is None or price_b is None:
            return None
        return price_a + price_b

    @property
    def has_total(self) -> bool:
        return self.total_price is not None

    @property
    def problem(self) -> str | None:
        """Why this destination has no total price, or ``None`` if it has one."""
        if self.has_total:
            return None
        parts: list[str] = []
        for summary in (self.trip_a, self.trip_b):
            text = summary.problem_text
            if text:
                parts.append(f"{summary.origin.code}: {text}")
        return "; ".join(parts) or "No complete price available"

    @property
    def timing(self) -> MeetupTiming | None:
        """Meet-up timing of this deal's cheapest flights, or ``None`` if unpriced."""
        return timing_for_options(
            self.trip_a.origin.code,
            self.trip_b.origin.code,
            self.trip_a.cheapest,
            self.trip_b.cheapest,
        )


@dataclass(frozen=True)
class HolidaySearchResult:
    """Every destination that was checked, priced from both starting cities."""

    origin_a: AirportInfo
    origin_b: AirportInfo
    params: TripParams
    deals: tuple[HolidayDeal, ...]
    generated_at: datetime

    @property
    def ranked_deals(self) -> tuple[HolidayDeal, ...]:
        """Deals with a complete price, cheapest combined total first."""
        priced = [deal for deal in self.deals if deal.total_price is not None]
        priced.sort(
            key=lambda deal: (
                deal.total_price if deal.total_price is not None else float("inf"),
                deal.destination.name,
            )
        )
        return tuple(priced)

    @property
    def unavailable_deals(self) -> tuple[HolidayDeal, ...]:
        """Deals that could not be priced from both cities."""
        return tuple(deal for deal in self.deals if not deal.has_total)

    @property
    def cheapest(self) -> HolidayDeal | None:
        ranked = self.ranked_deals
        return ranked[0] if ranked else None

    @property
    def totals(self) -> tuple[float, ...]:
        """Combined totals of the priced deals, cheapest first."""
        return tuple(
            float(deal.total_price) for deal in self.ranked_deals if deal.total_price is not None
        )

    @property
    def median_total(self) -> float | None:
        totals = self.totals
        return float(median(totals)) if totals else None

    @property
    def average_total(self) -> float | None:
        totals = self.totals
        return sum(totals) / len(totals) if totals else None

    @property
    def highest_total(self) -> float | None:
        totals = self.totals
        return max(totals) if totals else None

    @property
    def destination_count(self) -> int:
        return len(self.deals)

    @property
    def priced_destination_count(self) -> int:
        return len(self.ranked_deals)

    @property
    def failed_search_count(self) -> int:
        """How many of the per-city lookups failed with an error."""
        return sum(
            1
            for deal in self.deals
            for summary in (deal.trip_a, deal.trip_b)
            if summary.error is not None
        )

    @property
    def has_errors(self) -> bool:
        return self.failed_search_count > 0
