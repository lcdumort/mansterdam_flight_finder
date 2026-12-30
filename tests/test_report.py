from __future__ import annotations

from datetime import datetime

import pytest

from flight_report.models import AirportInfo, ComparisonReport
from flight_report.report import (
    airport_clock,
    arrival_clock,
    describe_gap,
    describe_holiday_params,
    describe_legs,
    describe_stops,
    describe_trip,
    format_date,
    format_duration,
    format_money,
    format_percent,
    holiday_filename,
    holiday_itinerary_lines,
    holiday_rows,
    holiday_verdict_text,
    meetup_timing_summary,
    option_table_rows,
    overview_rows,
    render_holiday_markdown,
    render_markdown,
    report_filename,
    route_problem,
    verdict_text,
)
from flight_report.timing import MeetupTiming
from tests.helpers import (
    AMS,
    DEPART,
    MAN,
    make_deal,
    make_holiday_result,
    make_option,
    make_params,
    make_summary,
    round_trip_option,
)


def _report(route_a, route_b, params=None) -> ComparisonReport:
    return ComparisonReport(
        route_a=route_a,
        route_b=route_b,
        params=params or make_params(),
        generated_at=datetime(2027, 1, 5, 14, 30),
    )


class TestFormatting:
    @pytest.mark.parametrize(
        ("amount", "currency", "expected"),
        [
            (414.0, "EUR", "€414"),
            (414, "EUR", "€414"),
            (1250.5, "USD", "$1,250.50"),
            (89.99, "GBP", "£89.99"),
            (12345, "JPY", "¥12,345"),
            (99.0, "CHF", "CHF 99"),
            (250.0, "MYR", "RM 250"),
            (250.0, "ZAR", "R250"),
            (1000.0, "XYZ", "1,000 XYZ"),
            (None, "EUR", "—"),
            (414.0, "", "€414"),
        ],
    )
    def test_format_money(self, amount, currency, expected) -> None:
        assert format_money(amount, currency) == expected

    @pytest.mark.parametrize(
        ("minutes", "expected"),
        [(0, "0m"), (45, "45m"), (60, "1h"), (125, "2h 05m"), (2185, "36h 25m"), (None, "—")],
    )
    def test_format_duration(self, minutes, expected) -> None:
        assert format_duration(minutes) == expected

    def test_format_date(self) -> None:
        assert format_date(DEPART) == "10 Mar 2027"
        assert format_date(DEPART, weekday=True) == "Wed 10 Mar 2027"

    @pytest.mark.parametrize(
        ("value", "expected"), [(19.14, "19%"), (9.95, "10%"), (6.4, "6.4%"), (0.0, "0.0%"), (100.0, "100%")]
    )
    def test_format_percent(self, value, expected) -> None:
        assert format_percent(value) == expected


