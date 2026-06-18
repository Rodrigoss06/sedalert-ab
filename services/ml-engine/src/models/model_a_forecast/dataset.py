"""Modelo A · Construcción del dataset semilla.

Fuentes en orden de preferencia:
  1. Tabla swat_outputs en PostgreSQL (si hay datos importados)
  2. Datos sintéticos generados internamente (demo sin DB)

Columnas de salida:
  fecha, gis_id, subbasin_name, area_km2,
  precip_mm, et_mm, sw_mm, surq_mm, q_simulado, sed_simulado,
  tmax_c, wind_ms, ndvi, enso_oni, r_factor

LIMITACIONES DEL DATASET SEMILLA (documentadas honestamente per criterio de aceptación):
  - Los datos sintéticos replican la física Andina a nivel macro pero no capturan
    eventos extremos observados (datos SENAMHI 2015-2023 no incorporados).
  - NDVI y ENSO son representaciones simplificadas (tendencias anuales con ruido).
  - El modelo entrenado con datos sintéticos tiene alto sesgo hacia patrones estacionales;
    no reemplaza calibración con datos observados reales.
  - RMSE y R² deben interpretarse como métricas sobre datos sintéticos, no sobre
    observaciones de campo. Ver sección 7.3 (estrategia con dato escaso).
"""

from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np
import pandas as pd

# 5 subcuencas demo (mismas que swat-plus/src/synthetic.py)
_SUBBASINS = [
    {"gis_id": 1, "name": "Sumbay_Upper", "area_km2": 280.0, "elev_m": 4600},
    {"gis_id": 2, "name": "Imata_Middle", "area_km2": 520.0, "elev_m": 4450},
    {"gis_id": 3, "name": "Pillones_West", "area_km2": 340.0, "elev_m": 4380},
    {"gis_id": 4, "name": "Chili_Main", "area_km2": 890.0, "elev_m": 4100},
    {"gis_id": 5, "name": "Bocatoma_Outlet", "area_km2": 420.0, "elev_m": 3825},
]


def _seasonal_precip(doy: float, area_km2: float, rng: np.random.Generator) -> float:
    """Precipitación diaria con estacionalidad Sierra Sur (húmedo nov-mar)."""
    season = 0.5 * (1 + math.cos(2 * math.pi * (doy - 15) / 365))
    mean_wet = 8.0 + area_km2 * 0.003
    p = rng.exponential(mean_wet * season + 0.5) if season > 0.1 else 0.0
    if season < 0.20 and rng.random() > 0.25:
        p = 0.0
    return float(np.clip(p, 0.0, 80.0))


def _enso_oni(fecha: date) -> float:
    """ONI sintético: ciclo anual base ±0.5 + El Niño cada ~4 años."""
    t = fecha.year + fecha.timetuple().tm_yday / 365.0
    base = 0.3 * math.sin(2 * math.pi * (t - 2020) / 4.2)
    seasonal = 0.15 * math.cos(2 * math.pi * (t + 0.1))
    return round(base + seasonal, 2)


def _ndvi(fecha: date, area_km2: float) -> float:
    """NDVI mensual sintético (pajonal andino: 0.15–0.45 según estación)."""
    doy = fecha.timetuple().tm_yday
    season_wet = 0.5 * (1 + math.cos(2 * math.pi * (doy - 15) / 365))
    ndvi_min = 0.15 + area_km2 * 0.00005
    ndvi_max = 0.42 + area_km2 * 0.00005
    return round(ndvi_min + (ndvi_max - ndvi_min) * season_wet, 3)


def _r_factor(precip_mm: float) -> float:
    """R-factor diario (MJ·mm/ha·h) — aproximación Modified Fournier."""
    if precip_mm < 1.0:
        return 0.0
    return round(0.0483 * (precip_mm ** 1.61), 4)


