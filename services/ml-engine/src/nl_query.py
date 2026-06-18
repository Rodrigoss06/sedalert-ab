"""SedAlert-AB · Consulta en Lenguaje Natural (§7.4, RF-15, RF-11).

Router FastAPI. Lógica pura en nl_logic.py (testeable sin FastAPI).

Ejemplo soportado (§7.4 Documento Técnico v4):
  "¿Cuál es el pronóstico de sedimentación en los próximos 7 días
   para la zona de la bocatoma y qué intervenciones recomienda el sistema?"
  → intent: combined_fc_recommend
  → combina /forecast/sediment + /classify/zone + POST /recommendations/zone
"""

from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .database import get_pool
from .nl_logic import (
    normalize,
    classify_intent,
    parse_subbasin,
    parse_horizon_days,
    format_forecast,
    format_classify,
    format_recommend,
    format_status,
    format_alert_history,
    format_combined,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/nl", tags=["lenguaje-natural"])

REC_ENGINE_URL = os.getenv("REC_ENGINE_URL", "http://recommendation-engine:8001")


# ── Schemas ───────────────────────────────────────────────────────────────────

class NLQueryRequest(BaseModel):
    question: str = Field(
        ..., min_length=5, max_length=500,
        description="Pregunta en español sobre el estado de la cuenca",
        examples=[
            "¿Cuál es el pronóstico de sedimentación en los próximos 7 días "
            "para la zona de la bocatoma y qué intervenciones recomienda el sistema?",
            "¿Qué riesgo tiene la subcuenca Sumbay Alta?",
            "¿Qué intervenciones recomienda el sistema para zona Crítica?",
        ],
    )
    subbasin_id: int | None = Field(
        None, ge=1, le=10,
        description="Forzar subcuenca (si no se detecta de la pregunta)",
    )


class NLQueryResponse(BaseModel):
    question: str
    intent: str
    entities: dict
    answer: str
    data: dict | None
    confidence: float
    response_ms: int
    validation_sello: str | None = None
    created_at: str


# ── Lecturas de DB ────────────────────────────────────────────────────────────

async def _get_latest_readings(pool, n: int = 10) -> list[dict]:
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT sensor_type, location, value, unit, time::text
                FROM sensor_readings
                ORDER BY time DESC
                LIMIT $1
                """,
                n,
            )
        return [dict(r) for r in rows]
    except Exception:
        return []


async def _get_forecast_data(pool, subbasin_id: int) -> dict | None:
    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT
                    AVG(sed_simulado) * 365 AS sed_annual,
                    AVG(q_simulado)          AS q_mean,
                    MAX(precip_mm)           AS precip_max
                FROM swat_outputs so
                JOIN swat_runs sr ON sr.run_id = so.run_id
                WHERE so.subbasin_id = $1
                  AND sr.run_id = (SELECT run_id FROM swat_runs ORDER BY started_at DESC LIMIT 1)
                """,
                subbasin_id,
            )
        if row and row["sed_annual"] is not None:
            return {
                "sed_annual_tha": round(float(row["sed_annual"]), 2),
                "q_mean_m3s": round(float(row["q_mean"]), 3) if row["q_mean"] else None,
                "precip_max_mm": round(float(row["precip_max"]), 1) if row["precip_max"] else None,
            }
    except Exception:
        pass
    return None


