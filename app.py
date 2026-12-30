"""Mansterdam Flight Checker — a browser app for cheap meet-up flights.

Two modes:

* **Find a cheap holiday** — pick two starting cities and a go and return date.
  The app prices every destination in a curated European catalogue as a round
  trip from both cities and ranks them by the *combined* trip price (fare from
  city A + fare from city B).
* **Compare two cities** — pick one destination and two starting cities and get
  a detailed comparison for fixed dates, including which city is cheaper and
  the combined trip total.

Both modes are powered by Google Flights through the ``flights`` Python
package. Run with:  streamlit run app.py
"""

from __future__ import annotations

import html
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from flight_report import cards
from flight_report.catalog import airport_codes, get_airport
from flight_report.holidays import (
    HolidayScope,
    destinations_for_scope,
    scope_time_estimate,
)
from flight_report.models import (
    AirportInfo,
    CabinClass,
    ComparisonReport,
    HolidayDeal,
    HolidaySearchResult,
    RouteSummary,
    StopFilter,
    TripParams,
)
from flight_report.report import (
    describe_holiday_params,
    describe_trip,
    format_datetime,
    format_money,
    holiday_filename,
    holiday_rows,
    option_table_rows,
    render_holiday_markdown,
    render_markdown,
    report_filename,
    route_problem,
)
from flight_report.service import compare_routes, search_holiday_deals

APP_TITLE = "Mansterdam Flight Checker"

MODE_HOLIDAY = "Find a cheap holiday"
MODE_COMPARE = "Compare two cities"

DEFAULT_ORIGIN_A = "AMS"
DEFAULT_ORIGIN_B = "MAN"
DEFAULT_DESTINATION = "JFK"
DEFAULT_LEAD_DAYS = 45
DEFAULT_TRIP_DAYS = 7
CACHE_TTL_SECONDS = 15 * 60
#: How many cheapest options per city the detailed comparison shows.
DETAIL_OPTIONS = 5
#: How many destinations the holiday bar chart shows.
CHART_DESTINATIONS = 10

CURRENCY_NAMES: dict[str, str] = {
    "EUR": "Euro",
    "USD": "US dollar",
    "GBP": "British pound",
    "CHF": "Swiss franc",
    "SEK": "Swedish krona",
    "NOK": "Norwegian krone",
    "DKK": "Danish krone",
    "PLN": "Polish zloty",
    "CZK": "Czech koruna",
    "CAD": "Canadian dollar",
    "AUD": "Australian dollar",
    "NZD": "New Zealand dollar",
    "JPY": "Japanese yen",
    "CNY": "Chinese yuan",
    "INR": "Indian rupee",
    "BRL": "Brazilian real",
    "MXN": "Mexican peso",
    "ZAR": "South African rand",
    "TRY": "Turkish lira",
    "AED": "UAE dirham",
    "SGD": "Singapore dollar",
    "HKD": "Hong Kong dollar",
}


@dataclass(frozen=True)
class _HolidayInputs:
    origin_a: str | None
    origin_b: str | None
    scope: HolidayScope
    params: TripParams


@dataclass(frozen=True)
class _CompareInputs:
    origin_a: str | None
    origin_b: str | None
    destination: str | None
    params: TripParams


# ---------------------------------------------------------------------------
# Cached data access
# ---------------------------------------------------------------------------


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def cached_comparison(
    origin_a_code: str,
    origin_b_code: str,
    destination: AirportInfo,
    params: TripParams,
    destination_airports: tuple[str, ...] = (),
) -> ComparisonReport:
    """Run (or reuse) a detailed comparison for one destination.

    Results are cached for 15 minutes so switching destinations or re-running
    the page does not hammer Google Flights again.
    """
    origin_a = get_airport(origin_a_code)
    origin_b = get_airport(origin_b_code)
    if origin_a is None or origin_b is None:
        raise ValueError("Unknown airport code")
    return compare_routes(
        origin_a,
        origin_b,
        destination,
        params,
        destination_airports=destination_airports or None,
    )


# The holiday scan reports progress to on-page elements while it runs, so it
# cannot live inside ``@st.cache_data`` (Streamlit forbids calling elements
# created outside a cached function from inside it). Its results are cached in
# session state instead, keyed by the search signature.
HOLIDAY_CACHE_KEY = "holiday_scan_cache"


