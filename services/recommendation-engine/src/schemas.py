"""Schemas Pydantic compartidos — sin dependencia de FastAPI.
Permite importar en tests locales sin necesitar el servidor instalado.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .scoring import _RN19_SELLO

# ── Constantes de escenarios (§6) ────────────────────────────────────────────

NDVI_DROP_CRITICAL = 0.15    # Escenario A: caída ≥ 15% de NDVI
VELOCITY_CRITICAL_MS = 1.5   # Escenario B: m/s
THRESHOLD_DAILY_THA = 10.0 / 365.0  # Escenario C: RN-08

# ── Schemas de Ficha de Decisión ─────────────────────────────────────────────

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
    subbasin_id: int
    trigger_scenario: str | None = Field(None, pattern="^[ABCD]$")
    trigger_data: dict | None = None
    zone_class: int | None = Field(None, ge=1, le=4)
    dominant_cause: str | None = None
    ise_value: float | None = Field(None, ge=0, le=1)
    model_b_version: str | None = None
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
    layer1: SheetLayer1
    layer2: list[SheetLayer2Item]
    n_alternatives: int
    layer3: SheetLayer3
    catalog_hash: str
    created_at: str
    validation_sello: str = _RN19_SELLO


# ── Schemas de Escenarios ─────────────────────────────────────────────────────

class ScenarioARequest(BaseModel):
    subbasin_id: int = Field(..., ge=1)
    ndvi_before: float = Field(..., ge=0, le=1)
    ndvi_after: float = Field(..., ge=0, le=1)
    slope_mean_pct: float = 28.0
    precip_intensity_max: float = 35.0
    r_factor_annual: float = 3200.0
    triggered_by: str = "automatic"


class ScenarioBRequest(BaseModel):
    subbasin_id: int = Field(..., ge=1)
    channel_velocity_ms: float = Field(..., ge=0)
    discharge_m3s: float = 5.0
    slope_mean_pct: float = 30.0
    sed_annual_tha: float = 45.0
    triggered_by: str = "automatic"


class ScenarioCRequest(BaseModel):
    subbasin_id: int = Field(..., ge=1)
    forecast_7d_tha: float = Field(..., ge=0)
    forecast_p90_7d_tha: float | None = None
    ndvi_mean: float = 0.18
    slope_mean_pct: float = 28.0
    triggered_by: str = "automatic"


class ScenarioDRequest(BaseModel):
    subbasin_id: int = Field(..., ge=1)
    solution_code: str
    zone_class: int = Field(..., ge=1, le=4)
    dominant_cause: str
    ise_value: float | None = None
    simulate_post_sed_tha: float | None = Field(None, ge=0)


class ScenarioResponse(BaseModel):
    scenario: str
    status: str
    alert_level: str
    subbasin_id: int
    sheet_id: str | None
    event_id: str | None
    trigger_summary: str
    layer1: dict
    top_recommendation: dict | None
    validation_sello: str = _RN19_SELLO


# ── Lógica pura (sin FastAPI, testeable localmente) ───────────────────────────

def synergy_notes(ranked: list[dict]) -> list[str]:
    """
    Capa 3 §8.5: combinaciones sinérgicas entre las top-3 alternativas.
    Reglas deterministas basadas en categorías complementarias.
    """
    if not ranked:
        return []
    if len(ranked) < 2:
        return [
            "Combinar esta alternativa con medidas complementarias de otra categoría "
            "mejora la efectividad y la sostenibilidad de la intervención."
        ]
    cats = [r.get("category", "") for r in ranked[:3]]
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
