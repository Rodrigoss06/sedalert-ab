"""Tests del factor K — Erodabilidad del suelo (fórmula EPIC)."""

import numpy as np
import pytest

from src.factors.k_factor import k_epic, make_synthetic_k, make_synthetic_soil_props


# ── Valores numéricos verificables ───────────────────────────────────────────

def _k_scalar(sa, si, cl, oc):
    return float(k_epic(
        np.array([[sa]]), np.array([[si]]),
        np.array([[cl]]), np.array([[oc]])
    ).flat[0])


def test_k_typical_andean_volcanic():
    """Suelo volcánico tipo andisol: K ≈ 0.018–0.030."""
    # Sa=50%, Si=25%, Cl=25%, OC=3% → típico andisol Sierra Sur
    k = _k_scalar(50, 25, 25, 3.0)
    assert 0.010 < k < 0.045, f"K andisol fuera de rango: {k:.4f}"


def test_k_medium_soil():
    """Franco arenoso con OC moderada: K ≈ 0.020–0.035."""
    k = _k_scalar(45, 30, 25, 2.0)
    assert 0.015 < k < 0.040, f"K franco-arenoso fuera de rango: {k:.4f}"


def test_k_high_oc_bofedal():
    """Suelo de bofedal (alto OC): K < suelo mineral comparable."""
    k_bofedal = _k_scalar(30, 35, 35, 8.0)   # OC alto
    k_mineral  = _k_scalar(30, 35, 35, 1.0)   # OC bajo
    assert k_bofedal < k_mineral, "OC alto debe reducir K (más resistente)"


def test_k_high_silt_more_erodible():
    """Suelo limoso (sin estructura): K mayor que suelo arcilloso equivalente."""
    k_silty = _k_scalar(20, 65, 15, 2.0)
    k_clay  = _k_scalar(15, 20, 65, 2.0)
    assert k_silty > k_clay, "Suelo limoso debe ser más erodible que arcilloso"


def test_k_range_clipped():
    """Valores extremos clipeados a [0.001, 0.1]."""
    # Caso extremo: arena pura + sin OC
    k_high = _k_scalar(95, 3, 2, 0.1)
    assert k_high <= 0.1

    # Caso extremo: arcilla pura + OC muy alto (suelo estable)
    k_low = _k_scalar(5, 5, 90, 12.0)
    assert k_low >= 0.001


def test_k_shape_preserved():
    """Output tiene la misma forma que los inputs."""
    sa = np.random.uniform(20, 60, (25, 30))
    si = np.random.uniform(15, 40, (25, 30))
    cl = np.random.uniform(10, 35, (25, 30))
    oc = np.random.uniform(0.5, 5.0, (25, 30))
    k = k_epic(sa, si, cl, oc)
    assert k.shape == (25, 30)


def test_k_dtype_float32():
    """Output siempre float32."""
    k = k_epic(
        np.array([[45.0]]), np.array([[30.0]]),
        np.array([[25.0]]), np.array([[2.0]])
    )
    assert k.dtype == np.float32


# ── Propiedades sintéticas ────────────────────────────────────────────────────

def test_synthetic_soil_props_sum_100():
    """Sand + silt + clay deben sumar 100 % en cada celda."""
    sa, si, cl, _ = make_synthetic_soil_props(20, 20)
    total = sa + si + cl
    assert np.allclose(total, 100.0, atol=0.5), f"Suma ≠ 100: {total.min():.2f}–{total.max():.2f}"


def test_synthetic_soil_oc_positive():
    """Carbono orgánico debe ser positivo en toda la cuenca."""
    _, _, _, oc = make_synthetic_soil_props(20, 20)
    assert np.all(oc > 0), "OC debe ser positivo"


def test_synthetic_k_shape():
    """K sintético tiene la forma correcta."""
    k = make_synthetic_k(30, 40)
    assert k.shape == (30, 40)


def test_synthetic_k_range():
    """K sintético en rango válido para los Andes."""
    k = make_synthetic_k(50, 50)
    assert k.min() >= 0.001
    assert k.max() <= 0.1
    # Media esperada para suelos andinos: 0.015–0.040
    assert 0.010 < float(k.mean()) < 0.060, f"K medio inesperado: {k.mean():.4f}"
