"""SedAlert-AB · Notifications Service · v1.0.0

Motor de alertas (RF-15, RN-02 a RN-05):
  - Evalúa lecturas de sensores cada 30s
  - Dispara ntfy (push) + email (Mailpit) al superar umbrales RN-01/02/03
  - Registra toda alerta AMARILLO/ROJO en tabla alerts (RN-05)
  - RN-02/RN-03: alertas ROJO notifican a AUTODEMA + ANA

Endpoints:
  GET  /health          → estado del servicio + stats de alertas
  GET  /alerts          → historial de alertas con filtros
  POST /alerts/test     → disparar alerta de prueba (testing/demo)
  POST /alerts/{id}/ack → reconocer una alerta
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import asyncpg
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .alert_engine import poll_loop, create_pool, _evaluate, _register_alert
from .channels.ntfy_channel import send_ntfy
from .channels.email_channel import send_email

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _pool
    _pool = await create_pool()
    log.info("Pool de alertas conectado.")
    # Inicia el loop de polling en background
    task = asyncio.create_task(poll_loop(_pool))
    try:
        yield
    finally:
        task.cancel()
        await _pool.close()


app = FastAPI(
    title="SedAlert-AB · Notifications",
    description="Motor de alertas ntfy+email (RF-15, RN-02–RN-05).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── /health ───────────────────────────────────────────────────────────────────

@app.get("/health", tags=["sistema"])
async def health() -> dict:
    try:
        async with _pool.acquire() as conn:
            total = await conn.fetchval("SELECT COUNT(*) FROM alerts") or 0
            rojo = await conn.fetchval(
                "SELECT COUNT(*) FROM alerts WHERE alert_level='ROJO'"
            ) or 0
            unacked = await conn.fetchval(
                "SELECT COUNT(*) FROM alerts WHERE acknowledged=FALSE"
            ) or 0
        return {
            "status": "ok",
            "db": "connected",
            "alerts_total": total,
            "alerts_rojo": rojo,
            "alerts_unacknowledged": unacked,
        }
    except Exception as exc:
        raise HTTPException(503, f"DB unavailable: {exc}") from exc


# ── GET /alerts ───────────────────────────────────────────────────────────────

@app.get("/alerts", tags=["alertas"])
async def list_alerts(
    level: str | None = Query(None, description="AMARILLO o ROJO"),
    sensor_type: str | None = Query(None),
    location: str | None = Query(None),
    hours: int = Query(24, ge=1, le=720),
    unacked_only: bool = Query(False, description="Solo alertas sin reconocer"),
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict]:
    conditions = ["created_at > NOW() - ($1 * INTERVAL '1 hour')"]
    args: list = [hours]

    if level:
        args.append(level.upper())
        conditions.append(f"alert_level = ${len(args)}")
    if sensor_type:
        args.append(sensor_type)
        conditions.append(f"sensor_type = ${len(args)}")
    if location:
        args.append(location)
        conditions.append(f"location ILIKE ${len(args)}")
    if unacked_only:
        conditions.append("acknowledged = FALSE")

    args.append(limit)
    where = " AND ".join(conditions)

    try:
        async with _pool.acquire() as conn:
            rows = await conn.fetch(
                f"""
                SELECT alert_id::text, sensor_id, sensor_type, location,
                       measured_value, unit, threshold_value, alert_level,
                       reading_time::text, ntfy_sent, email_sent,
                       acknowledged, acknowledged_at::text,
                       acknowledged_by, resolution_notes,
                       created_at::text
                FROM alerts
                WHERE {where}
                ORDER BY created_at DESC
                LIMIT ${len(args)}
                """,
                *args,
            )
        return [dict(r) for r in rows]
    except Exception as exc:
        raise HTTPException(503, f"Error consultando alertas: {exc}") from exc


# ── POST /alerts/test ─────────────────────────────────────────────────────────

class TestAlertRequest(BaseModel):
    sensor_type: str = "turbidity"
    location: str = "bocatoma_aguada_blanca"
    value: float = 250.0
    unit: str = "NTU"
    sensor_id: str = "test_sensor_001"


@app.post("/alerts/test", status_code=201, tags=["alertas"])
async def test_alert(req: TestAlertRequest) -> dict:
    """
    Simula una lectura para probar el motor de alertas (demo / CI).
    Dispara ntfy + email y registra en alerts.
    Criterio de aceptación Sprint 8: 250 NTU → ROJO → ntfy + DB.
    """
    alert_level, threshold = _evaluate(req.sensor_type, req.value)
    if not alert_level:
        return {
            "status": "no_alert",
            "message": f"{req.value} {req.unit} no supera ningún umbral.",
            "alert_level": "VERDE",
        }

    ntfy_ok, email_ok = await asyncio.gather(
        send_ntfy(alert_level, req.sensor_type, req.location, req.value, req.unit, threshold),
        send_email(alert_level, req.sensor_type, req.location, req.value, req.unit, threshold),
    )

    async with _pool.acquire() as conn:
        alert_id = await _register_alert(
            conn,
            sensor_id=req.sensor_id,
            sensor_type=req.sensor_type,
            location=req.location,
            value=req.value,
            unit=req.unit,
            threshold=threshold,
            alert_level=alert_level,
            reading_time=datetime.now(timezone.utc),
            ntfy_ok=ntfy_ok,
            email_ok=email_ok,
        )

    return {
        "status": "alert_fired",
        "alert_level": alert_level,
        "alert_id": alert_id,
        "ntfy_sent": ntfy_ok,
        "email_sent": email_ok,
        "threshold": threshold,
    }


# ── POST /alerts/{id}/ack ─────────────────────────────────────────────────────

class AckRequest(BaseModel):
    acknowledged_by: str
    resolution_notes: str | None = None


@app.post("/alerts/{alert_id}/ack", tags=["alertas"])
async def acknowledge_alert(alert_id: str, req: AckRequest) -> dict:
    """Reconocer una alerta (operador AUTODEMA) — RN-05."""
    now = datetime.now(timezone.utc)
    async with _pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE alerts
            SET acknowledged = TRUE,
                acknowledged_at = $1,
                acknowledged_by = $2,
                resolution_notes = $3
            WHERE alert_id = $4::uuid AND acknowledged = FALSE
            RETURNING alert_id::text, alert_level, sensor_type
            """,
            now, req.acknowledged_by, req.resolution_notes, alert_id,
        )
    if not row:
        raise HTTPException(404, "Alerta no encontrada o ya reconocida.")
    return {
        "status": "acknowledged",
        "alert_id": str(row["alert_id"]),
        "alert_level": row["alert_level"],
        "sensor_type": row["sensor_type"],
        "acknowledged_by": req.acknowledged_by,
        "acknowledged_at": now.isoformat(),
    }
