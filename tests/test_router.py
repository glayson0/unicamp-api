"""Testes HTTP dos endpoints da Linha 110 (camada FastAPI)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from bus import service
from unicamp_api.app import app

TZ = ZoneInfo("America/Sao_Paulo")
client = TestClient(app)


def test_next_returns_success_payload() -> None:
    response = client.get(
        "/bus/110/next",
        params={"direction": "IDA", "time": "06:00", "day_type": "WEEKDAY"},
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
        "available_today_count",
        "next_buses",
    }
    assert payload["status"] == "success"
    assert payload["message"] is None
    assert payload["line"] == "110"
    assert payload["reference_time"] == "06:00"
    assert payload["available_today_count"] == 3
    assert [item["time"] for item in payload["next_buses"]] == [
        "06:30",
        "06:45",
        "06:50",
    ]
    assert set(payload["next_buses"][0]) == {
        "time",
        "minutes_remaining",
        "route",
        "has_stops",
        "is_tomorrow",
    }


def test_next_normalizes_time_without_leading_zero() -> None:
    response = client.get(
        "/bus/110/next",
        params={"direction": "IDA", "time": "8:30", "day_type": "WEEKDAY"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["reference_time"] == "08:30"
    assert payload["next_buses"][0]["time"] == "08:30"
    assert payload["next_buses"][0]["minutes_remaining"] == 0


@pytest.mark.parametrize("bad_time", ["25:99", "12:60", "8:3", "", "08-30"])
def test_next_rejects_invalid_time_with_422(bad_time: str) -> None:
    response = client.get(
        "/bus/110/next", params={"direction": "IDA", "time": bad_time}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("n", [0, -1, 11])
def test_next_rejects_out_of_range_n_with_422(n: int) -> None:
    response = client.get(
        "/bus/110/next", params={"direction": "IDA", "n": n}
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"direction": "LATERAL"},
        {"direction": "IDA", "route": "INVALID"},
        {"direction": "IDA", "day_type": "FUNDAY"},
    ],
)
def test_next_rejects_invalid_enums_with_422(params: dict[str, str]) -> None:
    assert client.get("/bus/110/next", params=params).status_code == 422


def test_next_applies_holiday_flag() -> None:
    response = client.get(
        "/bus/110/next",
        params={"direction": "IDA", "time": "16:59", "is_holiday": "true"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["day_type"] == "SUNDAY_HOLIDAY"
    assert payload["status"] == "next_day_only"
    assert all(item["is_tomorrow"] for item in payload["next_buses"])


def test_next_forced_day_type_uses_real_next_calendar_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    friday = datetime(2026, 12, 11, 12, 0, tzinfo=TZ)

    def fake_now() -> datetime:
        return friday

    monkeypatch.setattr(service, "_now", fake_now)
    response = client.get(
        "/bus/110/next",
        params={
            "direction": "IDA",
            "time": "23:50",
            "day_type": "SUNDAY_HOLIDAY",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["day_type"] == "SUNDAY_HOLIDAY"
    assert [item["time"] for item in payload["next_buses"]] == [
        "06:40",
        "06:50",
        "07:00",
    ]
    assert [item["route"] for item in payload["next_buses"]] == ["PADRAO"] * 3
    assert all(item["is_tomorrow"] for item in payload["next_buses"])


def test_next_forced_weekday_at_friday_night_shows_saturday(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regressão do relato: sem `time`, 23:58 de sexta + day_type=WEEKDAY."""

    def fake_now() -> datetime:
        return datetime(2026, 12, 11, 23, 58, tzinfo=TZ)

    monkeypatch.setattr(service, "_now", fake_now)
    response = client.get(
        "/bus/110/next", params={"direction": "IDA", "day_type": "WEEKDAY"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["reference_time"] == "23:58"
    assert payload["status"] == "next_day_only"
    assert [item["time"] for item in payload["next_buses"]] == [
        "06:40",
        "06:50",
        "07:00",
    ]
    assert "AREA_SAUDE" not in [item["route"] for item in payload["next_buses"]]


def test_next_holiday_flag_rolls_to_real_calendar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    friday = datetime(2026, 12, 11, 12, 0, tzinfo=TZ)

    def fake_now() -> datetime:
        return friday

    monkeypatch.setattr(service, "_now", fake_now)
    response = client.get(
        "/bus/110/next",
        params={"direction": "IDA", "time": "23:50", "is_holiday": "true"},
    )
    assert response.status_code == 200
    assert response.json()["next_buses"][0]["time"] == "06:40"


def test_next_route_filter_does_not_roll_over() -> None:
    response = client.get(
        "/bus/110/next",
        params={
            "direction": "VOLTA",
            "time": "23:30",
            "route": "CENTRO_MEDICO",
            "day_type": "WEEKDAY",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "limited_today"
    assert payload["available_today_count"] == 1
    assert [item["time"] for item in payload["next_buses"]] == ["23:35"]


def test_bounds_returns_static_metadata() -> None:
    response = client.get(
        "/bus/110/bounds", params={"direction": "IDA", "day_type": "WEEKDAY"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"line", "direction", "day_type", "first_bus", "last_bus"}
    assert payload["line"] == "110"
    assert payload["direction"] == "IDA"
    assert payload["day_type"] == "WEEKDAY"
    assert payload["first_bus"] == {
        "time": "06:30",
        "route": "AREA_SAUDE",
        "has_stops": True,
    }
    assert payload["last_bus"] == {
        "time": "20:45",
        "route": "PADRAO",
        "has_stops": True,
    }


def test_bounds_holiday_flag_uses_sunday_schedule() -> None:
    response = client.get(
        "/bus/110/bounds", params={"direction": "IDA", "is_holiday": "true"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["day_type"] == "SUNDAY_HOLIDAY"
    assert payload["last_bus"]["time"] == "14:30"


@pytest.mark.parametrize(
    "params",
    [{"direction": "INVALID"}, {"direction": "IDA", "day_type": "FUNDAY"}],
)
def test_bounds_rejects_invalid_enums_with_422(params: dict[str, str]) -> None:
    assert client.get("/bus/110/bounds", params=params).status_code == 422


@pytest.mark.parametrize(
    ("weekday", "expected"),
    [(4, "WEEKDAY"), (5, "SATURDAY"), (6, "SUNDAY_HOLIDAY")],
)
def test_endpoints_default_to_sao_paulo_date(
    monkeypatch: pytest.MonkeyPatch, weekday: int, expected: str
) -> None:
    day = datetime(2026, 12, 11, 12, 0, tzinfo=TZ)

    def fake_now() -> datetime:
        return day + timedelta(days=weekday - day.weekday())

    monkeypatch.setattr(service, "_now", fake_now)
    response = client.get("/bus/110/bounds", params={"direction": "IDA"})
    assert response.status_code == 200
    assert response.json()["day_type"] == expected
