"""Motor de Recomendación · Generación explícita de Fichas de Decisión (§8.5, RF-20).

Endpoints:
  POST /decision-sheets/generate         → crea ficha de 3 capas
  GET  /decision-sheets/{sheet_id}       → ficha completa desde DB
  GET  /decision-sheets/                 → lista con filtros
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .catalog import catalog_hash, get_all_solutions_for_engine
from .database import get_pool
from .scoring import VALID_ZONE_CLASSES, _RN19_SELLO, explain_top, rank_and_annotate

log = logging.getLogger(__name__)
router = APIRouter(prefix="/decision-sheets", tags=["fichas-de-decisión"])

ML_ENGINE_URL = os.getenv("ML_ENGINE_URL", "http://ml-engine:8000")

_ZONE_LABELS = {1: "Leve", 2: "Moderada", 3: "Severa", 4: "Crítica"}


# ── Schemas ──────────────────────────────────────────────────────────────────

class ModelBFeatures(BaseModel):
    slope_mean_pct: float = 28.0
    ls_factor_mean: float = 7.2
    k_factor_mean: float = 0.028
    ndvi_mean: float = 0.20
    ndvi_p10: float = 0.09
    precip_intensity_max: float = 35.0
    precip_annual_mm: float = 650.0
    r_factor_annual: float = 3200.0
    runoff_ratio: float = 0.32
    q_mean_m3s: float = 6.0
    sed_annual_tha: float = 60.0
    area_km2: float = 420.0
    enso_oni: float = 0.2
    season_wet: float = 1.0


class GenerateSheetRequest(BaseModel):
    subbasin_id: int = Field(..., ge=1, description="ID de subcuenca SWAT")
    trigger_scenario: str | None = Field(
        None, pattern="^[ABCD]$",
        description="Escenario que originó esta ficha: A=NDVI, B=SWAT, C=ModeloA, D=campo"
    )
    trigger_data: dict | None = Field(None, description="Payload del disparador")
    # Opción 1: pasar directamente el output de Modelo B (ya clasificado)
    zone_class: int | None = Field(None, ge=1, le=4)
    dominant_cause: str | None = None
    ise_value: float | None = Field(None, ge=0, le=1)
    model_b_version: str | None = None
    # Opción 2: pasar features crudas → llamar a Modelo B internamente (RN-06)
    model_b_features: ModelBFeatures | None = None
    top_n: int = Field(8, ge=1, le=20)


class SheetLayer1(BaseModel):
    zone_class: int
    zone_label: str
    dominant_cause: str
    ise_value: float | None
    model_b_version: str | None


class SheetLayer2Item(BaseModel):
    rank: int
    code: str
    name: str
    category: str
    effectiveness_score: float
    feasibility_score: float
    cost_level: str
    cost_usd_km2: float | None
    implementation_months: int
    permanence_years: int
    cobenefits: list[str]
    composite_score: float
    validation_sello: str


class SheetLayer3(BaseModel):
    top_code: str | None
    rationale: str
    synergies: list[str]


class DecisionSheetFull(BaseModel):
    sheet_id: str
    subbasin_id: int
    subbasin_name: str | None
    trigger_scenario: str | None
    trigger_data: dict | None
    # Capa 1
    layer1: SheetLayer1
    # Capa 2
    layer2: list[SheetLayer2Item]
    n_alternatives: int
    # Capa 3
    layer3: SheetLayer3
    # Trazabilidad
    catalog_hash: str
    created_at: str
    validation_sello: str = _RN19_SELLO


# ── Helpers ───────────────────────────────────────────────────────────────────

async def _call_model_b(features: ModelBFeatures) -> dict:
    """Llama a Modelo B en ml-engine (RN-06). Lanza HTTPException si falla."""
    import httpx  # lazy import — no disponible en tests locales
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            f"{ML_ENGINE_URL}/classify/zone",
            json=features.model_dump(),
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=503,
            detail=f"RN-06: Modelo B no disponible ({resp.status_code}). "
                   "Verificar: docker compose logs ml-engine",
        )
    return resp.json()


def _synergy_notes(ranked: list[dict]) -> list[str]:
    """
    Capa 3 §8.5: identifica combinaciones sinérgicas entre las top-3 alternativas.
    Las sinergias son reglas deterministas basadas en categorías complementarias.
    """
    if len(ranked) < 2:
        return []
    cats = [r["category"] for r in ranked[:3]]
    notes: list[str] = []
    if "preventiva" in cats and "retencion" in cats:
        notes.append(
            "Sinergia preventiva+retención: combinar cobertura vegetal con "
            "obras físicas multiplica la retención estimada de sedimentos."
        )
    if "retencion" in cats and "conduccion" in cats:
        notes.append(
            "Sinergia retención+conducción: las obras de retención interceptan "
            "carga gruesa mientras las de conducción gestionan finos."
        )
    if "regulatoria" in cats:
        notes.append(
            "Incluir medidas regulatorias (pagos MERESE, ordenanzas) como "
            "marco habilitante mejora la sostenibilidad de las obras físicas."
        )
    if not notes:
        notes.append(
            "Combinar las alternativas de mayor score con cronogramas escalonados "
            "reduce el riesgo de ejecución simultánea."
        )
    return notes


async def _persist_sheet(
    pool,
    subbasin_id: int,
    subbasin_name: str | None,
    zone_class: int,
    dominant_cause: str,
    ise_value: float | None,
    model_b_version: str | None,
    catalog_h: str,
    ranked: list[dict],
    top_code: str | None,
    rationale: str,
    trigger_scenario: str | None,
    trigger_data: dict | None,
) -> str:
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO decision_sheets (
                subbasin_id, subbasin_name, zone_class, zone_label,
                dominant_cause, ise_value, model_b_version, catalog_hash,
                recommendations, top_recommendation_code,
                top_recommendation_rationale, validation_sello,
                trigger_scenario, trigger_data
            ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11,$12,$13,$14::jsonb)
            RETURNING sheet_id::text
            """,
            subbasin_id,
            subbasin_name or f"subbasin_{subbasin_id}",
            zone_class,
            _ZONE_LABELS[zone_class],
            dominant_cause,
            ise_value,
            model_b_version or "unknown",
            catalog_h,
            json.dumps(ranked[:5]),
            top_code,
            rationale,
            _RN19_SELLO,
            trigger_scenario,
            json.dumps(trigger_data) if trigger_data else None,
        )
        return row["sheet_id"]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post(
    "/generate",
    response_model=DecisionSheetFull,
    status_code=201,
    summary="Generar Ficha de Decisión completa (3 capas)",
)
async def generate_sheet(req: GenerateSheetRequest) -> DecisionSheetFull:
    """
    Genera una Ficha de Decisión de 3 capas (§8.5, RF-20).

    Flujo:
      1. Obtiene clasificación del Modelo B (RN-06): de features o de parámetros directos.
      2. Carga catálogo desde DB (RF-21).
      3. Aplica algoritmo de scoring §8.4.
      4. Construye Capa 1 (diagnóstico), Capa 2 (menú), Capa 3 (recomendación contextual).
      5. Persiste en decision_sheets y devuelve la ficha completa.
    """
    # ── RN-06: obtener Modelo B ───────────────────────────────────────────────
    zone_class = req.zone_class
    dominant_cause = req.dominant_cause
    ise_value = req.ise_value
    model_b_version = req.model_b_version

    if zone_class is None or dominant_cause is None:
        if req.model_b_features is None:
            raise HTTPException(
                status_code=422,
                detail="RN-06: proporcionar zone_class+dominant_cause (Modelo B) "
                       "o model_b_features para clasificar automáticamente.",
            )
        mb_result = await _call_model_b(req.model_b_features)
        zone_class = mb_result["zone_class"]
        dominant_cause = mb_result["dominant_cause"]
        ise_value = mb_result.get("ise_value")
        model_b_version = mb_result.get("model_version")

    if zone_class not in VALID_ZONE_CLASSES:
        raise HTTPException(status_code=422, detail=f"zone_class inválido: {zone_class}")

    # ── Catálogo desde DB (RF-21) ─────────────────────────────────────────────
    solutions = await get_all_solutions_for_engine()
    if not solutions:
        raise HTTPException(
            status_code=404,
            detail="Catálogo vacío. Ejecutar: ./scripts/seed-catalog.sh",
        )

    # ── Scoring §8.4 ─────────────────────────────────────────────────────────
    ranked = rank_and_annotate(solutions, zone_class=zone_class,
                               dominant_cause=dominant_cause, top_n=req.top_n)
    top_code = ranked[0]["code"] if ranked else None
    rationale = explain_top(ranked)
    synergies = _synergy_notes(ranked)
    c_hash = await catalog_hash()

    # ── Nombre subcuenca ──────────────────────────────────────────────────────
    subbasin_name: str | None = None
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            subbasin_name = await conn.fetchval(
                "SELECT name FROM swat_subbasins WHERE subbasin_id = $1",
                req.subbasin_id,
            )
    except Exception:
        pass

    # ── Persistir ─────────────────────────────────────────────────────────────
    try:
        sheet_id = await _persist_sheet(
            pool, req.subbasin_id, subbasin_name, zone_class,
            dominant_cause, ise_value, model_b_version, c_hash,
            ranked, top_code, rationale,
            req.trigger_scenario, req.trigger_data,
        )
    except Exception as exc:
        log.warning("No se pudo persistir ficha: %s", exc)
        sheet_id = "not-persisted"

    return DecisionSheetFull(
        sheet_id=sheet_id,
        subbasin_id=req.subbasin_id,
        subbasin_name=subbasin_name,
        trigger_scenario=req.trigger_scenario,
        trigger_data=req.trigger_data,
        layer1=SheetLayer1(
            zone_class=zone_class,
            zone_label=_ZONE_LABELS[zone_class],
            dominant_cause=dominant_cause,
            ise_value=ise_value,
            model_b_version=model_b_version,
        ),
        layer2=[
            SheetLayer2Item(
                rank=r["rank"], code=r["code"], name=r["name"],
                category=r["category"],
                effectiveness_score=r["effectiveness_score"],
                feasibility_score=r["feasibility_score"],
                cost_level=r["cost_level"],
                cost_usd_km2=r.get("cost_usd_km2"),
                implementation_months=r["implementation_months"],
                permanence_years=r["permanence_years"],
                cobenefits=r.get("cobenefits") or [],
                composite_score=r["composite_score"],
                validation_sello=r["validation_sello"],
            )
            for r in ranked
        ],
        n_alternatives=len(ranked),
        layer3=SheetLayer3(top_code=top_code, rationale=rationale, synergies=synergies),
        catalog_hash=c_hash,
        created_at=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/{sheet_id}",
    response_model=DecisionSheetFull,
    summary="Obtener Ficha de Decisión completa",
)
async def get_sheet(sheet_id: str) -> DecisionSheetFull:
    """Devuelve una Ficha de Decisión completa por su ID (RF-20)."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                sheet_id::text, subbasin_id, subbasin_name,
                zone_class, zone_label, dominant_cause,
                ise_value::float, model_b_version, catalog_hash,
                recommendations, top_recommendation_code,
                top_recommendation_rationale, validation_sello,
                trigger_scenario, trigger_data,
                created_at::text
            FROM decision_sheets
            WHERE sheet_id = $1::uuid
            """,
            sheet_id,
        )

    if not row:
        raise HTTPException(status_code=404, detail=f"Ficha '{sheet_id}' no encontrada.")

    d = dict(row)
    recs = json.loads(d["recommendations"]) if isinstance(d["recommendations"], str) else (d["recommendations"] or [])

    return DecisionSheetFull(
        sheet_id=d["sheet_id"],
        subbasin_id=d["subbasin_id"],
        subbasin_name=d["subbasin_name"],
        trigger_scenario=d["trigger_scenario"],
        trigger_data=dict(d["trigger_data"]) if d["trigger_data"] else None,
        layer1=SheetLayer1(
            zone_class=d["zone_class"],
            zone_label=d["zone_label"],
            dominant_cause=d["dominant_cause"],
            ise_value=d.get("ise_value"),
            model_b_version=d.get("model_b_version"),
        ),
        layer2=[
            SheetLayer2Item(
                rank=r.get("rank", i + 1),
                code=r.get("code", "—"),
                name=r.get("name", "—"),
                category=r.get("category", "preventiva"),
                effectiveness_score=r.get("effectiveness_score", 0),
                feasibility_score=r.get("feasibility_score", 0),
                cost_level=r.get("cost_level", "medio"),
                cost_usd_km2=r.get("cost_usd_km2"),
                implementation_months=r.get("implementation_months", 6),
                permanence_years=r.get("permanence_years", 5),
                cobenefits=r.get("cobenefits") or [],
                composite_score=r.get("composite_score", 0),
                validation_sello=r.get("validation_sello", _RN19_SELLO),
            )
            for i, r in enumerate(recs)
        ],
        n_alternatives=len(recs),
        layer3=SheetLayer3(
            top_code=d.get("top_recommendation_code"),
            rationale=d.get("top_recommendation_rationale") or "",
            synergies=[],
        ),
        catalog_hash=d.get("catalog_hash") or "",
        created_at=d.get("created_at") or "",
    )


@router.get("/", response_model=list[dict], summary="Listar fichas de decisión")
async def list_sheets(
    subbasin_id: int | None = Query(None),
    scenario: str | None = Query(None, pattern="^[ABCD]$"),
    limit: int = Query(20, le=100),
) -> list[dict]:
    """Lista Fichas de Decisión con filtros opcionales (RF-20)."""
    pool = await get_pool()
    conditions: list[str] = []
    params: list[Any] = []

    if subbasin_id is not None:
        params.append(subbasin_id)
        conditions.append(f"subbasin_id = ${len(params)}")
    if scenario is not None:
        params.append(scenario)
        conditions.append(f"trigger_scenario = ${len(params)}")

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT
                sheet_id::text, subbasin_id, subbasin_name,
                zone_class, zone_label, dominant_cause,
                ise_value::float, trigger_scenario,
                top_recommendation_code, created_at::text
            FROM decision_sheets
            {where}
            ORDER BY created_at DESC
            LIMIT ${len(params)}
            """,
            *params,
        )
    return [dict(r) for r in rows]
