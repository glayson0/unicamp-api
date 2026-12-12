# unicamp-api

API Python para utilitários da Unicamp. Atualmente expõe os horários da Linha 110
(Moradia Estudantil ↔ Campus), com dados estáticos e cache em memória.

## Instalação e execução

```bash
python -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/uvicorn unicamp_api.app:app --reload
```

A documentação interativa fica em `http://localhost:8000/docs`.

## Endpoints

- `GET /bus/110/next`: próximos ônibus. Parâmetros: `direction` (obrigatório),
  `route` (padrão `ALL`), `n` (1–10, padrão `3`), `time` (`"HH:MM"` ou `"H:MM"`),
  `day_type`, `is_holiday`.
- `GET /bus/110/bounds`: primeiro e último ônibus. Parâmetros: `direction`
  (obrigatório), `day_type`, `is_holiday`.

Sem `day_type`/`is_holiday`, o tipo de dia é derivado da data atual em
`America/Sao_Paulo`. Entradas inválidas retornam `422 Unprocessable Entity`.

## Testes e lint

```bash
.venv/bin/python -m pytest -q
.venv/bin/python -m ruff check src tests
```

## Estrutura

- `src/bus/data/bus110.py`: grade hardcoded da Linha 110.
- `src/bus/service.py`: lógica pura de busca, cache e cálculo (US01–US03).
- `src/bus/router.py`: endpoints HTTP e tradução de erros para 422.
- `src/unicamp_api/app.py`: aplicação FastAPI (ponto de entrada do uvicorn).
- `tests/`: testes unitários, de contrato e HTTP.
