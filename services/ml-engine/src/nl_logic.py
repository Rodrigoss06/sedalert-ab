"""Lógica pura del parser NL — sin dependencia de FastAPI.

Importable en tests locales sin necesitar el servidor instalado.
El router FastAPI vive en nl_query.py e importa de aquí.
"""

from __future__ import annotations

import re
from typing import Any

# Umbrales de alerta para format_status
_TURBIDITY_AMARILLO = 100.0
_TURBIDITY_ROJO = 200.0
_LEVEL_AMARILLO = 3.0
_LEVEL_ROJO = 4.5
_PRECIP_AMARILLO = 10.0
_PRECIP_ROJO = 30.0

# ── Subcuencas conocidas ───────────────────────────────────────────────────────

SUBBASINS: dict[str, int] = {
    "sumbay_alta": 1,    "sumbay alta": 1,   "sumbay": 1,
    "sumbay_media": 2,   "sumbay media": 2,
    "imata": 3,          "imata_oeste": 3,   "imata oeste": 3,
    "salinas": 4,
    "bocatoma": 5,       "bocatoma_outlet": 5, "outlet": 5,
    "aguada blanca": 5,  "embalse": 5,
}

SUBBASIN_NAMES: dict[int, str] = {
    1: "Sumbay Alta",
    2: "Sumbay Media",
    3: "Imata Oeste",
    4: "Salinas",
    5: "Bocatoma / Aguada Blanca",
}

# ── Keywords por intención ────────────────────────────────────────────────────

FORECAST_KW = [
    "pronóstico", "pronostico", "predice", "predicción", "prediccion",
    "sedimentación", "sedimentacion", "sedimento", "próximos días",
    "dias", "días", "forecast", "7 días", "15 días", "3 días",
]
CLASSIFY_KW = [
    "riesgo", "zona", "clase", "clasificación", "clasificacion",
    "peligro", "erosión", "erosion", "ise", "severa", "crítica", "critica",
    "moderada", "leve",
]
RECOMMEND_KW = [
    "recomend", "intervención", "intervencion", "alternativa",
    "qué hacer", "que hacer", "acción", "accion", "solución", "solucion",
    "plan", "medida", "obra",
]
STATUS_KW = [
    "estado", "alerta", "turbidez", "sensor", "lectura", "nivel",
    "precipitación", "precipitacion", "actual", "ahora", "último",
]
ALERT_HISTORY_KW = [
    "historial", "historia", "pasadas", "anteriores", "últimas alertas",
    "eventos", "cuántas alertas", "cuantas alertas",
]

_ZONE_LABELS = {1: "Leve (<10 t/ha/año)", 2: "Moderada (10-50)", 3: "Severa (50-200)", 4: "Crítica (>200)"}


# ── Funciones puras ───────────────────────────────────────────────────────────

def normalize(text: str) -> str:
    return text.lower().strip()


def score_intent(text: str, keywords: list[str]) -> float:
    hits = sum(1 for kw in keywords if kw in text)
    return min(1.0, hits / max(1, len(keywords) * 0.3))


def classify_intent(text: str) -> tuple[str, float]:
    """
    Clasifica la intención de una pregunta en lenguaje natural.

    Intents:
      forecast               → pronóstico Modelo A
      classify               → clasificación zona Modelo B
      recommend              → recomendaciones motor
      status                 → estado actual sensores
      alert_history          → historial de alertas
      combined_fc_recommend  → §7.4: pronóstico + recomendaciones
    """
    f_score = score_intent(text, FORECAST_KW)
    c_score = score_intent(text, CLASSIFY_KW)
    r_score = score_intent(text, RECOMMEND_KW)
    s_score = score_intent(text, STATUS_KW)
    a_score = score_intent(text, ALERT_HISTORY_KW)

    if f_score > 0.1 and r_score > 0.1:
        return "combined_fc_recommend", min(1.0, f_score + r_score)

    scores = {
        "forecast": f_score,
        "classify": c_score,
        "recommend": r_score,
        "status": s_score,
        "alert_history": a_score,
    }
    best = max(scores, key=lambda k: scores[k])
    confidence = scores[best]

    if confidence < 0.05:
        return "status", 0.4
    return best, confidence


