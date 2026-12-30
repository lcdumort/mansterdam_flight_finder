from __future__ import annotations

from datetime import datetime

from flight_report.cards import (
    PAGE_CSS,
    deal_card_html,
    hero_html,
    holiday_verdict_card_html,
    origin_card_html,
    verdict_card_html,
)
from flight_report.models import AirportInfo, ComparisonReport
from tests.helpers import (
    AMS,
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


def _cheaper_report() -> ComparisonReport:
    return _report(
        make_summary(
            AMS,
            options=[
                round_trip_option(414.0, outbound_legs=2, return_legs=1),
                round_trip_option(436.0, outbound_legs=1, return_legs=1),
            ],
        ),
        make_summary(MAN, options=[round_trip_option(512.0, outbound_legs=1, return_legs=1)]),
    )


class TestVerdictCard:
    def test_cheaper_verdict(self) -> None:
        html = verdict_card_html(_cheaper_report())

        assert "The verdict" in html
        assert "Amsterdam Airport Schiphol (AMS) is cheaper by €98 (19%)" in html
        assert "Cheapest round trip: €414 from AMS vs €512 from MAN" in html
        assert "Combined trip total if both fly: €926 (€414 + €512)." in html
        # Both fake options depart at 09:00, land at 16:00 and return at 11:00.
        assert (
            "Meet-up timing: be at the airport: same time · arrive at the destination: same time · "
            "return flights leave: same time."
        ) in html

    def test_meetup_timing_line_reports_the_gaps(self) -> None:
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
        report = _report(make_summary(AMS, options=[option_a]), make_summary(MAN, options=[option_b]))
        html = verdict_card_html(report)
        assert (
            "Meet-up timing: be at the airport 2h 30m apart (AMS earlier) · arrive at the destination "
            "2h 30m apart (AMS earlier) · return flights leave 2h apart (AMS earlier)."
        ) in html

    def test_no_combined_total_when_one_city_has_no_flights(self) -> None:
        report = _report(make_summary(AMS, options=[make_option(414.0)]), make_summary(MAN))
        html = verdict_card_html(report)
        assert "Combined trip total" not in html
        assert "Meet-up timing" not in html

    def test_one_way_wording(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(250.0)]),
            make_summary(MAN, options=[make_option(300.0)]),
            params=make_params(return_date=None),
        )
        html = verdict_card_html(report)
        assert "Amsterdam Airport Schiphol (AMS) is cheaper by €50 (17%)" in html
        assert "Cheapest one-way ticket: €250 from AMS vs €300 from MAN" in html

    def test_tie_verdict(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, options=[make_option(414.0)]),
        )
        html = verdict_card_html(report)
        assert "Dead heat" in html
        assert "€414" in html

    def test_not_comparable_uses_plain_verdict_and_marks_it_small(self) -> None:
        report = _report(make_summary(AMS, options=[make_option(414.0)]), make_summary(MAN))
        html = verdict_card_html(report)
        assert "fr-verdict__headline--small" in html
        assert "Only Amsterdam Airport Schiphol (AMS) returned flights" in html
        assert "Try different dates" in html


