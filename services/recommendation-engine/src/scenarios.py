"""Motor de Recomendación · Disparadores de Escenarios A/B/C/D (§6 Documento Técnico v4).

Escenario A — Caída de NDVI:
  Detección de degradación de cobertura vegetal → reclasificación con Modelo B
  → Ficha de Decisión con causa=degradacion_cobertura.

Escenario B — Velocidad crítica en SWAT:
  Tramo de canal con velocidad > umbral → zona de carcavamiento → Ficha.

Escenario C — Predicción Modelo A > umbral en 7 días:
  Pronóstico de sedimentos supera 10 t/ha/año en horizonte de 7 d
  → escalamiento de alerta (RN-03) → Ficha.

Escenario D — Registro + medición de efectividad:
  Orquesta el flujo completo: ficha → registro → medición.
  (Los endpoints individuales viven en interventions.py)

Restricciones:
  RN-06: ningún escenario propone intervención sin Modelo B previo.
  RN-03: Escenario C puede escalar a alerta ROJO.
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .database import get_pool
from .decision_sheets import GenerateSheetRequest, ModelBFeatures, generate_sheet

log = logging.getLogger(__name__)
router = APIRouter(prefix="/scenarios", tags=["escenarios"])

ML_ENGINE_URL = os.getenv("ML_ENGINE_URL", "http://ml-engine:8000")

# Umbral de sedimentación RN-08: 10 t/ha/año ÷ 365 días ≈ 0.0274 t/ha/día
_THRESHOLD_ANNUAL_THA = 10.0
_THRESHOLD_DAILY_THA = _THRESHOLD_ANNUAL_THA / 365.0

# Escenario A: caída de NDVI considerada "crítica"
_NDVI_DROP_CRITICAL = 0.15   # > 15% drop → reclasificación

# Escenario B: velocidad de canal considerada "crítica" para carcavamiento
_VELOCITY_CRITICAL_MS = 1.5  # m/s

# Escenario C: factor de alerta (RN-03)
_ALERT_ESCALATION = {1: "VERDE", 2: "AMARILLO", 3: "ROJO", 4: "ROJO"}


# ── Request schemas ───────────────────────────────────────────────────────────

class ScenarioARequest(BaseModel):
    """Escenario A: caída de NDVI detectada."""
    subbasin_id: int = Field(..., ge=1)
    ndvi_before: float = Field(..., ge=0, le=1, description="NDVI antes del evento")
    ndvi_after: float = Field(..., ge=0, le=1, description="NDVI detectado post-evento")
    detection_date: date = Field(default_factory=date.today)
    triggered_by: str = Field("automatic", description="'automatic' | 'manual'")
    slope_mean_pct: float = 28.0
    precip_intensity_max: float = 35.0
    r_factor_annual: float = 3200.0


class ScenarioBRequest(BaseModel):
    """Escenario B: velocidad crítica en tramo de canal SWAT."""
    subbasin_id: int = Field(..., ge=1)
    channel_velocity_ms: float = Field(..., ge=0, description="Velocidad del canal (m/s)")
    discharge_m3s: float = Field(5.0, ge=0)
    detection_date: date = Field(default_factory=date.today)
    triggered_by: str = "automatic"
    slope_mean_pct: float = 30.0
    sed_annual_tha: float = 45.0


class ScenarioCRequest(BaseModel):
    """Escenario C: pronóstico Modelo A > umbral en 7 días."""
    subbasin_id: int = Field(..., ge=1)
    forecast_7d_tha: float = Field(
        ..., ge=0,
        description="Predicción Modelo A a 7 días (t/ha/día)"
    )
    forecast_p90_7d_tha: float | None = Field(None, ge=0, description="Banda p90 a 7 días")
    triggered_by: str = "automatic"
    ndvi_mean: float = 0.18
    slope_mean_pct: float = 28.0


class ScenarioDRequest(BaseModel):
    """
    Escenario D: flujo completo de intervención y medición de efectividad.
    Orquesta: ficha → registro → (simulación campo) → medición.
    """
    subbasin_id: int = Field(..., ge=1)
    solution_code: str = Field(..., description="Código solución del catálogo a registrar")
    zone_class: int = Field(..., ge=1, le=4, description="Del Modelo B")
    dominant_cause: str
    ise_value: float | None = None
    planned_start: date = Field(default_factory=date.today)
    # Simulación de medición post (en demo/test; en prod sería un step posterior)
    simulate_post_sed_tha: float | None = Field(
        None, ge=0,
        description="Si se provee, simula automáticamente la medición de efectividad"
    )


class ScenarioResponse(BaseModel):
    scenario: str
    status: str
    alert_level: str
    subbasin_id: int
    sheet_id: str | None
    event_id: str | None
    trigger_summary: str
    layer1: dict
    top_recommendation: dict | None
    validation_sello: str = "alternativa potencial sujeta a evaluación técnica"


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _fetch_model_a_7d(subbasin_id: int) -> float | None:
    """Obtiene el pronóstico p50 a 7 días del Modelo A para la subcuenca."""
    import httpx  # lazy import
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{ML_ENGINE_URL}/forecast/sediment",
                json={"subbasin_id": subbasin_id},
            )
        if resp.status_code == 200:
            data = resp.json()
            bands = data.get("bands", {})
            return bands.get("7", {}).get("p50")
    except Exception:
        pass
    return None


async def _persist_event(
    pool,
    scenario: str,
    subbasin_id: int,
    triggered_by: str,
    trigger_data: dict,
    sheet_id: str | None,
    alert_level: str,
) -> str | None:
    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO scenario_events
                    (scenario, subbasin_id, triggered_by, trigger_data, sheet_id, alert_level)
                VALUES ($1, $2, $3, $4::jsonb, $5::uuid, $6)
                RETURNING event_id::text
                """,
                scenario, subbasin_id, triggered_by,
                str(trigger_data).replace("'", '"'),
                sheet_id if sheet_id and sheet_id != "not-persisted" else None,
                alert_level,
            )
            return row["event_id"]
    except Exception as exc:
        log.warning("No se pudo persistir scenario_event: %s", exc)
        return None


