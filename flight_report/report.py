"""Formatting helpers and the text/Markdown version of the comparison report."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import date, datetime

from .models import (
    ComparisonReport,
    FlightOption,
    HolidayDeal,
    HolidaySearchResult,
    Leg,
    RouteSummary,
    TripParams,
)
from .timing import MeetupTiming, airport_arrival_time

# Prefix symbols for the currencies Google Flights supports. Anything not
# listed here is rendered as "1,234 XYZ".
_CURRENCY_SYMBOLS: dict[str, str] = {
    "ARS": "AR$",
    "AUD": "A$",
    "BRL": "R$",
    "CAD": "C$",
    "CHF": "CHF ",
    "CLP": "CLP$",
    "CNY": "CN¥",
    "COP": "COL$",
    "EGP": "E£",
    "EUR": "€",
    "GBP": "£",
    "HKD": "HK$",
    "IDR": "Rp",
    "ILS": "₪",
    "INR": "₹",
    "JPY": "¥",
    "KRW": "₩",
    "MXN": "MX$",
    "MYR": "RM",
    "NGN": "₦",
    "NZD": "NZ$",
    "PEN": "S/",
    "PHP": "₱",
    "QAR": "QAR ",
    "SAR": "SAR ",
    "SGD": "S$",
    "THB": "฿",
    "TRY": "₺",
    "TWD": "NT$",
    "UAH": "₴",
    "USD": "$",
    "VND": "₫",
    "ZAR": "R",
}

_EM_DASH = "—"


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def format_money(amount: float | int | None, currency: str = "EUR") -> str:
    """Format a fare, e.g. ``€414`` or ``$1,250.50``."""
    if amount is None:
        return _EM_DASH
    currency = (currency or "EUR").upper()
    number = float(amount)
    body = f"{number:,.0f}" if number.is_integer() else f"{number:,.2f}"
    symbol = _CURRENCY_SYMBOLS.get(currency)
    if symbol is None:
        return f"{body} {currency}"
    if symbol.endswith(" "):
        # Currency-code style prefix such as "CHF " or "QAR ".
        return f"{symbol}{body}"
    if len(symbol) > 1 and symbol.isalpha():
        # Word-style prefix such as "RM" or "Rp".
        return f"{symbol} {body}"
    return f"{symbol}{body}"


def format_duration(minutes: int | None) -> str:
    """Format a number of minutes as ``7h 05m`` / ``45m``."""
    if minutes is None:
        return _EM_DASH
    minutes = int(minutes)
    hours, mins = divmod(minutes, 60)
    if hours and mins:
        return f"{hours}h {mins:02d}m"
    if hours:
        return f"{hours}h"
    return f"{mins}m"


def format_date(value: date, *, weekday: bool = False) -> str:
    """Format a date as ``7 Feb 2027`` (optionally ``Sun 7 Feb 2027``)."""
    text = f"{value.day} {value.strftime('%b %Y')}"
    return f"{value.strftime('%a')} {text}" if weekday else text


def format_time(value: datetime) -> str:
    return value.strftime("%H:%M")


def format_datetime(value: datetime) -> str:
    return f"{format_date(value.date())}, {value.strftime('%H:%M')}"


def format_percent(value: float) -> str:
    """Format a percentage with one decimal below 10% and none above (rounded half up)."""
    if value >= 9.95:
        return f"{math.floor(value + 0.5)}%"
    return f"{value:.1f}%"


def airport_clock(be_at_airport: datetime | None, departure: datetime | None) -> str:
    """Clock time to be at the airport, e.g. ``06:30`` or ``22:30 (day before)``."""
    if be_at_airport is None:
        return _EM_DASH
    text = format_time(be_at_airport)
    if departure is not None and be_at_airport.date() < departure.date():
        text += " (day before)"
    return text


def arrival_clock(arrival: datetime | None, departure: datetime | None) -> str:
    """Arrival clock time relative to the departure date, e.g. ``18:00`` or ``09:30 (+1)``."""
    if arrival is None:
        return _EM_DASH
    text = format_time(arrival)
    if departure is not None:
        day_shift = (arrival.date() - departure.date()).days
        if day_shift > 0:
            text += f" (+{day_shift})"
    return text


def describe_gap(minutes: int | None, earlier_code: str | None = None) -> str:
    """Format a time gap between two travellers, e.g. ``2h 30m apart · AMS earlier``."""
    if minutes is None:
        return _EM_DASH
    if minutes <= 0:
        return "Same time"
    text = f"{format_duration(minutes)} apart"
    if earlier_code:
        text += f" · {earlier_code} earlier"
    return text


def _timing_part(label: str, minutes: int | None, earlier_code: str | None) -> str | None:
    if minutes is None:
        return None
    if minutes <= 0:
        return f"{label}: same time"
    code = f" ({earlier_code} earlier)" if earlier_code else ""
    return f"{label} {format_duration(minutes)} apart{code}"


def meetup_timing_summary(timing: MeetupTiming | None) -> str | None:
    """One-line summary of both travellers' schedules, or ``None`` without timing data."""
    if timing is None:
        return None
    parts = [
        _timing_part("be at the airport", timing.airport_gap_minutes, timing.airport_earlier),
        _timing_part("arrive at the destination", timing.arrival_gap_minutes, timing.arrival_earlier),
        _timing_part("return flights leave", timing.return_gap_minutes, timing.return_earlier),
    ]
    present = [part for part in parts if part]
    return " · ".join(present) if present else None


