from __future__ import annotations

from datetime import datetime

from flight_report.models import FlightOption
from flight_report.timing import (
    AIRPORT_BUFFER_MINUTES,
    MeetupTiming,
    airport_arrival_time,
    timing_for_options,
)
from tests.helpers import make_option

AMS_OUT = datetime(2027, 3, 10, 8, 30)  # be at airport 06:30, lands 15:30
MAN_OUT = datetime(2027, 3, 10, 11, 0)  # be at airport 09:00, lands 18:00
AMS_RETURN = datetime(2027, 3, 17, 11, 0)
MAN_RETURN = datetime(2027, 3, 17, 12, 15)


def _option(
    origin: str,
    *,
    outbound: datetime,
    return_time: datetime | None = None,
    outbound_minutes: int = 420,
    outbound_legs: int = 1,
    destination: str = "BCN",
) -> FlightOption:
    return make_option(
        300.0,
        origin=origin,
        destination=destination,
        outbound_time=outbound,
        outbound_minutes=outbound_minutes,
        outbound_legs=outbound_legs,
        return_time=return_time,
        return_minutes=430,
    )


class TestAirportBuffer:
    def test_buffer_is_two_hours(self) -> None:
        assert AIRPORT_BUFFER_MINUTES == 120

    def test_airport_arrival_time_subtracts_the_buffer(self) -> None:
        assert airport_arrival_time(AMS_OUT) == datetime(2027, 3, 10, 6, 30)

    def test_airport_time_can_fall_on_the_previous_day(self) -> None:
        early = datetime(2027, 3, 10, 0, 30)
        assert airport_arrival_time(early) == datetime(2027, 3, 9, 22, 30)


class TestTimingForOptions:
    def test_computes_times_and_gaps(self) -> None:
        option_a = _option("AMS", outbound=AMS_OUT, return_time=AMS_RETURN)
        option_b = _option("MAN", outbound=MAN_OUT, return_time=MAN_RETURN)

        timing = timing_for_options("AMS", "MAN", option_a, option_b)

        assert timing is not None
        assert timing.origin_a == "AMS"
        assert timing.origin_b == "MAN"
        assert timing.depart_a == AMS_OUT
        assert timing.depart_b == MAN_OUT
        assert timing.be_at_airport_a == datetime(2027, 3, 10, 6, 30)
        assert timing.be_at_airport_b == datetime(2027, 3, 10, 9, 0)
        assert timing.arrive_a == datetime(2027, 3, 10, 15, 30)
        assert timing.arrive_b == datetime(2027, 3, 10, 18, 0)
        assert timing.arrival_airport_a == "BCN"
        assert timing.arrival_airport_b == "BCN"
        assert timing.return_depart_a == AMS_RETURN
        assert timing.return_depart_b == MAN_RETURN
        assert timing.return_airport_a == "BCN"
        assert timing.return_airport_b == "BCN"

        assert timing.airport_gap_minutes == 150
        assert timing.airport_earlier == "AMS"
        assert timing.arrival_gap_minutes == 150
        assert timing.arrival_earlier == "AMS"
        assert timing.return_gap_minutes == 75
        assert timing.return_earlier == "AMS"

    def test_other_city_can_be_earlier(self) -> None:
        option_a = _option("AMS", outbound=MAN_OUT, return_time=MAN_RETURN)
        option_b = _option("MAN", outbound=AMS_OUT, return_time=AMS_RETURN)

        timing = timing_for_options("AMS", "MAN", option_a, option_b)

        assert timing is not None
        assert timing.airport_earlier == "MAN"
        assert timing.arrival_earlier == "MAN"
        assert timing.return_earlier == "MAN"
        assert timing.airport_gap_minutes == 150
        assert timing.return_gap_minutes == 75

    def test_identical_schedules_have_zero_gaps_and_no_earlier_city(self) -> None:
        option_a = _option("AMS", outbound=AMS_OUT, return_time=AMS_RETURN)
        option_b = _option("MAN", outbound=AMS_OUT, return_time=AMS_RETURN)

        timing = timing_for_options("AMS", "MAN", option_a, option_b)

        assert timing is not None
        assert timing.airport_gap_minutes == 0
        assert timing.airport_earlier is None
        assert timing.arrival_gap_minutes == 0
        assert timing.arrival_earlier is None
        assert timing.return_gap_minutes == 0
        assert timing.return_earlier is None

    def test_uses_the_given_origin_codes(self) -> None:
        option_a = _option("AMS", outbound=AMS_OUT)
        option_b = _option("MAN", outbound=MAN_OUT)
        timing = timing_for_options("AAA", "BBB", option_a, option_b)
        assert timing is not None
        assert timing.airport_earlier == "AAA"
        assert timing.arrival_earlier == "AAA"

    def test_returns_none_when_a_traveller_has_no_option(self) -> None:
        option = _option("AMS", outbound=AMS_OUT)
        assert timing_for_options("AMS", "MAN", None, option) is None
        assert timing_for_options("AMS", "MAN", option, None) is None
        assert timing_for_options("AMS", "MAN", None, None) is None

    def test_one_way_options_have_no_return_gaps(self) -> None:
        option_a = _option("AMS", outbound=AMS_OUT)
        option_b = _option("MAN", outbound=MAN_OUT)

        timing = timing_for_options("AMS", "MAN", option_a, option_b)

        assert timing is not None
        assert timing.return_depart_a is None
        assert timing.return_depart_b is None
        assert timing.return_airport_a is None
        assert timing.return_airport_b is None
        assert timing.return_gap_minutes is None
        assert timing.return_earlier is None
        # Outbound information is still available.
        assert timing.airport_gap_minutes == 150
        assert timing.arrival_gap_minutes == 150

    def test_overnight_arrival_gap_spans_days(self) -> None:
        late = _option("AMS", outbound=datetime(2027, 3, 10, 20, 0))  # lands 11 Mar, 03:00
        morning = _option("MAN", outbound=datetime(2027, 3, 10, 9, 0))  # lands 10 Mar, 16:00

        timing = timing_for_options("AMS", "MAN", late, morning)

        assert timing is not None
        assert timing.arrive_a == datetime(2027, 3, 11, 3, 0)
        assert timing.arrive_b == datetime(2027, 3, 10, 16, 0)
        assert timing.arrival_gap_minutes == 660
        assert timing.arrival_earlier == "MAN"

    def test_multi_leg_uses_first_departure_and_final_arrival(self) -> None:
        option_a = _option("AMS", outbound=AMS_OUT, outbound_minutes=600, outbound_legs=2)
        option_b = _option("MAN", outbound=MAN_OUT)

        timing = timing_for_options("AMS", "MAN", option_a, option_b)

        assert timing is not None
        assert timing.depart_a == AMS_OUT
        assert timing.arrive_a == datetime(2027, 3, 10, 18, 30)
        assert timing.arrival_gap_minutes == 30
        assert timing.arrival_earlier == "MAN"


class TestMeetupTimingWithoutData:
    def test_empty_timing_has_no_gaps(self) -> None:
        timing = MeetupTiming(origin_a="AMS", origin_b="MAN")
        assert timing.airport_gap_minutes is None
        assert timing.airport_earlier is None
        assert timing.arrival_gap_minutes is None
        assert timing.arrival_earlier is None
        assert timing.return_gap_minutes is None
        assert timing.return_earlier is None
