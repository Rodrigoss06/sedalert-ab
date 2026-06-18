"""Tests del generador de outputs SWAT+ sintéticos."""

import math
from datetime import date, timedelta
from pathlib import Path

import pytest

from src.synthetic import (
    SUBBASINS,
    generate_synthetic_outputs,
    _seasonal_precip,
    _q_from_precip,
    _sed_from_q,
    _surq_mm,
)
import random


# ── Funciones internas ────────────────────────────────────────────────────────

def test_seasonal_precip_dry_season():
    """
    Mayo–agosto: precipitación media diaria baja (< 2 mm/día promedio mensual).
    Se usa promedio de 60 días del período seco para evitar variabilidad de muestra pequeña.
    """
    rng = random.Random(42)
    sb = SUBBASINS[0]
    dry_days = [
        _seasonal_precip(date(2021, m, d), sb, rng)
        for m in [6, 7, 8] for d in range(1, 21)  # 60 días de época seca
    ]
    mean_daily = sum(dry_days) / len(dry_days)
    assert mean_daily < 2.0, f"Época seca media {mean_daily:.2f} mm/día debe ser < 2 mm/día"


def test_seasonal_precip_wet_season():
    """Enero–marzo: posibilidad de lluvia mayor (no cero todo el tiempo)."""
    rng = random.Random(0)
    sb = SUBBASINS[0]
    # En 30 días de enero, al menos alguno debería tener lluvia
    days_with_rain = sum(
        1 for d in range(1, 31)
        if _seasonal_precip(date(2021, 1, d), sb, rng) > 0.0
    )
    assert days_with_rain > 0, "Enero debe tener al menos un día con lluvia"


def test_q_zero_when_no_rain():
    """Sin lluvia y suelo seco → caudal ≈ 0."""
    rng = random.Random(1)
    q = _q_from_precip(0.0, 0.0, 400.0, rng)
    assert q < 0.01


def test_q_increases_with_precip():
    """Más lluvia → más caudal."""
    rng = random.Random(2)
    q_low  = _q_from_precip(5.0,  100.0, 400.0, rng)
    rng2 = random.Random(2)
    q_high = _q_from_precip(30.0, 100.0, 400.0, rng2)
    assert q_high > q_low


def test_sed_zero_when_no_q():
    """Sin caudal → sin sedimento."""
    rng = random.Random(3)
    sed = _sed_from_q(0.0, 0.0, 400.0, rng)
    assert sed == 0.0


def test_sed_positive_with_q():
    """Con caudal > 0.01 → sedimento positivo."""
    rng = random.Random(4)
    sed = _sed_from_q(5.0, 20.0, 400.0, rng)
    assert sed > 0.0


# ── generate_synthetic_outputs ────────────────────────────────────────────────

@pytest.fixture(scope="module")
def output_dir(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("swat_out")
    start = date(2021, 1, 1)
    end   = date(2023, 12, 31)
    generate_synthetic_outputs(start, end, tmp, seed=42)
    return tmp


def test_three_files_created(output_dir: Path):
    """Se crean los 3 archivos de output."""
    assert (output_dir / "basin_sd_day.txt").exists()
    assert (output_dir / "channel_sd_day.txt").exists()
    assert (output_dir / "basin_wb_day.txt").exists()


def test_line_count(output_dir: Path):
    """3 años × 365/366 días × 5 subcuencas ≈ 5475 líneas de datos por archivo."""
    p = output_dir / "basin_sd_day.txt"
    lines = p.read_text().splitlines()
    data_lines = [l for l in lines[2:] if l.strip()]  # saltar 2 headers
    # 3 años completos (2021+2022+2023) = 365+365+365 = 1095 días × 5 subcuencas
    assert 5000 < len(data_lines) < 6000, f"Líneas de datos: {len(data_lines)}"


def test_format_has_required_fields(output_dir: Path):
    """Cada línea tiene al menos 10 tokens (jday mon day yr unit gis_id name ...)."""
    p = output_dir / "basin_sd_day.txt"
    lines = p.read_text().splitlines()
    for line in lines[2:20]:
        if not line.strip():
            continue
        tokens = line.split()
        assert len(tokens) >= 10, f"Línea con pocos tokens: {line}"


def test_all_subbasins_present(output_dir: Path):
    """Todos los gis_id (1–5) aparecen en el output."""
    p = output_dir / "basin_sd_day.txt"
    lines = p.read_text().splitlines()
    gis_ids = set()
    for line in lines[2:]:
        tokens = line.split()
        if len(tokens) >= 6:
            try:
                gis_ids.add(int(float(tokens[5])))
            except (ValueError, IndexError):
                pass
    assert gis_ids == {1, 2, 3, 4, 5}, f"GIS IDs encontrados: {gis_ids}"


def test_sediment_range(output_dir: Path):
    """
    Sedimento yield anual acumulado por subcuenca en rango plausible.
    El modelo sintético produce 1–10 t/ha/año para el outlet (Bocatoma, gis_id=5).
    Daneshvar et al. (2021) calibra 1.2–8.5 t/ha/año para El Frayle con SWAT+ real.
    """
    from src.parser import parse_swat_output
    recs = parse_swat_output(output_dir / "basin_sd_day.txt")
    outlet_2022 = [r for r in recs if r.gis_id == 5 and r.fecha.year == 2022]
    assert outlet_2022, "Sin datos para subcuenca outlet en 2022"
    annual_sed_tha = sum(r.sed_simulado for r in outlet_2022)
    assert 0.5 < annual_sed_tha < 50.0, f"Sedimento anual acumulado: {annual_sed_tha:.3f} t/ha"


def test_q_seasonal_pattern(output_dir: Path):
    """Caudal medio en época húmeda > época seca."""
    from src.parser import parse_swat_output
    recs = parse_swat_output(output_dir / "channel_sd_day.txt")
    outlet = [r for r in recs if r.gis_id == 5]

    q_wet = [r.q_simulado for r in outlet if r.fecha.month in [1, 2, 3]]
    q_dry = [r.q_simulado for r in outlet if r.fecha.month in [6, 7, 8]]

    if q_wet and q_dry:
        mean_wet = sum(q_wet) / len(q_wet)
        mean_dry = sum(q_dry) / len(q_dry)
        assert mean_wet > mean_dry, f"Q húmedo={mean_wet:.3f} debería > Q seco={mean_dry:.3f}"


def test_wb_precip_nonnegative(output_dir: Path):
    """Precipitación nunca negativa."""
    from src.parser import parse_swat_output
    recs = parse_swat_output(output_dir / "basin_wb_day.txt")
    neg = [r for r in recs if r.precip_mm < 0]
    assert len(neg) == 0, f"Registros con precip negativa: {len(neg)}"
