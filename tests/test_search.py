from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fli.models import Airline, Airport, FlightLeg, FlightResult, MaxStops, SeatType, SortBy, TripType

from flight_report.models import CabinClass, SearchQuery, StopFilter
from flight_report.search import (
    FlightSearchError,
    GoogleFlightsSearcher,
    build_filters,
    convert_results,
)
from tests.helpers import make_params


def fli_leg(
    airline: Airline = Airline.TP,
    flight_number: str = "TP 669",
    departure_airport: Airport = Airport.AMS,
    arrival_airport: Airport = Airport.LIS,
    departure_time: datetime = datetime(2027, 3, 10, 13, 40),
    duration_minutes: int = 130,
) -> FlightLeg:
    return FlightLeg(
        airline=airline,
        flight_number=flight_number,
        departure_airport=departure_airport,
        arrival_airport=arrival_airport,
        departure_datetime=departure_time,
        arrival_datetime=departure_time + timedelta(minutes=duration_minutes),
        duration=duration_minutes,
    )


def fli_outbound(price: float | None = 414.0, currency: str | None = "EUR") -> FlightResult:
    """AMS → LIS → JFK, arriving the next day."""
    legs = [
        fli_leg(Airline.TP, "TP 669", Airport.AMS, Airport.LIS, datetime(2027, 3, 10, 13, 40), 130),
        fli_leg(Airline.TP, "TP 209", Airport.LIS, Airport.JFK, datetime(2027, 3, 11, 9, 30), 485),
    ]
    return FlightResult(legs=legs, price=price, currency=currency, duration=1540, stops=1)


def fli_return(price: float | None = 453.0, currency: str | None = "EUR") -> FlightResult:
    """JFK → AMS non-stop, arriving the next calendar day."""
    legs = [fli_leg(Airline.KL, "KL 642", Airport.JFK, Airport.AMS, datetime(2027, 3, 17, 17, 0), 445)]
    return FlightResult(legs=legs, price=price, currency=currency, duration=600, stops=0)


class TestBuildFilters:
    def test_one_way_filters(self) -> None:
        params = make_params(return_date=None, adults=2, cabin=CabinClass.BUSINESS, max_stops=StopFilter.NON_STOP)
        filters = build_filters(SearchQuery("AMS", "JFK", params))

        assert filters.trip_type is TripType.ONE_WAY
        assert len(filters.flight_segments) == 1
        segment = filters.flight_segments[0]
        assert segment.departure_airport == [[Airport.AMS, 0]]
        assert segment.arrival_airport == [[Airport.JFK, 0]]
        assert segment.travel_date == "2027-03-10"
        assert filters.passenger_info.adults == 2
        assert filters.passenger_info.children == 0
        assert filters.seat_type is SeatType.BUSINESS
        assert filters.stops is MaxStops.NON_STOP
        assert filters.sort_by is SortBy.CHEAPEST

    def test_round_trip_filters_have_two_reversed_segments(self) -> None:
        filters = build_filters(SearchQuery("ams", "jfk", make_params()))

        assert filters.trip_type is TripType.ROUND_TRIP
        assert len(filters.flight_segments) == 2
        outbound, inbound = filters.flight_segments
        assert outbound.departure_airport == [[Airport.AMS, 0]]
        assert outbound.arrival_airport == [[Airport.JFK, 0]]
        assert outbound.travel_date == "2027-03-10"
        assert inbound.departure_airport == [[Airport.JFK, 0]]
        assert inbound.arrival_airport == [[Airport.AMS, 0]]
        assert inbound.travel_date == "2027-03-17"

    @pytest.mark.parametrize(
        ("cabin", "expected"),
        [
            (CabinClass.ECONOMY, SeatType.ECONOMY),
            (CabinClass.PREMIUM_ECONOMY, SeatType.PREMIUM_ECONOMY),
            (CabinClass.BUSINESS, SeatType.BUSINESS),
            (CabinClass.FIRST, SeatType.FIRST),
        ],
    )
    def test_cabin_mapping(self, cabin: CabinClass, expected: SeatType) -> None:
        filters = build_filters(SearchQuery("AMS", "JFK", make_params(cabin=cabin)))
        assert filters.seat_type is expected

    @pytest.mark.parametrize(
        ("stop_filter", "expected"),
        [
            (StopFilter.ANY, MaxStops.ANY),
            (StopFilter.NON_STOP, MaxStops.NON_STOP),
            (StopFilter.ONE_STOP, MaxStops.ONE_STOP_OR_FEWER),
            (StopFilter.TWO_STOPS, MaxStops.TWO_OR_FEWER_STOPS),
        ],
    )
    def test_stop_mapping(self, stop_filter: StopFilter, expected: MaxStops) -> None:
        filters = build_filters(SearchQuery("AMS", "JFK", make_params(max_stops=stop_filter)))
        assert filters.stops is expected

    def test_unknown_airport_raises_search_error(self) -> None:
        with pytest.raises(FlightSearchError, match="Unknown airport code"):
            build_filters(SearchQuery("ZZZ", "JFK", make_params()))

    def test_same_origin_and_destination_raises(self) -> None:
        with pytest.raises(FlightSearchError, match="must be different"):
            build_filters(SearchQuery("AMS", "AMS", make_params()))

    def test_past_date_raises_search_error(self) -> None:
        params = make_params(depart_date=datetime(2020, 1, 1).date(), return_date=None)
        with pytest.raises(FlightSearchError, match="past"):
            build_filters(SearchQuery("AMS", "JFK", params))

    def test_return_before_departure_raises_search_error(self) -> None:
        params = make_params()
        object.__setattr__(params, "return_date", params.depart_date - timedelta(days=1))
        with pytest.raises(FlightSearchError):
            build_filters(SearchQuery("AMS", "JFK", params))


