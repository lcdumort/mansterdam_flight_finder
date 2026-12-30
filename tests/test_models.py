from __future__ import annotations

from datetime import date, datetime
from statistics import median

import pytest

from flight_report.models import (
    AirportInfo,
    ComparisonReport,
    RouteSummary,
    SearchQuery,
)
from tests.helpers import (
    AMS,
    DEPART,
    JFK,
    MAN,
    RETURN,
    make_deal,
    make_holiday_result,
    make_option,
    make_params,
    make_summary,
)


class TestTripParams:
    def test_valid_round_trip(self) -> None:
        params = make_params()
        assert params.is_round_trip is True
        assert params.depart_date == DEPART
        assert params.return_date == RETURN

    def test_one_way_without_return_date(self) -> None:
        params = make_params(return_date=None)
        assert params.is_round_trip is False

    def test_same_day_return_is_allowed(self) -> None:
        params = make_params(return_date=DEPART)
        assert params.is_round_trip is True

    def test_return_before_departure_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="Return date"):
            make_params(return_date=date(2027, 3, 9))

    @pytest.mark.parametrize("adults", [0, 10, -1])
    def test_adults_must_be_between_one_and_nine(self, adults: int) -> None:
        with pytest.raises(ValueError, match="adults"):
            make_params(adults=adults)

    @pytest.mark.parametrize("limit", [0, 11])
    def test_limit_must_be_between_one_and_ten(self, limit: int) -> None:
        with pytest.raises(ValueError, match="options"):
            make_params(limit=limit)

    @pytest.mark.parametrize("currency", ["", "EU", "EURO", "12A"])
    def test_currency_must_be_three_letters(self, currency: str) -> None:
        with pytest.raises(ValueError, match="currency"):
            make_params(currency=currency)


class TestFlightOption:
    def test_one_way_derived_fields(self) -> None:
        option = make_option(414.0, outbound_legs=2, outbound_minutes=600)
        assert option.is_round_trip is False
        assert option.outbound_stops == 1
        assert option.return_stops == 0
        assert option.total_duration_minutes == 600
        assert option.outbound_airports == ("AMS", "LIS", "JFK")
        assert option.return_airports == ()
        assert option.airlines == ("KLM",)

    def test_round_trip_derived_fields(self) -> None:
        option = make_option(
            512.0,
            outbound_legs=1,
            outbound_minutes=420,
            outbound_airline="KLM",
            return_time=datetime(2027, 3, 17, 11, 0),
            return_legs=2,
            return_minutes=500,
            return_airline="Delta Air Lines",
        )
        assert option.is_round_trip is True
        assert option.outbound_stops == 0
        assert option.return_stops == 1
        assert option.total_duration_minutes == 920
        assert option.return_airports == ("JFK", "LIS", "AMS")
        assert option.outbound_airlines == ("KLM",)
        assert option.return_airlines == ("Delta Air Lines",)

    def test_airlines_are_deduplicated_across_directions(self) -> None:
        option = make_option(
            512.0,
            outbound_airline="KLM",
            return_time=datetime(2027, 3, 17, 11, 0),
            return_airline="KLM",
        )
        assert option.airlines == ("KLM",)


