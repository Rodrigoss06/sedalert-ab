"""Tests unitarios de lógica de alertas — RN-01 / RN-02."""

import pytest
from src.alerts import get_alert_level


# ── Turbidez ────────────────────────────────────────────────────────────────

def test_turbidity_verde():
    assert get_alert_level("turbidity", 0) == "VERDE"
    assert get_alert_level("turbidity", 50) == "VERDE"
    assert get_alert_level("turbidity", 100) == "VERDE"


def test_turbidity_amarillo():
    assert get_alert_level("turbidity", 100.01) == "AMARILLO"
    assert get_alert_level("turbidity", 150) == "AMARILLO"
    assert get_alert_level("turbidity", 199.99) == "AMARILLO"


def test_turbidity_rojo_rn02():
    """RN-02: turbidez >200 NTU → ROJO, notificación AUTODEMA/ANA."""
    assert get_alert_level("turbidity", 200.01) == "ROJO"
    assert get_alert_level("turbidity", 250) == "ROJO"
    assert get_alert_level("turbidity", 1000) == "ROJO"


def test_turbidity_boundary_200():
    """El umbral exacto 200 NTU aún es AMARILLO; 200.01 ya es ROJO."""
    assert get_alert_level("turbidity", 200.0) == "AMARILLO"
    assert get_alert_level("turbidity", 200.001) == "ROJO"


# ── Nivel de agua ────────────────────────────────────────────────────────────

def test_water_level_levels():
    assert get_alert_level("water_level", 1.5) == "VERDE"
    assert get_alert_level("water_level", 3.5) == "AMARILLO"
    assert get_alert_level("water_level", 5.0) == "ROJO"


# ── Precipitación ────────────────────────────────────────────────────────────

def test_precipitation_levels():
    assert get_alert_level("precipitation", 5) == "VERDE"
    assert get_alert_level("precipitation", 20) == "AMARILLO"
    assert get_alert_level("precipitation", 40) == "ROJO"


# ── Tipo desconocido ─────────────────────────────────────────────────────────

def test_unknown_sensor_type_defaults_verde():
    assert get_alert_level("unknown_sensor", 9999) == "VERDE"
