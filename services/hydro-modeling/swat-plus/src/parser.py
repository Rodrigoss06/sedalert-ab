"""Parser de outputs de SWAT+ (rev >= 60.5).

Archivos soportados:
  basin_sd_day.txt    → sedimento y agua a nivel de cuenca total
  channel_sd_day.txt  → sedimento por reach/subcuenca (caudal + sed_in/out)
  basin_wb_day.txt    → balance hídrico diario de la cuenca

Formato SWAT+ (rev 60.5+):
  - Línea 1: título (ignorada)
  - Línea 2: nombres de columnas
  - Línea 3+: datos con separación por espacios

RN-14: el parser no crea ni require escenarios con la compuerta de flushing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Generator

import pandas as pd


# ── Tipos de output soportados ────────────────────────────────────────────────

@dataclass
class SwatRecord:
    """Registro diario SWAT+ (una fila de un archivo de output)."""
    fecha: date
    gis_id: int
    name: str
    # Hidrología
    precip_mm:   float = 0.0
    et_mm:       float = 0.0
    sw_mm:       float = 0.0
    surq_mm:     float = 0.0
    latq_mm:     float = 0.0
    gwq_mm:      float = 0.0
    q_simulado:  float = 0.0   # m³/s (flo_out en channel_sd o sum de parciales en basin)
    # Sedimentos
    sed_simulado:  float = 0.0  # t/ha (sedyld en basin_sd, o sed_out/area en channel_sd)
    sed_in_t:      float = 0.0
    sed_out_t:     float = 0.0
    sed_conc_mg_l: float = 0.0
    # Calidad
    no3_out: float = 0.0
    nh4_out: float = 0.0

    extra: dict = field(default_factory=dict)


# ── Columnas esperadas por tipo de archivo ────────────────────────────────────

_BASIN_SD_COLS = {
    "surq_cha":  "surq_mm",
    "surq_res":  None,
    "sedyld":    "sed_simulado",
    "sedorgn":   None,
    "surqno3":   "no3_out",
}

_CHANNEL_SD_COLS = {
    "flo_in":    None,
    "flo_out":   "q_simulado",
    "sed_in":    "sed_in_t",
    "sed_out":   "sed_out_t",
    "concsed":   "sed_conc_mg_l",
}

_BASIN_WB_COLS = {
    "precip":   "precip_mm",
    "et":       "et_mm",
    "sw":       "sw_mm",
    "surq":     "surq_mm",
    "latq":     "latq_mm",
    "gwq":      "gwq_mm",
}


def _parse_date(jday: int, mon: int, day: int, yr: int) -> date:
    return date(yr, mon, day)


def _detect_file_type(path: Path) -> str:
    """Detecta el tipo de output SWAT+ desde el nombre del archivo."""
    stem = path.stem.lower()
    if "basin_sd" in stem or "bsn_sd" in stem:
        return "basin_sd"
    if "channel_sd" in stem or "cha_sd" in stem:
        return "channel_sd"
    if "basin_wb" in stem or "bsn_wb" in stem:
        return "basin_wb"
    return "unknown"


def _read_header(path: Path) -> tuple[list[str], int]:
    """
    Lee el header SWAT+ y devuelve (columnas, línea_inicio_datos).

    SWAT+ escribe 2 líneas de header:
      línea 1 → título (ej. "basin sd day")
      línea 2 → nombres de columnas (jday mon day yr unit gis_id name ...)
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    # Buscar la línea de columnas (contiene "jday" o "mon")
    header_line = 1  # default: segunda línea
    for i, line in enumerate(lines[:5]):
        if re.search(r"\bjday\b|\bmon\b", line, re.IGNORECASE):
            header_line = i
            break

    cols = lines[header_line].split()
    cols_lower = [c.lower() for c in cols]
    return cols_lower, header_line + 1


