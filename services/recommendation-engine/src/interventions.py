"""Motor de Recomendación · Registro y medición de intervenciones (RF-22, RF-23, §D).

Flujo Escenario D:
  1. POST /interventions/register
       → crea executed_interventions con baseline_sed_tha automático (SWAT)
  2. (campo) intervención ejecutada
  3. POST /interventions/{id}/measure-effectiveness
       → graba post_sed_tha + calculates sed_reduction_pct
       → actualiza solutions_catalog (updated_from_field=TRUE)

Restricciones:
  RN-06: el intervention_id requiere un sheet_id (ficha de Modelo B).
  RF-22: registro con baseline automático.
  RF-23: actualización de catálogo con efectividad observada.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .database import get_pool

log = logging.getLogger(__name__)
router = APIRouter(prefix="/interventions", tags=["intervenciones"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class InterventionRegister(BaseModel):
    """RF-22: registro de intervención a ejecutar."""
    solution_code: str = Field(..., description="Código de la solución del catálogo")
    subbasin_id: int = Field(..., ge=1)
    sheet_id: str | None = Field(
        None, description="ID de la Ficha de Decisión que originó la intervención (RN-06)"
    )
    planned_start: date
    planned_end: date | None = None
    area_ha: float | None = Field(None, ge=0)
    responsible_entity: str | None = None
    notes: str | None = None


class InterventionOut(BaseModel):
    intervention_id: str
    solution_id: str
    solution_code: str
    solution_name: str
    subbasin_id: int
    sheet_id: str | None
    status: str
    planned_start: str
    planned_end: str | None
    area_ha: float | None
    baseline_sed_tha: float | None
    post_sed_tha: float | None
    sed_reduction_pct: float | None
    effectiveness_measured_at: str | None
    responsible_entity: str | None
    notes: str | None
    created_at: str


class MeasureEffectivenessRequest(BaseModel):
    """RF-23: medición de efectividad de campo."""
    post_sed_tha: float = Field(
        ..., ge=0,
        description="Sedimentación media anual medida POST-intervención (t/ha/año)"
    )
    actual_start: date | None = None
    actual_end: date | None = None
    cost_actual_usd: float | None = None
    notes: str | None = None


class MeasureEffectivenessOut(BaseModel):
    intervention_id: str
    baseline_sed_tha: float | None
    post_sed_tha: float
    sed_reduction_pct: float
    catalog_updated: bool
    catalog_new_effectiveness: float | None
    message: str


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _get_baseline(pool, subbasin_id: int) -> float | None:
    """
    Captura baseline automático: sedimento anual promedio del run SWAT más reciente
    para el subbasin dado (RF-22: baseline automático, no manual).
    """
    async with pool.acquire() as conn:
        val = await conn.fetchval(
            """
            SELECT AVG(sed_simulado) * 365
            FROM swat_outputs so
            JOIN swat_runs sr ON sr.run_id = so.run_id
            WHERE so.subbasin_id = $1
              AND sr.run_id = (
                  SELECT run_id FROM swat_runs ORDER BY started_at DESC LIMIT 1
              )
            """,
            subbasin_id,
        )
    return float(val) if val is not None else None


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post(
    "/register",
    response_model=InterventionOut,
    status_code=201,
    summary="Registrar intervención (RF-22)",
)
async def register_intervention(req: InterventionRegister) -> InterventionOut:
    """
    Registra una intervención a ejecutar en campo (RF-22).

    El baseline de sedimentación se captura AUTOMÁTICAMENTE desde los outputs
    SWAT+ del run más reciente (RF-22: no es entrada manual).

    Si se provee sheet_id, vincula la intervención con la Ficha de Decisión
    que la originó (trazabilidad RN-06).
    """
    pool = await get_pool()

    # Verificar que la solución existe en el catálogo
    async with pool.acquire() as conn:
        sol_row = await conn.fetchrow(
            "SELECT solution_id::text, name FROM solutions_catalog WHERE code = $1 AND is_active = TRUE",
            req.solution_code,
        )
    if not sol_row:
        raise HTTPException(
            status_code=404,
            detail=f"Solución '{req.solution_code}' no encontrada o inactiva en el catálogo.",
        )

    solution_id = sol_row["solution_id"]
    solution_name = sol_row["name"]

    # Baseline automático desde SWAT (RF-22)
    baseline = await _get_baseline(pool, req.subbasin_id)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO executed_interventions (
                solution_id, subbasin_id, sheet_id,
                planned_start, planned_end, area_ha,
                responsible_entity, notes,
                baseline_sed_tha, status
            ) VALUES (
                $1::uuid, $2, $3::uuid,
                $4, $5, $6,
                $7, $8,
                $9, 'planned'
            )
            RETURNING
                intervention_id::text, solution_id::text,
                subbasin_id, sheet_id::text,
                status, planned_start::text, planned_end::text,
                area_ha::float, baseline_sed_tha::float,
                post_sed_tha::float, sed_reduction_pct::float,
                effectiveness_measured_at::text,
                responsible_entity, notes, created_at::text
            """,
            solution_id, req.subbasin_id,
            req.sheet_id if req.sheet_id else None,
            req.planned_start, req.planned_end, req.area_ha,
            req.responsible_entity, req.notes,
            baseline,
        )

    d = dict(row)
    return InterventionOut(
        intervention_id=d["intervention_id"],
        solution_id=d["solution_id"],
        solution_code=req.solution_code,
        solution_name=solution_name,
        subbasin_id=d["subbasin_id"],
        sheet_id=d.get("sheet_id"),
        status=d["status"],
        planned_start=d["planned_start"],
        planned_end=d.get("planned_end"),
        area_ha=d.get("area_ha"),
        baseline_sed_tha=d.get("baseline_sed_tha"),
        post_sed_tha=None,
        sed_reduction_pct=None,
        effectiveness_measured_at=None,
        responsible_entity=d.get("responsible_entity"),
        notes=d.get("notes"),
        created_at=d["created_at"],
    )