class TestOriginCard:
    def test_winner_card(self) -> None:
        report = _cheaper_report()
        html = origin_card_html(report.route_a, report)

        assert "fr-card--winner" in html
        assert "Cheaper by €98" in html
        assert ">AMS<" in html
        assert "Amsterdam Airport Schiphol" in html
        assert "€414" in html
        assert "Median · top 2" in html
        assert "€425" in html
        assert "Direct" in html
        assert "1 stop (LIS)" in html
        assert "at airport 07:00" in html  # 09:00 departure -> be at the airport 2 hours earlier
        assert "Outbound" in html
        assert "Return" in html
        assert "Cheapest non-stop" in html
        assert "€436" in html

    def test_loser_card(self) -> None:
        report = _cheaper_report()
        html = origin_card_html(report.route_b, report)

        assert "fr-card--winner" not in html
        assert "fr-badge--lose" in html
        assert "+€98 (19%) vs AMS" in html
        assert "€512" in html
        assert "Median · top 1" in html

    def test_tie_cards(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, options=[make_option(414.0)]),
        )
        for summary in report.routes:
            html = origin_card_html(summary, report)
            assert "fr-card--winner" not in html
            assert "Same price" in html

    def test_card_without_results(self) -> None:
        report = _report(make_summary(AMS, options=[make_option(414.0)]), make_summary(MAN))
        html = origin_card_html(report.route_b, report)
        assert "No flights found from MAN for these dates and filters." in html
        assert "fr-price" not in html

    def test_card_with_failed_search(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, error="rate limited"),
        )
        html = origin_card_html(report.route_b, report)
        assert "No results for MAN: rate limited" in html

    def test_card_with_only_unpriced_results(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, unpriced_count=2),
        )
        html = origin_card_html(report.route_b, report)
        assert "returned 2 flight(s) from MAN but no prices" in html

    def test_no_nonstop_and_unpriced_note(self) -> None:
        summary = make_summary(AMS, options=[make_option(414.0, outbound_legs=2)], unpriced_count=3)
        report = _report(summary, make_summary(MAN, options=[make_option(512.0)]))
        html = origin_card_html(summary, report)
        assert "None found" in html
        assert "3 flight(s) without a price were skipped" in html

    def test_one_way_card_has_no_return_row(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, options=[make_option(512.0)]),
            params=make_params(return_date=None),
        )
        html = origin_card_html(report.route_a, report)
        assert ">Outbound<" in html
        assert ">Return<" not in html

    def test_dynamic_text_is_html_escaped(self) -> None:
        evil_airport = AirportInfo("EVL", '<script>alert("x")</script> Airport')
        evil_airline = '<img src=x onerror="alert(1)">'
        option = round_trip_option(
            414.0,
            origin="EVL",
            outbound_airline=evil_airline,
            return_airline=evil_airline,
        )
        report = _report(
            make_summary(evil_airport, options=[option]),
            make_summary(MAN, options=[round_trip_option(512.0, origin="MAN")]),
        )

        verdict = verdict_card_html(report)
        card = origin_card_html(report.route_a, report)

        for fragment in (verdict, card):
            assert "<script>" not in fragment
            assert "<img" not in fragment
        assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in verdict
        assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in card

    def test_error_text_is_escaped(self) -> None:
        report = _report(
            make_summary(AMS, options=[make_option(414.0)]),
            make_summary(MAN, error="<b>boom</b>"),
        )
        html = origin_card_html(report.route_b, report)
        assert "<b>boom</b>" not in html
        assert "&lt;b&gt;boom&lt;/b&gt;" in html