def _holiday_cache_get(signature: tuple) -> HolidaySearchResult | None:
    """Return a cached holiday scan for ``signature`` if it is still fresh."""
    cache: dict = st.session_state.get(HOLIDAY_CACHE_KEY) or {}
    entry = cache.get(signature)
    if entry is None:
        return None
    stored_at, result = entry
    if time.monotonic() - stored_at > CACHE_TTL_SECONDS:
        cache = dict(cache)
        cache.pop(signature, None)
        st.session_state[HOLIDAY_CACHE_KEY] = cache
        return None
    return result


def _holiday_cache_put(signature: tuple, result: HolidaySearchResult) -> None:
    """Remember a successful holiday scan for 15 minutes."""
    now = time.monotonic()
    cache: dict = st.session_state.get(HOLIDAY_CACHE_KEY) or {}
    fresh = {
        key: value for key, value in cache.items() if now - value[0] <= CACHE_TTL_SECONDS
    }
    fresh[signature] = (now, result)
    st.session_state[HOLIDAY_CACHE_KEY] = fresh


# ---------------------------------------------------------------------------
# Small UI helpers
# ---------------------------------------------------------------------------


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _airport_label(code: str) -> str:
    airport = get_airport(code)
    return airport.label if airport is not None else code


def _currency_label(code: str) -> str:
    return f"{code} — {CURRENCY_NAMES.get(code, code)}"


def _scope_label(scope: HolidayScope) -> str:
    return f"{scope.label} — {len(destinations_for_scope(scope))} destinations"


def _first_valid(preferred: str, codes: Sequence[str], fallback: str) -> str:
    if preferred in codes:
        return preferred
    if fallback in codes:
        return fallback
    return codes[0]


def _init_state(codes: Sequence[str], today: date) -> None:
    """Seed default values in session state before the widgets are created."""
    state = st.session_state
    if state.get("mode") not in (MODE_HOLIDAY, MODE_COMPARE):
        state["mode"] = MODE_HOLIDAY
    if state.get("origin_a") not in codes:
        state["origin_a"] = _first_valid(DEFAULT_ORIGIN_A, codes, "AMS")
    if state.get("origin_b") not in codes:
        state["origin_b"] = _first_valid(DEFAULT_ORIGIN_B, codes, "MAN")
    if state.get("destination") not in codes:
        state["destination"] = _first_valid(DEFAULT_DESTINATION, codes, "JFK")
    state.setdefault("trip_type", "Round trip")

    depart = state.get("depart_date")
    if not isinstance(depart, date) or depart < today:
        depart = today + timedelta(days=DEFAULT_LEAD_DAYS)
        state["depart_date"] = depart
    returns = state.get("return_date")
    if not isinstance(returns, date) or returns < depart:
        state["return_date"] = depart + timedelta(days=DEFAULT_TRIP_DAYS)

    if state.get("cabin") not in list(CabinClass):
        state["cabin"] = CabinClass.ECONOMY
    if state.get("max_stops") not in list(StopFilter):
        state["max_stops"] = StopFilter.ANY
    if state.get("currency") not in CURRENCY_NAMES:
        state["currency"] = "EUR"
    if state.get("holiday_scope") not in list(HolidayScope):
        state["holiday_scope"] = HolidayScope.STANDARD
    if not isinstance(state.get("adults"), int) or not 1 <= state["adults"] <= 9:
        state["adults"] = 1
    if not isinstance(state.get("limit"), int) or not 1 <= state["limit"] <= 10:
        state["limit"] = 5


def _validate_holiday(inputs: _HolidayInputs, today: date) -> list[str]:
    problems: list[str] = []
    if not inputs.origin_a or not inputs.origin_b:
        problems.append("Choose both starting cities.")
    elif inputs.origin_a == inputs.origin_b:
        problems.append("Starting city A and starting city B must be different.")
    if inputs.params.depart_date < today:
        problems.append("The go date cannot be in the past.")
    if inputs.params.return_date is not None and inputs.params.return_date < inputs.params.depart_date:
        problems.append("The return date cannot be before the go date.")
    return problems


