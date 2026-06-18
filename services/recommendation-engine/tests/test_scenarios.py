"""Tests de escenarios A/B/C/D y Fichas de Decisión.
Importa solo de src.schemas (sin FastAPI, sin asyncpg, sin httpx).
"""

from __future__ import annotations

import pytest
import pydantic

from src.schemas import (
    NDVI_DROP_CRITICAL,
    THRESHOLD_DAILY_THA,
    VELOCITY_CRITICAL_MS,
    DecisionSheetFull,
    GenerateSheetRequest,
    ModelBFeatures,
    ScenarioARequest,
    ScenarioBRequest,
    ScenarioCRequest,
    ScenarioDRequest,
    SheetLayer1,
    SheetLayer2Item,
    SheetLayer3,
    synergy_notes,
)
from src.scoring import _RN19_SELLO


# ── Constantes de escenarios ──────────────────────────────────────────────────

def test_threshold_daily_tha():
    """Umbral diario = 10 t/ha/año ÷ 365 (RN-08)."""
    assert abs(THRESHOLD_DAILY_THA - 10.0 / 365.0) < 1e-9


def test_ndvi_drop_critical():
    assert NDVI_DROP_CRITICAL == 0.15


def test_velocity_critical():
    assert VELOCITY_CRITICAL_MS == 1.5


# ── Sinergias (Capa 3 §8.5) ───────────────────────────────────────────────────

def _item(category: str) -> dict:
    return {"category": category, "name": "Test", "code": "X"}


def test_synergy_preventiva_retencion():
    notes = synergy_notes([_item("preventiva"), _item("retencion")])
    assert len(notes) >= 1
    assert any("preventiva" in n.lower() or "retención" in n.lower() for n in notes)


def test_synergy_retencion_conduccion():
    notes = synergy_notes([_item("retencion"), _item("conduccion")])
    assert any("retención" in n.lower() or "conducción" in n.lower() for n in notes)


def test_synergy_regulatoria():
    notes = synergy_notes([_item("regulatoria"), _item("preventiva")])
    assert any("regulatoria" in n.lower() or "merese" in n.lower() for n in notes)


def test_synergy_single_returns_fallback():
    notes = synergy_notes([_item("preventiva")])
    assert len(notes) >= 1


def test_synergy_empty_returns_empty():
    assert synergy_notes([]) == []


def test_synergy_unknown_category_returns_generic():
    notes = synergy_notes([_item("xyz"), _item("abc")])
    assert len(notes) >= 1


# ── GenerateSheetRequest ──────────────────────────────────────────────────────

def test_generate_sheet_request_defaults():
    req = GenerateSheetRequest(subbasin_id=1)
    assert req.zone_class is None
    assert req.model_b_features is None
    assert req.trigger_scenario is None
    assert req.top_n == 8


def test_generate_sheet_request_scenario_a():
    req = GenerateSheetRequest(subbasin_id=3, trigger_scenario="A")
    assert req.trigger_scenario == "A"


def test_generate_sheet_request_invalid_scenario():
    with pytest.raises(pydantic.ValidationError):
        GenerateSheetRequest(subbasin_id=1, trigger_scenario="E")


def test_generate_sheet_with_zone_class():
    req = GenerateSheetRequest(
        subbasin_id=2, zone_class=3, dominant_cause="erosion_laminar"
    )
    assert req.zone_class == 3
    assert req.dominant_cause == "erosion_laminar"


# ── SheetLayer1 ───────────────────────────────────────────────────────────────

def test_sheet_layer1_basic():
    l1 = SheetLayer1(
        zone_class=3, zone_label="Severa",
        dominant_cause="erosion_laminar",
        ise_value=0.65, model_b_version="v1.0"
    )
    assert l1.zone_class == 3
    assert l1.ise_value == 0.65


def test_sheet_layer1_ise_nullable():
    """ISE puede ser None antes de completar Modelo B."""
    l1 = SheetLayer1(
        zone_class=2, zone_label="Moderada",
        dominant_cause="carcavamiento",
        ise_value=None, model_b_version=None
    )
    assert l1.ise_value is None


# ── SheetLayer2Item ───────────────────────────────────────────────────────────

def test_sheet_layer2_item_has_sello():
    item = SheetLayer2Item(
        rank=1, code="PREV-001", name="Revegetación",
        category="preventiva",
        effectiveness_score=0.82, feasibility_score=0.75,
        cost_level="bajo", cost_usd_km2=1200.0,
        implementation_months=6, permanence_years=10,
        cobenefits=["carbono"],
        composite_score=0.793,
        validation_sello=_RN19_SELLO,
    )
    assert item.validation_sello == _RN19_SELLO


# ── DecisionSheetFull ─────────────────────────────────────────────────────────

