"""Modelo A · Ingeniería de features (sección 7.1 Documento Técnico v4).

Features según la tabla 7.1:
  - Temporales: codificación circular de DOY y mes
  - Meteorológicas: precip diaria + acumulados 3/7/30 d
  - Hidrológicas SWAT: q_simulado, sw_mm, et_mm, surq_mm + rezagos
  - Sedimento rezagado: t-1, t-3, t-7, t-14 + estadísticos rodantes
  - Teleconexiones: ENSO/ONI (índice mensual)
  - Cobertura: NDVI mensual (Sentinel-2, RN-16)
  - RUSLE: R-factor como proxy de erosividad de la tormenta
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

# Columnas que el modelo necesita (en orden canónico para X)
FEATURE_COLS: list[str] = [
    # Temporales
    "doy_sin", "doy_cos",
    "month_sin", "month_cos",
    # Meteorología — precip
    "precip_mm",
    "precip_3d",
    "precip_7d",
    "precip_30d",
    "tmax_c",
    "wind_ms",
    # Hidrológicas SWAT
    "q_simulado",
    "q_lag1",
    "q_lag7",
    "q_7d_mean",
    "sw_mm",
    "et_mm",
    "surq_mm",
    # Sedimento rezagado
    "sed_lag1",
    "sed_lag3",
    "sed_lag7",
    "sed_lag14",
    "sed_7d_mean",
    "sed_7d_max",
    "sed_30d_mean",
    # Teleconexiones y cobertura
    "enso_oni",
    "ndvi",
    # RUSLE
    "r_factor",
    # Subcuenca
    "area_km2",
    "gis_id",
]

HORIZONS = (3, 7, 15)  # días · RN-18


def add_temporal_features(df: pd.DataFrame) -> pd.DataFrame:
    """Codificación circular del día del año y del mes."""
    doy = df["fecha"].dt.day_of_year
    month = df["fecha"].dt.month
    df = df.copy()
    df["doy_sin"] = np.sin(2 * math.pi * doy / 365.25)
    df["doy_cos"] = np.cos(2 * math.pi * doy / 365.25)
    df["month_sin"] = np.sin(2 * math.pi * month / 12)
    df["month_cos"] = np.cos(2 * math.pi * month / 12)
    return df


def add_precipitation_features(df: pd.DataFrame) -> pd.DataFrame:
    """Acumulados de precipitación 3/7/30 días por subcuenca."""
    df = df.copy()
    df = df.sort_values(["gis_id", "fecha"])
    for grp_id, grp in df.groupby("gis_id"):
        idx = grp.index
        df.loc[idx, "precip_3d"] = grp["precip_mm"].rolling(3, min_periods=1).sum().values
        df.loc[idx, "precip_7d"] = grp["precip_mm"].rolling(7, min_periods=1).sum().values
        df.loc[idx, "precip_30d"] = grp["precip_mm"].rolling(30, min_periods=1).sum().values
    return df


def add_lagged_features(df: pd.DataFrame) -> pd.DataFrame:
    """Rezagos de sedimento y caudal por subcuenca."""
    df = df.copy()
    df = df.sort_values(["gis_id", "fecha"])
    for grp_id, grp in df.groupby("gis_id"):
        idx = grp.index
        sed = grp["sed_simulado"]
        q = grp["q_simulado"]
        df.loc[idx, "sed_lag1"] = sed.shift(1).values
        df.loc[idx, "sed_lag3"] = sed.shift(3).values
        df.loc[idx, "sed_lag7"] = sed.shift(7).values
        df.loc[idx, "sed_lag14"] = sed.shift(14).values
        df.loc[idx, "sed_7d_mean"] = sed.rolling(7, min_periods=1).mean().values
        df.loc[idx, "sed_7d_max"] = sed.rolling(7, min_periods=1).max().values
        df.loc[idx, "sed_30d_mean"] = sed.rolling(30, min_periods=1).mean().values
        df.loc[idx, "q_lag1"] = q.shift(1).values
        df.loc[idx, "q_lag7"] = q.shift(7).values
        df.loc[idx, "q_7d_mean"] = q.rolling(7, min_periods=1).mean().values
    return df


def add_target_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Crea targets futuros sed_h3, sed_h7, sed_h15 (desplazados por subcuenca)."""
    df = df.copy()
    df = df.sort_values(["gis_id", "fecha"])
    for grp_id, grp in df.groupby("gis_id"):
        idx = grp.index
        for h in HORIZONS:
            df.loc[idx, f"sed_h{h}"] = grp["sed_simulado"].shift(-h).values
    return df


def build_feature_matrix(
    df: pd.DataFrame,
    horizon: int,
) -> tuple[pd.DataFrame, pd.Series]:
    """
    Extrae X (features) e y (target) para el horizonte dado.
    Descarta filas con NaN en features o target.
    """
    df = add_temporal_features(df)
    df = add_precipitation_features(df)
    df = add_lagged_features(df)
    df = add_target_columns(df)

    target_col = f"sed_h{horizon}"
    mask = df[FEATURE_COLS].notna().all(axis=1) & df[target_col].notna()
    df_clean = df[mask].copy()

    X = df_clean[FEATURE_COLS].astype("float32")
    y = df_clean[target_col].astype("float32")
    return X, y


def feature_metadata() -> dict[str, Any]:
    """Descripción de features para logging en MLflow."""
    return {
        "n_features": len(FEATURE_COLS),
        "feature_names": FEATURE_COLS,
        "horizons_days": list(HORIZONS),
        "source": "SWAT+_outputs + ERA5_synthetic + Sentinel2_NDVI_synthetic",
        "ref_section": "7.1",
    }