def pluralize(count: int, singular: str, plural: str | None = None) -> str:
    return singular if count == 1 else (plural or f"{singular}s")


def describe_legs(legs: Sequence[Leg]) -> str:
    """Summarise a journey, e.g. ``AMS 13:40 → JFK 20:05 (+1)``."""
    if not legs:
        return _EM_DASH
    first, last = legs[0], legs[-1]
    day_shift = (last.arrival_time.date() - first.departure_time.date()).days
    suffix = f" (+{day_shift})" if day_shift > 0 else ""
    return (
        f"{first.departure_airport} {format_time(first.departure_time)} → "
        f"{last.arrival_airport} {format_time(last.arrival_time)}{suffix}"
    )


def describe_stops(legs: Sequence[Leg]) -> str:
    """Summarise the stop-overs of a journey, e.g. ``1 stop (LIS)``."""
    if not legs:
        return _EM_DASH
    stops = max(len(legs) - 1, 0)
    if stops == 0:
        return "Direct"
    codes = ", ".join(leg.arrival_airport for leg in legs[:-1])
    return f"{stops} {pluralize(stops, 'stop')} ({codes})"


def describe_trip(params: TripParams) -> str:
    """One-line summary of the search parameters."""
    if params.is_round_trip and params.return_date is not None:
        when = (
            f"Round trip · {format_date(params.depart_date, weekday=True)} → "
            f"{format_date(params.return_date, weekday=True)}"
        )
    else:
        when = f"One-way · {format_date(params.depart_date, weekday=True)}"
    parts = [
        when,
        f"{params.adults} {pluralize(params.adults, 'adult')}",
        params.cabin.label,
        params.max_stops.label,
        f"Prices in {params.currency}",
    ]
    return " · ".join(parts)


def trip_length_days(params: TripParams) -> int | None:
    if params.return_date is None:
        return None
    return (params.return_date - params.depart_date).days


# ---------------------------------------------------------------------------
# Derived text about a single route
# ---------------------------------------------------------------------------


def route_problem(summary: RouteSummary) -> str | None:
    """Return a human-readable reason when a route has no usable results."""
    return summary.problem_text


