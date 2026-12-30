"""Orchestration: run the lookups and assemble the reports.

Two report types are built here:

* :func:`compare_routes` — one destination, fixed dates, priced from two
  starting cities (the original city comparison).
* :func:`search_holiday_deals` — many European destinations for fixed go and
  return dates, each priced from both starting cities so the combined trip
  total (fare A + fare B) can be ranked.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from datetime import datetime
from typing import Protocol

from .holidays import HolidayDestination
from .models import (
    AirportInfo,
    CabinClass,
    ComparisonReport,
    FlightOption,
    HolidayDeal,
    HolidaySearchResult,
    RouteSummary,
    SearchQuery,
    TripParams,
)
from .search import FlightSearchError, GoogleFlightsSearcher

#: Per-city lookups run in parallel. The HTTP client inside the `flights`
#: package enforces its own global request-rate ceiling (about 10 requests
#: per second), so this only controls how many lookups can be in flight.
DEFAULT_HOLIDAY_WORKERS = 12

#: Called while a holiday scan is running: (completed lookups, total lookups,
#: partial result built from the destinations that already have both fares).
HolidayProgress = Callable[[int, int, HolidaySearchResult], None]


class FlightSearcher(Protocol):
    """Anything that can find flight options for a query."""

    def search(self, query: SearchQuery) -> list[FlightOption]: ...


def summarize_route(
    searcher: FlightSearcher,
    origin: AirportInfo,
    destination: AirportInfo,
    params: TripParams,
    *,
    destination_airports: tuple[str, ...] | None = None,
    limit: int | None = None,
) -> RouteSummary:
    """Search one origin → destination pair and keep the cheapest fares.

    ``destination_airports`` lists the airports searched as one destination
    (for cities with several airports); ``limit`` overrides
    ``params.limit`` for how many options to keep.

    Failures are captured on the summary instead of being raised so that one
    broken route never hides the results of the other origin.
    """
    query = SearchQuery(
        origin=origin.code,
        destination=destination.code,
        params=params,
        destination_airports=destination_airports,
    )
    try:
        options = list(searcher.search(query))
        error = None
    except FlightSearchError as exc:
        options, error = [], str(exc)
    except Exception as exc:  # noqa: BLE001 - one failing origin must not break the report
        options, error = [], f"Unexpected error: {exc}"

    priced = [option for option in options if option.price is not None]
    priced.sort(key=lambda option: option.price if option.price is not None else float("inf"))
    unpriced_count = len(options) - len(priced)
    keep = params.limit if limit is None else limit

    return RouteSummary(
        origin=origin,
        destination=destination,
        currency=params.currency,
        options=tuple(priced[: max(keep, 0)]),
        unpriced_count=unpriced_count,
        error=error,
    )


def compare_routes(
    origin_a: AirportInfo,
    origin_b: AirportInfo,
    destination: AirportInfo,
    params: TripParams,
    *,
    destination_airports: tuple[str, ...] | None = None,
    searcher: FlightSearcher | None = None,
    now: datetime | None = None,
) -> ComparisonReport:
    """Fetch fares from both starting cities in parallel and build the report.

    The two lookups are independent, so they run concurrently. When no
    ``searcher`` is provided, :class:`GoogleFlightsSearcher` creates a fresh,
    thread-safe client per lookup.
    """
    if origin_a.code == origin_b.code:
        raise ValueError("The two starting cities must be different")
    destination_codes = tuple(destination_airports) if destination_airports else (destination.code,)
    if destination.code in (origin_a.code, origin_b.code) or set(destination_codes) & {origin_a.code, origin_b.code}:
        raise ValueError("The destination must be different from both starting cities")

    active_searcher: FlightSearcher = searcher if searcher is not None else GoogleFlightsSearcher()
    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="flight-search") as pool:
        future_a = pool.submit(
            summarize_route,
            active_searcher,
            origin_a,
            destination,
            params,
            destination_airports=destination_airports,
        )
        future_b = pool.submit(
            summarize_route,
            active_searcher,
            origin_b,
            destination,
            params,
            destination_airports=destination_airports,
        )
        route_a = future_a.result()
        route_b = future_b.result()

    generated_at = (now or datetime.now()).replace(microsecond=0)
    return ComparisonReport(
        route_a=route_a,
        route_b=route_b,
        params=params,
        generated_at=generated_at,
    )


def _scan_params(params: TripParams) -> TripParams:
    """Parameters for the single cheapest-fare lookup per city and destination.

    One outbound option is expanded into returns (2 page fetches). In the
    rare case of a premium-cabin multi-passenger booking, Google may not
    attach prices to the first outbound, so one extra outbound is expanded.
    """
    premium_multi = params.adults > 1 and params.cabin in (CabinClass.BUSINESS, CabinClass.FIRST)
    return replace(params, limit=2 if premium_multi else 1)


def search_holiday_deals(
    origin_a: AirportInfo,
    origin_b: AirportInfo,
    params: TripParams,
    destinations: Sequence[HolidayDestination],
    *,
    searcher: FlightSearcher | None = None,
    max_workers: int = DEFAULT_HOLIDAY_WORKERS,
    now: datetime | None = None,
    progress: HolidayProgress | None = None,
) -> HolidaySearchResult:
    """Price every destination from both starting cities and rank them.

    Each destination costs two round-trip lookups (one per starting city).
    The lookups run concurrently; ``progress`` is called after every
    completed lookup with a partial :class:`HolidaySearchResult` containing
    the destinations that already have both prices, so the UI can show the
    cheapest deals found so far.

    Destinations served by one of the starting airports themselves (e.g.
    Amsterdam when flying from Amsterdam) are skipped. Holiday trips are
    always round trips, so ``params.return_date`` is required.
    """
    if origin_a.code == origin_b.code:
        raise ValueError("The two starting cities must be different")
    if not params.is_round_trip:
        raise ValueError("Holiday searches need both a departure and a return date")

    excluded_airports = {origin_a.code, origin_b.code}
    candidates = [
        destination
        for destination in destinations
        if not excluded_airports.intersection(destination.airports)
    ]

    active_searcher: FlightSearcher = searcher if searcher is not None else GoogleFlightsSearcher()
    scan_params = _scan_params(params)
    generated_at = (now or datetime.now()).replace(microsecond=0)

    # slots[destination_code][origin_code] -> RouteSummary
    slots: dict[str, dict[str, RouteSummary]] = {destination.code: {} for destination in candidates}

    def completed_deals() -> list[HolidayDeal]:
        deals: list[HolidayDeal] = []
        for destination in candidates:
            done = slots[destination.code]
            if origin_a.code in done and origin_b.code in done:
                deals.append(
                    HolidayDeal(
                        destination=destination,
                        trip_a=done[origin_a.code],
                        trip_b=done[origin_b.code],
                    )
                )
        return deals

    def price(origin: AirportInfo, destination: HolidayDestination) -> RouteSummary:
        destination_info = AirportInfo(code=destination.code, name=destination.name)
        return summarize_route(
            active_searcher,
            origin,
            destination_info,
            scan_params,
            destination_airports=destination.airports,
            limit=1,
        )

    total = len(candidates) * 2
    if total:
        workers = max(1, min(max_workers, total))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="holiday-search") as pool:
            futures = {
                pool.submit(price, origin, destination): (origin.code, destination.code)
                for destination in candidates
                for origin in (origin_a, origin_b)
            }
            for completed, future in enumerate(as_completed(futures), start=1):
                origin_code, destination_code = futures[future]
                slots[destination_code][origin_code] = future.result()
                if progress is not None:
                    partial = HolidaySearchResult(
                        origin_a=origin_a,
                        origin_b=origin_b,
                        params=scan_params,
                        deals=tuple(completed_deals()),
                        generated_at=generated_at,
                    )
                    progress(completed, total, partial)

    return HolidaySearchResult(
        origin_a=origin_a,
        origin_b=origin_b,
        params=params,
        deals=tuple(completed_deals()),
        generated_at=generated_at,
    )
