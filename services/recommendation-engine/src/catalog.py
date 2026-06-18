"""Motor de Recomendación · CRUD del catálogo de soluciones (RF-21, sección 8.2).

El catálogo vive en PostgreSQL (solutions_catalog), nunca en código.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .database import get_pool

router = APIRouter(prefix="/catalog", tags=["catálogo"])


# ── Pydantic schemas ─────────────────────────────────────────────────────────

class SolutionCreate(BaseModel):
    code: str = Field(..., max_length=20)
    name: str
    category: str = Field(..., pattern="^(preventiva|retencion|conduccion|operativa|regulatoria)$")
    subcategory: str | None = None
    description: str | None = None
    applicable_zone_classes: list[int] = Field(default=[1, 2, 3, 4])
    applicable_causes: list[str] = Field(default=[])
    effectiveness_score: float = Field(..., ge=0, le=1)
    feasibility_score: float = Field(..., ge=0, le=1)
    cost_level: str = Field(..., pattern="^(bajo|medio|alto)$")
    cost_usd_km2: float | None = None
    implementation_months: int = Field(default=6, ge=1)
    permanence_years: int = Field(default=5, ge=1)
    cobenefits: list[str] = Field(default=[])
    source_ref: str | None = None


class SolutionOut(BaseModel):
    solution_id: str
    code: str
    name: str
    category: str
    subcategory: str | None
    description: str | None
    applicable_zone_classes: list[int]
    applicable_causes: list[str]
    effectiveness_score: float
    feasibility_score: float
    cost_level: str
    cost_usd_km2: float | None
    implementation_months: int
    permanence_years: int
    cobenefits: list[str]
    requires_flushing_gate: bool
    validation_sello: str
    source_ref: str | None
    is_active: bool
    created_at: str


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/solutions", response_model=list[SolutionOut], summary="Listar catálogo")
async def list_solutions(
    category: str | None = Query(None, description="Filtrar por categoría"),
    zone_class: int | None = Query(None, ge=1, le=4, description="Filtrar por clase de zona"),
    active_only: bool = Query(True, description="Solo soluciones activas"),
) -> list[SolutionOut]:
    """
    Lista el catálogo completo de soluciones (RF-21).
    El catálogo vive en la DB, no en código.
    """
    pool = await get_pool()
    conditions = []
    params: list[Any] = []

    if active_only:
        params.append(True)
        conditions.append(f"is_active = ${len(params)}")
    if category:
        params.append(category)
        conditions.append(f"category = ${len(params)}")

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                solution_id::text, code, name, category, subcategory,
                description, applicable_zone_classes, applicable_causes,
                effectiveness_score::float, feasibility_score::float,
                cost_level, cost_usd_km2::float, implementation_months,
                permanence_years, cobenefits, requires_flushing_gate,
                validation_sello, source_ref, is_active,
                created_at::text
            FROM solutions_catalog
            {where}
            ORDER BY category, effectiveness_score DESC
            """,
            *params,
        )

    solutions = []
    for r in rows:
        d = dict(r)
        # Filtrar por zone_class si se especificó
        if zone_class and zone_class not in (d["applicable_zone_classes"] or []):
            continue
        solutions.append(
            SolutionOut(
                solution_id=d["solution_id"],
                code=d["code"],
                name=d["name"],
                category=d["category"],
                subcategory=d["subcategory"],
                description=d["description"],
                applicable_zone_classes=list(d["applicable_zone_classes"] or []),
                applicable_causes=list(d["applicable_causes"] or []),
                effectiveness_score=float(d["effectiveness_score"] or 0),
                feasibility_score=float(d["feasibility_score"] or 0),
                cost_level=d["cost_level"],
                cost_usd_km2=float(d["cost_usd_km2"]) if d["cost_usd_km2"] else None,
                implementation_months=d["implementation_months"],
                permanence_years=d["permanence_years"],
                cobenefits=list(d["cobenefits"] or []),
                requires_flushing_gate=bool(d["requires_flushing_gate"]),
                validation_sello=d["validation_sello"],
                source_ref=d["source_ref"],
                is_active=bool(d["is_active"]),
                created_at=d["created_at"],
            )
        )
    return solutions