def test_full_decision_sheet_structure():
    sheet = DecisionSheetFull(
        sheet_id="test-id",
        subbasin_id=5,
        subbasin_name="Bocatoma_Outlet",
        trigger_scenario="C",
        trigger_data={"forecast_7d_tha": 0.035},
        layer1=SheetLayer1(
            zone_class=3, zone_label="Severa",
            dominant_cause="erosion_laminar",
            ise_value=0.71, model_b_version="v1.0"
        ),
        layer2=[
            SheetLayer2Item(
                rank=1, code="PREV-001", name="Revegetación",
                category="preventiva",
                effectiveness_score=0.82, feasibility_score=0.75,
                cost_level="bajo", cost_usd_km2=1200.0,
                implementation_months=6, permanence_years=10,
                cobenefits=["carbono", "biodiversidad"],
                composite_score=0.793,
                validation_sello=_RN19_SELLO,
            )
        ],
        n_alternatives=1,
        layer3=SheetLayer3(
            top_code="PREV-001",
            rationale="Revegetación es la alternativa mejor posicionada.",
            synergies=["Combinar con retención mejora la efectividad."],
        ),
        catalog_hash="abc123",
        created_at="2026-06-17T00:00:00+00:00",
    )

    assert sheet.layer1.zone_class == 3
    assert len(sheet.layer2) == 1
    assert sheet.layer2[0].validation_sello == _RN19_SELLO
    assert sheet.layer3.top_code == "PREV-001"
    assert sheet.validation_sello == _RN19_SELLO
    assert sheet.trigger_scenario == "C"
    assert sheet.trigger_data == {"forecast_7d_tha": 0.035}


def test_decision_sheet_rn19_default():
    """El sello RN-19 es el valor por defecto de validation_sello."""
    sheet = DecisionSheetFull(
        sheet_id="x", subbasin_id=1, subbasin_name=None,
        trigger_scenario=None, trigger_data=None,
        layer1=SheetLayer1(zone_class=1, zone_label="Leve",
                           dominant_cause="erosion_laminar", ise_value=None, model_b_version=None),
        layer2=[], n_alternatives=0,
        layer3=SheetLayer3(top_code=None, rationale="", synergies=[]),
        catalog_hash="", created_at="2026-06-17T00:00:00+00:00",
    )
    assert sheet.validation_sello == "alternativa potencial sujeta a evaluación técnica"


# ── Escenario A: delta NDVI ───────────────────────────────────────────────────

def test_scenario_a_request_valid():
    req = ScenarioARequest(subbasin_id=3, ndvi_before=0.42, ndvi_after=0.20)
    assert (req.ndvi_before - req.ndvi_after) >= NDVI_DROP_CRITICAL


def test_scenario_a_delta_below():
    req = ScenarioARequest(subbasin_id=3, ndvi_before=0.42, ndvi_after=0.35)
    assert (req.ndvi_before - req.ndvi_after) < NDVI_DROP_CRITICAL


# ── Escenario B: velocidad ────────────────────────────────────────────────────

def test_scenario_b_velocity_above():
    req = ScenarioBRequest(subbasin_id=1, channel_velocity_ms=2.1)
    assert req.channel_velocity_ms >= VELOCITY_CRITICAL_MS


def test_scenario_b_velocity_below():
    req = ScenarioBRequest(subbasin_id=1, channel_velocity_ms=1.2)
    assert req.channel_velocity_ms < VELOCITY_CRITICAL_MS


# ── Escenario C: pronóstico ───────────────────────────────────────────────────

def test_scenario_c_threshold_exceeded():
    req = ScenarioCRequest(subbasin_id=5, forecast_7d_tha=THRESHOLD_DAILY_THA * 2.5)
    assert req.forecast_7d_tha > THRESHOLD_DAILY_THA


def test_scenario_c_threshold_not_exceeded():
    req = ScenarioCRequest(subbasin_id=5, forecast_7d_tha=THRESHOLD_DAILY_THA * 0.8)
    assert req.forecast_7d_tha <= THRESHOLD_DAILY_THA


def test_scenario_c_annual_equivalent():
    """El equivalente anual del umbral diario es 10 t/ha/año."""
    assert abs(THRESHOLD_DAILY_THA * 365 - 10.0) < 1e-9


# ── Escenario D ───────────────────────────────────────────────────────────────

def test_scenario_d_request():
    req = ScenarioDRequest(
        subbasin_id=3,
        solution_code="PREV-001",
        zone_class=3,
        dominant_cause="erosion_laminar",
        simulate_post_sed_tha=25.0,
    )
    assert req.zone_class == 3
    assert req.simulate_post_sed_tha == 25.0


def test_scenario_d_no_simulation():
    req = ScenarioDRequest(
        subbasin_id=2,
        solution_code="RET-001",
        zone_class=2,
        dominant_cause="carcavamiento",
    )
    assert req.simulate_post_sed_tha is None


# ── ModelBFeatures ────────────────────────────────────────────────────────────

def test_model_b_features_defaults_sensible():
    f = ModelBFeatures()
    assert 0 <= f.ndvi_mean <= 1
    assert f.slope_mean_pct > 0
    assert f.sed_annual_tha > 0
    assert 0 <= f.runoff_ratio <= 1


def test_model_b_features_custom():
    f = ModelBFeatures(ndvi_mean=0.05, slope_mean_pct=50.0, sed_annual_tha=180.0)
    assert f.ndvi_mean == 0.05
    assert f.slope_mean_pct == 50.0