def _validate_compare(inputs: _CompareInputs, today: date) -> list[str]:
    problems: list[str] = []
    if not inputs.origin_a or not inputs.origin_b or not inputs.destination:
        problems.append("Choose two starting cities and one destination.")
    if inputs.origin_a and inputs.origin_b and inputs.origin_a == inputs.origin_b:
        problems.append("Starting city A and starting city B must be different.")
    if inputs.destination and inputs.destination in (inputs.origin_a, inputs.origin_b):
        problems.append("The destination must be different from both starting cities.")
    if inputs.params.depart_date < today:
        problems.append("The departure date cannot be in the past.")
    if inputs.params.return_date is not None and inputs.params.return_date < inputs.params.depart_date:
        problems.append("The return date cannot be before the departure date.")
    return problems


# ---------------------------------------------------------------------------
# Shared report pieces
# ---------------------------------------------------------------------------


def _render_comparison_body(report: ComparisonReport) -> None:
    """Verdict, both city cards, comparison chart and option tables."""
    route_a, route_b = report.route_a, report.route_b
    st.markdown(cards.verdict_card_html(report), unsafe_allow_html=True)

    column_a, column_b = st.columns(2, gap="medium")
    column_a.markdown(cards.origin_card_html(route_a, report), unsafe_allow_html=True)
    column_b.markdown(cards.origin_card_html(route_b, report), unsafe_allow_html=True)

    chart_data = _comparison_chart_dataframe(report)
    if not chart_data.empty:
        st.markdown("#### Cheapest options, side by side")
        st.bar_chart(
            chart_data,
            x="Rank",
            y="Price",
            color="Starting city",
            stack=False,
            sort="Rank",
            x_label="Option rank (1 = cheapest)",
            y_label=f"Total price ({report.params.currency})",
            height=320,
        )

    st.markdown("#### All options in the report")
    tab_a, tab_b = st.tabs(
        [
            f"From {route_a.origin.code} · {route_a.origin.name}",
            f"From {route_b.origin.code} · {route_b.origin.name}",
        ]
    )
    with tab_a:
        _render_options_table(route_a, report.params.currency)
    with tab_b:
        _render_options_table(route_b, report.params.currency)


def _comparison_chart_dataframe(report: ComparisonReport) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for summary in report.routes:
        for rank, option in enumerate(summary.options, start=1):
            if option.price is None:
                continue
            rows.append(
                {
                    "Rank": rank,
                    "Price": float(option.price),
                    "Starting city": f"From {summary.origin.code}",
                }
            )
    return pd.DataFrame(rows, columns=["Rank", "Price", "Starting city"])


def _render_options_table(summary: RouteSummary, currency: str) -> None:
    problem = route_problem(summary)
    if problem:
        if summary.error:
            st.error(problem)
        else:
            st.info(problem)
    if not summary.options:
        return

    rows = option_table_rows(summary.options, currency)
    frame = pd.DataFrame(rows)
    st.dataframe(
        frame,
        hide_index=True,
        width="stretch",
        height=min(38 * len(frame) + 40, 420),
        column_config={
            "#": st.column_config.TextColumn("#", width="small", help="Rank by total price"),
            "Price": st.column_config.TextColumn("Price", width="small"),
            "Airlines": st.column_config.TextColumn("Airlines", width="medium"),
            "Outbound": st.column_config.TextColumn("Outbound", width="medium"),
            "Outbound details": st.column_config.TextColumn("Outbound details", width="small"),
            "Return": st.column_config.TextColumn("Return", width="medium"),
            "Return details": st.column_config.TextColumn("Return details", width="small"),
        },
    )

    parts = []
    if summary.median_price is not None:
        parts.append(f"Median of these {summary.option_count} options: {format_money(summary.median_price, currency)}")
        parts.append(f"Average: {format_money(summary.average_price, currency)}")
        nonstop = summary.cheapest_nonstop
        parts.append(
            "Cheapest non-stop: " + (format_money(nonstop.price, currency) if nonstop is not None else "none found")
        )
    if summary.unpriced_count:
        parts.append(f"{summary.unpriced_count} option(s) without a price were skipped")
    if parts:
        st.caption(" · ".join(parts))