class TestTimingFormatting:
    @pytest.mark.parametrize(
        ("minutes", "earlier", "expected"),
        [
            (None, None, "—"),
            (None, "AMS", "—"),
            (0, None, "Same time"),
            (0, "AMS", "Same time"),
            (45, None, "45m apart"),
            (150, None, "2h 30m apart"),
            (150, "AMS", "2h 30m apart · AMS earlier"),
            (75, "MAN", "1h 15m apart · MAN earlier"),
            (1500, "MAN", "25h apart · MAN earlier"),
        ],
    )
    def test_describe_gap(self, minutes, earlier, expected) -> None:
        assert describe_gap(minutes, earlier) == expected

    def test_airport_clock(self) -> None:
        departure = datetime(2027, 3, 10, 8, 30)
        assert airport_clock(None, None) == "—"
        assert airport_clock(datetime(2027, 3, 10, 6, 30), departure) == "06:30"
        # A very early flight means being at the airport the day before.
        red_eye = datetime(2027, 3, 10, 0, 30)
        assert airport_clock(datetime(2027, 3, 9, 22, 30), red_eye) == "22:30 (day before)"

    def test_arrival_clock(self) -> None:
        departure = datetime(2027, 3, 10, 8, 30)
        assert arrival_clock(None, departure) == "—"
        assert arrival_clock(datetime(2027, 3, 10, 15, 30), departure) == "15:30"
        assert arrival_clock(datetime(2027, 3, 11, 9, 5), departure) == "09:05 (+1)"
        assert arrival_clock(datetime(2027, 3, 12, 9, 5), departure) == "09:05 (+2)"

    def test_meetup_timing_summary(self) -> None:
        timing = MeetupTiming(
            origin_a="AMS",
            origin_b="MAN",
            be_at_airport_a=datetime(2027, 3, 10, 6, 30),
            be_at_airport_b=datetime(2027, 3, 10, 9, 0),
            arrive_a=datetime(2027, 3, 10, 15, 30),
            arrive_b=datetime(2027, 3, 10, 18, 0),
            return_depart_a=datetime(2027, 3, 17, 11, 0),
            return_depart_b=datetime(2027, 3, 17, 12, 15),
        )
        assert meetup_timing_summary(timing) == (
            "be at the airport 2h 30m apart (AMS earlier) · arrive at the destination 2h 30m apart "
            "(AMS earlier) · return flights leave 1h 15m apart (AMS earlier)"
        )

    def test_meetup_timing_summary_with_same_times(self) -> None:
        timing = MeetupTiming(
            origin_a="AMS",
            origin_b="MAN",
            be_at_airport_a=datetime(2027, 3, 10, 9, 0),
            be_at_airport_b=datetime(2027, 3, 10, 9, 0),
            arrive_a=datetime(2027, 3, 10, 18, 0),
            arrive_b=datetime(2027, 3, 10, 18, 0),
        )
        assert meetup_timing_summary(timing) == (
            "be at the airport: same time · arrive at the destination: same time"
        )

    def test_meetup_timing_summary_without_return_or_timing(self) -> None:
        timing = MeetupTiming(
            origin_a="AMS",
            origin_b="MAN",
            be_at_airport_a=datetime(2027, 3, 10, 6, 30),
            be_at_airport_b=datetime(2027, 3, 10, 9, 0),
        )
        assert meetup_timing_summary(timing) == "be at the airport 2h 30m apart (AMS earlier)"
        assert meetup_timing_summary(None) is None
        assert meetup_timing_summary(MeetupTiming(origin_a="AMS", origin_b="MAN")) is None


class TestDescriptions:
    def test_describe_same_day_legs(self) -> None:
        option = make_option(414.0, outbound_legs=1)
        assert describe_legs(option.legs) == "AMS 09:00 → JFK 16:00"

    def test_describe_overnight_arrival(self) -> None:
        option = make_option(
            414.0,
            return_time=datetime(2027, 3, 17, 22, 0),
            return_minutes=500,
        )
        assert describe_legs(option.return_legs) == "JFK 22:00 → AMS 06:20 (+1)"

    def test_describe_stops(self) -> None:
        one_stop = make_option(414.0, outbound_legs=2).legs
        two_stops = make_option(414.0, outbound_legs=3).legs
        assert describe_stops(one_stop) == "1 stop (LIS)"
        assert describe_stops(two_stops) == "2 stops (LIS, MAD)"
        assert describe_stops(make_option(414.0).legs) == "Direct"

    def test_describe_trip_round_trip(self) -> None:
        text = describe_trip(make_params(adults=2, currency="USD"))
        assert text.startswith("Round trip · Wed 10 Mar 2027 → Wed 17 Mar 2027")
        assert "2 adults" in text
        assert "Economy" in text
        assert "Any number of stops" in text
        assert "Prices in USD" in text

    def test_describe_trip_one_way(self) -> None:
        text = describe_trip(make_params(return_date=None, adults=1))
        assert text.startswith("One-way · Wed 10 Mar 2027")
        assert "1 adult ·" in text
        assert "→" not in text.split("·")[0]


