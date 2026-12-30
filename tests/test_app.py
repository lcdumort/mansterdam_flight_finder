"""End-to-end UI tests using Streamlit's AppTest with a stubbed flight searcher."""

from __future__ import annotations

import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from flight_report.holidays import HolidayScope
from flight_report.models import CabinClass, FlightOption, SearchQuery, StopFilter
from tests.helpers import make_option

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")

MODE_HOLIDAY = "Find a cheap holiday"
MODE_COMPARE = "Compare two cities"


class StubSearcher:
    """Deterministic fake flight searcher.

    Base fare is €200 from AMS and €300 from MAN, so most destinations total
    €500. A few destinations are overridden to make the ranking meaningful:

    * Barcelona: 117 + 105 = 222 (cheapest)
    * Prague:    160 + 140 = 300
    * Krakow:    200 + 300 = 500 (base fare)
    """

    DEFAULTS = {"AMS": 200.0, "MAN": 300.0}
    OVERRIDES = {
        ("AMS", "BCN"): 117.0,
        ("MAN", "BCN"): 105.0,
        ("AMS", "PRG"): 160.0,
        ("MAN", "PRG"): 140.0,
    }

    def __init__(self) -> None:
        self.queries: list[SearchQuery] = []
        self.failures: dict[tuple[str, str], Exception] = {}
        self._lock = threading.Lock()

    def fare(self, query: SearchQuery) -> float:
        return self.OVERRIDES.get((query.origin, query.destination), self.DEFAULTS.get(query.origin, 500.0))

    def search(self, query: SearchQuery) -> list[FlightOption]:
        with self._lock:
            self.queries.append(query)
            failure = self.failures.get((query.origin, query.destination))
        if failure is not None:
            raise failure
        # Manchester flights leave and return two hours later than Amsterdam's,
        # so every timing gap in the fake data is two hours with AMS earlier.
        depart = query.params.depart_date
        if query.origin == "MAN":
            outbound_time = datetime.combine(depart, time(11, 0))
            return_time = (
                datetime.combine(query.params.return_date, time(13, 0)) if query.params.return_date else None
            )
        else:
            outbound_time = datetime.combine(depart, time(9, 0))
            return_time = (
                datetime.combine(query.params.return_date, time(11, 0)) if query.params.return_date else None
            )
        return [
            make_option(
                self.fare(query),
                origin=query.origin,
                destination=query.destination,
                outbound_time=outbound_time,
                return_time=return_time,
            )
        ]


@pytest.fixture(autouse=True)
def _clear_caches() -> None:
    # AppTest executes app.py in its own module namespace, so clear the whole
    # Streamlit data cache instead of one imported function object.
    st.cache_data.clear()


@pytest.fixture
def stub(monkeypatch: pytest.MonkeyPatch) -> StubSearcher:
    searcher = StubSearcher()
    monkeypatch.setattr("flight_report.service.GoogleFlightsSearcher", lambda: searcher)
    return searcher


def _app() -> AppTest:
    return AppTest.from_file(APP_PATH, default_timeout=60)


def _compare_app() -> AppTest:
    """Open the app and switch it to the fixed-destination comparison mode."""
    at = _app().run()
    at.radio(key="mode").set_value(MODE_COMPARE).run()
    assert not at.exception
    return at


def _page(at: AppTest) -> str:
    return "\n".join(markdown.value for markdown in at.markdown)


class TestInitialPage:
    def test_page_loads_with_defaults(self, stub: StubSearcher) -> None:
        at = _app().run()

        assert not at.exception
        assert at.radio(key="mode").value == MODE_HOLIDAY
        assert at.selectbox(key="origin_a").value == "AMS"
        assert at.selectbox(key="origin_b").value == "MAN"
        assert at.selectbox(key="holiday_scope").value is HolidayScope.STANDARD
        assert at.selectbox(key="currency").value == "EUR"
        assert at.selectbox(key="cabin").value is CabinClass.ECONOMY
        assert at.selectbox(key="max_stops").value is StopFilter.ANY
        assert at.number_input(key="adults").value == 1
        today = date.today()
        assert today + timedelta(days=1) <= at.date_input(key="depart_date").value <= today + timedelta(days=120)
        assert at.date_input(key="return_date").value > at.date_input(key="depart_date").value
        assert stub.queries == []  # nothing is fetched before the button is pressed
        assert not any("The cheapest holiday" in markdown.value for markdown in at.markdown)
        assert len(at.button) == 1
        assert at.button[0].label == "Find cheap holidays"

    def test_airport_dropdown_labels_are_human_readable(self, stub: StubSearcher) -> None:
        at = _app().run()
        options = at.selectbox(key="origin_a").options
        assert "AMS · Amsterdam Airport Schiphol" in options
        assert "MAN · Manchester Airport" in options
        assert len(options) > 1000

    def test_scope_dropdown_shows_destination_counts(self, stub: StubSearcher) -> None:
        at = _app().run()
        options = at.selectbox(key="holiday_scope").options
        assert "Quick — 23 destinations" in options
        assert "Standard — 52 destinations" in options
        assert "Thorough — 112 destinations" in options


