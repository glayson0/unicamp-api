"""Testes dos contratos públicos (modelos Pydantic e Literals)."""

from typing import get_args

import pytest
from pydantic import ValidationError

from bus.schemas import (
    BoundaryBusesResponse,
    BoundaryBusItem,
    BusTripItem,
    DayType,
    Direction,
    NextBusesResponse,
    NextBusStatus,
    RouteType,
)


def test_public_literals() -> None:
    assert get_args(Direction) == ("IDA", "VOLTA")
    assert get_args(DayType) == ("WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY")
    assert get_args(RouteType) == (
        "ALL",
        "PADRAO",
        "AREA_SAUDE",
        "BARAO_GERALDO",
        "CENTRO_MEDICO",
    )
    assert set(get_args(NextBusStatus)) == {
        "success",
        "partial_next_day",
        "next_day_only",
        "limited_today",
        "no_more_buses_today",
    }


def test_bus_trip_item_defaults() -> None:
    item = BusTripItem(time="06:30", minutes_remaining=0, route="PADRAO", has_stops=True)
    assert item.is_tomorrow is False
    assert set(BusTripItem.model_fields) == {
        "time",
        "minutes_remaining",
        "route",
        "has_stops",
        "is_tomorrow",
    }


def test_boundary_bus_item_has_only_static_fields() -> None:
    item = BoundaryBusItem(time="20:45", route="PADRAO", has_stops=True)
    assert set(BoundaryBusItem.model_fields) == {"time", "route", "has_stops"}
    assert item.model_dump() == {
        "time": "20:45",
        "route": "PADRAO",
        "has_stops": True,
    }


def test_next_buses_response_defaults() -> None:
    response = NextBusesResponse(
        status="success",
        direction="IDA",
        day_type="WEEKDAY",
        reference_time="06:00",
        available_today_count=3,
        next_buses=[],
    )
    assert response.line == "110"
    assert response.message is None


def test_boundary_buses_response_defaults() -> None:
    bus = BoundaryBusItem(time="06:30", route="AREA_SAUDE", has_stops=True)
    response = BoundaryBusesResponse(
        direction="IDA", day_type="WEEKDAY", first_bus=bus, last_bus=bus
    )
    assert response.line == "110"


def test_invalid_status_is_rejected() -> None:
    with pytest.raises(ValidationError):
        NextBusesResponse(
            status="invalid",
            direction="IDA",
            day_type="WEEKDAY",
            reference_time="06:00",
            available_today_count=0,
            next_buses=[],
        )