class TestOptionTableRows:
    def test_round_trip_rows(self) -> None:
        options = [
            round_trip_option(414.0, outbound_legs=2),
            round_trip_option(512.0, outbound_legs=1),
        ]
        rows = option_table_rows(options, "EUR")

        assert list(rows[0].keys()) == [
            "#",
            "Price",
            "Airlines",
            "Outbound",
            "Outbound details",
            "Return",
            "Return details",
        ]
        assert rows[0]["#"] == "1"
        assert rows[0]["Price"] == "€414"
        assert rows[0]["Airlines"] == "KLM"
        assert rows[0]["Outbound"] == "AMS 09:00 → JFK 16:00"
        assert rows[0]["Outbound details"] == "1 stop (LIS) · 7h"
        assert rows[0]["Return"] == "JFK 11:00 → AMS 18:10"
        assert rows[0]["Return details"] == "Direct · 7h 10m"
        assert rows[1]["#"] == "2"
        assert rows[1]["Price"] == "€512"

    def test_one_way_rows_have_no_return_columns(self) -> None:
        rows = option_table_rows([make_option(300.0)], "EUR")
        assert list(rows[0].keys()) == ["#", "Price", "Airlines", "Outbound", "Outbound details"]

    def test_unpriced_option_is_shown_with_dash(self) -> None:
        rows = option_table_rows([make_option(None)], "EUR")
        assert rows[0]["Price"] == "—"


class TestVerdict:
    def test_cheaper_origin(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, options=[make_option(512.0)]),
        )
        text = verdict_text(report)
        assert text == (
            "Amsterdam Airport Schiphol (AMS) is cheaper than Manchester Airport (MAN): "
            "€414 vs €512 for the cheapest fares found — €98 less (19% saving)."
        )

    def test_tie(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, options=[make_option(414.0)]),
        )
        assert verdict_text(report) == (
            "Both Amsterdam Airport Schiphol (AMS) and Manchester Airport (MAN) have the same "
            "cheapest fare: €414."
        )

    def test_one_origin_without_results(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN),
        )
        assert verdict_text(report) == (
            "Only Amsterdam Airport Schiphol (AMS) returned flights (cheapest €414). "
            "Manchester Airport (MAN): No flights found for these dates and filters. "
            "A direct comparison is not possible."
        )

    def test_one_origin_failed(self) -> None:
        report = _report(
            make_summary(AMS, error="connection reset"),
            make_summary(MAN, options=[make_option(512.0)]),
        )
        text = verdict_text(report)
        assert "Only Manchester Airport (MAN) returned flights (cheapest €512)." in text
        assert "Search failed: connection reset" in text

    def test_neither_origin_has_results(self) -> None:
        report = _report(make_summary(AMS), make_summary(MAN))
        assert verdict_text(report).startswith("No flights were found from either starting city")

    def test_neither_origin_has_results_with_errors(self) -> None:
        report = _report(
            make_summary(AMS, error="timeout"),
            make_summary(MAN, error="rate limited"),
        )
        text = verdict_text(report)
        assert "AMS: timeout." in text
        assert "MAN: rate limited." in text


class TestOverviewRows:
    def test_rows_for_round_trip(self) -> None:
        summary = make_summary(
            AMS,
            options=[
                round_trip_option(414.0, outbound_legs=2, return_legs=1),
                round_trip_option(512.0, outbound_legs=1, return_legs=1),
                round_trip_option(610.0, outbound_legs=1, return_legs=1),
            ],
        )
        rows = dict(overview_rows(summary))

        assert rows["Cheapest fare"] == "€414"
        assert rows["Airline(s), cheapest"] == "KLM"
        assert rows["Outbound"] == "AMS 09:00 → JFK 16:00 · 1 stop (LIS) · 7h"
        assert rows["Be at airport by"] == "07:00"
        assert rows["Return"] == "JFK 11:00 → AMS 18:10 · Direct · 7h 10m"
        assert rows["Cheapest non-stop"] == "€512"
        assert rows["Median of options listed"] == "€512"
        assert rows["Average of options listed"] == "€512"
        assert rows["Range of options listed"] == "€414 – €610"
        assert rows["Options listed"] == "3"

    def test_rows_for_empty_route(self) -> None:
        rows = dict(overview_rows(make_summary(MAN)))
        assert rows == {"Cheapest fare": "—", "Status": "No flights found for these dates and filters"}

    def test_rows_for_failed_route(self) -> None:
        rows = dict(overview_rows(make_summary(MAN, error="boom")))
        assert rows["Status"] == "Search failed: boom"

    def test_unpriced_count_is_reported(self) -> None:
        summary = make_summary(AMS, options=[make_option(414.0)], unpriced_count=2)
        rows = dict(overview_rows(summary))
        assert rows["Flights without a price"] == "2"