@router.post(
    "/{intervention_id}/measure-effectiveness",
    response_model=MeasureEffectivenessOut,
    summary="Medir efectividad de campo y actualizar catálogo (RF-23)",
)
async def measure_effectiveness(
    intervention_id: str,
    req: MeasureEffectivenessRequest,
) -> MeasureEffectivenessOut:
    """
    Registra la medición de efectividad post-intervención (RF-23) y actualiza
    el catálogo solutions_catalog con la efectividad observada en campo (§D).

    Flujo:
      1. Obtiene baseline pre-intervención (capturado al registrar).
      2. Calcula sed_reduction_pct = (baseline - post) / baseline × 100.
      3. Actualiza executed_interventions con la medición.
      4. Actualiza solutions_catalog:
           - field_effectiveness_pct = promedio ponderado de observaciones
           - effectiveness_score = field_effectiveness_pct / 100
           - updated_from_field = TRUE
           - field_observations += 1
    """
    pool = await get_pool()

    # Obtener la intervención
    async with pool.acquire() as conn:
        int_row = await conn.fetchrow(
            """
            SELECT
                intervention_id::text, solution_id::text,
                baseline_sed_tha::float, status
            FROM executed_interventions
            WHERE intervention_id = $1::uuid
            """,
            intervention_id,
        )

    if not int_row:
        raise HTTPException(
            status_code=404,
            detail=f"Intervención '{intervention_id}' no encontrada.",
        )

    baseline = int_row["baseline_sed_tha"]
    solution_id = int_row["solution_id"]

    if baseline is None or baseline <= 0:
        raise HTTPException(
            status_code=422,
            detail=(
                "Sin baseline de sedimentación pre-intervención. "
                "El baseline se captura automáticamente desde SWAT al registrar la intervención. "
                "Verificar que hay outputs SWAT disponibles para esta subcuenca."
            ),
        )

    # Calcular reducción
    post = req.post_sed_tha
    reduction_pct = max(0.0, (baseline - post) / baseline * 100.0)

    # Actualizar intervención
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE executed_interventions
            SET post_sed_tha = $1,
                sed_reduction_pct = $2,
                effectiveness_measured_at = $3,
                actual_start = COALESCE($4, actual_start),
                actual_end = COALESCE($5, actual_end),
                cost_actual_usd = COALESCE($6, cost_actual_usd),
                notes = COALESCE($7, notes),
                status = 'completed'
            WHERE intervention_id = $8::uuid
            """,
            post, reduction_pct, now,
            req.actual_start, req.actual_end, req.cost_actual_usd, req.notes,
            intervention_id,
        )

    # Actualizar catálogo (RF-23, §D): promedio ponderado con observaciones anteriores
    catalog_updated = False
    new_effectiveness: float | None = None

    try:
        async with pool.acquire() as conn:
            sol_row = await conn.fetchrow(
                """
                SELECT
                    field_effectiveness_pct::float,
                    field_observations,
                    effectiveness_score::float
                FROM solutions_catalog
                WHERE solution_id = $1::uuid
                """,
                solution_id,
            )

        if sol_row:
            prev_pct = sol_row["field_effectiveness_pct"] or 0.0
            n_obs = sol_row["field_observations"] or 0
            # Promedio incremental: (n_prev × prev + new) / (n_prev + 1)
            new_pct = (prev_pct * n_obs + reduction_pct) / (n_obs + 1)
            new_eff_score = min(1.0, round(new_pct / 100.0, 4))

            async with pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE solutions_catalog
                    SET field_effectiveness_pct = $1,
                        field_observations = field_observations + 1,
                        effectiveness_score = $2,
                        updated_from_field = TRUE,
                        updated_at = NOW()
                    WHERE solution_id = $3::uuid
                    """,
                    new_pct, new_eff_score, solution_id,
                )

            catalog_updated = True
            new_effectiveness = new_eff_score
            log.info(
                "Catálogo actualizado: solution_id=%s new_eff=%.4f (n=%d)",
                solution_id, new_eff_score, n_obs + 1
            )
    except Exception as exc:
        log.warning("No se pudo actualizar catálogo: %s", exc)

    return MeasureEffectivenessOut(
        intervention_id=intervention_id,
        baseline_sed_tha=baseline,
        post_sed_tha=post,
        sed_reduction_pct=round(reduction_pct, 2),
        catalog_updated=catalog_updated,
        catalog_new_effectiveness=new_effectiveness,
        message=(
            f"Reducción de sedimentos: {reduction_pct:.1f}% "
            f"(baseline={baseline:.2f} → post={post:.2f} t/ha/año). "
            + (f"Catálogo actualizado: effectiveness_score={new_effectiveness:.4f}."
               if catalog_updated else "Catálogo no actualizado.")
        ),
    )


