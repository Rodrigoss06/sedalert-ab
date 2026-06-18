"""Tests del parser NL (§7.4, RF-11) — sin FastAPI, sin asyncpg.

Importa solo de src.nl_logic (lógica pura, sin dependencias de servidor).
"""

from __future__ import annotations

import pytest

from src.nl_logic import (
    normalize,
    score_intent,
    classify_intent,
    parse_subbasin,
    parse_horizon_days,
    format_forecast,
    format_classify,
    format_recommend,
    format_status,
    format_alert_history,
    format_combined,
    FORECAST_KW,
    CLASSIFY_KW,
    RECOMMEND_KW,
    STATUS_KW,
    ALERT_HISTORY_KW,
)


# ── Normalización ─────────────────────────────────────────────────────────────

def test_normalize_lower():
    assert normalize("BOCATOMA") == "bocatoma"


def test_normalize_strip():
    assert normalize("  sumbay  ") == "sumbay"


# ── Score de intención ────────────────────────────────────────────────────────

def test_score_intent_zero_on_no_match():
    assert score_intent("texto irrelevante xyz", FORECAST_KW) == 0.0


def test_score_intent_positive_on_match():
    score = score_intent("pronóstico sedimentación", FORECAST_KW)
    assert score > 0.0


def test_score_intent_capped_at_one():
    score = score_intent(
        "pronóstico predicción sedimentación sedimento días forecast",
        FORECAST_KW,
    )
    assert score <= 1.0


# ── Clasificar intención ──────────────────────────────────────────────────────

def test_intent_forecast():
    intent, conf = classify_intent(
        "¿cuál es el pronóstico de sedimentación en los próximos 7 días?"
    )
    assert intent == "forecast"
    assert conf > 0.0


def test_intent_classify():
    intent, conf = classify_intent(
        "¿cuál es el riesgo de erosión y la zona de la subcuenca?"
    )
    assert intent == "classify"
    assert conf > 0.0


def test_intent_recommend():
    intent, conf = classify_intent(
        "¿qué intervenciones y medidas recomienda el sistema?"
    )
    assert intent == "recommend"
    assert conf > 0.0


def test_intent_status():
    intent, conf = classify_intent("¿cuál es el estado actual de los sensores?")
    assert intent == "status"
    assert conf > 0.0


def test_intent_alert_history():
    intent, conf = classify_intent(
        "¿cuántas alertas ha habido en el historial?"
    )
    assert intent == "alert_history"
    assert conf > 0.0


def test_intent_combined_fc_recommend_seccion74():
    """Pregunta compuesta §7.4 del Documento Técnico v4."""
    question = (
        "¿cuál es el pronóstico de sedimentación en los próximos 7 días "
        "para la zona de la bocatoma y qué intervenciones recomienda el sistema?"
    )
    intent, conf = classify_intent(question)
    assert intent == "combined_fc_recommend"
    assert conf > 0.0


def test_intent_fallback_on_unknown():
    intent, conf = classify_intent("hola buenas tardes")
    assert intent in {
        "forecast", "classify", "recommend", "status",
        "alert_history", "combined_fc_recommend",
    }


def test_intent_confidence_between_zero_and_one():
    _, conf = classify_intent("¿pronóstico de sedimentación?")
    assert 0.0 <= conf <= 1.0


# ── Parseo de subcuenca ───────────────────────────────────────────────────────

def test_parse_subbasin_bocatoma():
    sid, name = parse_subbasin("estado de la bocatoma", None)
    assert sid == 5


def test_parse_subbasin_sumbay():
    sid, name = parse_subbasin("subcuenca sumbay alta riesgo", None)
    assert sid == 1


def test_parse_subbasin_imata():
    sid, name = parse_subbasin("zona imata oeste erosión", None)
    assert sid == 3


def test_parse_subbasin_override():
    sid, name = parse_subbasin("cualquier texto", override=2)
    assert sid == 2


def test_parse_subbasin_default_is_bocatoma():
    sid, name = parse_subbasin("texto sin subcuenca conocida", None)
    assert sid == 5  # default: bocatoma


def test_parse_subbasin_embalse():
    sid, _ = parse_subbasin("nivel del embalse aguada blanca", None)
    assert sid == 5


# ── Parseo de horizonte ───────────────────────────────────────────────────────

def test_parse_horizon_3days():
    assert parse_horizon_days("próximos 3 días") == 3


def test_parse_horizon_7days():
    assert parse_horizon_days("pronóstico 7 días") == 7


def test_parse_horizon_15days():
    assert parse_horizon_days("en los próximos 15 días") == 15


def test_parse_horizon_semana():
    assert parse_horizon_days("esta semana") == 7


def test_parse_horizon_default():
    assert parse_horizon_days("sin mención de días") == 7


def test_parse_horizon_only_valid_returned():
    h = parse_horizon_days("próximos 5 días")
    assert h in (3, 7, 15)


# ── Formateadores de respuesta ────────────────────────────────────────────────

def test_format_forecast_with_data():
    result = format_forecast(
        "Bocatoma", 7,
        {"sed_annual_tha": 45.0, "q_mean_m3s": 5.1, "precip_max_mm": 12.0},
    )
    assert "45.0" in result
    assert "Bocatoma" in result
    assert "7" in result


