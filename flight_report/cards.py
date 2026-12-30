"""HTML fragments for the browser UI (verdict banner and origin cards).

All dynamic text is HTML-escaped. Colours rely on Streamlit's theme CSS
variables with neutral fallbacks so the cards work in light and dark mode.
"""

from __future__ import annotations

import html
from collections.abc import Sequence

from .models import (
    ComparisonReport,
    HolidayDeal,
    HolidaySearchResult,
    Leg,
    RouteSummary,
)
from .report import (
    airport_clock,
    arrival_clock,
    describe_gap,
    describe_legs,
    describe_stops,
    format_duration,
    format_money,
    format_percent,
    format_time,
    holiday_verdict_text,
    meetup_timing_summary,
    pluralize,
    verdict_text,
)
from .timing import MeetupTiming, airport_arrival_time

PAGE_CSS = """
<style>
  .fr-hero { margin: 0.2rem 0 1.1rem 0; }
  .fr-hero h1 { font-size: 2.05rem; font-weight: 800; letter-spacing: -0.02em; margin: 0 0 0.25rem 0; padding: 0; }
  .fr-hero p { margin: 0; opacity: 0.78; font-size: 1rem; max-width: 60rem; }

  .fr-verdict {
    background: linear-gradient(135deg, rgba(37, 99, 235, 0.16), rgba(14, 165, 233, 0.07));
    border: 1px solid rgba(128, 128, 128, 0.30);
    border-radius: 16px;
    padding: 1.15rem 1.4rem 1.2rem 1.4rem;
    margin: 0.15rem 0 1rem 0;
  }
  .fr-verdict__kicker {
    text-transform: uppercase;
    letter-spacing: 0.09em;
    font-size: 0.72rem;
    font-weight: 800;
    opacity: 0.65;
  }
  .fr-verdict__headline {
    font-size: 1.62rem;
    font-weight: 800;
    line-height: 1.25;
    margin-top: 0.3rem;
    color: var(--text-color, inherit);
  }
  .fr-verdict__headline--small { font-size: 1.05rem; font-weight: 600; }
  .fr-verdict__sub { margin-top: 0.4rem; opacity: 0.8; font-size: 0.95rem; }

  .fr-card {
    background: var(--secondary-background-color, rgba(128, 128, 128, 0.08));
    border: 1px solid rgba(128, 128, 128, 0.28);
    border-radius: 16px;
    padding: 1.05rem 1.25rem 1rem 1.25rem;
    height: 100%;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
  }
  .fr-card--winner {
    border-color: rgba(22, 163, 74, 0.8);
    box-shadow: inset 0 0 0 1px rgba(22, 163, 74, 0.45);
  }
  .fr-card__top { display: flex; align-items: baseline; gap: 0.55rem; flex-wrap: wrap; }
  .fr-code { font-size: 1.35rem; font-weight: 800; letter-spacing: 0.02em; }
  .fr-name { font-size: 0.9rem; opacity: 0.72; }
  .fr-badge-row { min-height: 1.6rem; margin-top: 0.2rem; }
  .fr-badge {
    display: inline-block;
    padding: 0.12rem 0.6rem;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 700;
  }
  .fr-badge--win { background: #16a34a; color: #ffffff; }
  .fr-badge--lose { background: rgba(220, 38, 38, 0.16); color: #dc2626; }
  .fr-badge--tie { background: rgba(128, 128, 128, 0.22); }
  .fr-price { font-size: 2.35rem; font-weight: 800; line-height: 1.1; margin-top: 0.1rem; }
  .fr-price-note { font-size: 0.8rem; opacity: 0.65; margin: 0.1rem 0 0.6rem 0; }
  .fr-legs {
    border-top: 1px solid rgba(128, 128, 128, 0.22);
    padding-top: 0.6rem;
    display: flex;
    flex-direction: column;
    gap: 0.4rem;
  }
  .fr-leg { display: flex; gap: 0.55rem; align-items: baseline; font-size: 0.93rem; }
  .fr-leg__dir {
    font-size: 0.68rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    opacity: 0.6;
    min-width: 4.4rem;
  }
  .fr-leg__main { font-weight: 650; }
  .fr-leg__meta { display: block; font-size: 0.8rem; opacity: 0.72; font-weight: 400; margin-top: 0.05rem; }
  .fr-stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.5rem;
    border-top: 1px solid rgba(128, 128, 128, 0.22);
    margin-top: 0.7rem;
    padding-top: 0.65rem;
  }
  .fr-stat__label {
    font-size: 0.68rem;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    opacity: 0.62;
    font-weight: 700;
  }
  .fr-stat__value { font-size: 0.98rem; font-weight: 700; margin-top: 0.1rem; overflow-wrap: anywhere; }
  .fr-empty { font-size: 0.95rem; opacity: 0.82; margin-top: 0.7rem; line-height: 1.4; }
  .fr-stale {
    font-size: 0.9rem;
    padding: 0.55rem 0.8rem;
    border-radius: 10px;
    background: rgba(245, 158, 11, 0.14);
    border: 1px solid rgba(245, 158, 11, 0.35);
    margin-bottom: 0.8rem;
  }

  .fr-live {
    font-size: 0.9rem;
    padding: 0.55rem 0.8rem;
    border-radius: 10px;
    background: rgba(37, 99, 235, 0.09);
    border: 1px solid rgba(128, 128, 128, 0.28);
    margin: 0.5rem 0 0.2rem 0;
  }

  .fr-deal {
    background: var(--secondary-background-color, rgba(128, 128, 128, 0.08));
    border: 1px solid rgba(128, 128, 128, 0.28);
    border-radius: 16px;
    padding: 1rem 1.15rem 1rem 1.15rem;
    height: 100%;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
  }
  .fr-deal--first {
    border-color: rgba(22, 163, 74, 0.8);
    box-shadow: inset 0 0 0 1px rgba(22, 163, 74, 0.45);
  }
  .fr-deal__rank {
    font-size: 0.72rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    opacity: 0.7;
  }
  .fr-deal__city { font-size: 1.3rem; font-weight: 800; line-height: 1.2; margin-top: 0.2rem; }
  .fr-deal__country { font-size: 0.86rem; font-weight: 500; opacity: 0.68; margin-left: 0.4rem; }
  .fr-deal__total { font-size: 2.05rem; font-weight: 800; line-height: 1.15; margin-top: 0.45rem; }
  .fr-deal__note { font-size: 0.78rem; opacity: 0.65; margin: 0.05rem 0 0.6rem 0; }
  .fr-split {
    display: flex;
    height: 10px;
    border-radius: 999px;
    overflow: hidden;
    background: rgba(128, 128, 128, 0.18);
    margin-bottom: 0.4rem;
  }
  .fr-split span { display: block; height: 100%; }
  .fr-split__a { background: #2563eb; }
  .fr-split__b { background: #f59e0b; }
  .fr-split-legend {
    display: flex;
    justify-content: space-between;
    gap: 0.5rem;
    flex-wrap: wrap;
    font-size: 0.86rem;
    font-weight: 700;
    margin-bottom: 0.65rem;
  }
  .fr-dot {
    display: inline-block;
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
    margin-right: 0.32rem;
    vertical-align: baseline;
  }
  .fr-dot--a { background: #2563eb; }
  .fr-dot--b { background: #f59e0b; }
  .fr-deal__flights {
    border-top: 1px solid rgba(128, 128, 128, 0.22);
    padding-top: 0.6rem;
    display: flex;
    flex-direction: column;
    gap: 0.55rem;
  }
  .fr-deal-flight { font-size: 0.84rem; line-height: 1.35; }
  .fr-deal-flight__head { font-weight: 800; font-size: 0.9rem; }
  .fr-deal-flight__price { font-weight: 800; }
  .fr-deal-flight__line { margin-top: 0.18rem; }
  .fr-deal-flight__dir {
    display: inline-block;
    min-width: 2.3rem;
    font-size: 0.66rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    opacity: 0.6;
  }
  .fr-deal-flight__meta { opacity: 0.7; padding-left: 2.3rem; }

  .fr-sync {
    border-top: 1px solid rgba(128, 128, 128, 0.22);
    margin-top: 0.6rem;
    padding-top: 0.55rem;
    display: flex;
    flex-direction: column;
    gap: 0.38rem;
  }
  .fr-sync__title {
    font-size: 0.68rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    opacity: 0.6;
  }
  .fr-sync__head {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 0.5rem;
    flex-wrap: wrap;
  }
  .fr-sync__label { font-size: 0.8rem; font-weight: 700; }
  .fr-sync__gap { font-size: 0.76rem; font-weight: 700; opacity: 0.75; }
  .fr-sync__value { font-size: 0.8rem; opacity: 0.82; }
  .fr-sync__value--same { opacity: 0.6; }
</style>
"""


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def hero_html() -> str:
    return (
        '<div class="fr-hero">'
        "<h1>✈️ Mansterdam Flight Checker</h1>"
        "<p>Two travellers, two starting cities, one holiday. Pick your go and return dates and find "
        "the European destinations that are cheapest to reach from both cities — the trip total is "
        "simply the fare from city A plus the fare from city B. Or compare two starting cities for "
        "one fixed destination.</p>"
        "</div>"
    )