async def _generate_sheet_from_features(
    subbasin_id: int,
    ndvi_mean: float,
    slope_mean_pct: float,
    sed_annual_tha: float,
    precip_intensity_max: float,
    r_factor_annual: float,
    trigger_scenario: str,
    trigger_data: dict,
    dominant_cause_override: str | None = None,
) -> dict:
    """
    Construye features para Modelo B, llama a generate_sheet (RN-06),
    devuelve el resultado serializable.
    """
    features = ModelBFeatures(
        slope_mean_pct=slope_mean_pct,
        ls_factor_mean=slope_mean_pct * 0.25,
        k_factor_mean=0.028,
        ndvi_mean=ndvi_mean,
        ndvi_p10=max(0.0, ndvi_mean - 0.08),
        precip_intensity_max=precip_intensity_max,
        precip_annual_mm=650.0,
        r_factor_annual=r_factor_annual,
        runoff_ratio=0.32,
        q_mean_m3s=6.0,
        sed_annual_tha=sed_annual_tha,
        area_km2=420.0,
        enso_oni=0.2,
        season_wet=1.0,
    )

    req = GenerateSheetRequest(
        subbasin_id=subbasin_id,
        trigger_scenario=trigger_scenario,
        trigger_data=trigger_data,
        model_b_features=features,
        top_n=8,
    )

    # Si hay override de causa (ej. escenario A → siempre degradacion_cobertura),
    # intentar con Modelo B; si no está disponible, usar override directamente.
    sheet = None
    try:
        sheet = await generate_sheet(req)
    except HTTPException as exc:
        if exc.status_code == 503 and dominant_cause_override:
            # Fallback: Modelo B no disponible → usar estimación directa
            req2 = GenerateSheetRequest(
                subbasin_id=subbasin_id,
                trigger_scenario=trigger_scenario,
                trigger_data=trigger_data,
                zone_class=3 if sed_annual_tha >= 50 else 2,
                dominant_cause=dominant_cause_override,
                ise_value=min(1.0, slope_mean_pct / 60 * 0.4 + (1 - ndvi_mean) * 0.4),
                top_n=8,
            )
            sheet = await generate_sheet(req2)
        else:
            raise

    return sheet


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/a/trigger", response_model=ScenarioResponse,
             summary="Escenario A: caída de NDVI → reclasificación → Ficha")