def parse_swat_output(path: Path | str) -> list[SwatRecord]:
    """
    Parsea un archivo de output diario de SWAT+ y devuelve lista de SwatRecord.

    Soporta: basin_sd_day.txt, channel_sd_day.txt, basin_wb_day.txt.
    Las columnas no reconocidas se guardan en `extra`.

    Raises:
        FileNotFoundError: si el archivo no existe.
        ValueError: si el archivo no tiene formato SWAT+ reconocible.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Archivo no encontrado: {path}")

    file_type = _detect_file_type(path)
    cols, data_start = _read_header(path)

    required = {"jday", "mon", "day", "yr"}
    if not required.issubset(set(cols)):
        raise ValueError(
            f"El archivo {path.name} no contiene las columnas {required}. "
            f"Columnas encontradas: {cols[:10]}"
        )

    records: list[SwatRecord] = []

    with open(path, encoding="utf-8", errors="replace") as f:
        for _ in range(data_start):
            f.readline()

        for line_no, raw in enumerate(f, start=data_start + 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            tokens = line.split()
            if len(tokens) < len(cols):
                continue

            row: dict[str, object] = {}
            for i, col in enumerate(cols):
                if i >= len(tokens):
                    break
                try:
                    row[col] = float(tokens[i])
                except ValueError:
                    row[col] = tokens[i]

            try:
                fecha = _parse_date(
                    int(row["jday"]), int(row["mon"]), int(row["day"]), int(row["yr"])
                )
            except (KeyError, ValueError, TypeError):
                continue

            gis_id = int(float(row.get("gis_id", row.get("unit", 1))))
            name = str(row.get("name", f"sub_{gis_id}"))

            rec = SwatRecord(fecha=fecha, gis_id=gis_id, name=name)

            # Mapear columnas según tipo de archivo
            mapping = {}
            if file_type == "basin_sd":
                mapping = _BASIN_SD_COLS
            elif file_type == "channel_sd":
                mapping = _CHANNEL_SD_COLS
            elif file_type == "basin_wb":
                mapping = _BASIN_WB_COLS

            for col, attr in mapping.items():
                if col in row and attr is not None:
                    setattr(rec, attr, float(row[col]))

            # Guardar columnas extra
            skip = {"jday", "mon", "day", "yr", "unit", "gis_id", "name"}
            rec.extra = {
                k: v for k, v in row.items()
                if k not in skip and k not in mapping
            }

            records.append(rec)

    return records


def merge_outputs(
    basin_sd: list[SwatRecord],
    channel_sd: list[SwatRecord] | None = None,
    basin_wb: list[SwatRecord] | None = None,
) -> list[SwatRecord]:
    """
    Fusiona los 3 archivos de output en registros completos.

    Prioridad de campos:
      - q_simulado, sed_in_t, sed_out_t, sed_conc_mg_l → channel_sd
      - sed_simulado, surq_mm, no3_out → basin_sd
      - precip_mm, et_mm, sw_mm, latq_mm, gwq_mm → basin_wb
    """
    # Índice por (fecha, gis_id)
    idx: dict[tuple[date, int], SwatRecord] = {
        (r.fecha, r.gis_id): r for r in basin_sd
    }

    if channel_sd:
        for rec in channel_sd:
            key = (rec.fecha, rec.gis_id)
            if key in idx:
                base = idx[key]
                base.q_simulado   = rec.q_simulado
                base.sed_in_t     = rec.sed_in_t
                base.sed_out_t    = rec.sed_out_t
                base.sed_conc_mg_l = rec.sed_conc_mg_l
            else:
                idx[key] = rec

    if basin_wb:
        for rec in basin_wb:
            key = (rec.fecha, rec.gis_id)
            if key in idx:
                base = idx[key]
                base.precip_mm = rec.precip_mm
                base.et_mm     = rec.et_mm
                base.sw_mm     = rec.sw_mm
                base.latq_mm   = rec.latq_mm
                base.gwq_mm    = rec.gwq_mm

    return list(idx.values())


def records_to_dataframe(records: list[SwatRecord]) -> pd.DataFrame:
    """Convierte lista de SwatRecord a DataFrame para inspección/exportación."""
    return pd.DataFrame([
        {
            "fecha":         r.fecha,
            "gis_id":        r.gis_id,
            "name":          r.name,
            "precip_mm":     r.precip_mm,
            "et_mm":         r.et_mm,
            "sw_mm":         r.sw_mm,
            "surq_mm":       r.surq_mm,
            "latq_mm":       r.latq_mm,
            "gwq_mm":        r.gwq_mm,
            "q_simulado":    r.q_simulado,
            "sed_simulado":  r.sed_simulado,
            "sed_in_t":      r.sed_in_t,
            "sed_out_t":     r.sed_out_t,
            "sed_conc_mg_l": r.sed_conc_mg_l,
            "no3_out":       r.no3_out,
            "nh4_out":       r.nh4_out,
        }
        for r in records
    ])