def _trip_noun(report: ComparisonReport) -> str:
    return "round trip" if report.params.is_round_trip else "one-way ticket"


def verdict_card_html(report: ComparisonReport) -> str:
    """The banner at the top of the report: who wins and by how much."""
    route_a, route_b = report.route_a, report.route_b
    currency = route_a.currency

    if report.is_comparable and report.cheaper is not None and report.pricier is not None:
        cheaper, pricier = report.cheaper, report.pricier
        difference = report.price_difference or 0.0
        percentage = report.price_difference_pct or 0.0
        headline = (
            f"{_esc(cheaper.origin.long_name)} is cheaper by "
            f"{_esc(format_money(difference, cheaper.currency))} ({_esc(format_percent(percentage))})"
        )
        sub_parts = [
            f"Cheapest {_trip_noun(report)}: {_esc(format_money(cheaper.cheapest_price, cheaper.currency))} "
            f"from {_esc(cheaper.origin.code)} vs {_esc(format_money(pricier.cheapest_price, pricier.currency))} "
            f"from {_esc(pricier.origin.code)} — same dates, same destination, same filters."
        ]
        if report.trip_total is not None:
            sub_parts.append(
                f"Combined trip total if both fly: {_esc(format_money(report.trip_total, currency))} "
                f"({_esc(format_money(cheaper.cheapest_price, cheaper.currency))} + "
                f"{_esc(format_money(pricier.cheapest_price, pricier.currency))})."
            )
        timing_summary = meetup_timing_summary(report.timing)
        if timing_summary:
            sub_parts.append(f"Meet-up timing: {_esc(timing_summary)}.")
        sub = "<br>".join(sub_parts)
        return (
            '<div class="fr-verdict">'
            '<div class="fr-verdict__kicker">The verdict</div>'
            f'<div class="fr-verdict__headline">{headline}</div>'
            f'<div class="fr-verdict__sub">{sub}</div>'
            "</div>"
        )

    if report.is_tie:
        price = format_money(route_a.cheapest_price, currency)
        headline = f"Dead heat — the cheapest {_trip_noun(report)} costs {_esc(price)} from both cities"
        sub = (
            f"{_esc(route_a.origin.long_name)} and {_esc(route_b.origin.long_name)} have the same "
            "cheapest fare for these dates."
        )
        return (
            '<div class="fr-verdict">'
            '<div class="fr-verdict__kicker">The verdict</div>'
            f'<div class="fr-verdict__headline">{headline}</div>'
            f'<div class="fr-verdict__sub">{sub}</div>'
            "</div>"
        )

    return (
        '<div class="fr-verdict">'
        '<div class="fr-verdict__kicker">The verdict</div>'
        f'<div class="fr-verdict__headline fr-verdict__headline--small">{_esc(verdict_text(report))}</div>'
        '<div class="fr-verdict__sub">Try different dates, another nearby airport, or fewer filters.</div>'
        "</div>"
    )