async def trigger_scenario_a(req: ScenarioARequest) -> ScenarioResponse:
    """
    Escenario A (§6): detección de caída de NDVI ≥ 15% en una subcuenca.

    Flujo:
      1. Verifica el delta NDVI.
      2. Clasifica la zona con Modelo B (causa=degradacion_cobertura).
      3. Genera Ficha de Decisión con alternativas de cobertura vegetal y prevención.
      4. Registra evento en scenario_events.
    """
    ndvi_delta = req.ndvi_before - req.ndvi_after
    if ndvi_delta < _NDVI_DROP_CRITICAL:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Delta NDVI={ndvi_delta:.3f} < umbral crítico {_NDVI_DROP_CRITICAL}. "
                "No se activa el Escenario A."
            ),
        )

    trigger_data = {
        "ndvi_before": req.ndvi_before,
        "ndvi_after": req.ndvi_after,
        "ndvi_delta": round(ndvi_delta, 4),
        "detection_date": str(req.detection_date),
    }

    # NDVI bajo implica erosión por degradación de cobertura
    sed_est = max(10.0, 80.0 * (1 - req.ndvi_after))

    sheet = await _generate_sheet_from_features(
        subbasin_id=req.subbasin_id,
        ndvi_mean=req.ndvi_after,
        slope_mean_pct=req.slope_mean_pct,
        sed_annual_tha=sed_est,
        precip_intensity_max=req.precip_intensity_max,
        r_factor_annual=req.r_factor_annual,
        trigger_scenario="A",
        trigger_data=trigger_data,
        dominant_cause_override="degradacion_cobertura",
    )

    zone_class = sheet.layer1.zone_class
    alert_level = _ALERT_ESCALATION[zone_class]

    pool = await get_pool()
    event_id = await _persist_event(
        pool, "A", req.subbasin_id, req.triggered_by,
        trigger_data, sheet.sheet_id, alert_level,
    )

    top = sheet.layer2[0] if sheet.layer2 else None
    return ScenarioResponse(
        scenario="A",
        status="triggered",
        alert_level=alert_level,
        subbasin_id=req.subbasin_id,
        sheet_id=sheet.sheet_id,
        event_id=event_id,
        trigger_summary=(
            f"Caída de NDVI {req.ndvi_before:.3f}→{req.ndvi_after:.3f} "
            f"(Δ={ndvi_delta:.3f}) en subcuenca {req.subbasin_id}. "
            f"Zona reclasificada: {sheet.layer1.zone_label}. "
            f"Causa dominante: {sheet.layer1.dominant_cause}."
        ),
        layer1={
            "zone_class": sheet.layer1.zone_class,
            "zone_label": sheet.layer1.zone_label,
            "dominant_cause": sheet.layer1.dominant_cause,
            "ise_value": sheet.layer1.ise_value,
        },
        top_recommendation={
            "rank": top.rank, "code": top.code, "name": top.name,
            "composite_score": top.composite_score,
            "validation_sello": top.validation_sello,
        } if top else None,
    )


@router.post("/b/trigger", response_model=ScenarioResponse,
             summary="Escenario B: velocidad crítica SWAT → carcavamiento → Ficha")
