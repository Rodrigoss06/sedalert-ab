"""Tests del parser de outputs SWAT+."""

import textwrap
from datetime import date
from pathlib import Path

import pytest

from src.parser import (
    _detect_file_type,
    _parse_date,
    merge_outputs,
    parse_swat_output,
    records_to_dataframe,
    SwatRecord,
)


# ── Fixtures: archivos SWAT+ mínimos ──────────────────────────────────────────

BASIN_SD_CONTENT = textwrap.dedent("""\
    basin                  sd          daily output:    rev  60.5.7  01/01/2021
            jday  mon  day    yr     unit   gis_id   name         surq_cha   surq_res    afr_cha    afr_res      peakr       sedyld   sedminpa   sedminps    sedorgn    sedorgp    surqno3   surqsolp    surqchla
               1    1    1  2021         1        1   Sumbay_Alta      1.2300    0.0000    0.0000    0.0000    0.0000   0.005420   0.0000   0.0000   0.0000   0.0000   0.001200   0.0000   0.0000
               1    1    1  2021         2        2   Sumbay_Media     0.8100    0.0000    0.0000    0.0000    0.0000   0.003810   0.0000   0.0000   0.0000   0.0000   0.000950   0.0000   0.0000
               2    1    2  2021         1        1   Sumbay_Alta      0.0000    0.0000    0.0000    0.0000    0.0000   0.000000   0.0000   0.0000   0.0000   0.0000   0.000000   0.0000   0.0000
""")

CHANNEL_SD_CONTENT = textwrap.dedent("""\
    channel                sd          daily output:    rev  60.5.7  01/01/2021
            jday  mon  day    yr     unit   gis_id   name              flo_in    flo_out     sed_in    sed_out    concsed     sandin    sandout      silin    silout      clyin    clyout
               1    1    1  2021         1        1   Sumbay_Alta       5.3200     5.1000   12.5000    11.2000    120.000    0.0000    0.0000    0.0000    0.0000    0.0000    0.0000
               1    1    1  2021         2        2   Sumbay_Media      3.2100     3.0500    8.2000     7.5000     95.000    0.0000    0.0000    0.0000    0.0000    0.0000    0.0000
""")

BASIN_WB_CONTENT = textwrap.dedent("""\
    basin                  wb          daily output:    rev  60.5.7  01/01/2021
            jday  mon  day    yr     unit   gis_id   name              precip         et         sw       surq       latq        gwq       perco      tile_q       recharge
               1    1    1  2021         1        1   Sumbay_Alta      12.5000     3.1200    145.800     1.2300     0.4500     0.1200    0.0000    0.0000    0.0000
               1    1    1  2021         2        2   Sumbay_Media      9.8000     2.8500    132.400     0.8100     0.3200     0.0900    0.0000    0.0000    0.0000
""")


@pytest.fixture
def basin_sd_file(tmp_path):
    p = tmp_path / "basin_sd_day.txt"
    p.write_text(BASIN_SD_CONTENT)
    return p


@pytest.fixture
def channel_sd_file(tmp_path):
    p = tmp_path / "channel_sd_day.txt"
    p.write_text(CHANNEL_SD_CONTENT)
    return p


@pytest.fixture
def basin_wb_file(tmp_path):
    p = tmp_path / "basin_wb_day.txt"
    p.write_text(BASIN_WB_CONTENT)
    return p


# ── _detect_file_type ─────────────────────────────────────────────────────────

def test_detect_basin_sd(tmp_path):
    p = tmp_path / "basin_sd_day.txt"
    p.write_text("")
    assert _detect_file_type(p) == "basin_sd"


def test_detect_channel_sd(tmp_path):
    p = tmp_path / "channel_sd_day.txt"
    p.write_text("")
    assert _detect_file_type(p) == "channel_sd"


def test_detect_basin_wb(tmp_path):
    p = tmp_path / "basin_wb_day.txt"
    p.write_text("")
    assert _detect_file_type(p) == "basin_wb"


def test_detect_unknown(tmp_path):
    p = tmp_path / "random_file.txt"
    p.write_text("")
    assert _detect_file_type(p) == "unknown"


# ── _parse_date ───────────────────────────────────────────────────────────────

def test_parse_date_valid():
    assert _parse_date(1, 1, 1, 2021) == date(2021, 1, 1)
    assert _parse_date(365, 12, 31, 2021) == date(2021, 12, 31)


# ── parse_swat_output — basin_sd ──────────────────────────────────────────────

def test_parse_basin_sd_record_count(basin_sd_file):
    """3 líneas de datos → 3 registros."""
    recs = parse_swat_output(basin_sd_file)
    assert len(recs) == 3


def test_parse_basin_sd_date(basin_sd_file):
    """Fecha parseada correctamente."""
    recs = parse_swat_output(basin_sd_file)
    assert recs[0].fecha == date(2021, 1, 1)
    assert recs[2].fecha == date(2021, 1, 2)


def test_parse_basin_sd_gis_id(basin_sd_file):
    """gis_id extraído correctamente."""
    recs = parse_swat_output(basin_sd_file)
    assert recs[0].gis_id == 1
    assert recs[1].gis_id == 2


