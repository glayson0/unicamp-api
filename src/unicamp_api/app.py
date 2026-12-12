"""Aplicação FastAPI: ponto de entrada para uvicorn (`unicamp_api.app:app`)."""

from fastapi import FastAPI

from bus.router import router as bus_router

app = FastAPI(title="unicamp-api", version="0.1.0")
app.include_router(bus_router)
