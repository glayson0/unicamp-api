# DECISIONS.md — Registro de Decisões de Arquitetura

Este documento registra as principais decisões de design do projeto, conforme
definido em `AGENTS.md` e `docs/REQUIREMENTS.md`.

## D001 — Fuso horário fixo: `America/Sao_Paulo`
**Data:** 2026-12-11
Toda computação de "agora" e dia da semana usa `zoneinfo.ZoneInfo("America/Sao_Paulo")`.
Nunca `datetime.now()` sem timezone.

## D002 — Representação dupla de tempo pré-computada
**Data:** 2026-12-11
Cada viagem em `src/bus/data/bus110.py` armazena `minutes: int` (0–1439) e
`time: str` (`"HH:MM"`). Viagens após a meia-noite não existem. Permite busca
binária com `bisect.bisect_left` e retorno direto sem conversão em tempo de
requisição.

## D003 — Grade única de fim de semana com `saturday_only`
**Data:** 2026-12-11
Sábado e Domingo/Feriado compartilham a mesma grade (`day_type="WEEKEND"`).
Viagens exclusivas de sábado recebem a flag `saturday_only: bool`. A camada
`service.py` traduz os tipos públicos (`SATURDAY`, `SUNDAY_HOLIDAY`) para
`WEEKEND` e filtra a flag quando for Domingo ou Feriado.

## D004 — Sem banco de dados nem calendário hardcoded
**Data:** 2026-12-11
Horários permanecem hardcoded e ordenados em `src/bus/data/<linha>.py` (zero
I/O de disco). Feriados e recessos são controlados apenas pelo parâmetro
`is_holiday` / override `day_type` na requisição.

## D005 — Tipagem estrita e validação 422
**Data:** 2026-12-11
Type hints nativos do Python 3.10+ e modelos Pydantic. Entradas de horário
(`"HH:MM"` ou `"H:MM"`) inválidas (ex.: `"25:99"`) retornam
`422 Unprocessable Entity`.

## D006 — Funções puras + cache de domínio finito
**Data:** 2026-12-11
Lógica em `service.py` como funções puras com `functools.lru_cache`. A chave de
cache é o minuto inteiro normalizado (0–1439), domínio finito — sem
invalidação por TTL e sem dependências externas pesadas.

## D007 — Etapa 1: contratos antes da lógica
**Data:** 2026-12-11
A fundação do repositório cria apenas os contratos (`schemas.py` com os
modelos exatos do REQUIREMENTS.md) e assinaturas vazias
(`NotImplementedError`) em `service.py` e `router.py`. A lógica de negócio
será implementada em etapas subsequentes, sempre precedida da cobertura de
testes de casos de borda definida em AGENTS.md.

## D008 — US03 sem cache e sem campos relativos
**Data:** 2026-12-11
`get_boundary_buses` reutiliza o índice imutável por `(day_type, direction)`,
sem `bisect`, sem chave de minuto e sem virada de dia (RF04 é exclusivo de
`/next`). O retorno contém apenas `time`, `route` e `has_stops`, e aceita
`reference_date` keyword-only para testes determinísticos.

## D009 — Camada HTTP e ponto de composição
**Data:** 2026-12-11
`src/bus/router.py` valida enums por `Literal` (422 automático), restringe `n`
com `Query(ge=1, le=10)` e traduz `ValueError` do serviço em
`HTTPException(422)`. A instância `FastAPI` vive em `src/unicamp_api/app.py`
(`unicamp_api.app:app`), deixando a agregação de futuros módulos (ex.:
Bandejão) fora do pacote `bus`.

## D010 — Endpoint `/around` para o widget do AIO Launcher
**Data:** 2026-12-12
O design do Figma mostra três horários antes e três depois do ônibus
destacado, o que `/next` não fornece. Criamos `GET /bus/110/around`, que
devolve `before` viagens passadas + a próxima + `after` seguintes. O contrato
de `/next` permanece intacto: viagens passadas usam `NearbyBusItem` (novo),
com `minutes_remaining` negativo e `is_yesterday`/`is_tomorrow`; o próximo
ônibus é indicado por `highlight_index` (1-based, `0` quando não há).
O preenchimento com o dia real anterior/seguinte ocorre apenas com
`route=ALL`; com filtro de rota vale a regra RF04 (sem virada de dia).