def render_report(report: ComparisonReport, *, stale: bool, title: str | None = None) -> None:
    """Draw the detailed comparison report for one destination."""
    route_a, route_b = report.route_a, report.route_b
    destination = report.destination
    heading = title or (
        f"{route_a.origin.name} ({route_a.origin.code}) or {route_b.origin.name} ({route_b.origin.code}) "
        f"→ {destination.name} ({destination.code})"
    )

    st.divider()
    st.markdown(
        '<div class="fr-hero" style="margin-bottom:0.7rem">'
        f'<h1 style="font-size:1.5rem">{_esc(heading)}</h1>'
        f"<p>{_esc(describe_trip(report.params))} · Generated "
        f"{_esc(format_datetime(report.generated_at))}</p>"
        "</div>",
        unsafe_allow_html=True,
    )
    if stale:
        st.markdown(
            '<div class="fr-stale">You changed the search inputs. The report below still reflects '
            "the previous search — press <b>Compare flights</b> to refresh it.</div>",
            unsafe_allow_html=True,
        )

    _render_comparison_body(report)

    st.download_button(
        "⬇️ Download this report as Markdown",
        data=render_markdown(report),
        file_name=report_filename(report),
        mime="text/markdown",
        key="download_report",
    )


# ---------------------------------------------------------------------------
# Holiday report rendering
# ---------------------------------------------------------------------------


def _holiday_chart_dataframe(result: HolidaySearchResult, top: int = CHART_DESTINATIONS) -> pd.DataFrame:
    """Top destinations as stacked bars: one row per starting city, per destination.

    ``Total`` repeats the combined price on both rows of a destination so the
    chart can sort destinations by total price (cheapest at the top).
    """
    ranked = result.ranked_deals[:top]
    rows: list[dict[str, object]] = []
    for deal in ranked:
        label = deal.destination.name
        total = float(deal.total_price or 0.0)
        for origin_code, price in (
            (result.origin_a.code, deal.cheapest_a),
            (result.origin_b.code, deal.cheapest_b),
        ):
            rows.append(
                {
                    "Destination": label,
                    "Fare from": origin_code,
                    "Price": float(price or 0.0),
                    "Total": total,
                }
            )
    return pd.DataFrame(rows, columns=["Destination", "Fare from", "Price", "Total"])


def _live_progress_html(partial: HolidaySearchResult, done: int, total: int) -> str:
    """The 'cheapest so far' line shown while the holiday scan is running."""
    currency = partial.params.currency
    top = partial.ranked_deals[:3]
    if not top:
        return f'<div class="fr-live">Pricing flights… {done} of {total} lookups done.</div>'
    items = " · ".join(
        f"<b>{_esc(deal.destination.name)}</b> {_esc(format_money(deal.total_price, currency))}" for deal in top
    )
    return f'<div class="fr-live">Priced {done} of {total} lookups · cheapest so far: {items}</div>'


def _render_destination_details(result: HolidaySearchResult, deal: HolidayDeal) -> None:
    """Drill-down: the detailed comparison report for one chosen destination."""
    destination = deal.destination
    detail_params = replace(result.params, limit=DETAIL_OPTIONS)
    destination_info = AirportInfo(code=destination.code, name=destination.name)
    try:
        with st.spinner(f"Loading the cheapest flights to {destination.name}…"):
            detail = cached_comparison(
                result.origin_a.code,
                result.origin_b.code,
                destination_info,
                detail_params,
                destination.airports,
            )
    except Exception as exc:  # noqa: BLE001 - show failures in the UI instead of crashing
        st.error(f"Could not load the flight details for {destination.name}: {exc}")
        return
    title = (
        f"Flight details: {result.origin_a.code} + {result.origin_b.code} → "
        f"{destination.name}, {destination.country}"
    )
    render_report(detail, stale=False, title=title)


