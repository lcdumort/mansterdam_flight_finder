from __future__ import annotations

from flight_report.catalog import airport_codes, get_airport, index_of, load_airports
from flight_report.models import AirportInfo


class TestCatalogue:
    def test_catalogue_is_loaded_from_the_flights_package(self) -> None:
        airports = load_airports()
        assert len(airports) > 1000
        assert load_airports() is airports  # cached

    def test_codes_are_sorted_and_unique(self) -> None:
        codes = airport_codes()
        assert codes == sorted(codes)
        assert len(codes) == len(set(codes))

    def test_lookup_is_case_insensitive(self) -> None:
        assert get_airport("AMS") == AirportInfo("AMS", "Amsterdam Airport Schiphol")
        assert get_airport("ams") == get_airport("AMS")
        assert get_airport(" man ") == AirportInfo("MAN", "Manchester Airport")

    def test_unknown_code_returns_none(self) -> None:
        assert get_airport("ZZZ") is None
        assert get_airport("not-a-code") is None

    def test_index_of(self) -> None:
        codes = airport_codes()
        assert index_of("AMS") == codes.index("AMS")
        assert index_of("jfk") == codes.index("JFK")
        assert index_of("ZZZ") is None
