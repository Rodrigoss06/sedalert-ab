"""RUSLE Factor LS — Longitud-Pendiente.

Implementación basada en:
  - Renard et al. (1997) USDA Agriculture Handbook 703 (fórmulas canónicas).
  - McCool et al. (1987, 1989) para coeficientes S y exponente m.
  - Van der Knijff et al. (1999) para enfoque raster con área de drenaje.

El factor LS es adimensional y representa la relación entre la pérdida de suelo
en una parcela dada frente a una parcela USLE estándar (22.13 m de largo, 9% pendiente).

Restricciones de diseño:
  - Solo NumPy y rasterio. Sin SAGA ni GRASS.
  - Sin flow-accumulation real en Sprint 2 (lambda_ = cell_size).
    Cuando se integre pysheds en Sprint 3 se puede pasar flow_acc.
"""

from __future__ import annotations

import logging
from io import BytesIO
from pathlib import Path
from typing import Optional

import numpy as np
import rasterio
from rasterio.transform import Affine

log = logging.getLogger(__name__)


# ── Subfactores ───────────────────────────────────────────────────────────────

def _m_exponent(slope_pct: np.ndarray) -> np.ndarray:
    """Exponente m del factor L. Varía con la pendiente (McCool 1989)."""
    return np.where(
        slope_pct >= 5.0, 0.5,
        np.where(slope_pct >= 3.0, 0.4,
        np.where(slope_pct >= 1.0, 0.3, 0.2)),
    )


def s_factor(slope_pct: np.ndarray) -> np.ndarray:
    """
    Factor S (inclinación de pendiente). Foster et al. 1977; McCool et al. 1987.

    S = 10.8·sin(θ) + 0.03  para pendiente < 9 %
    S = 16.8·sin(θ) - 0.50  para pendiente ≥ 9 %
    """
    slope_rad = np.arctan(slope_pct / 100.0)
    sin_s = np.sin(slope_rad)
    return np.where(
        slope_pct < 9.0,
        10.8 * sin_s + 0.03,
        16.8 * sin_s - 0.50,
    )


def l_factor(
    slope_pct: np.ndarray,
    cell_size: float,
    flow_acc: Optional[np.ndarray] = None,
) -> np.ndarray:
    """
    Factor L (longitud de ladera).

    Si flow_acc está disponible (células enteras, D8):
        λ = (flow_acc + 1) × cell_size  [m]
    Si no (Sprint 2):
        λ = cell_size  (ladera de una celda, conservador)

    L = (λ / 22.13) ^ m
    """
    m = _m_exponent(slope_pct)
    if flow_acc is not None:
        lambda_ = (flow_acc.astype(float) + 1.0) * cell_size
    else:
        lambda_ = np.full_like(slope_pct, float(cell_size))
    return (lambda_ / 22.13) ** m


# ── Factor LS combinado ───────────────────────────────────────────────────────

def calculate_ls_factor(
    dem: np.ndarray,
    cell_size: float,
    flow_acc: Optional[np.ndarray] = None,
    nodata: float = -9999.0,
    ls_cap: float = 1_000.0,
) -> np.ndarray:
    """
    Calcula el factor LS de RUSLE a partir de un DEM.

    Args:
        dem:       Array de elevación en metros. Shape (rows, cols).
        cell_size: Tamaño de celda en metros (requiere CRS proyectado).
        flow_acc:  Acumulación de flujo en número de celdas (opcional).
                   None → usa ladera de una celda (conservador, Sprint 2).
        nodata:    Valor de nodata en dem; se propaga como NaN en salida.
        ls_cap:    Límite superior para valores extremos (acantilados, cauces).

    Returns:
        LS array float32, misma forma que dem.
        Valores nodata → NaN.
    """
    if dem.ndim != 2:
        raise ValueError(f"dem debe ser 2D, shape={dem.shape}")
    if cell_size <= 0:
        raise ValueError(f"cell_size debe ser > 0, got {cell_size}")

    dem_f = np.where(dem == nodata, np.nan, dem.astype(np.float64))

    # Gradiente por diferencias centrales
    # np.gradient rellena bordes con diferencias unilaterales
    fill = np.where(np.isnan(dem_f), 0.0, dem_f)
    dz_dy, dz_dx = np.gradient(fill, cell_size)

    slope_rad = np.arctan(np.sqrt(dz_dx**2 + dz_dy**2))
    slope_pct = np.tan(slope_rad) * 100.0

    s = s_factor(slope_pct)
    l = l_factor(slope_pct, cell_size, flow_acc)

    ls = (l * s).astype(np.float32)
    ls = np.where(np.isnan(dem_f), np.nan, ls)
    ls = np.where(~np.isnan(ls), np.clip(ls, 0.0, ls_cap), np.nan)

    valid = ls[~np.isnan(ls)]
    if valid.size > 0:
        log.debug(
            "LS stats: min=%.2f mean=%.2f p95=%.2f max=%.2f",
            valid.min(), valid.mean(),
            np.percentile(valid, 95), valid.max(),
        )

    return ls