def test_parse_basin_sd_sedyld(basin_sd_file):
    """sedyld → sed_simulado correctamente."""
    recs = parse_swat_output(basin_sd_file)
    assert recs[0].sed_simulado == pytest.approx(0.005420, rel=1e-4)
    assert recs[1].sed_simulado == pytest.approx(0.003810, rel=1e-4)


def test_parse_basin_sd_zero_row(basin_sd_file):
    """Día sin lluvia → sed_simulado = 0."""
    recs = parse_swat_output(basin_sd_file)
    assert recs[2].sed_simulado == pytest.approx(0.0)


def test_parse_basin_sd_no3(basin_sd_file):
    """no3_out extraído de surqno3."""
    recs = parse_swat_output(basin_sd_file)
    assert recs[0].no3_out == pytest.approx(0.001200, rel=1e-4)


# ── parse_swat_output — channel_sd ───────────────────────────────────────────

def test_parse_channel_sd_records(channel_sd_file):
    recs = parse_swat_output(channel_sd_file)
    assert len(recs) == 2


def test_parse_channel_sd_q(channel_sd_file):
    """flo_out → q_simulado."""
    recs = parse_swat_output(channel_sd_file)
    assert recs[0].q_simulado == pytest.approx(5.10, rel=1e-4)


def test_parse_channel_sd_sed(channel_sd_file):
    """sed_out → sed_out_t, concsed → sed_conc_mg_l."""
    recs = parse_swat_output(channel_sd_file)
    assert recs[0].sed_out_t     == pytest.approx(11.20, rel=1e-4)
    assert recs[0].sed_conc_mg_l == pytest.approx(120.0, rel=1e-4)


# ── parse_swat_output — basin_wb ─────────────────────────────────────────────

def test_parse_basin_wb_records(basin_wb_file):
    recs = parse_swat_output(basin_wb_file)
    assert len(recs) == 2


def test_parse_basin_wb_precip(basin_wb_file):
    recs = parse_swat_output(basin_wb_file)
    assert recs[0].precip_mm == pytest.approx(12.50, rel=1e-4)
    assert recs[0].et_mm     == pytest.approx(3.12,  rel=1e-4)
    assert recs[0].sw_mm     == pytest.approx(145.8, rel=1e-4)


# ── FileNotFoundError y formato inválido ──────────────────────────────────────

def test_file_not_found(tmp_path):
    with pytest.raises(FileNotFoundError):
        parse_swat_output(tmp_path / "nonexistent.txt")


def test_invalid_format(tmp_path):
    """Archivo sin columna 'jday' → ValueError."""
    p = tmp_path / "bad.txt"
    p.write_text("this is not a swat file\ncol1 col2 col3\n1 2 3\n")
    with pytest.raises(ValueError, match="jday"):
        parse_swat_output(p)


# ── merge_outputs ─────────────────────────────────────────────────────────────

def test_merge_adds_q_from_channel(basin_sd_file, channel_sd_file):
    """merge_outputs combina q_simulado de channel_sd en el registro base."""
    basin_recs   = parse_swat_output(basin_sd_file)
    channel_recs = parse_swat_output(channel_sd_file)

    merged = merge_outputs(basin_recs, channel_recs)

    # El primer registro (fecha=2021-01-01, gis_id=1) debe tener q_simulado del channel
    rec = next(r for r in merged if r.fecha == date(2021, 1, 1) and r.gis_id == 1)
    assert rec.q_simulado == pytest.approx(5.10, rel=1e-4)


def test_merge_adds_precip_from_wb(basin_sd_file, basin_wb_file):
    """merge_outputs combina precip_mm de basin_wb."""
    basin_recs = parse_swat_output(basin_sd_file)
    wb_recs    = parse_swat_output(basin_wb_file)

    merged = merge_outputs(basin_recs, basin_wb=wb_recs)

    rec = next(r for r in merged if r.fecha == date(2021, 1, 1) and r.gis_id == 1)
    assert rec.precip_mm == pytest.approx(12.50, rel=1e-4)
    assert rec.sed_simulado == pytest.approx(0.005420, rel=1e-4)


def test_merge_preserves_record_count(basin_sd_file, channel_sd_file, basin_wb_file):
    """merge no duplica registros."""
    b = parse_swat_output(basin_sd_file)
    c = parse_swat_output(channel_sd_file)
    w = parse_swat_output(basin_wb_file)
    merged = merge_outputs(b, c, w)
    # basin_sd tiene 3 entradas (2 subcuencas día 1 + 1 subcuenca día 2)
    assert len(merged) == 3


# ── records_to_dataframe ──────────────────────────────────────────────────────

def test_dataframe_columns(basin_sd_file):
    recs = parse_swat_output(basin_sd_file)
    df = records_to_dataframe(recs)
    for col in ["fecha", "gis_id", "q_simulado", "sed_simulado", "precip_mm"]:
        assert col in df.columns


def test_dataframe_row_count(basin_sd_file):
    recs = parse_swat_output(basin_sd_file)
    df = records_to_dataframe(recs)
    assert len(df) == 3