def render_holiday_report(result: HolidaySearchResult, *, stale: bool) -> None:
    """Draw the holiday ranking, top deals, full table and destination explorer."""
    origin_a, origin_b = result.origin_a, result.origin_b
    currency = result.params.currency
    ranked = result.ranked_deals

    st.divider()
    st.markdown(
        '<div class="fr-hero" style="margin-bottom:0.7rem">'
        f'<h1 style="font-size:1.5rem">Cheap holidays for {_esc(origin_a.code)} + {_esc(origin_b.code)} '
        "→ anywhere in Europe</h1>"
        f"<p>{_esc(describe_holiday_params(result.params))} · "
        f"{result.priced_destination_count} of {result.destination_count} destinations priced up to "
        f"{_esc(format_money(result.highest_total, currency))} · Generated "
        f"{_esc(format_datetime(result.generated_at))}</p>"
        "</div>",
        unsafe_allow_html=True,
    )
    if stale:
        st.markdown(
            '<div class="fr-stale">You changed the search inputs. The ranking below still reflects '
            "the previous search — press <b>Find cheap holidays</b> to refresh it.</div>",
            unsafe_allow_html=True,
        )

    st.markdown(cards.holiday_verdict_card_html(result), unsafe_allow_html=True)

    if ranked:
        top = ranked[:3]
        columns = st.columns(len(top), gap="medium")
        for rank, (column, deal) in enumerate(zip(columns, top, strict=True), start=1):
            column.markdown(cards.deal_card_html(deal, result, rank), unsafe_allow_html=True)

        chart_data = _holiday_chart_dataframe(result)
        if not chart_data.empty:
            shown = int(chart_data["Destination"].nunique())
            st.markdown(f"#### Total trip price for the {shown} cheapest destinations")
            st.caption(
                "Each bar stacks the cheapest round-trip fare from each starting city; the full bar is "
                "the combined trip total."
            )
            st.bar_chart(
                chart_data,
                x="Destination",
                y="Price",
                color="Fare from",
                stack=True,
                horizontal=True,
                sort="Total",
                x_label="Destination",
                y_label=f"Total trip price ({currency})",
                height=max(260, 34 * shown + 90),
            )

        st.markdown("#### All destinations, cheapest first")
        st.caption(
            "Airport gap = difference between the times you need to be at each departure airport "
            "(2 hours before take-off) · Arrival gap = difference between the two landing times at the "
            "destination · Return gap = difference between the two return departure times from the destination."
        )
        rows = holiday_rows(result)
        frame = pd.DataFrame(rows)
        st.dataframe(
            frame,
            hide_index=True,
            width="stretch",
            height=min(38 * len(frame) + 40, 620),
        )

    unavailable = result.unavailable_deals
    if unavailable:
        with st.expander(f"Destinations without a complete price ({len(unavailable)})"):
            for deal in unavailable:
                st.markdown(f"- **{deal.destination.name}, {deal.destination.country}** — {deal.problem}")

    if not ranked:
        return

    st.download_button(
        "⬇️ Download the full holiday ranking as Markdown",
        data=render_holiday_markdown(result),
        file_name=holiday_filename(result),
        mime="text/markdown",
        key="download_holiday_report",
    )

    st.markdown("#### Explore a destination in detail")
    codes_in_rank = [deal.destination.code for deal in ranked]
    rank_by_code = {deal.destination.code: (rank, deal) for rank, deal in enumerate(ranked, start=1)}
    if st.session_state.get("holiday_choice") not in codes_in_rank:
        st.session_state["holiday_choice"] = codes_in_rank[0]

    def option_label(code: str) -> str:
        rank, deal = rank_by_code[code]
        return (
            f"#{rank} · {deal.destination.name}, {deal.destination.country} — "
            f"{format_money(deal.total_price, currency)} ({format_money(deal.cheapest_a, currency)} + "
            f"{format_money(deal.cheapest_b, currency)})"
        )

    choice = st.selectbox(
        "Destination to explore",
        options=codes_in_rank,
        index=None,
        key="holiday_choice",
        format_func=option_label,
        help="Pick any destination from the ranking to see the cheapest flights from both cities in detail.",
    )
    if choice:
        _, chosen_deal = rank_by_code[choice]
        _render_destination_details(result, chosen_deal)


# ---------------------------------------------------------------------------
# Input forms
# ---------------------------------------------------------------------------