class TestRouteSummary:
    def test_statistics_over_cheapest_options(self) -> None:
        options = [make_option(price) for price in (512.0, 414.0, 436.0, 700.0)]
        summary = make_summary(options=options)

        assert summary.has_results is True
        assert summary.cheapest is not None
        assert summary.cheapest.price == 414.0
        assert summary.cheapest_price == 414.0
        assert summary.option_count == 4
        assert summary.prices == (414.0, 436.0, 512.0, 700.0)
        assert summary.lowest_price == 414.0
        assert summary.highest_price == 700.0
        assert summary.average_price == pytest.approx((414 + 436 + 512 + 700) / 4)
        assert summary.median_price == pytest.approx((436 + 512) / 2)
        assert summary.median_price == pytest.approx(median([414, 436, 512, 700]))

    def test_empty_summary(self) -> None:
        summary = make_summary()
        assert summary.has_results is False
        assert summary.cheapest is None
        assert summary.cheapest_price is None
        assert summary.cheapest_nonstop is None
        assert summary.average_price is None
        assert summary.median_price is None
        assert summary.lowest_price is None
        assert summary.highest_price is None
        assert summary.option_count == 0
        assert summary.prices == ()

    def test_unpriced_options_are_ignored(self) -> None:
        summary = RouteSummary(
            origin=AMS,
            destination=JFK,
            currency="EUR",
            options=(make_option(None), make_option(300.0)),
            unpriced_count=1,
        )
        assert summary.option_count == 1
        assert summary.cheapest_price == 300.0
        assert summary.prices == (300.0,)

    def test_cheapest_nonstop_requires_no_stops_in_either_direction(self) -> None:
        nonstop_one_way = make_option(600.0, outbound_legs=1)
        connection = make_option(
            450.0,
            outbound_legs=1,
            return_time=datetime(2027, 3, 17, 11, 0),
            return_legs=2,
        )
        nonstop_round_trip = make_option(
            550.0,
            outbound_legs=1,
            return_time=datetime(2027, 3, 17, 11, 0),
            return_legs=1,
        )
        summary = make_summary(options=[nonstop_one_way, connection, nonstop_round_trip])

        assert summary.cheapest is not None and summary.cheapest.price == 450.0
        assert summary.cheapest_nonstop is nonstop_round_trip

    def test_cheapest_nonstop_is_none_without_nonstop_flights(self) -> None:
        summary = make_summary(options=[make_option(450.0, outbound_legs=2)])
        assert summary.cheapest is not None
        assert summary.cheapest_nonstop is None


class TestComparisonReport:
    @staticmethod
    def _report(price_a: float | None, price_b: float | None) -> ComparisonReport:
        route_a = make_summary(origin=AMS, options=[make_option(price_a)] if price_a is not None else [])
        route_b = make_summary(origin=MAN, options=[make_option(price_b)] if price_b is not None else [])
        return ComparisonReport(
            route_a=route_a,
            route_b=route_b,
            params=make_params(),
            generated_at=datetime(2027, 1, 1, 12, 0),
        )

    def test_cheaper_origin_and_difference(self) -> None:
        report = self._report(414.0, 512.0)
        assert report.is_comparable is True
        assert report.cheaper is report.route_a
        assert report.pricier is report.route_b
        assert report.is_tie is False
        assert report.price_difference == 98.0
        assert report.price_difference_pct == pytest.approx(98.0 / 512.0 * 100.0)

    def test_cheaper_second_origin(self) -> None:
        report = self._report(512.0, 414.0)
        assert report.cheaper is report.route_b
        assert report.pricier is report.route_a
        assert report.price_difference == 98.0

    def test_tie(self) -> None:
        report = self._report(414.0, 414.0)
        assert report.is_comparable is True
        assert report.cheaper is None
        assert report.pricier is None
        assert report.is_tie is True
        assert report.price_difference == 0.0
        assert report.price_difference_pct is None

    def test_sub_cent_difference_counts_as_tie(self) -> None:
        report = self._report(414.0, 414.004)
        assert report.is_tie is True

    def test_not_comparable_when_one_origin_has_no_flights(self) -> None:
        report = self._report(414.0, None)
        assert report.is_comparable is False
        assert report.cheaper is None
        assert report.pricier is None
        assert report.is_tie is False
        assert report.price_difference is None
        assert report.price_difference_pct is None

    def test_not_comparable_when_both_origins_have_no_flights(self) -> None:
        report = self._report(None, None)
        assert report.is_comparable is False
        assert report.cheaper is None
        assert report.is_tie is False

    def test_destination_and_routes(self) -> None:
        report = self._report(414.0, 512.0)
        assert report.destination == JFK
        assert report.routes == (report.route_a, report.route_b)
        assert report.route_a.origin == AMS
        assert report.route_b.origin == MAN

    def test_airport_labels(self) -> None:
        info = AirportInfo("AMS", "Amsterdam Airport Schiphol")
        assert info.label == "AMS · Amsterdam Airport Schiphol"
        assert info.long_name == "Amsterdam Airport Schiphol (AMS)"

    def test_trip_total_is_sum_of_both_cheapest_fares(self) -> None:
        report = self._report(414.0, 512.0)
        assert report.trip_total == 926.0

    def test_trip_total_is_none_when_not_comparable(self) -> None:
        assert self._report(414.0, None).trip_total is None
        assert self._report(None, None).trip_total is None