def option_table_rows(options: Sequence[FlightOption], currency: str) -> list[dict[str, str]]:
    """Turn flight options into display rows for a table (or Markdown table)."""
    round_trip = any(option.return_legs for option in options)
    rows: list[dict[str, str]] = []
    for rank, option in enumerate(options, start=1):
        row = {
            "#": str(rank),
            "Price": format_money(option.price, option.currency or currency),
            "Airlines": ", ".join(option.airlines) or _EM_DASH,
            "Outbound": describe_legs(option.legs),
            "Outbound details": f"{describe_stops(option.legs)} · {format_duration(option.outbound_duration_minutes)}",
        }
        if round_trip:
            row["Return"] = describe_legs(option.return_legs)
            row["Return details"] = (
                f"{describe_stops(option.return_legs)} · {format_duration(option.return_duration_minutes)}"
            )
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# The verdict
# ---------------------------------------------------------------------------


def verdict_text(report: ComparisonReport) -> str:
    """The headline answer: which starting city is cheaper and by how much."""
    route_a, route_b = report.route_a, report.route_b

    if report.is_comparable:
        cheapest_a = route_a.cheapest_price
        cheapest_b = route_b.cheapest_price
        assert cheapest_a is not None and cheapest_b is not None
        currency = route_a.currency
        if report.is_tie:
            return (
                f"Both {route_a.origin.long_name} and {route_b.origin.long_name} have the same "
                f"cheapest fare: {format_money(cheapest_a, currency)}."
            )
        cheaper = report.cheaper
        pricier = report.pricier
        assert cheaper is not None and pricier is not None
        cheaper_price = cheaper.cheapest_price
        pricier_price = pricier.cheapest_price
        assert cheaper_price is not None and pricier_price is not None
        difference = report.price_difference or 0.0
        percentage = report.price_difference_pct or 0.0
        return (
            f"{cheaper.origin.long_name} is cheaper than {pricier.origin.long_name}: "
            f"{format_money(cheaper_price, currency)} vs {format_money(pricier_price, currency)} "
            f"for the cheapest fares found — {format_money(difference, currency)} less "
            f"({format_percent(percentage)} saving)."
        )

    with_results = [route for route in report.routes if route.has_results]
    if not with_results:
        text = "No flights were found from either starting city for these dates and filters."
        for route in report.routes:
            if route.error:
                text += f" {route.origin.code}: {route.error}."
        return text

    found = with_results[0]
    missing = next(route for route in report.routes if not route.has_results)
    reason = route_problem(missing) or "no flights found"
    return (
        f"Only {found.origin.long_name} returned flights "
        f"(cheapest {format_money(found.cheapest_price, found.currency)}). "
        f"{missing.origin.long_name}: {reason}. A direct comparison is not possible."
    )


def overview_rows(summary: RouteSummary) -> list[tuple[str, str]]:
    """Label/value pairs describing one route's cheapest option and spread."""
    rows: list[tuple[str, str]] = []
    cheapest = summary.cheapest
    rows.append(
        (
            "Cheapest fare",
            format_money(summary.cheapest_price, summary.currency)
            if summary.cheapest_price is not None
            else _EM_DASH,
        )
    )
    problem = route_problem(summary)
    if cheapest is None:
        rows.append(("Status", problem or "No flights found"))
        return rows

    rows.append(("Airline(s), cheapest", ", ".join(cheapest.airlines) or _EM_DASH))
    rows.append(
        (
            "Outbound",
            f"{describe_legs(cheapest.legs)} · {describe_stops(cheapest.legs)} · "
            f"{format_duration(cheapest.outbound_duration_minutes)}",
        )
    )
    depart = cheapest.legs[0].departure_time
    rows.append(("Be at airport by", airport_clock(airport_arrival_time(depart), depart)))
    if cheapest.is_round_trip:
        rows.append(
            (
                "Return",
                f"{describe_legs(cheapest.return_legs)} · {describe_stops(cheapest.return_legs)} · "
                f"{format_duration(cheapest.return_duration_minutes)}",
            )
        )
    nonstop = summary.cheapest_nonstop
    rows.append(
        (
            "Cheapest non-stop",
            format_money(nonstop.price, summary.currency) if nonstop is not None else "Not available",
        )
    )
    # Keep these labels independent of the option count so the "At a glance"
    # table can align both routes by label even when one has fewer options.
    median = summary.median_price
    average = summary.average_price
    rows.append(
        (
            "Median of options listed",
            format_money(median, summary.currency) if median is not None else _EM_DASH,
        )
    )
    rows.append(
        (
            "Average of options listed",
            format_money(average, summary.currency) if average is not None else _EM_DASH,
        )
    )
    rows.append(
        (
            "Range of options listed",
            f"{format_money(summary.lowest_price, summary.currency)} – "
            f"{format_money(summary.highest_price, summary.currency)}",
        )
    )
    rows.append(("Options listed", str(summary.option_count)))
    if summary.unpriced_count:
        rows.append(("Flights without a price", str(summary.unpriced_count)))
    return rows


