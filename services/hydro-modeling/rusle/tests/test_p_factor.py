"""Tests del factor P — Prácticas de apoyo."""

import numpy as np
import pytest

from src.factors.p_factor import P_BY_LANDUSE, make_synthetic_p, p_constant, p_from_landuse


def test_p_constant_default():
    """Sin prácticas (default) → todos los valores = 1.0."""
    p = p_constant((10, 15))
    assert np.all(p == 1.0)
    assert p.shape == (10, 15)
    assert p.dtype == np.float32


def test_p_constant_terrace():
    """Terrazas → P = 0.12 (valor de referencia Wischmeier & Smith)."""
    p = p_constant((5, 5), value=0.12)
    assert np.allclose(p, 0.12)


def test_p_constant_out_of_range():
    """P fuera de [0.05, 1.0] → ValueError."""
    with pytest.raises(ValueError):
        p_constant((5, 5), value=0.0)
    with pytest.raises(ValueError):
        p_constant((5, 5), value=1.5)


def test_p_from_landuse_bare_soil():
    """Suelo desnudo → P = 1.0 (sin prácticas)."""
    lc = np.array([["bare_soil", "rock"], ["bofedal", "terrace"]])
    p = p_from_landuse(lc)
    assert p[0, 0] == pytest.approx(P_BY_LANDUSE["bare_soil"])
    assert p[1, 0] == pytest.approx(P_BY_LANDUSE["bofedal"])
    assert p[1, 1] == pytest.approx(P_BY_LANDUSE["terrace"])


def test_p_from_landuse_unknown_class():
    """Clase desconocida usa el default (1.0)."""
    lc = np.array([["unknown_landuse"]])
    p = p_from_landuse(lc)
    assert p[0, 0] == pytest.approx(1.0)


def test_p_from_landuse_custom_mapping():
    """Mapeo personalizado tiene prioridad sobre P_BY_LANDUSE."""
    lc = np.array([["bare_soil"]])
    p = p_from_landuse(lc, mapping={"bare_soil": 0.60})
    assert p[0, 0] == pytest.approx(0.60)


def test_p_from_landuse_shape():
    """Output tiene la misma forma que el input."""
    lc = np.full((7, 9), "grassland_light")
    p = p_from_landuse(lc)
    assert p.shape == (7, 9)


def test_p_catalog_values_in_range():
    """Todos los valores del catálogo deben estar en [0.05, 1.0]."""
    for name, val in P_BY_LANDUSE.items():
        assert 0.05 <= val <= 1.0, f"P_BY_LANDUSE['{name}'] = {val} fuera de rango"


def test_synthetic_p_all_ones():
    """P sintético (sprint 3 placeholder) = 1.0 en toda la cuenca."""
    p = make_synthetic_p(15, 20)
    assert np.all(p == 1.0)
    assert p.shape == (15, 20)
