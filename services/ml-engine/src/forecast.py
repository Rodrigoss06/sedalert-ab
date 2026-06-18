"""SedAlert-AB · ml-engine · Endpoints de pronóstico — Modelo A (RF-08, RN-09, RN-10, RN-18).

POST /forecast/sediment   → predicciones a 3, 7, 15 días con banda p10-p90
POST /forecast/train      → dispara (re)entrenamiento del Modelo A
GET  /forecast/model-info → metadata del modelo activo + limitaciones
"""

from __future__ import annotations

import logging
import os
from datetime import date
from typing import Annotated

import numpy as np
import pandas as pd
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

from .database import get_pool
from .models.model_a_forecast.features import (
    FEATURE_COLS,
    HORIZONS,
    add_lagged_features,
    add_precipitation_features,
    add_temporal_features,
)
from .models.model_a_forecast.predict import (
    ForecastResult,
    HorizonForecast,
    BOCATOMA_AREA_HA,
    THRESHOLD_DAILY_THA,
    _interpolate_daily,
    _compute_t_arr,
    get_forecaster,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/forecast", tags=["pronóstico"])

# ── Schemas Pydantic ────────────────────────────────────────────────────────

class ForecastRequest(BaseModel):
    """
    Parámetros de entrada para el pronóstico de sedimentos.
    Si se omiten features_override, el sistema los construye desde la DB.
    """
    subbasin_id: int = Field(5, description="ID de subcuenca (1–5). Default: Bocatoma_Outlet")
    forecast_date: date | None = Field(None, description="Fecha base. Default: última fecha en DB")
    features_override: dict[str, float] | None = Field(
        None, description="Sobreescribir features manualmente (para pruebas)"
    )


class HorizonForecastOut(BaseModel):
    horizon_days: int
    p10: float
    p50: float
    p90: float
    unit: str


class ForecastResponse(BaseModel):
    subbasin_id: int
    forecast_date: str
    forecasts: list[HorizonForecastOut]
    veas_15d_t: float = Field(description="VEAS: Volumen Estimado de Aporte de Sedimentos (t)")
    t_arr_days: int | None = Field(
        description="T_arr: días hasta superar umbral sostenible RN-08 (None si no se supera)"
    )
    model_version: str
    dataset_limitations: list[str]
    disclaimer: str


class TrainResponse(BaseModel):
    status: str
    message: str


class ModelInfoResponse(BaseModel):
    model_name: str
    version: str
    horizons: list[int]
    n_features: int
    metrics: dict[str, float]
    limitations: list[str]
    disclaimer: str


# ── Helpers ─────────────────────────────────────────────────────────────────

async def _build_features_from_db(subbasin_id: int) -> pd.DataFrame | None:
    """
    Carga los últimos 45 días de outputs SWAT para construir features.
    Retorna None si no hay datos en DB.
    """
    pool = await get_pool()
    async with pool.acquire() as conn:
        view_exists = await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM information_schema.views "
            "WHERE table_name = 'swat_latest_run')"
        )
        if not view_exists:
            return None

        rows = await conn.fetch(
            """
            SELECT fecha, subbasin_id, area_km2,
                   precip_mm, et_mm, sw_mm,
                   COALESCE(surq_mm, 0) AS surq_mm,
                   q_simulado, sed_simulado
            FROM swat_latest_run
            WHERE subbasin_id = $1
            ORDER BY fecha DESC
            LIMIT 45
            """,
            subbasin_id,
        )

    if not rows:
        return None

    df = pd.DataFrame([dict(r) for r in rows])
    df["fecha"] = pd.to_datetime(df["fecha"])
    df = df.sort_values("fecha").reset_index(drop=True)
    df["gis_id"] = subbasin_id

    # Añadir covariables sintéticas (NDVI, ENSO, R-factor, clima)
    from .models.model_a_forecast.dataset import _ndvi, _enso_oni, _r_factor
    import math

    def _add_covars(row: pd.Series) -> pd.Series:
        d = row["fecha"].date()
        doy = d.timetuple().tm_yday
        area = float(row.get("area_km2", 400))
        precip = float(row.get("precip_mm", 0))
        elev = 4000.0
        tmax = 12.0 - elev * 0.006 + 4.0 * math.sin(2 * math.pi * (doy - 80) / 365)
        return pd.Series({
            "tmax_c": round(tmax, 1),
            "wind_ms": 3.5,
            "ndvi": _ndvi(d, area),
            "enso_oni": _enso_oni(d),
            "r_factor": _r_factor(precip),
        })

    extra = df.apply(_add_covars, axis=1)
    df = pd.concat([df, extra], axis=1)
    return df