def _holiday_form(codes: Sequence[str], today: date) -> tuple[_HolidayInputs, bool]:
    st.markdown("##### Where could you meet? Pick two starting cities and the dates you can travel")
    col_a, col_b, col_scope = st.columns(3)
    origin_a = col_a.selectbox(
        "Starting city A",
        options=codes,
        index=None,
        key="origin_a",
        format_func=_airport_label,
        placeholder="Type a city, airport or IATA code",
    )
    origin_b = col_b.selectbox(
        "Starting city B",
        options=codes,
        index=None,
        key="origin_b",
        format_func=_airport_label,
        placeholder="Type a city, airport or IATA code",
    )
    scope = col_scope.selectbox(
        "Destinations to check",
        options=list(HolidayScope),
        index=None,
        format_func=_scope_label,
        key="holiday_scope",
        help="How many European destinations to price from both starting cities. "
        "Quick is fastest; Thorough checks the most places.",
    )

    col_1, col_2, col_3, col_4 = st.columns(4)
    depart_date = col_1.date_input("Go date", min_value=today, key="depart_date")
    return_date = col_2.date_input("Return date", min_value=depart_date, key="return_date")
    adults = col_3.number_input(
        "Adults per traveller",
        min_value=1,
        max_value=9,
        step=1,
        key="adults",
        help="Each flight is priced for this many adults. Leave it at 1 when every traveller books one ticket.",
    )
    currency = col_4.selectbox(
        "Currency",
        options=list(CURRENCY_NAMES),
        index=None,
        format_func=_currency_label,
        key="currency",
    )

    col_5, col_6 = st.columns(2)
    cabin = col_5.selectbox(
        "Cabin class",
        options=list(CabinClass),
        index=None,
        format_func=lambda cabin_class: cabin_class.label,
        key="cabin",
    )
    max_stops = col_6.selectbox(
        "Stops",
        options=list(StopFilter),
        index=None,
        format_func=lambda stop_filter: stop_filter.label,
        key="max_stops",
    )

    destination_count = len(destinations_for_scope(scope))
    button_col, note_col = st.columns([0.24, 0.76], vertical_alignment="center")
    submitted = button_col.button(
        "Find cheap holidays", type="primary", width="stretch", key="find_holidays_button"
    )
    note_col.caption(
        f"Checks {destination_count} European destinations ({scope.description}) from both cities — about "
        f"{scope_time_estimate(scope)} seconds. The total for each destination is the cheapest fare from "
        "city A plus the cheapest fare from city B. Identical searches are cached for 15 minutes."
    )

    params = TripParams(
        depart_date=depart_date,
        return_date=return_date,
        adults=int(adults),
        cabin=cabin,
        max_stops=max_stops,
        currency=currency,
        limit=1,
    )
    return _HolidayInputs(origin_a, origin_b, scope, params), submitted


def _compare_form(codes: Sequence[str], today: date) -> tuple[_CompareInputs, bool]:
    st.markdown("##### Pick two starting cities, one destination and the dates")
    col_a, col_b, col_c = st.columns(3)
    origin_a = col_a.selectbox(
        "Starting city A",
        options=codes,
        index=None,
        key="origin_a",
        format_func=_airport_label,
        placeholder="Type a city, airport or IATA code",
    )
    origin_b = col_b.selectbox(
        "Starting city B",
        options=codes,
        index=None,
        key="origin_b",
        format_func=_airport_label,
        placeholder="Type a city, airport or IATA code",
    )
    destination = col_c.selectbox(
        "Destination",
        options=codes,
        index=None,
        key="destination",
        format_func=_airport_label,
        placeholder="Type a city, airport or IATA code",
    )

    col_1, col_2, col_3, col_4 = st.columns([1.15, 1, 1, 0.85])
    trip_type = col_1.radio(
        "Trip type",
        options=("Round trip", "One-way"),
        horizontal=True,
        key="trip_type",
    )
    depart_date = col_2.date_input("Departure", min_value=today, key="depart_date")
    return_date = col_3.date_input(
        "Return",
        min_value=depart_date,
        key="return_date",
        disabled=trip_type == "One-way",
        help="Ignored for one-way trips",
    )
    adults = col_4.number_input("Adults", min_value=1, max_value=9, step=1, key="adults")

    col_5, col_6, col_7, col_8 = st.columns([1.15, 1.15, 1, 0.85])
    cabin = col_5.selectbox(
        "Cabin class",
        options=list(CabinClass),
        index=None,
        format_func=lambda cabin_class: cabin_class.label,
        key="cabin",
    )
    max_stops = col_6.selectbox(
        "Stops",
        options=list(StopFilter),
        index=None,
        format_func=lambda stop_filter: stop_filter.label,
        key="max_stops",
    )
    currency = col_7.selectbox(
        "Currency",
        options=list(CURRENCY_NAMES),
        index=None,
        format_func=_currency_label,
        key="currency",
    )
    limit = col_8.number_input(
        "Options per city",
        min_value=1,
        max_value=10,
        step=1,
        key="limit",
        help="How many of the cheapest fares to analyse for each starting city. "
        "Round trips need extra requests per option, so higher numbers take longer.",
    )

    button_col, note_col = st.columns([0.24, 0.76], vertical_alignment="center")
    submitted = button_col.button("Compare flights", type="primary", width="stretch", key="compare_button")
    note_col.caption(
        "Live prices from Google Flights for one destination. A round-trip comparison takes roughly 3–15 "
        "seconds; identical searches are cached for 15 minutes."
    )

    params = TripParams(
        depart_date=depart_date,
        return_date=None if trip_type == "One-way" else return_date,
        adults=int(adults),
        cabin=cabin,
        max_stops=max_stops,
        currency=currency,
        limit=int(limit),
    )
    return _CompareInputs(origin_a, origin_b, destination, params), submitted