# ── I/O GeoTIFF ──────────────────────────────────────────────────────────────

def read_dem(path: str | Path) -> tuple[np.ndarray, dict, Affine]:
    """Lee un DEM GeoTIFF y devuelve (array, rasterio_profile, transform)."""
    with rasterio.open(str(path)) as src:
        dem = src.read(1)
        profile = src.profile.copy()
        transform = src.transform
    return dem, profile, transform


def write_ls_geotiff(
    ls: np.ndarray,
    profile: dict,
    path: str | Path,
) -> None:
    """Escribe el factor LS como GeoTIFF LZW float32."""
    out_profile = profile.copy()
    out_profile.update(
        dtype="float32",
        count=1,
        compress="lzw",
        predictor=2,
        nodata=-9999.0,
    )
    data = np.where(np.isnan(ls), -9999.0, ls).astype(np.float32)
    with rasterio.open(str(path), "w", **out_profile) as dst:
        dst.write(data, 1)


def ls_to_png(ls: np.ndarray, path: str | Path) -> None:
    """
    Genera un PNG RGBA colorizado del factor LS.

    Colormap RdYlGn_r: rojo=alto riesgo erosivo, verde=bajo riesgo.
    Normaliza al percentil 98 para no saturar por valores extremos.
    """
    import matplotlib.pyplot as plt
    from PIL import Image

    valid = ls[~np.isnan(ls)]
    if valid.size == 0:
        # Imagen en blanco
        Image.new("RGBA", (ls.shape[1], ls.shape[0]), (0, 0, 0, 0)).save(str(path))
        return

    vmax = float(np.percentile(valid, 98))
    vmin = float(valid.min())

    ls_norm = np.clip((ls - vmin) / (vmax - vmin + 1e-9), 0.0, 1.0)
    ls_norm = np.where(np.isnan(ls), 0.0, ls_norm)

    cmap = plt.get_cmap("RdYlGn_r")
    rgba = (cmap(ls_norm) * 255).astype(np.uint8)

    # Nodata → transparente
    rgba[..., 3] = np.where(np.isnan(ls), 0, 200)

    Image.fromarray(rgba, "RGBA").save(str(path))


# ── DEM sintético para demo / CI sin datos reales ────────────────────────────

def make_synthetic_dem(
    rows: int = 120,
    cols: int = 120,
    cell_size: float = 12.5,
    *,
    seed: int = 42,
) -> tuple[np.ndarray, dict, Affine]:
    """
    DEM sintético que imita la morfología Andina de la cuenca alta del Chili.

    Terreno de referencia: subcuenca Sumbay (~3 800–5 500 m.s.n.m.).
    Devuelve (dem, rasterio_profile, transform) listo para calcular LS.
    """
    rng = np.random.default_rng(seed)

    y, x = np.mgrid[0:rows, 0:cols]
    cx, cy = cols / 2, rows / 2

    # Altiplano base
    dem = np.full((rows, cols), 4_200.0)

    # Cordillera principal (noroeste)
    dem += 1_200 * np.exp(-((x - 0.25 * cols) ** 2 + (y - 0.3 * rows) ** 2) / (2 * 18**2))
    # Volcán secundario (este)
    dem += 900 * np.exp(-((x - 0.75 * cols) ** 2 + (y - 0.65 * rows) ** 2) / (2 * 12**2))
    # Valle del río Sumbay
    dem -= 350 * np.exp(-((x - cx) ** 2 + (y - 0.6 * rows) ** 2) / (2 * 25**2))
    # Ruido topográfico suavizado
    dem += 80 * rng.standard_normal((rows, cols))

    # CRS ficticio: UTM 19S, esquina SW de la cuenca Sumbay
    transform = Affine(cell_size, 0.0, 270_000.0, 0.0, -cell_size, 8_260_000.0)
    profile = {
        "driver": "GTiff",
        "dtype": "float32",
        "width": cols,
        "height": rows,
        "count": 1,
        "crs": "EPSG:32719",
        "transform": transform,
        "nodata": -9999.0,
    }

    return dem.astype(np.float32), profile, transform
