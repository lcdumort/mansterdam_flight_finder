from __future__ import annotations

import threading
from datetime import datetime

import pytest

from flight_report.holidays import HolidayDestination
from flight_report.models import AirportInfo, CabinClass, FlightOption, SearchQuery
from flight_report.search import FlightSearchError
from flight_report.service import compare_routes, search_holiday_deals, summarize_route
from tests.helpers import AMS, HOLIDAY_ROUND_TRIP_RETURN, JFK, MAN, make_option, make_params

NOW = datetime(2027, 1, 5, 14, 30, 15, 123456)


class FakeSearcher:
    """Returns canned answers per origin IATA code."""

    def __init__(self, answers: dict[str, list[FlightOption] | Exception]) -> None:
        self.answers = answers
        self.queries: list[SearchQuery] = []

    def search(self, query: SearchQuery) -> list[FlightOption]:
        self.queries.append(query)
        answer = self.answers[query.origin]
        if isinstance(answer, Exception):
            raise answer
        return answer


class TestSummarizeRoute:
    def test_keeps_cheapest_options_sorted_and_limited(self) -> None:
        searcher = FakeSearcher(
            {"AMS": [make_option(500.0), make_option(None), make_option(200.0), make_option(350.0)]}
        )
        params = make_params(limit=2)

        summary = summarize_route(searcher, AMS, JFK, params)  # type: ignore[arg-type]

        assert summary.origin == AMS
        assert summary.destination == JFK
        assert summary.currency == "EUR"
        assert [option.price for option in summary.options] == [200.0, 350.0]
        assert summary.unpriced_count == 1
        assert summary.error is None
        assert summary.has_results is True

    def test_search_errors_are_captured(self) -> None:
        searcher = FakeSearcher({"MAN": FlightSearchError("rate limited")})
        summary = summarize_route(searcher, MAN, JFK, make_params())  # type: ignore[arg-type]
        assert summary.options == ()
        assert summary.error == "rate limited"

    def test_unexpected_errors_are_captured(self) -> None:
        searcher = FakeSearcher({"MAN": RuntimeError("kaboom")})
        summary = summarize_route(searcher, MAN, JFK, make_params())  # type: ignore[arg-type]
        assert summary.options == ()
        assert summary.error == "Unexpected error: kaboom"

    def test_empty_answer(self) -> None:
        searcher = FakeSearcher({"MAN": []})
        summary = summarize_route(searcher, MAN, JFK, make_params())  # type: ignore[arg-type]
        assert summary.options == ()
        assert summary.error is None
        assert summary.unpriced_count == 0