def _leg_row(label: str, legs: Sequence[Leg], duration_minutes: int | None) -> str:
    meta_parts: list[str] = []
    airlines: list[str] = []
    for leg in legs:
        if leg.airline not in airlines:
            airlines.append(leg.airline)
    if airlines:
        meta_parts.append(", ".join(airlines))
    meta_parts.append(describe_stops(legs))
    meta_parts.append(format_duration(duration_minutes))
    if legs:
        departure = legs[0].departure_time
        be_at = airport_arrival_time(departure)
        meta_parts.append(f"at airport {airport_clock(be_at, departure)}")
    return (
        '<div class="fr-leg">'
        f'<span class="fr-leg__dir">{_esc(label)}</span>'
        "<span>"
        f'<span class="fr-leg__main">{_esc(describe_legs(legs))}</span>'
        f'<span class="fr-leg__meta">{_esc(" · ".join(meta_parts))}</span>'
        "</span>"
        "</div>"
    )


def _stat(label: str, value: str) -> str:
    return (
        '<div class="fr-stat">'
        f'<div class="fr-stat__label">{_esc(label)}</div>'
        f'<div class="fr-stat__value">{_esc(value)}</div>'
        "</div>"
    )


def origin_card_html(summary: RouteSummary, report: ComparisonReport) -> str:
    """A recap card for one starting city."""
    other = report.route_b if summary is report.route_a else report.route_a
    is_winner = report.cheaper is summary
    classes = "fr-card fr-card--winner" if is_winner else "fr-card"
    currency = summary.currency

    top = (
        '<div class="fr-card__top">'
        f'<span class="fr-code">{_esc(summary.origin.code)}</span>'
        f'<span class="fr-name">{_esc(summary.origin.name)}</span>'
        "</div>"
    )

    cheapest = summary.cheapest
    if cheapest is None:
        detail = _esc(report_problem_text(summary))
        return (
            f'<div class="{classes}">{top}'
            '<div class="fr-badge-row"></div>'
            f'<div class="fr-empty">{detail}</div>'
            "</div>"
        )

    # Badge comparing this origin with the other one.
    badge = ""
    if report.is_comparable and other.cheapest_price is not None and summary.cheapest_price is not None:
        difference = abs(summary.cheapest_price - other.cheapest_price)
        if report.is_tie:
            badge = '<span class="fr-badge fr-badge--tie">Same price</span>'
        elif is_winner:
            badge = f'<span class="fr-badge fr-badge--win">Cheaper by {_esc(format_money(difference, currency))}</span>'
        else:
            percentage = report.price_difference_pct or 0.0
            badge = (
                '<span class="fr-badge fr-badge--lose">'
                f"+{_esc(format_money(difference, currency))} ({_esc(format_percent(percentage))}) vs "
                f"{_esc(other.origin.code)}</span>"
            )

    legs_html = _leg_row("Outbound", cheapest.legs, cheapest.outbound_duration_minutes)
    if cheapest.return_legs:
        legs_html += _leg_row("Return", cheapest.return_legs, cheapest.return_duration_minutes)

    count = summary.option_count
    median = summary.median_price
    stats = [
        _stat(f"Median · top {count}", format_money(median, currency) if median is not None else "—"),
        _stat(
            "Cheapest non-stop",
            format_money(summary.cheapest_nonstop.price, currency)
            if summary.cheapest_nonstop is not None
            else "None found",
        ),
        _stat(
            "Fare range",
            f"{format_money(summary.lowest_price, currency)} – {format_money(summary.highest_price, currency)}",
        ),
    ]
    price_note = "Cheapest fare found · total for the trip"
    if summary.unpriced_count:
        price_note += f" · {summary.unpriced_count} flight(s) without a price were skipped"

    return (
        f'<div class="{classes}">'
        f"{top}"
        f'<div class="fr-badge-row">{badge}</div>'
        f'<div class="fr-price">{_esc(format_money(summary.cheapest_price, currency))}</div>'
        f'<div class="fr-price-note">{_esc(price_note)}</div>'
        f'<div class="fr-legs">{legs_html}</div>'
        f'<div class="fr-stats">{"".join(stats)}</div>'
        "</div>"
    )