class TestRouteProblem:
    def test_ok_route_has_no_problem(self) -> None:
        assert route_problem(make_summary(AMS, options=[make_option(414.0)])) is None

    def test_error_route(self) -> None:
        assert route_problem(make_summary(AMS, error="boom")) == "Search failed: boom"

    def test_unpriced_only_route(self) -> None:
        summary = make_summary(AMS, unpriced_count=3)
        assert route_problem(summary) == "Google Flights returned flights but no prices for this search"

    def test_empty_route(self) -> None:
        assert route_problem(make_summary(AMS)) == "No flights found for these dates and filters"


class TestMarkdown:
    def test_round_trip_report_contents(self) -> None:
        options_a = [round_trip_option(414.0, origin="AMS"), round_trip_option(436.0, origin="AMS")]
        options_b = [round_trip_option(512.0, origin="MAN")]
        report = _report(make_summary(AMS, options=options_a), make_summary(MAN, options=options_b))

        md = render_markdown(report)

        assert md.startswith("# Flight price comparison: AMS or MAN → JFK")
        assert "**Verdict:** Amsterdam Airport Schiphol (AMS) is cheaper than Manchester Airport (MAN)" in md
        assert "## At a glance" in md
        assert "| Cheapest fare | €414 | €512 |" in md
        assert "| Median of options listed | €425 | €512 |" in md
        assert "| Options listed | 2 | 1 |" in md
        assert "**Combined trip total if both travellers fly:** €926 (€414 from AMS + €512 from MAN)." in md
        assert "| Be at airport by | 07:00 | 07:00 |" in md
        assert (
            "**Meet-up timing:** be at the airport: same time · arrive at the destination: same time · "
            "return flights leave: same time."
        ) in md
        assert "## Trip details" in md
        assert "- **Return column" not in md
        assert "| Return |" in md
        assert "## Cheapest options from Amsterdam Airport Schiphol (AMS)" in md
        assert "## Cheapest options from Manchester Airport (MAN)" in md
        assert "| 1 | €414 |" in md
        assert "## Notes" in md
        assert "flights` Python package" in md
        assert "Wed 10 Mar 2027 → Wed 17 Mar 2027 (7 days, round trip)" in md
        assert "Report generated:** 5 Jan 2027, 14:30" in md

    def test_one_way_report_contents(self) -> None:
        params = make_params(return_date=None)
        report = _report(
            make_summary(AMS, options=[make_option(300.0)]),
            make_summary(MAN, options=[make_option(250.0)]),
            params=params,
        )
        md = render_markdown(report)

        assert "Wed 10 Mar 2027 (one-way)" in md
        assert "| Return |" not in md
        assert "Return details" not in md
        assert "round-trip fare" not in md
        assert "| Cheapest fare | €300 | €250 |" in md
        assert "**Combined trip total if both travellers fly:** €550 (€300 from AMS + €250 from MAN)." in md
        assert (
            "**Meet-up timing:** be at the airport: same time · arrive at the destination: same time."
        ) in md
        assert "return flights leave" not in md
        assert "Manchester Airport (MAN) is cheaper" in md

    def test_missing_route_is_described(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(300.0)]),
            make_summary(MAN, error="rate limited"),
        )
        md = render_markdown(report)
        assert "## Cheapest options from Manchester Airport (MAN)\n\n_Search failed: rate limited._" in md
        assert "**Verdict:** Only Amsterdam Airport Schiphol (AMS) returned flights" in md
        assert "Combined trip total" not in md

    def test_pipes_in_text_are_escaped(self) -> None:
        option = make_option(300.0, outbound_airline="Odd | Air")
        report = _report(make_summary(AMS, options=[option]), make_summary(MAN, options=[make_option(250.0)]))
        md = render_markdown(report)
        assert "Odd \\| Air" in md

    def test_report_filename(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(300.0)]),
            make_summary(MAN, options=[make_option(250.0)]),
        )
        assert report_filename(report) == "flight-comparison-AMS-MAN-JFK-2027-03-10-2027-03-17.md"

    def test_report_filename_one_way(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(300.0)]),
            make_summary(MAN, options=[make_option(250.0)]),
            params=make_params(return_date=None),
        )
        assert report_filename(report) == "flight-comparison-AMS-MAN-JFK-2027-03-10.md"

    def test_airport_names_with_weird_characters(self) -> None:
        info = AirportInfo("XXX", "Odd | Airport")
        report = _report(
            make_summary(info, options=[make_option(300.0)]),
            make_summary(MAN, options=[make_option(250.0)]),
        )
        md = render_markdown(report)
        assert "Odd \\| Airport (XXX)" in md


