"""SedAlert-AB · Dashboard · Sistema de Alerta Temprana para Sedimentación.

10 pestañas: Operativo · Mapa · SWAT+ · Pronóstico · Recomendaciones ·
Simular Escenario · Consulta · Alertas · Estratégico · Calendario ENSO
"""

import os
import sys
from datetime import date, datetime

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_autorefresh import st_autorefresh

# Componentes reutilizables (paleta, badges, tarjetas, sellos RN-19)
sys.path.insert(0, os.path.dirname(__file__))
from components import (  # noqa: E402
    ALERT_COLORS, ALERT_BG, ALERT_BORDER, ALERT_ICONS, PALETTE,
    rn19_sello, alert_badge, global_status_bar, tab_header, kpi_card, source_footer,
)

API_URL = os.getenv("API_URL", "http://ml-engine:8000")
API_EXTERNAL_URL = os.getenv("API_EXTERNAL_URL", "http://localhost:8000")
REC_URL = os.getenv("REC_URL", "http://recommendation-engine:8001")
NOTIF_URL = os.getenv("NOTIF_URL", "http://notifications:8002")

# ── Configuración de página ───────────────────────────────────────────────────
st.set_page_config(
    page_title="SedAlert-AB",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_tick = st_autorefresh(interval=15_000, limit=None, key="refresh")

# ── Constantes de umbrales (RN-01 / RN-02) ───────────────────────────────────
TURBIDITY_AMARILLO = 100.0
TURBIDITY_ROJO = 200.0
# ALERT_COLORS, ALERT_BG, ALERT_BORDER, ALERT_ICONS importados de components

SENSOR_LABELS = {
    "turbidity":     "Turbidez",
    "water_level":   "Nivel de agua",
    "precipitation": "Precipitación",
}
LOCATION_LABELS = {
    "bocatoma_aguada_blanca": "Bocatoma Aguada Blanca",
    "sumbay_upstream":        "Sumbay (aguas arriba)",
    "cuenca_alta_sumbay":     "Cuenca alta Sumbay",
}

# Coordenadas aproximadas de los sensores simulados (demo)
# En producción vendrán de la tabla de sensores en PostgreSQL
SENSOR_GEO = {
    "turb_bocatoma_001":  {"lat": -16.321, "lon": -71.617, "label": "Bocatoma Aguada Blanca"},
    "turb_sumbay_001":    {"lat": -15.846, "lon": -71.404, "label": "Sumbay (aguas arriba)"},
    "level_bocatoma_001": {"lat": -16.321, "lon": -71.617, "label": "Nivel Bocatoma"},
    "precip_cuenca_001":  {"lat": -15.693, "lon": -71.502, "label": "Pluviómetro Cuenca Alta"},
}

ALERT_FOLIUM_COLORS = {
    "VERDE": "green",
    "AMARILLO": "orange",
    "ROJO": "red",
}


# ── API helpers ───────────────────────────────────────────────────────────────

@st.cache_data(ttl=10)
def fetch_readings(n: int = 200, sensor_type: str | None = None, hours: int = 24) -> list[dict]:
    params: dict = {"n": n, "hours": hours}
    if sensor_type:
        params["sensor_type"] = sensor_type
    try:
        resp = httpx.get(f"{API_URL}/readings", params=params, timeout=5.0)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        st.warning(f"API no disponible: {exc}")
        return []


@st.cache_data(ttl=10)
def fetch_health() -> dict:
    try:
        resp = httpx.get(f"{API_URL}/health", timeout=3.0)
        return resp.json()
    except Exception:
        return {"status": "error", "db": "disconnected", "readings_last_hour": 0}


@st.cache_data(ttl=30)
def fetch_forecast(subbasin_id: int = 5) -> dict | None:
    """Obtiene pronóstico del Modelo A (p10/p50/p90 para 3, 7, 15 días)."""
    try:
        resp = httpx.post(
            f"{API_URL}/forecast/sediment",
            json={"subbasin_id": subbasin_id},
            timeout=15.0,
        )
        if resp.status_code in (404, 503):
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


@st.cache_data(ttl=300)
def fetch_model_info() -> dict | None:
    """Metadata + limitaciones del Modelo A activo."""
    try:
        resp = httpx.get(f"{API_URL}/forecast/model-info", timeout=5.0)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


@st.cache_data(ttl=60)
def fetch_swat_outputs(subbasin_id: int | None = None) -> list[dict]:
    """Consulta outputs SWAT+ desde la API ml-engine."""
    params = {}
    if subbasin_id:
        params["subbasin_id"] = subbasin_id
    try:
        resp = httpx.get(f"{API_URL}/swat/outputs", params=params, timeout=10.0)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=60)
def fetch_swat_runs() -> list[dict]:
    """Lista de runs SWAT+ disponibles."""
    try:
        resp = httpx.get(f"{API_URL}/swat/runs", timeout=5.0)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=60)
def fetch_catalog(category: str | None = None) -> list[dict]:
    """Catálogo de soluciones desde recommendation-engine (RF-21)."""
    params: dict = {"active_only": "true"}
    if category:
        params["category"] = category
    try:
        resp = httpx.get(f"{REC_URL}/catalog/solutions", params=params, timeout=6.0)
        if resp.status_code in (404, 503):
            return []
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return []


@st.cache_data(ttl=30)
def fetch_recommendations(subbasin_id: int, zone_class: int, dominant_cause: str, top_n: int = 10) -> dict | None:
    """Obtiene Ficha de Decisión del motor de recomendación."""
    try:
        resp = httpx.post(
            f"{REC_URL}/recommendations/zone/{subbasin_id}",
            json={"zone_class": zone_class, "dominant_cause": dominant_cause, "top_n": top_n},
            timeout=10.0,
        )
        if resp.status_code in (404, 503, 422):
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


@st.cache_data(ttl=120)
def fetch_zone_classify(subbasin_id: int) -> dict | None:
    """Clasifica una subcuenca usando Modelo B."""
    try:
        resp = httpx.post(
            f"{API_URL}/classify/zone",
            json={
                "slope_mean_pct": 28.0,
                "ls_factor_mean": 7.2,
                "k_factor_mean": 0.028,
                "ndvi_mean": 0.20,
                "ndvi_p10": 0.09,
                "precip_intensity_max": 35.0,
                "precip_annual_mm": 650.0,
                "r_factor_annual": 3200.0,
                "runoff_ratio": 0.32,
                "q_mean_m3s": 6.0,
                "sed_annual_tha": 60.0,
                "area_km2": 420.0,
                "enso_oni": 0.2,
                "season_wet": 1.0,
            },
            timeout=10.0,
        )
        if resp.status_code in (404, 503):
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def trigger_scenario(scenario: str, payload: dict) -> dict | None:
    """Dispara un escenario A/B/C/D en el motor de recomendación."""
    try:
        resp = httpx.post(
            f"{REC_URL}/scenarios/{scenario.lower()}/trigger",
            json=payload,
            timeout=20.0,
        )
        if resp.status_code in (404, 503):
            return None
        if resp.status_code == 422:
            return {"error": resp.json().get("detail", "Umbral no superado")}
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


@st.cache_data(ttl=30)
def fetch_scenario_history(scenario: str | None = None, limit: int = 20) -> list[dict]:
    params: dict = {"limit": limit}
    if scenario:
        params["scenario"] = scenario
    try:
        resp = httpx.get(f"{REC_URL}/scenarios/history", params=params, timeout=6.0)
        if resp.status_code != 200:
            return []
        return resp.json()
    except Exception:
        return []


def register_intervention_api(payload: dict) -> dict | None:
    """RF-22: registrar intervención."""
    try:
        resp = httpx.post(f"{REC_URL}/interventions/register", json=payload, timeout=10.0)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


def measure_effectiveness_api(intervention_id: str, post_sed: float) -> dict | None:
    """RF-23: medir efectividad de campo."""
    try:
        resp = httpx.post(
            f"{REC_URL}/interventions/{intervention_id}/measure-effectiveness",
            json={"post_sed_tha": post_sed},
            timeout=10.0,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"error": str(exc)}


@st.cache_data(ttl=60)
def fetch_kpis_nivel2() -> dict:
    """KPIs estratégicos Nivel 2 (§9.3 DT v4) desde ml-engine."""
    try:
        resp = httpx.get(f"{API_URL}/kpis/nivel2", timeout=8.0)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return {}


@st.cache_data(ttl=15)
def fetch_alerts(
    level: str | None = None,
    sensor_type: str | None = None,
    hours: int = 24,
    unacked_only: bool = False,
    limit: int = 100,
) -> list[dict]:
    """Historial de alertas RN-05 desde ml-engine (lee tabla alerts en DB)."""
    params: dict = {"hours": hours, "limit": limit}
    if level:
        params["level"] = level
    if sensor_type:
        params["sensor_type"] = sensor_type
    if unacked_only:
        params["unacked_only"] = "true"
    try:
        resp = httpx.get(f"{API_URL}/alerts", params=params, timeout=6.0)
        if resp.status_code != 200:
            return []
        return resp.json()
    except Exception:
        return []


def nl_query_api(question: str, subbasin_id: int | None = None) -> dict | None:
    """POST /nl/query → consulta en lenguaje natural (§7.4, RF-11)."""
    payload: dict = {"question": question}
    if subbasin_id:
        payload["subbasin_id"] = subbasin_id
    try:
        resp = httpx.post(f"{API_URL}/nl/query", json=payload, timeout=15.0)
        if resp.status_code == 422:
            return {"error": "Pregunta no válida o demasiado corta.", "answer": ""}
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        return {"error": str(exc), "answer": ""}


@st.cache_data(ttl=120)
def fetch_raster_info(layer: str) -> dict | None:
    """Consulta metadata del raster. Cachea 2 min (cambia poco)."""
    try:
        resp = httpx.get(f"{API_URL}/rasters/{layer}", timeout=5.0)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()
    except Exception:
        return None


def latest_by_type(readings: list[dict]) -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for r in readings:
        t = r["sensor_type"]
        if t not in latest:
            latest[t] = r
    return latest


def latest_by_sensor(readings: list[dict]) -> dict[str, dict]:
    """Devuelve el registro más reciente de cada sensor_id."""
    latest: dict[str, dict] = {}
    for r in readings:
        sid = r["sensor_id"]
        if sid not in latest:
            latest[sid] = r
    return latest


