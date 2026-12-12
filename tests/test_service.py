"""Testes unitários da camada de serviço (US01/US02)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from bus import service
from bus.schemas import (
    BusTripItem,
    DayType,
    Direction,
    NextBusesResponse,
    RouteType,
)

TZ = ZoneInfo("America/Sao_Paulo")
FRIDAY = date(2026, 12, 11)
SATURDAY = date(2026, 12, 12)
SUNDAY = date(2026, 12, 13)
MONDAY = date(2026, 12, 14)


def _next(
    direction: Direction,
    *,
    time: str | None = None,
    route: RouteType = "ALL",
    n: int = 3,
    day_type: DayType | None = None,
    is_holiday: bool = False,
    reference_date: date | None = FRIDAY,
) -> NextBusesResponse:
    return service.get_next_buses(
        direction,
        route=route,
        n=n,
        time=time,
        day_type=day_type,
        is_holiday=is_holiday,
        reference_date=reference_date,
    )


# A. parse_time / normalização -------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [("08:30", 510), ("8:30", 510), ("00:00", 0), ("23:59", 1439), ("7:05", 425)],
)
def test_parse_time_accepts_both_formats(raw: str, expected: int) -> None:
    assert service.parse_time(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["25:99", "12:60", "24:00", "8:3", "", "08-30", " 8:30", "8:30 ", "8::30"],
)
def test_parse_time_rejects_invalid(raw: str) -> None:
    with pytest.raises(ValueError):
        service.parse_time(raw)


def test_reference_time_is_normalized() -> None:
    response = _next("IDA", time="8:05")
    assert response.reference_time == "08:05"
    assert response.next_buses[0].time == "08:10"


def test_default_time_and_date_use_sao_paulo_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def fake_now() -> datetime:
        calls.append(1)
        return datetime(2026, 12, 11, 17, 55, tzinfo=TZ)

    monkeypatch.setattr(service, "_now", fake_now)
    response = service.get_next_buses("VOLTA")
    assert response.reference_time == "17:55"
    assert response.day_type == "WEEKDAY"
    assert response.next_buses[0].time == "18:00"
    assert len(calls) == 1


# B. resolve_day_type ----------------------------------------------------------

@pytest.mark.parametrize(
    ("day_type", "is_holiday", "day", "expected"),
    [
        (None, False, FRIDAY, "WEEKDAY"),
        (None, False, SATURDAY, "SATURDAY"),
        (None, False, SUNDAY, "SUNDAY_HOLIDAY"),
        (None, False, MONDAY, "WEEKDAY"),
        (None, True, FRIDAY, "SUNDAY_HOLIDAY"),
        ("WEEKDAY", True, FRIDAY, "WEEKDAY"),
        ("SUNDAY_HOLIDAY", False, FRIDAY, "SUNDAY_HOLIDAY"),
    ],
)
def test_resolve_day_type(
    day_type: DayType | None,
    is_holiday: bool,
    day: date,
    expected: DayType,
) -> None:
    assert service.resolve_day_type(day_type, is_holiday, reference_date=day) == expected


# C. Busca com bisect_left -----------------------------------------------------

def test_before_first_bus() -> None:
    response = _next("IDA", time="06:00")
    assert [item.time for item in response.next_buses] == ["06:30", "06:45", "06:50"]
    assert [item.minutes_remaining for item in response.next_buses] == [30, 45, 50]
    assert response.status == "success"
    assert response.available_today_count == 3
    assert all(not item.is_tomorrow for item in response.next_buses)


def test_exact_departure_minute_is_included() -> None:
    response = _next("IDA", time="06:30", n=1)
    assert response.next_buses[0].time == "06:30"
    assert response.next_buses[0].minutes_remaining == 0


def test_duplicate_times_are_kept_in_file_order() -> None:
    response = _next("IDA", time="08:00", n=3)
    first_two = response.next_buses[:2]
    assert [item.time for item in first_two] == ["08:00", "08:00"]
    assert [item.minutes_remaining for item in first_two] == [0, 0]
    assert [item.route for item in first_two] == ["PADRAO", "AREA_SAUDE"]
    assert response.next_buses[2].time == "08:10"


def test_route_and_stops_metadata() -> None:
    departure = _next("IDA", time="06:00", n=1).next_buses[0]
    assert (departure.route, departure.has_stops) == ("AREA_SAUDE", True)

    evening = _next("VOLTA", time="17:59", n=3).next_buses
    assert [(item.time, item.route, item.has_stops) for item in evening] == [
        ("18:00", "BARAO_GERALDO", False),
        ("18:15", "PADRAO", True),
        ("18:20", "CENTRO_MEDICO", True),
    ]


# D. Fim de dia e virada (route == ALL) ---------------------------------------

def test_after_last_bus_fills_next_day() -> None:
    response = _next("IDA", time="21:00", reference_date=MONDAY)
    assert response.status == "next_day_only"
    assert response.available_today_count == 0
    assert [item.time for item in response.next_buses] == ["06:30", "06:45", "06:50"]
    assert all(item.is_tomorrow for item in response.next_buses)
    assert [item.minutes_remaining for item in response.next_buses] == [570, 585, 590]
    assert response.day_type == "WEEKDAY"


def test_partial_next_day() -> None:
    response = _next("IDA", time="20:40", reference_date=MONDAY)
    assert response.status == "partial_next_day"
    assert response.available_today_count == 1
    assert [item.time for item in response.next_buses] == ["20:45", "06:30", "06:45"]
    assert [item.is_tomorrow for item in response.next_buses] == [False, True, True]
    assert [item.minutes_remaining for item in response.next_buses] == [5, 590, 605]


def test_friday_to_saturday_rollover() -> None:
    response = _next("IDA", time="23:50", reference_date=FRIDAY)
    assert response.day_type == "WEEKDAY"
    assert [item.time for item in response.next_buses] == ["06:40", "06:50", "07:00"]
    assert all(item.is_tomorrow for item in response.next_buses)
    assert response.next_buses[0].minutes_remaining == 410


def test_saturday_to_sunday_rollover_excludes_saturday_only() -> None:
    response = _next("IDA", time="23:50", n=10, reference_date=SATURDAY)
    tomorrow = [item for item in response.next_buses if item.is_tomorrow]
    assert tomorrow[0].time == "06:40"
    assert "17:00" not in [item.time for item in tomorrow]
    assert len(service._remaining_trips("SUNDAY_HOLIDAY", "IDA", 0)) == 40


def test_sunday_to_monday_rollover() -> None:
    response = _next("IDA", time="23:50", reference_date=SUNDAY)
    assert response.day_type == "SUNDAY_HOLIDAY"
    assert [item.time for item in response.next_buses] == ["06:30", "06:45", "06:50"]


def test_forced_holiday_rolls_to_real_next_calendar_day() -> None:
    response = _next("IDA", time="23:50", is_holiday=True, reference_date=FRIDAY)
    assert response.day_type == "SUNDAY_HOLIDAY"
    assert [item.time for item in response.next_buses] == ["06:40", "06:50", "07:00"]
    assert len(service._remaining_trips("SATURDAY", "IDA", 0)) == 56


def test_rollover_when_tomorrow_has_fewer_trips_than_needed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(service._TRIPS_BY_DAY, ("SATURDAY", "IDA"), ())
    monkeypatch.setitem(service._MINUTES_BY_DAY, ("SATURDAY", "IDA"), ())
    service._remaining_trips.cache_clear()
    try:
        response = _next("IDA", time="21:00", reference_date=FRIDAY)
        assert response.status == "next_day_only"
        assert response.next_buses == []
        assert response.available_today_count == 0
    finally:
        service._remaining_trips.cache_clear()


# E. Flag saturday_only -------------------------------------------------------

def test_saturday_only_trips_are_included_on_saturday() -> None:
    response = _next("IDA", time="16:59", reference_date=SATURDAY)
    assert [item.time for item in response.next_buses] == ["17:00", "17:10", "17:20"]
    assert response.next_buses[0].minutes_remaining == 1


@pytest.mark.parametrize(
    ("direction", "first_tomorrow"),
    [("IDA", "06:30"), ("VOLTA", "07:20")],
)
def test_saturday_only_trips_are_excluded_on_sunday(
    direction: Direction, first_tomorrow: str
) -> None:
    response = _next(direction, time="16:59", reference_date=SUNDAY)
    assert response.day_type == "SUNDAY_HOLIDAY"
    assert response.status == "next_day_only"
    assert response.available_today_count == 0
    assert response.next_buses[0].time == first_tomorrow
    assert all(item.is_tomorrow for item in response.next_buses)


def test_saturday_only_trips_are_excluded_when_holiday_is_forced() -> None:
    response = _next("IDA", time="16:59", is_holiday=True, reference_date=FRIDAY)
    assert response.status == "next_day_only"
    assert "17:00" not in [item.time for item in response.next_buses]


# F. Filtro por rota (nunca avança para amanhã) -------------------------------

def test_route_with_no_trips_at_all_today() -> None:
    response = _next("IDA", time="06:00", route="CENTRO_MEDICO")
    assert response.status == "no_more_buses_today"
    assert response.next_buses == []
    assert response.available_today_count == 0
    assert response.message == "Não há mais viagens da rota CENTRO_MEDICO hoje."


def test_route_exhausted_does_not_use_tomorrow() -> None:
    # Domingo 16:59: os PADRAO das 17:00+ são saturday_only; amanhã (segunda)
    # há PADRAO às 06:45, que não deve aparecer.
    response = _next("IDA", time="16:59", route="PADRAO", reference_date=SUNDAY)
    assert response.status == "no_more_buses_today"
    assert response.next_buses == []


def test_route_limited_today() -> None:
    response = _next("VOLTA", time="23:30", route="CENTRO_MEDICO")
    assert response.status == "limited_today"
    assert response.available_today_count == 1
    assert [item.time for item in response.next_buses] == ["23:35"]
    assert response.next_buses[0].minutes_remaining == 5
    assert response.message == "Apenas 1 viagem restante hoje para a rota CENTRO_MEDICO."


def test_route_with_exactly_n_remaining_is_success() -> None:
    response = _next("IDA", time="07:25", route="AREA_SAUDE", n=3)
    assert response.status == "success"
    assert [item.time for item in response.next_buses] == ["07:25", "07:35", "07:40"]
    assert [item.minutes_remaining for item in response.next_buses] == [0, 10, 15]
    assert response.message is None


def test_route_with_more_than_n_remaining_is_success() -> None:
    response = _next("VOLTA", time="18:18", route="CENTRO_MEDICO", n=3)
    assert response.status == "success"
    assert [item.time for item in response.next_buses] == ["18:20", "18:50", "19:25"]
    assert response.available_today_count == 3


# G. Validação, cache e contrato ----------------------------------------------

@pytest.mark.parametrize("n", [0, -1, 11])
def test_invalid_n_raises(n: int) -> None:
    with pytest.raises(ValueError):
        _next("IDA", time="06:00", n=n)


@pytest.mark.parametrize("n", [1, 10])
def test_n_bounds(n: int) -> None:
    assert len(_next("IDA", time="06:00", n=n).next_buses) == n


def test_cache_uses_normalized_minute_and_does_not_mix_keys() -> None:
    service._remaining_trips.cache_clear()
    first = _next("IDA", time="8:30")
    second = _next("IDA", time="08:30")
    assert first == second
    assert first.next_buses[0] is not second.next_buses[0]
    assert service._remaining_trips.cache_info().hits == 1
    assert service._remaining_trips.cache_info().misses == 1

    _next("VOLTA", time="08:30")
    _next("IDA", time="08:30", reference_date=SATURDAY)
    assert service._remaining_trips.cache_info().hits == 1
    assert service._remaining_trips.cache_info().misses == 3
    service._remaining_trips.cache_clear()


def test_response_contract() -> None:
    response = _next("VOLTA", time="17:55")
    assert isinstance(response, NextBusesResponse)
    assert response.line == "110"
    assert response.direction == "VOLTA"
    assert response.day_type == "WEEKDAY"
    assert all(isinstance(item, BusTripItem) for item in response.next_buses)
    assert response.status in {
        "success",
        "partial_next_day",
        "next_day_only",
        "limited_today",
        "no_more_buses_today",
    }
