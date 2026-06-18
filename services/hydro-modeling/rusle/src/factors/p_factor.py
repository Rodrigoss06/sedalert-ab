"""RUSLE Factor P — Prácticas de apoyo (Support Practices).

Sprint 3: placeholder uniforme = 1.0 (sin prácticas de conservación).
La cuenca alta del Chili actualmente no tiene prácticas de manejo sistemáticas
de conservación de suelos documentadas → P = 1.0 es conservador y correcto.

El factor es configurable por tipo de uso de suelo para sprints futuros cuando
se integre la clasificación de uso de suelo de Sentinel-2 / MapBiomas Perú.

Rango: 0.10 (terrazas con banco + contorno en pendiente fuerte, muy efectivas)
       a 1.00 (sin prácticas → erosión libre).

Tabla de referencia (Wischmeier & Smith 1978):
  Cultivo en surcos ↓ pendiente       → P = 1.00
  Cultivo en contorno (3–8%)          → P = 0.50
  Cultivo en contorno (9–12%)         → P = 0.60
  Terrazas de formación lenta         → P = 0.10–0.15
  Pastizal sin sobrepastoreo          → P = 0.40
  Pastizal con sobrepastoreo intenso  → P = 0.80–1.00
  Bofedal / área protegida            → P = 0.10–0.20
"""

from __future__ import annotations

import numpy as np

# Valores de P por clase de uso de suelo (para uso futuro con clasificación Sentinel-2)
P_BY_LANDUSE: dict[str, float] = {
    "bare_soil":        1.00,
    "cropland_downhill":1.00,
    "cropland_contour": 0.55,
    "terrace":          0.12,
    "grassland_heavy":  0.85,
    "grassland_light":  0.45,
    "bofedal":          0.15,
    "shrubland":        0.50,
    "rock":             0.90,
    "default":          1.00,
}


def p_constant(shape: tuple[int, ...], value: float = 1.0) -> np.ndarray:
    """
    Factor P uniforme. Default 1.0 = sin prácticas de conservación.

    Sprint 3: única implementación disponible (RF-05 mínimo viable).
    Sprint 6+: p_from_landuse() usando clasificación Sentinel-2.
    """
    if not (0.05 <= value <= 1.0):
        raise ValueError(f"P debe estar en [0.05, 1.0], recibido: {value}")
    return np.full(shape, value, dtype=np.float32)


def p_from_landuse(landuse_class: np.ndarray, mapping: dict[str, float] | None = None) -> np.ndarray:
    """
    Factor P desde clasificación de uso de suelo.

    Args:
        landuse_class: Array de strings o enteros con clase de uso.
                       Claves válidas: ver P_BY_LANDUSE.
        mapping:       Mapeo clase→P personalizado. Si None usa P_BY_LANDUSE.

    Returns:
        P array float32, misma forma que landuse_class.
    """
    m = {**P_BY_LANDUSE, **(mapping or {})}
    default = m.get("default", 1.0)
    vfunc = np.vectorize(lambda cls: m.get(str(cls), default))
    return vfunc(landuse_class).astype(np.float32)


def make_synthetic_p(rows: int, cols: int) -> np.ndarray:
    """Factor P sintético = 1.0 (sin prácticas) — mismo resultado en todo el raster."""
    return p_constant((rows, cols), value=1.0)