class TestCompareRoutes:
    def test_builds_report_for_both_origins(self) -> None:
        searcher = FakeSearcher(
            {
                "AMS": [make_option(414.0), make_option(436.0)],
                "MAN": [make_option(512.0)],
            }
        )
        params = make_params(limit=5)

        report = compare_routes(
            AMS, MAN, JFK, params, searcher=searcher, now=NOW  # type: ignore[arg-type]
        )

        assert report.route_a.origin == AMS
        assert report.route_b.origin == MAN
        assert report.destination == JFK
        assert report.params is params
        assert report.generated_at == datetime(2027, 1, 5, 14, 30, 15)
        assert report.is_comparable is True
        assert report.cheaper is report.route_a
        assert report.price_difference == 98.0

    def test_queries_use_same_trip_params_for_both_origins(self) -> None:
        searcher = FakeSearcher({"AMS": [], "MAN": []})
        params = make_params(limit=3)

        compare_routes(AMS, MAN, JFK, params, searcher=searcher)  # type: ignore[arg-type]

        assert len(searcher.queries) == 2
        assert {query.origin for query in searcher.queries} == {"AMS", "MAN"}
        for query in searcher.queries:
            assert query.destination == "JFK"
            assert query.params is params

    def test_one_failing_origin_does_not_hide_the_other(self) -> None:
        searcher = FakeSearcher(
            {
                "AMS": [make_option(414.0)],
                "MAN": FlightSearchError("connection reset"),
            }
        )

        report = compare_routes(AMS, MAN, JFK, make_params(), searcher=searcher)  # type: ignore[arg-type]

        assert report.route_a.has_results is True
        assert report.route_b.has_results is False
        assert report.route_b.error == "connection reset"
        assert report.is_comparable is False
        assert report.cheaper is None
        assert report.price_difference is None

    def test_limit_is_applied_per_origin(self) -> None:
        many = [make_option(float(price)) for price in range(100, 120)]
        searcher = FakeSearcher({"AMS": list(many), "MAN": list(many)})
        params = make_params(limit=3)

        report = compare_routes(AMS, MAN, JFK, params, searcher=searcher)  # type: ignore[arg-type]

        assert [option.price for option in report.route_a.options] == [100.0, 101.0, 102.0]
        assert [option.price for option in report.route_b.options] == [100.0, 101.0, 102.0]
        assert report.is_tie is True

    def test_generated_at_defaults_to_now(self) -> None:
        searcher = FakeSearcher({"AMS": [], "MAN": []})
        report = compare_routes(AMS, MAN, JFK, make_params(), searcher=searcher)  # type: ignore[arg-type]
        assert report.generated_at.microsecond == 0
        assert isinstance(report.generated_at, datetime)

    def test_same_starting_cities_are_rejected(self) -> None:
        searcher = FakeSearcher({})
        with pytest.raises(ValueError, match="starting cities must be different"):
            compare_routes(AMS, AMS, JFK, make_params(), searcher=searcher)  # type: ignore[arg-type]
        assert searcher.queries == []

    @pytest.mark.parametrize(
        ("origin_a", "origin_b", "destination"),
        [(AMS, MAN, AMS), (AMS, MAN, MAN)],
    )
    def test_destination_must_differ_from_origins(self, origin_a, origin_b, destination) -> None:
        searcher = FakeSearcher({})
        with pytest.raises(ValueError, match="destination must be different"):
            compare_routes(origin_a, origin_b, destination, make_params(), searcher=searcher)  # type: ignore[arg-type]
        assert searcher.queries == []

    def test_destination_airports_are_forwarded_to_every_query(self) -> None:
        searcher = FakeSearcher({"AMS": [make_option(98.0)], "MAN": [make_option(131.0)]})
        london = AirportInfo("LON", "London")

        report = compare_routes(
            AMS,
            MAN,
            london,
            make_params(),
            destination_airports=("LHR", "LGW", "STN"),
            searcher=searcher,  # type: ignore[arg-type]
        )

        assert report.destination == london
        assert report.route_a.cheapest_price == 98.0
        assert report.trip_total == 229.0
        for query in searcher.queries:
            assert query.destination == "LON"
            assert query.destination_airports == ("LHR", "LGW", "STN")

    def test_origin_inside_destination_airports_is_rejected(self) -> None:
        searcher = FakeSearcher({})
        london = AirportInfo("LON", "London")
        with pytest.raises(ValueError, match="destination must be different"):
            compare_routes(
                AirportInfo("LHR", "London Heathrow"),
                MAN,
                london,
                make_params(),
                destination_airports=("LHR", "LGW"),
                searcher=searcher,  # type: ignore[arg-type]
            )
        assert searcher.queries == []


KRAKOW = HolidayDestination("KRK", "Krakow", "Poland", ("KRK",), 1)
BARCELONA = HolidayDestination("BCN", "Barcelona", "Spain", ("BCN",), 1)
PRAGUE = HolidayDestination("PRG", "Prague", "Czechia", ("PRG",), 1)
LONDON = HolidayDestination("LON", "London", "United Kingdom", ("LHR", "LGW"), 1)
AMSTERDAM = HolidayDestination("AMS", "Amsterdam", "Netherlands", ("AMS",), 1)
MANCHESTER = HolidayDestination("MAN", "Manchester", "United Kingdom", ("MAN",), 3)