# ---------------------------------------------------------------------------
# Markdown export
# ---------------------------------------------------------------------------


def _md(text: object) -> str:
    """Escape text for use inside a Markdown table cell."""
    return str(text).replace("|", "\\|").replace("\n", " ")


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> list[str]:
    lines = ["| " + " | ".join(_md(header) for header in headers) + " |"]
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append("| " + " | ".join(_md(cell) for cell in row) + " |")
    return lines


def render_markdown(report: ComparisonReport) -> str:
    """Render the full report as Markdown (used for the download button)."""
    route_a, route_b = report.route_a, report.route_b
    params = report.params
    lines: list[str] = []

    lines.append(
        f"# Flight price comparison: {route_a.origin.code} or {route_b.origin.code} "
        f"→ {route_a.destination.code}"
    )
    lines.append("")
    lines.append(f"**Verdict:** {verdict_text(report)}")
    lines.append("")

    # --- At a glance -------------------------------------------------------
    lines.append("## At a glance")
    lines.append("")
    rows_a = overview_rows(route_a)
    rows_b = overview_rows(route_b)
    labels: list[str] = []
    for label, _ in [*rows_a, *rows_b]:
        if label not in labels:
            labels.append(label)
    map_a = dict(rows_a)
    map_b = dict(rows_b)
    table_rows = [[label, map_a.get(label, _EM_DASH), map_b.get(label, _EM_DASH)] for label in labels]
    lines.extend(
        _md_table(["", route_a.origin.long_name, route_b.origin.long_name], table_rows)
    )
    lines.append("")
    if (
        report.trip_total is not None
        and route_a.cheapest_price is not None
        and route_b.cheapest_price is not None
    ):
        currency = report.params.currency
        lines.append(
            f"**Combined trip total if both travellers fly:** {format_money(report.trip_total, currency)} "
            f"({format_money(route_a.cheapest_price, currency)} from {route_a.origin.code} + "
            f"{format_money(route_b.cheapest_price, currency)} from {route_b.origin.code})."
        )
        lines.append("")
    timing_summary = meetup_timing_summary(report.timing)
    if timing_summary:
        lines.append(
            f"**Meet-up timing:** {timing_summary}. A gap is shown as the difference between the two "
            "travellers' times; “earlier” says which traveller is first. “Be at the airport” assumes "
            "arriving 2 hours before departure."
        )
        lines.append("")

    # --- Trip details ------------------------------------------------------
    lines.append("## Trip details")
    lines.append("")
    days = trip_length_days(params)
    lines.append(f"- **Starting cities:** {route_a.origin.long_name} and {route_b.origin.long_name}")
    lines.append(f"- **Destination:** {route_a.destination.long_name}")
    if params.is_round_trip and params.return_date is not None:
        lines.append(
            f"- **Dates:** {format_date(params.depart_date, weekday=True)} → "
            f"{format_date(params.return_date, weekday=True)} "
            f"({days} {pluralize(days or 0, 'day')}, round trip)"
        )
    else:
        lines.append(f"- **Date:** {format_date(params.depart_date, weekday=True)} (one-way)")
    lines.append(f"- **Travellers:** {params.adults} {pluralize(params.adults, 'adult')}")
    lines.append(f"- **Cabin class:** {params.cabin.label}")
    lines.append(f"- **Stops:** {params.max_stops.label}")
    lines.append(f"- **Display currency:** {params.currency}")
    lines.append(f"- **Options analysed per starting city:** up to {params.limit}")
    lines.append(f"- **Report generated:** {format_datetime(report.generated_at)}")
    lines.append("")

    # --- Options per origin -------------------------------------------------
    for summary in report.routes:
        lines.append(f"## Cheapest options from {summary.origin.long_name}")
        lines.append("")
        rows = option_table_rows(summary.options, summary.currency)
        if not rows:
            lines.append(f"_{route_problem(summary) or 'No flights found'}._")
            lines.append("")
            continue
        headers = list(rows[0].keys())
        lines.extend(_md_table(headers, [[row[key] for key in headers] for row in rows]))
        lines.append("")

    # --- Notes --------------------------------------------------------------
    lines.append("## Notes")
    lines.append("")
    lines.append(
        f"- Fares come from Google Flights and were retrieved on "
        f"{format_datetime(report.generated_at)} via the `flights` Python package."
    )
    lines.append(
        "- Prices change frequently and are only guaranteed once a ticket is booked. "
        "Checked bags, seat selection and other extras are not included."
    )
    lines.append(
        f"- Prices are shown in {params.currency}, the requested display currency; Google "
        "Flights converts them from its local currency."
    )
    if params.is_round_trip:
        lines.append(
            "- A round-trip fare is the total price of the outbound and return flights "
            "combined, for the selected number of travellers."
        )
    lines.append(
        f"- Up to {params.limit} cheapest options are listed per starting city, ranked by total price."
    )
    lines.append("")
    return "\n".join(lines)


