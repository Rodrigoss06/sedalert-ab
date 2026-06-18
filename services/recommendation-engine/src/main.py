"""SedAlert-AB · recommendation-engine · FastAPI (sección 8, RF-20, RF-21, §6 escenarios).

Endpoints:
  POST /decision-sheets/generate                → Ficha 3 capas (§8.5, RF-20)
  GET  /decision-sheets/{sheet_id}              → Ficha completa desde DB
  GET  /decision-sheets/                        → Lista con filtros
  POST /recommendations/zone/{subbasin_id}      → Recomendaciones directas (compat. Sprint 6)
  GET  /recommendations/sheets                  → Fichas previas (compat. Sprint 6)
  GET  /catalog/solutions                       → Catálogo (RF-21)
  POST /catalog/solutions                       → Agregar solución (admin)
  POST /interventions/register                  → RF-22
  POST /interventions/{id}/measure-effectiveness → RF-23 + update catalog
  GET  /interventions/{id}
  GET  /interventions/
  POST /scenarios/a/trigger                     → Escenario A (NDVI)
  POST /scenarios/b/trigger                     → Escenario B (SWAT)
  POST /scenarios/c/trigger                     → Escenario C (Modelo A)
  POST /scenarios/d/trigger                     → Escenario D (intervención completa)
  GET  /scenarios/history                       → Historial de eventos
  GET  /health                                  → Health check
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .catalog import router as catalog_router
from .database import close_pool, get_pool
from .decision_sheets import router as decision_sheets_router
from .interventions import router as interventions_router
from .recommendations import router as recommendations_router
from .scenarios import router as scenarios_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await get_pool()
    yield
    await close_pool()


app = FastAPI(
    title="SedAlert-AB · Recommendation Engine",
    description=(
        "Motor de Recomendación Contextual — sección 8 Documento Técnico v4. "
        "RF-20: Fichas de Decisión (3 capas). RF-21: Catálogo administrable. "
        "RF-22/RF-23: Registro y medición de intervenciones. "
        "§6: Escenarios A/B/C/D. "
        "RN-06: requiere Modelo B. RN-14: sin compuerta de flushing. RN-19: sello obligatorio."
    ),
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers Sprint 7
app.include_router(decision_sheets_router)
app.include_router(interventions_router)
app.include_router(scenarios_router)

# Routers Sprint 6 (compatibilidad)
app.include_router(recommendations_router)
app.include_router(catalog_router)


@app.get("/health", tags=["sistema"])
async def health() -> dict:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            catalog_count = await conn.fetchval(
                "SELECT COUNT(*) FROM solutions_catalog WHERE is_active = TRUE"
            )
            sheets_count = await conn.fetchval(
                "SELECT COUNT(*) FROM decision_sheets"
            )
            interventions_count = await conn.fetchval(
                "SELECT COUNT(*) FROM executed_interventions"
            )
        return {
            "status": "ok",
            "version": "2.0.0",
            "catalog_solutions_active": catalog_count,
            "decision_sheets_total": sheets_count,
            "interventions_total": interventions_count,
        }
    except Exception as exc:
        return {"status": "degraded", "error": str(exc)}