def report_problem_text(summary: RouteSummary) -> str:
    if summary.error:
        return f"No results for {summary.origin.code}: {summary.error}"
    if summary.unpriced_count:
        return (
            f"Google Flights returned {summary.unpriced_count} flight(s) from {summary.origin.code} "
            "but no prices for this search."
        )
    return f"No flights found from {summary.origin.code} for these dates and filters."


# ---------------------------------------------------------------------------
# Holiday finder: combined-price cards
# ---------------------------------------------------------------------------

_RANK_LABELS = {1: "🥇 Cheapest", 2: "🥈 2nd cheapest", 3: "🥉 3rd cheapest"}


def _nights_label(result: HolidaySearchResult) -> str:
    params = result.params
    if params.return_date is None:
        return "one-way"
    nights = (params.return_date - params.depart_date).days
    return f"{nights} {pluralize(nights, 'night')}"


def holiday_verdict_card_html(result: HolidaySearchResult) -> str:
    """The banner at the top of the holiday ranking."""
    currency = result.params.currency
    cheapest = result.cheapest

    if cheapest is None or cheapest.total_price is None:
        return (
            '<div class="fr-verdict">'
            '<div class="fr-verdict__kicker">The cheapest holiday</div>'
            '<div class="fr-verdict__headline fr-verdict__headline--small">'
            f"{_esc(holiday_verdict_text(result))}</div>"
            "</div>"
        )

    total = cheapest.total_price
    price_a = cheapest.cheapest_a or 0.0
    price_b = cheapest.cheapest_b or 0.0
    headline = (
        f"{_esc(cheapest.destination.name)}, {_esc(cheapest.destination.country)} — "
        f"{_esc(format_money(total, currency))} total"
    )
    sub_parts = [
        f"{_esc(format_money(price_a, currency))} from {_esc(result.origin_a.code)} + "
        f"{_esc(format_money(price_b, currency))} from {_esc(result.origin_b.code)}",
        f"{_esc(_nights_label(result))} round trip for both travellers",
    ]
    median = result.median_total
    count = result.priced_destination_count
    if median is not None and count > 1 and median > 0:
        below = (median - total) / median * 100.0
        if below >= 0.05:
            sub_parts.append(
                f"{_esc(format_percent(below))} below the median of {_esc(format_money(median, currency))} "
                f"across the {count} destinations checked"
            )
    return (
        '<div class="fr-verdict">'
        '<div class="fr-verdict__kicker">The cheapest holiday</div>'
        f'<div class="fr-verdict__headline">{headline}</div>'
        f'<div class="fr-verdict__sub">{" · ".join(sub_parts)}</div>'
        "</div>"
    )


