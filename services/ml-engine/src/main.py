"""SedAlert-AB · ml-engine · FastAPI Sprint 8.

Endpoints:
  POST /ingest              → inserta lectura en TimescaleDB
  GET  /readings            → últimas N lecturas con nivel de alerta
  GET  /health              → health check
  POST /forecast/sediment   → pronóstico XGBoost 3/7/15 días (RN-10, RN-18)
  POST /forecast/train      → disparar (re)entrenamiento Modelo A
  GET  /forecast/model-info → metadata + limitaciones del modelo activo
  POST /nl/query            → consulta en lenguaje natural (§7.4, RF-11)
  GET  /nl/examples         → ejemplos de preguntas soportadas
  GET  /alerts              → historial de alertas con filtros (RN-05)
"""

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated

from fastapi import FastAPI, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .alerts import get_alert_level
from .database import get_pool, close_pool
from .models import (
    HealthResponse,
    IngestResponse,
    SensorReadingIn,
    SensorReadingOut,
)
from .rasters import router as rasters_router
from .swat import router as swat_router
from .forecast import router as forecast_router
from .classify import router as classify_router
from .nl_query import router as nl_router

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    # Pre-cargar Modelo A y Modelo B al arrancar
    for model_name, loader in [
        ("Modelo A", lambda: __import__(
            "src.models.model_a_forecast.predict", fromlist=["get_forecaster"]
        ).get_forecaster()),
        ("Modelo B", lambda: __import__(
            "src.models.model_b_classifier.predict", fromlist=["get_classifier"]
        ).get_classifier()),
    ]:
        try:
            obj = loader()
            if not obj.is_ready:
                log.warning("%s no disponible al arrancar. Ejecutar /*/train.", model_name)
        except Exception as exc:
            log.warning("No se pudo pre-cargar %s: %s", model_name, exc)
    yield
    await close_pool()


app = FastAPI(
    title="SedAlert-AB · ML Engine",
    description=(
        "Ingesta IoT + rasters GIS + SWAT+ + Pronóstico + Clasificación + "
        "Consulta NL (Sprint 8). "
        "RF-08/09: Modelo A XGBoost + Modelo B Random Forest. "
        "RF-11: NL Query (§7.4). RN-10: bandas p10-p90. RN-18: 3/7/15 días."
    ),
    version="0.8.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(rasters_router)
app.include_router(swat_router)
app.include_router(forecast_router)
app.include_router(classify_router)
app.include_router(nl_router)


@app.get("/health", response_model=HealthResponse, tags=["sistema"])
async def health() -> HealthResponse:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            count: int = await conn.fetchval(
                "SELECT COUNT(*) FROM sensor_readings "
                "WHERE time > NOW() - INTERVAL '1 hour'"
            )
        return HealthResponse(status="ok", db="connected", readings_last_hour=count)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"DB unavailable: {exc}") from exc


@app.post("/ingest", response_model=IngestResponse, status_code=201, tags=["datos"])
async def ingest(reading: SensorReadingIn) -> IngestResponse:
    pool = await get_pool()
    ts = reading.time or datetime.now(timezone.utc)
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO sensor_readings
                (time, sensor_id, sensor_type, location, value, unit, is_anomaly, source)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            ts,
            reading.sensor_id,
            reading.sensor_type,
            reading.location,
            reading.value,
            reading.unit,
            reading.is_anomaly,
            reading.source,
        )
    return IngestResponse(status="ok", time=ts)


@app.get("/readings", response_model=list[SensorReadingOut], tags=["datos"])
async def get_readings(
    n: Annotated[int, Query(ge=1, le=1000, description="Número de lecturas")] = 50,
    sensor_type: Annotated[str | None, Query(description="Filtrar por tipo")] = None,
    location: Annotated[str | None, Query(description="Filtrar por ubicación")] = None,
    hours: Annotated[int, Query(ge=1, le=168, description="Ventana temporal en horas")] = 24,
) -> list[SensorReadingOut]:
    pool = await get_pool()

    conditions = ["time > NOW() - ($1 * INTERVAL '1 hour')"]
    args: list = [hours]

    if sensor_type:
        args.append(sensor_type)
        conditions.append(f"sensor_type = ${len(args)}")
    if location:
        args.append(location)
        conditions.append(f"location = ${len(args)}")

    args.append(n)
    where = " AND ".join(conditions)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT time, sensor_id, sensor_type, location, value, unit, is_anomaly, source
            FROM sensor_readings
            WHERE {where}
            ORDER BY time DESC
            LIMIT ${len(args)}
            """,
            *args,
        )

    return [
        SensorReadingOut(
            **dict(r),
            alert_level=get_alert_level(r["sensor_type"], r["value"]),
        )
        for r in rows
    ]


@app.get("/alerts", tags=["alertas"])
async def get_alerts(
    level: Annotated[str | None, Query(description="AMARILLO o ROJO")] = None,
    sensor_type: Annotated[str | None, Query()] = None,
    hours: Annotated[int, Query(ge=1, le=720)] = 24,
    unacked_only: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[dict]:
    """Historial de alertas registradas (RN-05). Tabla poblada por notifications service."""
    pool = await get_pool()
    conditions = ["created_at > NOW() - ($1 * INTERVAL '1 hour')"]
    args: list = [hours]

    if level:
        args.append(level.upper())
        conditions.append(f"alert_level = ${len(args)}")
    if sensor_type:
        args.append(sensor_type)
        conditions.append(f"sensor_type = ${len(args)}")
    if unacked_only:
        conditions.append("acknowledged = FALSE")

    args.append(limit)
    where = " AND ".join(conditions)

    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                f"""
                SELECT alert_id::text, sensor_id, sensor_type, location,
                       measured_value, unit, threshold_value, alert_level,
                       reading_time::text, ntfy_sent, email_sent,
                       acknowledged, acknowledged_at::text,
                       acknowledged_by, created_at::text
                FROM alerts
                WHERE {where}
                ORDER BY created_at DESC
                LIMIT ${len(args)}
                """,
                *args,
            )
        return [dict(r) for r in rows]
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Error consultando alertas: {exc}") from exc