async def trigger_scenario_b(req: ScenarioBRequest) -> ScenarioResponse:
    """
    Escenario B (§6): velocidad de canal > 1.5 m/s en simulación SWAT.

    Indica riesgo de carcavamiento → genera Ficha con alternativas de retención.
    """
    if req.channel_velocity_ms < _VELOCITY_CRITICAL_MS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Velocidad {req.channel_velocity_ms:.2f} m/s < umbral {_VELOCITY_CRITICAL_MS} m/s. "
                "No se activa el Escenario B."
            ),
        )

    trigger_data = {
        "channel_velocity_ms": req.channel_velocity_ms,
        "discharge_m3s": req.discharge_m3s,
        "detection_date": str(req.detection_date),
        "velocity_exceedance_ms": round(req.channel_velocity_ms - _VELOCITY_CRITICAL_MS, 3),
    }

    sheet = await _generate_sheet_from_features(
        subbasin_id=req.subbasin_id,
        ndvi_mean=0.18,
        slope_mean_pct=req.slope_mean_pct,
        sed_annual_tha=req.sed_annual_tha,
        precip_intensity_max=40.0,
        r_factor_annual=3500.0,
        trigger_scenario="B",
        trigger_data=trigger_data,
        dominant_cause_override="carcavamiento",
    )

    zone_class = sheet.layer1.zone_class
    alert_level = _ALERT_ESCALATION[zone_class]

    pool = await get_pool()
    event_id = await _persist_event(
        pool, "B", req.subbasin_id, req.triggered_by,
        trigger_data, sheet.sheet_id, alert_level,
    )

    top = sheet.layer2[0] if sheet.layer2 else None
    return ScenarioResponse(
        scenario="B",
        status="triggered",
        alert_level=alert_level,
        subbasin_id=req.subbasin_id,
        sheet_id=sheet.sheet_id,
        event_id=event_id,
        trigger_summary=(
            f"Velocidad de canal {req.channel_velocity_ms:.2f} m/s "
            f"(Q={req.discharge_m3s:.1f} m³/s) excede umbral crítico de {_VELOCITY_CRITICAL_MS} m/s. "
            f"Riesgo de carcavamiento en subcuenca {req.subbasin_id}. "
            f"Zona: {sheet.layer1.zone_label}."
        ),
        layer1={
            "zone_class": sheet.layer1.zone_class,
            "zone_label": sheet.layer1.zone_label,
            "dominant_cause": sheet.layer1.dominant_cause,
            "ise_value": sheet.layer1.ise_value,
        },
        top_recommendation={
            "rank": top.rank, "code": top.code, "name": top.name,
            "composite_score": top.composite_score,
            "validation_sello": top.validation_sello,
        } if top else None,
    )


@router.post("/c/trigger", response_model=ScenarioResponse,
             summary="Escenario C: Modelo A 7d > umbral → escalamiento de alerta (RN-03)")
async def trigger_scenario_c(req: ScenarioCRequest) -> ScenarioResponse:
    """
    Escenario C (§6): pronóstico del Modelo A supera el umbral en 7 días.

    Si forecast_7d_tha > 0.0274 t/ha/día (≡ 10 t/ha/año), escala la alerta
    según RN-03 y genera Ficha de Decisión.
    """
    if req.forecast_7d_tha <= _THRESHOLD_DAILY_THA:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Pronóstico 7d = {req.forecast_7d_tha:.5f} t/ha/día ≤ umbral "
                f"{_THRESHOLD_DAILY_THA:.5f}. No se activa el Escenario C."
            ),
        )

    # Sed anual equivalente para Modelo B
    sed_annual_equiv = req.forecast_7d_tha * 365

    trigger_data = {
        "forecast_7d_tha": req.forecast_7d_tha,
        "forecast_p90_7d_tha": req.forecast_p90_7d_tha,
        "threshold_daily_tha": _THRESHOLD_DAILY_THA,
        "exceedance_factor": round(req.forecast_7d_tha / _THRESHOLD_DAILY_THA, 2),
    }

    sheet = await _generate_sheet_from_features(
        subbasin_id=req.subbasin_id,
        ndvi_mean=req.ndvi_mean,
        slope_mean_pct=req.slope_mean_pct,
        sed_annual_tha=sed_annual_equiv,
        precip_intensity_max=45.0,
        r_factor_annual=4000.0,
        trigger_scenario="C",
        trigger_data=trigger_data,
        dominant_cause_override="erosion_laminar",
    )

    zone_class = sheet.layer1.zone_class
    alert_level = _ALERT_ESCALATION[zone_class]

    pool = await get_pool()
    event_id = await _persist_event(
        pool, "C", req.subbasin_id, req.triggered_by,
        trigger_data, sheet.sheet_id, alert_level,
    )

    top = sheet.layer2[0] if sheet.layer2 else None
    return ScenarioResponse(
        scenario="C",
        status="triggered",
        alert_level=alert_level,
        subbasin_id=req.subbasin_id,
        sheet_id=sheet.sheet_id,
        event_id=event_id,
        trigger_summary=(
            f"Modelo A predice {req.forecast_7d_tha:.5f} t/ha/día a 7 días "
            f"({trigger_data['exceedance_factor']}× el umbral de {_THRESHOLD_ANNUAL_THA} t/ha/año). "
            f"Alerta escalada a {alert_level} (RN-03). "
            f"Zona: {sheet.layer1.zone_label}."
        ),
        layer1={
            "zone_class": sheet.layer1.zone_class,
            "zone_label": sheet.layer1.zone_label,
            "dominant_cause": sheet.layer1.dominant_cause,
            "ise_value": sheet.layer1.ise_value,
        },
        top_recommendation={
            "rank": top.rank, "code": top.code, "name": top.name,
            "composite_score": top.composite_score,
            "validation_sello": top.validation_sello,
        } if top else None,
    )


