"""
Endpoints HTTP (FastAPI) da Linha 110.

A validação de enums é feita pelos tipos `Literal` dos parâmetros (422
automático); erros de domínio levantados pelo serviço (time/n inválidos)
são traduzidos para 422 aqui na camada HTTP.
"""

from fastapi import APIRouter, HTTPException, Query

from bus import service
from bus.schemas import (
    BoundaryBusesResponse,
    DayType,
    Direction,
    NearbyBusesResponse,
    NextBusesResponse,
    RouteType,
)

router = APIRouter(prefix="/bus/110")


@router.get("/next", response_model=NextBusesResponse)
def get_next_buses(
    direction: Direction,
    route: RouteType = "ALL",
    n: int = Query(default=3, ge=1, le=10),
    time: str | None = None,
    day_type: DayType | None = None,
    is_holiday: bool = False,
) -> NextBusesResponse:
    """RF01/RF02: próximos N ônibus filtrados por direção e rota."""
    try:
        return service.get_next_buses(
            direction=direction,
            route=route,
            n=n,
            time=time,
            day_type=day_type,
            is_holiday=is_holiday,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/around", response_model=NearbyBusesResponse)
def get_nearby_buses(
    direction: Direction,
    before: int = Query(default=3, ge=0, le=5),
    after: int = Query(default=3, ge=0, le=5),
    route: RouteType = "ALL",
    time: str | None = None,
    day_type: DayType | None = None,
    is_holiday: bool = False,
) -> NearbyBusesResponse:
    """Janela do widget: ônibus passados, próximo destacado e seguintes."""
    try:
        return service.get_nearby_buses(
            direction=direction,
            before=before,
            after=after,
            route=route,
            time=time,
            day_type=day_type,
            is_holiday=is_holiday,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/bounds", response_model=BoundaryBusesResponse)
def get_boundary_buses(
    direction: Direction,
    day_type: DayType | None = None,
    is_holiday: bool = False,
) -> BoundaryBusesResponse:
    """RF03: primeiro e último ônibus do tipo de dia informado."""
    try:
        return service.get_boundary_buses(
            direction=direction,
            day_type=day_type,
            is_holiday=is_holiday,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
