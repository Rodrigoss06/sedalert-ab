"""Modelo B · Dataset sintético para clasificación de zonas de riesgo.

Genera un dataset balanceado con 4 clases (Leve, Moderada, Severa, Crítica),
representando las condiciones de las 5 subcuencas de la cuenca alta del Chili
en múltiples escenarios climáticos/estacionales.

Estrategia (sección 7.3 — dato escaso):
  - 300 muestras sintéticas por clase = 1200 total
  - Cada clase tiene distribuciones de features físicamente plausibles
  - Los features son consistentes con los rangos de la cuenca alta del Chili
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from .features import FEATURE_COLS, THRESHOLDS, sed_to_zone_class

# Perfiles por clase de zona (medias y desviaciones estándar de los features)
_CLASS_PROFILES: dict[int, dict[str, tuple[float, float]]] = {
    # Clase 1 — Leve: baja pendiente, alta cobertura, baja intensidad
    1: {
        "slope_mean_pct":       (8.0, 3.0),
        "ls_factor_mean":       (1.5, 0.5),
        "k_factor_mean":        (0.018, 0.004),
        "ndvi_mean":            (0.35, 0.06),
        "ndvi_p10":             (0.18, 0.05),
        "precip_intensity_max": (15.0, 5.0),
        "precip_annual_mm":     (450.0, 80.0),
        "r_factor_annual":      (1200.0, 200.0),
        "runoff_ratio":         (0.22, 0.05),
        "q_mean_m3s":           (1.2, 0.5),
        "sed_annual_tha":       (4.5, 2.5),   # < 10 t/ha/año
        "area_km2":             (300.0, 80.0),
        "enso_oni":             (0.0, 0.4),
        "season_wet":           (0.5, 0.5),
    },
    # Clase 2 — Moderada: pendiente media, cobertura degradada
    2: {
        "slope_mean_pct":       (18.0, 5.0),
        "ls_factor_mean":       (4.5, 1.2),
        "k_factor_mean":        (0.024, 0.005),
        "ndvi_mean":            (0.24, 0.06),
        "ndvi_p10":             (0.10, 0.04),
        "precip_intensity_max": (25.0, 8.0),
        "precip_annual_mm":     (600.0, 100.0),
        "r_factor_annual":      (2000.0, 400.0),
        "runoff_ratio":         (0.30, 0.06),
        "q_mean_m3s":           (3.5, 1.2),
        "sed_annual_tha":       (25.0, 12.0),  # 10–50 t/ha/año
        "area_km2":             (420.0, 100.0),
        "enso_oni":             (0.3, 0.5),
        "season_wet":           (0.5, 0.5),
    },
    # Clase 3 — Severa: alta pendiente, cobertura muy degradada
    3: {
        "slope_mean_pct":       (32.0, 8.0),
        "ls_factor_mean":       (9.0, 2.5),
        "k_factor_mean":        (0.030, 0.006),
        "ndvi_mean":            (0.16, 0.05),
        "ndvi_p10":             (0.06, 0.03),
        "precip_intensity_max": (38.0, 10.0),
        "precip_annual_mm":     (750.0, 120.0),
        "r_factor_annual":      (3500.0, 700.0),
        "runoff_ratio":         (0.38, 0.07),
        "q_mean_m3s":           (7.0, 2.5),
        "sed_annual_tha":       (95.0, 40.0),  # 50–200 t/ha/año
        "area_km2":             (520.0, 120.0),
        "enso_oni":             (0.6, 0.6),
        "season_wet":           (0.5, 0.5),
    },
    # Clase 4 — Crítica: muy alta pendiente, sin cobertura, ENSO fuerte
    4: {
        "slope_mean_pct":       (48.0, 10.0),
        "ls_factor_mean":       (16.0, 4.0),
        "k_factor_mean":        (0.038, 0.007),
        "ndvi_mean":            (0.10, 0.03),
        "ndvi_p10":             (0.03, 0.02),
        "precip_intensity_max": (55.0, 15.0),
        "precip_annual_mm":     (950.0, 150.0),
        "r_factor_annual":      (6000.0, 1200.0),
        "runoff_ratio":         (0.48, 0.08),
        "q_mean_m3s":           (14.0, 5.0),
        "sed_annual_tha":       (280.0, 80.0),  # > 200 t/ha/año
        "area_km2":             (890.0, 200.0),
        "enso_oni":             (1.2, 0.7),
        "season_wet":           (0.5, 0.5),
    },
}

_SAMPLES_PER_CLASS = 300


def build_classification_dataset(
    seed: int = 42,
    samples_per_class: int = _SAMPLES_PER_CLASS,
) -> pd.DataFrame:
    """
    Genera dataset balanceado (4 clases × samples_per_class filas).
    Los features siguen distribuciones normales truncadas con perfiles por clase.
    """
    rng = np.random.default_rng(seed)
    rows: list[dict] = []

    for zone_class, profile in _CLASS_PROFILES.items():
        for _ in range(samples_per_class):
            row: dict = {"zone_class": zone_class}
            for feat, (mean, std) in profile.items():
                val = float(rng.normal(mean, std))
                # Clip a rangos físicamente válidos
                if feat in ("ndvi_mean", "ndvi_p10", "runoff_ratio", "season_wet"):
                    val = float(np.clip(val, 0.0, 1.0))
                elif feat in ("k_factor_mean",):
                    val = float(np.clip(val, 0.005, 0.060))
                elif feat in ("enso_oni",):
                    val = float(np.clip(val, -2.5, 2.5))
                else:
                    val = max(0.0, val)
                row[feat] = round(val, 5)

            # Reclasificar por sed_annual para garantizar coherencia con RN-08
            # (puede haber ligera inconsistencia en los bordes por el ruido)
            row["zone_class"] = sed_to_zone_class(row["sed_annual_tha"])
            rows.append(row)

    df = pd.DataFrame(rows)
    return df.sample(frac=1, random_state=seed).reset_index(drop=True)