def _holiday_result():
    return make_holiday_result(
        [
            make_deal("KRK", "Krakow", "Poland", 200.0, 300.0, airline_a="Wizz Air", airline_b="Ryanair"),
            # Barcelona has different schedules: AMS at the airport 06:30, lands 15:30, returns 11:00;
            # MAN at the airport 09:00, lands 18:00, returns 12:15.
            make_deal(
                "BCN",
                "Barcelona",
                "Spain",
                117.0,
                105.0,
                airline_a="Vueling",
                airline_b="easyJet",
                outbound_a=datetime(2027, 3, 10, 8, 30),
                outbound_b=datetime(2027, 3, 10, 11, 0),
                return_a=datetime(2027, 3, 17, 11, 0),
                return_b=datetime(2027, 3, 17, 12, 15),
            ),
            make_deal("PRG", "Prague", "Czechia", 160.0, 140.0, airline_a="easyJet", airline_b="Jet2.com"),
            make_deal("ROM", "Rome", "Italy", None, 250.0, error_a="timeout"),
        ]
    )


class TestHolidayDescriptions:
    def test_describe_holiday_params(self) -> None:
        text = describe_holiday_params(make_params(limit=1))
        assert text == (
            "Round trip · Wed 10 Mar 2027 → Wed 17 Mar 2027 (7 nights) · 1 adult per traveller · "
            "Economy · Any number of stops · Prices in EUR"
        )

    def test_describe_holiday_params_multiple_adults(self) -> None:
        text = describe_holiday_params(make_params(limit=1, adults=2, currency="USD"))
        assert "2 adults per traveller" in text
        assert "Prices in USD" in text

    def test_describe_holiday_params_zero_nights(self) -> None:
        text = describe_holiday_params(make_params(limit=1, return_date=DEPART))
        assert "(0 nights)" in text


class TestHolidayVerdict:
    def test_cheapest_holiday_with_median_comparison(self) -> None:
        text = holiday_verdict_text(_holiday_result())
        assert text == (
            "Cheapest holiday: Barcelona, Spain — €222 total (€117 from AMS + €105 from MAN). "
            "That is 26% below the median of €300 across the 3 destinations checked."
        )

    def test_single_destination_has_no_median_sentence(self) -> None:
        result = make_holiday_result([make_deal("KRK", "Krakow", "Poland", 200.0, 300.0)])
        assert holiday_verdict_text(result) == (
            "Cheapest holiday: Krakow, Poland — €500 total (€200 from AMS + €300 from MAN)."
        )

    def test_tie_with_median_skips_the_percentage(self) -> None:
        result = make_holiday_result(
            [
                make_deal("KRK", "Krakow", "Poland", 200.0, 300.0),
                make_deal("PRG", "Prague", "Czechia", 250.0, 250.0),
            ]
        )
        assert holiday_verdict_text(result) == (
            "Cheapest holiday: Krakow, Poland — €500 total (€200 from AMS + €300 from MAN)."
        )

    def test_no_priced_destinations(self) -> None:
        result = make_holiday_result(
            [
                make_deal("KRK", "Krakow", "Poland", None, 300.0),
                make_deal("ROM", "Rome", "Italy", 250.0, None),
            ]
        )
        assert holiday_verdict_text(result) == (
            "None of the 2 destinations returned a complete price for these dates. "
            "Try different dates, another starting airport, or a wider search scope."
        )

    def test_single_unpriced_destination(self) -> None:
        result = make_holiday_result([make_deal("ROM", "Rome", "Italy", None, None)])
        text = holiday_verdict_text(result)
        assert text.startswith("The only destination checked (Rome, Italy) returned no complete price for these dates.")

    def test_no_destinations_at_all(self) -> None:
        assert holiday_verdict_text(make_holiday_result([])) == (
            "There were no destinations left to search for these starting cities."
        )