# ---------------------------------------------------------------------------
# Mode runners
# ---------------------------------------------------------------------------


def _run_holiday_mode(inputs: _HolidayInputs, submitted: bool, today: date) -> None:
    signature = (inputs.origin_a, inputs.origin_b, inputs.params, inputs.scope)

    if submitted:
        problems = _validate_holiday(inputs, today)
        if problems:
            for problem in problems:
                st.error(problem)
        else:
            assert inputs.origin_a and inputs.origin_b
            result = _holiday_cache_get(signature)
            if result is None:
                progress_bar = st.progress(0.0, text="Starting the search…")
                live = st.empty()

                def on_progress(done: int, total: int, partial: HolidaySearchResult) -> None:
                    progress_bar.progress(
                        done / total if total else 1.0, text=f"Priced {done} of {total} lookups…"
                    )
                    live.markdown(_live_progress_html(partial, done, total), unsafe_allow_html=True)

                try:
                    with st.spinner("Searching Google Flights for cheap holidays…"):
                        origin_a = get_airport(inputs.origin_a)
                        origin_b = get_airport(inputs.origin_b)
                        if origin_a is None or origin_b is None:
                            raise ValueError("Unknown airport code")
                        result = search_holiday_deals(
                            origin_a,
                            origin_b,
                            inputs.params,
                            destinations_for_scope(inputs.scope),
                            progress=on_progress,
                        )
                except Exception as exc:  # noqa: BLE001 - show failures in the UI instead of crashing
                    st.error(f"Could not search for holidays: {exc}")
                    result = None
                else:
                    if not result.has_errors:
                        # Scans with failed lookups are not cached, so a retry really retries.
                        _holiday_cache_put(signature, result)
                finally:
                    progress_bar.empty()
                    live.empty()

            if result is not None:
                st.session_state["holiday_bundle"] = (result, signature)
                if result.cheapest is not None:
                    st.session_state["holiday_choice"] = result.cheapest.destination.code

    bundle = st.session_state.get("holiday_bundle")
    if bundle is not None:
        result, stored_signature = bundle
        render_holiday_report(result, stale=stored_signature != signature)


def _run_compare_mode(inputs: _CompareInputs, submitted: bool, today: date) -> None:
    signature = (inputs.origin_a, inputs.origin_b, inputs.destination, inputs.params)

    if submitted:
        problems = _validate_compare(inputs, today)
        if problems:
            for problem in problems:
                st.error(problem)
        else:
            assert inputs.origin_a and inputs.origin_b and inputs.destination
            destination = get_airport(inputs.destination)
            if destination is None:
                st.error("Unknown airport code")
            else:
                with st.spinner("Searching Google Flights from both starting cities…"):
                    try:
                        report = cached_comparison(inputs.origin_a, inputs.origin_b, destination, inputs.params)
                    except Exception as exc:  # noqa: BLE001 - show failures in the UI instead of crashing
                        st.error(f"Could not build the report: {exc}")
                    else:
                        if any(route.error for route in report.routes):
                            # Don't let a transient failure sit in the 15-minute cache.
                            cached_comparison.clear()
                        st.session_state["report_bundle"] = (report, signature)

    bundle = st.session_state.get("report_bundle")
    if bundle is not None:
        report, stored_signature = bundle
        render_report(report, stale=stored_signature != signature)


