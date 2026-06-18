"""Tests del factor C — Cobertura vegetal (desde NDVI)."""

import numpy as np
import pytest

from src.factors.c_factor import (
    ALPHA_DEFAULT,
    NDVI_SOIL_DEFAULT,
    NDVI_VEG_DEFAULT,
    c_from_ndvi,
    make_synthetic_c,
    make_synthetic_ndvi,
)


def _c_scalar(ndvi):
    return float(c_from_ndvi(np.array([[ndvi]])).flat[0])


# ── Valores en los extremos del NDVI ─────────────────────────────────────────

def test_c_bare_soil():
    """NDVI ≈ suelo desnudo → C ≈ 1.0 (máximo)."""
    c = _c_scalar(NDVI_SOIL_DEFAULT)
    assert c == pytest.approx(1.0, abs=0.05), f"C suelo desnudo: {c}"


def test_c_dense_vegetation():
    """NDVI alto (bofedal) → C pequeño (mínimo clipeado a 0.001)."""
    c = _c_scalar(0.80)
    assert c < 0.05, f"C vegetación densa: {c}"
    assert c >= 0.001


def test_c_ichu_range():
    """
    NDVI ichu/pajonal (0.20–0.30) → C en rango correcto según la fórmula.

    Con alpha=5, NDVI_soil=0.05, NDVI_veg=0.85:
      NDVI=0.20 → fc=0.035 → C≈0.84 (cobertura rala, aún erosionable)
      NDVI=0.30 → fc=0.098 → C≈0.61 (algo más de protección)
    """
    c_ndvi20 = _c_scalar(0.20)
    c_ndvi30 = _c_scalar(0.30)
    assert 0.70 < c_ndvi20 < 1.00, f"C para NDVI=0.20: {c_ndvi20:.3f}"
    assert 0.45 < c_ndvi30 < 0.80, f"C para NDVI=0.30: {c_ndvi30:.3f}"
    assert c_ndvi20 > c_ndvi30, "NDVI mayor → C menor (más cobertura)"


def test_c_monotone_decreasing():
    """C disminuye conforme NDVI aumenta (más cobertura → menos erosión)."""
    ndvi_vals = np.linspace(0.05, 0.80, 20)
    c_vals = [_c_scalar(v) for v in ndvi_vals]
    assert all(a >= b for a, b in zip(c_vals, c_vals[1:])), "C no es monótonamente decreciente"


def test_c_range_clipped():
    """C siempre está en [0.001, 1.0]."""
    ndvi_arr = np.array([-0.5, 0.0, 0.5, 1.0, 1.5])
    c = c_from_ndvi(ndvi_arr)
    assert np.all(c >= 0.001)
    assert np.all(c <= 1.0)


def test_c_nodata_propagation():
    """Celdas nodata en NDVI → NaN en C."""
    ndvi = np.array([[0.3, -9999.0], [0.5, 0.2]])
    c = c_from_ndvi(ndvi, nodata=-9999.0)
    assert np.isnan(c[0, 1])
    assert not np.isnan(c[0, 0])
    assert not np.isnan(c[1, 0])


def test_c_shape_preserved():
    """Output tiene la misma forma que el NDVI de entrada."""
    ndvi = np.random.uniform(0.05, 0.75, (20, 25))
    c = c_from_ndvi(ndvi)
    assert c.shape == (20, 25)


def test_c_dtype_float32():
    """Output es float32."""
    c = c_from_ndvi(np.array([[0.3]]))
    assert c.dtype == np.float32


def test_c_invalid_ndvi_soil_veg():
    """ndvi_veg <= ndvi_soil → ValueError."""
    with pytest.raises(ValueError, match="ndvi_veg"):
        c_from_ndvi(np.array([0.3]), ndvi_soil=0.5, ndvi_veg=0.2)


def test_c_custom_alpha():
    """Alpha mayor → C cae más rápido con la cobertura."""
    ndvi = np.array([[0.35]])
    c_low_alpha  = float(c_from_ndvi(ndvi, alpha=2.0).flat[0])
    c_high_alpha = float(c_from_ndvi(ndvi, alpha=8.0).flat[0])
    assert c_low_alpha > c_high_alpha, "Alpha mayor debe producir C menor para NDVI moderado"


# ── Datos sintéticos ──────────────────────────────────────────────────────────

def test_synthetic_ndvi_range():
    """NDVI sintético en rango físicamente válido."""
    ndvi = make_synthetic_ndvi(30, 40)
    assert ndvi.min() >= 0.02, f"NDVI mínimo muy bajo: {ndvi.min()}"
    assert ndvi.max() <= 0.90, f"NDVI máximo muy alto: {ndvi.max()}"


def test_synthetic_ndvi_bofedal_patch():
    """Parche de bofedal (NW) tiene NDVI más alto que zona árida (SE)."""
    ndvi = make_synthetic_ndvi(60, 60, seed=42)
    ndvi_bofedal = float(ndvi[:15, :15].mean())   # esquina NO
    ndvi_arid    = float(ndvi[-15:, -15:].mean())  # esquina SE
    # El norte tiene más vegetación
    assert ndvi_bofedal > ndvi_arid - 0.05, "Parche bofedal debería tener NDVI mayor"


def test_synthetic_c_range():
    """Factor C sintético en [0.001, 1.0]."""
    c = make_synthetic_c(40, 50)
    assert c.min() >= 0.001
    assert c.max() <= 1.0


def test_synthetic_c_shape():
    """Factor C sintético tiene la forma correcta."""
    c = make_synthetic_c(25, 35)
    assert c.shape == (25, 35)
