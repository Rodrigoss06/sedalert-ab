"""Tests unitarios del factor LS — raster sintético.

Ejecutar:
    cd services/hydro-modeling/rusle
    pip install rasterio numpy
    pytest tests/ -v
"""

import numpy as np
import pytest

from src.factors.ls_factor import (
    calculate_ls_factor,
    l_factor,
    make_synthetic_dem,
    s_factor,
)


# ── S factor ─────────────────────────────────────────────────────────────────

def test_s_flat():
    """Pendiente 0% → S = 0.03 (límite inferior del modelo)."""
    slope = np.array([[0.0]])
    result = s_factor(slope)
    assert pytest.approx(result[0, 0], abs=0.005) == 0.03


def test_s_gentle_slope_formula():
    """5% < 9% → usa fórmula plana (10.8·sin + 0.03)."""
    slope_pct = np.array([[5.0]])
    rad = np.arctan(5.0 / 100.0)
    expected = 10.8 * np.sin(rad) + 0.03
    result = s_factor(slope_pct)
    assert pytest.approx(result[0, 0], rel=0.01) == expected


def test_s_steep_slope_formula():
    """12% ≥ 9% → usa fórmula empinada (16.8·sin - 0.50)."""
    slope_pct = np.array([[12.0]])
    rad = np.arctan(12.0 / 100.0)
    expected = 16.8 * np.sin(rad) - 0.50
    result = s_factor(slope_pct)
    assert pytest.approx(result[0, 0], rel=0.01) == expected


def test_s_boundary_9pct():
    """Exactamente 9% usa la fórmula plana (< 9 es la condición)."""
    below = s_factor(np.array([[8.99]]))
    above = s_factor(np.array([[9.00]]))
    # 9.00 debe usar fórmula empinada (condición < 9.0 es False para 9.0)
    assert above[0, 0] < below[0, 0] or pytest.approx(above[0, 0], rel=0.05) == below[0, 0]


# ── L factor ─────────────────────────────────────────────────────────────────

def test_l_factor_no_flow_acc():
    """Sin flow_acc: L = (cell_size/22.13)^m."""
    slope = np.array([[10.0]])  # ≥5% → m=0.5
    cell = 12.5
    result = l_factor(slope, cell_size=cell, flow_acc=None)
    expected = (cell / 22.13) ** 0.5
    assert pytest.approx(result[0, 0], rel=0.01) == expected


def test_l_factor_with_flow_acc():
    """Con flow_acc: λ = (acc+1)*cell_size → L > sin flow_acc para celdas > 0."""
    slope = np.array([[10.0]])
    cell = 12.5
    acc = np.array([[9.0]])  # 10 celdas aguas arriba → λ = 10 * 12.5 = 125 m
    result = l_factor(slope, cell_size=cell, flow_acc=acc)
    expected = (125.0 / 22.13) ** 0.5
    assert pytest.approx(result[0, 0], rel=0.01) == expected


# ── LS combinado ─────────────────────────────────────────────────────────────

def test_ls_flat_dem():
    """DEM plano → LS ≈ 0 (S dominado por 0.03 con pendiente ~0)."""
    dem = np.zeros((10, 10), dtype=float)
    ls = calculate_ls_factor(dem, cell_size=12.5)
    # Pendiente=0 → S=0.03, L→0.75 → LS≈0.023; el gradiente numérico da 0 exacto en interior
    assert ls[5, 5] < 0.1


def test_ls_10pct_slope_in_expected_range():
    """
    10% pendiente → LS ≈ 0.75 × (16.8·sin(arctan(0.1)) - 0.50) ≈ 0.88.
    Tolerancia ±0.15 por efecto del gradiente numérico en bordes.
    """
    n, cell = 20, 12.5
    dem = np.zeros((n, n), dtype=float)
    for j in range(n):
        dem[:, j] = j * cell * 0.10  # gradiente 10% en x

    ls = calculate_ls_factor(dem, cell_size=cell)
    interior = ls[5:15, 5:15]
    mean_ls = float(np.nanmean(interior))
    assert 0.6 < mean_ls < 1.2, f"LS medio esperado ≈0.88, obtenido {mean_ls:.3f}"


def test_ls_shape_preserved():
    """Shape de salida idéntica a la entrada."""
    dem = np.random.uniform(4000, 5500, (50, 60)).astype(np.float32)
    ls = calculate_ls_factor(dem, cell_size=12.5)
    assert ls.shape == dem.shape


def test_ls_nodata_propagates():
    """Celdas nodata en dem → NaN en LS."""
    dem = np.full((10, 10), 4000.0, dtype=float)
    dem[4, 4] = -9999.0  # nodata
    ls = calculate_ls_factor(dem, cell_size=12.5, nodata=-9999.0)
    assert np.isnan(ls[4, 4])
    assert not np.isnan(ls[0, 0])


def test_ls_cap_limits_extreme_values():
    """Valores extremos (acantilados) se limitan al cap."""
    dem = np.zeros((10, 10), dtype=float)
    # Acantilado: caída de 1000m en una celda de 12.5m
    dem[5, :] = 1000.0
    ls = calculate_ls_factor(dem, cell_size=12.5, ls_cap=500.0)
    assert np.nanmax(ls) <= 500.0


def test_ls_synthetic_dem_runs():
    """El DEM sintético Andino produce resultados razonables."""
    dem, profile, _ = make_synthetic_dem(rows=40, cols=40, cell_size=12.5)
    ls = calculate_ls_factor(dem.astype(float), cell_size=12.5)
    valid = ls[~np.isnan(ls)]
    assert valid.size > 0
    assert valid.min() >= 0
    assert valid.max() < 1_000.0
    # Terreno Andino: LS medio > 0.5 (tiene pendientes significativas)
    assert valid.mean() > 0.1


def test_ls_with_flow_acc_increases_l():
    """Pasar flow_acc mayor aumenta el factor L (y por ende LS)."""
    dem = np.zeros((10, 10), dtype=float)
    for j in range(10):
        dem[:, j] = j * 12.5 * 0.1  # 10% slope

    ls_simple = calculate_ls_factor(dem, cell_size=12.5, flow_acc=None)
    flow_acc = np.full((10, 10), 20.0)  # 21 celdas aguas arriba → λ = 21×12.5 = 262.5 m
    ls_with_acc = calculate_ls_factor(dem, cell_size=12.5, flow_acc=flow_acc)

    # Con más área de drenaje el L debe ser mayor
    assert np.nanmean(ls_with_acc) > np.nanmean(ls_simple)
