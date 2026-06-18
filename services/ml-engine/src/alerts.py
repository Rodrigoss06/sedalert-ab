"""Lógica de niveles de alerta — RN-01 y RN-02."""

from typing import Literal

AlertLevel = Literal["VERDE", "AMARILLO", "ROJO"]

# Turbidez (NTU) — RN-01 / RN-02
# VERDE    : ≤ 100 NTU  (estado normal)
# AMARILLO : > 100 NTU y ≤ 200 NTU (vigilancia)
# ROJO     : > 200 NTU  ← RN-02: notificación obligatoria AUTODEMA + ANA
TURBIDITY_AMARILLO = 100.0
TURBIDITY_ROJO = 200.0

# Nivel de agua (m)
LEVEL_AMARILLO = 3.0
LEVEL_ROJO = 4.5

# Precipitación (mm/h)
PRECIP_AMARILLO = 10.0
PRECIP_ROJO = 30.0


def get_alert_level(sensor_type: str, value: float) -> AlertLevel:
    if sensor_type == "turbidity":
        if value > TURBIDITY_ROJO:
            return "ROJO"
        if value > TURBIDITY_AMARILLO:
            return "AMARILLO"
        return "VERDE"

    if sensor_type == "water_level":
        if value > LEVEL_ROJO:
            return "ROJO"
        if value > LEVEL_AMARILLO:
            return "AMARILLO"
        return "VERDE"

    if sensor_type == "precipitation":
        if value > PRECIP_ROJO:
            return "ROJO"
        if value > PRECIP_AMARILLO:
            return "AMARILLO"
        return "VERDE"

    return "VERDE"
