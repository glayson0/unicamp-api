"""
Lógica pura de busca e cálculo da Linha 110 (US01–US03).

Convenções (ver AGENTS.md / REQUIREMENTS.md):
- Fuso horário obrigatório: zoneinfo.ZoneInfo("America/Sao_Paulo").
- Cache com functools.lru_cache indexado pelo minuto inteiro (0..1439).
- Sem I/O de disco ou banco de dados em tempo de requisição.
"""

import re
from bisect import bisect_left
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from bus.data.bus110 import BUS_110_SCHEDULE, BusTripData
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

_TIMEZONE = ZoneInfo("America/Sao_Paulo")
_MINUTES_PER_DAY = 1440
_MAX_N = 10
_TIME_PATTERN = re.compile(r"([0-9]{1,2}):([0-9]{2})")
_PUBLIC_DAY_TYPES: tuple[DayType, ...] = ("WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY")
_DIRECTIONS: tuple[Direction, ...] = ("IDA", "VOLTA")
_INDEX_KEYS: tuple[tuple[DayType, Direction], ...] = tuple(
    (day_type, direction)
    for day_type in _PUBLIC_DAY_TYPES
    for direction in _DIRECTIONS
)


def _build_index() -> tuple[
    dict[tuple[DayType, Direction], tuple[BusTripData, ...]],
    dict[tuple[DayType, Direction], tuple[int, ...]],
]:
    """Indexa a grade única em memória por (tipo de dia público, direção).

    SATURDAY e SUNDAY_HOLIDAY compartilham o tipo interno WEEKEND; as viagens
    com `saturday_only` entram apenas no índice de SÁBADO.
    """
    grouped: dict[tuple[DayType, Direction], list[BusTripData]] = {
        key: [] for key in _INDEX_KEYS
    }
    for trip in BUS_110_SCHEDULE:
        if trip.day_type == "WEEKDAY":
            targets: tuple[DayType, ...] = ("WEEKDAY",)
        elif trip.saturday_only:
            targets = ("SATURDAY",)
        else:
            targets = ("SATURDAY", "SUNDAY_HOLIDAY")
        for day_type in targets:
            grouped[(day_type, trip.direction)].append(trip)

    trips = {key: tuple(value) for key, value in grouped.items()}
    minutes = {
        key: tuple(trip.minutes for trip in value) for key, value in trips.items()
    }
    return trips, minutes


_TRIPS_BY_DAY, _MINUTES_BY_DAY = _build_index()
_CACHE_SIZE = len(_INDEX_KEYS) * _MINUTES_PER_DAY


def _now() -> datetime:
    """Único ponto de leitura do relógio (substituível nos testes)."""
    return datetime.now(_TIMEZONE)


def parse_time(time_str: str) -> int:
    """Converte `"H:MM"` ou `"HH:MM"` em minutos desde 00:00 (0..1439).

    Levanta ValueError para formatos ou valores inválidos
    (ex.: "25:99", "12:60"); o router traduz em HTTP 422.
    """
    match = _TIME_PATTERN.fullmatch(time_str)
    if match is None:
        raise ValueError(f"Horário inválido: {time_str!r}. Use 'HH:MM' ou 'H:MM'.")

    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59:
        raise ValueError(f"Horário inválido: {time_str!r}.")
    return hours * 60 + minutes


