"""RUSLE Factor R — Erosividad de la lluvia.

Implementaciones:
  r_from_monthly_precip  → Arnoldus (1980) desde datos SENAMHI mensuales.
  r_from_annual_precip   → aproximación desde precipitación anual.
  make_synthetic_r       → campo espacial plausible para la cuenca alta del Chili.

Unidades: MJ·mm·ha⁻¹·h⁻¹·año⁻¹

Valores típicos para la cuenca alta del Chili (Sierra Sur del Perú):
  P ≈ 200–600 mm/año → R ≈ 300–1 200 MJ·mm·ha⁻¹·h⁻¹·año⁻¹

Fuente de datos real: SENAMHI · estaciones Aguada Blanca, El Frayle, Pillones.
Guía de descarga: docs/data/dem-alos-palsar.md (datos SENAMHI sección).
"""

from __future__ import annotations

import numpy as np


# ── Fórmulas canónicas ────────────────────────────────────────────────────────

def r_from_monthly_precip(monthly_mm: np.ndarray) -> np.ndarray:
    """
    Factor R via Índice de Fourier Modificado (MFI). Arnoldus (1980).

    Args:
        monthly_mm: Array de forma (12, rows, cols) o (12,).
                    Precipitación mensual en mm. Orden: ene–dic.

    Returns:
        R array de forma (rows, cols) o escalar. MJ·mm·ha⁻¹·h⁻¹·año⁻¹.
    """
    monthly_mm = np.asarray(monthly_mm, dtype=np.float64)
    if monthly_mm.ndim == 1:
        if monthly_mm.shape[0] != 12:
            raise ValueError(f"Se esperan 12 meses, recibí {monthly_mm.shape[0]}")
        monthly_mm = monthly_mm.reshape(12, 1, 1)

    P_annual = monthly_mm.sum(axis=0)
    P_safe = np.where(P_annual <= 0, 1e-9, P_annual)
    MFI = (monthly_mm ** 2 / P_safe).sum(axis=0)  # mm
    R = 17.02 * MFI
    return np.squeeze(R.astype(np.float32))


def r_from_annual_precip(precip_mm: np.ndarray) -> np.ndarray:
    """
    Factor R desde precipitación anual. Relación empírica para la Sierra Andina.

    Aproximación basada en Arnoldus (1980) con distribución estacional típica
    de la Sierra Sur del Perú (90% de lluvia entre octubre y marzo).

    Válida para P = 100–1 000 mm/año.
    R [MJ·mm·ha⁻¹·h⁻¹·año⁻¹] ≈ 2.4 × P^1.07
    """
    P = np.asarray(precip_mm, dtype=np.float64)
    P_safe = np.where(P <= 0, 1e-9, P)
    R = 2.4 * (P_safe ** 1.07)
    return R.astype(np.float32)


# ── Dato sintético ────────────────────────────────────────────────────────────

def make_synthetic_r(
    rows: int,
    cols: int,
    *,
    seed: int = 42,
) -> np.ndarray:
    """
    Campo de R sintético para la cuenca alta del Chili.

    Patrón espacial: mayor erosividad en el extremo noroeste (mayor altitud y
    precipitación en la Sierra norte) y menor hacia el sureste (más árido).
    Rango generado: ~300–1 000 MJ·mm·ha⁻¹·h⁻¹·año⁻¹.
    """
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:rows, 0:cols]

    # Gradiente principal: más lluvia en el norte y el oeste
    base = 700 - 250 * (y / (rows - 1)) - 100 * (x / (cols - 1))
    # Variabilidad local (~estaciones pluviométricas)
    noise = 60 * rng.standard_normal((rows, cols))

    R = np.clip(base + noise, 150.0, 1_200.0)
    return R.astype(np.float32)


# ── Precipitación mensual sintética (para demos y CI) ────────────────────────

def make_synthetic_monthly_precip(rows: int, cols: int, *, seed: int = 7) -> np.ndarray:
    """
    Precipitación mensual sintética (mm), distribución típica Sierra Sur Perú.

    Estación lluviosa: diciembre–marzo.  Estación seca: mayo–septiembre.
    Returns: array (12, rows, cols).
    """
    rng = np.random.default_rng(seed)
    # Promedios mensuales de una estación tipo (Arequipa sierra, ~450 mm/año)
    monthly_avg = np.array([55, 70, 45, 15, 5, 2, 1, 2, 8, 15, 25, 50], dtype=float)
    result = np.zeros((12, rows, cols), dtype=np.float32)
    for m in range(12):
        base = monthly_avg[m] + 20 * np.linspace(0, 1, rows)[:, None]
        noise = 0.2 * monthly_avg[m] * rng.standard_normal((rows, cols))
        result[m] = np.clip(base + noise, 0, None)
    return result
