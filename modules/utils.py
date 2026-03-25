"""
utils.py
========
Funciones auxiliares compartidas por todos los módulos:
  - Formateo de moneda CLP
  - Paleta de colores corporativa
  - Generación de gráficos Altair reutilizables
  - Estilos CSS de la app
  - Helpers de métricas para st.metric
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Logo helpers
# ---------------------------------------------------------------------------

_LOGO_PATH = Path(__file__).parent.parent / "assets" / "logo_intercards.png"


def logo_b64() -> str:
    """Retorna el logo como cadena base64 (PNG). Cacheado en memoria."""
    if not hasattr(logo_b64, "_cache"):
        if _LOGO_PATH.exists():
            logo_b64._cache = base64.b64encode(_LOGO_PATH.read_bytes()).decode()
        else:
            logo_b64._cache = ""
    return logo_b64._cache


def logo_img_tag(height: int = 36) -> str:
    """Retorna un <img> HTML con el logo embebido en base64."""
    b64 = logo_b64()
    if not b64:
        return ""
    return f'<img src="data:image/png;base64,{b64}" style="height:{height}px;width:auto;display:block;" alt="Intercards">'

# ---------------------------------------------------------------------------
# Paleta de colores Intercards
# ---------------------------------------------------------------------------

COLORES = {
    "primario":   "#E63946",   # rojo intercards
    "secundario": "#457B9D",   # azul acero
    "acento":     "#F4A261",   # naranja
    "ok":         "#2A9D8F",   # verde oscuro
    "advertencia":"#E9C46A",   # amarillo
    "fondo":      "#F8F9FA",
    "texto":      "#1D3557",
    # Tokens adicionales del design system
    "superficie": "#FFFFFF",
    "borde":      "#E5E9EF",
    "muted":      "#6B7A8D",
}

# Paleta categórica para series múltiples en gráficos
PALETA_CHARTS = [
    "#E63946", "#457B9D", "#2A9D8F", "#F4A261",
    "#E9C46A", "#A8DADC", "#6D6875", "#B5838D",
]

# ---------------------------------------------------------------------------
# Formateo
# ---------------------------------------------------------------------------

def fmt_clp(valor: float) -> str:
    """Formatea un número como moneda CLP: $1.234.567"""
    try:
        return f"${int(round(valor)):,}".replace(",", ".")
    except (ValueError, TypeError):
        return "—"


def fmt_pct(valor: float, decimales: int = 1) -> str:
    """Formatea un float como porcentaje: 12.3%"""
    try:
        return f"{valor:.{decimales}f}%"
    except (ValueError, TypeError):
        return "—"


def fmt_num(valor: float, decimales: int = 0) -> str:
    """Formatea número con separador de miles."""
    try:
        return f"{valor:,.{decimales}f}".replace(",", ".")
    except (ValueError, TypeError):
        return "—"


# ---------------------------------------------------------------------------
# CSS global de la app
# ---------------------------------------------------------------------------

# CSS custom properties (design tokens, se calculan una sola vez)
_CSS_TOKENS = f"""
<style>
:root {{
  --ic-primary:      {COLORES['primario']};
  --ic-primary-10:   {COLORES['primario']}1A;
  --ic-primary-20:   {COLORES['primario']}33;
  --ic-secondary:    {COLORES['secundario']};
  --ic-secondary-10: {COLORES['secundario']}1A;
  --ic-ok:           {COLORES['ok']};
  --ic-ok-10:        {COLORES['ok']}1A;
  --ic-warn:         {COLORES['advertencia']};
  --ic-warn-15:      {COLORES['advertencia']}26;
  --ic-text:         {COLORES['texto']};
  --ic-text-muted:   {COLORES['muted']};
  --ic-border:       {COLORES['borde']};
  --ic-surface:      {COLORES['superficie']};
  --ic-bg:           #F5F7FA;
  --radius:          12px;
  --radius-sm:       6px;
  --shadow:          0 2px 8px rgba(29,53,87,0.07);
  --shadow-md:       0 6px 24px rgba(29,53,87,0.11);
  --transition:      0.18s ease;
}}
</style>
"""

# Reglas CSS del design system (string regular — sin f-string para evitar escape de llaves)
_CSS_RULES = """
<style>
/* ================================================
   INTERCARDS ANALYTICS • Design System
   ================================================ */

/* --- Base ---------------------------------------- */
.main { background: var(--ic-bg); }
.main > .block-container {
  padding-top: 1.5rem;
  padding-bottom: 2.5rem;
  max-width: 1380px;
}

