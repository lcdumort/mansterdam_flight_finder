from __future__ import annotations

from fli.models import Airport

from flight_report.holidays import (
    HOLIDAY_DESTINATIONS,
    HolidayScope,
    destination_by_code,
    destinations_for_scope,
    scope_time_estimate,
)


class TestCatalogue:
    def test_catalogue_size(self) -> None:
        assert len(HOLIDAY_DESTINATIONS) == 112

    def test_display_codes_are_unique(self) -> None:
        codes = [destination.code for destination in HOLIDAY_DESTINATIONS]
        assert len(codes) == len(set(codes))

    def test_airports_are_not_shared_between_destinations(self) -> None:
        seen: dict[str, str] = {}
        for destination in HOLIDAY_DESTINATIONS:
            for airport in destination.airports:
                assert airport not in seen, f"{airport} used by {seen[airport]} and {destination.name}"
                seen[airport] = destination.name

    def test_every_airport_exists_in_the_flights_package(self) -> None:
        for destination in HOLIDAY_DESTINATIONS:
            assert destination.airports, destination.name
            for airport in destination.airports:
                assert hasattr(Airport, airport), f"{airport} ({destination.name}) is not a known IATA code"
                assert airport.isalpha() and len(airport) == 3

    def test_tiers_are_valid(self) -> None:
        assert {destination.tier for destination in HOLIDAY_DESTINATIONS} == {1, 2, 3}
        for destination in HOLIDAY_DESTINATIONS:
            assert destination.name and destination.country

    def test_krakow_example(self) -> None:
        krakow = destination_by_code("KRK")
        assert krakow is not None
        assert krakow.name == "Krakow"
        assert krakow.country == "Poland"
        assert krakow.airports == ("KRK",)
        assert krakow.label == "Krakow, Poland"

    def test_lookup_is_case_insensitive(self) -> None:
        assert destination_by_code("krk") == destination_by_code("KRK")
        assert destination_by_code(" lon ") == destination_by_code("LON")
        assert destination_by_code("NOWHERE") is None

    def test_multi_airport_cities(self) -> None:
        london = destination_by_code("LON")
        assert london is not None
        assert {"LHR", "LGW", "STN", "LTN", "LCY"}.issubset(set(london.airports))
        assert destination_by_code("PAR").airports == ("CDG", "ORY", "BVA")  # type: ignore[union-attr]
        assert destination_by_code("ROM").airports == ("FCO", "CIA")  # type: ignore[union-attr]
        assert destination_by_code("MIL").airports == ("MXP", "LIN", "BGY")  # type: ignore[union-attr]
        assert destination_by_code("IST").airports == ("IST", "SAW")  # type: ignore[union-attr]

    def test_default_starting_cities_are_in_the_catalogue(self) -> None:
        # So they can be skipped when they are also a starting city.
        assert destination_by_code("AMS") is not None
        assert destination_by_code("MAN") is not None


class TestScopes:
    def test_scope_sizes(self) -> None:
        assert len(destinations_for_scope(HolidayScope.QUICK)) == 23
        assert len(destinations_for_scope(HolidayScope.STANDARD)) == 52
        assert len(destinations_for_scope(HolidayScope.THOROUGH)) == 112

    def test_scopes_are_cumulative(self) -> None:
        quick = set(destinations_for_scope(HolidayScope.QUICK))
        standard = set(destinations_for_scope(HolidayScope.STANDARD))
        thorough = set(destinations_for_scope(HolidayScope.THOROUGH))
        assert quick < standard < thorough
        assert quick | standard | thorough == set(HOLIDAY_DESTINATIONS)

    def test_scope_tiers(self) -> None:
        for scope, max_tier in [(HolidayScope.QUICK, 1), (HolidayScope.STANDARD, 2), (HolidayScope.THOROUGH, 3)]:
            assert scope.max_tier == max_tier
            for destination in destinations_for_scope(scope):
                assert destination.tier <= max_tier

    def test_destinations_are_sorted_by_name(self) -> None:
        for scope in HolidayScope:
            names = [destination.name for destination in destinations_for_scope(scope)]
            assert names == sorted(names)

    def test_scope_labels(self) -> None:
        assert HolidayScope.QUICK.label == "Quick"
        assert HolidayScope.STANDARD.label == "Standard"
        assert HolidayScope.THOROUGH.label == "Thorough"
        assert "popular" in HolidayScope.QUICK.description

    def test_some_known_destinations_are_quick(self) -> None:
        quick_codes = {destination.code for destination in destinations_for_scope(HolidayScope.QUICK)}
        assert {"LON", "PAR", "BCN", "ROM", "PRG", "KRK", "AMS", "BER", "LIS", "ATH"}.issubset(quick_codes)

    def test_time_estimate_grows_with_scope(self) -> None:
        quick = scope_time_estimate(HolidayScope.QUICK)
        standard = scope_time_estimate(HolidayScope.STANDARD)
        thorough = scope_time_estimate(HolidayScope.THOROUGH)
        assert 0 < quick < standard < thorough
        assert quick >= 5