class TestHolidayRows:
    def test_rows_are_ranked_with_split_and_airlines(self) -> None:
        rows = holiday_rows(_holiday_result())

        assert len(rows) == 3
        assert list(rows[0].keys()) == [
            "#",
            "Destination",
            "Total",
            "From AMS",
            "From MAN",
            "Extra vs cheapest",
            "Airport gap",
            "Arrival gap",
            "Return gap",
            "Airlines",
        ]
        assert rows[0] == {
            "#": "1",
            "Destination": "Barcelona, Spain",
            "Total": "€222",
            "From AMS": "€117",
            "From MAN": "€105",
            "Extra vs cheapest": "—",
            "Airport gap": "2h 30m apart · AMS earlier",
            "Arrival gap": "2h 30m apart · AMS earlier",
            "Return gap": "1h 15m apart · AMS earlier",
            "Airlines": "AMS: Vueling · MAN: easyJet",
        }
        assert rows[1]["Destination"] == "Prague, Czechia"
        assert rows[1]["Total"] == "€300"
        assert rows[1]["From AMS"] == "€160"
        assert rows[1]["From MAN"] == "€140"
        assert rows[1]["Extra vs cheapest"] == "+€78"
        # Both cities have the same schedule in the fake data.
        assert rows[1]["Airport gap"] == "Same time"
        assert rows[1]["Arrival gap"] == "Same time"
        assert rows[1]["Return gap"] == "Same time"
        assert rows[2]["Destination"] == "Krakow, Poland"
        assert rows[2]["Total"] == "€500"
        assert rows[2]["Extra vs cheapest"] == "+€278"
        assert rows[2]["Airlines"] == "AMS: Wizz Air · MAN: Ryanair"

    def test_rows_use_the_display_currency(self) -> None:
        result = make_holiday_result(
            [make_deal("KRK", "Krakow", "Poland", 200.0, 300.0, currency="USD")],
            params=make_params(limit=1, currency="USD"),
        )
        rows = holiday_rows(result)
        assert rows[0]["Total"] == "$500"
        assert rows[0]["From AMS"] == "$200"

    def test_no_rows_when_nothing_priced(self) -> None:
        assert holiday_rows(make_holiday_result([])) == []


class TestHolidayItineraryLines:
    def test_lines_for_both_cities(self) -> None:
        result = _holiday_result()
        traced = next(deal for deal in result.deals if deal.destination.code == "BCN")
        lines = holiday_itinerary_lines(traced, result)

        assert lines == [
            "- **From Amsterdam Airport Schiphol (AMS):** €117 — be at the airport 06:30 for the outbound "
            "AMS 08:30 → BCN 15:30 · Vueling · Direct · 7h; be at the airport 09:00 for the return "
            "BCN 11:00 → AMS 18:10 · Vueling · Direct · 7h 10m",
            "- **From Manchester Airport (MAN):** €105 — be at the airport 09:00 for the outbound "
            "MAN 11:00 → BCN 18:00 · easyJet · Direct · 7h; be at the airport 10:15 for the return "
            "BCN 12:15 → MAN 19:25 · easyJet · Direct · 7h 10m",
            "- **Meet-up timing:** be at the airport 2h 30m apart (AMS earlier) · arrive at the destination "
            "2h 30m apart (AMS earlier) · return flights leave 1h 15m apart (AMS earlier).",
        ]

    def test_lines_with_identical_schedules(self) -> None:
        result = _holiday_result()
        traced = next(deal for deal in result.deals if deal.destination.code == "PRG")
        lines = holiday_itinerary_lines(traced, result)
        assert lines[-1] == (
            "- **Meet-up timing:** be at the airport: same time · arrive at the destination: same time · "
            "return flights leave: same time."
        )

    def test_line_for_missing_fare(self) -> None:
        result = _holiday_result()
        traced = next(deal for deal in result.deals if deal.destination.code == "ROM")
        lines = holiday_itinerary_lines(traced, result)
        assert lines[0] == "- **From Amsterdam Airport Schiphol (AMS):** _no priced flight found_"