/* --- Sidebar ------------------------------------- */
[data-testid="stSidebar"] {
  background: linear-gradient(175deg, #1D3557 0%, #112240 100%);
}
[data-testid="stSidebar"] * { color: rgba(255,255,255,0.88) !important; }
/* Form controls have a light background — restore dark text */
[data-testid="stSidebar"] input,
[data-testid="stSidebar"] textarea,
[data-testid="stSidebar"] [data-baseweb="base-input"] input,
[data-testid="stSidebar"] [data-baseweb="input"] input,
[data-testid="stSidebar"] [data-testid="stNumberInput"] input { color: var(--ic-text) !important; }
/* Selectboxes, dropdowns and their options — dark text on light bg */
[data-testid="stSidebar"] [data-baseweb="select"] span,
[data-testid="stSidebar"] [data-baseweb="select"] div,
[data-testid="stSidebar"] [data-baseweb="popover"] li,
[data-testid="stSidebar"] [role="listbox"] li,
[data-testid="stSidebar"] [role="option"],
[data-testid="stSidebar"] [role="option"] *,
[data-testid="stSidebar"] [data-baseweb="menu"] *,
[data-testid="stSidebar"] [data-baseweb="select"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] .stSelectbox [data-baseweb="select"] > div { color: var(--ic-text) !important; }
/* Date-input value text */
[data-testid="stSidebar"] [data-testid="stDateInput"] input { color: var(--ic-text) !important; }
/* Buttons — dark text on their default light bg */
[data-testid="stSidebar"] button[kind="secondary"],
[data-testid="stSidebar"] button[kind="secondary"] p,
[data-testid="stSidebar"] button[kind="secondary"] span,
[data-testid="stSidebar"] .stButton button,
[data-testid="stSidebar"] .stButton button p,
[data-testid="stSidebar"] .stButton button span,
[data-testid="stSidebar"] .stDownloadButton button,
[data-testid="stSidebar"] .stDownloadButton button p { color: var(--ic-text) !important; }
/* File uploader text */
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzoneInstructions"],
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzoneInstructions"] span,
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzoneInstructions"] div,
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzoneInstructions"] small,
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzoneInstructions"] button { color: rgba(255,255,255,0.65) !important; }
/* Alert boxes keep their semantic colors */
[data-testid="stSidebar"] [data-testid="stAlert"],
[data-testid="stSidebar"] [data-testid="stAlert"] p,
[data-testid="stSidebar"] [data-testid="stAlert"] span { color: inherit !important; }
[data-testid="stSidebar"] h2 {
  color: rgba(255,255,255,0.45) !important;
  font-size: 0.68rem !important;
  font-weight: 700 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.12em !important;
  margin: 1.2rem 0 0.5rem 0 !important;
  border-bottom: none !important;
  padding-bottom: 0 !important;
}
[data-testid="stSidebar"] hr {
  border-color: rgba(255,255,255,0.10) !important;
  margin: 0.6rem 0 !important;
}
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] .stDateInput label {
  font-size: 0.72rem !important;
  opacity: 0.6 !important;
  text-transform: uppercase !important;
  letter-spacing: 0.05em !important;
}
[data-testid="stSidebar"] [data-testid="stFileUploaderDropzone"] {
  background: rgba(255,255,255,0.06) !important;
  border: 1px dashed rgba(255,255,255,0.20) !important;
  border-radius: var(--radius-sm) !important;
}
[data-testid="stSidebar"] .stCaption p,
[data-testid="stSidebar"] small { font-size: 0.70rem !important; opacity: 0.50 !important; }

/* --- Tabs ---------------------------------------- */
[data-testid="stTabs"] [role="tablist"] {
  gap: 2px;
  border-bottom: 2px solid var(--ic-border);
  background: transparent;
  padding: 0;
}
[data-testid="stTabs"] [role="tab"] {
  border-radius: 8px 8px 0 0 !important;
  padding: 0.55rem 1.1rem !important;
  font-size: 0.87rem !important;
  font-weight: 500 !important;
  color: var(--ic-text-muted) !important;
  background: transparent !important;
  border: none !important;
  transition: background var(--transition), color var(--transition) !important;
}
[data-testid="stTabs"] [role="tab"]:hover {
  color: var(--ic-primary) !important;
  background: var(--ic-primary-10) !important;
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
  color: var(--ic-primary) !important;
  font-weight: 700 !important;
  background: var(--ic-primary-10) !important;
  border-bottom: 2px solid var(--ic-primary) !important;
  margin-bottom: -2px !important;
}

