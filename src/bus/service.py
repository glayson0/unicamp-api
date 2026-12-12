"""
Lógica pura de busca e cálculo da Linha 110 (Etapa 1: apenas assinaturas).

Convenções (ver AGENTS.md / REQUIREMENTS.md):
- Fuso horário obrigatório: zoneinfo.ZoneInfo("America/Sao_Paulo").
- Cache com functools.lru_cache indexado pelo minuto inteiro (0..1439).
- Sem I/O de disco ou banco de dados em tempo de requisição.
"""

from functools import lru_cache
from typing import Literal

from bus.schemas import (
    BoundaryBusesResponse,
    Direction,
    NextBusesResponse,
    NextBusStatus,
    RouteType,
)


def parse_time(time_str: str) -> int:
    """Converte `"H:MM"` ou `"HH:MM"` em minutos desde 00:00 (0..1439).

    Levanta ValueError para formatos ou valores inválidos
    (ex.: "25:99", "12:60"); o router traduz em HTTP 422.
    """
    raise NotImplementedError


@lru_cache(maxsize=None)
def _minute_key(minutes: int) -> int:
    """Chave de cache normalizada (domínio finito 0..1439, sem TTL)."""
    raise NotImplementedError


def resolve_day_type(
    day_type: Literal["WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY"] | None = None,
    is_holiday: bool = False,
) -> Literal["WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY"]:
    # TODO: aceitar data de referência opcional para detecção automática
    """Resolve o tipo de dia público a partir do override ou da data atual
    (America/Sao_Paulo), aplicando `is_holiday`.

    Traduz SATURDAY/SUNDAY_HOLIDAY para o tipo interno WEEKEND.
    """
    raise NotImplementedError


def get_next_buses(
    direction: Direction,
    route: RouteType = "ALL",
    n: int = 3,
    time: str | None = None,
    day_type: Literal["WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY"] | None = None,
    is_holiday: bool = False,
) -> NextBusesResponse:
    """Retorna os próximos N ônibus a partir do horário informado (ou agora,
    em America/Sao_Paulo).

    Regras (RF01–RF05):
    - route == "ALL": completa até N com a grade do dia seguinte
      (is_tomorrow=True) quando restam menos de N viagens hoje.
    - route != "ALL": nunca avança para o dia seguinte; status
      "no_more_buses_today" (lista vazia) ou "limited_today".
    - Virada de dia considera o calendário real do dia seguinte
      (Sex->Sáb, Sáb->Dom, Dom->Seg); feriado forçado assume a semana normal.
    """
    raise NotImplementedError


def get_boundary_buses(
    direction: Direction,
    day_type: Literal["WEEKDAY", "SATURDAY", "SUNDAY_HOLIDAY"] | None = None,
    is_holiday: bool = False,
) -> BoundaryBusesResponse:
    """Retorna o primeiro e o último ônibus do tipo de dia informado
    (RF03), apenas dados estáticos (time, route, has_stops).

    Status de disponibilidade derivados não se aplicam aqui; qualquer
    status fora do domínio de NextBusStatus não é emitido por esta função.
    """
    raise NotImplementedError