def _split_bar(price_a: float, price_b: float, currency: str, code_a: str, code_b: str) -> str:
    """A small two-colour bar showing how the total splits between the cities."""
    total = price_a + price_b
    share_a = min(max(price_a / total * 100.0, 0.0), 100.0) if total > 0 else 50.0
    share_b = 100.0 - share_a
    return (
        '<div class="fr-split" aria-hidden="true">'
        f'<span class="fr-split__a" style="width:{share_a:.1f}%"></span>'
        f'<span class="fr-split__b" style="width:{share_b:.1f}%"></span>'
        "</div>"
        '<div class="fr-split-legend">'
        f'<span><span class="fr-dot fr-dot--a"></span>{_esc(code_a)} '
        f"{_esc(format_money(price_a, currency))}</span>"
        f'<span><span class="fr-dot fr-dot--b"></span>{_esc(code_b)} '
        f"{_esc(format_money(price_b, currency))}</span>"
        "</div>"
    )


def _deal_flight_html(summary: RouteSummary, dot_class: str, currency: str) -> str:
    option = summary.cheapest
    if option is None:
        problem = summary.problem_text or "No flights found"
        return (
            '<div class="fr-deal-flight">'
            f'<div class="fr-deal-flight__head"><span class="fr-dot {dot_class}"></span>'
            f"{_esc(summary.origin.code)} · {_esc(problem)}</div>"
            "</div>"
        )

    head = (
        f'<span class="fr-dot {dot_class}"></span>{_esc(summary.origin.code)} '
        f'<span class="fr-deal-flight__price">{_esc(format_money(option.price, currency))}</span>'
    )
    outbound_departure = option.legs[0].departure_time
    outbound_meta = " · ".join(
        [
            ", ".join(option.outbound_airlines),
            describe_stops(option.legs),
            format_duration(option.outbound_duration_minutes),
            f"at airport {airport_clock(airport_arrival_time(outbound_departure), outbound_departure)}",
        ]
    )
    lines = [
        '<div class="fr-deal-flight__line"><span class="fr-deal-flight__dir">Out</span>'
        f" {_esc(describe_legs(option.legs))}</div>",
        f'<div class="fr-deal-flight__meta">{_esc(outbound_meta)}</div>',
    ]
    if option.return_legs:
        return_departure = option.return_legs[0].departure_time
        return_meta = " · ".join(
            [
                ", ".join(option.return_airlines),
                describe_stops(option.return_legs),
                format_duration(option.return_duration_minutes),
                f"at airport {airport_clock(airport_arrival_time(return_departure), return_departure)}",
            ]
        )
        lines.append(
            '<div class="fr-deal-flight__line"><span class="fr-deal-flight__dir">Back</span>'
            f" {_esc(describe_legs(option.return_legs))}</div>"
        )
        lines.append(f'<div class="fr-deal-flight__meta">{_esc(return_meta)}</div>')
    return (
        '<div class="fr-deal-flight">'
        f'<div class="fr-deal-flight__head">{head}</div>'
        f'{"".join(lines)}'
        "</div>"
    )


