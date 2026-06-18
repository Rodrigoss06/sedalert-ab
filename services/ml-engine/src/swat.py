"""SedAlert-AB · ml-engine · Endpoints SWAT+ (RF-06, RF-07).

GET /swat/runs      → lista de runs SWAT+ en la DB
GET /swat/outputs   → outputs del run más reciente (vista swat_latest_run)
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Query

from .database import get_pool

router = APIRouter(prefix="/swat", tags=["swat"])


@router.get("/runs", summary="Lista de runs SWAT+ disponibles")
async def list_runs() -> list[dict]:
    """Devuelve todos los runs SWAT+ registrados en swat_runs."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        # swat_runs puede no existir si la DB aún no tiene Sprint-4 migration
        table_exists = await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM information_schema.tables "
            "WHERE table_name = 'swat_runs')"
        )
        if not table_exists:
            return []
        rows = await conn.fetch(
            """
            SELECT
                run_id::text, run_name, is_synthetic,
                period_start::text, period_end::text,
                scenario, swat_version,
                started_at::text, completed_at::text,
                notes
            FROM swat_runs
            ORDER BY started_at DESC
            LIMIT 50
            """
        )
    return [dict(r) for r in rows]


@router.get("/outputs", summary="Outputs SWAT+ del run más reciente")
async def get_outputs(
    subbasin_id: Optional[int] = Query(None, description="Filtrar por subcuenca"),
    limit: int = Query(5000, le=20000, description="Máximo de registros"),
) -> list[dict]:
    """
    Devuelve outputs de swat_latest_run (view del run más reciente).
    RF-06: producción de sedimentos (sed_simulado) por subcuenca y fecha.
    RF-07: caudal simulado (q_simulado) para comparar con observado.
    """
    pool = await get_pool()

    async with pool.acquire() as conn:
        view_exists = await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM information_schema.views "
            "WHERE table_name = 'swat_latest_run')"
        )
        if not view_exists:
            return []

        if subbasin_id is not None:
            rows = await conn.fetch(
                """
                SELECT
                    fecha::text, run_id::text, subbasin_id, subbasin_name,
                    area_km2, run_name, is_synthetic,
                    period_start::text, period_end::text,
                    COALESCE(q_simulado, 0)    AS q_simulado,
                    COALESCE(sed_simulado, 0)  AS sed_simulado,
                    COALESCE(precip_mm, 0)     AS precip_mm,
                    COALESCE(et_mm, 0)         AS et_mm,
                    COALESCE(sw_mm, 0)         AS sw_mm,
                    COALESCE(sed_conc_mg_l, 0) AS sed_conc_mg_l
                FROM swat_latest_run
                WHERE subbasin_id = $1
                ORDER BY fecha, subbasin_id
                LIMIT $2
                """,
                subbasin_id, limit,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT
                    fecha::text, run_id::text, subbasin_id, subbasin_name,
                    area_km2, run_name, is_synthetic,
                    period_start::text, period_end::text,
                    COALESCE(q_simulado, 0)    AS q_simulado,
                    COALESCE(sed_simulado, 0)  AS sed_simulado,
                    COALESCE(precip_mm, 0)     AS precip_mm,
                    COALESCE(et_mm, 0)         AS et_mm,
                    COALESCE(sw_mm, 0)         AS sw_mm,
                    COALESCE(sed_conc_mg_l, 0) AS sed_conc_mg_l
                FROM swat_latest_run
                ORDER BY fecha, subbasin_id
                LIMIT $1
                """,
                limit,
            )
    return [dict(r) for r in rows]