class TestSearchQuery:
    def test_destination_codes_default_to_the_destination(self) -> None:
        query = SearchQuery("AMS", "JFK", make_params())
        assert query.destination_codes == ("JFK",)

    def test_destination_codes_use_the_airport_list_when_given(self) -> None:
        query = SearchQuery("AMS", "LON", make_params(), destination_airports=("LHR", "LGW", "STN"))
        assert query.destination_codes == ("LHR", "LGW", "STN")

    def test_empty_airport_list_falls_back_to_the_destination(self) -> None:
        query = SearchQuery("AMS", "JFK", make_params(), destination_airports=())
        assert query.destination_codes == ("JFK",)


class TestRouteSummaryProblem:
    def test_ok(self) -> None:
        assert make_summary(AMS, options=[make_option(300.0)]).problem_text is None

    def test_error(self) -> None:
        assert make_summary(AMS, error="timeout").problem_text == "Search failed: timeout"

    def test_unpriced_only(self) -> None:
        summary = make_summary(AMS, unpriced_count=2)
        assert summary.problem_text == "Google Flights returned flights but no prices for this search"

    def test_empty(self) -> None:
        assert make_summary(AMS).problem_text == "No flights found for these dates and filters"


class TestHolidayDeal:
    def test_total_is_the_sum_of_both_fares(self) -> None:
        deal = make_deal("KRK", "Krakow", "Poland", price_a=200.0, price_b=300.0)
        assert deal.cheapest_a == 200.0
        assert deal.cheapest_b == 300.0
        assert deal.total_price == 500.0
        assert deal.has_total is True
        assert deal.problem is None

    def test_missing_fare_from_one_city_means_no_total(self) -> None:
        deal = make_deal("KRK", "Krakow", "Poland", price_a=200.0, price_b=None)
        assert deal.cheapest_b is None
        assert deal.total_price is None
        assert deal.has_total is False
        assert deal.problem == "MAN: No flights found for these dates and filters"

    def test_failed_search_is_described_with_the_city_code(self) -> None:
        deal = make_deal("KRK", "Krakow", "Poland", price_a=None, price_b=300.0, error_a="timeout")
        assert deal.total_price is None
        assert deal.problem == "AMS: Search failed: timeout"

    def test_both_cities_missing_are_listed(self) -> None:
        deal = make_deal("KRK", "Krakow", "Poland", price_a=None, price_b=None, error_a="boom", error_b=None)
        assert deal.problem == (
            "AMS: Search failed: boom; MAN: No flights found for these dates and filters"
        )

    def test_unpriced_flight_is_described(self) -> None:
        deal = make_deal("KRK", "Krakow", "Poland", price_a=None, price_b=300.0, unpriced_a=2)
        assert deal.problem == "AMS: Google Flights returned flights but no prices for this search"

    def test_krakow_example_total(self) -> None:
        # 200 from Amsterdam + 300 from Manchester = 500 for the trip.
        deal = make_deal("KRK", "Krakow", "Poland", price_a=200.0, price_b=300.0)
        assert deal.total_price == 500.0


