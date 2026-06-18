"""SedAlert-AB · ml-engine · Endpoint Modelo B (RF-09, sección 7.2).

POST /classify/zone   → clasifica zona de riesgo + causa dominante + ISE
POST /classify/train  → dispara (re)entrenamiento Modelo B
GET  /classify/model-info → metadata del Modelo B
"""

from __future__ import annotations

import logging
import os

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from .models.model_b_classifier.features import FEATURE_COLS, ZONE_LABELS
from .models.model_b_classifier.predict import ZoneResult, get_classifier

log = logging.getLogger(__name__)
router = APIRouter(prefix="/classify", tags=["modelo-b"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class ZoneClassifyRequest(BaseModel):
    """Features requeridos por el Modelo B (sección 7.2)."""
    slope_mean_pct:       float = Field(..., ge=0, le=90,  description="Pendiente media (%)")
    ls_factor_mean:       float = Field(..., ge=0,         description="Factor LS medio")
    k_factor_mean:        float = Field(..., ge=0, le=0.1, description="K-factor erodabilidad")
    ndvi_mean:            float = Field(..., ge=0, le=1,   description="NDVI medio")
    ndvi_p10:             float = Field(..., ge=0, le=1,   description="NDVI percentil 10")
    precip_intensity_max: float = Field(..., ge=0,         description="Precipitación máxima diaria (mm/d)")
    precip_annual_mm:     float = Field(..., ge=0,         description="Precipitación anual (mm)")
    r_factor_annual:      float = Field(..., ge=0,         description="R-factor anual (MJ·mm/ha·h·año)")
    runoff_ratio:         float = Field(..., ge=0, le=1,   description="Relación escorrentía/precipitación")
    q_mean_m3s:           float = Field(..., ge=0,         description="Caudal medio anual (m³/s)")
    sed_annual_tha:       float = Field(..., ge=0,         description="Sedimento anual SWAT (t/ha/año)")
    area_km2:             float = Field(..., ge=0,         description="Área subcuenca (km²)")
    enso_oni:             float = Field(-999.0,            description="ONI índice (omitir si no disponible)")
    season_wet:           float = Field(0.5, ge=0, le=1,  description="1=estación húmeda, 0=seca")

    def to_feature_dict(self) -> dict[str, float]:
        d = self.model_dump()
        if d["enso_oni"] == -999.0:
            d["enso_oni"] = 0.0
        return d


class ClassProbabilityOut(BaseModel):
    zone_class: int
    zone_label: str
    probability: float


class ZoneClassifyResponse(BaseModel):
    zone_class: int
    zone_label: str
    dominant_cause: str
    confidence: float
    class_probabilities: list[ClassProbabilityOut]
    ise_value: float = Field(description="ISE: Índice de Susceptibilidad a la Erosión (0–1, §9.2)")
    model_version: str
    classified_by_model_b: bool = True
    disclaimer: str = (
        "Clasificación generada por Modelo B (Random Forest). "
        "Resultado informativo — requiere validación técnica en campo (RN-19). "
        "Sin esta clasificación, el motor de recomendación no puede operar (RN-06)."
    )


class ModelBInfoResponse(BaseModel):
    model_name: str
    version: str
    n_features: int
    n_classes: int
    feature_importances: dict[str, float]
    metrics: dict[str, float]
    limitations: list[str]


class TrainResponse(BaseModel):
    status: str
    message: str


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/zone", response_model=ZoneClassifyResponse, summary="Clasificar zona de riesgo")
async def classify_zone(request: ZoneClassifyRequest) -> ZoneClassifyResponse:
    """
    Clasifica la zona de riesgo erosivo usando el Modelo B (Random Forest).

    Devuelve: clase (1–4), causa dominante, ISE, probabilidades por clase.
    Requerido por el motor de recomendación (RN-06).
    """
    clf = get_classifier()
    if not clf.is_ready:
        raise HTTPException(
            status_code=503,
            detail="Modelo B no disponible. Ejecutar POST /classify/train.",
        )

    result: ZoneResult = clf.predict(request.to_feature_dict())

    return ZoneClassifyResponse(
        zone_class=result.zone_class,
        zone_label=result.zone_label,
        dominant_cause=result.dominant_cause,
        confidence=result.confidence,
        class_probabilities=[
            ClassProbabilityOut(
                zone_class=cls,
                zone_label=ZONE_LABELS[cls],
                probability=prob,
            )
            for cls, prob in sorted(result.class_probabilities.items())
        ],
        ise_value=result.ise_value,
        model_version=result.model_version,
    )


def _do_train_b(mlflow_uri: str) -> None:
    try:
        from .models.model_b_classifier.train import train
        train(mlflow_uri=mlflow_uri)
        clf = get_classifier()
        clf.load()
        log.info("Modelo B entrenado y recargado.")
    except Exception as exc:
        log.error("Error entrenando Modelo B: %s", exc)


@router.post("/train", response_model=TrainResponse, summary="Entrenar Modelo B")
async def train_model_b(background_tasks: BackgroundTasks) -> TrainResponse:
    """Inicia el entrenamiento del Modelo B en background. Log en MLflow."""
    mlflow_uri = os.getenv("MLFLOW_TRACKING_URI", "http://mlflow:5000")
    background_tasks.add_task(_do_train_b, mlflow_uri)
    return TrainResponse(
        status="started",
        message=f"Entrenamiento Modelo B iniciado. Ver progreso en MLflow: {mlflow_uri}",
    )


@router.get("/model-info", response_model=ModelBInfoResponse, summary="Metadata Modelo B")
async def model_b_info() -> ModelBInfoResponse:
    clf = get_classifier()
    m = clf._manifest
    if not m:
        raise HTTPException(status_code=404, detail="Modelo B no entrenado.")
    return ModelBInfoResponse(
        model_name=m.get("model_name", "modelo_b_random_forest"),
        version=m.get("version", "1.0.0"),
        n_features=m.get("n_features", len(FEATURE_COLS)),
        n_classes=m.get("n_classes", 4),
        feature_importances=m.get("feature_importances", {}),
        metrics={k: v for k, v in m.get("metrics", {}).items() if isinstance(v, (int, float))},
        limitations=m.get("limitations", []),
    )
