"""RUSLE completo: A = R × K × LS × C × P.

Clasificación según RN-08 (Documento Técnico v4, sección 3.2):
  Leve     < 10   t/ha/año
  Moderada 10–50  t/ha/año
  Severa   50–200 t/ha/año
  Crítica  > 200  t/ha/año  (umbral sostenible ≈ 10 t/ha/año)

Restricción: todos los rasters deben estar en el mismo CRS y resolución antes
de llamar a compute_rusle(). Usar reproject_match() para alinear si es necesario.
"""

from __future__ import annotations

from enum import IntEnum
from pathlib import Path

import numpy as np


# ── Clasificación RN-08 ───────────────────────────────────────────────────────

class ErosionClass(IntEnum):
    LEVE     = 1  # < 10 t/ha/año
    MODERADA = 2  # 10–50
    SEVERA   = 3  # 50–200
    CRITICA  = 4  # > 200

# Umbrales exactos de RN-08
THRESHOLDS = [10.0, 50.0, 200.0]  # límites inferiores de Moderada, Severa, Crítica

# Colores para dashboard y PNG (hex con alpha en RGBA uint8)
CLASS_RGBA: dict[int, tuple[int, int, int, int]] = {
    0:                    (0,   0,   0,   0),    # nodata → transparente
    ErosionClass.LEVE:    (34,  197, 94,  200),  # #22c55e
    ErosionClass.MODERADA:(234, 179, 8,   200),  # #eab308
    ErosionClass.SEVERA:  (249, 115, 22,  200),  # #f97316
    ErosionClass.CRITICA: (239, 68,  68,  200),  # #ef4444
}

CLASS_HEX: dict[ErosionClass, str] = {
    ErosionClass.LEVE:     "#22c55e",
    ErosionClass.MODERADA: "#eab308",
    ErosionClass.SEVERA:   "#f97316",
    ErosionClass.CRITICA:  "#ef4444",
}

CLASS_LABELS: dict[ErosionClass, str] = {
    ErosionClass.LEVE:     "Leve (<10 t/ha/año)",
    ErosionClass.MODERADA: "Moderada (10–50 t/ha/año)",
    ErosionClass.SEVERA:   "Severa (50–200 t/ha/año)",
    ErosionClass.CRITICA:  "Crítica (>200 t/ha/año)",
}


# ── Cálculo principal ─────────────────────────────────────────────────────────

def assert_same_shape(**factors: np.ndarray) -> None:
    """Valida que todos los factores tengan la misma forma (shape)."""
    shapes = {name: arr.shape for name, arr in factors.items()}
    unique = set(shapes.values())
    if len(unique) > 1:
        detail = ", ".join(f"{n}={s}" for n, s in shapes.items())
        raise ValueError(
            f"Los factores RUSLE no comparten la misma forma. "
            f"Reproyectar antes de calcular. Formas: {detail}"
        )


def compute_rusle(
    r: np.ndarray,
    k: np.ndarray,
    ls: np.ndarray,
    c: np.ndarray,
    p: np.ndarray,
) -> np.ndarray:
    """
    RUSLE: A = R × K × LS × C × P (t/ha/año).

    Todos los arrays deben estar en el mismo CRS y resolución.
    Los NaN en cualquier factor se propagan al resultado.
    Los valores negativos (artefactos numéricos) se convierten a NaN.

    Unidades de los factores:
      R  → MJ·mm·ha⁻¹·h⁻¹·año⁻¹
      K  → t·h·MJ⁻¹·mm⁻¹·ha⁻¹
      LS → adimensional
      C  → adimensional [0.001, 1.0]
      P  → adimensional [0.05, 1.0]
    """
    assert_same_shape(R=r, K=k, LS=ls, C=c, P=p)

    A = r.astype(np.float64) * k * ls * c * p
    A = np.where(A < 0.0, np.nan, A)
    return A.astype(np.float32)


def classify_erosion(A: np.ndarray) -> np.ndarray:
    """
    Clasifica A (t/ha/año) según RN-08.

    Returns:
        Array int8: 1=Leve, 2=Moderada, 3=Severa, 4=Crítica. NaN/nodata → 0.
    """
    cls = np.zeros(A.shape, dtype=np.int8)
    valid = ~np.isnan(A)

    cls[valid & (A >= 0)]   = ErosionClass.LEVE
    cls[valid & (A >= 10)]  = ErosionClass.MODERADA
    cls[valid & (A >= 50)]  = ErosionClass.SEVERA
    cls[valid & (A >= 200)] = ErosionClass.CRITICA
    return cls


def erosion_class_to_png(cls: np.ndarray, path: str | Path) -> None:
    """PNG RGBA colorizado por clase RN-08 (colores del sistema de alertas)."""
    from PIL import Image

    rgba = np.zeros((*cls.shape, 4), dtype=np.uint8)
    for val, color in CLASS_RGBA.items():
        rgba[cls == val] = color

    Image.fromarray(rgba, "RGBA").save(str(path))


def erosion_stats(A: np.ndarray, cls: np.ndarray) -> dict:
    """
    Estadísticas de erosión por clase para incluir en metadata.json de MinIO.

    Incluye porcentaje de área y número de celdas por clase.
    """
    valid = A[~np.isnan(A)]
    n_total = int(cls.size)
    stats: dict = {
        "mean_t_ha_yr": float(np.nanmean(valid)) if valid.size else 0.0,
        "p50_t_ha_yr":  float(np.nanpercentile(valid, 50)) if valid.size else 0.0,
        "p90_t_ha_yr":  float(np.nanpercentile(valid, 90)) if valid.size else 0.0,
        "max_t_ha_yr":  float(np.nanmax(valid)) if valid.size else 0.0,
        "pct_above_threshold_10": float(100 * np.sum(valid >= 10) / max(valid.size, 1)),
        "threshold_sustainable_t_ha_yr": 10.0,
        "rn08_ref": "Documento Técnico v4, sección 3.2",
        "classes": {},
    }
    for ec in ErosionClass:
        n = int((cls == ec).sum())
        stats["classes"][ec.name] = {
            "label":    CLASS_LABELS[ec],
            "color":    CLASS_HEX[ec],
            "n_cells":  n,
            "pct_area": round(100 * n / max(n_total, 1), 2),
        }
    return stats
