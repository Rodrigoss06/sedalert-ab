"""Modelo A · Inferencia y KPIs VEAS / T_arr.

Carga los modelos entrenados desde MODELS_DIR (pickle).
Si el directorio no existe o los modelos no están entrenados, ejecuta entrenamiento
rápido (dry_run=True) con datos sintéticos como fallback.

RN-10: toda predicción lleva banda p10–p90.
RN-18: tres horizontes (3, 7, 15 días).
"""

from __future__ import annotations

import json
import logging
import os
import pickle
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from .features import FEATURE_COLS, HORIZONS

if TYPE_CHECKING:
    import xgboost as xgb

log = logging.getLogger(__name__)

MODELS_DIR = Path(os.getenv("MODELS_DIR", "/app/models/model_a"))

# Umbral sostenible diario RN-08: 10 t/ha/año ÷ 365
THRESHOLD_DAILY_THA = 10.0 / 365  # ≈ 0.02740 t/ha/día
# Área bocatoma outlet (subcuenca 5, demo) en hectáreas
BOCATOMA_AREA_HA = 420.0 * 100  # 420 km² × 100 ha/km²


@dataclass
class HorizonForecast:
    horizon_days: int
    p10: float
    p50: float
    p90: float
    unit: str = "t/ha/día"


@dataclass
class ForecastResult:
    """Resultado completo del Modelo A para una subcuenca."""
    subbasin_id: int
    forecast_date: str
    forecasts: list[HorizonForecast]
    veas_15d_t: float
    t_arr_days: int | None
    model_version: str
    disclaimer: str = (
        "ALTERNATIVA POTENCIAL SUJETA A EVALUACIÓN TÉCNICA (RN-19). "
        "Predicciones basadas en dataset semilla sintético. "
        "Ver /forecast/model-info para limitaciones completas."
    )
    dataset_limitations: list[str] = field(default_factory=list)


