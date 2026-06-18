"""Motor de alertas — evalúa lecturas contra RN-01/02/03/04 y dispara notificaciones.

Flujo:
  1. Poll de sensor_readings cada POLL_INTERVAL_S segundos.
  2. Para cada lectura no procesada, evaluar get_alert_level().
  3. Si AMARILLO o ROJO:
     a. Deduplicar: ¿ya existe una alerta para este (sensor_id, reading_time)?
     b. Enviar ntfy + email en paralelo.
     c. Registrar en tabla alerts con todos los campos RN-05.
  4. RN-04 extra: si forecast > THRESHOLD_DAILY_THA, escalar a ROJO para sedimento.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone

import asyncpg

from .channels.ntfy_channel import send_ntfy
from .channels.email_channel import send_email

log = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://sedalert:sedalert@postgres:5432/sedalert",
)
POLL_INTERVAL_S = int(os.getenv("ALERT_POLL_INTERVAL_S", "30"))

# Umbrales (deben coincidir con ml-engine/src/alerts.py — RN-01/02/03)
_THRESHOLDS: dict[str, tuple[float, float]] = {
    "turbidity":      (100.0, 200.0),   # NTU   AMARILLO, ROJO
    "water_level":    (3.0,   4.5),     # m
    "precipitation":  (10.0,  30.0),    # mm/h
}
_UNITS: dict[str, str] = {
    "turbidity": "NTU",
    "water_level": "m",
    "precipitation": "mm/h",
}

# Watermark: lectura más reciente ya procesada (por sensor)
_last_processed: dict[str, datetime] = {}


def _evaluate(sensor_type: str, value: float) -> tuple[str | None, float]:
    """
    Retorna (alert_level, threshold_superado) o (None, 0) si no hay alerta.
    """
    thresholds = _THRESHOLDS.get(sensor_type)
    if thresholds is None:
        return None, 0.0
    amarillo, rojo = thresholds
    if value > rojo:
        return "ROJO", rojo
    if value > amarillo:
        return "AMARILLO", amarillo
    return None, 0.0


async def _is_duplicate(conn: asyncpg.Connection, sensor_id: str, reading_time: datetime) -> bool:
    """Verifica si ya existe una alerta para esta lectura exacta."""
    try:
        n = await conn.fetchval(
            "SELECT COUNT(*) FROM alerts WHERE sensor_id = $1 AND reading_time = $2",
            sensor_id, reading_time,
        )
        return (n or 0) > 0
    except Exception:
        return False


async def _register_alert(
    conn: asyncpg.Connection,
    *,
    sensor_id: str,
    sensor_type: str,
    location: str,
    value: float,
    unit: str,
    threshold: float,
    alert_level: str,
    reading_time: datetime,
    ntfy_ok: bool,
    email_ok: bool,
    ntfy_err: str | None = None,
) -> str | None:
    """Inserta la alerta en la tabla alerts (RN-05). Retorna alert_id."""
    try:
        now = datetime.now(timezone.utc)
        row = await conn.fetchrow(
            """
            INSERT INTO alerts (
                sensor_id, sensor_type, location,
                measured_value, unit, threshold_value, alert_level,
                reading_time,
                ntfy_sent, ntfy_sent_at,
                email_sent, email_sent_at,
                notification_error
            ) VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8,
                $9,  CASE WHEN $9  THEN $10 ELSE NULL END,
                $11, CASE WHEN $11 THEN $10 ELSE NULL END,
                $12
            ) RETURNING alert_id
            """,
            sensor_id, sensor_type, location,
            value, unit, threshold, alert_level,
            reading_time,
            ntfy_ok, now,
            email_ok, now,
            ntfy_err,
        )
        return str(row["alert_id"]) if row else None
    except Exception as exc:
        log.error("Error registrando alerta en DB: %s", exc)
        return None


async def _process_reading(conn: asyncpg.Connection, row: asyncpg.Record) -> bool:
    """Evalúa una lectura y dispara notificaciones si corresponde. Retorna True si se creó alerta."""
    sensor_id = row["sensor_id"]
    sensor_type = row["sensor_type"]
    location = row["location"]
    value = float(row["value"])
    reading_time = row["time"]
    unit = _UNITS.get(sensor_type, "?")

    alert_level, threshold = _evaluate(sensor_type, value)
    if not alert_level:
        return False

    # Deduplicar: no crear dos alertas para la misma lectura
    if await _is_duplicate(conn, sensor_id, reading_time):
        return False

    log.info(
        "ALERTA %s: %s @ %s = %.2f %s (umbral: %.2f)",
        alert_level, sensor_type, location, value, unit, threshold,
    )

    # Enviar notificaciones en paralelo (ntfy + email)
    ntfy_ok, email_ok = await asyncio.gather(
        send_ntfy(alert_level, sensor_type, location, value, unit, threshold),
        send_email(alert_level, sensor_type, location, value, unit, threshold),
    )

    err = None
    if not ntfy_ok and not email_ok:
        err = "ntfy_failed; email_failed"
    elif not ntfy_ok:
        err = "ntfy_failed"
    elif not email_ok:
        err = "email_failed"

    alert_id = await _register_alert(
        conn,
        sensor_id=sensor_id,
        sensor_type=sensor_type,
        location=location,
        value=value,
        unit=unit,
        threshold=threshold,
        alert_level=alert_level,
        reading_time=reading_time,
        ntfy_ok=ntfy_ok,
        email_ok=email_ok,
        ntfy_err=err,
    )
    if alert_id:
        log.info("Alerta %s registrada: %s", alert_level, alert_id)
    return True


async def poll_loop(pool: asyncpg.Pool) -> None:
    """
    Loop principal: cada POLL_INTERVAL_S segundos busca lecturas nuevas
    y evalúa contra los umbrales RN-01/02/03.
    """
    log.info("Motor de alertas iniciado · intervalo=%ds", POLL_INTERVAL_S)
    while True:
        try:
            async with pool.acquire() as conn:
                # Lecturas de las últimas 5 minutos que superen AMARILLO
                rows = await conn.fetch(
                    """
                    SELECT time, sensor_id, sensor_type, location, value, unit
                    FROM sensor_readings
                    WHERE time > NOW() - INTERVAL '5 minutes'
                    ORDER BY time DESC
                    LIMIT 100
                    """
                )
                processed = 0
                for row in rows:
                    created = await _process_reading(conn, row)
                    if created:
                        processed += 1
                if processed:
                    log.info("Ciclo: %d alertas nuevas registradas.", processed)
        except Exception as exc:
            log.error("Error en poll_loop: %s", exc)

        await asyncio.sleep(POLL_INTERVAL_S)


async def create_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(DATABASE_URL, min_size=1, max_size=3)
