"""Modelo B · Inferencia: zona de riesgo + causa dominante + ISE (sección 7.2, 9.2).

ZoneResult incluye:
  - zone_class (1–4): clase de riesgo según RN-08
  - zone_label: etiqueta textual
  - dominant_cause: causa explicativa derivada de feature importances
  - confidence: probabilidad de la clase predicha
  - class_probabilities: distribución completa sobre las 4 clases
  - ise_value: ISE (Índice de Susceptibilidad a la Erosión, sección 9.2)
  - model_version: para trazabilidad en Fichas de Decisión
"""

from __future__ import annotations

import json
import logging
import os
import pickle
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from .features import (
    FEATURE_COLS,
    ZONE_LABELS,
    dominant_cause_from_importances,
)

if TYPE_CHECKING:
    from sklearn.ensemble import RandomForestClassifier

log = logging.getLogger(__name__)

MODELS_DIR_B = Path(os.getenv("MODELS_DIR_B", "/app/models/model_b"))


@dataclass
class ZoneResult:
    """Resultado de clasificación de zona de riesgo (Modelo B)."""
    zone_class: int
    zone_label: str
    dominant_cause: str
    confidence: float
    class_probabilities: dict[int, float]
    ise_value: float
    model_version: str
    # RN-06: indicador de que viene de Modelo B (para enforcement en recomendaciones)
    classified_by_model_b: bool = True


def compute_ise(
    slope_mean_pct: float,
    precip_intensity_max: float,
    ndvi_mean: float,
    k_factor_mean: float,
    prob_severe_critical: float,
) -> float:
    """
    ISE — Índice de Susceptibilidad a la Erosión (sección 9.2).
    Composite 0–1: 0 = mínima susceptibilidad, 1 = máxima.

    Componentes:
      25% pendiente media normalizada (hasta 60%)
      25% intensidad de precipitación (hasta 60 mm/d)
      25% (1 - NDVI) — suelo desnudo
      15% K-factor normalizado (hasta 0.05)
      10% P(Severa + Crítica) del Modelo B
    """
    slope_norm = min(slope_mean_pct / 60.0, 1.0)
    precip_norm = min(precip_intensity_max / 60.0, 1.0)
    cover_norm = max(0.0, 1.0 - min(ndvi_mean, 1.0))
    k_norm = min(k_factor_mean / 0.05, 1.0)
    prob_norm = min(prob_severe_critical, 1.0)

    ise = (
        0.25 * slope_norm
        + 0.25 * precip_norm
        + 0.25 * cover_norm
        + 0.15 * k_norm
        + 0.10 * prob_norm
    )
    return round(min(float(ise), 1.0), 4)


class ModelBClassifier:
    """Clasificador de zona de riesgo basado en Random Forest (thread-safe)."""

    def __init__(self) -> None:
        self._model: "RandomForestClassifier | None" = None
        self._manifest: dict = {}
        self._importances: np.ndarray | None = None
        self._ready = False

    def load(self, models_dir: Path = MODELS_DIR_B) -> bool:
        """Carga el modelo desde disco. Si no existe, entrena fallback dry_run."""
        manifest_path = models_dir / "manifest_b.json"
        if manifest_path.exists():
            with open(manifest_path) as f:
                self._manifest = json.load(f)

        pkl = models_dir / "model_b_rf.pkl"
        if pkl.exists():
            with open(pkl, "rb") as f:
                self._model = pickle.load(f)
            self._importances = np.array(self._model.feature_importances_)
            self._ready = True
            log.info("ModelBClassifier cargado.")
            return True

        log.warning("Modelo B no encontrado en %s. Entrenando fallback...", models_dir)
        try:
            from .train import train
            train(dry_run=True)
            return self.load(models_dir)
        except Exception as exc:
            log.error("Fallo al entrenar fallback Modelo B: %s", exc)
            return False

    @property
    def is_ready(self) -> bool:
        return self._ready

    def predict(self, features: dict[str, float] | pd.Series | pd.DataFrame) -> ZoneResult:
        """
        Clasifica la zona de riesgo para un punto de monitoreo.

        Args:
            features: dict o Series con los FEATURE_COLS (sección 7.2).

        Returns:
            ZoneResult con clase, causa dominante, ISE y trazabilidad.
        """
        if not self._ready or self._model is None:
            raise RuntimeError("Modelo B no cargado. Llamar load() primero.")

        if isinstance(features, dict):
            row = {col: features.get(col, 0.0) for col in FEATURE_COLS}
            X = np.array([[row[c] for c in FEATURE_COLS]], dtype="float32")
        elif isinstance(features, pd.Series):
            X = features[FEATURE_COLS].fillna(0.0).values.reshape(1, -1).astype("float32")
        else:
            X = features[FEATURE_COLS].fillna(0.0).values.astype("float32")

        zone_class = int(self._model.predict(X)[0])
        proba = self._model.predict_proba(X)[0]

        # Mapear probabilidades a clases 1..4
        classes = list(self._model.classes_)
        class_probs = {int(c): round(float(p), 4) for c, p in zip(classes, proba)}

        # Probabilidad P(Severa + Crítica) para ISE
        p_severe_critical = class_probs.get(3, 0.0) + class_probs.get(4, 0.0)

        # Causa dominante desde importances globales del modelo
        # (nota: explicabilidad local requeriría SHAP — aquí usamos global, ver limitaciones)
        dominant = dominant_cause_from_importances(
            self._importances, FEATURE_COLS
        )

        # ISE
        feat_dict = {col: float(X[0, i]) for i, col in enumerate(FEATURE_COLS)}
        ise = compute_ise(
            slope_mean_pct=feat_dict.get("slope_mean_pct", 20.0),
            precip_intensity_max=feat_dict.get("precip_intensity_max", 25.0),
            ndvi_mean=feat_dict.get("ndvi_mean", 0.25),
            k_factor_mean=feat_dict.get("k_factor_mean", 0.025),
            prob_severe_critical=p_severe_critical,
        )

        return ZoneResult(
            zone_class=zone_class,
            zone_label=ZONE_LABELS[zone_class],
            dominant_cause=dominant,
            confidence=round(float(class_probs.get(zone_class, 0.0)), 4),
            class_probabilities=class_probs,
            ise_value=ise,
            model_version=self._manifest.get("version", "1.0.0"),
        )


_classifier: ModelBClassifier | None = None


def get_classifier() -> ModelBClassifier:
    global _classifier
    if _classifier is None:
        _classifier = ModelBClassifier()
        _classifier.load()
    return _classifier