def report_filename(report: ComparisonReport) -> str:
    """A safe file name for the Markdown download."""
    route_a, route_b = report.route_a, report.route_b
    params = report.params
    parts = [
        "flight-comparison",
        route_a.origin.code,
        route_b.origin.code,
        route_a.destination.code,
        params.depart_date.isoformat(),
    ]
    if params.return_date is not None:
        parts.append(params.return_date.isoformat())
    return "-".join(parts) + ".md"


# ---------------------------------------------------------------------------
# Holiday finder: many destinations, combined total (fare A + fare B)
# ---------------------------------------------------------------------------


def describe_holiday_params(params: TripParams) -> str:
    """One-line summary for a holiday search (nights spelled out)."""
    if params.is_round_trip and params.return_date is not None:
        nights = (params.return_date - params.depart_date).days
        when = (
            f"Round trip · {format_date(params.depart_date, weekday=True)} → "
            f"{format_date(params.return_date, weekday=True)} ({nights} {pluralize(nights, 'night')})"
        )
    else:
        when = f"One-way · {format_date(params.depart_date, weekday=True)}"
    parts = [
        when,
        f"{params.adults} {pluralize(params.adults, 'adult')} per traveller",
        params.cabin.label,
        params.max_stops.label,
        f"Prices in {params.currency}",
    ]
    return " · ".join(parts)


def holiday_verdict_text(result: HolidaySearchResult) -> str:
    """The headline answer: the cheapest holiday and how it compares."""
    currency = result.params.currency
    cheapest = result.cheapest

    if cheapest is None:
        if not result.deals:
            return "There were no destinations left to search for these starting cities."
        if result.destination_count == 1:
            return (
                f"The only destination checked ({result.deals[0].destination.label}) returned no complete "
                "price for these dates. Try different dates, another starting airport, or a wider search scope."
            )
        return (
            f"None of the {result.destination_count} destinations returned a complete price for these "
            "dates. Try different dates, another starting airport, or a wider search scope."
        )

    total = cheapest.total_price or 0.0
    price_a = cheapest.cheapest_a or 0.0
    price_b = cheapest.cheapest_b or 0.0
    text = (
        f"Cheapest holiday: {cheapest.destination.name}, {cheapest.destination.country} — "
        f"{format_money(total, currency)} total ({format_money(price_a, currency)} from "
        f"{result.origin_a.code} + {format_money(price_b, currency)} from {result.origin_b.code})."
    )
    median = result.median_total
    count = result.priced_destination_count
    if median is not None and count > 1 and median > 0:
        below = (median - total) / median * 100.0
        if below >= 0.05:
            text += (
                f" That is {format_percent(below)} below the median of {format_money(median, currency)} "
                f"across the {count} destinations checked."
            )
    return text


