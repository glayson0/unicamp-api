"""Testes da janela centralizada do widget (/bus/110/around)."""

from datetime import date
from typing import get_args

import pytest
from fastapi.testclient import TestClient

from bus import service
from bus.schemas import (
    NearbyBusesResponse,
    NearbyBusItem,
    NearbyStatus,
    RouteType,
)
from unicamp_api.app import app

FRIDAY_D = date(2026, 12, 11)
SATURDAY_D = date(2026, 12, 12)
MONDAY_D = date(2026, 12, 14)
client = TestClient(app)


def _around(
    direction: str,
    *,
    time: str,
    before: int = 3,
    after: int = 3,
    route: RouteType = "ALL",
    day_type: str | None = None,
    reference_date=None,
) -> NearbyBusesResponse:
    return service.get_nearby_buses(
        direction,
        before=before,
        after=after,
        route=route,
        time=time,
        day_type=day_type,
        reference_date=reference_date or FRIDAY_D,
    )


# Contratos --------------------------------------------------------------------

def test_nearby_bus_item_defaults() -> None:
    item = NearbyBusItem(time="16:15", minutes_remaining=-45, route="PADRAO", has_stops=True)
    assert item.is_tomorrow is False
    assert item.is_yesterday is False
    assert set(NearbyBusItem.model_fields) == {
        "time",
        "minutes_remaining",
        "route",
        "has_stops",
        "is_tomorrow",
        "is_yesterday",
    }


def test_nearby_response_defaults_and_status_literal() -> None:
    response = NearbyBusesResponse(
        status="success",
        direction="IDA",
        day_type="WEEKDAY",
        reference_time="17:00",
        buses=[],
        highlight_index=0,
    )
    assert response.line == "110"
    assert response.message is None
    assert set(get_args(NearbyStatus)) == {
        "success",
        "limited_today",
        "no_more_buses_today",
    }


# Janela centralizada ----------------------------------------------------------

def test_window_around_departure_matches_figma_sample() -> None:
    response = _around("IDA", time="17:00")
    assert [item.time for item in response.buses] == [
        "16:15",
        "16:30",
        "16:45",
        "17:00",
        "17:30",
        "17:50",
        "18:00",
    ]
    assert [item.minutes_remaining for item in response.buses] == [
        -45,
        -30,
        -15,
        0,
        30,
        50,
        60,
    ]
    assert response.highlight_index == 4
    highlight = response.buses[response.highlight_index - 1]
    assert (highlight.route, highlight.has_stops) == ("AREA_SAUDE", True)
    assert response.status == "success"
    assert response.day_type == "WEEKDAY"
    assert response.reference_time == "17:00"
    assert not any(item.is_yesterday or item.is_tomorrow for item in response.buses)


def test_exact_minute_highlights_next_bus() -> None:
    response = _around("IDA", time="17:01")
    assert [item.time for item in response.buses] == [
        "16:30",
        "16:45",
        "17:00",
        "17:30",
        "17:50",
        "18:00",
        "18:10",
    ]
    assert [item.minutes_remaining for item in response.buses] == [
        -31,
        -16,
        -1,
        29,
        49,
        59,
        69,
    ]
    assert response.buses[response.highlight_index - 1].time == "17:30"


def test_before_first_bus_borrows_from_real_previous_day() -> None:
    response = _around("IDA", time="06:00", reference_date=MONDAY_D)
    assert [item.time for item in response.buses] == [
        "14:10",
        "14:20",
        "14:30",
        "06:30",
        "06:45",
        "06:50",
        "07:00",
    ]
    assert [item.is_yesterday for item in response.buses] == [True] * 3 + [False] * 4
    assert [item.minutes_remaining for item in response.buses[:3]] == [
        -950,
        -940,
        -930,
    ]
    assert response.buses[response.highlight_index - 1].time == "06:30"
    assert response.status == "success"


def test_after_last_bus_borrows_from_real_next_day() -> None:
    response = _around("IDA", time="21:00", reference_date=MONDAY_D)
    assert [item.time for item in response.buses] == [
        "20:10",
        "20:30",
        "20:45",
        "06:30",
        "06:45",
        "06:50",
        "07:00",
    ]
    assert [item.is_tomorrow for item in response.buses] == [False] * 3 + [True] * 4
    assert [item.minutes_remaining for item in response.buses[3:]] == [570, 585, 590, 600]
    assert response.highlight_index == 4
    assert response.status == "success"