class TestHolidayMarkdown:
    def test_full_report_contents(self) -> None:
        md = render_holiday_markdown(_holiday_result())

        assert md.startswith("# Cheap holiday ideas: AMS + MAN → Europe")
        assert (
            "**Verdict:** Cheapest holiday: Barcelona, Spain — €222 total (€117 from AMS + €105 from MAN). "
            "That is 26% below the median of €300 across the 3 destinations checked."
        ) in md
        assert "## Trip details" in md
        assert "- **Travellers:** one from Amsterdam Airport Schiphol (AMS), one from Manchester Airport (MAN)" in md
        assert "- **Destination region:** Europe — 4 destinations checked" in md
        assert "- **Dates:** Wed 10 Mar 2027 → Wed 17 Mar 2027 (7 nights)" in md
        assert "- **Adults per flight:** 1" in md
        assert "- **Cabin class:** Economy" in md
        assert "- **Stops:** Any number of stops" in md
        assert "- **Display currency:** EUR" in md
        assert "- **Report generated:** 5 Jan 2027, 14:30" in md
        assert "## Ranking — all 3 destinations with a complete price" in md
        assert (
            "| # | Destination | Total | From AMS | From MAN | Extra vs cheapest | Airport gap | "
            "Arrival gap | Return gap | Airlines |"
        ) in md
        assert (
            "| 1 | Barcelona, Spain | €222 | €117 | €105 | — | 2h 30m apart · AMS earlier | "
            "2h 30m apart · AMS earlier | 1h 15m apart · AMS earlier | AMS: Vueling · MAN: easyJet |"
        ) in md
        assert "| 2 | Prague, Czechia | €300 | €160 | €140 | +€78 | Same time | Same time | Same time |" in md
        assert "## Top itineraries" in md
        assert "### 1. Barcelona, Spain — €222 total" in md
        assert "- **Meet-up timing:** be at the airport 2h 30m apart (AMS earlier)" in md
        assert "### 2. Prague, Czechia — €300 total" in md
        assert "### 3. Krakow, Poland — €500 total" in md
        assert "## Destinations without a complete price (1)" in md
        assert "- **Rome, Italy:** AMS: Search failed: timeout" in md
        assert "## Notes" in md
        assert "cheapest round-trip fare from AMS plus the cheapest round-trip fare from MAN" in md
        assert "London covers Heathrow" in md
        assert "**Be at the airport** times assume you are at the departure airport 2 hours before take-off." in md
        assert "via the `flights` Python package" in md

    def test_empty_result_markdown(self) -> None:
        md = render_holiday_markdown(make_holiday_result([]))
        assert "**Verdict:** There were no destinations left to search for these starting cities." in md
        assert "_No destination returned a complete price for these dates._" in md
        assert "## Top itineraries" not in md
        assert "## Destinations without a complete price" not in md

    def test_pipes_in_destination_names_are_escaped(self) -> None:
        result = make_holiday_result([make_deal("ODD", "Odd | Place", "Nowhere", 100.0, 100.0)])
        md = render_holiday_markdown(result)
        assert "Odd \\| Place, Nowhere" in md

    def test_filename(self) -> None:
        assert holiday_filename(_holiday_result()) == "cheap-holidays-AMS-MAN-2027-03-10-2027-03-17.md"