class TestConvertResults:
    def test_empty_results(self) -> None:
        assert convert_results(None) == []
        assert convert_results([]) == []

    def test_one_way_result_is_mapped(self) -> None:
        options = convert_results([fli_outbound(price=414.0)])

        assert len(options) == 1
        option = options[0]
        assert option.price == 414.0
        assert option.currency == "EUR"
        assert option.is_round_trip is False
        assert option.outbound_duration_minutes == 1540
        assert option.outbound_stops == 1
        assert option.return_legs == ()
        assert option.return_duration_minutes is None
        assert option.airlines == ("TAP Portugal",)

        first, second = option.legs
        assert first.airline == "TAP Portugal"
        assert first.airline_code == "TP"
        assert first.flight_number == "TP 669"
        assert first.departure_airport == "AMS"
        assert first.arrival_airport == "LIS"
        assert first.departure_time == datetime(2027, 3, 10, 13, 40)
        assert first.arrival_time == datetime(2027, 3, 10, 15, 50)
        assert first.duration_minutes == 130
        assert second.arrival_airport == "JFK"
        assert second.arrival_time == datetime(2027, 3, 11, 17, 35)

    def test_results_are_sorted_and_unpriced_go_last(self) -> None:
        raw = [fli_outbound(price=600.0), fli_outbound(price=None), fli_outbound(price=414.0)]
        options = convert_results(raw)
        assert [option.price for option in options] == [414.0, 600.0, None]

    def test_missing_currency_falls_back_to_default(self) -> None:
        options = convert_results([fli_outbound(price=414.0, currency=None)], default_currency="usd")
        assert options[0].currency == "USD"

    def test_round_trip_uses_return_rows_pair_price(self) -> None:
        options = convert_results([(fli_outbound(price=414.0), fli_return(price=461.0))])

        option = options[0]
        assert option.is_round_trip is True
        assert option.price == 461.0
        assert option.outbound_duration_minutes == 1540
        assert option.return_duration_minutes == 600
        assert option.total_duration_minutes == 2140
        assert option.outbound_stops == 1
        assert option.return_stops == 0
        assert option.airlines == ("TAP Portugal", "KLM")
        assert option.return_airports == ("JFK", "AMS")
        assert option.return_legs[0].flight_number == "KL 642"
        assert option.return_legs[0].airline == "KLM"
        assert option.return_legs[0].departure_time == datetime(2027, 3, 17, 17, 0)
        assert option.return_legs[0].arrival_time == datetime(2027, 3, 18, 0, 25)

    def test_round_trip_without_return_price_uses_outbound_price(self) -> None:
        options = convert_results([(fli_outbound(price=453.0), fli_return(price=None))])
        assert options[0].price == 453.0

    def test_round_trip_without_any_price_is_unpriced(self) -> None:
        options = convert_results([(fli_outbound(price=None), fli_return(price=None))])
        assert options[0].price is None
        assert options[0].is_round_trip is True

    def test_round_trip_results_are_sorted_by_pair_price(self) -> None:
        raw = [
            (fli_outbound(price=453.0), fli_return(price=640.0)),
            (fli_outbound(price=453.0), fli_return(price=453.0)),
            (fli_outbound(price=478.0), fli_return(price=478.0)),
        ]
        options = convert_results(raw)
        assert [option.price for option in options] == [453.0, 478.0, 640.0]


class FakeClient:
    def __init__(self, result: object = None, error: Exception | None = None) -> None:
        self.result = result
        self.error = error
        self.calls: list[tuple[object, dict[str, object]]] = []

    def search(self, filters: object, **kwargs: object) -> object:
        self.calls.append((filters, kwargs))
        if self.error is not None:
            raise self.error
        return self.result