class ModelAForecaster:
    """
    Carga y sirve los 9 modelos XGBoost (3 horizontes × 3 cuantiles).
    Thread-safe para uso concurrente en FastAPI (modelos son read-only post-load).
    """

    def __init__(self) -> None:
        self._models: dict[str, "xgb.XGBRegressor"] = {}
        self._manifest: dict = {}
        self._ready = False

    def load(self, models_dir: Path = MODELS_DIR) -> bool:
        """
        Carga modelos desde disco. Si no existen, entrena un modelo mínimo
        (dry_run) con datos sintéticos como fallback de demo.
        Returns True si los modelos están listos.
        """
        manifest_path = models_dir / "manifest.json"
        if manifest_path.exists():
            with open(manifest_path) as f:
                self._manifest = json.load(f)

        all_ok = True
        for h in HORIZONS:
            for qname in ("p10", "p50", "p90"):
                pkl = models_dir / f"model_a_h{h}_{qname}.pkl"
                if pkl.exists():
                    with open(pkl, "rb") as f:
                        self._models[f"h{h}_{qname}"] = pickle.load(f)
                else:
                    all_ok = False

        if not all_ok:
            log.warning("Modelos no encontrados en %s. Entrenando fallback de demo...", models_dir)
            try:
                from .train import train
                train(dsn=None, dry_run=True)
                return self.load(models_dir)
            except Exception as exc:
                log.error("No se pudo entrenar fallback: %s", exc)
                return False

        self._ready = True
        log.info("ModelAForecaster listo con %d modelos.", len(self._models))
        return True

    @property
    def is_ready(self) -> bool:
        return self._ready

    def predict_from_df(
        self,
        features_df: pd.DataFrame,
        subbasin_id: int,
        forecast_date: date,
        area_ha: float = BOCATOMA_AREA_HA,
    ) -> ForecastResult:
        """
        Dado un DataFrame de features (una fila por predicción), genera el
        ForecastResult con todos los horizontes y KPIs.
        """
        if not self._ready:
            raise RuntimeError("Modelos no cargados. Llamar load() primero.")

        # Asegurar que tenemos exactamente las columnas correctas en orden
        X = features_df[FEATURE_COLS].fillna(0.0).values.astype("float32")

        forecasts: list[HorizonForecast] = []
        for h in HORIZONS:
            p10 = float(np.clip(
                self._models[f"h{h}_p10"].predict(X).mean(), 0.0, None
            ))
            p50 = float(np.clip(
                self._models[f"h{h}_p50"].predict(X).mean(), 0.0, None
            ))
            p90 = float(np.clip(
                self._models[f"h{h}_p90"].predict(X).mean(), 0.0, None
            ))
            # Garantizar monotonicidad p10 ≤ p50 ≤ p90
            p10 = min(p10, p50)
            p90 = max(p50, p90)

            forecasts.append(HorizonForecast(horizon_days=h, p10=round(p10, 6),
                                             p50=round(p50, 6), p90=round(p90, 6)))

        # KPI VEAS (sección 9.2): volumen estimado 15 días
        sed_h15 = next(f for f in forecasts if f.horizon_days == 15).p50
        # Interpolar sedimento diario entre t=0 (última medición) y t=15
        sed_h3 = next(f for f in forecasts if f.horizon_days == 3).p50
        sed_h7 = next(f for f in forecasts if f.horizon_days == 7).p50
        # Simplificación: usar los 3 nodos como pivotes de la curva
        sed_daily_interp = _interpolate_daily(
            {3: sed_h3, 7: sed_h7, 15: sed_h15}, horizon=15
        )
        veas_tha_total = float(np.sum(sed_daily_interp))
        veas_t = round(veas_tha_total * area_ha, 1)

        # KPI T_arr (sección 9.2): días hasta exceder umbral RN-08
        t_arr = _compute_t_arr(sed_daily_interp, THRESHOLD_DAILY_THA)

        limitations = self._manifest.get("limitations", [])

        return ForecastResult(
            subbasin_id=subbasin_id,
            forecast_date=forecast_date.isoformat(),
            forecasts=forecasts,
            veas_15d_t=veas_t,
            t_arr_days=t_arr,
            model_version=self._manifest.get("version", "1.0.0"),
            dataset_limitations=limitations,
        )

    def predict_from_features_dict(
        self,
        features: dict[str, float],
        subbasin_id: int = 5,
        forecast_date: date | None = None,
        area_ha: float = BOCATOMA_AREA_HA,
    ) -> ForecastResult:
        """Conveniencia: recibe dict de features y devuelve ForecastResult."""
        fd = forecast_date or date.today()
        row = {col: features.get(col, 0.0) for col in FEATURE_COLS}
        df = pd.DataFrame([row])
        return self.predict_from_df(df, subbasin_id=subbasin_id, forecast_date=fd,
                                    area_ha=area_ha)


def _interpolate_daily(pivots: dict[int, float], horizon: int = 15) -> np.ndarray:
    """Interpola linealmente entre los pivotes {dia: sed} para cada día 1..horizon."""
    days = np.arange(1, horizon + 1)
    pivot_days = sorted(pivots.keys())
    pivot_vals = [pivots[d] for d in pivot_days]
    interp = np.interp(days, pivot_days, pivot_vals)
    return np.clip(interp, 0.0, None)


def _compute_t_arr(sed_daily: np.ndarray, threshold: float) -> int | None:
    """
    T_arr: primer día (1-indexed) donde el sedimento estimado supera el umbral RN-08.
    Retorna None si el pronóstico no supera el umbral en el horizonte.
    """
    for i, s in enumerate(sed_daily, start=1):
        if s > threshold:
            return i
    return None


# Instancia global — cargada en lifespan de FastAPI
_forecaster: ModelAForecaster | None = None


def get_forecaster() -> ModelAForecaster:
    global _forecaster
    if _forecaster is None:
        _forecaster = ModelAForecaster()
        _forecaster.load()
    return _forecaster