@router.get(
    "/{intervention_id}",
    response_model=InterventionOut,
    summary="Obtener intervención",
)
async def get_intervention(intervention_id: str) -> InterventionOut:
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                i.intervention_id::text,
                i.solution_id::text,
                sc.code AS solution_code,
                sc.name AS solution_name,
                i.subbasin_id,
                i.sheet_id::text,
                i.status,
                i.planned_start::text,
                i.planned_end::text,
                i.area_ha::float,
                i.baseline_sed_tha::float,
                i.post_sed_tha::float,
                i.sed_reduction_pct::float,
                i.effectiveness_measured_at::text,
                i.responsible_entity,
                i.notes,
                i.created_at::text
            FROM executed_interventions i
            JOIN solutions_catalog sc ON sc.solution_id = i.solution_id
            WHERE i.intervention_id = $1::uuid
            """,
            intervention_id,
        )

    if not row:
        raise HTTPException(status_code=404, detail=f"Intervención '{intervention_id}' no encontrada.")

    d = dict(row)
    return InterventionOut(**d)


@router.get("/", response_model=list[dict], summary="Listar intervenciones")
async def list_interventions(
    subbasin_id: int | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(20, le=100),
) -> list[dict]:
    pool = await get_pool()
    conditions: list[str] = []
    params: list[Any] = []

    if subbasin_id:
        params.append(subbasin_id)
        conditions.append(f"i.subbasin_id = ${len(params)}")
    if status:
        params.append(status)
        conditions.append(f"i.status = ${len(params)}")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                i.intervention_id::text, sc.code, sc.name,
                i.subbasin_id, i.status,
                i.baseline_sed_tha::float, i.post_sed_tha::float,
                i.sed_reduction_pct::float,
                i.planned_start::text, i.created_at::text
            FROM executed_interventions i
            JOIN solutions_catalog sc ON sc.solution_id = i.solution_id
            {where}
            ORDER BY i.created_at DESC
            LIMIT ${len(params)}
            """,
            *params,
        )
    return [dict(r) for r in rows]