class RouteFakeSearcher:
    """Fake searcher keyed by (origin, destination) with optional failures."""

    def __init__(
        self,
        fares: dict[tuple[str, str], float | list[float | None] | None],
        failures: dict[tuple[str, str], Exception] | None = None,
    ) -> None:
        self.fares = fares
        self.failures = failures or {}
        self.queries: list[SearchQuery] = []
        self._lock = threading.Lock()

    def search(self, query: SearchQuery) -> list[FlightOption]:
        with self._lock:
            self.queries.append(query)
        key = (query.origin, query.destination)
        if key in self.failures:
            raise self.failures[key]
        value = self.fares.get(key)
        if value is None:
            return []
        prices = value if isinstance(value, list) else [value]
        return_time = HOLIDAY_ROUND_TRIP_RETURN if query.params.return_date is not None else None
        return [
            make_option(
                price,
                origin=query.origin,
                destination=query.destination,
                currency=query.params.currency,
                return_time=return_time,
            )
            for price in prices
        ]


def _holiday_fares() -> dict[tuple[str, str], float]:
    # Krakow: 200 + 300 = 500; Barcelona: 100 + 250 = 350; Prague: 120 + 150 = 270.
    return {
        ("AMS", "KRK"): 200.0,
        ("MAN", "KRK"): 300.0,
        ("AMS", "BCN"): 100.0,
        ("MAN", "BCN"): 250.0,
        ("AMS", "PRG"): 120.0,
        ("MAN", "PRG"): 150.0,
    }