def test_forced_day_type_still_uses_real_calendar_transitions() -> None:
    response = _around("IDA", time="23:50", day_type="WEEKDAY", reference_date=FRIDAY_D)
    assert response.day_type == "WEEKDAY"
    assert [item.time for item in response.buses[3:]] == [
        "06:40",
        "06:50",
        "07:00",
        "07:10",
    ]
    assert all(item.is_tomorrow for item in response.buses[3:])

    saturday = _around("IDA", time="23:50", reference_date=SATURDAY_D)
    assert saturday.day_type == "SATURDAY"
    assert [item.time for item in saturday.buses[3:]] == [
        "06:40",
        "06:50",
        "07:00",
        "07:10",
    ]
    assert all(item.is_tomorrow for item in saturday.buses[3:])
    assert "19:30" in [item.time for item in saturday.buses[:3]]


def test_window_size_is_configurable() -> None:
    response = _around("IDA", time="17:00", before=0, after=1)
    assert [item.time for item in response.buses] == ["17:00", "17:30"]
    assert response.highlight_index == 1


# Filtro de rota (sem virada de dia) -------------------------------------------

def test_route_filter_without_remaining_trips() -> None:
    response = _around("VOLTA", time="23:50", route="CENTRO_MEDICO")
    assert response.status == "no_more_buses_today"
    assert response.highlight_index == 0
    assert [item.time for item in response.buses] == ["21:35", "22:10", "23:35"]
    assert not any(item.is_tomorrow or item.is_yesterday for item in response.buses)


def test_route_filter_with_single_remaining_trip_is_limited() -> None:
    response = _around("VOLTA", time="23:30", route="CENTRO_MEDICO")
    assert response.status == "limited_today"
    assert response.buses[response.highlight_index - 1].time == "23:35"


def test_route_filter_with_fewer_trips_than_requested() -> None:
    response = _around("IDA", time="16:00", route="AREA_SAUDE")
    assert response.status == "limited_today"
    assert response.message == "Apenas 1 viagem restante hoje para a rota AREA_SAUDE."
    assert response.buses[response.highlight_index - 1].time == "17:00"
    assert all(item.route == "AREA_SAUDE" for item in response.buses)


def test_route_filter_with_enough_trips_is_success() -> None:
    response = _around("IDA", time="06:00", route="PADRAO", after=1)
    assert response.status == "success"
    assert response.buses[response.highlight_index - 1].time == "06:45"


# Validação --------------------------------------------------------------------

def test_reference_time_accepts_both_formats() -> None:
    assert _around("IDA", time="8:30").reference_time == "08:30"


@pytest.mark.parametrize("bad_time", ["25:99", "12:60", "8:3", ""])
def test_invalid_time_raises_value_error(bad_time: str) -> None:
    with pytest.raises(ValueError):
        _around("IDA", time=bad_time)


@pytest.mark.parametrize(("before", "after"), [(-1, 3), (3, -1), (6, 3), (3, 6)])
def test_window_out_of_range_raises_value_error(before: int, after: int) -> None:
    with pytest.raises(ValueError):
        _around("IDA", time="17:00", before=before, after=after)


# HTTP -------------------------------------------------------------------------

def test_around_returns_success_payload() -> None:
    response = client.get(
        "/bus/110/around",
        params={"direction": "IDA", "time": "17:00", "day_type": "WEEKDAY"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {
        "status",
        "message",
        "line",
        "direction",
        "day_type",
        "reference_time",
        "buses",
        "highlight_index",
    }
    assert payload["line"] == "110"
    assert payload["highlight_index"] == 4
    assert [item["time"] for item in payload["buses"]][:4] == [
        "16:15",
        "16:30",
        "16:45",
        "17:00",
    ]
    assert set(payload["buses"][0]) == {
        "time",
        "minutes_remaining",
        "route",
        "has_stops",
        "is_tomorrow",
        "is_yesterday",
    }


@pytest.mark.parametrize(
    "params",
    [
        {"direction": "LATERAL"},
        {"direction": "IDA", "route": "INVALID"},
        {"direction": "IDA", "day_type": "FUNDAY"},
        {"direction": "IDA", "time": "25:99"},
        {"direction": "IDA", "before": -1},
        {"direction": "IDA", "after": 6},
    ],
)
def test_around_rejects_invalid_input_with_422(params: dict[str, str]) -> None:
    assert client.get("/bus/110/around", params=params).status_code == 422


def test_around_route_filter_returns_no_more_buses_today() -> None:
    response = client.get(
        "/bus/110/around",
        params={
            "direction": "VOLTA",
            "time": "23:50",
            "route": "CENTRO_MEDICO",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "no_more_buses_today"
    assert payload["highlight_index"] == 0
