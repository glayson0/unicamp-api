"""
Contratos públicos e modelos Pydantic da API (seção "Contratos e Modelos"
de REQUIREMENTS.md).
"""

from typing import Literal

from pydantic import BaseModel

Direction = Literal["IDA", "VOLTA"]
DayType = Literal["WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY"]
RouteType = Literal["ALL", "PADRAO", "AREA_SAUDE", "BARAO_GERALDO", "CENTRO_MEDICO"]
NextBusStatus = Literal[
    "success",
    "partial_next_day",
    "next_day_only",
    "limited_today",
    "no_more_buses_today",
]


class BusTripItem(BaseModel):
    time: str
    minutes_remaining: int
    route: str
    has_stops: bool
    is_tomorrow: bool = False


class BoundaryBusItem(BaseModel):
    time: str
    route: str
    has_stops: bool


class NextBusesResponse(BaseModel):
    status: NextBusStatus
    message: str | None = None
    line: str = "110"
    direction: Direction
    day_type: DayType
    reference_time: str
    available_today_count: int
    next_buses: list[BusTripItem]


class BoundaryBusesResponse(BaseModel):
    line: str = "110"
    direction: Direction
    day_type: DayType
    first_bus: BoundaryBusItem
    last_bus: BoundaryBusItem
