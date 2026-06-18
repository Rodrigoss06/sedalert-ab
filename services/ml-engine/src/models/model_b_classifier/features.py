"""Modelo B · Features de clasificación de zona de riesgo (sección 7.2).

Features basadas en:
  - Terreno: pendiente media, factor LS
  - Suelo: factor K de erodabilidad
  - Cobertura: NDVI medio y percentil 10 (parches desnudos)
  - Clima: intensidad máxima de precipitación, precip anual, R-factor
  - Hidrología: relación Q/P, caudal medio, sedimento anual SWAT
  - Contexto: área km², ENSO/ONI, indicador de estación

Clases de salida (RN-08):
  1 = Leve    (< 10 t/ha/año)
  2 = Moderada (10–50 t/ha/año)
  3 = Severa  (50–200 t/ha/año)
  4 = Crítica (> 200 t/ha/año)
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

# Columnas de features en orden canónico
FEATURE_COLS: list[str] = [
    "slope_mean_pct",       # pendiente media (%)
    "ls_factor_mean",       # factor LS medio (adimensional)
    "k_factor_mean",        # factor K de erodabilidad (t·h/MJ/mm)
    "ndvi_mean",            # NDVI medio (estación húmeda)
    "ndvi_p10",             # NDVI percentil 10 (parches desnudos)
    "precip_intensity_max", # max precipitación diaria en el período (mm/d)
    "precip_annual_mm",     # precipitación anual acumulada (mm)
    "r_factor_annual",      # erosividad anual (MJ·mm/ha·h·año)
    "runoff_ratio",         # Q_anual / P_anual (adimensional)
    "q_mean_m3s",           # caudal medio anual (m³/s)
    "sed_annual_tha",       # sedimento anual SWAT (t/ha/año)
    "area_km2",             # área de la subcuenca (km²)
    "enso_oni",             # ONI índice del trimestre
    "season_wet",           # 1 = estación húmeda, 0 = seca
]

# Mapeo: feature más importante → causa dominante
FEATURE_TO_CAUSE: dict[str, str] = {
    "slope_mean_pct":       "carcavamiento",
    "ls_factor_mean":       "carcavamiento",
    "k_factor_mean":        "erodabilidad_suelo",
    "ndvi_mean":            "degradacion_cobertura",
    "ndvi_p10":             "degradacion_cobertura",
    "precip_intensity_max": "erosion_laminar",
    "precip_annual_mm":     "erosion_laminar",
    "r_factor_annual":      "erosion_laminar",
    "runoff_ratio":         "escorrentia_superficial",
    "q_mean_m3s":           "escorrentia_superficial",
    "sed_annual_tha":       "sedimentacion_directa",
    "area_km2":             "sedimentacion_directa",
    "enso_oni":             "erosion_laminar",
    "season_wet":           "erosion_laminar",
}

ZONE_LABELS: dict[int, str] = {
    1: "Leve",
    2: "Moderada",
    3: "Severa",
    4: "Crítica",
}

# Umbrales RN-08 (t/ha/año)
THRESHOLDS = [10.0, 50.0, 200.0]


def sed_to_zone_class(sed_annual_tha: float) -> int:
    """Convierte sedimento anual (t/ha/año) a clase de zona (1–4) según RN-08."""
    if sed_annual_tha < THRESHOLDS[0]:
        return 1
    elif sed_annual_tha < THRESHOLDS[1]:
        return 2
    elif sed_annual_tha < THRESHOLDS[2]:
        return 3
    return 4


def dominant_cause_from_importances(
    importances: np.ndarray,
    feature_names: list[str] = FEATURE_COLS,
) -> str:
    """
    Deriva la causa dominante de erosión desde los feature importances del RF.
    Selecciona el feature más importante y lo mapea al dominio del problema.
    """
    top_idx = int(np.argmax(importances))
    top_feature = feature_names[top_idx]
    return FEATURE_TO_CAUSE.get(top_feature, "erosion_laminar")


def feature_metadata() -> dict[str, Any]:
    return {
        "n_features": len(FEATURE_COLS),
        "feature_names": FEATURE_COLS,
        "n_classes": 4,
        "zone_labels": ZONE_LABELS,
        "thresholds_tha": THRESHOLDS,
        "source": "RUSLE_factors + SWAT+_outputs + ERA5_synthetic",
        "ref_section": "7.2",
    }