/* --- KPI Cards ----------------------------------- */
.ic-kpi-card {
  background: var(--ic-surface);
  border-radius: var(--radius);
  padding: clamp(0.75rem, 1vw, 1.1rem) clamp(0.85rem, 1.1vw, 1.25rem) clamp(0.7rem, 0.9vw, 1rem) clamp(0.85rem, 1.1vw, 1.25rem);
  border: 1px solid var(--ic-border);
  box-shadow: var(--shadow);
  transition: box-shadow var(--transition), transform var(--transition);
  min-height: auto;
}
.ic-kpi-card:hover { box-shadow: var(--shadow-md); transform: translateY(-2px); }
.ic-kpi-icon  { font-size: clamp(1.1rem, 1.3vw, 1.4rem); line-height: 1; margin-bottom: 6px; display: block; }
.ic-kpi-label {
  font-size: clamp(0.60rem, 0.6vw, 0.68rem);
  text-transform: uppercase;
  letter-spacing: 0.09em;
  color: var(--ic-text-muted);
  font-weight: 700;
  margin-bottom: 5px;
}
.ic-kpi-value {
  font-size: clamp(1.05rem, 1.5vw, 1.65rem);
  font-weight: 800;
  color: var(--ic-text);
  line-height: 1.2;
  word-break: break-word;
  overflow-wrap: break-word;
}
.ic-delta {
  display: inline-flex; align-items: center; gap: 3px;
  font-size: 0.72rem; font-weight: 600;
  margin-top: 7px; padding: 2px 8px; border-radius: 20px;
}
.ic-delta.positive { color: var(--ic-ok);      background: var(--ic-ok-10); }
.ic-delta.negative { color: var(--ic-primary);  background: var(--ic-primary-10); }
.ic-delta.neutral  { color: var(--ic-text-muted); background: var(--ic-bg); }

/* --- Section Headers ----------------------------- */
.ic-section {
  display: flex; align-items: flex-start; gap: 0.7rem;
  margin: 1.6rem 0 0.9rem 0;
  padding-bottom: 0.75rem;
  border-bottom: 1px solid var(--ic-border);
}
.ic-section-icon { font-size: 1.3rem; line-height: 1.4; flex-shrink: 0; }
.ic-section-title {
  font-size: 1.05rem !important; font-weight: 700 !important;
  color: var(--ic-text) !important;
  margin: 0 0 2px 0 !important; padding: 0 !important; border: none !important;
}
.ic-section-sub { font-size: 0.78rem; color: var(--ic-text-muted); margin: 0; }
h2 { color: var(--ic-text); border-bottom: none; padding-bottom: 0; }
h3 { color: var(--ic-secondary); }