def parse_subbasin(text: str, override: int | None) -> tuple[int, str]:
    if override:
        return override, SUBBASIN_NAMES.get(override, f"subcuenca {override}")
    for key, sid in SUBBASINS.items():
        if key in text:
            return sid, SUBBASIN_NAMES[sid]
    return 5, SUBBASIN_NAMES[5]


def parse_horizon_days(text: str) -> int:
    m = re.search(r"(\d+)\s*d[ií]as?", text)
    if m:
        d = int(m.group(1))
        if d in (3, 7, 15):
            return d
        return 7 if d <= 10 else 15
    if "semana" in text:
        return 7
    if "quince" in text or "15" in text:
        return 15
    if "tres" in text or "3" in text:
        return 3
    return 7


def _get_alert_level_simple(sensor_type: str, value: float) -> str:
    """Versión local sin importar alerts.py — para format_status en tests."""
    if sensor_type == "turbidity":
        if value > _TURBIDITY_ROJO:
            return "ROJO"
        if value > _TURBIDITY_AMARILLO:
            return "AMARILLO"
    elif sensor_type == "water_level":
        if value > _LEVEL_ROJO:
            return "ROJO"
        if value > _LEVEL_AMARILLO:
            return "AMARILLO"
    elif sensor_type == "precipitation":
        if value > _PRECIP_ROJO:
            return "ROJO"
        if value > _PRECIP_AMARILLO:
            return "AMARILLO"
    return "VERDE"


# ── Formateadores ──────────────────────────────────────────────────────────────

def format_forecast(subbasin_name: str, horizon: int, swat_data: dict | None) -> str:
    if swat_data:
        sed = swat_data["sed_annual_tha"]
        daily_eq = sed / 365
        threshold = 10.0 / 365
        status = "⚠ SUPERA el umbral crítico" if daily_eq > threshold else "✓ Dentro del umbral"
        return (
            f"**Pronóstico de sedimentación — {subbasin_name} ({horizon} días)**\n\n"
            f"Según el modelo SWAT+ (último run disponible):\n"
            f"- Sedimentación media anual estimada: **{sed:.1f} t/ha/año**\n"
            f"- Equivalente diario: {daily_eq:.4f} t/ha/día "
            f"(umbral RN-08: {threshold:.4f} t/ha/día = 10 t/ha/año)\n"
            f"- Estado: {status}\n\n"
            f"⚠ *Nota: este pronóstico proviene del modelo hidrosedimentológico SWAT+. "
            f"Para horizonte {horizon}d con bandas de confianza, usar el endpoint /forecast/sediment "
            f"cuando el Modelo A esté entrenado.*"
        )
    return (
        f"**Pronóstico de sedimentación — {subbasin_name} ({horizon} días)**\n\n"
        f"No hay datos SWAT+ disponibles para esta subcuenca. "
        f"Ejecutar una simulación SWAT+ primero o usar el endpoint `/forecast/sediment`.\n\n"
        f"El sistema puede estimar usando el Modelo A (XGBoost) si está entrenado."
    )


def format_classify(subbasin_name: str, swat_data: dict | None) -> str:
    if swat_data:
        sed = swat_data["sed_annual_tha"]
        zone = 1 if sed < 10 else 2 if sed < 50 else 3 if sed < 200 else 4
        label = _ZONE_LABELS[zone]
        ise_approx = min(1.0, sed / 300)
        return (
            f"**Clasificación de zona — {subbasin_name}**\n\n"
            f"Basado en SWAT+ (sedimentación anual estimada: {sed:.1f} t/ha/año):\n"
            f"- Clase de riesgo: **Zona {zone} — {label}** (RN-08)\n"
            f"- ISE aproximado: {ise_approx:.2f}\n\n"
            f"Para clasificación precisa con Modelo B (Random Forest), "
            f"usar el endpoint `/classify/zone` con las features territoriales completas."
        )
    return (
        f"**Clasificación de zona — {subbasin_name}**\n\n"
        f"Sin datos SWAT+ disponibles para estimar la clase de riesgo. "
        f"Usar `/classify/zone` con features de pendiente, NDVI, precipitación y caudal."
    )