def _generate_synthetic_df(
    start: date = date(2021, 1, 1),
    end: date = date(2023, 12, 31),
    seed: int = 42,
) -> pd.DataFrame:
    """Genera DataFrame sintético con física Andina para training/demo."""
    rng = np.random.default_rng(seed)
    dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    rows: list[dict] = []

    for sub in _SUBBASINS:
        sw_mm = 80.0  # initial soil water
        for d in dates:
            doy = d.timetuple().tm_yday
            precip = _seasonal_precip(doy, sub["area_km2"], rng)

            # Simple water balance
            cr = min(0.55, 0.15 + 0.0015 * max(sw_mm - 40, 0))
            surq = precip * cr if precip >= 2 else 0.0
            et = min(precip * 0.65 + rng.uniform(0.3, 0.8), sw_mm * 0.1)
            sw_mm = max(0, min(300, sw_mm + precip - surq - et))

            # Flow: surface + baseflow
            base_q = 0.05 + 0.0002 * sw_mm * sub["area_km2"] / 100
            q_m3s = base_q + surq * sub["area_km2"] * 1000 / 86400
            q_m3s = float(np.clip(q_m3s + rng.normal(0, 0.01), 0.0, None))

            # Sediment: rating-curve style
            a_coef = 0.18 / (sub["area_km2"] ** 0.4)
            sed = a_coef * (q_m3s ** 1.35) * (1 + rng.uniform(-0.15, 0.15))
            sed = float(np.clip(sed, 0.0, None))

            # Synthetic climate covariates
            tmax = 12.0 - sub["elev_m"] * 0.006 + 4.0 * math.sin(2 * math.pi * (doy - 80) / 365)
            tmax += float(rng.normal(0, 1.0))
            wind = float(np.clip(rng.weibull(2.0) * 3.5, 0.3, 15.0))

            rows.append(
                {
                    "fecha": d,
                    "gis_id": sub["gis_id"],
                    "subbasin_name": sub["name"],
                    "area_km2": sub["area_km2"],
                    "precip_mm": round(precip, 3),
                    "et_mm": round(et, 3),
                    "sw_mm": round(sw_mm, 2),
                    "surq_mm": round(surq, 4),
                    "q_simulado": round(q_m3s, 5),
                    "sed_simulado": round(sed, 6),
                    "tmax_c": round(tmax, 1),
                    "wind_ms": round(wind, 2),
                    "ndvi": _ndvi(d, sub["area_km2"]),
                    "enso_oni": _enso_oni(d),
                    "r_factor": _r_factor(precip),
                }
            )

    df = pd.DataFrame(rows)
    df["fecha"] = pd.to_datetime(df["fecha"])
    return df.sort_values(["gis_id", "fecha"]).reset_index(drop=True)


def load_from_db(dsn: str) -> pd.DataFrame | None:
    """
    Intenta cargar SWAT+ outputs desde PostgreSQL.
    Retorna None si la tabla no existe o está vacía.
    """
    try:
        import psycopg2  # noqa: F401
        import psycopg2.extras  # noqa: F401
        import pandas as pd

        with __import__("psycopg2").connect(dsn) as conn:
            df = pd.read_sql(
                """
                SELECT
                    fecha, gis_id, subbasin_name, area_km2,
                    precip_mm, et_mm, sw_mm, surq_mm,
                    q_simulado, sed_simulado
                FROM swat_latest_run
                WHERE sed_simulado IS NOT NULL
                ORDER BY gis_id, fecha
                """,
                conn,
                parse_dates=["fecha"],
            )
        if df.empty:
            return None
        return df
    except Exception:
        return None


def build_seed_dataset(
    dsn: str | None = None,
    start: date = date(2021, 1, 1),
    end: date = date(2023, 12, 31),
    seed: int = 42,
) -> pd.DataFrame:
    """
    Construye el dataset semilla para el Modelo A.

    Si dsn está disponible y hay datos en swat_outputs, los usa como base
    y agrega features sintéticos (NDVI, ENSO, R-factor, temperatura).
    Si no, usa datos sintéticos completos.

    Returns DataFrame con todas las columnas necesarias para features.py.
    """
    df = None
    if dsn:
        df = load_from_db(dsn)

    if df is None:
        df = _generate_synthetic_df(start=start, end=end, seed=seed)
        return df

    # Enriquecer datos de DB con covariables sintéticas
    df = df.copy()
    df["fecha"] = pd.to_datetime(df["fecha"])
    rng = np.random.default_rng(seed)

    def row_covars(row: pd.Series) -> pd.Series:
        d = row["fecha"].date()
        doy = d.timetuple().tm_yday
        area = row.get("area_km2", 400.0)
        precip = row.get("precip_mm", 0.0)
        elev = 4200.0  # promedio cuenca alta
        tmax = 12.0 - elev * 0.006 + 4.0 * math.sin(2 * math.pi * (doy - 80) / 365)
        tmax += float(rng.normal(0, 1.0))
        return pd.Series(
            {
                "tmax_c": round(tmax, 1),
                "wind_ms": round(float(np.clip(rng.weibull(2.0) * 3.5, 0.3, 15.0)), 2),
                "ndvi": _ndvi(d, area),
                "enso_oni": _enso_oni(d),
                "r_factor": _r_factor(precip),
            }
        )

    extra = df.apply(row_covars, axis=1)
    df = pd.concat([df, extra], axis=1)
    return df.sort_values(["gis_id", "fecha"]).reset_index(drop=True)