def _holiday_result():
    return make_holiday_result(
        [
            make_deal("KRK", "Krakow", "Poland", 200.0, 300.0, airline_a="Wizz Air", airline_b="Ryanair"),
            # Barcelona: AMS at the airport 06:30, lands 15:30, returns 11:00;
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


class TestHolidayVerdictCard:
    def test_cheapest_holiday_verdict(self) -> None:
        html = holiday_verdict_card_html(_holiday_result())

        assert "The cheapest holiday" in html
        assert "Barcelona, Spain — €222 total" in html
        assert "€117 from AMS + €105 from MAN" in html
        assert "7 nights round trip for both travellers" in html
        assert "26% below the median of €300 across the 3 destinations checked" in html

    def test_single_destination_omits_median_sentence(self) -> None:
        result = make_holiday_result([make_deal("KRK", "Krakow", "Poland", 200.0, 300.0)])
        html = holiday_verdict_card_html(result)
        assert "Krakow, Poland — €500 total" in html
        assert "median" not in html

    def test_no_deals_uses_plain_message(self) -> None:
        html = holiday_verdict_card_html(make_holiday_result([]))
        assert "fr-verdict__headline--small" in html
        assert "There were no destinations left to search for these starting cities." in html

    def test_no_complete_price_uses_plain_message(self) -> None:
        result = make_holiday_result([make_deal("ROM", "Rome", "Italy", None, 250.0)])
        html = holiday_verdict_card_html(result)
        assert "fr-verdict__headline--small" in html
        assert "The only destination checked (Rome, Italy) returned no complete price" in html

    def test_unexpected_characters_are_escaped(self) -> None:
        result = make_holiday_result(
            [make_deal("EVL", "<b>Evil</b> City", '<script>alert("x")</script>', 100.0, 100.0)]
        )
        html = holiday_verdict_card_html(result)
        assert "<script>" not in html
        assert "<b>Evil</b>" not in html
        assert "&lt;b&gt;Evil&lt;/b&gt; City" in html
        assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in html


class TestDealCard:
    def test_cheapest_card(self) -> None:
        result = _holiday_result()
        barcelona = result.cheapest
        assert barcelona is not None
        html = deal_card_html(barcelona, result, 1)

        assert "fr-deal fr-deal--first" in html
        assert "🥇 Cheapest" in html
        assert "Barcelona" in html
        assert "Spain" in html
        assert "€222" in html
        assert "total for both travellers · round trip" in html
        # 117 / 222 = 52.7 %, 105 / 222 = 47.3 %
        assert "width:52.7%" in html
        assert "width:47.3%" in html
        assert "AMS €117" in html
        assert "MAN €105" in html
        assert "AMS 08:30 → BCN 15:30" in html
        assert "BCN 11:00 → AMS 18:10" in html
        assert "MAN 11:00 → BCN 18:00" in html
        assert "BCN 12:15 → MAN 19:25" in html
        assert "Vueling" in html
        assert "easyJet" in html
        assert "Direct" in html
        # Be at the airport 2 hours before each departure.
        assert "at airport 06:30" in html  # AMS outbound 08:30
        assert "at airport 09:00" in html  # AMS return 11:00 and MAN outbound 11:00
        assert "at airport 10:15" in html  # MAN return 12:15

        # Meet-up timing block: airport times, arrivals and return departures with their gaps.
        assert "Meet-up timing" in html
        assert "Be at airport" in html
        assert "AMS 06:30 · MAN 09:00" in html
        assert "2h 30m apart · AMS earlier" in html
        assert "Arrive" in html
        assert "BCN 15:30 · BCN 18:00" in html
        assert "Return departs" in html
        assert "BCN 11:00 · BCN 12:15" in html
        assert "1h 15m apart · AMS earlier" in html

    def test_second_and_third_cards(self) -> None:
        result = _holiday_result()
        ranked = result.ranked_deals

        second = deal_card_html(ranked[1], result, 2)
        assert "fr-deal--first" not in second
        assert "🥈 2nd cheapest" in second
        assert "Prague" in second
        assert "€300" in second
        # Prague's fake schedules are identical, so every gap reads "Same time".
        assert second.count("Same time") == 3
        assert "fr-sync__value--same" in second

        third = deal_card_html(ranked[2], result, 3)
        assert "🥉 3rd cheapest" in third
        assert "Krakow" in third
        assert "€500" in third
        assert "Wizz Air" in third and "Ryanair" in third

    def test_other_ranks_use_plain_numbers(self) -> None:
        result = _holiday_result()
        html = deal_card_html(result.ranked_deals[0], result, 7)
        assert ">#7<" in html
        assert "fr-deal--first" not in html

    def test_card_without_total_shows_the_problem(self) -> None:
        result = _holiday_result()
        rome = result.unavailable_deals[0]
        html = deal_card_html(rome, result, 4)
        assert "#4" in html
        assert "Rome" in html
        assert "AMS: Search failed: timeout" in html
        assert "fr-deal__total" not in html
        assert "fr-sync" not in html

    def test_dynamic_text_is_escaped(self) -> None:
        evil = make_deal(
            "EVL",
            "<b>Evil</b> City",
            "<script>alert(1)</script>",
            100.0,
            100.0,
            airline_a='<img src=x onerror="alert(1)">',
            airline_b="Safe Air",
        )
        result = make_holiday_result([evil])
        html = deal_card_html(result.ranked_deals[0], result, 1)
        assert "<script>" not in html
        assert "<img" not in html
        assert "<b>Evil</b>" not in html
        assert "&lt;b&gt;Evil&lt;/b&gt; City" in html
        assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in html


def test_static_assets_are_present() -> None:
    assert ".fr-verdict" in PAGE_CSS
    assert ".fr-card--winner" in PAGE_CSS
    assert ".fr-deal--first" in PAGE_CSS
    assert ".fr-split__a" in PAGE_CSS
    assert ".fr-sync__gap" in PAGE_CSS
    assert ".fr-live" in PAGE_CSS
    hero = hero_html()
    assert "Mansterdam Flight Checker" in hero
    assert "two starting cities" in hero