# ── Header ────────────────────────────────────────────────────────────────────
h_col1, h_col2 = st.columns([5, 1])
with h_col1:
    st.markdown(
        f'<div style="margin-bottom:4px">'
        f'<span style="font-size:2rem;font-weight:700;color:#f8fafc">🌊 SedAlert-AB</span>'
        f'<span style="font-size:0.85rem;color:{PALETTE["muted"]};margin-left:1rem">'
        f'Sistema de Alerta Temprana · Embalse Aguada Blanca · Cuenca Quilca-Chili</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
with h_col2:
    health = fetch_health()
    db_color = ALERT_COLORS["VERDE"] if health.get("db") == "connected" else ALERT_COLORS["ROJO"]
    st.markdown(
        f'<div style="text-align:right;color:{db_color};font-size:0.78rem;padding-top:10px">'
        f'● DB {health.get("db","?")} · {health.get("readings_last_hour",0)} lect/h</div>',
        unsafe_allow_html=True,
    )

all_readings = fetch_readings(n=500, hours=24)
latest = latest_by_type(all_readings)
latest_sensor = latest_by_sensor(all_readings)

# Estado global del embalse — máximo nivel de alerta de todas las lecturas recientes
_levels_order = {"ROJO": 2, "AMARILLO": 1, "VERDE": 0}
_global_alert = "VERDE"
for _r in all_readings:
    if _levels_order.get(_r["alert_level"], 0) > _levels_order[_global_alert]:
        _global_alert = _r["alert_level"]

_last_update = (
    datetime.fromisoformat(all_readings[0]["time"].replace("Z", "+00:00"))
    .strftime("%H:%M:%S UTC")
    if all_readings else "—"
)

global_status_bar(_global_alert, _last_update, health.get("readings_last_hour", 0))
st.divider()

# ── Pestañas ──────────────────────────────────────────────────────────────────
tab_op, tab_mapa, tab_swat, tab_fc, tab_rec, tab_sim, tab_nl, tab_alertas, tab_est, tab_cal = st.tabs(
    ["📊 Operativo", "🗺️ Mapa", "🌊 SWAT+", "🔮 Pronóstico",
     "🧭 Recomendaciones", "🚨 Simular Escenario",
     "💬 Consulta", "🔔 Alertas", "📈 Estratégico", "📅 Calendario ENSO"]
)


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA OPERATIVO (KPIs Nivel 1 — sección 9 del Documento Técnico v4)
# ═══════════════════════════════════════════════════════════════════════════════
with tab_op:
    tab_header(
        "📊 Operativo — KPIs Nivel 1",
        "Lecturas IoT en tiempo real: turbidez, nivel de agua y precipitación. "
        "Semáforo VERDE/AMARILLO/ROJO según umbrales RN-01/RN-02/RN-03.",
    )
    st.subheader("Estado actual del sistema", anchor=False)

    indicators = [
        ("turbidity",    "bocatoma_aguada_blanca", "Turbidez · Bocatoma",  "NTU",  True),
        ("water_level",  "bocatoma_aguada_blanca", "Nivel de agua",         "m",    False),
        ("precipitation","cuenca_alta_sumbay",     "Precipitación",         "mm/h", False),
    ]

    cols = st.columns(3)
    for i, (stype, loc, label, unit, is_rn02) in enumerate(indicators):
        rec = latest.get(stype)
        with cols[i]:
            if rec is None:
                st.info(f"**{label}**\n\nSin datos aún")
                continue

            level: str = rec["alert_level"]
            value: float = rec["value"]
            ts = datetime.fromisoformat(rec["time"].replace("Z", "+00:00"))
            icon = ALERT_ICONS[level]
            color = ALERT_COLORS[level]
            bg = ALERT_BG[level]
            border = ALERT_BORDER[level]

            rn02_banner = ""
            if is_rn02 and level == "ROJO":
                rn02_banner = (
                    '<div style="background:#7f1d1d;border:1px solid #ef4444;'
                    'border-radius:4px;padding:4px 8px;margin-top:8px;'
                    'font-size:0.75rem;color:#fca5a5">'
                    '⚠️ RN-02: Notificación AUTODEMA + ANA requerida'
                    '</div>'
                )

            st.markdown(
                f"""
                <div style="background:{bg};border:1px solid {border};
                            border-radius:10px;padding:1rem;text-align:center">
                    <div style="font-size:0.8rem;color:#94a3b8;margin-bottom:0.25rem">{label}</div>
                    <div style="font-size:2rem;font-weight:700;color:{color}">
                        {value:.1f} <span style="font-size:1rem">{unit}</span>
                    </div>
                    <div style="font-size:1.1rem;margin-top:0.25rem">{icon} {level}</div>
                    <div style="font-size:0.7rem;color:#475569;margin-top:0.5rem">
                        {ts.strftime('%H:%M:%S UTC')}
                    </div>
                    {rn02_banner}
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<br>", unsafe_allow_html=True)

    # Gráfico turbidez
    st.subheader("Turbidez · Bocatoma Aguada Blanca (últimas 24 h)", anchor=False)
    turb_readings = [
        r for r in all_readings
        if r["sensor_type"] == "turbidity" and r["location"] == "bocatoma_aguada_blanca"
    ]

    if turb_readings:
        df_turb = pd.DataFrame(turb_readings)
        df_turb["time"] = pd.to_datetime(df_turb["time"])
        df_turb = df_turb.sort_values("time")

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=df_turb["time"],
            y=df_turb["value"],
            mode="lines+markers",
            name="Turbidez (NTU)",
            line=dict(color="#38bdf8", width=2),
            marker=dict(
                size=5,
                color=[ALERT_COLORS[r["alert_level"]] for r in df_turb.to_dict("records")],
            ),
            hovertemplate="<b>%{y:.1f} NTU</b><br>%{x|%H:%M:%S}<extra></extra>",
        ))
        fig.add_hline(
            y=TURBIDITY_AMARILLO, line_dash="dash", line_color=ALERT_COLORS["AMARILLO"],
            annotation_text="100 NTU — VIGILANCIA (RN-01)",
            annotation_position="bottom right",
            annotation_font_color=ALERT_COLORS["AMARILLO"],
        )
        fig.add_hline(
            y=TURBIDITY_ROJO, line_dash="dash", line_color=ALERT_COLORS["ROJO"],
            annotation_text="200 NTU — ALERTA ROJA (RN-02)",
            annotation_position="top right",
            annotation_font_color=ALERT_COLORS["ROJO"],
        )
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0f172a",
            plot_bgcolor="#1e293b",
            height=320,
            margin=dict(l=40, r=20, t=20, b=40),
            yaxis_title="NTU",
            xaxis_title="",
            showlegend=False,
            yaxis=dict(gridcolor="#334155"),
            xaxis=dict(gridcolor="#334155"),
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Esperando primeras lecturas de turbidez...")

    # Tabla últimas 20 lecturas
    st.subheader("Últimas 20 lecturas", anchor=False)
    recent = all_readings[:20]
    if recent:
        df = pd.DataFrame(recent)
        df["time"] = pd.to_datetime(df["time"]).dt.strftime("%Y-%m-%d %H:%M:%S")
        df["sensor_type"] = df["sensor_type"].map(SENSOR_LABELS).fillna(df["sensor_type"])
        df["location"] = df["location"].map(LOCATION_LABELS).fillna(df["location"])
        df["value"] = df["value"].round(2)
        df["alerta"] = df["alert_level"].map(lambda x: f"{ALERT_ICONS.get(x, '')} {x}")
        df["anomalía"] = df["is_anomaly"].map(lambda x: "⚠️ Sí" if x else "—")

        display_cols = {
            "time": "Timestamp", "sensor_type": "Tipo", "location": "Ubicación",
            "value": "Valor", "unit": "Unidad", "alerta": "Nivel (RN-01)", "anomalía": "Anomalía",
        }
        st.dataframe(
            df[list(display_cols.keys())].rename(columns=display_cols),
            use_container_width=True, hide_index=True,
        )
    else:
        st.info("Sin lecturas aún. El simulador IoT comenzará en unos segundos...")

    source_footer(
        "RF-04 · RN-01/02/03 · Datos sintéticos en modo demo. "
        f"Auto-refresh: 15 s · Última carga: {datetime.utcnow().strftime('%H:%M:%S UTC')}"
    )


# Colores RN-08 para la leyenda del dashboard
EROSION_CLASSES = [
    ("#22c55e", "Leve",     "< 10 t/ha/año"),
    ("#eab308", "Moderada", "10–50 t/ha/año"),
    ("#f97316", "Severa",   "50–200 t/ha/año"),
    ("#ef4444", "Crítica",  "> 200 t/ha/año"),
]


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA MAPA — Cuenca alta del Chili + Factor LS + Erosión RUSLE
# ═══════════════════════════════════════════════════════════════════════════════
with tab_mapa:
    try:
        import folium
        from streamlit_folium import st_folium
        _folium_ok = True
    except ImportError:
        _folium_ok = False

    if not _folium_ok:
        st.error("Paquete `folium` / `streamlit-folium` no disponible en este entorno.")
        st.stop()

    tab_header(
        "🗺️ Mapa — Riesgo erosivo y sensores IoT",
        "Distribución espacial del riesgo en la cuenca alta del Chili: "
        "factor LS (pendiente-longitud), erosión RUSLE y ubicación de sensores en tiempo real.",
    )
    st.subheader("Cuenca alta del Chili — Mapa de riesgo erosivo (RUSLE)", anchor=False)

    col_map, col_legend = st.columns([3, 1])

    with col_legend:
        st.markdown("**Capas disponibles**")

        raster_info    = fetch_raster_info("ls_factor")
        erosion_info   = fetch_raster_info("erosion_rusle")

        # ── Factor LS ─────────────────────────────────────────────────────────
        if raster_info:
            stats = raster_info.get("stats", {})
            st.success("Factor LS disponible")
            st.markdown(
                f"- Generado: `{raster_info.get('generated_at','?')[:10]}`\n"
                f"- Celda: `{raster_info.get('cell_size_m','?')} m`\n"
                f"- LS medio: `{stats.get('mean', 0):.2f}`\n"
                f"- LS p95: `{stats.get('p95', 0):.2f}`"
            )
        else:
            st.info(
                "Factor LS no disponible.\n\n"
                "```\ndocker compose run --rm rusle \\\n"
                "  python -m src.cli ls-factor \\\n"
                "  --synthetic\n```"
            )

        st.markdown("**Leyenda LS**")
        st.markdown(
            '<div style="background:linear-gradient(to right,#1a9850,#ffffbf,#d73027);'
            'height:14px;border-radius:3px;margin:4px 0"></div>'
            '<div style="display:flex;justify-content:space-between;font-size:0.7rem">'
            '<span>Bajo</span><span>Alto</span></div>',
            unsafe_allow_html=True,
        )

        st.markdown("---")

        # ── Erosión RUSLE ─────────────────────────────────────────────────────
        if erosion_info:
            stats_e = erosion_info.get("stats", {})
            pct_above = stats_e.get("pct_above_threshold_10", 0)
            st.success("Erosión RUSLE disponible")
            st.markdown(
                f"- Generado: `{erosion_info.get('generated_at','?')[:10]}`\n"
                f"- A medio: `{stats_e.get('mean_t_ha_yr', 0):.1f} t/ha/año`\n"
                f"- A p90: `{stats_e.get('p90_t_ha_yr', 0):.1f} t/ha/año`\n"
                f"- > umbral sostenible: `{pct_above:.1f}%`"
            )
        else:
            st.info(
                "Erosión RUSLE no disponible.\n\n"
                "```\ndocker compose run --rm rusle \\\n"
                "  python -m src.cli rusle \\\n"
                "  --synthetic\n```"
            )

        st.markdown("**Leyenda erosión (RN-08)**")
        for color, label, rango in EROSION_CLASSES:
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:6px;margin:2px 0">'
                f'<div style="width:14px;height:14px;background:{color};'
                f'border-radius:3px;flex-shrink:0"></div>'
                f'<span style="font-size:0.78rem"><b>{label}</b> {rango}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        st.markdown(
            '<div style="font-size:0.68rem;color:#64748b;margin-top:4px">'
            'Umbral sostenible: 10 t/ha/año (RN-08)</div>',
            unsafe_allow_html=True,
        )

        st.markdown("---")
        st.markdown("**Sensores**")
        for sid, rec in latest_sensor.items():
            if sid in SENSOR_GEO:
                level = rec["alert_level"]
                icon = ALERT_ICONS.get(level, "")
                label = SENSOR_GEO[sid]["label"]
                st.markdown(f"{icon} {label}")

    with col_map:
        CENTER_LAT = -15.90
        CENTER_LON = -71.45
        ZOOM = 9

        m = folium.Map(
            location=[CENTER_LAT, CENTER_LON],
            zoom_start=ZOOM,
            tiles="CartoDB dark_matter",
        )

        # ── Capa LS ───────────────────────────────────────────────────────────
        if raster_info:
            b = raster_info["bounds"]
            folium.raster_layers.ImageOverlay(
                image=f"{API_EXTERNAL_URL}/rasters/ls_factor/preview.png",
                bounds=[[b["south"], b["west"]], [b["north"], b["east"]]],
                opacity=0.55,
                name="Factor LS",
                cross_origin=False,
            ).add_to(m)

        # ── Capa Erosión RUSLE (RN-08) ────────────────────────────────────────
        if erosion_info:
            b = erosion_info["bounds"]
            stats_e = erosion_info.get("stats", {})
            pct = stats_e.get("pct_above_threshold_10", 0)
            popup_erosion = (
                f"<b>Erosión RUSLE A = R×K×LS×C×P</b><br>"
                f"Media: {stats_e.get('mean_t_ha_yr', 0):.1f} t/ha/año<br>"
                f"Área > 10 t/ha/año: {pct:.1f}%<br>"
                f"<small>Clasificación RN-08</small>"
            )
            folium.raster_layers.ImageOverlay(
                image=f"{API_EXTERNAL_URL}/rasters/erosion_rusle/preview.png",
                bounds=[[b["south"], b["west"]], [b["north"], b["east"]]],
                opacity=0.70,
                name="Erosión RUSLE (RN-08)",
                cross_origin=False,
            ).add_to(m)
            # Marcador informativo en el centroide del área de estudio
            folium.Marker(
                location=[-15.85, -71.5],
                popup=folium.Popup(popup_erosion, max_width=240),
                icon=folium.Icon(color="red", icon="exclamation-triangle", prefix="fa"),
                tooltip="Estadísticas de erosión RUSLE",
            ).add_to(m)

        # ── Puntos de referencia ──────────────────────────────────────────────
        folium.Marker(
            location=[-16.321, -71.617],
            popup=folium.Popup(
                "<b>Bocatoma Aguada Blanca</b><br>Punto de captación del sistema",
                max_width=200,
            ),
            icon=folium.Icon(color="blue", icon="tint", prefix="fa"),
        ).add_to(m)

        folium.Marker(
            location=[-16.35, -71.60],
            popup=folium.Popup("<b>Embalse Aguada Blanca</b>", max_width=200),
            icon=folium.Icon(color="cadetblue", icon="water", prefix="fa"),
        ).add_to(m)

        # ── Sensores IoT ──────────────────────────────────────────────────────
        for sensor_id, geo in SENSOR_GEO.items():
            rec = latest_sensor.get(sensor_id)
            level = rec["alert_level"] if rec else "VERDE"
            value = rec["value"] if rec else None
            unit = rec["unit"] if rec else ""
            fcolor = ALERT_FOLIUM_COLORS.get(level, "green")

            val_str = f"<br><b>{value:.1f} {unit}</b> — {level}" if value is not None else ""
            popup_html = f"<b>{geo['label']}</b>{val_str}<br><small>{sensor_id}</small>"

            folium.CircleMarker(
                location=[geo["lat"], geo["lon"]],
                radius=10,
                color=fcolor,
                fill=True,
                fill_color=fcolor,
                fill_opacity=0.8,
                popup=folium.Popup(popup_html, max_width=220),
                tooltip=geo["label"],
            ).add_to(m)

        # ── Área de estudio ───────────────────────────────────────────────────
        folium.Rectangle(
            bounds=[[-16.4, -72.0], [-15.3, -71.0]],
            color="#38bdf8",
            weight=1.5,
            fill=False,
            dash_array="8 4",
            tooltip="Área de estudio — Cuenca alta del Chili",
        ).add_to(m)

        folium.LayerControl().add_to(m)

        st_folium(m, width=None, height=520, returned_objects=[])

    source_footer(
        "RF-05/RF-12 · RN-08 · Factores RUSLE (demo sintético). "
        "Producción: DEM ALOS PALSAR 12.5m, K de SoilGrids, C de Sentinel-2 L2A (RN-16). "
        "Umbral sostenible 10 t/ha/año · Clasificación §3.2 DT v4."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA SWAT+ — Caudal y sedimento simulado (RF-06, RF-07)
# ═══════════════════════════════════════════════════════════════════════════════

# Colores por subcuenca para las series temporales
SUBBASIN_COLORS = ["#38bdf8", "#a78bfa", "#34d399", "#fb923c", "#f472b6"]

with tab_swat:
    tab_header(
        "🌊 SWAT+ — Simulación hidrosedimentológica",
        "Producción y transporte de sedimentos por subcuenca (RF-06/RF-07): "
        "caudal m³/s, sedimento t/ha, precipitación mm/día. "
        "Datos sintéticos en modo demo — cargar con SWAT+ rev 60.5.7 para producción.",
    )
    st.subheader("SWAT+ · Simulación hidrológica — Cuenca Alta del Chili", anchor=False)

    # ── Cargar datos ──────────────────────────────────────────────────────────
    swat_runs  = fetch_swat_runs()
    swat_recs  = fetch_swat_outputs()

    if not swat_recs:
        st.info(
            "No hay outputs SWAT+ en la DB todavía.\n\n"
            "**Para cargar datos de demo (sin proyecto SWAT+ real):**\n"
            "```bash\n"
            "# 1. Generar outputs sintéticos\n"
            "docker compose --profile swat run --rm swat-plus \\\n"
            "  generate-synthetic --start 2021-01-01 --end 2023-12-31\n\n"
            "# 2. Importar a la DB\n"
            "docker compose --profile swat run --rm swat-plus \\\n"
            "  import-db --output-dir /data/outputs \\\n"
            "  --run-name demo_2021_2023 --synthetic\n"
            "```\n\n"
            "**Con proyecto SWAT+ real:**\n"
            "Ver `docs/methodology/swat-calibration.md`"
        )
    else:
        df_swat = pd.DataFrame(swat_recs)
        df_swat["fecha"] = pd.to_datetime(df_swat["fecha"])

        # ── Controles ─────────────────────────────────────────────────────────
        col_ctrl1, col_ctrl2, col_ctrl3 = st.columns([2, 2, 1])
        with col_ctrl1:
            run_options = {r["run_name"]: r["run_id"] for r in swat_runs} if swat_runs else {}
            if run_options:
                selected_run_name = st.selectbox("Run", list(run_options.keys()))
            else:
                selected_run_name = None

        with col_ctrl2:
            subbasins = sorted(df_swat["subbasin_name"].unique())
            sel_subbasins = st.multiselect("Subcuencas", subbasins, default=subbasins[:2])
            if not sel_subbasins:
                sel_subbasins = subbasins[:1]

        with col_ctrl3:
            variable = st.selectbox("Variable", ["Sedimento (t/ha)", "Caudal (m³/s)", "Precip (mm)"])

        var_col = {
            "Sedimento (t/ha)":  "sed_simulado",
            "Caudal (m³/s)":     "q_simulado",
            "Precip (mm)":       "precip_mm",
        }[variable]

        # ── KPIs de resumen ───────────────────────────────────────────────────
        df_outlet = df_swat[df_swat["subbasin_name"] == "Bocatoma_Outlet"]
        kpi1, kpi2, kpi3, kpi4 = st.columns(4)
        with kpi1:
            sed_annual = float(df_outlet["sed_simulado"].sum()) if not df_outlet.empty else 0.0
            st.metric("Sedimento acum. (outlet)", f"{sed_annual:.1f} t/ha",
                      help="Suma del período simulado — subcuenca Bocatoma")
        with kpi2:
            q_mean = float(df_outlet["q_simulado"].mean()) if not df_outlet.empty else 0.0
            st.metric("Q medio (outlet)", f"{q_mean:.3f} m³/s",
                      help="Caudal medio simulado en la bocatoma")
        with kpi3:
            precip_total = float(df_swat["precip_mm"].mean()) if "precip_mm" in df_swat else 0.0
            st.metric("Precip media", f"{precip_total:.1f} mm/día")
        with kpi4:
            n_days = df_swat["fecha"].nunique()
            is_syn = df_outlet["is_synthetic"].any() if "is_synthetic" in df_outlet.columns else False
            syn_badge = " *(sintético)*" if is_syn else ""
            st.metric("Días simulados", f"{n_days:,}{syn_badge}")

        st.markdown("---")

        # ── Serie temporal ────────────────────────────────────────────────────
        df_filt = df_swat[df_swat["subbasin_name"].isin(sel_subbasins)].copy()

        if df_filt.empty:
            st.warning("No hay datos para las subcuencas seleccionadas.")
        else:
            # Suavizado semanal para legibilidad
            fig = go.Figure()

            for i, subname in enumerate(sel_subbasins):
                sub_df = df_filt[df_filt["subbasin_name"] == subname].sort_values("fecha")
                color = SUBBASIN_COLORS[i % len(SUBBASIN_COLORS)]

                # Media móvil 7 días para visualización
                sub_df["smooth"] = sub_df[var_col].rolling(7, min_periods=1).mean()

                fig.add_trace(go.Scatter(
                    x=sub_df["fecha"],
                    y=sub_df["smooth"],
                    name=subname,
                    line=dict(color=color, width=1.5),
                    hovertemplate=(
                        f"<b>{subname}</b><br>"
                        f"{variable}: %{{y:.4f}}<br>"
                        "Fecha: %{x|%Y-%m-%d}<extra></extra>"
                    ),
                ))

            # Umbral RN-08 si se muestra sedimento
            if var_col == "sed_simulado":
                threshold_daily = 10.0 / 365  # 10 t/ha/año → t/ha/día
                fig.add_hline(
                    y=threshold_daily,
                    line_dash="dash", line_color=ALERT_COLORS["ROJO"],
                    annotation_text=f"Umbral sostenible RN-08 (10 t/ha/año ≈ {threshold_daily:.4f} t/ha/día)",
                    annotation_position="top left",
                    annotation_font_color=ALERT_COLORS["ROJO"],
                )

            y_label = variable
            fig.update_layout(
                template="plotly_dark",
                paper_bgcolor="#0f172a",
                plot_bgcolor="#1e293b",
                height=380,
                margin=dict(l=60, r=20, t=20, b=40),
                yaxis_title=y_label,
                xaxis_title="",
                legend=dict(bgcolor="#1e293b", bordercolor="#334155"),
                yaxis=dict(gridcolor="#334155"),
                xaxis=dict(gridcolor="#334155"),
            )
            st.plotly_chart(fig, use_container_width=True)

        # ── Distribución anual por subcuenca ──────────────────────────────────
        st.subheader("Producción anual de sedimentos por subcuenca", anchor=False)
        df_swat["año"] = df_swat["fecha"].dt.year
        annual = (
            df_swat.groupby(["año", "subbasin_name"])["sed_simulado"]
            .sum()
            .reset_index()
            .rename(columns={"sed_simulado": "sed_anual_tha"})
        )

        if not annual.empty:
            fig_bar = go.Figure()
            for i, subname in enumerate(annual["subbasin_name"].unique()):
                sub = annual[annual["subbasin_name"] == subname]
                color = SUBBASIN_COLORS[i % len(SUBBASIN_COLORS)]
                fig_bar.add_trace(go.Bar(
                    name=subname,
                    x=sub["año"].astype(str),
                    y=sub["sed_anual_tha"].round(2),
                    marker_color=color,
                    hovertemplate=f"<b>{subname}</b><br>%{{y:.2f}} t/ha<extra></extra>",
                ))
            # Línea umbral 10 t/ha/año (RN-08)
            fig_bar.add_hline(
                y=10.0, line_dash="dash", line_color=ALERT_COLORS["ROJO"],
                annotation_text="10 t/ha/año (RN-08)",
                annotation_font_color=ALERT_COLORS["ROJO"],
            )
            fig_bar.update_layout(
                barmode="group",
                template="plotly_dark",
                paper_bgcolor="#0f172a",
                plot_bgcolor="#1e293b",
                height=300,
                margin=dict(l=60, r=20, t=20, b=40),
                yaxis_title="Sedimento anual (t/ha)",
                yaxis=dict(gridcolor="#334155"),
                xaxis=dict(gridcolor="#334155"),
                legend=dict(bgcolor="#1e293b"),
            )
            st.plotly_chart(fig_bar, use_container_width=True)

        # ── Tabla de últimos datos ────────────────────────────────────────────
        st.subheader("Últimos registros SWAT+", anchor=False)
        df_last = df_swat.sort_values("fecha", ascending=False).head(30)
        if not df_last.empty:
            show_cols = {
                "fecha": "Fecha", "subbasin_name": "Subcuenca",
                "q_simulado": "Q (m³/s)", "sed_simulado": "Sed (t/ha)",
                "precip_mm": "Precip (mm)", "et_mm": "ET (mm)", "sw_mm": "SW (mm)",
            }
            available = {k: v for k, v in show_cols.items() if k in df_last.columns}
            st.dataframe(
                df_last[list(available.keys())].rename(columns=available),
                use_container_width=True, hide_index=True,
            )

    source_footer(
        "RF-06/RF-07 · SWAT+ rev 60.5.7 · Cuenca alta Chili / Subcuenca Sumbay · "
        "Ref: Daneshvar et al. (2021) · Umbral RN-08: 10 t/ha/año · RN-14: sin compuerta de flushing."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA PRONÓSTICO — Modelo A XGBoost (RF-08, RN-09, RN-10, RN-18)
# KPIs: VEAS (Volumen Estimado de Aporte de Sedimentos) y T_arr (Tiempo de Arribo)
# ═══════════════════════════════════════════════════════════════════════════════

_HORIZON_COLORS = {3: "#38bdf8", 7: "#a78bfa", 15: "#34d399"}
_HORIZON_LABELS = {3: "3 días", 7: "7 días", 15: "15 días"}

with tab_fc:
    tab_header(
        "🔮 Pronóstico — Modelo A XGBoost (RF-08)",
        "Predicción de carga de sedimentos a 3, 7 y 15 días con banda de incertidumbre p10–p90 (RN-10). "
        "KPIs: VEAS (volumen estimado) y T_arr (tiempo de arribo). "
        "Todas las predicciones son alternativas potenciales sujetas a evaluación técnica (RN-19).",
    )
    st.subheader("Pronóstico de Sedimentos · Modelo A XGBoost", anchor=False)

    col_ctrl_fc, col_train = st.columns([3, 1])
    with col_ctrl_fc:
        subbasin_fc = st.selectbox(
            "Subcuenca", [1, 2, 3, 4, 5],
            format_func=lambda x: {
                1: "Sumbay_Upper (1)", 2: "Imata_Middle (2)",
                3: "Pillones_West (3)", 4: "Chili_Main (4)",
                5: "Bocatoma_Outlet (5)",
            }[x],
            index=4,
            key="fc_subbasin",
        )
    with col_train:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("⚙ Entrenar Modelo A", key="btn_train", use_container_width=True,
                     help="Dispara entrenamiento XGBoost + log MLflow (~60s en CPU)"):
            with st.spinner("Iniciando entrenamiento en background..."):
                try:
                    r = httpx.post(f"{API_URL}/forecast/train", timeout=10.0)
                    st.success(r.json().get("message", "Entrenamiento iniciado."))
                    fetch_forecast.clear()
                    fetch_model_info.clear()
                except Exception as e:
                    st.error(f"Error: {e}")

    forecast_data = fetch_forecast(subbasin_id=subbasin_fc)
    model_info = fetch_model_info()

    if forecast_data is None:
        st.info(
            "Modelo A no disponible todavía.\n\n"
            "Haz clic en **⚙ Entrenar Modelo A** para entrenar con datos sintéticos "
            "(~60 s en CPU). El resultado se registrará en MLflow automáticamente.\n\n"
            "Para producción: cargar datos SWAT+ reales y ejecutar desde:\n"
            "```bash\n"
            "docker compose run --rm ml-engine \\\n"
            "  python -m src.models.model_a_forecast.train --dsn $DATABASE_URL\n"
            "```"
        )
    else:
        # ── KPIs principales ──────────────────────────────────────────────────
        forecasts = forecast_data.get("forecasts", [])
        veas = forecast_data.get("veas_15d_t", 0.0)
        t_arr = forecast_data.get("t_arr_days")
        fc_date = forecast_data.get("forecast_date", "—")

        col_v1, col_v2, col_v3, col_v4 = st.columns(4)
        with col_v1:
            p50_h3 = next((f["p50"] for f in forecasts if f["horizon_days"] == 3), 0.0)
            st.metric("Sed. +3 días (p50)", f"{p50_h3:.4f} t/ha/d",
                      help="Pronóstico mediano para 3 días (RN-18)")
        with col_v2:
            p50_h15 = next((f["p50"] for f in forecasts if f["horizon_days"] == 15), 0.0)
            st.metric("Sed. +15 días (p50)", f"{p50_h15:.4f} t/ha/d")
        with col_v3:
            st.metric(
                "VEAS 15d",
                f"{veas:,.0f} t",
                help="Volumen Estimado de Aporte de Sedimentos — 15 días (§9.2)",
            )
        with col_v4:
            t_arr_label = f"{t_arr} días" if t_arr is not None else "No supera umbral"
            t_arr_delta = "⚠ Alerta" if t_arr is not None and t_arr <= 7 else None
            st.metric(
                "T_arr",
                t_arr_label,
                delta=t_arr_delta,
                delta_color="inverse",
                help="Tiempo de Arribo: días hasta superar umbral RN-08 (10 t/ha/año) (§9.2)",
            )

        st.markdown("---")

        # ── Gráfico de líneas con banda de confianza p10-p90 ─────────────────
        st.subheader("Pronóstico por horizonte con banda de incertidumbre (RN-10)", anchor=False)

        fig_fc = go.Figure()
        threshold_daily = 10.0 / 365  # RN-08

        # Construir serie de días pronóstico
        horizons_sorted = sorted(forecasts, key=lambda x: x["horizon_days"])
        days = [f["horizon_days"] for f in horizons_sorted]
        p10s = [f["p10"] for f in horizons_sorted]
        p50s = [f["p50"] for f in horizons_sorted]
        p90s = [f["p90"] for f in horizons_sorted]

        # Banda p10–p90 (fill)
        fig_fc.add_trace(go.Scatter(
            x=days + days[::-1],
            y=p90s + p10s[::-1],
            fill="toself",
            fillcolor="rgba(56, 189, 248, 0.15)",
            line=dict(color="rgba(255,255,255,0)"),
            name="Banda p10–p90",
            hoverinfo="skip",
        ))
        # p10 y p90 como líneas punteadas
        fig_fc.add_trace(go.Scatter(
            x=days, y=p10s,
            name="p10", line=dict(color="#38bdf8", dash="dot", width=1),
            hovertemplate="p10: %{y:.5f} t/ha/d<extra></extra>",
        ))
        fig_fc.add_trace(go.Scatter(
            x=days, y=p90s,
            name="p90", line=dict(color="#38bdf8", dash="dot", width=1),
            hovertemplate="p90: %{y:.5f} t/ha/d<extra></extra>",
        ))
        # Pronóstico mediano (p50) como línea principal
        fig_fc.add_trace(go.Scatter(
            x=days, y=p50s,
            name="p50 (pronóstico)",
            mode="lines+markers",
            line=dict(color="#38bdf8", width=2.5),
            marker=dict(size=8, color=[_HORIZON_COLORS[d] for d in days]),
            hovertemplate=(
                "Día +%{x}<br>"
                "p50: %{y:.5f} t/ha/d<extra></extra>"
            ),
        ))
        # Umbral sostenible RN-08
        fig_fc.add_hline(
            y=threshold_daily,
            line_dash="dash", line_color=ALERT_COLORS["ROJO"],
            annotation_text=f"Umbral sostenible RN-08 ({threshold_daily:.4f} t/ha/d)",
            annotation_position="top right",
            annotation_font_color=ALERT_COLORS["ROJO"],
        )

        fig_fc.update_layout(
            template="plotly_dark",
            paper_bgcolor="#0f172a",
            plot_bgcolor="#1e293b",
            height=350,
            margin=dict(l=60, r=20, t=20, b=40),
            xaxis=dict(
                title="Días desde hoy",
                tickvals=days,
                ticktext=[f"+{d}d" for d in days],
                gridcolor="#334155",
            ),
            yaxis=dict(title="Sedimento (t/ha/día)", gridcolor="#334155"),
            legend=dict(bgcolor="#1e293b", bordercolor="#334155"),
        )
        st.plotly_chart(fig_fc, use_container_width=True)

        # ── Tabla de pronóstico numérico ──────────────────────────────────────
        st.subheader("Detalle numérico del pronóstico", anchor=False)
        df_fc_table = pd.DataFrame([
            {
                "Horizonte": f"+{f['horizon_days']} días",
                "p10 (t/ha/d)": f"{f['p10']:.5f}",
                "p50 (t/ha/d)": f"{f['p50']:.5f}",
                "p90 (t/ha/d)": f"{f['p90']:.5f}",
                "Ancho banda": f"{f['p90'] - f['p10']:.5f}",
            }
            for f in horizons_sorted
        ])
        st.dataframe(df_fc_table, use_container_width=True, hide_index=True)
        rn19_sello()

        # ── Metadata y limitaciones del modelo ───────────────────────────────
        with st.expander("ℹ Metadata del Modelo A y limitaciones (leer antes de tomar decisiones)"):
            if model_info:
                col_mi1, col_mi2 = st.columns(2)
                with col_mi1:
                    st.markdown(f"**Versión:** `{model_info.get('version', '—')}`")
                    st.markdown(f"**Features:** {model_info.get('n_features', 0)}")
                    st.markdown(f"**Horizontes:** {model_info.get('horizons', [])}")
                    metrics = model_info.get("metrics", {})
                    if metrics:
                        st.markdown("**Métricas CV (dataset semilla):**")
                        for k, v in metrics.items():
                            st.markdown(f"  - `{k}`: {v:.4f}")
                with col_mi2:
                    st.markdown("**Limitaciones documentadas (sección 7.3):**")
                    for lim in model_info.get("limitations", []):
                        st.markdown(f"  ⚠ {lim}")

            st.warning(forecast_data.get("disclaimer", ""))

        st.markdown(f"*Fecha base del pronóstico: {fc_date} · Subcuenca ID: {subbasin_fc}*")

    source_footer(
        "RF-08 · Modelo A XGBoost · RN-10: bandas p10–p90 · RN-18: horizontes 3/7/15 días · "
        "VEAS y T_arr: KPIs §9.2 DT v4 · RN-19: sello de validación en cada pronóstico."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA RECOMENDACIONES (Motor sección 8 · RF-20 · RF-21 · RN-06/RN-14/RN-19)
# ═══════════════════════════════════════════════════════════════════════════════
_CATEGORY_LABELS = {
    "preventiva": "Preventivas",
    "retencion": "Retención",
    "conduccion": "Conducción",
    "operativa": "Operativas",
    "regulatoria": "Regulatorias",
}
_COST_COLORS = {"bajo": "#22c55e", "medio": "#eab308", "alto": "#ef4444"}
_ZONE_COLORS = {1: "#38bdf8", 2: "#eab308", 3: "#fb923c", 4: "#ef4444"}

with tab_rec:
    tab_header(
        "🧭 Recomendaciones — Motor contextual §8 DT v4",
        "Ficha de Decisión 3 capas: diagnóstico → alternativas priorizadas por score → "
        "recomendación contextual. Score = 40% efectividad + 35% factibilidad + 25% costo (RN-11/RN-12). "
        "Catálogo siempre desde DB (RF-21) · Sin compuerta de flushing (RN-14) · Sello RN-19 en cada alternativa.",
    )
    st.subheader("Motor de Recomendación Contextual (§8)", anchor=False)
    st.caption(
        "Ficha de Decisión con 3 capas: diagnóstico → alternativas priorizadas → "
        "recomendación contextual · RN-06 · RN-14 · RN-19"
    )

    rec_col1, rec_col2 = st.columns([1, 2])

    with rec_col1:
        st.markdown("**Parámetros de entrada (Modelo B)**")
        subbasin_rec = st.number_input(
            "ID Subcuenca", min_value=1, max_value=10, value=5, step=1, key="rec_sub"
        )
        zone_class_sel = st.selectbox(
            "Clase de zona de riesgo (RN-08)",
            options=[1, 2, 3, 4],
            format_func=lambda x: {1: "1 — Leve (<10 t/ha/yr)", 2: "2 — Moderada (10-50)",
                                    3: "3 — Severa (50-200)", 4: "4 — Crítica (>200)"}[x],
            index=2,
            key="rec_zone",
        )
        cause_sel = st.selectbox(
            "Causa dominante (del Modelo B)",
            options=[
                "erosion_laminar", "carcavamiento", "degradacion_cobertura",
                "erodabilidad_suelo", "escorrentia_superficial", "sedimentacion_directa",
            ],
            key="rec_cause",
        )
        top_n_sel = st.slider("N° de alternativas", 3, 15, 8, key="rec_topn")

        btn_auto = st.button("🤖 Clasificar automáticamente (Modelo B)", use_container_width=True)
        if btn_auto:
            with st.spinner("Clasificando con Modelo B…"):
                zone_result = fetch_zone_classify(subbasin_rec)
            if zone_result:
                st.success(
                    f"Modelo B → Clase {zone_result.get('zone_class')} "
                    f"({zone_result.get('zone_label')}) · "
                    f"Causa: {zone_result.get('dominant_cause')} · "
                    f"ISE={zone_result.get('ise_value', 0):.3f}"
                )
            else:
                st.warning("Modelo B no disponible. Usar parámetros manuales.")

        btn_rec = st.button("🧭 Generar Ficha de Decisión", type="primary", use_container_width=True)

    with rec_col2:
        if btn_rec:
            with st.spinner("Consultando catálogo y calculando scores…"):
                ficha = fetch_recommendations(
                    subbasin_id=subbasin_rec,
                    zone_class=zone_class_sel,
                    dominant_cause=cause_sel,
                    top_n=top_n_sel,
                )

            if ficha is None:
                st.error(
                    "Motor de recomendación no disponible. "
                    "Verificar: `docker compose logs recommendation-engine`"
                )
            else:
                # ── Capa 1: Diagnóstico ──────────────────────────────────────
                zone_color = _ZONE_COLORS.get(ficha["zone_class"], "#64748b")
                st.markdown(
                    f'<div style="background:#0f172a;border:1px solid {zone_color};'
                    f'border-radius:8px;padding:0.75rem 1rem;margin-bottom:1rem">'
                    f'<b style="color:{zone_color}">Zona {ficha["zone_class"]} — '
                    f'{ficha["zone_label"]}</b> &nbsp;|&nbsp; '
                    f'Causa: <code>{ficha["dominant_cause"]}</code>'
                    + (f' &nbsp;|&nbsp; ISE = {ficha["ise_value"]:.3f}'
                       if ficha.get("ise_value") is not None else "")
                    + f'</div>',
                    unsafe_allow_html=True,
                )

                # ── Capa 2: Alternativas priorizadas ─────────────────────────
                recs = ficha.get("recommendations", [])
                if not recs:
                    st.warning("No se encontraron alternativas para esta zona y causa.")
                else:
                    st.markdown(f"**{len(recs)} alternativas priorizadas** (score §8.4: 40% efectividad + 35% factibilidad + 25% costo)")

                    for item in recs:
                        cost_col = _COST_COLORS.get(item["cost_level"], "#94a3b8")
                        with st.expander(
                            f"#{item['rank']} · {item['name']} "
                            f"(score={item['composite_score']:.3f})",
                            expanded=(item["rank"] == 1),
                        ):
                            c1, c2, c3 = st.columns(3)
                            c1.metric("Efectividad", f"{item['effectiveness_score']:.0%}")
                            c2.metric("Factibilidad", f"{item['feasibility_score']:.0%}")
                            c3.metric("Costo", item["cost_level"].upper(),
                                     delta=None,
                                     delta_color="off")
                            if item.get("cost_usd_km2"):
                                st.markdown(f"**Costo estimado:** ${item['cost_usd_km2']:,.0f} USD/km²")
                            st.markdown(
                                f"**Impl.:** {item['implementation_months']} meses · "
                                f"**Permanencia:** {item['permanence_years']} años"
                            )
                            if item.get("description"):
                                st.markdown(item["description"])
                            if item.get("cobenefits"):
                                st.markdown(f"**Co-beneficios:** {', '.join(item['cobenefits'])}")
                            if item.get("source_ref"):
                                st.caption(f"Fuente: {item['source_ref']}")
                            # RN-19: sello obligatorio
                            st.markdown(
                                f'<div style="background:#1e293b;color:#94a3b8;'
                                f'font-size:0.72rem;padding:4px 8px;border-radius:4px;'
                                f'margin-top:6px">⚠ {item["validation_sello"]}</div>',
                                unsafe_allow_html=True,
                            )

                # ── Capa 3: Recomendación contextual ─────────────────────────
                st.markdown("**Recomendación contextual (Capa 3):**")
                st.info(ficha.get("top_recommendation_rationale", "—"))

                # ── Horizontes del Plan (RN-18) ───────────────────────────────
                if recs:
                    st.divider()
                    st.markdown("#### 🕐 Horizontes del Plan (RN-18)")
                    st.caption(
                        "Las alternativas se clasifican por tiempo de implementación: "
                        "**Inmediato** (≤1 mes) · **Ventana Seca** (1–12 meses) · "
                        "**Cuenca** (>12 meses, estratégico)"
                    )

                    inmediato = [r for r in recs if r.get("implementation_months", 99) <= 1]
                    ventana   = [r for r in recs if 1 < r.get("implementation_months", 99) <= 12]
                    cuenca    = [r for r in recs if r.get("implementation_months", 99) > 12]

                    h_col1, h_col2, h_col3 = st.columns(3)

                    def _render_horizon_col(container, title: str, color: str,
                                            items: list, icon: str) -> None:
                        with container:
                            st.markdown(
                                f'<div style="background:#0f172a;border:1px solid {color};'
                                f'border-radius:8px;padding:0.5rem 0.75rem;margin-bottom:0.5rem;'
                                f'text-align:center">'
                                f'<b style="color:{color}">{icon} {title}</b></div>',
                                unsafe_allow_html=True,
                            )
                            if not items:
                                st.caption("Sin alternativas en este horizonte")
                                return
                            for it in items:
                                sello = it.get("validation_sello",
                                               "alternativa potencial sujeta a evaluación técnica")
                                st.markdown(
                                    f'<div style="background:#1e293b;border-left:3px solid {color};'
                                    f'border-radius:4px;padding:6px 10px;margin-bottom:6px">'
                                    f'<b>#{it["rank"]} {it["name"]}</b><br>'
                                    f'<span style="font-size:0.8rem;color:#94a3b8">'
                                    f'{it["implementation_months"]}m · {it["cost_level"]} · '
                                    f'eff={it["effectiveness_score"]:.0%}</span><br>'
                                    f'<span style="font-size:0.7rem;color:#475569">⚠ {sello}</span>'
                                    f'</div>',
                                    unsafe_allow_html=True,
                                )

                    _render_horizon_col(h_col1, "Inmediato", "#22c55e",
                                        inmediato, "⚡")
                    _render_horizon_col(h_col2, "Ventana Seca", "#f59e0b",
                                        ventana, "📅")
                    _render_horizon_col(h_col3, "Cuenca (largo plazo)", "#60a5fa",
                                        cuenca, "🏔")

                    st.markdown(
                        '<div style="color:#475569;font-size:0.7rem;margin-top:0.25rem">'
                        'RN-18 · Tres horizontes temporales del plan de intervención. '
                        'RN-19: todas son alternativas potenciales sujetas a evaluación técnica.'
                        '</div>',
                        unsafe_allow_html=True,
                    )

                # Trazabilidad
                st.caption(
                    f"Catálogo hash: `{ficha.get('catalog_hash', '—')}` · "
                    f"Modelo B: `{ficha.get('model_b_version', '—')}` · "
                    f"Ficha ID: `{ficha.get('sheet_id', '—')}` · "
                    f"Creado: {ficha.get('created_at', '—')[:19]}"
                )

                # RN-19 footer
                st.markdown(
                    '<div style="color:#475569;font-size:0.73rem;margin-top:0.5rem">'
                    '⚠ Todas las alternativas son "alternativas potenciales sujetas a '
                    'evaluación técnica" (RN-19). No sustituyen a un estudio de ingeniería.'
                    '</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("Configura los parámetros a la izquierda y pulsa **Generar Ficha de Decisión**.")

    # ── Catálogo completo ──────────────────────────────────────────────────────
    with st.expander("📋 Catálogo completo de soluciones (RF-21)"):
        cat_filter = st.selectbox(
            "Filtrar por categoría",
            options=["Todas"] + list(_CATEGORY_LABELS.keys()),
            format_func=lambda x: "Todas las categorías" if x == "Todas" else _CATEGORY_LABELS.get(x, x),
            key="cat_filter",
        )
        catalog = fetch_catalog(category=(cat_filter if cat_filter != "Todas" else None))
        if catalog:
            df_cat = pd.DataFrame([
                {
                    "Código": s["code"],
                    "Nombre": s["name"],
                    "Categoría": s["category"],
                    "Efectividad": f"{s['effectiveness_score']:.0%}",
                    "Factibilidad": f"{s['feasibility_score']:.0%}",
                    "Costo": s["cost_level"],
                    "Impl. (meses)": s["implementation_months"],
                    "Permanencia (años)": s["permanence_years"],
                }
                for s in catalog
            ])
            st.dataframe(df_cat, use_container_width=True, hide_index=True)
            st.caption(f"{len(catalog)} soluciones activas · La compuerta de flushing nunca aparece (RN-14)")
        else:
            st.warning(
                "Catálogo vacío o motor no disponible. "
                "Ejecutar: `./scripts/seed-catalog.sh`"
            )

    source_footer(
        "RF-20/RF-21 · Motor determinista §8.4 · Score = 40% eff + 35% feas + 25% costo · "
        "Desempate por menor costo (RN-12) · Catálogo en DB (RF-21) · RN-14 · RN-19."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA SIMULAR ESCENARIO (§6: Escenarios A/B/C/D)
# ═══════════════════════════════════════════════════════════════════════════════
_SCENARIO_COLORS = {"A": "#38bdf8", "B": "#fb923c", "C": "#ef4444", "D": "#a78bfa"}
_ALERT_BG_SIM = {"VERDE": "#052e16", "AMARILLO": "#422006", "ROJO": "#450a0a"}
_ALERT_BORDER_SIM = {"VERDE": "#166534", "AMARILLO": "#92400e", "ROJO": "#991b1b"}

def _render_sheet_result(result: dict) -> None:
    """Renderiza el resultado de un escenario: Ficha de Decisión completa."""
    if "error" in result:
        st.warning(f"⚠ {result['error']}")
        return

    alert = result.get("alert_level", "VERDE")
    bg = _ALERT_BG_SIM.get(alert, "#0f172a")
    border = _ALERT_BORDER_SIM.get(alert, "#334155")
    alert_icons = {"VERDE": "🟢", "AMARILLO": "🟡", "ROJO": "🔴"}

    st.markdown(
        f'<div style="background:{bg};border:2px solid {border};border-radius:8px;'
        f'padding:0.75rem 1rem;margin-bottom:1rem">'
        f'{alert_icons.get(alert,"●")} <b style="font-size:1.1rem">Alerta {alert}</b> · '
        f'Escenario <b>{result.get("scenario","?")}</b> disparado'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.caption(result.get("trigger_summary", ""))

    l1 = result.get("layer1", {})
    if l1:
        c1, c2, c3 = st.columns(3)
        c1.metric("Zona de riesgo", f'{l1.get("zone_class","?")} — {l1.get("zone_label","?")}')
        c2.metric("Causa dominante", l1.get("dominant_cause", "—"))
        ise = l1.get("ise_value")
        c3.metric("ISE", f"{ise:.3f}" if ise is not None else "—")

    top = result.get("top_recommendation")
    if top:
        st.markdown("**Recomendación top-1 (Capa 3):**")
        st.success(
            f"**#{top.get('rank',1)} · {top.get('name','—')}** "
            f"(código `{top.get('code','—')}` · score={top.get('composite_score',0):.3f})"
        )
        st.markdown(
            f'<div style="color:#94a3b8;font-size:0.72rem;margin-top:4px">'
            f'⚠ {top.get("validation_sello","alternativa potencial sujeta a evaluación técnica")}'
            f'</div>',
            unsafe_allow_html=True,
        )

    ids = []
    if result.get("sheet_id"):
        ids.append(f"Ficha: `{result['sheet_id'][:8]}…`")
    if result.get("event_id"):
        ids.append(f"Evento: `{result['event_id'][:8]}…`")
    if ids:
        st.caption(" · ".join(ids))


with tab_sim:
    tab_header(
        "🚨 Simular Escenario — Casos de uso §6 DT v4",
        "Cada escenario dispara el motor de recomendación end-to-end y genera una Ficha de Decisión. "
        "A: caída NDVI · B: velocidad SWAT crítica · C: pronóstico > umbral · "
        "D: registro de intervención + medición de efectividad (RF-22/RF-23).",
    )
    st.subheader("Simulador de Escenarios A/B/C/D (§6)", anchor=False)
    st.caption(
        "Cada escenario genera automáticamente la Ficha de Decisión completa "
        "a través del Motor de Recomendación. RN-06: requiere Modelo B previo."
    )

    # Mapa estático de subcuencas con niveles de riesgo demo
    with st.expander("🗺 Mapa de zonas de riesgo (subcuencas demo)", expanded=True):
        import folium  # type: ignore
        from streamlit_folium import st_folium  # type: ignore

        _SUBBASIN_DEMO = [
            {"id": 1, "name": "Sumbay_Alta",    "lat": -15.35, "lon": -71.38, "zone": 3, "label": "Severa"},
            {"id": 2, "name": "Sumbay_Media",   "lat": -15.52, "lon": -71.45, "zone": 2, "label": "Moderada"},
            {"id": 3, "name": "Imata_Oeste",    "lat": -15.68, "lon": -71.58, "zone": 4, "label": "Crítica"},
            {"id": 4, "name": "Salinas",         "lat": -15.80, "lon": -71.35, "zone": 2, "label": "Moderada"},
            {"id": 5, "name": "Bocatoma_Outlet", "lat": -16.10, "lon": -71.55, "zone": 1, "label": "Leve"},
        ]
        _ZONE_FOLIUM = {1: "green", 2: "orange", 3: "red", 4: "darkred"}

        m = folium.Map(location=[-15.7, -71.5], zoom_start=8, tiles="CartoDB dark_matter")
        for sb in _SUBBASIN_DEMO:
            folium.CircleMarker(
                location=[sb["lat"], sb["lon"]],
                radius=16 + sb["zone"] * 3,
                color=_ZONE_FOLIUM[sb["zone"]],
                fill=True,
                fill_opacity=0.7,
                popup=folium.Popup(
                    f"<b>{sb['name']}</b><br>Zona {sb['zone']} — {sb['label']}<br>"
                    f"(ID={sb['id']})",
                    max_width=200,
                ),
                tooltip=f"{sb['name']} · Zona {sb['zone']} ({sb['label']})",
            ).add_to(m)
        st_folium(m, height=320, use_container_width=True, returned_objects=[])

    st.divider()

    # ── Selector de escenario ──────────────────────────────────────────────────
    scen_sel = st.radio(
        "Seleccionar escenario",
        ["A — Caída de NDVI", "B — Velocidad SWAT crítica",
         "C — Predicción Modelo A > umbral", "D — Registro + medición efectividad"],
        horizontal=True,
        key="scenario_radio",
    )
    scen_letter = scen_sel[0]

    st.divider()

    # ── ESCENARIO A ────────────────────────────────────────────────────────────
    if scen_letter == "A":
        st.markdown(
            f'<b style="color:{_SCENARIO_COLORS["A"]}">Escenario A</b> · '
            'Detección de caída de NDVI ≥ 15% → reclasificación → Ficha de Decisión',
            unsafe_allow_html=True,
        )
        col_a1, col_a2 = st.columns(2)
        with col_a1:
            sub_a = st.selectbox("Subcuenca", [1, 2, 3, 4, 5],
                                 format_func=lambda x: {1:"Sumbay_Alta",2:"Sumbay_Media",
                                   3:"Imata_Oeste",4:"Salinas",5:"Bocatoma_Outlet"}[x],
                                 key="a_sub")
            ndvi_before = st.slider("NDVI antes", 0.0, 1.0, 0.42, 0.01, key="a_ndvi_b")
            ndvi_after  = st.slider("NDVI después", 0.0, 1.0, 0.21, 0.01, key="a_ndvi_a")
        with col_a2:
            slope_a = st.slider("Pendiente media (%)", 5.0, 60.0, 30.0, 1.0, key="a_slope")
            triggered_a = st.selectbox("Disparado por", ["automatic", "manual"], key="a_trig")

        delta_a = ndvi_before - ndvi_after
        st.markdown(f"**Δ NDVI = {delta_a:.3f}** (umbral crítico: 0.15)")
        if delta_a >= 0.15:
            st.success("✓ Supera el umbral — se activará el Escenario A")
        else:
            st.warning(f"✗ Delta insuficiente ({delta_a:.3f} < 0.15)")

        if st.button("🚀 Disparar Escenario A", type="primary", key="btn_a"):
            with st.spinner("Disparando escenario A…"):
                result = trigger_scenario("a", {
                    "subbasin_id": sub_a,
                    "ndvi_before": ndvi_before,
                    "ndvi_after": ndvi_after,
                    "slope_mean_pct": slope_a,
                    "triggered_by": triggered_a,
                })
            if result:
                _render_sheet_result(result)

    # ── ESCENARIO B ────────────────────────────────────────────────────────────
    elif scen_letter == "B":
        st.markdown(
            f'<b style="color:{_SCENARIO_COLORS["B"]}">Escenario B</b> · '
            'Velocidad de canal SWAT > 1.5 m/s → carcavamiento → Ficha de Decisión',
            unsafe_allow_html=True,
        )
        col_b1, col_b2 = st.columns(2)
        with col_b1:
            sub_b = st.selectbox("Subcuenca", [1, 2, 3, 4, 5], key="b_sub",
                                 format_func=lambda x: {1:"Sumbay_Alta",2:"Sumbay_Media",
                                   3:"Imata_Oeste",4:"Salinas",5:"Bocatoma_Outlet"}[x])
            vel_b = st.slider("Velocidad de canal (m/s)", 0.5, 4.0, 2.1, 0.1, key="b_vel")
            q_b   = st.slider("Caudal (m³/s)", 1.0, 50.0, 12.0, 0.5, key="b_q")
        with col_b2:
            slope_b   = st.slider("Pendiente media (%)", 5.0, 60.0, 32.0, 1.0, key="b_slope")
            sed_b     = st.slider("Sedimento anual estimado (t/ha/año)", 5.0, 300.0, 55.0, 5.0, key="b_sed")

        if vel_b >= 1.5:
            st.success(f"✓ Velocidad {vel_b:.1f} m/s ≥ 1.5 m/s — se activará el Escenario B")
        else:
            st.warning(f"✗ Velocidad {vel_b:.1f} m/s < 1.5 m/s — umbral no superado")

        if st.button("🚀 Disparar Escenario B", type="primary", key="btn_b"):
            with st.spinner("Disparando escenario B…"):
                result = trigger_scenario("b", {
                    "subbasin_id": sub_b,
                    "channel_velocity_ms": vel_b,
                    "discharge_m3s": q_b,
                    "slope_mean_pct": slope_b,
                    "sed_annual_tha": sed_b,
                })
            if result:
                _render_sheet_result(result)

    # ── ESCENARIO C ────────────────────────────────────────────────────────────
    elif scen_letter == "C":
        st.markdown(
            f'<b style="color:{_SCENARIO_COLORS["C"]}">Escenario C</b> · '
            'Modelo A predice sedimentos > 10 t/ha/año en 7 días → escalamiento RN-03',
            unsafe_allow_html=True,
        )
        _THR_DAILY = 10.0 / 365.0
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            sub_c = st.selectbox("Subcuenca", [1, 2, 3, 4, 5], key="c_sub",
                                 format_func=lambda x: {1:"Sumbay_Alta",2:"Sumbay_Media",
                                   3:"Imata_Oeste",4:"Salinas",5:"Bocatoma_Outlet"}[x])
            fc_7d = st.number_input(
                "Pronóstico p50 a 7 días (t/ha/día)", 0.0, 0.5,
                value=round(_THR_DAILY * 2.5, 6), format="%.6f", key="c_fc"
            )
            fc_p90 = st.number_input(
                "Pronóstico p90 a 7 días (t/ha/día)", 0.0, 1.0,
                value=round(_THR_DAILY * 3.8, 6), format="%.6f", key="c_p90"
            )
        with col_c2:
            ndvi_c  = st.slider("NDVI medio", 0.0, 1.0, 0.16, 0.01, key="c_ndvi")
            slope_c = st.slider("Pendiente media (%)", 5.0, 60.0, 28.0, 1.0, key="c_slope")

        if fc_7d > _THR_DAILY:
            st.error(
                f"⚠ Pronóstico {fc_7d:.5f} t/ha/día = "
                f"{fc_7d*365:.1f} t/ha/año "
                f"({fc_7d/_THR_DAILY:.1f}× el umbral) → ALERTA ROJO potencial (RN-03)"
            )
        else:
            st.info(f"Pronóstico {fc_7d:.5f} t/ha/día ≤ umbral {_THR_DAILY:.5f}")

        if st.button("🚀 Disparar Escenario C", type="primary", key="btn_c"):
            with st.spinner("Disparando escenario C…"):
                result = trigger_scenario("c", {
                    "subbasin_id": sub_c,
                    "forecast_7d_tha": fc_7d,
                    "forecast_p90_7d_tha": fc_p90,
                    "ndvi_mean": ndvi_c,
                    "slope_mean_pct": slope_c,
                })
            if result:
                _render_sheet_result(result)

    # ── ESCENARIO D ────────────────────────────────────────────────────────────
    else:
        st.markdown(
            f'<b style="color:{_SCENARIO_COLORS["D"]}">Escenario D</b> · '
            'Registro de intervención + medición de efectividad → actualización del catálogo (RF-22, RF-23)',
            unsafe_allow_html=True,
        )

        # Obtener catálogo para el selectbox
        catalog_d = fetch_catalog()
        sol_codes = [s["code"] for s in catalog_d] if catalog_d else ["PREV-001"]
        sol_names = {s["code"]: s["name"] for s in catalog_d} if catalog_d else {}

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            sub_d = st.selectbox("Subcuenca", [1, 2, 3, 4, 5], key="d_sub",
                                 format_func=lambda x: {1:"Sumbay_Alta",2:"Sumbay_Media",
                                   3:"Imata_Oeste",4:"Salinas",5:"Bocatoma_Outlet"}[x])
            sol_code_d = st.selectbox(
                "Solución a ejecutar",
                sol_codes,
                format_func=lambda c: f"{c} — {sol_names.get(c, '')}",
                key="d_sol",
            )
            zone_d = st.selectbox(
                "Clase de zona (Modelo B)",
                [1, 2, 3, 4],
                format_func=lambda x: {1:"1-Leve",2:"2-Moderada",3:"3-Severa",4:"4-Crítica"}[x],
                index=2,
                key="d_zone",
            )
            cause_d = st.selectbox(
                "Causa dominante (Modelo B)",
                ["erosion_laminar","carcavamiento","degradacion_cobertura",
                 "erodabilidad_suelo","escorrentia_superficial"],
                key="d_cause",
            )
        with col_d2:
            simulate_post = st.checkbox("Simular medición de efectividad post-intervención", value=True, key="d_sim")
            if simulate_post:
                post_sed_d = st.slider(
                    "Sedimentación post-intervención (t/ha/año)",
                    0.0, 200.0, 18.0, 1.0, key="d_post"
                )
            else:
                post_sed_d = None

        if st.button("🚀 Ejecutar Escenario D completo", type="primary", key="btn_d"):
            payload_d: dict = {
                "subbasin_id": sub_d,
                "solution_code": sol_code_d,
                "zone_class": zone_d,
                "dominant_cause": cause_d,
                "planned_start": str(date.today()),
            }
            if simulate_post and post_sed_d is not None:
                payload_d["simulate_post_sed_tha"] = post_sed_d

            with st.spinner("Ejecutando Escenario D…"):
                result = trigger_scenario("d", payload_d)

            if result and "error" not in result:
                st.success(f"✓ Escenario D completado · Status: **{result.get('status','?')}**")

                col_r1, col_r2 = st.columns(2)
                with col_r1:
                    st.metric("Baseline sedimentación", f"{result.get('baseline_sed_tha') or 'n/d'} t/ha/yr")
                    if result.get("measurement"):
                        meas = result["measurement"]
                        st.metric("Post-intervención", f"{meas.get('post_sed_tha','?')} t/ha/yr")
                        st.metric("Reducción medida", f"{meas.get('sed_reduction_pct','?'):.1f}%")
                with col_r2:
                    if result.get("catalog_updated"):
                        new_eff = result.get("measurement", {}).get("catalog_new_effectiveness")
                        st.success(
                            f"✅ Catálogo actualizado (updated_from_field=TRUE)\n\n"
                            f"Nuevo effectiveness_score: **{new_eff:.4f}**" if new_eff else
                            "✅ Catálogo actualizado (updated_from_field=TRUE)"
                        )
                    else:
                        st.info("Catálogo no actualizado (sin baseline SWAT o sin medición)")

                top_d = result.get("top_recommendation")
                if top_d:
                    st.markdown("**Recomendación top-1 de la Ficha:**")
                    st.info(
                        f"**{top_d.get('name','—')}** (código `{top_d.get('code','—')}` · "
                        f"score={top_d.get('composite_score',0):.3f})"
                    )
                    st.markdown(
                        f'<div style="color:#94a3b8;font-size:0.72rem">'
                        f'⚠ {top_d.get("validation_sello","alternativa potencial sujeta a evaluación técnica")}'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                ids = []
                if result.get("sheet_id"):
                    ids.append(f"Ficha `{result['sheet_id'][:8]}…`")
                if result.get("intervention_id"):
                    ids.append(f"Intervención `{result['intervention_id'][:8]}…`")
                if result.get("event_id"):
                    ids.append(f"Evento `{result['event_id'][:8]}…`")
                if ids:
                    st.caption(" · ".join(ids))
            elif result and "error" in result:
                st.error(f"Error: {result['error']}")

    # ── Historial de escenarios ────────────────────────────────────────────────
    st.divider()
    with st.expander("📋 Historial de eventos disparados"):
        history = fetch_scenario_history(limit=15)
        if history:
            import pandas as pd
            df_hist = pd.DataFrame([
                {
                    "Escenario": r["scenario"],
                    "Subcuenca": r["subbasin_id"],
                    "Alerta": r["alert_level"],
                    "Disparado por": r["triggered_by"],
                    "Ficha ID": (r.get("sheet_id") or "—")[:8] + "…" if r.get("sheet_id") else "—",
                    "Fecha": r["created_at"][:16] if r.get("created_at") else "—",
                }
                for r in history
            ])
            st.dataframe(df_hist, use_container_width=True, hide_index=True)
        else:
            st.info("Sin historial. Dispara un escenario arriba.")

    source_footer(
        "§6 DT v4 · RN-06: Modelo B requerido · RN-03: escalamiento de alerta · "
        "RF-22/RF-23: registro y medición de efectividad · RN-19 · RF-21."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA CONSULTA NL — Interfaz en Lenguaje Natural (§7.4, RF-11)
# Parser de intención por REGLAS (sin LLM en MVP)
# ═══════════════════════════════════════════════════════════════════════════════
with tab_nl:
    tab_header(
        "💬 Consulta NL — Lenguaje natural §7.4 RF-11",
        "Parser por reglas (sin LLM en MVP). Escribe una pregunta sobre el estado de la cuenca: "
        "el sistema identifica la intención y combina datos de Modelo A, Modelo B y Motor de Recomendación.",
    )
    st.subheader("Consulta en Lenguaje Natural (§7.4, RF-11)", anchor=False)
    st.caption(
        "Parser por reglas (sin LLM). Combina Modelo A · Modelo B · Motor de Recomendación. "
        "Soporta: pronóstico · clasificación de zona · recomendaciones · estado de sensores · historial de alertas."
    )

    # ── Ejemplos de preguntas ─────────────────────────────────────────────────
    _NL_EXAMPLES = [
        "¿Cuál es el pronóstico de sedimentación en los próximos 7 días para la zona de la bocatoma y qué intervenciones recomienda el sistema?",
        "¿Cuánto sedimento se espera en Sumbay Alta en los próximos 15 días?",
        "¿Cuál es el nivel de riesgo de erosión en la subcuenca Imata Oeste?",
        "¿Qué obras o medidas recomienda el sistema para una zona Crítica?",
        "¿Cuál es el estado actual de turbidez en la bocatoma?",
        "¿Cuántas alertas rojas ha habido en las últimas horas?",
    ]

    with st.expander("💡 Ver ejemplos de preguntas"):
        for ex in _NL_EXAMPLES:
            if st.button(f"📝 {ex[:80]}…" if len(ex) > 80 else f"📝 {ex}", key=f"nl_ex_{_NL_EXAMPLES.index(ex)}"):
                st.session_state["nl_question"] = ex

    # ── Input de pregunta ─────────────────────────────────────────────────────
    nl_col1, nl_col2 = st.columns([4, 1])
    with nl_col1:
        question = st.text_input(
            "Escribe tu pregunta sobre el estado de la cuenca:",
            value=st.session_state.get("nl_question", ""),
            placeholder="¿Cuál es el pronóstico de sedimentación en Bocatoma en los próximos 7 días?",
            key="nl_question_input",
        )
    with nl_col2:
        nl_subbasin = st.selectbox(
            "Subcuenca (opc.)",
            options=[None, 1, 2, 3, 4, 5],
            format_func=lambda x: "Auto" if x is None else {
                1: "Sumbay Alta", 2: "Sumbay Media", 3: "Imata Oeste",
                4: "Salinas", 5: "Bocatoma",
            }[x],
            key="nl_subbasin",
        )

    btn_nl = st.button("🔍 Consultar", type="primary", disabled=not question)

    if btn_nl and question:
        with st.spinner("Procesando consulta…"):
            result = nl_query_api(question, nl_subbasin)

        if result and "error" in result and result.get("answer") == "":
            st.error(f"Error: {result['error']}")
        elif result:
            # ── Respuesta principal ───────────────────────────────────────────
            intent = result.get("intent", "—")
            confidence = result.get("confidence", 0)
            entities = result.get("entities", {})
            response_ms = result.get("response_ms", 0)

            intent_badge_colors = {
                "forecast": "#38bdf8",
                "classify": "#a78bfa",
                "recommend": "#34d399",
                "status": "#f59e0b",
                "alert_history": "#ef4444",
                "combined_fc_recommend": "#818cf8",
            }
            badge_color = intent_badge_colors.get(intent, "#64748b")

            st.markdown(
                f'<div style="display:flex;gap:0.5rem;margin-bottom:0.75rem">'
                f'<span style="background:{badge_color}22;color:{badge_color};'
                f'border:1px solid {badge_color};border-radius:999px;'
                f'padding:2px 10px;font-size:0.8rem">⚡ {intent}</span>'
                f'<span style="color:#475569;font-size:0.8rem;padding:2px 0">'
                f'Subcuenca: {entities.get("subbasin_name","—")} · '
                f'Horizonte: {entities.get("horizon_days","—")}d · '
                f'Confianza: {confidence:.0%} · {response_ms}ms</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

            st.markdown(result.get("answer", "—"))

            if result.get("validation_sello"):
                st.markdown(
                    f'<div style="background:#1e293b;color:#94a3b8;font-size:0.72rem;'
                    f'padding:6px 10px;border-radius:4px;margin-top:0.5rem">'
                    f'⚠ {result["validation_sello"]}</div>',
                    unsafe_allow_html=True,
                )

            # ── Datos crudos (expandible) ─────────────────────────────────────
            with st.expander("🔎 Datos crudos usados en la respuesta"):
                raw = result.get("data", {})
                if raw.get("swat_data"):
                    sd = raw["swat_data"]
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Sed. anual SWAT+", f"{sd.get('sed_annual_tha','—')} t/ha/año")
                    if sd.get("q_mean_m3s") is not None:
                        c2.metric("Caudal medio", f"{sd['q_mean_m3s']} m³/s")
                    if sd.get("precip_max_mm") is not None:
                        c3.metric("Prec. máx.", f"{sd['precip_max_mm']} mm")
                if raw.get("readings"):
                    import pandas as pd
                    st.dataframe(pd.DataFrame(raw["readings"]), use_container_width=True, hide_index=True)
    else:
        st.info(
            "Escribe una pregunta arriba o selecciona un ejemplo.\n\n"
            "**Pregunta ejemplo §7.4:**\n"
            "> ¿Cuál es el pronóstico de sedimentación en los próximos 7 días para la zona "
            "de la bocatoma y qué intervenciones recomienda el sistema?"
        )

    source_footer(
        "RF-11 · §7.4 DT v4 · Parser de intención por reglas (sin LLM en MVP). "
        "Combina SWAT+, Modelo A, Modelo B, Motor de Recomendación. Historial en tabla nl_queries."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA ALERTAS — Historial RN-05 (ntfy + email + DB)
# ═══════════════════════════════════════════════════════════════════════════════
_ALERT_LEVEL_ICON = {"ROJO": "🔴", "AMARILLO": "🟡"}

with tab_alertas:
    tab_header(
        "🔔 Alertas — Historial RN-05",
        "Motor evalúa sensor_readings cada 30 s. "
        "AMARILLO >100 NTU (RN-01) → notifica AUTODEMA. "
        "ROJO >200 NTU (RN-02/03) → notifica AUTODEMA + ANA. "
        "Cada alerta: ntfy push + email + registro DB con timestamp, umbral y reconocimiento.",
    )
    st.subheader("Historial de Alertas (RN-05)", anchor=False)
    st.caption(
        "Motor de alertas evalúa sensor_readings cada 30s. "
        "AMARILLO >100 NTU (RN-01) · ROJO >200 NTU (RN-02/03). "
        "Cada alerta: ntfy push + email Mailpit + registro en DB."
    )

    # ── Filtros ───────────────────────────────────────────────────────────────
    al_col1, al_col2, al_col3, al_col4 = st.columns(4)
    with al_col1:
        al_level = st.selectbox(
            "Nivel", ["Todos", "ROJO", "AMARILLO"], key="al_level"
        )
    with al_col2:
        al_type = st.selectbox(
            "Tipo de sensor",
            ["Todos", "turbidity", "water_level", "precipitation"],
            key="al_type",
        )
    with al_col3:
        al_hours = st.slider("Ventana (horas)", 1, 168, 24, key="al_hours")
    with al_col4:
        al_unacked = st.checkbox("Solo sin reconocer", key="al_unacked")

    col_refresh, col_test = st.columns([3, 1])
    with col_refresh:
        if st.button("🔄 Actualizar alertas", key="btn_refresh_alerts"):
            fetch_alerts.clear()
    with col_test:
        if st.button("🧪 Alerta de prueba (>200 NTU)", key="btn_test_alert",
                     help="Simula 250 NTU → dispara ROJO → ntfy + email + DB"):
            try:
                resp = httpx.post(
                    f"{NOTIF_URL}/alerts/test",
                    json={"value": 250.0, "sensor_type": "turbidity",
                          "location": "bocatoma_aguada_blanca",
                          "unit": "NTU", "sensor_id": "test_001"},
                    timeout=10.0,
                )
                r = resp.json()
                if r.get("alert_level") == "ROJO":
                    st.success(
                        f"✅ Alerta ROJO disparada · "
                        f"ntfy={'✓' if r.get('ntfy_sent') else '✗'} · "
                        f"email={'✓' if r.get('email_sent') else '✗'} · "
                        f"ID: `{(r.get('alert_id') or '')[:8]}…`"
                    )
                    fetch_alerts.clear()
                else:
                    st.info(r.get("message", "Sin alerta generada."))
            except Exception as exc:
                st.error(f"Notifications service no disponible: {exc}")

    st.divider()

    # ── Tabla de alertas ──────────────────────────────────────────────────────
    alerts = fetch_alerts(
        level=al_level if al_level != "Todos" else None,
        sensor_type=al_type if al_type != "Todos" else None,
        hours=al_hours,
        unacked_only=al_unacked,
    )

    if not alerts:
        st.info(
            "Sin alertas en el período seleccionado. "
            "El motor registra eventos AMARILLO/ROJO automáticamente cada 30 s. "
            "Usa el botón **🧪 Alerta de prueba** para generar una."
        )
    else:
        # ── Métricas resumen ──────────────────────────────────────────────────
        n_rojo = sum(1 for a in alerts if a["alert_level"] == "ROJO")
        n_amarillo = sum(1 for a in alerts if a["alert_level"] == "AMARILLO")
        n_unacked = sum(1 for a in alerts if not a.get("acknowledged"))
        m1, m2, m3 = st.columns(3)
        m1.metric("🔴 ROJO", n_rojo)
        m2.metric("🟡 AMARILLO", n_amarillo)
        m3.metric("⏳ Sin reconocer", n_unacked,
                  delta="requiere atención" if n_unacked > 0 else None,
                  delta_color="inverse" if n_unacked > 0 else "off")

        # ── Tabla principal ───────────────────────────────────────────────────
        df_alerts = pd.DataFrame([
            {
                "Nivel": f"{_ALERT_LEVEL_ICON.get(a['alert_level'],'●')} {a['alert_level']}",
                "Sensor": a["sensor_type"].replace("_", " ").title(),
                "Ubicación": a["location"],
                "Valor": f"{float(a['measured_value']):.1f} {a['unit']}",
                "Umbral": f"{float(a['threshold_value']):.1f} {a['unit']}",
                "ntfy": "✓" if a.get("ntfy_sent") else "✗",
                "email": "✓" if a.get("email_sent") else "✗",
                "Reconocida": "✓" if a.get("acknowledged") else "—",
                "Fecha": (a.get("created_at") or "—")[:16],
            }
            for a in alerts
        ])
        st.dataframe(df_alerts, use_container_width=True, hide_index=True)

        # ── Reconocimiento de alerta ──────────────────────────────────────────
        with st.expander("✅ Reconocer una alerta (AUTODEMA)"):
            unacked = [a for a in alerts if not a.get("acknowledged")]
            if not unacked:
                st.success("Todas las alertas han sido reconocidas.")
            else:
                ack_id = st.selectbox(
                    "Selecciona alerta",
                    options=[a["alert_id"] for a in unacked],
                    format_func=lambda x: next(
                        (f"{a['alert_level']} · {a['sensor_type']} · {(a.get('created_at') or '')[:16]}"
                         for a in unacked if a["alert_id"] == x), x[:12] + "…"
                    ),
                    key="ack_id",
                )
                ack_by = st.text_input("Operador (nombre / ID)", key="ack_by")
                ack_notes = st.text_area("Notas de resolución", key="ack_notes", height=60)
                if st.button("✅ Reconocer", key="btn_ack", disabled=not ack_by):
                    try:
                        resp = httpx.post(
                            f"{NOTIF_URL}/alerts/{ack_id}/ack",
                            json={"acknowledged_by": ack_by,
                                  "resolution_notes": ack_notes or None},
                            timeout=8.0,
                        )
                        resp.raise_for_status()
                        st.success("Alerta reconocida correctamente.")
                        fetch_alerts.clear()
                    except Exception as exc:
                        st.error(f"Error: {exc}")

    source_footer(
        "RN-01: VERDE ≤100 NTU · RN-02: AMARILLO → notificar AUTODEMA · "
        "RN-03: ROJO >200 NTU → notificar AUTODEMA + ANA · "
        "RN-05: registro con timestamp, umbral, canal y reconocimiento · "
        "ntfy self-hosted (topic: sedalert-alerts) · Mailpit dev (localhost:8025)."
    )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA ESTRATÉGICO — KPIs de Nivel 2 (§9.3 Documento Técnico v4)
# IMPORTANTE: No mezclar con KPIs Nivel 1 (tab_op). §9 DT v4 es explícito.
# ═══════════════════════════════════════════════════════════════════════════════
with tab_est:
    tab_header(
        "📈 Estratégico — KPIs Nivel 2 (§9.3 DT v4)",
        "Indicadores de largo plazo para inversores, gerencia y jurado. "
        "MEDIDO = dato real de DB. PROYECTADO = cálculo sobre cifras validadas §0 DT v4. "
        "No mezclar con KPIs Nivel 1 (pestaña Operativo) — §9.4 DT v4.",
    )
    st.subheader("KPIs Estratégicos · Nivel 2 (§9.3 DT v4)", anchor=False)
    st.caption(
        "Indicadores estratégicos de largo plazo. "
        "**Medido** = dato real de la DB. "
        "**Proyectado** = cálculo sobre cifras validadas §0 del Documento Técnico v4. "
        "No sustituyen a un estudio económico formal."
    )

    kpis = fetch_kpis_nivel2()
    if st.button("🔄 Actualizar KPIs", key="btn_kpis_refresh"):
        fetch_kpis_nivel2.clear()
        kpis = fetch_kpis_nivel2()

    if not kpis:
        st.warning(
            "KPIs no disponibles. Verificar: `docker compose logs ml-engine`\n\n"
            "El endpoint `/kpis/nivel2` lee datos de `alerts`, `decision_sheets` y "
            "`executed_interventions`. Ejecutar `./scripts/seed-demo.sh` para poblar datos de prueba."
        )
    else:
        med = kpis.get("medidos", {})
        proy = kpis.get("proyectados", {})
        fuentes = kpis.get("fuentes", {})

        # kpi_card importado de components

        # ── Grupo A: Financieros ──────────────────────────────────────────────
        st.markdown("#### 💰 A. Indicadores Financieros")
        col_a1, col_a2, col_a3 = st.columns(3)

        costo_s = proy.get("costo_evitado_soles", 0)
        costo_usd = proy.get("costo_evitado_usd", 0)
        sroi = proy.get("sroi_ratio", 4.0)
        eff_ratio = proy.get("eficiencia_gasto_ratio", 15.3)

        _kpi_card(
            col_a1,
            "Costo Evitado por Alertas",
            f"S/ {costo_s:,.0f}",
            f"n_alertas_ROJO × USD 4,808/alerta × 3.7 S/USD\n(USD 4,808 = 5% × 1 semana dragado)\nn_alertas = {med.get('n_alertas_rojo',0)} ROJO",
            fuentes.get("costo_dragado", "Morris 2026"),
            "proyectado",
            delta=f"≈ USD {costo_usd:,.0f}" if costo_usd > 0 else None,
        )
        _kpi_card(
            col_a2,
            "Eficiencia del Gasto (prevención/corrección)",
            f"1 : {eff_ratio:.0f}",
            "Costo corrección (S/46/m³ dragado local) / Costo prevención (S/3,000/ha)\n= ratio de eficiencia preventiva",
            "AUTODEMA / cotización dragado local 2025",
            "proyectado",
        )
        _kpi_card(
            col_a3,
            "SROI Proyectado",
            f"1 : {sroi:.1f}",
            "SROI = (Costo evitado × 2) / Inversión piloto S/ 75,000\nRango validado: 1:3 – 1:5 (SVI methodology)",
            fuentes.get("sroi", "SVI"),
            "proyectado",
        )

        st.markdown("")

        # ── Grupo B: Continuidad Hídrica ──────────────────────────────────────
        st.markdown("#### 💧 B. Continuidad Hídrica")
        col_b1, col_b2, col_b3 = st.columns(3)

        hpne = med.get("hpne_horas", 0)
        preserv = proy.get("preservacion_volumen_hm3_anual", 0.105)
        preserv_pct = proy.get("preservacion_pct_anual", 0.35)
        vida_extra = proy.get("vida_util_extra_anios", 8)

        _kpi_card(
            col_b1,
            "HPNE — Horas de Parada No Evitadas",
            f"{hpne} h",
            f"n_alertas_ROJO × 4 h/alerta evitada\nAlerta ROJO con anticipación 7d → evita ~4h parada CHARCANI V\nAlertas ROJO activas: {med.get('n_alertas_rojo',0)}",
            "Estimación operacional EGASA / AUTODEMA",
            "medido",
            delta="0 h = objetivo" if hpne == 0 else f"→ {hpne} h evitadas",
        )
        _kpi_card(
            col_b2,
            "Preservación Volumen Útil",
            f"{preserv:.3f} hm³/año",
            f"30 hm³ × (0.75% – 0.40%)/año\n= 30 × 0.0035 = {preserv:.3f} hm³/año preservados\n(sin sistema: –0.75%/año; con sistema: –0.40%/año)",
            fuentes.get("schleiss_2016", "Schleiss et al. 2016"),
            "proyectado",
            delta=f"{preserv_pct}% capacidad/año preservada",
        )
        _kpi_card(
            col_b3,
            "Vida Útil Extendida",
            f"+{vida_extra} años",
            "Reducción de pérdida de capacidad 0.35 pp/año\nSin sistema: colapso crítico ~2030 (Morris 2026)\nCon sistema: ~2038 (+8 años proyectados)",
            "Gregory Morris, El Pueblo feb 2026",
            "proyectado",
        )

        st.markdown("")

        # ── Grupo C: Social ───────────────────────────────────────────────────
        st.markdown("#### 👥 C. Impacto Social")
        col_c1, col_c2, col_c3 = st.columns(3)

        ipis = proy.get("ipis_pct", 78.0)
        poblacion = proy.get("poblacion_beneficiada", 1_000_000)
        ha = med.get("ha_priorizadas", 0)

        _kpi_card(
            col_c1,
            "IPIS — Índice de Priorización de Intervención Social",
            f"{ipis:.0f}%",
            "Fichas emitidas para zonas riesgo Alto/Crítico / total fichas\n× % población en zona de influencia\nFichas generadas: " + str(med.get("n_fichas_decision", 0)),
            "Metodología SVI / §9.3 DT v4",
            "medido",
        )
        _kpi_card(
            col_c2,
            "Población Beneficiada",
            f"{poblacion/1_000_000:.0f}M hab.",
            "~1,000,000 habitantes en 41 distritos\nCuenca Quilca-Vítor-Chili\n(usuarios directos e indirectos de SEDAPAR)",
            fuentes.get("poblacion", "INGEMMET H-15 2022"),
            "proyectado",
        )
        _kpi_card(
            col_c3,
            "Hectáreas Priorizadas",
            f"{ha:,.0f} ha",
            "Intervenciones registradas × 120 ha/intervención (estimación)\nIntervenciones en DB: " + str(med.get("n_intervenciones", 0)),
            "RF-22/RF-23 — ejecuted_interventions",
            "medido",
        )

        # ── Meta KPI: uptime sensores ─────────────────────────────────────────
        st.divider()
        uptime = med.get("sensor_uptime_pct", 0.0)
        n_readings = med.get("total_readings_180d", 0)
        col_u1, col_u2, col_u3 = st.columns([1, 1, 2])
        col_u1.metric(
            "Uptime sensores (24h)",
            f"{uptime:.1f}%",
            help="Lecturas recibidas últimas 24h / 384 esperadas (4 sensores × 4/h × 24h)",
        )
        col_u2.metric(
            "Lecturas 180 días",
            f"{n_readings:,}",
            help="Total de lecturas ingresadas en los últimos 6 meses",
        )
        with col_u3:
            st.markdown(
                f'<div style="color:#475569;font-size:0.72rem;padding:4px 0">'
                f'Período de análisis: {kpis.get("periodo_dias", 180)} días · '
                f'Generado: {(kpis.get("generado_en","—"))[:16]} UTC'
                f'</div>',
                unsafe_allow_html=True,
            )

        source_footer(
            "§9.3 DT v4 · KPIs Nivel 2 (Estratégico). "
            "MEDIDO: datos reales DB. PROYECTADO: cálculo sobre cifras validadas §0 DT v4 — "
            "no sustituye estudio económico formal. No mezclar con KPIs Nivel 1 (§9.4)."
        )


# ═══════════════════════════════════════════════════════════════════════════════
# PESTAÑA CALENDARIO ENSO — RF-16, Ciclo ENSO, Ventanas Operativas
# ═══════════════════════════════════════════════════════════════════════════════
with tab_cal:
    tab_header(
        "📅 Calendario ENSO — Ventanas operativas RF-16",
        "Timeline 2015–2030 con épocas húmedas/secas, eventos ENSO históricos y proyección 2027–2028. "
        "La Niña proyectada 2027-2028 = ventana estratégica óptima para obras estructurales (§6 Escenario C).",
    )
    st.subheader("Calendario ENSO y Ventanas Operativas (RF-16)", anchor=False)
    st.caption(
        "Timeline anual con épocas húmedas/secas · Eventos ENSO históricos · "
        "Proyección 2027–2028 · Estado actual y próxima ventana operativa."
    )

    # ── Definición de eventos ENSO y ventanas ────────────────────────────────
    _ENSO_EVENTS = [
        {"year": 2015, "type": "El Niño Fuerte", "oni_peak": +2.3, "color": "#ef4444",
         "impact": "Lluvias intensas, crecidas. Incremento sedimentación +35%."},
        {"year": 2017, "type": "La Niña Débil", "oni_peak": -0.8, "color": "#38bdf8",
         "impact": "Período seco prolongado. Buen año para intervenciones físicas."},
        {"year": 2019, "type": "El Niño Débil", "oni_peak": +0.8, "color": "#fb923c",
         "impact": "Lluvias moderadas. Operaciones normales."},
        {"year": 2020, "type": "La Niña Moderada", "oni_peak": -1.2, "color": "#38bdf8",
         "impact": "Déficit hídrico. Sedimentación baja. Ventana óptima para obras."},
        {"year": 2023, "type": "El Niño Fuerte", "oni_peak": +2.0, "color": "#ef4444",
         "impact": "Caudales extremos Dic 2023 – Mar 2024. Alerta máxima. +40% sedimentación."},
        {"year": 2027, "type": "La Niña (proyectado)", "oni_peak": -0.9, "color": "#818cf8",
         "impact": "Proyección NOAA: La Niña moderada. Ventana óptima intervenciones 2027–2028."},
    ]

    # ── Timeline horizontal por año (Plotly) ─────────────────────────────────
    import plotly.graph_objects as go
    from datetime import date

    today = date.today()
    current_year = today.year

    # Rango del timeline: 2015–2030
    YEARS = list(range(2015, 2031))

    fig_enso = go.Figure()

    # Bandas de época: wet (Nov-Apr) = azul oscuro, dry (May-Oct) = naranja
    for y in YEARS:
        # Época húmeda Nov(año anterior)–Abr(año)
        fig_enso.add_shape(
            type="rect",
            x0=f"{y}-01-01", x1=f"{y}-04-30",
            y0=0, y1=1, yref="paper",
            fillcolor="rgba(56,189,248,0.08)", line_width=0,
        )
        # Época seca May–Oct
        fig_enso.add_shape(
            type="rect",
            x0=f"{y}-05-01", x1=f"{y}-10-31",
            y0=0, y1=1, yref="paper",
            fillcolor="rgba(251,146,60,0.06)", line_width=0,
        )
        # Época húmeda Nov–Dic (inicio siguiente)
        fig_enso.add_shape(
            type="rect",
            x0=f"{y}-11-01", x1=f"{y}-12-31",
            y0=0, y1=1, yref="paper",
            fillcolor="rgba(56,189,248,0.08)", line_width=0,
        )

    # Eventos ENSO: línea vertical + etiqueta
    for evt in _ENSO_EVENTS:
        y = evt["year"]
        c = evt["color"]
        is_proj = "proyect" in evt["type"].lower()
        dash = "dot" if is_proj else "solid"
        oni = evt["oni_peak"]
        # Mes pico típico: Feb del año ENSO
        x_peak = f"{y}-02-01"
        fig_enso.add_shape(
            type="line",
            x0=x_peak, x1=x_peak,
            y0=0, y1=1, yref="paper",
            line=dict(color=c, width=2 if not is_proj else 1.5, dash=dash),
        )
        fig_enso.add_annotation(
            x=x_peak, y=0.97 if oni > 0 else 0.75,
            text=f"{'⬆' if oni > 0 else '⬇'} {evt['type'].split('(')[0].strip()}<br>{y}",
            showarrow=False,
            font=dict(color=c, size=9),
            align="center",
            bgcolor="rgba(15,23,42,0.85)",
            bordercolor=c,
            borderwidth=1,
            borderpad=3,
        )

    # Ventana seca óptima actual (mayo–octubre del año en curso)
    fig_enso.add_shape(
        type="rect",
        x0=f"{current_year}-05-01", x1=f"{current_year}-10-31",
        y0=0, y1=1, yref="paper",
        fillcolor="rgba(52,211,153,0.12)",
        line=dict(color="#34d399", width=1.5, dash="dash"),
    )
    fig_enso.add_annotation(
        x=f"{current_year}-07-15", y=0.5,
        text=f"<b>Ventana Seca {current_year}</b><br>← Período óptimo →",
        showarrow=False,
        font=dict(color="#34d399", size=10),
        bgcolor="rgba(15,23,42,0.9)",
        bordercolor="#34d399",
        borderwidth=1,
        borderpad=4,
    )

    # Línea "hoy"
    fig_enso.add_vline(
        x=today.isoformat(),
        line=dict(color="#f8fafc", width=1.5, dash="dash"),
        annotation_text=f"Hoy {today.strftime('%d %b %Y')}",
        annotation_position="top right",
        annotation_font_color="#f8fafc",
        annotation_font_size=9,
    )

    # Proyección 2027-2028 La Niña
    fig_enso.add_shape(
        type="rect",
        x0="2027-05-01", x1="2028-04-30",
        y0=0, y1=1, yref="paper",
        fillcolor="rgba(129,140,248,0.08)",
        line=dict(color="#818cf8", width=1, dash="dot"),
    )
    fig_enso.add_annotation(
        x="2027-10-01", y=0.25,
        text="<b>Ventana Estratégica</b><br>2027–2028<br>La Niña proyectada",
        showarrow=False,
        font=dict(color="#818cf8", size=9),
        bgcolor="rgba(15,23,42,0.9)",
        bordercolor="#818cf8",
        borderwidth=1,
        borderpad=4,
    )

    fig_enso.update_layout(
        title=None,
        xaxis=dict(
            title="Año",
            tickformat="%Y",
            dtick="M12",
            range=["2014-07-01", "2030-06-30"],
            gridcolor="#1e293b",
            color="#94a3b8",
        ),
        yaxis=dict(visible=False),
        height=340,
        paper_bgcolor="#0f172a",
        plot_bgcolor="#0f172a",
        margin=dict(l=20, r=20, t=20, b=40),
        showlegend=False,
    )
    st.plotly_chart(fig_enso, use_container_width=True)

    # ── Leyenda ───────────────────────────────────────────────────────────────
    leg_cols = st.columns(4)
    leg_cols[0].markdown(
        '<div style="background:rgba(56,189,248,0.12);border:1px solid #38bdf8;'
        'border-radius:4px;padding:4px 8px;font-size:0.78rem;color:#38bdf8">'
        '🌧 Época húmeda (Nov–Abr)</div>', unsafe_allow_html=True
    )
    leg_cols[1].markdown(
        '<div style="background:rgba(251,146,60,0.10);border:1px solid #fb923c;'
        'border-radius:4px;padding:4px 8px;font-size:0.78rem;color:#fb923c">'
        '☀ Época seca (May–Oct)</div>', unsafe_allow_html=True
    )
    leg_cols[2].markdown(
        '<div style="background:rgba(52,211,153,0.10);border:1px solid #34d399;'
        'border-radius:4px;padding:4px 8px;font-size:0.78rem;color:#34d399">'
        '🔧 Ventana óptima obras</div>', unsafe_allow_html=True
    )
    leg_cols[3].markdown(
        '<div style="background:rgba(129,140,248,0.10);border:1px solid #818cf8;'
        'border-radius:4px;padding:4px 8px;font-size:0.78rem;color:#818cf8">'
        '🔭 Proyección ENSO 2027-28</div>', unsafe_allow_html=True
    )

    # ── Tabla de eventos ENSO con impacto ─────────────────────────────────────
    st.markdown("#### Eventos ENSO relevantes para la cuenca alta del Chili")
    for evt in _ENSO_EVENTS:
        is_proj = "proyect" in evt["type"].lower()
        icon = "🔭" if is_proj else ("🔴" if evt["oni_peak"] > 1.5 else ("🟡" if evt["oni_peak"] > 0 else "🔵"))
        with st.container():
            st.markdown(
                f'<div style="background:#0f172a;border-left:3px solid {evt["color"]};'
                f'border-radius:4px;padding:6px 12px;margin-bottom:6px">'
                f'<b style="color:{evt["color"]}">{icon} {evt["year"]} — {evt["type"]}</b>'
                f'{"  <i style=\"color:#818cf8\">(proyección NOAA)</i>" if is_proj else ""}<br>'
                f'<span style="color:#94a3b8;font-size:0.85rem">ONI pico: {evt["oni_peak"]:+.1f}°C · {evt["impact"]}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )

    # ── Estado actual y próxima ventana ──────────────────────────────────────
    st.divider()
    cal_c1, cal_c2 = st.columns(2)

    month = today.month
    is_wet = month in (11, 12, 1, 2, 3, 4)
    is_dry = month in (5, 6, 7, 8, 9, 10)

    with cal_c1:
        st.markdown("**Estado del año hidrológico actual**")
        if is_wet:
            st.warning(
                f"🌧 **Época húmeda** (mes {month})\n\n"
                "Alta sedimentación esperada. Monitoreo intensivo recomendado. "
                "Intervenciones físicas: posponer hasta mayo. "
                "Activar Escenarios A/B/C si ONI ≥ +1.0."
            )
        else:
            st.success(
                f"☀ **Época seca** (mes {month})\n\n"
                "Ventana óptima para intervenciones físicas (check-dams, revegetación). "
                "Sedimentación reducida. "
                "Planificar obras con base en Fichas de Decisión generadas."
            )

    with cal_c2:
        st.markdown("**Próximas ventanas operativas**")
        # Calcular próxima ventana seca
        if month < 5:
            next_dry = date(current_year, 5, 1)
        elif month > 10:
            next_dry = date(current_year + 1, 5, 1)
        else:
            next_dry = date(current_year, 5, 1)

        days_to_dry = (next_dry - today).days
        st.info(
            f"**Próxima ventana seca**: {next_dry.strftime('%d %b %Y')} "
            f"({'ya iniciada' if is_dry else f'en {days_to_dry} días'})\n\n"
            f"**Ventana Estratégica ENSO**: May 2027 – Abr 2028 (La Niña proyectada)\n\n"
            f"Próxima época húmeda: Nov {current_year} – Abr {current_year+1}"
        )

    source_footer(
        "RF-16 · Escenario C §6 DT v4 · ENSO data: NOAA Climate Prediction Center · "
        "Sedimentación histórica: INGEMMET Boletín H-15 (2022) · "
        "Impacto La Niña/El Niño estimado sobre cuenca alta del Chili."
    )
