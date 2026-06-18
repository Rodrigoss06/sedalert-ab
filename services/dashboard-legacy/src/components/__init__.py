"""Componentes visuales reutilizables para SedAlert-AB dashboard."""
import streamlit as st

# ── Paleta de identidad visual del proyecto ───────────────────────────────────
PALETTE = {
    "primary":   "#0F4C81",   # azul profundo (agua de embalse)
    "secondary": "#C0654E",   # terracota (suelo erosionado)
    "accent":    "#4A7C59",   # verde queñoa (cobertura vegetal)
    "dark":      "#1A1F2E",
    "muted":     "#6B7280",
    "surface":   "#0f172a",
    "surface2":  "#1e293b",
    "border":    "#334155",
}

# ── Semáforo accesible (RN-01) ────────────────────────────────────────────────
ALERT_COLORS = {
    "VERDE":    "#2E8B57",
    "AMARILLO": "#D4A017",
    "ROJO":     "#B22222",
}
ALERT_BG = {
    "VERDE":    "#0d2918",
    "AMARILLO": "#2d1f06",
    "ROJO":     "#2d0d0d",
}
ALERT_BORDER = {
    "VERDE":    "#1e5c33",
    "AMARILLO": "#7a5a0a",
    "ROJO":     "#7a1a1a",
}
ALERT_ICONS = {"VERDE": "🟢", "AMARILLO": "🟡", "ROJO": "🔴"}


def rn19_sello(compact: bool = False) -> None:
    """Sello obligatorio RN-19 — alternativa potencial sujeta a evaluación técnica."""
    if compact:
        st.markdown(
            '<span style="background:#2d2506;color:#d4a017;border:1px solid #7a5a0a;'
            'border-radius:4px;padding:2px 7px;font-size:0.67rem;font-weight:500">'
            '⚠ alternativa potencial sujeta a evaluación técnica</span>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div style="background:#2d2506;border:1px solid #7a5a0a;border-radius:6px;'
            'padding:6px 12px;margin-top:8px;display:flex;align-items:center;gap:8px">'
            '<span style="font-size:1rem">⚠</span>'
            '<span style="color:#d4a017;font-size:0.75rem;font-weight:500">'
            'alternativa potencial sujeta a evaluación técnica (RN-19)</span>'
            '</div>',
            unsafe_allow_html=True,
        )


def alert_badge(level: str, with_label: bool = True) -> str:
    """Devuelve HTML de un badge de nivel de alerta con paleta accesible."""
    color  = ALERT_COLORS.get(level, "#6B7280")
    bg     = ALERT_BG.get(level, "#1e293b")
    border = ALERT_BORDER.get(level, "#334155")
    icon   = ALERT_ICONS.get(level, "●")
    label  = f" {level}" if with_label else ""
    return (
        f'<span style="background:{bg};color:{color};border:1px solid {border};'
        f'border-radius:999px;padding:2px 10px;font-size:0.8rem;font-weight:600">'
        f'{icon}{label}</span>'
    )


def global_status_bar(alert_level: str, last_update: str, readings_last_hour: int) -> None:
    """Barra de estado global visible en el header de todas las pestañas."""
    color  = ALERT_COLORS.get(alert_level, "#6B7280")
    bg     = ALERT_BG.get(alert_level, "#1e293b")
    border = ALERT_BORDER.get(alert_level, "#334155")
    icon   = ALERT_ICONS.get(alert_level, "●")

    st.markdown(
        f'<div style="background:{bg};border:1px solid {border};border-radius:8px;'
        f'padding:10px 16px;margin-bottom:12px;'
        f'display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px">'
        f'<div style="display:flex;align-items:center;gap:10px">'
        f'<span style="font-size:1.5rem">{icon}</span>'
        f'<div>'
        f'<div style="color:{color};font-size:1rem;font-weight:700">Estado: {alert_level}</div>'
        f'<div style="color:#64748b;font-size:0.72rem">Bocatoma Aguada Blanca · Cuenca Quilca-Chili</div>'
        f'</div>'
        f'</div>'
        f'<div style="text-align:right">'
        f'<div style="color:#94a3b8;font-size:0.75rem">{readings_last_hour} lecturas/h</div>'
        f'<div style="color:#475569;font-size:0.68rem">Actualizado: {last_update}</div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def tab_header(title: str, description: str) -> None:
    """Encabezado estandarizado de pestaña con descripción de una línea."""
    st.markdown(
        f'<div style="border-left:3px solid {PALETTE["primary"]};'
        f'padding:4px 12px;margin-bottom:12px">'
        f'<div style="color:#f8fafc;font-size:0.95rem;font-weight:600">{title}</div>'
        f'<div style="color:#64748b;font-size:0.8rem;margin-top:2px">{description}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


def kpi_card(
    container,
    titulo: str,
    valor: str,
    formula: str,
    fuente: str,
    tipo: str,
    delta: str | None = None,
    delta_inv: bool = False,
) -> None:
    """Tarjeta de KPI estratégico con badge MEDIDO/PROYECTADO y fórmula."""
    if tipo == "medido":
        badge = (
            '<span style="background:#1e3a5f;color:#38bdf8;border:1px solid #0ea5e9;'
            'border-radius:999px;padding:1px 8px;font-size:0.65rem;font-weight:600">MEDIDO</span>'
        )
        color = "#38bdf8"
    else:
        badge = (
            '<span style="background:#2d1f4e;color:#a78bfa;border:1px solid #7c3aed;'
            'border-radius:999px;padding:1px 8px;font-size:0.65rem;font-weight:600">PROYECTADO</span>'
        )
        color = "#a78bfa"

    delta_html = ""
    if delta:
        delta_color = "#B22222" if delta_inv else "#2E8B57"
        delta_html = f'<div style="font-size:0.78rem;color:{delta_color};margin-top:2px">{delta}</div>'

    with container:
        st.markdown(
            f'<div style="background:{PALETTE["surface"]};border:1px solid {PALETTE["border"]};'
            f'border-radius:10px;padding:1rem;height:100%">'
            f'<div style="font-size:0.75rem;color:{PALETTE["muted"]};margin-bottom:4px">'
            f'{badge} {titulo}</div>'
            f'<div style="font-size:1.9rem;font-weight:700;color:{color};line-height:1.1">'
            f'{valor}</div>'
            f'{delta_html}'
            f'<div style="font-size:0.68rem;color:#475569;margin-top:6px;'
            f'border-top:1px solid {PALETTE["border"]};padding-top:6px">'
            f'<i>{formula}</i></div>'
            f'<div style="font-size:0.62rem;color:#334155;margin-top:3px">'
            f'Fuente: {fuente}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )


def source_footer(refs: str) -> None:
    """Footer estandarizado con referencias técnicas (sin labels de sprint)."""
    st.markdown(
        f'<div style="color:#475569;font-size:0.72rem;margin-top:1rem;'
        f'border-top:1px solid #1e293b;padding-top:8px">{refs}</div>',
        unsafe_allow_html=True,
    )