class TestHolidayFlow:
    def test_holiday_scan_ranks_by_combined_total(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        # Standard scope = 52 destinations; Amsterdam is skipped (we start there) -> 51 * 2 = 102 lookups.
        scan_queries = [query for query in stub.queries if query.params.limit == 1]
        assert len(scan_queries) == 102
        assert {query.origin for query in scan_queries} == {"AMS", "MAN"}
        assert all(query.params.is_round_trip for query in scan_queries)
        assert all(query.destination_airports for query in scan_queries)
        destinations_checked = {query.destination for query in scan_queries}
        assert "BCN" in destinations_checked
        assert "AMS" not in destinations_checked

        result, signature = at.session_state["holiday_bundle"]
        assert signature == ("AMS", "MAN", result.params, HolidayScope.STANDARD)
        assert result.origin_a.code == "AMS"
        assert result.origin_b.code == "MAN"
        assert result.destination_count == 51
        assert result.priced_destination_count == 51
        assert result.has_errors is False
        assert [deal.destination.code for deal in result.ranked_deals[:3]] == ["BCN", "PRG", "ALC"]
        cheapest = result.cheapest
        assert cheapest is not None
        assert cheapest.total_price == 222.0
        assert cheapest.cheapest_a == 117.0
        assert cheapest.cheapest_b == 105.0
        assert at.session_state["holiday_choice"] == "BCN"

        page = _page(at)
        assert "The cheapest holiday" in page
        assert "Barcelona, Spain — €222 total" in page
        assert "€117 from AMS + €105 from MAN" in page
        assert "below the median" in page
        assert "Cheap holidays for AMS + MAN" in page
        assert "51 of 51 destinations priced" in page
        assert "🥇 Cheapest" in page
        # Meet-up timing in the top-deal card: at the airport, landing and return gaps.
        assert "Meet-up timing" in page
        assert "AMS 07:00 · MAN 09:00" in page  # be at the airport (09:00 / 11:00 departures)
        assert "at airport 07:00" in page  # meta line of the AMS flight block
        assert "2h apart · AMS earlier" in page
        captions = "\n".join(caption.value for caption in at.caption)
        assert "Airport gap = difference between the times you need to be at each departure airport" in captions
        assert "2 hours before take-off" in captions

        # Ranking table (51 rows) + the two option tables of the drill-down report.
        assert len(at.dataframe) == 3
        ranking = at.dataframe[0].value
        assert len(ranking) == 51
        assert list(ranking.columns) == [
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
        assert ranking.iloc[0]["Destination"] == "Barcelona, Spain"
        assert ranking.iloc[0]["Total"] == "€222"
        assert ranking.iloc[0]["Airport gap"] == "2h apart · AMS earlier"
        assert ranking.iloc[0]["Arrival gap"] == "2h apart · AMS earlier"
        assert ranking.iloc[0]["Return gap"] == "2h apart · AMS earlier"
        assert ranking.iloc[1]["Destination"] == "Prague, Czechia"
        assert ranking.iloc[1]["Extra vs cheapest"] == "+€78"

        explorer = at.selectbox(key="holiday_choice")
        assert explorer.value == "BCN"
        assert len(explorer.options) == 51
        assert explorer.options[0].startswith("#1 · Barcelona, Spain — €222 (€117 + €105)")

        # The drill-down defaults to the cheapest destination: Barcelona.
        assert "Flight details: AMS + MAN → Barcelona, Spain" in page
        assert "Combined trip total if both fly: €222 (€105 + €117)." in page

    def test_quick_scope_is_used_when_selected(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.selectbox(key="holiday_scope").select(HolidayScope.QUICK).run()
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        scan_queries = [query for query in stub.queries if query.params.limit == 1]
        assert len(scan_queries) == 44  # 23 destinations minus Amsterdam, times two cities
        result, _ = at.session_state["holiday_bundle"]
        assert result.destination_count == 22
        assert result.priced_destination_count == 22
        assert result.cheapest.destination.code == "BCN"
        assert "22 of 22 destinations priced" in _page(at)

    def test_progress_output_is_cleared_after_the_scan(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        # The live ticker and progress bar are placeholders that get emptied at the end.
        assert not any("cheapest so far" in markdown.value for markdown in at.markdown)
        assert not any("Pricing flights" in markdown.value for markdown in at.markdown)

    def test_changing_the_destination_in_the_explorer_refreshes_the_details(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.button(key="find_holidays_button").click().run()
        queries_after_scan = len(stub.queries)

        at.selectbox(key="holiday_choice").select("PRG").run()

        assert not at.exception
        page = _page(at)
        assert "Flight details: AMS + MAN → Prague, Czechia" in page
        explorer = at.selectbox(key="holiday_choice")
        assert explorer.value == "PRG"
        assert "#2 · Prague, Czechia — €300 (€160 + €140)" in explorer.options
        # The detailed comparison for Prague uses 5 options per city.
        detail_queries = stub.queries[queries_after_scan:]
        assert len(detail_queries) == 2
        assert {query.destination for query in detail_queries} == {"PRG"}
        assert {query.params.limit for query in detail_queries} == {5}

        # Prague: AMS 160 vs MAN 140 -> MAN is cheaper, combined total 300.
        windows = [markdown.value for markdown in at.markdown if "fr-verdict__headline" in markdown.value]
        assert any("Manchester Airport (MAN) is cheaper by €20 (13%)" in value for value in windows)
        assert any("Combined trip total if both fly: €300 (€140 + €160)." in value for value in windows)
        assert any(
            "Meet-up timing: be at the airport 2h apart (AMS earlier) · arrive at the destination 2h apart "
            "(AMS earlier) · return flights leave 2h apart (AMS earlier)." in value
            for value in windows
        )
        assert at.dataframe[0].value.iloc[0]["Destination"] == "Barcelona, Spain"  # ranking stays

    def test_changed_inputs_mark_the_ranking_as_stale(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.button(key="find_holidays_button").click().run()
        queries_after_scan = len(stub.queries)
        assert "You changed the search inputs" not in _page(at)

        at.selectbox(key="holiday_scope").select(HolidayScope.QUICK).run()

        page = _page(at)
        assert "You changed the search inputs" in page
        assert "The cheapest holiday" in page  # previous ranking is still visible
        assert len(stub.queries) == queries_after_scan  # no new scan was triggered

        at.button(key="find_holidays_button").click().run()
        assert len(stub.queries) > queries_after_scan
        result, _ = at.session_state["holiday_bundle"]
        assert result.destination_count == 22
        assert "You changed the search inputs" not in _page(at)

    def test_identical_searches_are_served_from_cache(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.button(key="find_holidays_button").click().run()
        queries_after_first_click = len(stub.queries)
        assert queries_after_first_click == 104  # 102 scan lookups + 2 drill-down lookups

        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        assert len(stub.queries) == queries_after_first_click
        assert "The cheapest holiday" in _page(at)

    def test_holiday_details_use_cabin_stops_adults_and_currency(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.selectbox(key="holiday_scope").select(HolidayScope.QUICK).run()
        at.selectbox(key="cabin").select(CabinClass.PREMIUM_ECONOMY).run()
        at.selectbox(key="max_stops").select(StopFilter.ONE_STOP).run()
        at.number_input(key="adults").set_value(2).run()
        at.selectbox(key="currency").select("GBP").run()
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        scan_queries = [query for query in stub.queries if query.params.limit == 1]
        assert len(scan_queries) == 44
        for query in scan_queries:
            assert query.params.cabin is CabinClass.PREMIUM_ECONOMY
            assert query.params.max_stops is StopFilter.ONE_STOP
            assert query.params.adults == 2
            assert query.params.currency == "GBP"
        detail_queries = [query for query in stub.queries if query.params.limit == 5]
        assert detail_queries and all(query.params.currency == "GBP" for query in detail_queries)
        assert "Prices in GBP" in _page(at)
        assert "£222" in _page(at)

    def test_return_date_is_pushed_forward_when_go_date_passes_it(self, stub: StubSearcher) -> None:
        at = _app().run()
        new_go = date.today() + timedelta(days=60)
        at.date_input(key="depart_date").set_value(new_go).run()
        return_date = at.date_input(key="return_date").value
        assert return_date > new_go

        at.button(key="find_holidays_button").click().run()
        assert not at.exception
        result, _ = at.session_state["holiday_bundle"]
        assert result.params.depart_date == new_go
        assert result.params.return_date == return_date


class TestHolidayErrorsAndValidation:
    def test_failed_city_lookup_excludes_only_that_destination(self, stub: StubSearcher) -> None:
        stub.failures[("MAN", "BCN")] = RuntimeError("boom")
        at = _app().run()
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        result, _ = at.session_state["holiday_bundle"]
        assert result.has_errors is True
        assert result.failed_search_count == 1
        assert [deal.destination.code for deal in result.unavailable_deals] == ["BCN"]
        assert result.unavailable_deals[0].problem == "MAN: Search failed: Unexpected error: boom"
        assert result.cheapest is not None
        assert result.cheapest.destination.code == "PRG"
        assert result.priced_destination_count == 50

        page = _page(at)
        assert "Prague, Czechia — €300 total" in page
        assert "MAN: Search failed: Unexpected error: boom" in page
        assert any("Destinations without a complete price (1)" in expander.label for expander in at.expander)
        # Failed scans are not cached: pressing the button again runs a fresh scan.
        queries_after_first = len(stub.queries)
        at.button(key="find_holidays_button").click().run()
        assert len(stub.queries) == queries_after_first + 102

    def test_same_starting_cities_are_rejected(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.selectbox(key="origin_b").select("AMS").run()
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        assert stub.queries == []
        assert any(
            "Starting city A and starting city B must be different." in error.value for error in at.error
        )
        assert "holiday_bundle" not in at.session_state

    def test_every_destination_failing_shows_plain_message(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.selectbox(key="holiday_scope").select(HolidayScope.QUICK).run()

        def failing_search(query: SearchQuery) -> list[FlightOption]:
            with stub._lock:
                stub.queries.append(query)
            raise RuntimeError("service unavailable")

        stub.search = failing_search  # type: ignore[method-assign]
        at.button(key="find_holidays_button").click().run()

        assert not at.exception
        result, _ = at.session_state["holiday_bundle"]
        assert result.ranked_deals == ()
        assert result.priced_destination_count == 0
        assert result.destination_count == 22
        page = _page(at)
        assert "None of the 22 destinations returned a complete price for these dates." in page
        assert any("Destinations without a complete price (22)" in expander.label for expander in at.expander)
        assert len(at.dataframe) == 0


class TestCompareMode:
    def test_switching_modes_shows_the_compare_form(self, stub: StubSearcher) -> None:
        at = _compare_app()

        assert at.radio(key="mode").value == MODE_COMPARE
        assert at.selectbox(key="destination").value == "JFK"
        assert at.radio(key="trip_type").value == "Round trip"
        assert len(at.button) == 1
        assert at.button[0].label == "Compare flights"
        assert stub.queries == []

    def test_full_round_trip_flow(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.button(key="compare_button").click().run()

        assert not at.exception
        assert len(stub.queries) == 2
        assert {query.origin for query in stub.queries} == {"AMS", "MAN"}
        assert all(query.destination == "JFK" for query in stub.queries)
        assert all(query.params.is_round_trip for query in stub.queries)
        assert all(query.destination_airports is None for query in stub.queries)

        report, _ = at.session_state["report_bundle"]
        assert report.route_a.cheapest_price == 200.0
        assert report.route_b.cheapest_price == 300.0
        assert report.cheaper is report.route_a
        assert report.price_difference == 100.0
        assert report.trip_total == 500.0

        page = _page(at)
        assert "The verdict" in page
        assert "Amsterdam Airport Schiphol (AMS) is cheaper by €100 (33%)" in page
        assert "Combined trip total if both fly: €500 (€200 + €300)." in page
        assert (
            "Meet-up timing: be at the airport 2h apart (AMS earlier) · arrive at the destination 2h apart "
            "(AMS earlier) · return flights leave 2h apart (AMS earlier)."
        ) in page
        assert "at airport 07:00" in page  # AMS card: 09:00 departure
        assert "at airport 09:00" in page  # MAN card: 11:00 departure
        assert "fr-card--winner" in page
        assert len(at.dataframe) == 2  # one options table per starting city in the tabs
        assert list(at.dataframe[0].value.columns) == [
            "#",
            "Price",
            "Airlines",
            "Outbound",
            "Outbound details",
            "Return",
            "Return details",
        ]

    def test_one_way_flow(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.radio(key="trip_type").set_value("One-way").run()
        at.button(key="compare_button").click().run()

        assert not at.exception
        assert len(stub.queries) == 2
        assert all(not query.params.is_round_trip for query in stub.queries)
        report, _ = at.session_state["report_bundle"]
        assert report.route_a.options[0].is_round_trip is False
        page = _page(at)
        assert "One-way" in page
        assert "Cheapest one-way ticket" in page
        assert "Combined trip total if both fly: €500 (€200 + €300)." in page
        assert (
            "Meet-up timing: be at the airport 2h apart (AMS earlier) · arrive at the destination 2h apart "
            "(AMS earlier)."
        ) in page
        assert "return flights leave" not in page

    def test_changed_inputs_mark_the_report_as_stale(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.button(key="compare_button").click().run()
        assert "You changed the search inputs" not in _page(at)

        at.selectbox(key="destination").select("BOS").run()

        page = _page(at)
        assert "You changed the search inputs" in page
        assert "The verdict" in page  # the old report is still visible
        assert len(stub.queries) == 2  # no new search was triggered

        at.button(key="compare_button").click().run()
        assert len(stub.queries) == 4
        assert {query.destination for query in stub.queries[-2:]} == {"BOS"}
        assert "You changed the search inputs" not in _page(at)

    def test_cabin_stops_adults_currency_and_limit_are_passed_to_the_search(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.selectbox(key="cabin").select(CabinClass.BUSINESS).run()
        at.selectbox(key="max_stops").select(StopFilter.NON_STOP).run()
        at.number_input(key="adults").set_value(2).run()
        at.selectbox(key="currency").select("USD").run()
        at.number_input(key="limit").set_value(3).run()
        at.button(key="compare_button").click().run()

        assert not at.exception
        assert len(stub.queries) == 2
        for query in stub.queries:
            assert query.params.cabin is CabinClass.BUSINESS
            assert query.params.max_stops is StopFilter.NON_STOP
            assert query.params.adults == 2
            assert query.params.currency == "USD"
            assert query.params.limit == 3

    def test_identical_inputs_are_served_from_cache(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.button(key="compare_button").click().run()
        assert len(stub.queries) == 2

        at.button(key="compare_button").click().run()
        assert not at.exception
        assert len(stub.queries) == 2  # second click reused the cached report

    def test_failing_search_for_one_origin_is_shown_on_its_card(self, stub: StubSearcher) -> None:
        stub.failures[("MAN", "JFK")] = RuntimeError("service unavailable")
        at = _compare_app()
        at.button(key="compare_button").click().run()

        assert not at.exception
        page = _page(at)
        assert "Unexpected error: service unavailable" in page
        assert "No results for MAN" in page
        report, _ = at.session_state["report_bundle"]
        assert report.route_b.error == "Unexpected error: service unavailable"
        assert report.is_comparable is False

    def test_validation_rejects_the_same_origin_for_both_cities(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.selectbox(key="origin_b").select("AMS").run()
        at.button(key="compare_button").click().run()

        assert not at.exception
        assert stub.queries == []
        assert any("Starting city A and starting city B must be different." in error.value for error in at.error)
        assert not any("The verdict" in markdown.value for markdown in at.markdown)

    def test_validation_rejects_destination_equal_to_origin(self, stub: StubSearcher) -> None:
        at = _compare_app()
        at.selectbox(key="destination").select("AMS").run()
        at.button(key="compare_button").click().run()

        assert stub.queries == []
        assert any(
            "The destination must be different from both starting cities." in error.value for error in at.error
        )

    def test_return_date_is_pushed_forward_when_departure_passes_it(self, stub: StubSearcher) -> None:
        at = _compare_app()
        depart = datetime(2027, 6, 10).date()
        at.date_input(key="depart_date").set_value(depart).run()
        assert at.date_input(key="return_date").value > depart
        at.button(key="compare_button").click().run()
        assert len(stub.queries) == 2
        assert all(
            query.params.return_date is not None and query.params.return_date > depart for query in stub.queries
        )

    def test_switching_modes_keeps_each_report(self, stub: StubSearcher) -> None:
        at = _app().run()
        at.button(key="find_holidays_button").click().run()
        queries_after_holiday = len(stub.queries)
        assert "The cheapest holiday" in _page(at)

        at.radio(key="mode").set_value(MODE_COMPARE).run()
        assert "The cheapest holiday" not in _page(at)
        at.button(key="compare_button").click().run()
        assert "The verdict" in _page(at)
        queries_after_compare = len(stub.queries)
        assert queries_after_compare == queries_after_holiday + 2

        at.radio(key="mode").set_value(MODE_HOLIDAY).run()
        page = _page(at)
        assert "The cheapest holiday" in page
        assert "Cheap holidays for AMS + MAN" in page
        assert len(stub.queries) == queries_after_compare  # both reports came from session state