def _sync_row(label: str, value: str, gap: str, *, same: bool) -> str:
    value_class = "fr-sync__value fr-sync__value--same" if same else "fr-sync__value"
    return (
        '<div class="fr-sync__row">'
        f'<div class="fr-sync__head"><span class="fr-sync__label">{_esc(label)}</span>'
        f'<span class="fr-sync__gap">{_esc(gap)}</span></div>'
        f'<div class="{value_class}">{_esc(value)}</div>'
        "</div>"
    )


def _sync_block_html(timing: MeetupTiming) -> str:
    """Meet-up timing rows for a deal card: airports, arrivals and return departures."""
    rows: list[str] = []

    if timing.be_at_airport_a is not None and timing.be_at_airport_b is not None:
        value = (
            f"{timing.origin_a} {airport_clock(timing.be_at_airport_a, timing.depart_a)} · "
            f"{timing.origin_b} {airport_clock(timing.be_at_airport_b, timing.depart_b)}"
        )
        rows.append(
            _sync_row(
                "Be at airport",
                value,
                describe_gap(timing.airport_gap_minutes, timing.airport_earlier),
                same=timing.airport_gap_minutes == 0,
            )
        )

    if timing.arrive_a is not None and timing.arrive_b is not None:
        value = (
            f"{timing.arrival_airport_a or ''} {arrival_clock(timing.arrive_a, timing.depart_a)} · "
            f"{timing.arrival_airport_b or ''} {arrival_clock(timing.arrive_b, timing.depart_b)}"
        ).strip()
        rows.append(
            _sync_row(
                "Arrive",
                value,
                describe_gap(timing.arrival_gap_minutes, timing.arrival_earlier),
                same=timing.arrival_gap_minutes == 0,
            )
        )

    if timing.return_depart_a is not None and timing.return_depart_b is not None:
        # Both travellers are at the destination, so the departure date is the same day.
        value = (
            f"{timing.return_airport_a or ''} {format_time(timing.return_depart_a)} · "
            f"{timing.return_airport_b or ''} {format_time(timing.return_depart_b)}"
        ).strip()
        rows.append(
            _sync_row(
                "Return departs",
                value,
                describe_gap(timing.return_gap_minutes, timing.return_earlier),
                same=timing.return_gap_minutes == 0,
            )
        )

    if not rows:
        return ""
    return f'<div class="fr-sync"><div class="fr-sync__title">Meet-up timing</div>{"".join(rows)}</div>'


def deal_card_html(deal: HolidayDeal, result: HolidaySearchResult, rank: int) -> str:
    """A card for one ranked holiday: total, the split, both itineraries and meet-up timing."""
    currency = result.params.currency
    destination = deal.destination
    classes = "fr-deal fr-deal--first" if rank == 1 else "fr-deal"
    header = (
        f'<div class="fr-deal__rank">{_esc(_RANK_LABELS.get(rank, f"#{rank}"))}</div>'
        f'<div class="fr-deal__city">{_esc(destination.name)}'
        f'<span class="fr-deal__country">{_esc(destination.country)}</span></div>'
    )

    if not deal.has_total or deal.cheapest_a is None or deal.cheapest_b is None:
        return (
            f'<div class="{classes}">{header}'
            f'<div class="fr-empty">{_esc(deal.problem or "No complete price available")}</div>'
            "</div>"
        )

    total = deal.total_price or 0.0
    split = _split_bar(deal.cheapest_a, deal.cheapest_b, currency, result.origin_a.code, result.origin_b.code)
    flights = _deal_flight_html(deal.trip_a, "fr-dot--a", currency) + _deal_flight_html(
        deal.trip_b, "fr-dot--b", currency
    )
    timing = deal.timing
    sync = _sync_block_html(timing) if timing is not None else ""
    return (
        f'<div class="{classes}">{header}'
        f'<div class="fr-deal__total">{_esc(format_money(total, currency))}</div>'
        '<div class="fr-deal__note">total for both travellers · round trip</div>'
        f"{split}"
        f'<div class="fr-deal__flights">{flights}</div>'
        f"{sync}"
        "</div>"
    )