class TestHolidaySearchResult:
    @staticmethod
    def _result():
        return make_holiday_result(
            [
                make_deal("KRK", "Krakow", "Poland", 200.0, 300.0),
                make_deal("BCN", "Barcelona", "Spain", 117.0, 105.0),
                make_deal("PRG", "Prague", "Czechia", 160.0, 140.0),
                make_deal("ROM", "Rome", "Italy", None, 250.0, error_a="timeout"),
            ]
        )

    def test_deals_are_ranked_by_combined_total(self) -> None:
        result = self._result()
        assert [deal.destination.code for deal in result.ranked_deals] == ["BCN", "PRG", "KRK"]
        assert result.totals == (222.0, 300.0, 500.0)

    def test_cheapest(self) -> None:
        cheapest = self._result().cheapest
        assert cheapest is not None
        assert cheapest.destination.code == "BCN"
        assert cheapest.total_price == 222.0

    def test_unavailable_deals(self) -> None:
        unavailable = self._result().unavailable_deals
        assert [deal.destination.code for deal in unavailable] == ["ROM"]
        assert unavailable[0].problem == "AMS: Search failed: timeout"

    def test_statistics(self) -> None:
        result = self._result()
        assert result.median_total == 300.0
        assert result.average_total == pytest.approx((222.0 + 300.0 + 500.0) / 3)
        assert result.highest_total == 500.0

    def test_counts(self) -> None:
        result = self._result()
        assert result.destination_count == 4
        assert result.priced_destination_count == 3
        assert result.failed_search_count == 1
        assert result.has_errors is True

    def test_ties_are_broken_by_destination_name(self) -> None:
        result = make_holiday_result(
            [
                make_deal("PRG", "Prague", "Czechia", 200.0, 300.0),
                make_deal("KRK", "Krakow", "Poland", 250.0, 250.0),
            ]
        )
        assert [deal.destination.name for deal in result.ranked_deals] == ["Krakow", "Prague"]

    def test_empty_result(self) -> None:
        result = make_holiday_result([])
        assert result.ranked_deals == ()
        assert result.unavailable_deals == ()
        assert result.cheapest is None
        assert result.totals == ()
        assert result.median_total is None
        assert result.average_total is None
        assert result.highest_total is None
        assert result.destination_count == 0
        assert result.priced_destination_count == 0
        assert result.failed_search_count == 0
        assert result.has_errors is False


class TestMeetupTimingOnModels:
    def test_holiday_deal_timing_uses_the_cheapest_flights(self) -> None:
        deal = make_deal(
            "BCN",
            "Barcelona",
            "Spain",
            117.0,
            105.0,
            outbound_a=datetime(2027, 3, 10, 8, 30),
            outbound_b=datetime(2027, 3, 10, 11, 0),
            return_a=datetime(2027, 3, 17, 11, 0),
            return_b=datetime(2027, 3, 17, 12, 15),
        )
        timing = deal.timing
        assert timing is not None
        assert timing.origin_a == "AMS"
        assert timing.origin_b == "MAN"
        assert timing.airport_gap_minutes == 150
        assert timing.airport_earlier == "AMS"
        assert timing.arrival_gap_minutes == 150
        assert timing.arrival_earlier == "AMS"
        assert timing.return_gap_minutes == 75
        assert timing.return_earlier == "AMS"

    def test_holiday_deal_timing_is_none_without_both_fares(self) -> None:
        assert make_deal("KRK", "Krakow", "Poland", 200.0, None).timing is None
        assert make_deal("KRK", "Krakow", "Poland", None, 300.0).timing is None

    def test_comparison_report_timing_uses_the_cheapest_fares(self) -> None:
        option_a = make_option(
            414.0,
            origin="AMS",
            destination="JFK",
            outbound_time=datetime(2027, 3, 10, 8, 0),
            return_time=datetime(2027, 3, 17, 11, 0),
        )
        option_b = make_option(
            512.0,
            origin="MAN",
            destination="JFK",
            outbound_time=datetime(2027, 3, 10, 10, 30),
            return_time=datetime(2027, 3, 17, 13, 0),
        )
        report = ComparisonReport(
            route_a=make_summary(AMS, options=[option_a]),
            route_b=make_summary(MAN, options=[option_b]),
            params=make_params(),
            generated_at=datetime(2027, 1, 1, 12, 0),
        )
        timing = report.timing
        assert timing is not None
        assert timing.airport_gap_minutes == 150
        assert timing.airport_earlier == "AMS"
        assert timing.arrival_gap_minutes == 150
        assert timing.arrival_earlier == "AMS"
        assert timing.return_gap_minutes == 120
        assert timing.return_earlier == "AMS"

    def test_comparison_report_timing_is_none_when_not_comparable(self) -> None:
        report = ComparisonReport(
            route_a=make_summary(AMS, options=[make_option(414.0)]),
            route_b=make_summary(MAN),
            params=make_params(),
            generated_at=datetime(2027, 1, 1, 12, 0),
        )
        assert report.timing is None