def holiday_rows(result: HolidaySearchResult) -> list[dict[str, str]]:
    """Ranked display rows for the holiday table (one row per priced destination)."""
    currency = result.params.currency
    ranked = result.ranked_deals
    if not ranked:
        return []

    cheapest_total = ranked[0].total_price or 0.0
    rows: list[dict[str, str]] = []
    for rank, deal in enumerate(ranked, start=1):
        option_a = deal.trip_a.cheapest
        option_b = deal.trip_b.cheapest
        airlines = (
            f"{result.origin_a.code}: {', '.join(option_a.airlines) if option_a else _EM_DASH} · "
            f"{result.origin_b.code}: {', '.join(option_b.airlines) if option_b else _EM_DASH}"
        )
        total = deal.total_price or 0.0
        extra = total - cheapest_total
        timing = deal.timing
        rows.append(
            {
                "#": str(rank),
                "Destination": deal.destination.label,
                "Total": format_money(total, currency),
                f"From {result.origin_a.code}": format_money(deal.cheapest_a, currency),
                f"From {result.origin_b.code}": format_money(deal.cheapest_b, currency),
                "Extra vs cheapest": _EM_DASH if extra < 0.005 else f"+{format_money(extra, currency)}",
                "Airport gap": describe_gap(timing.airport_gap_minutes, timing.airport_earlier)
                if timing
                else _EM_DASH,
                "Arrival gap": describe_gap(timing.arrival_gap_minutes, timing.arrival_earlier)
                if timing
                else _EM_DASH,
                "Return gap": describe_gap(timing.return_gap_minutes, timing.return_earlier)
                if timing
                else _EM_DASH,
                "Airlines": airlines,
            }
        )
    return rows


def holiday_itinerary_lines(deal: HolidayDeal, result: HolidaySearchResult) -> list[str]:
    """Markdown bullets for each city's cheapest itinerary plus the meet-up timing."""
    lines: list[str] = []
    for summary in (deal.trip_a, deal.trip_b):
        option = summary.cheapest
        if option is None:
            lines.append(f"- **From {summary.origin.long_name}:** _no priced flight found_")
            continue
        depart = option.legs[0].departure_time
        be_at = airport_clock(airport_arrival_time(depart), depart)
        outbound = (
            f"{describe_legs(option.legs)} · {', '.join(option.outbound_airlines)} · "
            f"{describe_stops(option.legs)} · {format_duration(option.outbound_duration_minutes)}"
        )
        text = (
            f"- **From {summary.origin.long_name}:** "
            f"{format_money(option.price, option.currency or summary.currency)} — "
            f"be at the airport {be_at} for the outbound {outbound}"
        )
        if option.return_legs:
            return_depart = option.return_legs[0].departure_time
            return_at = airport_clock(airport_arrival_time(return_depart), return_depart)
            inbound = (
                f"{describe_legs(option.return_legs)} · {', '.join(option.return_airlines)} · "
                f"{describe_stops(option.return_legs)} · {format_duration(option.return_duration_minutes)}"
            )
            text += f"; be at the airport {return_at} for the return {inbound}"
        lines.append(text)
    timing_summary = meetup_timing_summary(deal.timing)
    if timing_summary:
        lines.append(f"- **Meet-up timing:** {timing_summary}.")
    return lines