async def _get_alert_history(pool, limit: int = 10) -> list[dict]:
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT alert_level, sensor_type, location,
                       measured_value, unit, created_at::text
                FROM alerts
                ORDER BY created_at DESC
                LIMIT $1
                """,
                limit,
            )
            return [dict(r) for r in rows]
    except Exception:
        return []


# ── Endpoint principal ────────────────────────────────────────────────────────

@router.post(
    "/query",
    response_model=NLQueryResponse,
    summary="Consulta en lenguaje natural sobre el estado de la cuenca (§7.4, RF-15)",
)
async def nl_query(req: NLQueryRequest) -> NLQueryResponse:
    """
    Responde preguntas en español sobre el estado de la cuenca combinando:
    - Modelo A (pronóstico sedimentos XGBoost)
    - Modelo B (clasificación de zonas Random Forest)
    - Motor de Recomendación (Fichas de Decisión §8)
    - Sensores IoT (lecturas en tiempo real)

    Parser por REGLAS (RF-11 — sin LLM en MVP).

    Pregunta ejemplo §7.4:
      "¿Cuál es el pronóstico de sedimentación en los próximos 7 días
       para la zona de la bocatoma y qué intervenciones recomienda el sistema?"
    """
    t0 = time.monotonic()
    text = normalize(req.question)

    intent, confidence = classify_intent(text)
    subbasin_id, subbasin_name = parse_subbasin(text, req.subbasin_id)
    horizon = parse_horizon_days(text)

    entities = {
        "subbasin_id": subbasin_id,
        "subbasin_name": subbasin_name,
        "horizon_days": horizon,
    }

    pool = await get_pool()
    swat_data = None
    readings: list[dict] = []
    hist: list[dict] = []
    data: dict = {"intent": intent, "entities": entities}
    validation_sello: str | None = None

    if intent in ("forecast", "classify", "recommend", "combined_fc_recommend"):
        swat_data = await _get_forecast_data(pool, subbasin_id)
        data["swat_data"] = swat_data

    if intent == "status":
        readings = await _get_latest_readings(pool)
        data["readings"] = readings[:5]

    if intent == "alert_history":
        hist = await _get_alert_history(pool)
        data["alert_history"] = hist

    if intent == "combined_fc_recommend":
        answer, validation_sello = format_combined(
            subbasin_name, horizon, swat_data, REC_ENGINE_URL
        )
    elif intent == "forecast":
        answer = format_forecast(subbasin_name, horizon, swat_data)
    elif intent == "classify":
        answer = format_classify(subbasin_name, swat_data)
    elif intent == "recommend":
        answer = format_recommend(subbasin_name, swat_data, REC_ENGINE_URL)
        validation_sello = "alternativa potencial sujeta a evaluación técnica"
    elif intent == "status":
        answer = format_status(readings)
    elif intent == "alert_history":
        answer = format_alert_history(hist)
    else:
        answer = (
            "No pude interpretar la pregunta con certeza. "
            "Intenta con: '¿Cuál es el pronóstico de sedimentación en Bocatoma?', "
            "'¿Qué riesgo tiene Sumbay Alta?', "
            "'¿Qué recomienda el sistema para zonas críticas?', "
            "'¿Cuál es el estado actual de los sensores?'"
        )

    elapsed = int((time.monotonic() - t0) * 1000)

    try:
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO nl_queries
                    (question, intent, entities, answer, data_snapshot, confidence, response_ms)
                VALUES ($1, $2, $3::jsonb, $4, $5::jsonb, $6, $7)
                """,
                req.question, intent,
                json.dumps(entities), answer,
                json.dumps({k: v for k, v in data.items() if k not in ("readings",)}),
                confidence, elapsed,
            )
    except Exception as exc:
        log.debug("No se pudo guardar NL query en DB: %s", exc)

    return NLQueryResponse(
        question=req.question,
        intent=intent,
        entities=entities,
        answer=answer,
        data=data,
        confidence=round(confidence, 3),
        response_ms=elapsed,
        validation_sello=validation_sello,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/examples", tags=["lenguaje-natural"],
            summary="Ejemplos de preguntas soportadas (§7.4)")
async def nl_examples() -> list[dict]:
    return [
        {
            "intent": "combined_fc_recommend",
            "example": (
                "¿Cuál es el pronóstico de sedimentación en los próximos 7 días "
                "para la zona de la bocatoma y qué intervenciones recomienda el sistema?"
            ),
            "description": "Pregunta compuesta §7.4: pronóstico + recomendaciones",
        },
        {
            "intent": "forecast",
            "example": "¿Cuánto sedimento se espera en Sumbay Alta en los próximos 15 días?",
            "description": "Pronóstico Modelo A",
        },
        {
            "intent": "classify",
            "example": "¿Cuál es el nivel de riesgo de erosión en la subcuenca Imata Oeste?",
            "description": "Clasificación Modelo B",
        },
        {
            "intent": "recommend",
            "example": "¿Qué obras o medidas recomienda el sistema para una zona Crítica?",
            "description": "Recomendaciones del Motor (RF-21)",
        },
        {
            "intent": "status",
            "example": "¿Cuál es el estado actual de turbidez en la bocatoma?",
            "description": "Lecturas IoT en tiempo real",
        },
        {
            "intent": "alert_history",
            "example": "¿Cuántas alertas rojas ha habido en las últimas horas?",
            "description": "Historial de alertas (RN-05)",
        },
    ]