def _build_features_synthetic(subbasin_id: int = 5) -> pd.DataFrame:
    """Fallback: genera features sintéticos para demo sin DB."""
    from .models.model_a_forecast.dataset import build_seed_dataset
    from datetime import timedelta

    today = date.today()
    start = today.replace(year=today.year - 1)
    df = build_seed_dataset(dsn=None, start=start, end=today)
    return df[df["gis_id"] == subbasin_id].copy()


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/sediment", response_model=ForecastResponse, summary="Pronóstico de sedimentos")
async def forecast_sediment(request: ForecastRequest) -> ForecastResponse:
    """
    Predice sedimento (t/ha/día) para horizontes 3, 7, 15 días (RN-18).
    Incluye banda de incertidumbre p10–p90 (RN-10).

    Responde en < 2s sobre CPU (RNF-04).
    """
    forecaster = get_forecaster()
    if not forecaster.is_ready:
        raise HTTPException(status_code=503, detail="Modelo no disponible. Ejecutar /forecast/train.")

    # Construir features
    if request.features_override:
        result = forecaster.predict_from_features_dict(
            request.features_override,
            subbasin_id=request.subbasin_id,
            forecast_date=request.forecast_date or date.today(),
        )
    else:
        df = await _build_features_from_db(request.subbasin_id)
        if df is None or len(df) < 7:
            df = _build_features_synthetic(request.subbasin_id)

        df = add_temporal_features(df)
        df = add_precipitation_features(df)
        df = add_lagged_features(df)

        # Usar la última fila con features completos
        avail = df[FEATURE_COLS].notna().all(axis=1)
        if not avail.any():
            raise HTTPException(
                status_code=422,
                detail="No hay features completos disponibles. "
                       "Cargar datos SWAT+ o usar features_override.",
            )
        feat_row = df[avail].tail(1)
        fd = (
            request.forecast_date
            or (
                feat_row["fecha"].iloc[0].date()
                if "fecha" in feat_row.columns
                else date.today()
            )
        )
        result = forecaster.predict_from_df(feat_row, subbasin_id=request.subbasin_id,
                                            forecast_date=fd)

    return ForecastResponse(
        subbasin_id=result.subbasin_id,
        forecast_date=result.forecast_date,
        forecasts=[
            HorizonForecastOut(
                horizon_days=f.horizon_days,
                p10=f.p10, p50=f.p50, p90=f.p90, unit=f.unit,
            )
            for f in result.forecasts
        ],
        veas_15d_t=result.veas_15d_t,
        t_arr_days=result.t_arr_days,
        model_version=result.model_version,
        dataset_limitations=result.dataset_limitations,
        disclaimer=result.disclaimer,
    )


def _do_train(mlflow_uri: str) -> None:
    """Entrenamiento sincrónico (se ejecuta en background task de FastAPI)."""
    try:
        from .models.model_a_forecast.train import train
        dsn = os.getenv("DATABASE_URL")
        train(dsn=dsn, mlflow_uri=mlflow_uri)
        # Recargar el forecaster global
        forecaster = get_forecaster()
        forecaster.load()
        log.info("Entrenamiento completado y modelos recargados.")
    except Exception as exc:
        log.error("Error durante entrenamiento: %s", exc)


@router.post("/train", response_model=TrainResponse, summary="Disparar (re)entrenamiento Modelo A")
async def trigger_training(background_tasks: BackgroundTasks) -> TrainResponse:
    """
    Inicia el entrenamiento del Modelo A en background.
    Loguea en MLflow (requiere servicio mlflow en el stack).
    El endpoint retorna inmediatamente; el entrenamiento tarda ~30–120s en CPU.
    """
    mlflow_uri = os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")
    background_tasks.add_task(_do_train, mlflow_uri)
    return TrainResponse(
        status="started",
        message=(
            f"Entrenamiento iniciado en background. "
            f"Ver progreso en MLflow: {mlflow_uri}"
        ),
    )


@router.get("/model-info", response_model=ModelInfoResponse, summary="Metadata del modelo activo")
async def model_info() -> ModelInfoResponse:
    """Devuelve metadata del Modelo A: versión, features, métricas y limitaciones."""
    forecaster = get_forecaster()
    m = forecaster._manifest

    if not m:
        raise HTTPException(status_code=404, detail="Modelo no entrenado. Ejecutar /forecast/train.")

    return ModelInfoResponse(
        model_name=m.get("model_name", "modelo_a_xgboost"),
        version=m.get("version", "1.0.0"),
        horizons=m.get("horizons", list(HORIZONS)),
        n_features=m.get("n_features", len(FEATURE_COLS)),
        metrics={k: v for k, v in m.get("metrics", {}).items() if isinstance(v, float)},
        limitations=m.get("limitations", []),
        disclaimer=(
            "ALTERNATIVA POTENCIAL SUJETA A EVALUACIÓN TÉCNICA (RN-19). "
            "Modelo entrenado con datos semilla sintéticos. "
            "Las métricas reportadas son sobre el dataset semilla, "
            "no sobre observaciones de campo reales. "
            "Re-entrenar con datos SENAMHI/AUTODEMA para uso operacional."
        ),
    )