@router.post("/d/trigger", response_model=dict,
             summary="Escenario D: orquestar registro + medición de efectividad")
async def trigger_scenario_d(req: ScenarioDRequest) -> dict:
    """
    Escenario D (§6): flujo completo de intervención.

      1. Genera Ficha de Decisión (RN-06).
      2. Registra la intervención con baseline automático (RF-22).
      3. Si se provee simulate_post_sed_tha, simula la medición de efectividad
         y actualiza el catálogo (RF-23, updated_from_field=TRUE).
    """
    from .interventions import InterventionRegister, MeasureEffectivenessRequest
    from .interventions import register_intervention, measure_effectiveness

    # Paso 1: Generar Ficha de Decisión
    sheet_req = GenerateSheetRequest(
        subbasin_id=req.subbasin_id,
        trigger_scenario="D",
        trigger_data={"solution_code": req.solution_code},
        zone_class=req.zone_class,
        dominant_cause=req.dominant_cause,
        ise_value=req.ise_value,
        top_n=8,
    )
    sheet = await generate_sheet(sheet_req)

    # Paso 2: Registrar intervención (baseline automático)
    int_req = InterventionRegister(
        solution_code=req.solution_code,
        subbasin_id=req.subbasin_id,
        sheet_id=sheet.sheet_id if sheet.sheet_id != "not-persisted" else None,
        planned_start=req.planned_start,
        notes="Registrado vía Escenario D",
    )
    intervention = await register_intervention(int_req)

    # Paso 3: Medición de efectividad (opcional — sólo en demo/simulación)
    measurement: dict | None = None
    if req.simulate_post_sed_tha is not None:
        meas_req = MeasureEffectivenessRequest(
            post_sed_tha=req.simulate_post_sed_tha,
            notes="Medición simulada vía Escenario D",
        )
        measurement_out = await measure_effectiveness(
            intervention.intervention_id, meas_req
        )
        measurement = measurement_out.model_dump()

    pool = await get_pool()
    event_id = await _persist_event(
        pool, "D", req.subbasin_id, "manual",
        {"solution_code": req.solution_code, "simulate_post": req.simulate_post_sed_tha},
        sheet.sheet_id, "VERDE",
    )

    return {
        "scenario": "D",
        "status": "completed" if measurement else "registered",
        "sheet_id": sheet.sheet_id,
        "intervention_id": intervention.intervention_id,
        "event_id": event_id,
        "baseline_sed_tha": intervention.baseline_sed_tha,
        "measurement": measurement,
        "catalog_updated": measurement.get("catalog_updated", False) if measurement else False,
        "layer1": {
            "zone_class": sheet.layer1.zone_class,
            "zone_label": sheet.layer1.zone_label,
            "dominant_cause": sheet.layer1.dominant_cause,
        },
        "top_recommendation": {
            "code": sheet.layer2[0].code,
            "name": sheet.layer2[0].name,
            "composite_score": sheet.layer2[0].composite_score,
            "validation_sello": sheet.layer2[0].validation_sello,
        } if sheet.layer2 else None,
        "validation_sello": "alternativa potencial sujeta a evaluación técnica",
    }


@router.get("/history", response_model=list[dict], summary="Historial de eventos")
async def scenario_history(
    scenario: str | None = None,
    limit: int = 20,
) -> list[dict]:
    """Lista el historial de eventos disparados (todos o filtrados por escenario)."""
    pool = await get_pool()
    conditions = []
    params: list[Any] = []

    if scenario:
        params.append(scenario.upper())
        conditions.append(f"scenario = ${len(params)}")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)

    async with pool.acquire() as conn:
        try:
            rows = await conn.fetch(
                f"""
                SELECT
                    event_id::text, scenario, subbasin_id,
                    triggered_by, alert_level, resolved,
                    sheet_id::text, created_at::text
                FROM scenario_events
                {where}
                ORDER BY created_at DESC
                LIMIT ${len(params)}
                """,
                *params,
            )
        except Exception:
            return []
    return [dict(r) for r in rows]