class TestSearchHolidayDeals:
    def test_ranks_destinations_by_combined_total(self) -> None:
        searcher = RouteFakeSearcher(_holiday_fares())
        params = make_params(limit=5)

        result = search_holiday_deals(
            AMS, MAN, params, [KRAKOW, BARCELONA, PRAGUE], searcher=searcher, now=NOW  # type: ignore[arg-type]
        )

        assert [deal.destination.code for deal in result.ranked_deals] == ["PRG", "BCN", "KRK"]
        assert result.totals == (270.0, 350.0, 500.0)
        assert result.cheapest is not None
        assert result.cheapest.destination == PRAGUE
        assert result.cheapest.total_price == 270.0
        assert result.unavailable_deals == ()
        assert result.destination_count == 3
        assert result.priced_destination_count == 3
        assert result.median_total == 350.0
        assert result.average_total == pytest.approx((270 + 350 + 500) / 3)
        assert result.highest_total == 500.0
        assert result.failed_search_count == 0
        assert result.has_errors is False
        assert result.generated_at == datetime(2027, 1, 5, 14, 30, 15)

    def test_each_destination_is_priced_from_both_cities_with_one_outbound_option(self) -> None:
        searcher = RouteFakeSearcher(_holiday_fares())
        params = make_params(limit=5)

        search_holiday_deals(AMS, MAN, params, [KRAKOW, LONDON], searcher=searcher)  # type: ignore[arg-type]

        assert len(searcher.queries) == 4
        by_destination: dict[str, list[SearchQuery]] = {}
        for query in searcher.queries:
            by_destination.setdefault(query.destination, []).append(query)
        assert set(by_destination) == {"KRK", "LON"}
        for destination_queries in by_destination.values():
            assert {query.origin for query in destination_queries} == {"AMS", "MAN"}
            for query in destination_queries:
                assert query.params.limit == 1
                assert query.params.is_round_trip is True
                assert query.params is not params

        london_query = by_destination["LON"][0]
        assert london_query.destination_airports == ("LHR", "LGW")
        krk_query = by_destination["KRK"][0]
        assert krk_query.destination_airports == ("KRK",)

    def test_destination_metadata_uses_city_name_and_display_code(self) -> None:
        searcher = RouteFakeSearcher({("AMS", "LON"): 98.0, ("MAN", "LON"): 131.0})

        result = search_holiday_deals(AMS, MAN, make_params(), [LONDON], searcher=searcher)  # type: ignore[arg-type]

        deal = result.ranked_deals[0]
        assert deal.trip_a.destination == AirportInfo("LON", "London")
        assert deal.trip_b.destination == AirportInfo("LON", "London")
        assert deal.total_price == 229.0

    def test_only_the_cheapest_option_per_city_is_kept(self) -> None:
        fares = dict(_holiday_fares())
        fares[("AMS", "KRK")] = [300.0, 180.0, 220.0, None]
        searcher = RouteFakeSearcher(fares)

        result = search_holiday_deals(AMS, MAN, make_params(), [KRAKOW], searcher=searcher)  # type: ignore[arg-type]

        deal = result.ranked_deals[0]
        assert deal.cheapest_a == 180.0
        assert deal.cheapest_b == 300.0
        assert deal.total_price == 480.0
        assert deal.trip_a.option_count == 1
        assert deal.trip_a.unpriced_count == 1

    def test_destinations_served_by_a_starting_city_are_skipped(self) -> None:
        fares = dict(_holiday_fares())
        fares.update({("AMS", "AMS"): 50.0, ("MAN", "AMS"): 80.0, ("AMS", "MAN"): 90.0, ("MAN", "MAN"): 40.0})
        searcher = RouteFakeSearcher(fares)

        result = search_holiday_deals(
            AMS, MAN, make_params(), [AMSTERDAM, KRAKOW, MANCHESTER], searcher=searcher  # type: ignore[arg-type]
        )

        assert [deal.destination.code for deal in result.deals] == ["KRK"]
        assert {query.destination for query in searcher.queries} == {"KRK"}
        assert len(searcher.queries) == 2

    def test_destination_with_starting_airport_among_several_is_skipped(self) -> None:
        searcher = RouteFakeSearcher({})
        heathrow = AirportInfo("LHR", "London Heathrow Airport")

        result = search_holiday_deals(
            heathrow, MAN, make_params(), [LONDON, KRAKOW], searcher=searcher  # type: ignore[arg-type]
        )

        assert [deal.destination.code for deal in result.deals] == ["KRK"]
        assert all(query.destination == "KRK" for query in searcher.queries)

    def test_failed_lookup_marks_only_that_destination_unavailable(self) -> None:
        searcher = RouteFakeSearcher(
            _holiday_fares(),
            failures={("MAN", "BCN"): FlightSearchError("rate limited")},
        )

        result = search_holiday_deals(
            AMS, MAN, make_params(), [KRAKOW, BARCELONA, PRAGUE], searcher=searcher  # type: ignore[arg-type]
        )

        assert [deal.destination.code for deal in result.ranked_deals] == ["PRG", "KRK"]
        assert [deal.destination.code for deal in result.unavailable_deals] == ["BCN"]
        assert result.unavailable_deals[0].problem == "MAN: Search failed: rate limited"
        assert result.failed_search_count == 1
        assert result.has_errors is True
        assert result.priced_destination_count == 2
        assert result.destination_count == 3

    def test_unexpected_error_is_captured_on_the_deal(self) -> None:
        searcher = RouteFakeSearcher(_holiday_fares(), failures={("AMS", "KRK"): RuntimeError("kaboom")})

        result = search_holiday_deals(AMS, MAN, make_params(), [KRAKOW], searcher=searcher)  # type: ignore[arg-type]

        assert result.ranked_deals == ()
        assert result.unavailable_deals[0].problem == "AMS: Search failed: Unexpected error: kaboom"

    def test_missing_and_unpriced_results_are_explained(self) -> None:
        searcher = RouteFakeSearcher(
            {("AMS", "KRK"): None, ("MAN", "KRK"): [None], ("AMS", "BCN"): 100.0, ("MAN", "BCN"): 200.0}
        )

        result = search_holiday_deals(AMS, MAN, make_params(), [KRAKOW, BARCELONA], searcher=searcher)  # type: ignore[arg-type]

        assert [deal.destination.code for deal in result.ranked_deals] == ["BCN"]
        problem = result.unavailable_deals[0].problem
        assert problem is not None
        assert "AMS: No flights found for these dates and filters" in problem
        assert "MAN: Google Flights returned flights but no prices for this search" in problem

    def test_progress_callback_reports_every_lookup(self) -> None:
        searcher = RouteFakeSearcher(_holiday_fares())
        calls: list[tuple[int, int, list[str], list[float]]] = []

        def progress(done: int, total: int, partial) -> None:
            calls.append(
                (
                    done,
                    total,
                    [deal.destination.code for deal in partial.ranked_deals],
                    list(partial.totals),
                )
            )

        result = search_holiday_deals(
            AMS, MAN, make_params(), [KRAKOW, BARCELONA, PRAGUE], searcher=searcher, progress=progress  # type: ignore[arg-type]
        )

        assert [call[0] for call in calls] == [1, 2, 3, 4, 5, 6]
        assert {call[1] for call in calls} == {6}
        # A destination only appears in a partial result once both cities are priced,
        # and partial rankings are already sorted by combined total.
        for _, _, codes, totals in calls:
            assert set(codes).issubset({"PRG", "BCN", "KRK"})
            assert totals == sorted(totals)
        assert len(calls[0][2]) <= 1
        last_codes, last_totals = calls[-1][2], calls[-1][3]
        assert last_codes == ["PRG", "BCN", "KRK"]
        assert last_totals == [270.0, 350.0, 500.0]
        assert [deal.destination.code for deal in result.ranked_deals] == ["PRG", "BCN", "KRK"]

    def test_progress_is_not_called_when_nothing_is_left_to_search(self) -> None:
        searcher = RouteFakeSearcher({})
        calls: list[tuple[int, int]] = []

        result = search_holiday_deals(
            AMS,
            MAN,
            make_params(),
            [AMSTERDAM, MANCHESTER],
            searcher=searcher,  # type: ignore[arg-type]
            progress=lambda done, total, partial: calls.append((done, total)),
        )

        assert result.deals == ()
        assert result.cheapest is None
        assert result.ranked_deals == ()
        assert searcher.queries == []
        assert calls == []

    def test_one_way_params_are_rejected(self) -> None:
        searcher = RouteFakeSearcher({})
        with pytest.raises(ValueError, match="return date"):
            search_holiday_deals(
                AMS, MAN, make_params(return_date=None), [KRAKOW], searcher=searcher  # type: ignore[arg-type]
            )
        assert searcher.queries == []

    def test_same_starting_cities_are_rejected(self) -> None:
        searcher = RouteFakeSearcher({})
        with pytest.raises(ValueError, match="starting cities must be different"):
            search_holiday_deals(AMS, AMS, make_params(), [KRAKOW], searcher=searcher)  # type: ignore[arg-type]
        assert searcher.queries == []

    def test_generated_at_defaults_to_now(self) -> None:
        searcher = RouteFakeSearcher(_holiday_fares())
        result = search_holiday_deals(AMS, MAN, make_params(), [KRAKOW], searcher=searcher)  # type: ignore[arg-type]
        assert isinstance(result.generated_at, datetime)
        assert result.generated_at.microsecond == 0

    def test_premium_multi_passenger_scans_one_extra_outbound(self) -> None:
        searcher = RouteFakeSearcher(_holiday_fares())

        search_holiday_deals(
            AMS, MAN, make_params(adults=2, cabin=CabinClass.BUSINESS), [KRAKOW], searcher=searcher  # type: ignore[arg-type]
        )

        assert {query.params.limit for query in searcher.queries} == {2}

        searcher = RouteFakeSearcher(_holiday_fares())
        search_holiday_deals(
            AMS, MAN, make_params(adults=2, cabin=CabinClass.ECONOMY), [KRAKOW], searcher=searcher  # type: ignore[arg-type]
        )
        assert {query.params.limit for query in searcher.queries} == {1}


class TestSummarizeRouteLimitOverride:
    def test_limit_override_keeps_only_the_requested_number(self) -> None:
        searcher = FakeSearcher({"AMS": [make_option(300.0), make_option(100.0), make_option(200.0)]})
        summary = summarize_route(searcher, AMS, JFK, make_params(limit=5), limit=1)  # type: ignore[arg-type]
        assert [option.price for option in summary.options] == [100.0]

    def test_destination_airports_are_forwarded(self) -> None:
        searcher = FakeSearcher({"AMS": [make_option(100.0)]})
        london = AirportInfo("LON", "London")
        summarize_route(searcher, AMS, london, make_params(), destination_airports=("LHR", "LGW"))  # type: ignore[arg-type]
        assert searcher.queries[0].destination == "LON"
        assert searcher.queries[0].destination_airports == ("LHR", "LGW")