def format_recommend(subbasin_name: str, swat_data: dict | None,
                     rec_engine_url: str = "http://recommendation-engine:8001") -> str:
    if swat_data:
        sed = swat_data["sed_annual_tha"]
        zone = 1 if sed < 10 else 2 if sed < 50 else 3 if sed < 200 else 4
        causes = {
            1: "erosion_laminar", 2: "degradacion_cobertura",
            3: "carcavamiento", 4: "sedimentacion_directa"
        }
        cause = causes.get(zone, "erosion_laminar")
        return (
            f"**Recomendaciones para {subbasin_name} (Zona {zone})**\n\n"
            f"Con sedimentación estimada en {sed:.1f} t/ha/año (Zona {zone} — {_ZONE_LABELS[zone]}) "
            f"y causa dominante probable **{cause.replace('_',' ')}**:\n\n"
            f"Para obtener el menú priorizado completo con las 3 capas de la Ficha de Decisión, "
            f"usar el motor de recomendación:\n"
            f"```\nPOST {rec_engine_url}/decision-sheets/generate\n"
            f"{{\"subbasin_id\": <id>, \"zone_class\": {zone}, "
            f"\"dominant_cause\": \"{cause}\"}}\n```\n\n"
            f"⚠ *alternativa potencial sujeta a evaluación técnica (RN-19)*"
        )
    return (
        f"**Recomendaciones para {subbasin_name}**\n\n"
        f"Sin datos SWAT+ disponibles para determinar la clase de zona.\n"
        f"Usar `/decision-sheets/generate` en el motor de recomendación con "
        f"los outputs del Modelo B (zone_class + dominant_cause). RN-06."
    )


def format_status(readings: list[dict]) -> str:
    if not readings:
        return "No hay lecturas de sensores recientes disponibles."
    lines = ["**Estado actual de sensores (últimas lecturas):**\n"]
    by_type: dict[str, list] = {}
    for r in readings[:20]:
        t = r["sensor_type"]
        by_type.setdefault(t, []).append(r)
    for stype, rlist in by_type.items():
        latest = rlist[0]
        level = _get_alert_level_simple(stype, float(latest["value"]))
        icon = {"VERDE": "🟢", "AMARILLO": "🟡", "ROJO": "🔴"}.get(level, "●")
        lines.append(
            f"{icon} **{stype.replace('_',' ').title()}**: "
            f"{latest['value']:.1f} {latest['unit']} @ {latest['location']} "
            f"— {level}"
        )
    return "\n".join(lines)


def format_alert_history(history: list[dict]) -> str:
    if not history:
        return (
            "No se encontraron alertas recientes en el historial. "
            "El motor de alertas registra eventos AMARILLO/ROJO (RN-05)."
        )
    rojos = [a for a in history if a["alert_level"] == "ROJO"]
    amarillos = [a for a in history if a["alert_level"] == "AMARILLO"]
    lines = [
        f"**Historial de alertas (últimas {len(history)} registradas)**\n",
        f"- 🔴 Alertas ROJO: {len(rojos)}",
        f"- 🟡 Alertas AMARILLO: {len(amarillos)}\n",
    ]
    for a in history[:5]:
        icon = "🔴" if a["alert_level"] == "ROJO" else "🟡"
        ts = a.get("created_at", "—")[:16]
        lines.append(
            f"{icon} {ts} · {a['sensor_type']} @ {a['location']}: "
            f"{a['measured_value']:.1f} {a['unit']}"
        )
    return "\n".join(lines)


def format_combined(
    subbasin_name: str,
    horizon: int,
    swat_data: dict | None,
    rec_engine_url: str = "http://recommendation-engine:8001",
) -> tuple[str, str | None]:
    """
    Respuesta combinada §7.4: pronóstico + clasificación + recomendaciones.
    """
    fc_part = format_forecast(subbasin_name, horizon, swat_data)
    if swat_data:
        rec_part = format_recommend(subbasin_name, swat_data, rec_engine_url)
        horizon_section = (
            f"\n\n**Horizontes de planificación (RN-18):**\n"
            f"- **Inmediato (días-semanas)**: monitoreo intensivo, revisión de sensores\n"
            f"- **Ventana Seca (meses)**: ejecución de obras preventivas priorizadas\n"
            f"- **Cuenca (años)**: negociación MERESE, ordenamiento territorial\n"
        )
        return (
            f"{fc_part}\n\n---\n\n{rec_part}{horizon_section}",
            "alternativa potencial sujeta a evaluación técnica",
        )
    return (
        f"{fc_part}\n\n---\n\n"
        f"Para recomendaciones específicas, se necesitan outputs del Modelo B. "
        f"Usar `/classify/zone` primero y luego `/decision-sheets/generate`.",
        None,
    )
