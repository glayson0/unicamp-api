"""
Endpoints HTTP (FastAPI) da Linha 110 (Etapa 1: apenas assinaturas).
"""

from fastapi import APIRouter, HTTPException

from bus.schemas import (
    BoundaryBusesResponse,
    Direction,
    NextBusesResponse,
    RouteType,
)

router = APIRouter(prefix="/bus/110")


@router.get("/next", response_model=NextBusesResponse)
def get_next_buses(
    direction: Direction,
    route: RouteType = "ALL",
    n: int = 3,
    time: str | None = None,
    day_type: str | None = None,
    is_holiday: bool = False,
) -> NextBusesResponse:
    """RF01: GET /bus/110/next — próximos N ônibus filtrados por direção/rota.

    - `time`: aceita "HH:MM" ou "H:MM"; inválido -> 422.
    - `n`: entre 1 e 10.
    """
    raise NotImplementedError


@router.get("/bounds", response_model=BoundaryBusesResponse)
def get_boundary_buses(
    direction: Direction,
    day_type: str | None = None,
    is_holiday: bool = False,
) -> BoundaryBusesResponse:
    """RF03: GET /bus/110/bounds — primeiro e último ônibus do tipo de dia.

    `day_type` inválido -> 422.
    """
    raise NotImplementedError


# HTTPException importado para uso futuro na tradução de erros de
# validação (422 Unprocessable Entity) — mantém o import intencional.
_ = HTTPException
