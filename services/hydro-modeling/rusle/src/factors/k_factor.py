"""RUSLE Factor K — Erodabilidad del suelo.

Implementación:
  k_epic          → Fórmula EPIC (Williams 1995 / Sharpley & Williams 1990).
  make_synthetic_k → Distribución espacial plausible para la cuenca alta.

Fuente de datos real: SoilGrids (ISRIC) · API REST gratuita.
  · clay_0-30cm, silt_0-30cm, sand_0-30cm (%, resolución 250m)
  · soc_0-30cm (organic carbon %, resolución 250m)
  API: https://rest.isric.org/soilgrids/v2.0/properties/query

Unidades del factor K: t·h·MJ⁻¹·mm⁻¹·ha⁻¹
Rango típico: 0.005 (suelos volcánicos resistentes) – 0.060 (suelos limosos degradados)
"""

from __future__ import annotations

import numpy as np


# ── Fórmula EPIC ─────────────────────────────────────────────────────────────

def k_epic(
    sand_pct: np.ndarray,
    silt_pct: np.ndarray,
    clay_pct: np.ndarray,
    oc_pct: np.ndarray,
) -> np.ndarray:
    """
    Factor K — Fórmula EPIC (Williams 1995 / Sharpley & Williams 1990).

    K [t·h·MJ⁻¹·mm⁻¹·ha⁻¹] = 0.1317 × KF
    donde KF (unidades inglesas) se calcula con:
      KF = F_csand × F_cl-si × F_orgc × F_hisand

    Restricción: todos los arrays deben estar en el mismo CRS y resolución.

    Args:
        sand_pct: Fracción de arena (0–100 %).
        silt_pct: Fracción de limo  (0–100 %).
        clay_pct: Fracción de arcilla (0–100 %).
        oc_pct:   Carbono orgánico (%). SoilGrids entrega soc en g/kg → dividir por 10.

    Returns:
        K en t·h·MJ⁻¹·mm⁻¹·ha⁻¹, float32.
    """
    Sa  = np.asarray(sand_pct,  dtype=np.float64)
    Si  = np.asarray(silt_pct,  dtype=np.float64)
    Cl  = np.asarray(clay_pct,  dtype=np.float64)
    OC  = np.asarray(oc_pct,    dtype=np.float64)
    SN1 = 1.0 - Sa / 100.0

    # F_csand: penaliza arenas medias-gruesas
    F_csand = 0.2 + 0.3 * np.exp(-0.0256 * Sa * (1.0 - Si / 100.0))

    # F_cl-si: favorece suelos equilibrados (no extremos en arcilla/limo)
    denom = np.where((Cl + Si) == 0, 1e-9, Cl + Si)
    F_clsi = (Si / denom) ** 0.3

    # F_orgc: carbono orgánico reduce la erodabilidad
    expC = np.exp(3.72 - 2.95 * OC)
    F_orgc = 1.0 - (0.25 * OC) / (OC + expC)

    # F_hisand: suelos muy arenosos son relativamente más resistentes
    exp_sn1 = np.exp(-5.51 + 22.9 * SN1)
    denom_sn = np.where((SN1 + exp_sn1) == 0, 1e-9, SN1 + exp_sn1)
    F_hisand = 1.0 - (0.7 * SN1) / denom_sn

    KF = F_csand * F_clsi * F_orgc * F_hisand
    K_SI = 0.1317 * KF  # conversión inglés → SI

    return np.clip(K_SI, 0.001, 0.1).astype(np.float32)


# ── Dato sintético ────────────────────────────────────────────────────────────

def make_synthetic_soil_props(
    rows: int, cols: int, *, seed: int = 42
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Propiedades de suelo sintéticas para la cuenca alta del Chili.

    Patrón simulado:
      - Suelos volcánicos (andisoles) en zonas altas → bajo K.
      - Suelos aluviales en valles → K medio.
      - Suelos degradados con baja MO en áreas agrícolas → K mayor.

    Returns: (sand_pct, silt_pct, clay_pct, oc_pct)
    """
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:rows, 0:cols]

    # Gradiente de textura: más fino en valles (y grande), más grueso en cimas
    sand_base = 45 - 15 * (y / (rows - 1))
    silt_base = 28 + 10 * (y / (rows - 1))
    clay_base = 22 + 8  * (y / (rows - 1))

    sand = np.clip(sand_base + 8 * rng.standard_normal((rows, cols)), 15, 75)
    silt = np.clip(silt_base + 5 * rng.standard_normal((rows, cols)), 10, 55)
    clay = np.clip(clay_base + 4 * rng.standard_normal((rows, cols)),  5, 45)

    # Normalizar para que sumen 100 %
    total = sand + silt + clay
    sand = 100 * sand / total
    silt = 100 * silt / total
    clay = 100 * clay / total

    # Carbono orgánico: mayor en zonas altas (bofedales) y menor en valles agrícolas
    oc_base = 3.5 - 2.0 * (y / (rows - 1))
    oc = np.clip(oc_base + 0.8 * rng.standard_normal((rows, cols)), 0.3, 10.0)

    return (
        sand.astype(np.float32),
        silt.astype(np.float32),
        clay.astype(np.float32),
        oc.astype(np.float32),
    )


def make_synthetic_k(rows: int, cols: int, *, seed: int = 42) -> np.ndarray:
    """K sintético derivado de propiedades de suelo plausibles."""
    sa, si, cl, oc = make_synthetic_soil_props(rows, cols, seed=seed)
    return k_epic(sa, si, cl, oc)