def _render_how_it_works(mode: str) -> None:
    with st.expander("How this works"):
        if mode == MODE_HOLIDAY:
            thorough_count = len(destinations_for_scope(HolidayScope.THOROUGH))
            st.markdown(
                f"- This mode checks up to {thorough_count} European destinations. For every destination it "
                "asks Google Flights for the cheapest **round-trip** fare from city A and from city B for "
                "your exact go and return dates (same cabin class, stop filter and number of adults).\n"
                "- **Trip total = cheapest fare from city A + cheapest fare from city B.** For example, "
                "€200 from Amsterdam + €300 from Manchester = €500 for a holiday in Krakow.\n"
                "- Cities with several airports are searched across all of them (London covers Heathrow, "
                "Gatwick, Stansted, Luton, London City and Southend), so the price is the cheapest way to "
                "reach the city.\n"
                "- **Extra vs cheapest** shows how much more a destination costs than the cheapest one "
                "found. The **median** is the middle value of all destinations that returned a complete "
                "price and gives an idea of what a 'normal' trip costs on your dates.\n"
                "- **Meet-up timing:** the top-deal cards show when each traveller has to be at their "
                "departure airport (2 hours before take-off), when each lands at the destination, and when "
                "each return flight leaves. The gaps between those times are listed per destination in the "
                "table as **Airport gap**, **Arrival gap** and **Return gap**, so you can tell at a glance "
                "how well the two journeys line up.\n"
                "- Pick a destination under **Explore a destination in detail** to see the cheapest flights "
                "from both cities, the price breakdown and a full comparison report.\n"
                "- Prices are live snapshots from Google Flights and are not guaranteed until you book. "
                "Checked bags, seat selection and other extras are not included. This app is not affiliated "
                "with Google."
            )
        else:
            st.markdown(
                "- Both starting cities are searched for the **same destination, dates, cabin class, "
                "passenger count and stop filter**, so the fares are directly comparable.\n"
                "- The **verdict** shows which city is cheaper and by how much; the **combined trip total** "
                "is the price if both travellers fly (cheapest fare from A + cheapest fare from B), and the "
                "**meet-up timing** line shows how far apart your airport times and arrivals are.\n"
                "- Fares and flight details come from Google Flights through the "
                "[`flights`](https://pypi.org/project/flights/) Python package.\n"
                "- The **median**, **average** and **range** describe the cheapest options listed in the "
                "report, not every flight Google knows about. **Cheapest non-stop** is the lowest fare with "
                "no stops in either direction.\n"
                "- Prices are live snapshots: they can change between searches and are not guaranteed "
                "until you book. This app is not affiliated with Google."
            )


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, page_icon="✈️", layout="wide")
    st.markdown(cards.PAGE_CSS, unsafe_allow_html=True)
    st.markdown(cards.hero_html(), unsafe_allow_html=True)

    codes = airport_codes()
    today = date.today()
    _init_state(codes, today)

    with st.container(border=True):
        mode = st.radio(
            "Mode",
            options=(MODE_HOLIDAY, MODE_COMPARE),
            horizontal=True,
            key="mode",
            label_visibility="collapsed",
        )
        if mode == MODE_HOLIDAY:
            holiday_inputs, holiday_submitted = _holiday_form(codes, today)
        else:
            compare_inputs, compare_submitted = _compare_form(codes, today)

    if mode == MODE_HOLIDAY:
        _run_holiday_mode(holiday_inputs, holiday_submitted, today)
    else:
        _run_compare_mode(compare_inputs, compare_submitted, today)

    _render_how_it_works(mode)


if __name__ == "__main__":
    main()
