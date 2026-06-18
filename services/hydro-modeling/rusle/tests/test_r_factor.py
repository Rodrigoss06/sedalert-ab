"""Tests del factor R — Erosividad de la lluvia."""

import numpy as np
import pytest

from src.factors.r_factor import (
    make_synthetic_monthly_precip,
    make_synthetic_r,
    r_from_annual_precip,
    r_from_monthly_precip,
)


def test_r_from_monthly_single_station():
    """Precipitación mensual conocida → R en rango plausible para los Andes."""
    # Distribución típica de Arequipa sierra (~350mm/año)
    monthly = np.array([55, 70, 40, 15, 5, 2, 1, 2, 8, 12, 20, 45], dtype=float)
    r = r_from_monthly_precip(monthly)
    # MFI = Σ(pi²/P) con P=275mm → R = 17.02 × MFI
    # Comprobación de rango razonable para la Sierra Sur
    assert float(r) > 200, f"R muy bajo: {r}"
    assert float(r) < 3_000, f"R muy alto: {r}"


def test_r_from_monthly_symmetry():
    """Concentrar lluvia en un mes aumenta R (MFI es sensible a la distribución)."""
    uniform = np.full(12, 30.0)    # 360mm, distribuido uniformemente
    concentrated = np.array([0, 0, 0, 0, 0, 0, 360, 0, 0, 0, 0, 0], dtype=float)
    r_unif = float(r_from_monthly_precip(uniform))
    r_conc = float(r_from_monthly_precip(concentrated))
    assert r_conc > r_unif, "Lluvia concentrada debe dar R mayor (más erosivo)"


def test_r_from_monthly_zero_precip():
    """Precipitación cero → R = 0."""
    monthly = np.zeros(12)
    r = r_from_monthly_precip(monthly)
    assert float(r) == pytest.approx(0.0, abs=1e-3)


def test_r_from_monthly_raster():
    """Input 3D (12, rows, cols) → output 2D (rows, cols)."""
    monthly = make_synthetic_monthly_precip(10, 10)
    assert monthly.shape == (12, 10, 10)
    r = r_from_monthly_precip(monthly)
    assert r.shape == (10, 10)
    assert np.all(r >= 0)


def test_r_from_monthly_wrong_months():
    """11 meses → ValueError."""
    with pytest.raises(ValueError, match="12 meses"):
        r_from_monthly_precip(np.ones(11))


def test_r_from_annual_range():
    """P = 300–600mm → R en rango esperado para Sierra Sur del Perú."""
    for p in [200, 300, 400, 500, 600]:
        r = float(r_from_annual_precip(np.array([p], dtype=float)).flat[0])
        assert r > 100, f"R({p}mm) = {r:.1f} es muy bajo"
        assert r < 5_000, f"R({p}mm) = {r:.1f} es muy alto"


def test_r_from_annual_monotone():
    """Más precipitación → más erosividad."""
    P = np.array([200.0, 400.0, 600.0])
    R = r_from_annual_precip(P)
    assert R[0] < R[1] < R[2], "R no es monótonamente creciente con P"


def test_r_from_annual_zero():
    """P = 0 → R ≈ 0 (sin lluvia no hay erosividad)."""
    r = float(r_from_annual_precip(np.array([0.0])).flat[0])
    assert r == pytest.approx(0.0, abs=1.0)


def test_synthetic_r_shape():
    """Raster sintético tiene la forma correcta."""
    r = make_synthetic_r(30, 40)
    assert r.shape == (30, 40)


def test_synthetic_r_range():
    """Raster sintético en rango plausible para la cuenca alta del Chili."""
    r = make_synthetic_r(50, 50)
    assert r.min() > 100, f"R mínimo muy bajo: {r.min()}"
    assert r.max() < 1_500, f"R máximo muy alto: {r.max()}"


def test_synthetic_r_spatial_gradient():
    """R más alto en la esquina superior (norte/noroeste) que en la inferior."""
    r = make_synthetic_r(40, 40, seed=42)
    r_north = float(r[:5, :].mean())
    r_south = float(r[-5:, :].mean())
    assert r_north > r_south, "R debería ser mayor en el norte (más lluvia)"