def test_format_forecast_no_data():
    result = format_forecast("Sumbay Alta", 7, None)
    assert "Sumbay Alta" in result
    # Debe mencionar SWAT o Modelo A
    assert any(kw in result for kw in ("SWAT", "swat", "Modelo A", "modelo a", "modelo"))


def test_format_forecast_above_threshold():
    result = format_forecast("Bocatoma", 7, {"sed_annual_tha": 50.0})
    assert "SUPERA" in result


def test_format_forecast_below_threshold():
    result = format_forecast("Bocatoma", 7, {"sed_annual_tha": 2.0})
    assert "Dentro del umbral" in result


def test_format_classify_zona_moderada():
    result = format_classify("Sumbay", {"sed_annual_tha": 25.0})
    assert "Zona 2" in result or "Moderada" in result


def test_format_classify_zona_severa():
    result = format_classify("Imata Oeste", {"sed_annual_tha": 80.0})
    assert "Zona 3" in result or "Severa" in result


def test_format_classify_zona_critica():
    result = format_classify("Salinas", {"sed_annual_tha": 250.0})
    assert "Zona 4" in result or "Crítica" in result or "Critica" in result


def test_format_classify_no_data():
    result = format_classify("Bocatoma", None)
    assert "Bocatoma" in result


def test_format_recommend_carries_rn19_sello():
    result = format_recommend("Bocatoma", {"sed_annual_tha": 60.0})
    assert "evaluación técnica" in result.lower()


def test_format_recommend_with_data_mentions_subbasin():
    result = format_recommend("Bocatoma", {"sed_annual_tha": 60.0})
    assert "Bocatoma" in result


def test_format_recommend_no_data():
    result = format_recommend("Sumbay", None)
    assert "Modelo B" in result or "modelo b" in result.lower()


def test_format_status_empty():
    result = format_status([])
    assert len(result) > 0


def test_format_status_with_readings():
    readings = [
        {
            "sensor_type": "turbidity", "value": 150.0, "unit": "NTU",
            "location": "bocatoma", "time": "2026-06-17T12:00:00",
        },
        {
            "sensor_type": "water_level", "value": 2.5, "unit": "m",
            "location": "bocatoma", "time": "2026-06-17T12:00:00",
        },
    ]
    result = format_status(readings)
    assert "Turbidity" in result or "turbidity" in result.lower()
    assert "AMARILLO" in result  # 150 NTU > 100


def test_format_status_rojo():
    readings = [
        {
            "sensor_type": "turbidity", "value": 250.0, "unit": "NTU",
            "location": "bocatoma", "time": "2026-06-17T12:00:00",
        }
    ]
    result = format_status(readings)
    assert "ROJO" in result


def test_format_alert_history_empty():
    result = format_alert_history([])
    assert "RN-05" in result or "historial" in result.lower() or len(result) > 5


def test_format_alert_history_with_data():
    history = [
        {
            "alert_level": "ROJO", "sensor_type": "turbidity",
            "location": "bocatoma", "measured_value": 250.0,
            "unit": "NTU", "created_at": "2026-06-17T10:00:00",
        },
        {
            "alert_level": "AMARILLO", "sensor_type": "turbidity",
            "location": "sumbay", "measured_value": 150.0,
            "unit": "NTU", "created_at": "2026-06-17T09:00:00",
        },
    ]
    result = format_alert_history(history)
    assert "ROJO" in result or "🔴" in result
    assert "AMARILLO" in result or "🟡" in result


def test_format_alert_history_count():
    history = [
        {"alert_level": "ROJO", "sensor_type": "turbidity",
         "location": "b", "measured_value": 250.0, "unit": "NTU",
         "created_at": "2026-06-17T10:00:00"}
        for _ in range(3)
    ]
    result = format_alert_history(history)
    assert "3" in result


# ── Combinada §7.4 ────────────────────────────────────────────────────────────

def test_format_combined_with_data():
    answer, sello = format_combined("Bocatoma", 7, {"sed_annual_tha": 60.0})
    assert answer is not None
    assert len(answer) > 50
    assert sello == "alternativa potencial sujeta a evaluación técnica"


def test_format_combined_no_data():
    answer, sello = format_combined("Sumbay Alta", 7, None)
    assert answer is not None
    assert sello is None  # sin datos no hay sello de recomendaciones


def test_format_combined_includes_horizontes():
    answer, _ = format_combined("Bocatoma", 7, {"sed_annual_tha": 60.0})
    assert "Inmediato" in answer or "horizonte" in answer.lower() or "RN-18" in answer


# ── NLQueryRequest schema (importa de nl_query, tiene FastAPI) ───────────────
# No se puede importar nl_query.py aquí sin FastAPI, pero sí validamos
# que los schemas de Pydantic en nl_logic no se rompen con tipos válidos.

def test_parse_subbasin_returns_tuple():
    result = parse_subbasin("bocatoma", None)
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert isinstance(result[0], int)
    assert isinstance(result[1], str)


def test_classify_intent_returns_tuple():
    result = classify_intent("texto de prueba")
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert isinstance(result[0], str)
    assert isinstance(result[1], float)
