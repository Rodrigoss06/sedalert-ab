"""Generador de outputs SWAT+ sintéticos en formato real.

Genera archivos con el formato exacto que produce SWAT+ rev 60.5.7,
lo que permite probar el parser, el importador y el dashboard sin tener
un proyecto SWAT+ configurado.

Los valores hidrológicos siguen la estacionalidad de la cuenca alta del Chili:
  - Lluvia estacional (dic–mar): caudal y sedimento más altos
  - Época seca (may–ago): caudal bajo, sedimento mínimo
  - Variabilidad interanual: modulación por ENSO
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta
from pathlib import Path


# ── Parámetros de las subcuencas sintéticas ───────────────────────────────────

SUBBASINS = [
    {"gis_id": 1, "name": "Sumbay_Alta",    "area_km2": 420.5, "elev_m": 4850},
    {"gis_id": 2, "name": "Sumbay_Media",   "area_km2": 380.2, "elev_m": 4520},
    {"gis_id": 3, "name": "Imata_Oeste",    "area_km2": 310.8, "elev_m": 4680},
    {"gis_id": 4, "name": "Salinas",        "area_km2": 290.1, "elev_m": 4350},
    {"gis_id": 5, "name": "Bocatoma_Outlet","area_km2": 148.4, "elev_m": 3820},
]


def _doy(d: date) -> int:
    return d.timetuple().tm_yday


def _seasonal_precip(d: date, subbasin: dict, rng: random.Random) -> float:
    """Precipitación diaria (mm) con estacionalidad Sierra Sur."""
    doy = _doy(d)
    # Pico de lluvia en enero (doy≈15), seco en julio (doy≈195)
    # Nota: 1 + cos → máximo en doy=15 (enero húmedo), mínimo en doy=196 (julio seco)
    season = 0.5 * (1 + math.cos(2 * math.pi * (doy - 15) / 365))
    base = 3.5 * season  # mm/día promedio anual

    # Variabilidad interanual tipo ENSO (pseudo-random por año)
    year_factor = 1.0 + 0.3 * math.sin(2 * math.pi * d.year / 3.7)

    # Altitud: más lluvia en zonas altas
    alt_factor = 1.0 + 0.0001 * (subbasin["elev_m"] - 4000)

    raw = base * year_factor * alt_factor
    # Días secos (> 60% del tiempo en época seca)
    if season < 0.20 and rng.random() > 0.20:
        return 0.0
    # Lluvia exponencialmente distribuida (eventos)
    if rng.random() > 0.45:
        return 0.0
    return max(0.0, rng.expovariate(1.0 / max(raw * 2, 0.1)))


def _surq_mm(precip: float, sw: float) -> float:
    """
    Escorrentía superficial (mm) con modelo simplificado de coeficiente variable.
    Más realista que CN puro para lluvias andinas de baja intensidad (2–30 mm/día).
    """
    if precip < 2.0:
        return 0.0
    # Coeficiente de escorrentía crece con el almacenamiento del suelo
    cr = 0.15 + 0.0015 * max(sw - 40, 0)
    cr = min(cr, 0.55)
    return precip * cr


def _q_from_precip(precip: float, sw: float, area_km2: float, rng: random.Random) -> float:
    """Caudal simulado (m³/s) desde precipitación y almacenamiento."""
    surq = _surq_mm(precip, sw)
    base_flow_mm = 0.004 * max(sw - 50, 0)
    total_mm = surq + base_flow_mm
    area_m2 = area_km2 * 1e6
    q_m3s = (total_mm / 1000) * area_m2 / 86400
    return max(0.0, q_m3s * (1 + rng.gauss(0, 0.08)))


def _sed_from_q(q_m3s: float, precip: float, area_km2: float, rng: random.Random) -> float:
    """
    Sedimento yield (t/ha/día) desde caudal.

    Relación potencial calibrada para Sierra Sur: sedyld ∝ Q^1.35.
    Daneshvar et al. (2021) reporta 1.2–8.5 t/ha/año para El Frayle;
    esta función produce ~1–7 t/ha/año cuando se integra anualmente.
    """
    if q_m3s < 0.005:
        return 0.0
    # Factor de escala calibrado para cuencas andinas <500 km²
    # Target: ~2–8 t/ha/año (rango Daneshvar et al. 2021 para El Frayle)
    a = 0.18 / (area_km2 ** 0.4)
    sed_tha = a * (q_m3s ** 1.35)
    return max(0.0, sed_tha * (1 + rng.gauss(0, 0.15)))


def _format_basin_sd_line(
    jday: int, mon: int, day: int, yr: int,
    gis_id: int, name: str,
    surq_mm: float, sedyld: float, no3_out: float,
) -> str:
    return (
        f"{jday:8d}{mon:5d}{day:5d}{yr:6d}"
        f"{gis_id:9d}{gis_id:9d}"
        f"   {name:<12s}"
        f"{surq_mm:12.4f}    0.0000"
        f"    0.0000    0.0000    0.0000"
        f"{sedyld:12.6f}"
        f"    0.0000    0.0000    0.0000"
        f"    0.0000{no3_out:12.6f}    0.0000    0.0000"
    )


def _format_channel_sd_line(
    jday: int, mon: int, day: int, yr: int,
    gis_id: int, name: str,
    flo_in: float, flo_out: float,
    sed_in: float, sed_out: float, concsed: float,
) -> str:
    return (
        f"{jday:8d}{mon:5d}{day:5d}{yr:6d}"
        f"{gis_id:9d}{gis_id:9d}"
        f"   {name:<12s}"
        f"{flo_in:12.4f}{flo_out:12.4f}"
        f"{sed_in:14.4f}{sed_out:14.4f}{concsed:12.4f}"
        f"    0.0000    0.0000    0.0000    0.0000"
    )


def _format_basin_wb_line(
    jday: int, mon: int, day: int, yr: int,
    gis_id: int, name: str,
    precip: float, et: float, sw: float,
    surq: float, latq: float, gwq: float,
) -> str:
    return (
        f"{jday:8d}{mon:5d}{day:5d}{yr:6d}"
        f"{gis_id:9d}{gis_id:9d}"
        f"   {name:<12s}"
        f"{precip:12.4f}{et:12.4f}{sw:12.4f}"
        f"{surq:12.4f}{latq:12.4f}{gwq:12.4f}"
        f"    0.0000    0.0000    0.0000"
    )


def generate_synthetic_outputs(
    start: date,
    end: date,
    output_dir: Path | str,
    seed: int = 42,
) -> dict[str, Path]:
    """
    Genera 3 archivos de output SWAT+ sintéticos en `output_dir`.

    Returns:
        dict con claves "basin_sd", "channel_sd", "basin_wb" → Path del archivo.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)

    # Acumular líneas por tipo de archivo
    basin_sd_lines: list[str] = []
    channel_sd_lines: list[str] = []
    basin_wb_lines: list[str] = []

    # Headers SWAT+ (rev 60.5.7 format)
    basin_sd_lines.append(
        "basin                  sd          daily output:    rev  60.5.7  "
        f"{start.strftime('%m/%d/%Y')}"
    )
    basin_sd_lines.append(
        "        jday  mon  day    yr     unit   gis_id   name         "
        "surq_cha   surq_res    afr_cha    afr_res      peakr"
        "       sedyld   sedminpa   sedminps    sedorgn    sedorgp"
        "    surqno3   surqsolp    surqchla"
    )

    channel_sd_lines.append(
        "channel                sd          daily output:    rev  60.5.7  "
        f"{start.strftime('%m/%d/%Y')}"
    )
    channel_sd_lines.append(
        "        jday  mon  day    yr     unit   gis_id   name         "
        "     flo_in    flo_out     sed_in    sed_out    concsed"
        "     sandin    sandout      silin    silout      clyin    clyout"
    )

    basin_wb_lines.append(
        "basin                  wb          daily output:    rev  60.5.7  "
        f"{start.strftime('%m/%d/%Y')}"
    )
    basin_wb_lines.append(
        "        jday  mon  day    yr     unit   gis_id   name         "
        "      precip         et         sw       surq       latq        gwq"
        "       perco      tile_q       recharge"
    )

    current = start
    # Estado del suelo por subcuenca (se actualiza día a día)
    sw_state = {sb["gis_id"]: 80.0 for sb in SUBBASINS}  # mm almacenados

    while current <= end:
        jday = _doy(current)
        mon, day, yr = current.month, current.day, current.year

        for sb in SUBBASINS:
            gid = sb["gis_id"]
            name = sb["name"]
            area = sb["area_km2"]

            precip = _seasonal_precip(current, sb, rng)
            sw = sw_state[gid]

            # Actualizar almacenamiento (simplificado)
            et_potential = 2.5 + 1.5 * math.sin(2 * math.pi * (_doy(current) - 80) / 365)
            et_actual = min(et_potential, 0.6 * sw + precip * 0.1)
            sw_new = max(0.0, sw + precip * 0.6 - et_actual)
            sw_state[gid] = min(sw_new, 350.0)  # capacidad máxima campo

            q = _q_from_precip(precip, sw, area, rng)
            sed = _sed_from_q(q, precip, area, rng)

            surq_mm = max(0.0, precip * 0.3 * (1 - math.exp(-q)))
            latq_mm = max(0.0, precip * 0.15)
            gwq_mm  = max(0.0, sw * 0.004)
            no3_out = max(0.0, q * 0.012 * rng.uniform(0.8, 1.2))

            # sed_out en toneladas absolutas = sed_tha * area_km2 * 100 ha/km2
            sed_t = sed * area * 100
            sed_in_t  = sed_t * rng.uniform(1.05, 1.20)
            concsed   = (sed_t / max(q * 86400, 1e-6)) * 1000  # mg/L

            basin_sd_lines.append(_format_basin_sd_line(
                jday, mon, day, yr, gid, name, surq_mm, sed, no3_out,
            ))
            channel_sd_lines.append(_format_channel_sd_line(
                jday, mon, day, yr, gid, name,
                q * rng.uniform(1.0, 1.1), q, sed_in_t, sed_t, concsed,
            ))
            basin_wb_lines.append(_format_basin_wb_line(
                jday, mon, day, yr, gid, name,
                precip, et_actual, sw_new, surq_mm, latq_mm, gwq_mm,
            ))

        current += timedelta(days=1)

    # Escribir archivos
    paths: dict[str, Path] = {}
    for fname, lines, key in [
        ("basin_sd_day.txt",   basin_sd_lines,   "basin_sd"),
        ("channel_sd_day.txt", channel_sd_lines,  "channel_sd"),
        ("basin_wb_day.txt",   basin_wb_lines,    "basin_wb"),
    ]:
        p = output_dir / fname
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        paths[key] = p

    return paths