class TestGoogleFlightsSearcher:
    def test_search_passes_params_and_converts_results(self) -> None:
        client = FakeClient(result=[fli_outbound(price=414.0)])
        searcher = GoogleFlightsSearcher(client=client)  # type: ignore[arg-type]
        params = make_params(return_date=None, currency="USD", language="en-GB", limit=3)

        options = searcher.search(SearchQuery("AMS", "JFK", params))

        assert [option.price for option in options] == [414.0]
        assert len(client.calls) == 1
        filters, kwargs = client.calls[0]
        assert kwargs == {"top_n": 3, "currency": "USD", "language": "en-GB"}
        assert filters.trip_type is TripType.ONE_WAY  # type: ignore[attr-defined]
        assert filters.flight_segments[0].travel_date == "2027-03-10"  # type: ignore[attr-defined]

    def test_round_trip_results_are_converted(self) -> None:
        client = FakeClient(result=[(fli_outbound(price=414.0), fli_return(price=453.0))])
        searcher = GoogleFlightsSearcher(client=client)  # type: ignore[arg-type]

        options = searcher.search(SearchQuery("AMS", "JFK", make_params()))

        assert len(options) == 1
        assert options[0].is_round_trip is True
        assert options[0].price == 453.0

    def test_none_response_means_no_options(self) -> None:
        searcher = GoogleFlightsSearcher(client=FakeClient(result=None))  # type: ignore[arg-type]
        assert searcher.search(SearchQuery("AMS", "JFK", make_params())) == []

    def test_client_failure_is_wrapped_and_tidied(self) -> None:
        client = FakeClient(error=RuntimeError("  429 Too Many Requests\nplease retry  "))
        searcher = GoogleFlightsSearcher(client=client)  # type: ignore[arg-type]

        with pytest.raises(FlightSearchError) as excinfo:
            searcher.search(SearchQuery("AMS", "JFK", make_params()))

        assert str(excinfo.value) == "429 Too Many Requests please retry"
        assert isinstance(excinfo.value.__cause__, RuntimeError)

    def test_very_long_error_is_truncated(self) -> None:
        client = FakeClient(error=RuntimeError("x" * 1000))
        searcher = GoogleFlightsSearcher(client=client)  # type: ignore[arg-type]

        with pytest.raises(FlightSearchError) as excinfo:
            searcher.search(SearchQuery("AMS", "JFK", make_params()))

        message = str(excinfo.value)
        assert len(message) == 300
        assert message.endswith("…")

    def test_unknown_airport_does_not_call_the_client(self) -> None:
        client = FakeClient(result=[])
        searcher = GoogleFlightsSearcher(client=client)  # type: ignore[arg-type]

        with pytest.raises(FlightSearchError, match="Unknown airport code"):
            searcher.search(SearchQuery("ZZZ", "JFK", make_params()))

        assert client.calls == []


class TestMultiAirportDestinations:
    def test_round_trip_uses_all_airports_in_both_directions(self) -> None:
        query = SearchQuery("AMS", "LON", make_params(), destination_airports=("LHR", "LGW", "STN"))
        filters = build_filters(query)

        assert filters.trip_type is TripType.ROUND_TRIP
        outbound, inbound = filters.flight_segments
        assert outbound.departure_airport == [[Airport.AMS, 0]]
        assert outbound.arrival_airport == [[Airport.LHR, 0], [Airport.LGW, 0], [Airport.STN, 0]]
        assert inbound.departure_airport == [[Airport.LHR, 0], [Airport.LGW, 0], [Airport.STN, 0]]
        assert inbound.arrival_airport == [[Airport.AMS, 0]]
        assert outbound.travel_date == "2027-03-10"
        assert inbound.travel_date == "2027-03-17"

    def test_one_way_with_multiple_destination_airports(self) -> None:
        params = make_params(return_date=None)
        query = SearchQuery("AMS", "PAR", params, destination_airports=("CDG", "ORY", "BVA"))
        filters = build_filters(query)

        assert filters.trip_type is TripType.ONE_WAY
        assert len(filters.flight_segments) == 1
        segment = filters.flight_segments[0]
        assert segment.arrival_airport == [[Airport.CDG, 0], [Airport.ORY, 0], [Airport.BVA, 0]]

    def test_single_airport_list_behaves_like_a_plain_destination(self) -> None:
        plain = build_filters(SearchQuery("AMS", "JFK", make_params()))
        listed = build_filters(SearchQuery("AMS", "JFK", make_params(), destination_airports=("JFK",)))
        assert plain.flight_segments[0].arrival_airport == listed.flight_segments[0].arrival_airport
        assert plain.flight_segments[1].departure_airport == listed.flight_segments[1].departure_airport

    def test_origin_in_destination_airports_is_rejected(self) -> None:
        query = SearchQuery("LHR", "LON", make_params(), destination_airports=("LHR", "LGW"))
        with pytest.raises(FlightSearchError, match="must be different"):
            build_filters(query)

    def test_unknown_airport_in_the_destination_list_is_rejected(self) -> None:
        query = SearchQuery("AMS", "LON", make_params(), destination_airports=("LHR", "ZZZ"))
        with pytest.raises(FlightSearchError, match="Unknown airport code"):
            build_filters(query)

    def test_searcher_sends_all_destination_airports_to_the_client(self) -> None:
        client = FakeClient(result=[fli_outbound(price=98.0)])
        searcher = GoogleFlightsSearcher(client=client)  # type: ignore[arg-type]
        query = SearchQuery("AMS", "LON", make_params(), destination_airports=("LHR", "LGW", "STN"))

        options = searcher.search(query)

        assert [option.price for option in options] == [98.0]
        filters, _ = client.calls[0]
        assert filters.flight_segments[0].arrival_airport == [  # type: ignore[attr-defined]
            [Airport.LHR, 0],
            [Airport.LGW, 0],
            [Airport.STN, 0],
        ]
