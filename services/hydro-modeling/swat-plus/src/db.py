"""Importador de outputs SWAT+ a PostgreSQL/TimescaleDB.

Crea el swat_run, resuelve subbasin_id por gis_id, e inserta en batch
en swat_outputs usando COPY (eficiente para series temporales largas).

RF-06: producción de sedimentos por subcuenca almacenada en DB.
RN-14: ningún run importado puede usar compuerta de flushing como input.
"""

from __future__ import annotations

import json
import os
from datetime import date
from typing import Sequence

import psycopg2
import psycopg2.extras

from .parser import SwatRecord


def _get_conn(dsn: str | None = None):
    dsn = dsn or os.environ.get(
        "DATABASE_URL",
        "postgresql://sedalert:sedalert@localhost:5432/sedalert_db",
    )
    return psycopg2.connect(dsn)


def create_run(
    run_name: str,
    period_start: date,
    period_end: date,
    *,
    project_path: str | None = None,
    swat_version: str = "60.5.7",
    scenario: str = "Default",
    is_synthetic: bool = False,
    notes: str | None = None,
    config_json: dict | None = None,
    dsn: str | None = None,
) -> str:
    """Inserta un nuevo swat_run y devuelve su run_id (UUID)."""
    conn = _get_conn(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO swat_runs
                    (run_name, period_start, period_end, project_path,
                     swat_version, scenario, is_synthetic, notes, config_json)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING run_id
                """,
                (
                    run_name, period_start, period_end, project_path,
                    swat_version, scenario, is_synthetic,
                    notes, json.dumps(config_json) if config_json else None,
                ),
            )
            run_id = str(cur.fetchone()[0])
        conn.commit()
        return run_id
    finally:
        conn.close()


def mark_run_complete(run_id: str, dsn: str | None = None) -> None:
    conn = _get_conn(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE swat_runs SET completed_at = NOW() WHERE run_id = %s",
                (run_id,),
            )
        conn.commit()
    finally:
        conn.close()


def get_subbasin_map(project: str = "chili-upper", dsn: str | None = None) -> dict[int, int]:
    """Devuelve {gis_id: subbasin_id} para el proyecto dado."""
    conn = _get_conn(dsn)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT gis_id, subbasin_id FROM swat_subbasins WHERE project = %s",
                (project,),
            )
            return {row[0]: row[1] for row in cur.fetchall()}
    finally:
        conn.close()


def import_records(
    records: Sequence[SwatRecord],
    run_id: str,
    project: str = "chili-upper",
    dsn: str | None = None,
) -> int:
    """
    Inserta registros SWAT+ en swat_outputs usando INSERT batch.

    Devuelve el número de filas insertadas.
    Los registros con gis_id no encontrado en swat_subbasins se omiten.
    """
    if not records:
        return 0

    sub_map = get_subbasin_map(project=project, dsn=dsn)
    conn = _get_conn(dsn)

    try:
        rows = []
        for r in records:
            sub_id = sub_map.get(r.gis_id)
            if sub_id is None:
                continue
            rows.append((
                r.fecha, run_id, sub_id,
                r.precip_mm, r.et_mm, r.sw_mm,
                r.surq_mm, r.latq_mm, r.gwq_mm,
                r.q_simulado, r.sed_simulado,
                r.sed_in_t, r.sed_out_t, r.sed_conc_mg_l,
                r.no3_out, r.nh4_out,
            ))

        if not rows:
            return 0

        with conn.cursor() as cur:
            psycopg2.extras.execute_values(
                cur,
                """
                INSERT INTO swat_outputs (
                    fecha, run_id, subbasin_id,
                    precip_mm, et_mm, sw_mm,
                    surq_mm, latq_mm, gwq_mm,
                    q_simulado, sed_simulado,
                    sed_in_t, sed_out_t, sed_conc_mg_l,
                    no3_out, nh4_out
                ) VALUES %s
                ON CONFLICT (fecha, run_id, subbasin_id) DO UPDATE SET
                    q_simulado   = EXCLUDED.q_simulado,
                    sed_simulado = EXCLUDED.sed_simulado,
                    precip_mm    = EXCLUDED.precip_mm
                """,
                rows,
                page_size=500,
            )
        conn.commit()
        return len(rows)
    finally:
        conn.close()


def query_outputs(
    subbasin_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
    run_id: str | None = None,
    dsn: str | None = None,
) -> list[dict]:
    """Consulta outputs de la vista swat_latest_run con filtros opcionales."""
    conn = _get_conn(dsn)
    filters = []
    params = []

    if subbasin_id is not None:
        filters.append("subbasin_id = %s")
        params.append(subbasin_id)
    if start is not None:
        filters.append("fecha >= %s")
        params.append(start)
    if end is not None:
        filters.append("fecha <= %s")
        params.append(end)
    if run_id is not None:
        filters.append("run_id = %s")
        params.append(run_id)

    where = ("WHERE " + " AND ".join(filters)) if filters else ""

    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                f"SELECT * FROM swat_latest_run {where} ORDER BY fecha, subbasin_id",
                params,
            )
            return [dict(r) for r in cur.fetchall()]
    finally:
        conn.close()
