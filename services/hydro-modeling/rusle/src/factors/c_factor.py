"""RUSLE Factor C — Cobertura vegetal y manejo del suelo.

Implementación:
  c_from_ndvi      → Van der Knijff et al. (2000) simplificado + Carlson & Ripley (1997).
  make_synthetic_c → NDVI y C plausibles para la cuenca alta del Chili.

Fuente de datos real: Sentinel-2 (Copernicus Hub / Copernicus Data Space).
  · Bandas B4 (Rojo, 665 nm) y B8 (NIR, 842 nm).
  · NDVI = (B8 - B4) / (B8 + B4).
  · Descartar imágenes con >40% nubes en zona de estudio (RN-16).
  · Usar compuesto temporal multianual o media estacional seca (junio-agosto).
  Guía de descarga: docs/data/sentinel2-copernicus.md

Unidades: adimensional (0.001 – 1.0)
  0.001 → vegetación muy densa (bosque, bofedal)
  1.0   → suelo desnudo, roca, quemado reciente

Clases de cobertura típicas en la cuenca alta del Chili:
  Suelo desnudo / roca            NDVI 0.05–0.10   C 0.90–1.00
  Ichu / pajonal (Stipa ichu)     NDVI 0.15–0.30   C 0.40–0.70
  Matorral bajo                    NDVI 0.25–0.40   C 0.20–0.40
  Bofedal altoandino               NDVI 0.35–0.55   C 0.05–0.20
  Área agrícola                    NDVI 0.25–0.45   C 0.20–0.40
"""

from __future__ import annotations

import numpy as np

# Parámetros por defecto (calibrados para el piso altoandino ≥ 3800 m.s.n.m.)
NDVI_SOIL_DEFAULT = 0.05   # NDVI de suelo desnudo / roca
NDVI_VEG_DEFAULT  = 0.85   # NDVI de vegetación densa (bofedal maduro)
ALPHA_DEFAULT     = 5.0    # coeficiente de reducción por cobertura


def c_from_ndvi(
    ndvi: np.ndarray,
    ndvi_soil: float = NDVI_SOIL_DEFAULT,
    ndvi_veg: float  = NDVI_VEG_DEFAULT,
    alpha: float     = ALPHA_DEFAULT,
    *,
    nodata: float | None = None,
) -> np.ndarray:
    """
    Factor C desde NDVI (compuesto temporal multianual o estacional).

    Modelo de cobertura fractal (Carlson & Ripley 1997):
      fc = [(NDVI - NDVI_soil) / (NDVI_veg - NDVI_soil)]²
      C  = exp(-α × fc)

    Restricción RN-16: el NDVI de entrada debe ser calculado exclusivamente
    con imágenes Sentinel-2 de cobertura de nubes < 40% en la zona de estudio.

    Args:
        ndvi:      Array NDVI (adimensional, −1 a 1). Shape (rows, cols) o escalar.
        ndvi_soil: NDVI mínimo (suelo desnudo). Default 0.05.
        ndvi_veg:  NDVI máximo (vegetación densa). Default 0.85.
        alpha:     Parámetro de reducción (mayor α → C cae más rápido con fc).
        nodata:    Valor de nodata en ndvi → se propaga como NaN en C.

    Returns:
        C array float32, misma forma que ndvi. Rango [0.001, 1.0].
    """
    ndvi_f = np.asarray(ndvi, dtype=np.float64)

    if nodata is not None:
        mask_nd = ndvi_f == nodata
        ndvi_f = np.where(mask_nd, np.nan, ndvi_f)

    denom = ndvi_veg - ndvi_soil
    if denom <= 0:
        raise ValueError(f"ndvi_veg ({ndvi_veg}) debe ser > ndvi_soil ({ndvi_soil})")

    fc = ((ndvi_f - ndvi_soil) / denom) ** 2
    fc = np.clip(fc, 0.0, 1.0)

    C = np.exp(-alpha * fc)
    C = np.clip(C, 0.001, 1.0)

    if nodata is not None:
        C = np.where(mask_nd, np.nan, C)

    return C.astype(np.float32)


# ── Datos sintéticos ──────────────────────────────────────────────────────────

def make_synthetic_ndvi(rows: int, cols: int, *, seed: int = 42) -> np.ndarray:
    """
    NDVI sintético para la cuenca alta del Chili.

    Distribución simulada:
      - Zonas altas (norte): pajonal denso + bofedales → NDVI 0.25–0.55
      - Pendientes medias: pastizales + matorral → NDVI 0.15–0.35
      - Zonas bajas / valles: cultivos + suelo desnudo → NDVI 0.05–0.25
    """
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:rows, 0:cols]

    # Gradiente altitudinal (más vegetación en zonas altas = menor y)
    base = 0.40 - 0.25 * (y / (rows - 1))

    # Parches de bofedal (zonas húmedas en el noroeste)
    bofedal = 0.15 * np.exp(-((x - 0.2 * cols)**2 + (y - 0.3 * rows)**2) / (2 * 12**2))

    # Zonas de suelo desnudo / roca (cimas)
    bare = -0.15 * np.exp(-((x - 0.75 * cols)**2 + (y - 0.2 * rows)**2) / (2 * 8**2))

    noise = 0.04 * rng.standard_normal((rows, cols))

    ndvi = np.clip(base + bofedal + bare + noise, 0.02, 0.75)
    return ndvi.astype(np.float32)


def make_synthetic_c(rows: int, cols: int, *, seed: int = 42) -> np.ndarray:
    """Factor C sintético derivado de NDVI plausible."""
    ndvi = make_synthetic_ndvi(rows, cols, seed=seed)
    return c_from_ndvi(ndvi)