@router.post("/solutions", response_model=SolutionOut, status_code=201,
             summary="Agregar solución al catálogo")
async def create_solution(sol: SolutionCreate) -> SolutionOut:
    """
    Agrega una nueva solución al catálogo (RF-21).
    La compuerta de flushing NO puede ser ingresada (RN-14 enforceado por DB).
    """
    # Validación extra RN-14
    if "compuerta" in sol.name.lower() or "flushing" in sol.name.lower():
        raise HTTPException(
            status_code=422,
            detail="RN-14: La compuerta de flushing no puede agregarse al catálogo.",
        )

    pool = await get_pool()
    async with pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO solutions_catalog (
                    code, name, category, subcategory, description,
                    applicable_zone_classes, applicable_causes,
                    effectiveness_score, feasibility_score,
                    cost_level, cost_usd_km2, implementation_months,
                    permanence_years, cobenefits, source_ref
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15)
                RETURNING
                    solution_id::text, code, name, category, subcategory,
                    description, applicable_zone_classes, applicable_causes,
                    effectiveness_score::float, feasibility_score::float,
                    cost_level, cost_usd_km2::float, implementation_months,
                    permanence_years, cobenefits, requires_flushing_gate,
                    validation_sello, source_ref, is_active, created_at::text
                """,
                sol.code, sol.name, sol.category, sol.subcategory, sol.description,
                sol.applicable_zone_classes, sol.applicable_causes,
                sol.effectiveness_score, sol.feasibility_score,
                sol.cost_level, sol.cost_usd_km2, sol.implementation_months,
                sol.permanence_years, sol.cobenefits, sol.source_ref,
            )
        except Exception as exc:
            if "unique" in str(exc).lower():
                raise HTTPException(
                    status_code=409, detail=f"Código '{sol.code}' ya existe en el catálogo."
                ) from exc
            raise HTTPException(status_code=500, detail=f"Error al guardar en DB: {exc}") from exc

    d = dict(row)
    return SolutionOut(
        solution_id=d["solution_id"], code=d["code"], name=d["name"],
        category=d["category"], subcategory=d["subcategory"],
        description=d["description"],
        applicable_zone_classes=list(d["applicable_zone_classes"] or []),
        applicable_causes=list(d["applicable_causes"] or []),
        effectiveness_score=float(d["effectiveness_score"] or 0),
        feasibility_score=float(d["feasibility_score"] or 0),
        cost_level=d["cost_level"],
        cost_usd_km2=float(d["cost_usd_km2"]) if d["cost_usd_km2"] else None,
        implementation_months=d["implementation_months"],
        permanence_years=d["permanence_years"],
        cobenefits=list(d["cobenefits"] or []),
        requires_flushing_gate=bool(d["requires_flushing_gate"]),
        validation_sello=d["validation_sello"],
        source_ref=d["source_ref"],
        is_active=bool(d["is_active"]),
        created_at=d["created_at"],
    )


async def get_all_solutions_for_engine() -> list[dict]:
    """Carga todas las soluciones activas para el motor de scoring (uso interno)."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT
                solution_id::text, code, name, category, subcategory,
                description, applicable_zone_classes, applicable_causes,
                effectiveness_score::float, feasibility_score::float,
                cost_level, cost_usd_km2::float, implementation_months,
                permanence_years, cobenefits, requires_flushing_gate,
                validation_sello, source_ref, is_active
            FROM solutions_catalog
            WHERE is_active = TRUE
            ORDER BY category, code
            """
        )
    return [dict(r) for r in rows]


async def catalog_hash() -> str:
    """Hash MD5 del catálogo activo para trazabilidad en Fichas de Decisión."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT code, effectiveness_score::float, feasibility_score::float, cost_level "
            "FROM solutions_catalog WHERE is_active = TRUE ORDER BY code"
        )
    content = json.dumps([dict(r) for r in rows], sort_keys=True)
    return hashlib.md5(content.encode()).hexdigest()[:12]
