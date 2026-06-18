"""Motor de Recomendación · Endpoint principal y Fichas de Decisión (sección 8, RF-20).

POST /recommendations/zone/{subbasin_id}  → Ficha de Decisión completa
GET  /recommendations/sheets              → Fichas previas
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .catalog import catalog_hash, get_all_solutions_for_engine
from .database import get_pool
from .scoring import VALID_ZONE_CLASSES, _RN19_SELLO, explain_top, rank_and_annotate

log = logging.getLogger(__name__)
router = APIRouter(prefix="/recommendations", tags=["recomendaciones"])

# Etiquetas de zona (RN-08)
_ZONE_LABELS = {1: "Leve", 2: "Moderada", 3: "Severa", 4: "Crítica"}


# ── Schemas ──────────────────────────────────────────────────────────────────

class RecommendationRequest(BaseModel):
    """
    Input del motor de recomendación.
    Requiere el output previo del Modelo B (RN-06).
    """
    zone_class: int = Field(
        ..., ge=1, le=4,
        description="Clase de zona de riesgo (1–4) — REQUERIDO del Modelo B (RN-06)",
    )
    dominant_cause: str = Field(
        ...,
        description="Causa dominante de erosión — del Modelo B (RN-06)",
    )
    ise_value: float | None = Field(
        None, ge=0, le=1,
        description="ISE (0–1) calculado por el Modelo B",
    )
    model_b_version: str | None = Field(None, description="Versión del Modelo B usado")
    top_n: int = Field(10, ge=1, le=20, description="Máximo de alternativas a devolver")


class RecommendationItem(BaseModel):
    rank: int
    solution_id: str
    code: str
    name: str
    category: str
    subcategory: str | None
    description: str | None
    effectiveness_score: float
    feasibility_score: float
    cost_level: str
    cost_usd_km2: float | None
    implementation_months: int
    permanence_years: int
    cobenefits: list[str]
    composite_score: float
    source_ref: str | None
    validation_sello: str = _RN19_SELLO  # RN-19: siempre presente


class DecisionSheetResponse(BaseModel):
    """Ficha de Decisión — 3 capas (sección 8)."""
    sheet_id: str | None
    subbasin_id: int
    # Capa 1: Diagnóstico
    zone_class: int
    zone_label: str
    dominant_cause: str
    ise_value: float | None
    # Capa 2: Alternativas priorizadas
    recommendations: list[RecommendationItem]
    n_alternatives: int
    # Capa 3: Recomendación contextual
    top_recommendation_code: str | None
    top_recommendation_rationale: str
    # Trazabilidad
    model_b_version: str | None
    catalog_hash: str
    created_at: str
    # RN-19
    validation_sello: str = _RN19_SELLO


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post(
    "/zone/{subbasin_id}",
    response_model=DecisionSheetResponse,
    summary="Generar recomendaciones para una zona (Ficha de Decisión)",
)
async def get_recommendations(
    subbasin_id: int,
    request: RecommendationRequest,
) -> DecisionSheetResponse:
    """
    Genera la Ficha de Decisión para una subcuenca.

    Requiere el output del Modelo B (RN-06):
      - zone_class: clase de zona de riesgo (1–4)
      - dominant_cause: causa dominante de erosión

    El catálogo se lee de la DB (RF-21), nunca del código.
    Cada alternativa lleva el sello RN-19.
    La compuerta de flushing jamás aparece (RN-14).
    """
    # RN-06: validar que viene de Modelo B (zone_class válido)
    if request.zone_class not in VALID_ZONE_CLASSES:
        raise HTTPException(
            status_code=422,
            detail="RN-06: zone_class inválido. Debe provenir del Modelo B (1=Leve, 4=Crítica).",
        )

    # Cargar catálogo desde DB (RF-21)
    try:
        solutions = await get_all_solutions_for_engine()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"No se pudo acceder al catálogo de soluciones: {exc}",
        ) from exc

    if not solutions:
        raise HTTPException(
            status_code=404,
            detail=(
                "Catálogo vacío. Ejecutar: docker compose exec postgres "
                "psql -U sedalert -d sedalert_db -f /scripts/seed-catalog.sh"
            ),
        )

    # Algoritmo de scoring (sección 8.4)
    ranked = rank_and_annotate(
        solutions,
        zone_class=request.zone_class,
        dominant_cause=request.dominant_cause,
        top_n=request.top_n,
    )

    top_code = ranked[0]["code"] if ranked else None
    rationale = explain_top(ranked)
    c_hash = await catalog_hash()

    # Persistir Ficha de Decisión en DB (RF-20)
    sheet_id: str | None = None
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            # Verificar si existe subbasin_id válido
            sub_name = await conn.fetchval(
                "SELECT name FROM swat_subbasins WHERE subbasin_id = $1", subbasin_id
            )
            row = await conn.fetchrow(
                """
                INSERT INTO decision_sheets (
                    subbasin_id, subbasin_name, zone_class, zone_label,
                    dominant_cause, ise_value, model_b_version, catalog_hash,
                    recommendations, top_recommendation_code,
                    top_recommendation_rationale, validation_sello
                ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11,$12)
                RETURNING sheet_id::text, created_at::text
                """,
                subbasin_id,
                sub_name or f"subbasin_{subbasin_id}",
                request.zone_class,
                _ZONE_LABELS[request.zone_class],
                request.dominant_cause,
                request.ise_value,
                request.model_b_version or "unknown",
                c_hash,
                json.dumps(ranked[:5]),  # top-5 en la ficha
                top_code,
                rationale,
                _RN19_SELLO,
            )
            sheet_id = row["sheet_id"]
    except Exception as exc:
        log.warning("No se pudo persistir la Ficha de Decisión: %s", exc)

    now = datetime.now(timezone.utc).isoformat()
    return DecisionSheetResponse(
        sheet_id=sheet_id,
        subbasin_id=subbasin_id,
        zone_class=request.zone_class,
        zone_label=_ZONE_LABELS[request.zone_class],
        dominant_cause=request.dominant_cause,
        ise_value=request.ise_value,
        recommendations=[RecommendationItem(**item) for item in ranked],
        n_alternatives=len(ranked),
        top_recommendation_code=top_code,
        top_recommendation_rationale=rationale,
        model_b_version=request.model_b_version,
        catalog_hash=c_hash,
        created_at=now,
    )


@router.get("/sheets", summary="Fichas de Decisión previas")
async def list_sheets(
    subbasin_id: int | None = Query(None),
    limit: int = Query(20, le=100),
) -> list[dict]:
    """Lista las Fichas de Decisión generadas (RF-20, trazabilidad)."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        table_exists = await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM information_schema.tables WHERE table_name='decision_sheets')"
        )
        if not table_exists:
            return []

        params: list[Any] = [limit]
        where = ""
        if subbasin_id is not None:
            params.insert(0, subbasin_id)
            where = "WHERE subbasin_id = $1"
            params[-1] = limit  # shift

        rows = await conn.fetch(
            f"""
            SELECT
                sheet_id::text, subbasin_id, subbasin_name,
                zone_class, zone_label, dominant_cause,
                ise_value::float, top_recommendation_code,
                created_at::text
            FROM decision_sheets
            {where}
            ORDER BY created_at DESC
            LIMIT ${len(params)}
            """,
            *params,
        )
    return [dict(r) for r in rows]