/* --- Badges -------------------------------------- */
.ic-badge {
  display: inline-flex; align-items: center;
  padding: 2px 9px; border-radius: 20px;
  font-size: 0.70rem; font-weight: 700; white-space: nowrap;
}
.ic-badge-ok     { background: var(--ic-ok-10);        color: var(--ic-ok); }
.ic-badge-warn   { background: var(--ic-warn-15);       color: #8B6914; }
.ic-badge-danger { background: var(--ic-primary-10);    color: var(--ic-primary); }
.ic-badge-info   { background: var(--ic-secondary-10);  color: var(--ic-secondary); }

/* --- Alert / Callout ----------------------------- */
.ic-alert {
  display: flex; align-items: flex-start; gap: 10px;
  padding: 12px 14px; border-radius: var(--radius-sm);
  border-left: 3px solid; margin-bottom: 1rem;
}
.ic-alert-warn   { background: var(--ic-warn-15);       border-color: var(--ic-warn); }
.ic-alert-danger { background: var(--ic-primary-10);    border-color: var(--ic-primary); }
.ic-alert-ok     { background: var(--ic-ok-10);         border-color: var(--ic-ok); }
.ic-alert-info   { background: var(--ic-secondary-10);  border-color: var(--ic-secondary); }
.ic-alert-icon   { font-size: 1rem; flex-shrink: 0; margin-top: 1px; }
.ic-alert-title  { font-weight: 700; font-size: 0.85rem; color: var(--ic-text); margin-bottom: 2px; }
.ic-alert-body   { font-size: 0.78rem; color: var(--ic-text-muted); margin: 0; line-height: 1.4; }

/* --- Empty State --------------------------------- */
.ic-empty { text-align: center; padding: 3rem 2rem; color: var(--ic-text-muted); }
.ic-empty-icon  { font-size: 2.8rem; opacity: 0.35; margin-bottom: 1rem; display: block; }
.ic-empty-title { font-size: 1rem; font-weight: 700; color: var(--ic-text); margin-bottom: 0.4rem; }
.ic-empty-body  { font-size: 0.82rem; opacity: 0.65; max-width: 300px; margin: 0 auto; line-height: 1.5; }

/* --- Page Header --------------------------------- */
.ic-page-header {
  display: flex; align-items: center; justify-content: space-between;
  padding: 0.5rem 0 1.25rem 0;
  border-bottom: 2px solid var(--ic-border);
  margin-bottom: 1.25rem;
}
.ic-page-title {
  font-size: 1.55rem; font-weight: 800; color: var(--ic-text);
  display: flex; align-items: center; gap: 0.45rem; line-height: 1.2;
}
.ic-page-subtitle { font-size: 0.77rem; color: var(--ic-text-muted); margin-top: 3px; }
.ic-status-row { display: flex; gap: 0.7rem; align-items: center; flex-wrap: wrap; }
.ic-status-chip {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 0.70rem; font-weight: 600;
  padding: 4px 10px; border-radius: 20px; white-space: nowrap;
}
.ic-status-chip.ok     { background: var(--ic-ok-10);       color: var(--ic-ok); }
.ic-status-chip.warn   { background: var(--ic-warn-15);      color: #8B6914; }
.ic-status-chip.error  { background: var(--ic-primary-10);   color: var(--ic-primary); }
.ic-status-chip.period { background: var(--ic-secondary-10); color: var(--ic-secondary); }

/* --- Divider ------------------------------------- */
.ic-divider { border: none; border-top: 1px solid var(--ic-border); margin: 1.8rem 0; }

/* --- Charts spacing ------------------------------ */
[data-testid="stVegaLiteChart"] {
  margin-bottom: 0.5rem;
}
.ic-section + [data-testid="column"] [data-testid="stVegaLiteChart"],
[data-testid="column"] [data-testid="stVegaLiteChart"] {
  margin-top: 0.3rem;
}

/* --- Missions Panel ------------------------------ */
.ic-mission {
  background: linear-gradient(135deg, var(--ic-warn-15) 0%, rgba(255,255,255,0) 80%);
  border: 1.5px solid var(--ic-warn);
  border-radius: var(--radius);
  padding: 1.2rem 1.4rem 1.1rem;
  margin-bottom: 1.4rem;
}
.ic-mission-header {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 0.65rem;
}
.ic-mission-title {
  font-size: 0.88rem; font-weight: 800; color: var(--ic-text);
  letter-spacing: 0.01em;
}
.ic-mission-counter {
  font-size: 0.70rem; font-weight: 700;
  background: var(--ic-warn-15); color: #8B6914;
  padding: 3px 10px; border-radius: 20px;
}
.ic-mission-product {
  font-size: 1.05rem; font-weight: 700; color: var(--ic-text); margin-bottom: 3px;
}
.ic-mission-meta {
  font-size: 0.75rem; color: var(--ic-text-muted); margin-bottom: 0;
}
.ic-mission-done {
  display: flex; align-items: center; gap: 0.75rem;
  background: var(--ic-ok-10); border: 1.5px solid var(--ic-ok);
  border-radius: var(--radius); padding: 1rem 1.4rem; margin-bottom: 1.4rem;
}
.ic-mission-done-icon { font-size: 1.8rem; }
.ic-mission-done-title { font-size: 0.95rem; font-weight: 800; color: var(--ic-ok); }
.ic-mission-done-body  { font-size: 0.78rem; color: var(--ic-text-muted); margin: 0; }

/* --- Gastos / Inversiones Panel ------------------ */
.ic-gasto-row {
  display: grid; grid-template-columns: auto 1fr auto auto;
  align-items: center; gap: 0.75rem;
  padding: 0.6rem 0.9rem;
  border-bottom: 1px solid var(--ic-border);
  font-size: 0.82rem;
}
.ic-gasto-row:last-child { border-bottom: none; }
.ic-gasto-fecha  { color: var(--ic-text-muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
.ic-gasto-detalle { color: var(--ic-text); font-weight: 500; }
.ic-gasto-monto  { color: var(--ic-primary); font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap; }
.ic-gasto-table {
  border: 1px solid var(--ic-border); border-radius: var(--radius-sm);
  overflow: hidden; margin-top: 0.8rem; margin-bottom: 1rem;
}
.ic-patrimonio {
  background: linear-gradient(135deg, var(--ic-secondary-10) 0%, rgba(255,255,255,0) 80%);
  border: 1.5px solid var(--ic-secondary);
  border-radius: var(--radius); padding: 1rem 1.4rem; margin-top: 1rem;
  display: flex; align-items: baseline; gap: 0.6rem;
}
.ic-patrimonio-label { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.07em; font-weight: 600; color: var(--ic-text-muted); }
.ic-patrimonio-value { font-size: 1.55rem; font-weight: 800; color: var(--ic-text); }

/* --- Tables -------------------------------------- */
[data-testid="stDataFrame"] {
  border-radius: var(--radius-sm) !important;
  border: 1px solid var(--ic-border) !important;
  overflow: hidden !important;
}

/* --- Metrics (legacy) ---------------------------- */
[data-testid="stMetricValue"] {
  font-size: 1.55rem !important; font-weight: 800 !important;
  color: var(--ic-text) !important;
}
[data-testid="stMetricLabel"] p {
  font-size: 0.72rem !important; text-transform: uppercase !important;
  letter-spacing: 0.07em !important; font-weight: 600 !important;
  color: var(--ic-text-muted) !important;
}

/* --- Buttons ------------------------------------- */
/* Default (secondary) buttons: dark text on light bg */
.stButton > button,
[data-testid="stDownloadButton"] > button,
.stDownloadButton > button {
  border-radius: var(--radius-sm) !important;
  font-weight: 500 !important;
  color: var(--ic-text) !important;
}
/* Primary buttons: white text on red bg */
.stButton > button[kind="primary"],
.stButton > button[data-testid="baseButton-primary"] {
  background: var(--ic-primary) !important;
  border-color: var(--ic-primary) !important;
  border-radius: var(--radius-sm) !important;
  font-weight: 600 !important;
  color: #FFFFFF !important;
  transition: var(--transition) !important;
}
.stButton > button[kind="primary"]:hover,
.stButton > button[data-testid="baseButton-primary"]:hover {
  background: #C1101C !important;
  border-color: #C1101C !important;
  box-shadow: 0 4px 14px rgba(230,57,70,0.28) !important;
  color: #FFFFFF !important;
}
/* Sidebar buttons: override the global white-text rule for ALL button elements
   (includes file-uploader "Browse files", number-input steppers, date pickers, etc.) */
[data-testid="stSidebar"] button {
  color: var(--ic-text) !important;
}
[data-testid="stSidebar"] .stButton > button,
[data-testid="stSidebar"] [data-testid="stDownloadButton"] > button {
  background: rgba(255,255,255,0.90) !important;
  border: 1px solid rgba(255,255,255,0.30) !important;
}
[data-testid="stSidebar"] .stButton > button:hover,
[data-testid="stSidebar"] [data-testid="stDownloadButton"] > button:hover {
  background: #FFFFFF !important;
  color: var(--ic-primary) !important;
}
/* Primary buttons inside sidebar: white text on red bg */
[data-testid="stSidebar"] .stButton > button[kind="primary"],
[data-testid="stSidebar"] .stButton > button[data-testid="baseButton-primary"] {
  background: var(--ic-primary) !important;
  border-color: var(--ic-primary) !important;
  color: #FFFFFF !important;
}
[data-testid="stSidebar"] .stButton > button[kind="primary"]:hover,
[data-testid="stSidebar"] .stButton > button[data-testid="baseButton-primary"]:hover {
  background: #C1101C !important;
  border-color: #C1101C !important;
  color: #FFFFFF !important;
}
/* Sidebar select/dropdown popover: dark text on white bg */
[data-testid="stSidebar"] [data-baseweb="select"] [role="option"],
[data-testid="stSidebar"] [data-baseweb="popover"],
[data-testid="stSidebar"] [data-baseweb="popover"] * {
  color: var(--ic-text) !important;
}

/* --- Expanders ----------------------------------- */
[data-testid="stExpander"] {
  border: 1px solid var(--ic-border) !important;
  border-radius: var(--radius-sm) !important;
  overflow: hidden !important;
  background: var(--ic-surface) !important;
}

/* --- Responsive breakpoints --------------------- */
@media (max-width: 1100px) {
  .ic-kpi-value { font-size: clamp(0.95rem, 1.3vw, 1.3rem); }
  .ic-kpi-card  { padding: 0.85rem 0.95rem 0.8rem 0.95rem; }
}
@media (max-width: 768px) {
  .main > .block-container { padding-left: 1rem !important; padding-right: 1rem !important; }
  .ic-kpi-value { font-size: 0.95rem; }
  .ic-kpi-card  { padding: 0.7rem 0.8rem; }
  .ic-kpi-icon  { font-size: 1rem; margin-bottom: 4px; }
  .ic-kpi-label { font-size: 0.58rem; letter-spacing: 0.06em; }
}
</style>
"""

CSS_GLOBAL = _CSS_TOKENS + _CSS_RULES


def aplicar_estilos():
    """Inyecta el CSS global en la app. Llamar una sola vez en app.py."""
    st.markdown(CSS_GLOBAL, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Componentes HTML — Design System
# ---------------------------------------------------------------------------

def kpi_card(
    icon: str,
    label: str,
    value: str,
    delta: str | None = None,
    delta_positivo: bool | None = None,
    color_acento: str | None = None,
) -> None:
    """
    Renderiza una tarjeta KPI estilizada.

    Args:
        icon:            Emoji o carácter unicode.
        label:           Etiqueta descriptiva (se muestra en mayúsculas).
        value:           Valor ya formateado como string.
        delta:           Texto de variación opcional.
        delta_positivo:  True=verde, False=rojo, None=gris.
        color_acento:    Color hex para el borde superior.
    """
    acento = color_acento or COLORES["primario"]
    if delta:
        cls  = "positive" if delta_positivo is True else ("negative" if delta_positivo is False else "neutral")
        sign = "▲" if delta_positivo is True else ("▼" if delta_positivo is False else "—")
        delta_html = f'<div class="ic-delta {cls}">{sign} {delta}</div>'
    else:
        delta_html = ""
    st.markdown(
        f'<div class="ic-kpi-card" style="border-top:3px solid {acento}">'
        f'<span class="ic-kpi-icon">{icon}</span>'
        f'<div class="ic-kpi-label">{label}</div>'
        f'<div class="ic-kpi-value">{value}</div>'
        f'{delta_html}</div>',
        unsafe_allow_html=True,
    )


def section_header(titulo: str, icono: str = "", subtitulo: str = "") -> None:
    """Renderiza un encabezado de sección con borde inferior consistente."""
    icon_html = f'<span class="ic-section-icon">{icono}</span>' if icono else ""
    sub_html  = f'<p class="ic-section-sub">{subtitulo}</p>' if subtitulo else ""
    st.markdown(
        f'<div class="ic-section">{icon_html}<div>'
        f'<h2 class="ic-section-title">{titulo}</h2>{sub_html}'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def badge(texto: str, tipo: str = "info") -> str:
    """Retorna HTML de un badge/chip. tipo: 'ok' | 'warn' | 'danger' | 'info'."""
    return f'<span class="ic-badge ic-badge-{tipo}">{texto}</span>'


def alert_callout(
    titulo: str,
    mensaje: str,
    tipo: str = "warn",
    icono: str = "",
) -> None:
    """Renderiza un callout/alerta destacado. tipo: 'ok' | 'warn' | 'danger' | 'info'."""
    _iconos = {"ok": "✅", "warn": "⚠️", "danger": "🚫", "info": "ℹ️"}
    icono = icono or _iconos.get(tipo, "ℹ️")
    st.markdown(
        f'<div class="ic-alert ic-alert-{tipo}">'
        f'<span class="ic-alert-icon">{icono}</span>'
        f'<div><div class="ic-alert-title">{titulo}</div>'
        f'<p class="ic-alert-body">{mensaje}</p></div></div>',
        unsafe_allow_html=True,
    )


def empty_state(icono: str, titulo: str, mensaje: str) -> None:
    """Renderiza un estado vacío centrado con ícono y descripción."""
    st.markdown(
        f'<div class="ic-empty">'
        f'<span class="ic-empty-icon">{icono}</span>'
        f'<div class="ic-empty-title">{titulo}</div>'
        f'<p class="ic-empty-body">{mensaje}</p></div>',
        unsafe_allow_html=True,
    )


def page_header(
    titulo: str,
    subtitulo: str = "",
    chips: list[tuple[str, str]] | None = None,
) -> None:
    """
    Renderiza el encabezado principal de la página.

    Args:
        titulo:    Título de la página.
        subtitulo: Descripción breve.
        chips:     Lista de (texto, tipo) para chips de estado.
                   Ej: [("192 pedidos", "ok"), ("Ene → Jun", "period")]
    """
    sub_html = f'<div class="ic-page-subtitle">{subtitulo}</div>' if subtitulo else ""
    chips_html = ""
    if chips:
        items = "".join(
            f'<span class="ic-status-chip {tipo}">{texto}</span>'
            for texto, tipo in chips
        )
        chips_html = f'<div class="ic-status-row">{items}</div>'
    _logo = logo_img_tag(height=44)
    _title_inner = (
        f'{_logo}' if _logo
        else f'🃏 {titulo}'
    )
    st.markdown(
        f'<div class="ic-page-header">'
        f'<div style="display:flex;flex-direction:column;justify-content:center;">'
        f'<div class="ic-page-title">{_title_inner}</div>'
        f'{sub_html}</div>'
        f'{chips_html}</div>',
        unsafe_allow_html=True,
    )


def ic_divider() -> None:
    """Renderiza un divisor horizontal del design system."""
    st.markdown('<hr class="ic-divider">', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Métricas rápidas (legacy — preferir kpi_card() para nuevas UI)
# ---------------------------------------------------------------------------

def metrica(label: str, valor: Any, delta: Any = None,
            ayuda: str | None = None, formato: str = "clp"):
    """
    Wrapper de st.metric con formato automático de moneda o número.

    Args:
        formato: 'clp' | 'num' | 'pct' | 'raw'
    """
    if formato == "clp":
        val_str = fmt_clp(valor)
        delta_str = fmt_clp(delta) if delta is not None else None
    elif formato == "pct":
        val_str = fmt_pct(valor)
        delta_str = fmt_pct(delta) if delta is not None else None
    elif formato == "num":
        val_str = fmt_num(valor)
        delta_str = fmt_num(delta) if delta is not None else None
    else:
        val_str = str(valor)
        delta_str = str(delta) if delta is not None else None

    st.metric(label=label, value=val_str, delta=delta_str, help=ayuda)


# ---------------------------------------------------------------------------
# Gráficos Altair — Tema consistente Intercards
# ---------------------------------------------------------------------------

def _aplicar_tema(chart: alt.Chart, titulo: str, height: int) -> alt.Chart:
    """Aplica configuración visual estándar de Intercards a cualquier Chart Altair."""
    return (
        chart
        .properties(
            title=alt.Title(text=titulo, anchor="start", offset=14),
            height=height,
            autosize=alt.AutoSizeParams(type="fit", contains="padding"),
            padding={"top": 30, "left": 5, "right": 5, "bottom": 5},
        )
        .configure_axis(
            labelFontSize=11, titleFontSize=12,
            labelColor=COLORES["muted"], titleColor=COLORES["muted"],
            gridColor="#EEEFF2",
            domainColor=COLORES["borde"], tickColor=COLORES["borde"],
            labelFont="system-ui, sans-serif",
            titleFont="system-ui, sans-serif",
            labelLimit=180,
        )
        .configure_title(
            fontSize=14, fontWeight=700,
            color=COLORES["texto"], font="system-ui, sans-serif",
        )
        .configure_view(strokeWidth=0)
        .configure_legend(
            labelFontSize=11, titleFontSize=11,
            labelColor=COLORES["texto"], titleColor=COLORES["muted"],
        )
    )


def grafico_barras(
    df: pd.DataFrame,
    x: str,
    y: str,
    titulo: str = "",
    color: str | None = None,
    tooltip: list[str] | None = None,
    ordenar: bool = True,
    horizontal: bool = False,
    height: int = 380,
    x_tipo: str = "N",
    x_titulo: str | None = None,
    y_titulo: str | None = None,
    x_formato: str | None = None,
    y_formato: str | None = None,
    label_limite: int = 220,
    label_angulo: int | None = None,
) -> alt.Chart:
    """
    Genera un gráfico de barras Altair con el tema Intercards.

    Args:
        x_tipo:      Tipo Altair del eje X: "N" nominal, "T" temporal, "O" ordinal.
        x_titulo:    Título del eje X (por defecto, nombre de columna).
        y_titulo:    Título del eje Y (por defecto, nombre de columna).
        x_formato:   D3 format string para etiquetas del eje X (ej: "%d/%m").
        y_formato:   D3 format string para etiquetas del eje Y (ej: "~s", ",.0f").
        label_limite: Máx. píxeles para etiquetas de texto en el eje de categorías.
        label_angulo: Ángulo de las etiquetas del eje X en barras verticales.
    """
    color   = color or COLORES["primario"]
    tooltip = tooltip or [x, y]

    # Format the y column in tooltip when a number format is given
    if y_formato:
        tooltip = [
            alt.Tooltip(f"{f}:Q", format=y_formato, title=f) if f == y else f
            for f in tooltip
        ]

    # Only sort by value for nominal encoding; temporal/ordinal keep natural order
    orden = alt.SortField(y, order="descending") if (ordenar and x_tipo == "N") else None

    # Para ejes temporales con formato: convertir a etiquetas ordinales para que
    # Altair muestre exactamente un tick por punto (sin interpolación de fechas).
    _use_ordinal = (x_tipo == "T" and x_formato is not None and not horizontal)
    if _use_ordinal:
        df = df.copy().sort_values(x)
        df["_x_label"] = pd.to_datetime(df[x], errors="coerce").dt.strftime(x_formato)
        _x_col, _x_enc_tipo = "_x_label", "O"
    else:
        _x_col, _x_enc_tipo = x, x_tipo

    if horizontal:
        x_ax = alt.Axis(format=y_formato) if y_formato else alt.Axis()
        y_ax = alt.Axis(labelLimit=label_limite)
        enc_x = alt.X(f"{y}:Q", title=y_titulo or y, axis=x_ax)
        enc_y = alt.Y(f"{x}:{x_tipo}", sort="-x", title=x_titulo or x, axis=y_ax)
    else:
        _angulo = label_angulo if label_angulo is not None else (-30 if x_tipo == "N" else 0)
        _ax_kwargs: dict = dict(labelLimit=label_limite, labelAngle=_angulo)
        if x_tipo != "T" and x_formato:
            _ax_kwargs["format"] = x_formato
        x_ax = alt.Axis(**_ax_kwargs)
        y_ax = alt.Axis(format=y_formato) if y_formato else alt.Axis()
        enc_x = alt.X(f"{_x_col}:{_x_enc_tipo}", sort=None if _use_ordinal else orden,
                      title=x_titulo or x, axis=x_ax)
        enc_y = alt.Y(f"{y}:Q", title=y_titulo or y, axis=y_ax)

    chart = (
        alt.Chart(df)
        .mark_bar(color=color, cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(x=enc_x, y=enc_y, tooltip=tooltip)
    )
    return _aplicar_tema(chart, titulo, height)


def grafico_linea(
    df: pd.DataFrame,
    x: str,
    y: str,
    color_campo: str | None = None,
    titulo: str = "",
    tooltip: list[str] | None = None,
    height: int = 340,
    x_titulo: str | None = None,
    y_titulo: str | None = None,
    x_formato: str | None = None,
    y_formato: str | None = None,
) -> alt.Chart:
    """
    Genera un gráfico de línea temporal Altair con el tema Intercards.

    Args:
        color_campo: Columna para generar una línea por cada valor único.
        x_titulo:    Título del eje X (por defecto, nombre de columna).
        y_titulo:    Título del eje Y (por defecto, nombre de columna).
        x_formato:   D3 time format para etiquetas del eje X (ej: "%b %Y", "%Y").
        y_formato:   D3 format string para el eje Y (ej: "~s", ",.0f").
        height:      Altura en píxeles.
    """
    tooltip = tooltip or [x, y]
    if y_formato:
        tooltip = [
            alt.Tooltip(f"{f}:Q", format=y_formato, title=f) if f == y else f
            for f in tooltip
        ]
    # Convertir eje temporal a ordinal con etiquetas pre-formateadas para evitar
    # que Altair interpole ticks extra (ej: "Feb 2026" repetido).
    _df = df
    if x_formato:
        _df = df.copy().sort_values(x)
        _df["_x_label"] = pd.to_datetime(_df[x], errors="coerce").dt.strftime(x_formato)
        _x_field = "_x_label"
        _x_enc = alt.X("_x_label:O", sort=None, title=x_titulo or x,
                       axis=alt.Axis(labelAngle=-30))
    else:
        _x_field = x
        _x_enc = alt.X(f"{x}:T", title=x_titulo or x,
                       axis=alt.Axis(labelAngle=-30))

    enc_color = (
        alt.Color(f"{color_campo}:N", scale=alt.Scale(range=PALETA_CHARTS))
        if color_campo
        else alt.value(COLORES["primario"])
    )
    y_ax = alt.Axis(format=y_formato) if y_formato else alt.Axis()
    chart = (
        alt.Chart(_df)
        .mark_line(
            point=alt.OverlayMarkDef(filled=True, size=55),
            strokeWidth=2.5,
        )
        .encode(
            x=_x_enc,
            y=alt.Y(f"{y}:Q", title=y_titulo or y, axis=y_ax),
            color=enc_color,
            tooltip=tooltip,
        )
    )
    return _aplicar_tema(chart, titulo, height)


def grafico_dona(
    df: pd.DataFrame,
    categoria: str,
    valor: str,
    titulo: str = "",
    height: int = 320,
    valor_formato: str | None = None,
) -> alt.Chart:
    """Genera un gráfico de dona (arc) Altair con el tema Intercards."""
    tt = [
        alt.Tooltip(f"{categoria}:N", title=categoria),
        alt.Tooltip(f"{valor}:Q", title=valor, format=valor_formato or ",.0f"),
    ]
    chart = (
        alt.Chart(df)
        .mark_arc(innerRadius=52, outerRadius=98)
        .encode(
            theta=alt.Theta(f"{valor}:Q"),
            color=alt.Color(
                f"{categoria}:N",
                scale=alt.Scale(range=PALETA_CHARTS),
                legend=alt.Legend(title=None, orient="bottom", columns=2),
            ),
            tooltip=tt,
        )
    )
    return _aplicar_tema(chart, titulo, height)



# ---------------------------------------------------------------------------
# Tablas estilizadas
# ---------------------------------------------------------------------------

def tabla_coloreada(
    df: pd.DataFrame,
    col_color: str | None = None,
    mapa_colores: dict[str, str] | None = None,
) -> pd.DataFrame.style:
    """
    Devuelve un Styler de pandas con coloreo condicional opcional.

    Args:
        col_color:    Columna cuyos valores se usan para colorear filas.
        mapa_colores: {valor: color_hex}. Ej: {'Faltante': '#FF6B6B'}
    """
    estilos = []

    def _colorear_fila(row):
        if col_color and mapa_colores and row.get(col_color) in mapa_colores:
            color = mapa_colores[row[col_color]]
            return [f"background-color: {color}20; color: {color}" ] * len(row)
        return [""] * len(row)

    return df.style.apply(_colorear_fila, axis=1)


# ---------------------------------------------------------------------------
# Utilidades de descarga
# ---------------------------------------------------------------------------

def boton_descarga_csv(
    df: pd.DataFrame,
    nombre_archivo: str,
    label: str = "⬇️ Descargar CSV",
    sep: str = ";",
    encoding: str = "utf-8-sig",
) -> None:
    """
    Renderiza un botón de descarga de Streamlit para un DataFrame como CSV.
    Usa utf-8-sig para compatibilidad con Excel en Windows.
    """
    csv_bytes = df.to_csv(index=False, sep=sep).encode(encoding)
    st.download_button(
        label=label,
        data=csv_bytes,
        file_name=nombre_archivo,
        mime="text/csv",
    )