def _format_minutes(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _day_type_from_date(day: date) -> DayType:
    """Tipo de dia público derivado do calendário real (ignora overrides)."""
    weekday = day.weekday()
    if weekday == 5:
        return "SATURDAY"
    if weekday == 6:
        return "SUNDAY_HOLIDAY"
    return "WEEKDAY"


@lru_cache(maxsize=_CACHE_SIZE)
def _remaining_trips(
    day_type: DayType, direction: Direction, minute: int
) -> tuple[BusTripData, ...]:
    """Viagens restantes a partir de `minute` (domínio finito 0..1439)."""
    position = bisect_left(_MINUTES_BY_DAY[(day_type, direction)], minute)
    return _TRIPS_BY_DAY[(day_type, direction)][position:]


def resolve_day_type(
    day_type: DayType | None = None,
    is_holiday: bool = False,
    *,
    reference_date: date | None = None,
) -> DayType:
    """Resolve o tipo de dia público a partir do override ou da data atual
    (America/Sao_Paulo), aplicando `is_holiday`.

    A tradução para o tipo interno WEEKEND (e o filtro de `saturday_only`)
    acontece na construção do índice, não aqui.
    """
    if day_type is not None:
        return day_type
    if is_holiday:
        return "SUNDAY_HOLIDAY"
    today = reference_date if reference_date is not None else _now().date()
    return _day_type_from_date(today)


def _trip_item(trip: BusTripData, minutes_remaining: int, is_tomorrow: bool) -> BusTripItem:
    return BusTripItem(
        time=trip.time,
        minutes_remaining=minutes_remaining,
        route=trip.route,
        has_stops=trip.has_stops,
        is_tomorrow=is_tomorrow,
    )


def get_next_buses(
    direction: Direction,
    route: RouteType = "ALL",
    n: int = 3,
    time: str | None = None,
    day_type: DayType | None = None,
    is_holiday: bool = False,
    *,
    reference_date: date | None = None,
) -> NextBusesResponse:
    """Retorna os próximos N ônibus a partir do horário informado (ou agora,
    em America/Sao_Paulo).

    Regras (RF01–RF05):
    - route == "ALL": completa até N com a grade do dia seguinte
      (is_tomorrow=True) quando restam menos de N viagens hoje.
    - route != "ALL": nunca avança para o dia seguinte; status
      "no_more_buses_today" (lista vazia) ou "limited_today".
    - Virada de dia: com `day_type` forçado e sem `reference_date`, amanhã é
      WEEKDAY; nos demais casos usa o calendário real (Sex->Sáb, Sáb->Dom,
      Dom->Seg), inclusive quando o feriado é forçado por `is_holiday`.
    """
    if not 1 <= n <= _MAX_N:
        raise ValueError(f"n deve estar entre 1 e {_MAX_N}; recebido: {n}")

    now = _now()
    reference_minutes = parse_time(time) if time is not None else now.hour * 60 + now.minute
    today = reference_date if reference_date is not None else now.date()
    resolved_day_type = resolve_day_type(day_type, is_holiday, reference_date=today)
    # RF04: um `day_type` forçado sem data não está ancorado no calendário real,
    # então o dia seguinte assume a grade de dia útil. Com data (ou apenas
    # is_holiday), a virada segue o calendário real da semana seguinte.
    tomorrow_type = (
        "WEEKDAY"
        if day_type is not None and reference_date is None
        else _day_type_from_date(today + timedelta(days=1))
    )

    reference_time = _format_minutes(reference_minutes)
    today_trips = _remaining_trips(resolved_day_type, direction, reference_minutes)

    if route != "ALL":
        matching = [trip for trip in today_trips if trip.route == route][:n]
        count = len(matching)
        if count == n:
            status: NextBusStatus = "success"
            message = None
        elif count == 0:
            status = "no_more_buses_today"
            message = f"Não há mais viagens da rota {route} hoje."
        else:
            status = "limited_today"
            noun = "viagem restante" if count == 1 else "viagens restantes"
            message = f"Apenas {count} {noun} hoje para a rota {route}."

        return NextBusesResponse(
            status=status,
            message=message,
            direction=direction,
            day_type=resolved_day_type,
            reference_time=reference_time,
            available_today_count=count,
            next_buses=[
                _trip_item(trip, trip.minutes - reference_minutes, False)
                for trip in matching
            ],
        )

    today_part = today_trips[:n]
    count = len(today_part)
    items = [
        _trip_item(trip, trip.minutes - reference_minutes, False)
        for trip in today_part
    ]

    if count < n:
        tomorrow_trips = _remaining_trips(tomorrow_type, direction, 0)[: n - count]
        items.extend(
            _trip_item(
                trip, trip.minutes + _MINUTES_PER_DAY - reference_minutes, True
            )
            for trip in tomorrow_trips
        )
        status = "partial_next_day" if count else "next_day_only"
        message = (
            f"Restam apenas {count} ônibus hoje; completando com o dia seguinte."
            if count
            else "Não há mais ônibus hoje; exibindo o primeiro ônibus de amanhã."
        )
    else:
        status = "success"
        message = None

    return NextBusesResponse(
        status=status,
        message=message,
        direction=direction,
        day_type=resolved_day_type,
        reference_time=reference_time,
        available_today_count=count,
        next_buses=items,
    )


def get_boundary_buses(
    direction: Direction,
    day_type: DayType | None = None,
    is_holiday: bool = False,
    *,
    reference_date: date | None = None,
) -> BoundaryBusesResponse:
    """Retorna o primeiro e o último ônibus do tipo de dia informado (RF03).

    Usa apenas dados estáticos (`time`, `route`, `has_stops`): não há horário
    de referência, minutos restantes, virada de dia nem cache de minuto.
    O tipo de dia segue a mesma precedência de `resolve_day_type`.
    """
    resolved_day_type = resolve_day_type(
        day_type, is_holiday, reference_date=reference_date
    )
    trips = _TRIPS_BY_DAY[(resolved_day_type, direction)]
    if not trips:
        raise ValueError(
            f"Grade vazia para {resolved_day_type}/{direction}; "
            "verifique os dados da Linha 110."
        )

    def to_item(trip: BusTripData) -> BoundaryBusItem:
        return BoundaryBusItem(
            time=trip.time, route=trip.route, has_stops=trip.has_stops
        )

    return BoundaryBusesResponse(
        direction=direction,
        day_type=resolved_day_type,
        first_bus=to_item(trips[0]),
        last_bus=to_item(trips[-1]),
    )