def render_holiday_markdown(result: HolidaySearchResult) -> str:
    """Render the full holiday ranking as Markdown (for the download button)."""
    params = result.params
    currency = params.currency
    lines: list[str] = []

    lines.append(f"# Cheap holiday ideas: {result.origin_a.code} + {result.origin_b.code} → Europe")
    lines.append("")
    lines.append(f"**Verdict:** {holiday_verdict_text(result)}")
    lines.append("")

    # --- Trip details ------------------------------------------------------
    lines.append("## Trip details")
    lines.append("")
    nights = trip_length_days(params)
    lines.append(
        f"- **Travellers:** one from {result.origin_a.long_name}, one from {result.origin_b.long_name}"
    )
    lines.append(f"- **Destination region:** Europe — {result.destination_count} destinations checked")
    if params.is_round_trip and params.return_date is not None:
        lines.append(
            f"- **Dates:** {format_date(params.depart_date, weekday=True)} → "
            f"{format_date(params.return_date, weekday=True)} ({nights} {pluralize(nights or 0, 'night')})"
        )
    else:
        lines.append(f"- **Date:** {format_date(params.depart_date, weekday=True)} (one-way)")
    lines.append(f"- **Adults per flight:** {params.adults}")
    lines.append(f"- **Cabin class:** {params.cabin.label}")
    lines.append(f"- **Stops:** {params.max_stops.label}")
    lines.append(f"- **Display currency:** {currency}")
    lines.append(f"- **Report generated:** {format_datetime(result.generated_at)}")
    lines.append("")

    # --- Ranking -----------------------------------------------------------
    ranked = result.ranked_deals
    lines.append(f"## Ranking — all {len(ranked)} destinations with a complete price")
    lines.append("")
    rows = holiday_rows(result)
    if rows:
        headers = list(rows[0].keys())
        lines.extend(_md_table(headers, [[row[key] for key in headers] for row in rows]))
    else:
        lines.append("_No destination returned a complete price for these dates._")
    lines.append("")

    # --- Top itineraries ---------------------------------------------------
    if ranked:
        lines.append("## Top itineraries")
        lines.append("")
        for rank, deal in enumerate(ranked[:3], start=1):
            total = deal.total_price or 0.0
            lines.append(f"### {rank}. {deal.destination.label} — {format_money(total, currency)} total")
            lines.append("")
            lines.extend(holiday_itinerary_lines(deal, result))
            lines.append("")

    # --- Unavailable -------------------------------------------------------
    unavailable = result.unavailable_deals
    if unavailable:
        lines.append(f"## Destinations without a complete price ({len(unavailable)})")
        lines.append("")
        for deal in unavailable:
            lines.append(f"- **{deal.destination.label}:** {deal.problem}")
        lines.append("")

    # --- Notes -------------------------------------------------------------
    lines.append("## Notes")
    lines.append("")
    lines.append(
        f"- The total price of a trip is the cheapest round-trip fare from {result.origin_a.code} "
        f"plus the cheapest round-trip fare from {result.origin_b.code}, for the same go and return "
        "dates and the same filters."
    )
    lines.append(
        f"- Each flight is priced for {params.adults} {pluralize(params.adults, 'adult')}. "
        "Checked bags, seat selection and other extras are not included."
    )
    lines.append(
        "- Destinations with several airports are searched across all of them (for example, "
        "London covers Heathrow, Gatwick, Stansted, Luton, London City and Southend)."
    )
    lines.append(
        "- **Be at the airport** times assume you are at the departure airport 2 hours before take-off. "
        "**Airport gap** is the difference between those times for the two travellers, **arrival gap** is "
        "the difference between their landing times at the destination, and **return gap** is the "
        "difference between their return departure times from the destination. All times are local times."
    )
    lines.append(
        f"- Fares come from Google Flights and were retrieved on {format_datetime(result.generated_at)} "
        "via the `flights` Python package. Prices change frequently and are only guaranteed once booked."
    )
    lines.append("")
    return "\n".join(lines)


def holiday_filename(result: HolidaySearchResult) -> str:
    """A safe file name for the holiday ranking download."""
    params = result.params
    parts = [
        "cheap-holidays",
        result.origin_a.code,
        result.origin_b.code,
        params.depart_date.isoformat(),
    ]
    if params.return_date is not None:
        parts.append(params.return_date.isoformat())
    return "-".join(parts) + ".md"
