"""
app.py
======
Punto de entrada de la aplicación Streamlit de Intercards Analytics.

Para ejecutar:
    streamlit run app.py

Estructura de la app:
  - Sidebar:  carga de archivos + filtros globales de fecha
  - Pestaña 1: 📊 Dashboard Ventas
  - Pestaña 2: 📦 Inventario
  - Pestaña 3: ✏️  Editor de Inventario
  - Pestaña 4: 🔄 Rotación
  - Pestaña 5: ⚙️  Configuración

Para agregar una nueva pestaña o KPI:
  1. Crea (o reutiliza) una función en modules/kpis_ventas.py o kpis_inventario.py.
  2. Importa la función aquí.
  3. Agrega una nueva entrada en la lista `tabs` y renderiza el contenido.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Asegurar que el directorio raíz de la app esté en el path
sys.path.insert(0, str(Path(__file__).parent))

from modules.data_loader import (
    DATA_DIR,
    cargar_inventario,
    cargar_ventas,
    _ultimo_archivo,
    listar_archivos,
    PATRON_VENTAS,
    PATRON_INVENTARIO,
)
from modules import kpis_ventas as kv
from modules import kpis_inventario as ki
from modules.editor_inventario import render_editor
from modules.docs import render_docs
from modules.resumen import render_resumen
from modules.insumos import render_insumos
from modules.conteo_stock import render_conteo_stock
from modules.singles import render_singles, aplicar_singles_nuevos
from modules.database import (
    GastosDB, InversionesDB, ActivosDB, RecurrentesDB, InventarioEditsDB,
    IngresosDB, IngresosRecurrentesDB, config_get, config_set, SnapshotDB,
    RemuneracionesDB, MetaVentasDB, PresupuestoDB, CajaChicaDB,
)
from modules.caja_chica import render_caja_chica
from modules.finanzas import (
    calcular_estado_resultados,
    calcular_punto_equilibrio,
    calcular_flujo_caja,
    calcular_comision_ventas,
)
from modules.importador_ml import (
    parsear_reporte_ml,
    filtrar_nuevos_ml,
    df_a_registros_gasto,
    ErrorFormatoML,
)
from modules.utils import (
    aplicar_estilos,
    boton_descarga_csv,
    fmt_clp,
    fmt_num,
    fmt_pct,
    grafico_barras,
    grafico_linea,
    grafico_dona,
    metrica,
    COLORES,
    kpi_card,
    section_header,
    alert_callout,
    empty_state,
    page_header,
    ic_divider,
    logo_b64,
)

# ---------------------------------------------------------------------------
# Configuración de la página
# ---------------------------------------------------------------------------
_LOGO_PATH = Path(__file__).parent / "assets" / "logo_intercards.png"
try:
    from PIL import Image as _PILImage
    _page_icon = _PILImage.open(_LOGO_PATH) if _LOGO_PATH.exists() else "🃏"
except Exception:
    _page_icon = "🃏"

st.set_page_config(
    page_title="Intercards Analytics",
    page_icon=_page_icon,
    layout="wide",
    initial_sidebar_state="expanded",
)
aplicar_estilos()

# ---------------------------------------------------------------------------
# Caché de datos (se invalida si cambian los archivos fuente)
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def _get_ventas(ruta: str) -> pd.DataFrame:
    return cargar_ventas(Path(ruta))


@st.cache_data(show_spinner=False)
def _get_inventario(ruta: str) -> pd.DataFrame:
    return cargar_inventario(Path(ruta))


# ---------------------------------------------------------------------------
# Lista de misiones — completar precios de costo
# ---------------------------------------------------------------------------

def _label_variante(var: pd.Series) -> str:
    """Construye un label legible para una variante a partir de sus propiedades.

    Combina los pares (nombre_propiedad, valor_propiedad) de las 3 columnas
    posibles: prop1_nombre/prop1_valor, prop2_nombre/prop2_valor, prop3_nombre/prop3_valor.
    Resultado ejemplo: "Idioma: EN / Tamaño: Grande"
    """
    parts = []
    for nombre_col, valor_col in [
        ("prop1_nombre", "prop1_valor"),
        ("prop2_nombre", "prop2_valor"),
        ("prop3_nombre", "prop3_valor"),
    ]:
        valor = str(var.get(valor_col, "") or "").strip()
        if not valor:
            continue
        nombre = str(var.get(nombre_col, "") or "").strip()
        parts.append(f"{nombre}: {valor}" if nombre else valor)
    return " / ".join(parts)


def _render_misiones_costo() -> None:
    """
    Panel de misiones: guía al usuario para llenar el precio de costo
    de todos los productos que aún no lo tienen.
    Muestra todas las variantes de un producto con inputs individuales.
    Opera sobre st.session_state['df_inv_editado'] directamente.
    """
    df = st.session_state["df_inv_editado"]

    # Inicializar set de saltadas en session_state
    if "misiones_saltadas" not in st.session_state:
        st.session_state["misiones_saltadas"] = set()

    # Contar variantes totales y sin costo
    total_variantes = len(df)
    df_sin = ki.variantes_sin_costo(df)
    total_sin = len(df_sin)
    completados = total_variantes - total_sin

    # Productos únicos sin costo (para avanzar de producto en producto)
    prods_sin = df_sin["url_id"].unique()

    # ---- Todo completado -----------------------------------------------
    if total_sin == 0:
        st.markdown(
            '<div class="ic-mission-done">'
            '<span class="ic-mission-done-icon">🏆</span>'
            '<div>'
            '<div class="ic-mission-done-title">¡Misiones completas!</div>'
            '<p class="ic-mission-done-body">'
            f'Las {total_variantes} variantes tienen precio de costo. '
            'El cálculo de márgenes es preciso.'
            '</p></div></div>',
            unsafe_allow_html=True,
        )
        st.session_state["misiones_saltadas"] = set()
        return

    # ---- Determinar producto actual (saltando los saltados) -------------
    saltadas = st.session_state["misiones_saltadas"]
    pendientes = [uid for uid in prods_sin if uid not in saltadas]

    # Si se saltaron todos, reiniciar ciclo
    if not pendientes:
        st.session_state["misiones_saltadas"] = set()
        pendientes = list(prods_sin)

    uid_actual = pendientes[0]

    # Todas las variantes de este producto sin costo
    variantes = df_sin[df_sin["url_id"] == uid_actual].reset_index(drop=True)
    nombre_prod = variantes.iloc[0]["nombre"]

    # ---- Barra de progreso ---------------------------------------------
    pct = completados / total_variantes if total_variantes > 0 else 0.0

    st.markdown(
        f'<div class="ic-mission">'
        f'<div class="ic-mission-header">'
        f'<span class="ic-mission-title">🎯 Lista de misiones — Precios de costo</span>'
        f'<span class="ic-mission-counter">{completados} / {total_variantes} variantes</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
    st.progress(pct)

    # ---- Tarjeta del producto actual ------------------------------------
    cat = variantes.iloc[0].get("categorias", "") or ""
    cat_label = cat.split(">")[0].strip() if cat else "Sin categoría"

    st.markdown(
        f'<p class="ic-mission-product">{nombre_prod}</p>'
        f'<p class="ic-mission-meta">Categoría: {cat_label} &nbsp;·&nbsp; '
        f'{len(variantes)} variante{"s" if len(variantes) > 1 else ""} sin costo</p>',
        unsafe_allow_html=True,
    )

    # ---- Inputs por variante -------------------------------------------
    costos_ingresados: dict[int, int] = {}

    for i, (_, var) in enumerate(variantes.iterrows()):
        label_var = _label_variante(var) or f"Variante {i + 1}"
        precio_base = var.get("precio", 0) or 0
        precio_promo = var.get("precio_promo", 0) or 0
        precio_venta = precio_promo if pd.notna(precio_promo) and precio_promo > 0 else precio_base
        precio_label = fmt_clp(precio_venta) if precio_venta else "—"

        col_lbl, col_inp = st.columns([2, 3])
        with col_lbl:
            st.markdown(
                f'<div style="padding-top:0.6rem;">'
                f'<span style="font-weight:600;font-size:0.9rem;">{label_var}</span>'
                f'<br><span style="font-size:0.75rem;color:#6B7A8D;">'
                f'Precio de venta: {precio_label}</span></div>',
                unsafe_allow_html=True,
            )
        with col_inp:
            val = st.number_input(
                f"Costo {label_var}",
                min_value=0,
                value=0,
                step=100,
                key=f"mision_costo_{uid_actual}_{i}",
                label_visibility="collapsed",
            )
            costos_ingresados[i] = val

    # ---- Botones guardar / saltar --------------------------------------
    col_save, col_skip = st.columns(2)
    with col_save:
        if st.button("💾 Guardar costos", key=f"mision_save_{uid_actual}",
                      type="primary", width="stretch"):
            alguno_valido = any(v > 0 for v in costos_ingresados.values())
            if not alguno_valido:
                st.warning("Ingresa al menos un costo mayor a 0.")
            else:
                # Aplicar cada costo a la fila correcta del df original
                df_edit = st.session_state["df_inv_editado"]
                # Obtener los índices reales de las variantes sin costo de este producto
                mask_prod = (df_edit["url_id"] == uid_actual) & (
                    df_edit["costo"].isna() | (df_edit["costo"] <= 0)
                )
                indices_reales = df_edit.index[mask_prod].tolist()

                for i, idx_real in enumerate(indices_reales):
                    costo_val = costos_ingresados.get(i, 0)
                    if costo_val > 0:
                        df_edit.at[idx_real, "costo"] = float(costo_val)

                st.session_state["misiones_saltadas"].discard(uid_actual)
                st.rerun()
    with col_skip:
        if st.button("⏭ Saltar", key=f"mision_skip_{uid_actual}",
                      width="stretch"):
            st.session_state["misiones_saltadas"].add(uid_actual)
            st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)




with st.sidebar:
    _logo_b64 = logo_b64()
    if _logo_b64:
        st.markdown(
            f'<div style="padding:1.4rem 1.2rem 1rem;text-align:center;">'
            f'<img src="data:image/png;base64,{_logo_b64}" '
            f'style="max-width:180px;width:100%;height:auto;" alt="Intercards">'
            f'</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div style="padding:1rem 0.5rem 0.6rem;text-align:center;">'
            '<span style="font-size:2rem;">🃏</span>'
            '<div style="font-size:1rem;font-weight:800;color:rgba(255,255,255,0.92);'
            'letter-spacing:0.05em;margin-top:4px;">INTERCARDS</div>'
            '</div>',
            unsafe_allow_html=True,
        )
    st.markdown("## 📂 Archivos de datos")

    # --- Snapshot activo ---
    _snap_db = SnapshotDB()
    _snaps_lista = _snap_db.listar()

    # Inicializar snapshot activo: el más reciente si no hay uno en sesión
    if "snapshot_id_activo" not in st.session_state:
        if _snaps_lista:
            st.session_state["snapshot_id_activo"] = _snaps_lista[0]["id"]
        else:
            st.session_state["snapshot_id_activo"] = None

    _snap_activo_id = st.session_state["snapshot_id_activo"]
    _snap_activo    = _snap_db.obtener(_snap_activo_id) if _snap_activo_id else None

    if _snap_activo:
        import datetime as _dt
        _ts_disp = _snap_activo["timestamp"][:16].replace("T", " ")
        st.markdown(f"**Snapshot activo**")
        st.caption(f"📅 {_ts_disp}  —  {_snap_activo['nombre']}")
    else:
        st.caption("Sin snapshot activo. Ve a **📁 Archivos** para subir datos.")

    if _snaps_lista:
        st.markdown("**Cambiar snapshot:**")
        for _s in _snaps_lista[:8]:
            _ts_s   = _s["timestamp"][:16].replace("T", " ")
            _label  = f"{_ts_s}  —  {_s['nombre']}"
            _is_act = _s["id"] == _snap_activo_id
            if st.button(
                _label,
                key=f"sb_snap_{_s['id']}",
                type="primary" if _is_act else "secondary",
                use_container_width=True,
            ):
                if not _is_act:
                    st.session_state["snapshot_id_activo"] = _s["id"]
                    st.session_state.pop("df_inv_editado", None)
                    st.cache_data.clear()
                    st.rerun()

    st.divider()

    # ── Carga de datos desde el snapshot activo ───────────────────────────
    df_ventas         = None
    df_inventario     = None
    error_ventas      = None
    error_inventario  = None
    ruta_inv_original = None

    if _snap_activo:
        _ruta_v   = _snap_activo["ruta_ventas"]
        _ruta_i   = _snap_activo["ruta_inventario"]
        ruta_inv_original = Path(_ruta_i)

        try:
            df_ventas = _get_ventas(_ruta_v)
        except Exception as _e:
            error_ventas = str(_e)

        try:
            df_inventario = _get_inventario(_ruta_i)
        except Exception as _e:
            error_inventario = str(_e)

    # ── Filtro global de fecha y granularidad ─────────────────────────────
    _gf_hoy_s = pd.Timestamp.today().normalize()
    if "gf_inicio" not in st.session_state:
        st.session_state["gf_inicio"] = (_gf_hoy_s - pd.Timedelta(days=29)).date()
        st.session_state["gf_fin"]    = _gf_hoy_s.date()
        st.session_state["gf_preset"] = "30 días"
        st.session_state["gf_gen"]    = 0
        st.session_state["gf_gran"]   = "ME"

    st.markdown("### 📅 Período de análisis")
    _gf_mes_ini_s   = _gf_hoy_s.replace(day=1)
    _gf_mes_ant_s   = _gf_mes_ini_s - pd.Timedelta(days=1)
    _gf_mes_ant_i_s = _gf_mes_ant_s.replace(day=1)
    _gf_3m_s        = (_gf_hoy_s - pd.DateOffset(months=3) + pd.Timedelta(days=1)).normalize()
    _gf_anio_s      = _gf_hoy_s.replace(month=1, day=1)
    # Fecha mínima de los datos (para preset "Todo")
    _gf_min_data = pd.Timestamp("2020-01-01")
    if df_ventas is not None and "fecha" in df_ventas.columns:
        _gf_min_data = df_ventas["fecha"].min()
        if pd.isna(_gf_min_data):
            _gf_min_data = pd.Timestamp("2020-01-01")
        _gf_min_data = _gf_min_data.normalize()

    _GF_PS = [
        ("Hoy",       _gf_hoy_s,                              _gf_hoy_s),
        ("Ayer",      _gf_hoy_s - pd.Timedelta(days=1),       _gf_hoy_s - pd.Timedelta(days=1)),
        ("7 días",    _gf_hoy_s - pd.Timedelta(days=6),       _gf_hoy_s),
        ("30 días",   _gf_hoy_s - pd.Timedelta(days=29),      _gf_hoy_s),
        ("Este mes",  _gf_mes_ini_s,                          _gf_hoy_s),
        ("Mes ant.",  _gf_mes_ant_i_s,                        _gf_mes_ant_s),
        ("3 meses",   _gf_3m_s,                               _gf_hoy_s),
        ("Este año",  _gf_anio_s,                             _gf_hoy_s),
        ("Todo",      _gf_min_data,                           _gf_hoy_s),
    ]
    for _gfi in range(0, len(_GF_PS), 2):
        _gf_pair  = _GF_PS[_gfi:_gfi + 2]
        _gf_pcols = st.columns(len(_gf_pair))
        for _gfpc, (_gfpl, _gfps, _gfpe) in zip(_gf_pcols, _gf_pair):
            with _gfpc:
                if st.button(
                    _gfpl,
                    key=f"gfp_{_gfpl}",
                    type="primary" if st.session_state.get("gf_preset") == _gfpl else "secondary",
                    width="stretch",
                ):
                    st.session_state["gf_inicio"] = _gfps.date()
                    st.session_state["gf_fin"]    = _gfpe.date()
                    st.session_state["gf_preset"] = _gfpl
                    st.session_state["gf_gen"]    = st.session_state.get("gf_gen", 0) + 1
                    st.rerun()
    _gf_gen_sb = st.session_state.get("gf_gen", 0)
    _gf_fi_sb  = st.date_input(
        "Desde",
        value=st.session_state["gf_inicio"],
        key=f"gf_desde_{_gf_gen_sb}",
    )
    _gf_ff_sb  = st.date_input(
        "Hasta",
        value=st.session_state["gf_fin"],
        min_value=_gf_fi_sb,
        key=f"gf_hasta_{_gf_gen_sb}",
    )
    if _gf_fi_sb != st.session_state["gf_inicio"] or _gf_ff_sb != st.session_state["gf_fin"]:
        st.session_state["gf_inicio"] = _gf_fi_sb
        st.session_state["gf_fin"]    = _gf_ff_sb
        st.session_state["gf_preset"] = None

    _GF_GRAN_OPTS = ["Día", "Semana", "Mes", "Trimestre", "Año"]
    _GF_GRAN_MAP  = {"Día": "D", "Semana": "W", "Mes": "ME", "Trimestre": "QE", "Año": "YE"}
    _GF_GRAN_INV  = {v: k for k, v in _GF_GRAN_MAP.items()}
    _gf_gran_lbl  = _GF_GRAN_INV.get(st.session_state.get("gf_gran", "ME"), "Mes")
    _gf_gran_sel  = st.selectbox(
        "Granularidad de gráficos",
        _GF_GRAN_OPTS,
        index=_GF_GRAN_OPTS.index(_gf_gran_lbl),
        key="gf_gran_select",
        help="Define cómo se agrupan los datos temporales en todos los gráficos",
    )
    st.session_state["gf_gran"] = _GF_GRAN_MAP[_gf_gran_sel]

    st.divider()
    st.caption("Intercards Analytics v1.0")

# ---------------------------------------------------------------------------
# Encabezado
# ---------------------------------------------------------------------------

_ventas_name = Path(_snap_activo["ruta_ventas"]).name if _snap_activo else None
_inv_name    = Path(_snap_activo["ruta_inventario"]).name if _snap_activo else None
_chips: list[tuple[str, str]] = []
if _ventas_name:
    _chips.append((f"📊 {_ventas_name}", "ok"))
if _inv_name:
    _chips.append((f"📦 {_inv_name}", "ok"))
page_header(
    "Intercards Analytics",
    subtitulo="Dashboard de ventas e inventario",
    chips=_chips,
)

# ---------------------------------------------------------------------------
# Pestañas principales
# ---------------------------------------------------------------------------

tab_resumen, tab_ventas, tab_inv, tab_gastos, tab_config = st.tabs([
    "🏠 Resumen",
    "📊 Ventas",
    "📦 Inventario",
    "💸 Finanzas",
    "⚙️ Configuración",
])

# Sub-pestañas de Inventario (Editor + Conteo dentro de la misma sección)
with tab_inv:
    _subtab_inv_vista, _subtab_editor, _subtab_conteo, _subtab_singles = st.tabs([
        "📦 Inventario",
        "✏️ Editor",
        "📋 Conteo de stock",
        "🃏 Singles",
    ])

# Sub-pestañas de Configuración (Archivos + Opciones + Docs)
with tab_config:
    _subtab_archivos, _subtab_opciones, _subtab_docs = st.tabs([
        "📁 Archivos",
        "⚙️ Opciones",
        "📚 Documentación",
    ])

# ---------------------------------------------------------------------------
# Persistencia de pestaña activa: restaura la sección después de F5
# Usa sessionStorage para recordar qué pestaña estaba abierta.
# window.parent._ic_tab_ok distingue carga fresca (F5) de reruns de Streamlit.
# ---------------------------------------------------------------------------
import streamlit.components.v1 as _stc
_stc.html("""
<script>
(function () {
    var KEY = 'intercards_tab';
    var INIT = '_ic_tab_ok';

    function doc() { return window.parent.document; }
    function win() { return window.parent; }

    // Los primeros 5 botones de tab son la navegación principal
    function mainTabs() {
        return Array.from(doc().querySelectorAll('[data-baseweb="tab"]')).slice(0, 5);
    }

    function attachListeners(tabs) {
        tabs.forEach(function (tab, idx) {
            if (tab._ic_bound) return;
            tab._ic_bound = true;
            tab.addEventListener('click', function () {
                sessionStorage.setItem(KEY, String(idx));
            });
        });
    }

    function restoreTab() {
        var saved = sessionStorage.getItem(KEY);
        if (!saved || saved === '0') return;
        var idx = parseInt(saved, 10);
        if (isNaN(idx)) return;
        var tabs = mainTabs();
        if (tabs[idx]) tabs[idx].click();
    }

    function init(attempt) {
        var tabs = mainTabs();
        if (tabs.length < 5) {
            if (attempt < 30) setTimeout(function () { init(attempt + 1); }, 150);
            return;
        }
        attachListeners(tabs);
        if (!win()[INIT]) {
            win()[INIT] = true;
            restoreTab();
        }
    }

    setTimeout(function () { init(0); }, 200);
})();
</script>
""", height=0)

# ============================================================
# ARCHIVOS — GESTIÓN DE SNAPSHOTS
# ============================================================
with _subtab_archivos:
    import datetime as _dt

    section_header("Cargar nuevos archivos", icono="📤")
    st.caption(
        "Sube el par de archivos CSV (ventas + inventario) para crear un nuevo snapshot. "
        "Cada snapshot guarda el par de archivos y sus ediciones de forma independiente."
    )

    _arc_nombre = st.text_input(
        "Nombre del snapshot",
        placeholder="Ej: Enero 2025, Post-feria, Stock inicial...",
        key="arc_nombre",
    )

    # Clave dinámica para resetear los uploaders luego de crear un snapshot
    _upload_reset_key = st.session_state.get("arc_upload_reset", 0)

    _arc_col_v, _arc_col_i = st.columns(2)
    with _arc_col_v:
        _arc_ventas = st.file_uploader(
            "CSV de Ventas",
            type=["csv"],
            key=f"arc_upload_ventas_{_upload_reset_key}",
            help="Exportado desde Tiendanube → Pedidos → Exportar",
        )
    with _arc_col_i:
        _arc_inv = st.file_uploader(
            "CSV de Inventario",
            type=["csv"],
            key=f"arc_upload_inv_{_upload_reset_key}",
            help="Exportado desde Tiendanube → Productos → Exportar",
        )

    _arc_ready = _arc_ventas is not None and _arc_inv is not None
    if not _arc_ready and (_arc_ventas or _arc_inv):
        st.warning("⚠️ Debes subir ambos archivos (ventas e inventario) para crear el snapshot.")

    if st.button(
        "✅ Crear snapshot",
        disabled=not _arc_ready,
        type="primary",
        key="arc_crear_btn",
    ):
        _ts_arc = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        # Guardar ventas
        _vbase = Path(_arc_ventas.name).stem
        _vext  = Path(_arc_ventas.name).suffix or ".csv"
        _ruta_v_arc = DATA_DIR / f"{_vbase}_{_ts_arc}{_vext}"
        _ruta_v_arc.write_bytes(_arc_ventas.read())
        # Guardar inventario
        _ibase = Path(_arc_inv.name).stem
        _iext  = Path(_arc_inv.name).suffix or ".csv"
        _ruta_i_arc = DATA_DIR / f"{_ibase}_{_ts_arc}{_iext}"
        _ruta_i_arc.write_bytes(_arc_inv.read())
        # Registrar en DB
        _nombre_arc = _arc_nombre.strip() or _ts_arc
        _nuevo_id = SnapshotDB().crear(_nombre_arc, str(_ruta_v_arc), str(_ruta_i_arc))
        # Activar el nuevo snapshot y resetear uploaders
        st.session_state["snapshot_id_activo"] = _nuevo_id
        st.session_state["arc_upload_reset"]   = _upload_reset_key + 1
        st.session_state.pop("df_inv_editado", None)
        st.cache_data.clear()
        st.success(f"✅ Snapshot «{_nombre_arc}» creado.")
        st.rerun()

    ic_divider()
    section_header("Snapshots existentes", icono="🗂️")

    _snaps_tab = SnapshotDB().listar()
    if not _snaps_tab:
        empty_state("📂", "Sin snapshots", "Sube los archivos CSV arriba para comenzar.")
    else:
        _snap_act_id_tab = st.session_state.get("snapshot_id_activo")
        for _st_snap in _snaps_tab:
            _is_active = _st_snap["id"] == _snap_act_id_tab
            _n_edits_s = InventarioEditsDB().cantidad_cambios(_st_snap["id"])
            _ts_s      = _st_snap["timestamp"][:16].replace("T", " ")
            with st.container(border=True):
                _sc1, _sc2, _sc3 = st.columns([4, 2, 1])
                with _sc1:
                    _badge = " 🟢 **activo**" if _is_active else ""
                    st.markdown(f"**{_st_snap['nombre']}**{_badge}")
                    st.caption(
                        f"📅 {_ts_s}  ·  "
                        f"📊 {Path(_st_snap['ruta_ventas']).name}  ·  "
                        f"📦 {Path(_st_snap['ruta_inventario']).name}"
                    )
                with _sc2:
                    if _n_edits_s > 0:
                        st.caption(f"✏️ {_n_edits_s} edición(es)")
                    else:
                        st.caption("Sin ediciones")
                with _sc3:
                    if not _is_active:
                        if st.button(
                            "Activar",
                            key=f"arc_activar_{_st_snap['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            st.session_state["snapshot_id_activo"] = _st_snap["id"]
                            st.session_state.pop("df_inv_editado", None)
                            st.cache_data.clear()
                            st.rerun()
                    else:
                        st.caption("— activo —")

        ic_divider()
        section_header("Eliminar snapshot", icono="🗑️")
        _del_opts = {s["nombre"]: s["id"] for s in _snaps_tab}
        _del_nombre = st.selectbox(
            "Selecciona snapshot a eliminar",
            list(_del_opts.keys()),
            key="arc_del_select",
        )
        _del_id = _del_opts[_del_nombre]
        _del_confirm = st.checkbox(
            f"Confirmo eliminar «{_del_nombre}» y todas sus ediciones",
            key="arc_del_confirm",
        )
        if st.button(
            "🗑️ Eliminar",
            disabled=not _del_confirm,
            type="secondary",
            key="arc_del_btn",
        ):
            SnapshotDB().eliminar(_del_id)
            if st.session_state.get("snapshot_id_activo") == _del_id:
                _restantes = [s for s in _snaps_tab if s["id"] != _del_id]
                st.session_state["snapshot_id_activo"] = _restantes[0]["id"] if _restantes else None
                st.session_state.pop("df_inv_editado", None)
            st.cache_data.clear()
            st.success(f"Snapshot «{_del_nombre}» eliminado.")
            st.rerun()

# ============================================================
# RESUMEN — SALUD FINANCIERA
# ============================================================
with tab_resumen:
    df_inv_resumen = st.session_state.get("df_inv_editado", df_inventario)
    render_resumen(
        df_ventas,
        df_inv_resumen,
        fecha_inicio=pd.Timestamp(st.session_state["gf_inicio"]),
        fecha_fin=pd.Timestamp(st.session_state["gf_fin"]),
        granularidad=st.session_state.get("gf_gran", "ME"),
    )


# ============================================================
# VENTAS
# ============================================================
with tab_ventas:
    if error_ventas:
        st.error(f"Error al cargar ventas: {error_ventas}")
    elif df_ventas is None:
        empty_state("📂", "Sin datos de ventas", "Sube el CSV de Tiendanube desde el panel lateral.")
    else:
        # ---- Filtro global de fecha ----------------------------------
        _fi_v       = pd.Timestamp(st.session_state["gf_inicio"])
        _ff_v       = pd.Timestamp(st.session_state["gf_fin"])
        _gran_v     = st.session_state.get("gf_gran", "ME")
        _gran_labels_v = {"D": "día", "W": "semana", "ME": "mes", "QE": "trimestre", "YE": "año"}
        _gran_label_v  = _gran_labels_v.get(_gran_v, "período")

        df_v = kv.filtrar_por_fechas(df_ventas, _fi_v, _ff_v)
        if df_v.empty:
            ic_divider()
            empty_state("🔍", "Sin ventas en este período",
                        "Elige un rango de fechas diferente o carga más datos.")
        else:
            kpis = kv.calcular_kpis_globales(df_v)

            # ================================================================
            # BLOQUE 1: KPIs
            # ================================================================
            section_header("Resumen del período", icono="📈")
            c1, c2, c3, c4, c5, c6 = st.columns(6)
            with c1:
                _ingresos_productos = kpis["total_ingresos"] - kpis["costo_envio_total"]
                kpi_card("💰", "Ingresos productos", fmt_clp(_ingresos_productos), color_acento=COLORES["primario"])
            with c2:
                kpi_card("🛒", "Pedidos", fmt_num(kpis["total_pedidos"]), color_acento=COLORES["secundario"])
            with c3:
                kpi_card("📦", "Unidades", fmt_num(kpis["total_unidades"]), color_acento=COLORES["ok"])
            with c4:
                kpi_card("🎯", "Ticket prom.", fmt_clp(kpis["ticket_promedio"]), color_acento=COLORES["acento"])
            with c5:
                kpi_card("🚚", "Envíos cobrados", fmt_clp(kpis["costo_envio_total"]), color_acento=COLORES["secundario"])
            with c6:
                kpi_card("🏷️", "Descuentos", fmt_clp(kpis["descuento_total"]), color_acento=COLORES["advertencia"])
            st.info(
                f"💡 **Total recaudado (productos + envíos): {fmt_clp(kpis['total_ingresos'])}** — "
                f"Los envíos cobrados ({fmt_clp(kpis['costo_envio_total'])}) son recaudados de clientes y deben liquidarse con "
                f"la plataforma de envío. Registra ese pago en **Finanzas → Gastos** para cuadrar el saldo.",
                icon="ℹ️",
            )

            # ================================================================
            # BLOQUE KPIs: META DE VENTAS
            # ================================================================
            _mv_db  = MetaVentasDB()
            _mv_fi  = _fi_v.date()
            _mv_ff  = _ff_v.date()
            # Usar el mes inicial del período para buscar/guardar la meta
            _mv_anio = _mv_fi.year
            _mv_mes  = _mv_fi.month
            _mv_meta = _mv_db.obtener(_mv_anio, _mv_mes)

            ic_divider()
            section_header("Meta de ventas", icono="🎯")
            _mv_col_info, _mv_col_form = st.columns([3, 2])
            with _mv_col_info:
                if _mv_meta:
                    _mv_ing_real   = kpis["total_ingresos"]
                    _mv_ped_real   = kpis["total_pedidos"]
                    _mv_ing_meta   = _mv_meta["meta_ingresos"]
                    _mv_ped_meta   = _mv_meta["meta_pedidos"]
                    _mv_ing_pct    = (_mv_ing_real / _mv_ing_meta * 100) if _mv_ing_meta > 0 else 0.0
                    _mv_ped_pct    = (_mv_ped_real / _mv_ped_meta * 100) if _mv_ped_meta > 0 else 0.0
                    _mv_color_ing  = COLORES["ok"] if _mv_ing_pct >= 100 else (COLORES["advertencia"] if _mv_ing_pct >= 70 else COLORES["peligro"])
                    _mv_color_ped  = COLORES["ok"] if _mv_ped_pct >= 100 else (COLORES["advertencia"] if _mv_ped_pct >= 70 else COLORES["peligro"])
                    _mv_k1, _mv_k2, _mv_k3, _mv_k4 = st.columns(4)
                    with _mv_k1:
                        kpi_card("💰", "Ingresos reales", fmt_clp(_mv_ing_real), color_acento=COLORES["primario"])
                    with _mv_k2:
                        kpi_card("🎯", "Meta ingresos", fmt_clp(_mv_ing_meta), color_acento=_mv_color_ing,
                                 delta=f"{_mv_ing_pct:.1f}% cumplido",
                                 delta_positivo=_mv_ing_pct >= 100)
                    with _mv_k3:
                        kpi_card("🛒", "Pedidos reales", fmt_num(_mv_ped_real), color_acento=COLORES["primario"])
                    with _mv_k4:
                        kpi_card("🎯", "Meta pedidos", fmt_num(_mv_ped_meta), color_acento=_mv_color_ped,
                                 delta=f"{_mv_ped_pct:.1f}% cumplido",
                                 delta_positivo=_mv_ped_pct >= 100)
                    # Barra de progreso ingresos
                    st.caption(f"Ingresos: {fmt_clp(_mv_ing_real)} / {fmt_clp(_mv_ing_meta)}")
                    st.progress(min(_mv_ing_pct / 100, 1.0))
                    st.caption(f"Pedidos: {fmt_num(_mv_ped_real)} / {fmt_num(_mv_ped_meta)}")
                    st.progress(min(_mv_ped_pct / 100, 1.0))
                else:
                    st.info("Sin meta configurada para este mes. Definila en el panel de la derecha.", icon="📋")

            with _mv_col_form:
                with st.form("form_meta_ventas", clear_on_submit=False):
                    st.markdown(f"**Meta para {_mv_anio}/{_mv_mes:02d}**")
                    _meta_ing_val = int(_mv_meta["meta_ingresos"]) if _mv_meta else 0
                    _meta_ped_val = int(_mv_meta["meta_pedidos"])   if _mv_meta else 0
                    _new_meta_ing = st.number_input("Meta ingresos ($)", min_value=0, step=50_000,
                                                     value=_meta_ing_val, key="mv_meta_ing")
                    _new_meta_ped = st.number_input("Meta pedidos (#)", min_value=0, step=10,
                                                     value=_meta_ped_val, key="mv_meta_ped")
                    _mv_guardar = st.form_submit_button("💾 Guardar meta", type="primary", width="stretch")
                if _mv_guardar:
                    _mv_db.upsert(_mv_anio, _mv_mes, float(_new_meta_ing), int(_new_meta_ped))
                    st.rerun()

            ic_divider()

            # ================================================================
            # BLOQUE 2: TABLA COMPLETA CON FILTROS
            # ================================================================
            section_header("Todas las ventas", icono="📋")

            _vf0, _vf1, _vf2 = st.columns([2, 3, 3])
            with _vf0:
                _v_num_pedido = st.text_input(
                    "🔢 N° de pedido",
                    placeholder="Ej: 12345",
                    key="v_num_pedido",
                )
            with _vf1:
                _v_buscar = st.text_input(
                    "🔍 Buscar producto o comprador",
                    placeholder="Escribe para filtrar...",
                    key="v_buscar",
                )
            with _vf2:
                _v_canales = sorted(df_v["canal"].fillna("").unique().tolist()) if "canal" in df_v.columns else []
                _v_canal_sel = st.multiselect("Canal", _v_canales, key="v_canal")
            _vf3, _vf4, _vf5 = st.columns(3)
            with _vf3:
                _v_estados = sorted(df_v["estado_pedido"].fillna("").unique().tolist()) if "estado_pedido" in df_v.columns else []
                _v_estado_sel = st.multiselect("Estado pedido", _v_estados, key="v_estado_pedido")
            with _vf4:
                _v_sucursales = sorted(df_v["sucursal"].fillna("Sin sucursal").replace("", "Sin sucursal").unique().tolist()) if "sucursal" in df_v.columns else []
                _v_suc_sel = st.multiselect("Sucursal", _v_sucursales, key="v_sucursal")
            with _vf5:
                _v_metodos = sorted(df_v["metodo_pago"].fillna("").unique().tolist()) if "metodo_pago" in df_v.columns else []
                _v_metodo_sel = st.multiselect("Método de pago", _v_metodos, key="v_metodo")

            # Aplicar filtros de tabla (no afectan los gráficos que siguen)
            _df_tabla_v = df_v.copy()
            if _v_num_pedido and "pedido_id" in _df_tabla_v.columns:
                _df_tabla_v = _df_tabla_v[
                    _df_tabla_v["pedido_id"].astype(str).str.contains(_v_num_pedido.strip(), na=False)
                ]
            if _v_buscar:
                _mask_buscar = pd.Series(False, index=_df_tabla_v.index)
                for _bc in ["producto", "comprador", "sku"]:
                    if _bc in _df_tabla_v.columns:
                        _mask_buscar |= _df_tabla_v[_bc].fillna("").str.contains(_v_buscar, case=False, na=False)
                _df_tabla_v = _df_tabla_v[_mask_buscar]
            if _v_canal_sel and "canal" in _df_tabla_v.columns:
                _df_tabla_v = _df_tabla_v[_df_tabla_v["canal"].isin(_v_canal_sel)]
            if _v_estado_sel and "estado_pedido" in _df_tabla_v.columns:
                _df_tabla_v = _df_tabla_v[_df_tabla_v["estado_pedido"].isin(_v_estado_sel)]
            if _v_suc_sel and "sucursal" in _df_tabla_v.columns:
                _df_tabla_v = _df_tabla_v[_df_tabla_v["sucursal"].fillna("Sin sucursal").isin(_v_suc_sel)]
            if _v_metodo_sel and "metodo_pago" in _df_tabla_v.columns:
                _df_tabla_v = _df_tabla_v[_df_tabla_v["metodo_pago"].isin(_v_metodo_sel)]

            _df_tabla_v = _df_tabla_v.sort_values("fecha", ascending=False)

            # Copia de display con fechas formateadas
            _df_display_v = _df_tabla_v.copy()
            for _fc in ["fecha", "fecha_pago", "fecha_envio", "fecha_cancelacion"]:
                if _fc in _df_display_v.columns:
                    _df_display_v[_fc] = pd.to_datetime(_df_display_v[_fc], errors="coerce").dt.strftime("%d/%m/%Y")

            _v_col_cfg = {
                "pedido_id":          st.column_config.NumberColumn("# Pedido"),
                "fecha":              st.column_config.TextColumn("Fecha"),
                "producto":           st.column_config.TextColumn("Producto"),
                "cantidad":           st.column_config.NumberColumn("Cant."),
                "precio_producto":    st.column_config.NumberColumn("Precio unit.", format="$ %d"),
                "ingreso_linea":      st.column_config.NumberColumn("Ingreso línea", format="$ %d"),
                "subtotal":           st.column_config.NumberColumn("Subtotal", format="$ %d"),
                "descuento":          st.column_config.NumberColumn("Descuento", format="$ %d"),
                "costo_envio":        st.column_config.NumberColumn("Costo envío", format="$ %d"),
                "total":              st.column_config.NumberColumn("Total", format="$ %d"),
                "estado_pedido":      st.column_config.TextColumn("Estado pedido"),
                "estado_pago":        st.column_config.TextColumn("Estado pago"),
                "estado_envio":       st.column_config.TextColumn("Estado envío"),
                "metodo_pago":        st.column_config.TextColumn("Método pago"),
                "canal":              st.column_config.TextColumn("Canal"),
                "comprador":          st.column_config.TextColumn("Comprador"),
                "email":              st.column_config.TextColumn("Email"),
                "ciudad":             st.column_config.TextColumn("Ciudad"),
                "region":             st.column_config.TextColumn("Región"),
                "pais":               st.column_config.TextColumn("País"),
                "sku":                st.column_config.TextColumn("SKU"),
                "cupon":              st.column_config.TextColumn("Cupón"),
                "forma_envio":        st.column_config.TextColumn("Forma envío"),
                "tracking":           st.column_config.TextColumn("Tracking"),
                "sucursal":           st.column_config.TextColumn("Sucursal"),
                "vendedor":           st.column_config.TextColumn("Vendedor"),
                "registrado_por":     st.column_config.TextColumn("Registrado por"),
                "fecha_pago":         st.column_config.TextColumn("Fecha pago"),
                "fecha_envio":        st.column_config.TextColumn("Fecha envío"),
                "fecha_cancelacion":  st.column_config.TextColumn("Fecha cancelación"),
                "motivo_cancelacion": st.column_config.TextColumn("Motivo cancelación"),
                "notas_comprador":    st.column_config.TextColumn("Notas comprador"),
                "notas_vendedor":     st.column_config.TextColumn("Notas vendedor"),
                "id_transaccion":     st.column_config.TextColumn("ID transacción"),
                "id_pedido_interno":  st.column_config.TextColumn("ID pedido interno"),
                "moneda":             st.column_config.TextColumn("Moneda"),
                "es_fisico":          st.column_config.TextColumn("Físico"),
                "telefono":           st.column_config.TextColumn("Teléfono"),
                "telefono_envio":     st.column_config.TextColumn("Tel. envío"),
                "nombre_envio":       st.column_config.TextColumn("Nombre envío"),
                "direccion":          st.column_config.TextColumn("Dirección"),
                "codigo_postal":      st.column_config.TextColumn("Cód. postal"),
                "ine_cuit":           st.column_config.TextColumn("INE/CUIT"),
            }

            _n_pedidos_fil = _df_tabla_v["pedido_id"].nunique() if "pedido_id" in _df_tabla_v.columns else "-"
            st.caption(f"{len(_df_tabla_v):,} registros · {_n_pedidos_fil} pedidos")
            st.dataframe(
                _df_display_v,
                column_config=_v_col_cfg,
                width="stretch",
                hide_index=True,
                height=460,
            )

            boton_descarga_csv(_df_tabla_v, "ventas_filtradas.csv", "⬇️ Descargar ventas (CSV)")

            ic_divider()

            # ================================================================
            # BLOQUE 3: GRÁFICOS Y RANKINGS
            # ================================================================
            _GF_X_FMT = {
                "D":  "%d %b %Y",
                "W":  "%d %b %Y",
                "ME": "%b %Y",
                "QE": "%b %Y",
                "YE": "%Y",
            }
            _x_fmt_v = _GF_X_FMT.get(_gran_v, "%b %Y")

            section_header("Evolución de ventas", icono="📅")
            df_tiempo = kv.ventas_por_periodo(df_v, periodo=_gran_v)

            col_g1, col_g2 = st.columns(2)
            with col_g1:
                st.altair_chart(
                    grafico_linea(
                        df_tiempo, x="periodo", y="ingresos",
                        titulo=f"Ingresos por {_gran_label_v}",
                        tooltip=["periodo", "ingresos", "pedidos"],
                        x_titulo="Período",
                        y_titulo="Ingresos",
                        x_formato=_x_fmt_v,
                        y_formato="~s",
                    ),
                    width="stretch",
                )
            with col_g2:
                st.altair_chart(
                    grafico_barras(
                        df_tiempo, x="periodo", y="pedidos",
                        titulo=f"Pedidos por {_gran_label_v}",
                        color=COLORES["secundario"],
                        tooltip=["periodo", "pedidos", "unidades"],
                        x_tipo="T",
                        x_formato=_x_fmt_v,
                        ordenar=False,
                        x_titulo="Período",
                        y_titulo="Pedidos",
                    ),
                    width="stretch",
                )

            ic_divider()

            section_header("Ranking de productos", icono="🏆")
            top_n = st.slider("Top N productos", 5, 30, 15, key="v_top_n")
            df_prods = kv.ventas_por_producto(df_v, top_n=top_n)

            col_g3, col_tabla1 = st.columns([3, 2])
            with col_g3:
                st.altair_chart(
                    grafico_barras(
                        df_prods, x="producto", y="ingresos",
                        titulo="Ingresos por producto",
                        horizontal=True,
                        tooltip=["producto", "ingresos", "unidades", "pct_ingresos"],
                        x_titulo="Ingresos",
                        y_titulo="Producto",
                        y_formato="~s",
                        label_limite=300,
                    ),
                    width="stretch",
                )
            with col_tabla1:
                st.dataframe(
                    df_prods[["producto", "unidades", "ingresos", "pct_ingresos"]]
                    .style.format({
                        "ingresos": lambda v: fmt_clp(v),
                        "pct_ingresos": lambda v: f"{v:.1f}%",
                    }),
                    width="stretch",
                    hide_index=True,
                )

            ic_divider()

            col_canal, col_region = st.columns(2)
            with col_canal:
                section_header("Por canal", icono="📡")
                df_canal = kv.ventas_por_canal(df_v)
                st.altair_chart(
                    grafico_dona(df_canal, "canal", "ingresos", "Distribución por canal",
                                 valor_formato="~s"),
                    width="stretch",
                )
                st.dataframe(
                    df_canal.style.format({
                        "ingresos": lambda v: fmt_clp(v),
                        "pct_ingresos": lambda v: f"{v:.1f}%",
                    }),
                    width="stretch",
                    hide_index=True,
                )
            with col_region:
                section_header("Por región", icono="🗺️")
                df_region = kv.ventas_por_region(df_v)
                st.dataframe(
                    df_region.style.format({"ingresos": lambda v: fmt_clp(v)}),
                    width="stretch",
                    hide_index=True,
                )

            ic_divider()

            col_pago, col_estado = st.columns(2)
            with col_pago:
                section_header("Métodos de pago", icono="💳")
                df_pago = kv.ventas_por_metodo_pago(df_v)
                st.altair_chart(
                    grafico_dona(df_pago, "metodo_pago", "ingresos", "Métodos de pago",
                                 valor_formato="~s"),
                    width="stretch",
                )
            with col_estado:
                section_header("Estados de pedido", icono="📋")
                df_estados = kv.distribucion_estados_pedido(df_v)
                st.dataframe(
                    df_estados.style.format({"pct": lambda v: f"{v:.1f}%"}),
                    width="stretch",
                    hide_index=True,
                )

            ic_divider()

            # ================================================================
            # BLOQUE 4: ANÁLISIS DE RENTABILIDAD POR PRODUCTO
            # ================================================================
            section_header("Análisis de rentabilidad por producto", icono="🏆")
            st.caption(
                "Cruza ventas con costos de inventario para clasificar cada producto "
                "en cuatro cuadrantes: 🏆 Best Seller · ⭐ Cazador de Margen · 🔄 Volumen · ⚠️ Revisar"
            )

            _df_inv_renta = st.session_state.get("df_inv_editado", df_inventario)

            if _df_inv_renta is None:
                st.info("ℹ️ Carga el CSV de inventario para habilitar el análisis de rentabilidad.", icon="ℹ️")
            else:
                _mp_pct_renta = float(config_get("comision_mp_pct", default=3.49))
                _mp_override = st.slider(
                    "Comisión MercadoPago (%)",
                    min_value=0.0,
                    max_value=20.0,
                    value=_mp_pct_renta,
                    step=0.01,
                    format="%.2f%%",
                    key="v_mp_slider",
                    help="Ajusta para simular distintas tasas. Guarda el valor definitivo en Configuración → Opciones.",
                )

                df_renta = kv.clasificar_productos(df_v, _df_inv_renta, comision_mp_pct=_mp_override)

                if df_renta.empty:
                    empty_state("📊", "Sin datos de rentabilidad", "No hay ventas con datos de costo para analizar.")
                else:
                    # ── KPI chips por cuadrante ───────────────────────────────────
                    _CUAD_COLORS = {
                        kv.CUADRANTE_BEST_SELLER: COLORES["ok"],
                        kv.CUADRANTE_CAZADOR:     COLORES["primario"],
                        kv.CUADRANTE_VOLUMEN:     COLORES["acento"],
                        kv.CUADRANTE_REVISAR:     COLORES["advertencia"],
                    }
                    _cq1, _cq2, _cq3, _cq4 = st.columns(4)
                    for _col_q, _cuad in zip(
                        [_cq1, _cq2, _cq3, _cq4],
                        [kv.CUADRANTE_BEST_SELLER, kv.CUADRANTE_CAZADOR,
                         kv.CUADRANTE_VOLUMEN, kv.CUADRANTE_REVISAR],
                    ):
                        _n_q = int((df_renta["cuadrante"] == _cuad).sum())
                        with _col_q:
                            kpi_card(_cuad.split()[0], _cuad.split(None, 1)[1],
                                     fmt_num(_n_q), color_acento=_CUAD_COLORS[_cuad])

                    st.markdown("")

                    # ── Scatter plot: rotación vs margen ─────────────────────────
                    import altair as _alt_renta

                    _color_scale = _alt_renta.Scale(
                        domain=[
                            kv.CUADRANTE_BEST_SELLER, kv.CUADRANTE_CAZADOR,
                            kv.CUADRANTE_VOLUMEN,     kv.CUADRANTE_REVISAR,
                        ],
                        range=["#27AE60", "#3498DB", "#E67E22", "#E74C3C"],
                    )

                    _scatter = (
                        _alt_renta.Chart(df_renta)
                        .mark_circle(opacity=0.8, stroke="white", strokeWidth=0.5)
                        .encode(
                            x=_alt_renta.X(
                                "rotacion:Q",
                                title="Rotación (unidades vendidas / stock)",
                                axis=_alt_renta.Axis(format=".2f"),
                            ),
                            y=_alt_renta.Y(
                                "margen_pct:Q",
                                title="Margen bruto (%)",
                                axis=_alt_renta.Axis(format=".1f"),
                            ),
                            size=_alt_renta.Size(
                                "unidades_vendidas:Q",
                                title="Unidades vendidas",
                                scale=_alt_renta.Scale(range=[60, 600]),
                            ),
                            color=_alt_renta.Color(
                                "cuadrante:N",
                                title="Cuadrante",
                                scale=_color_scale,
                            ),
                            tooltip=[
                                _alt_renta.Tooltip("producto:N",         title="Producto"),
                                _alt_renta.Tooltip("cuadrante:N",        title="Cuadrante"),
                                _alt_renta.Tooltip("unidades_vendidas:Q", title="Unidades"),
                                _alt_renta.Tooltip("ingresos:Q",         title="Ingresos", format=",.0f"),
                                _alt_renta.Tooltip("margen_pct:Q",       title="Margen %", format=".1f"),
                                _alt_renta.Tooltip("rotacion:Q",         title="Rotación", format=".2f"),
                            ],
                        )
                        .properties(
                            title="Rentabilidad: Rotación vs Margen",
                            width="container",
                            height=420,
                        )
                        .interactive()
                    )
                    st.altair_chart(_scatter, width="stretch")

                    ic_divider()

                    # ── Tabla de detalle ───────────────────────────────────────
                    section_header("Detalle por producto", icono="📋")
                    _col_cuad_filter, _ = st.columns([2, 3])
                    with _col_cuad_filter:
                        _cuad_opts = [
                            "Todos",
                            kv.CUADRANTE_BEST_SELLER,
                            kv.CUADRANTE_CAZADOR,
                            kv.CUADRANTE_VOLUMEN,
                            kv.CUADRANTE_REVISAR,
                        ]
                        _cuad_sel = st.selectbox(
                            "Filtrar cuadrante",
                            _cuad_opts,
                            key="v_cuad_filter",
                        )
                    df_renta_fil = (
                        df_renta if _cuad_sel == "Todos"
                        else df_renta[df_renta["cuadrante"] == _cuad_sel]
                    )
                    st.dataframe(
                        df_renta_fil[[
                            "producto", "cuadrante", "unidades_vendidas",
                            "ingresos", "cogs", "comision_mp",
                            "margen_bruto", "margen_pct", "rotacion",
                        ]].style.format({
                            "ingresos":       lambda v: fmt_clp(v),
                            "cogs":           lambda v: fmt_clp(v),
                            "comision_mp":    lambda v: fmt_clp(v),
                            "margen_bruto":   lambda v: fmt_clp(v),
                            "margen_pct":     lambda v: f"{v:.1f}%",
                            "rotacion":       lambda v: f"{v:.2f}",
                        }),
                        column_config={
                            "producto":          st.column_config.TextColumn("Producto"),
                            "cuadrante":         st.column_config.TextColumn("Cuadrante"),
                            "unidades_vendidas": st.column_config.NumberColumn("Unidades"),
                            "ingresos":          st.column_config.TextColumn("Ingresos"),
                            "cogs":              st.column_config.TextColumn("COGS"),
                            "comision_mp":       st.column_config.TextColumn("Comisión MP"),
                            "margen_bruto":      st.column_config.TextColumn("Margen bruto"),
                            "margen_pct":        st.column_config.TextColumn("Margen %"),
                            "rotacion":          st.column_config.TextColumn("Rotación"),
                        },
                        width="stretch",
                        hide_index=True,
                    )
                    boton_descarga_csv(df_renta_fil, "rentabilidad_productos.csv", "⬇️ Descargar análisis (CSV)")


# ============================================================
# INVENTARIO — Vista
# ============================================================
with _subtab_inv_vista:
    if error_inventario:
        st.error(f"Error al cargar inventario: {error_inventario}")
    elif df_inventario is None:
        empty_state("📦", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
    else:
        if "df_inv_editado" not in st.session_state:
            st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
                InventarioEditsDB().aplicar(df_inventario, _snap_activo_id or 0),
                _snap_activo_id or 0,
            )
        df_trabajo = st.session_state["df_inv_editado"]

        kpis_inv = ki.calcular_kpis_globales_inv(df_trabajo)

        # ================================================================
        # BLOQUE 1: KPIs
        # ================================================================
        section_header("Resumen del inventario", icono="📦")
        _kc1, _kc2, _kc3, _kc4, _kc5 = st.columns(5)
        with _kc1:
            kpi_card("📦", "Productos", fmt_num(kpis_inv["total_productos"]),
                     color_acento=COLORES["secundario"])
        with _kc2:
            kpi_card("🔢", "Stock total", fmt_num(kpis_inv["total_stock"]),
                     color_acento=COLORES["ok"])
        with _kc3:
            _sin = kpis_inv["productos_sin_stock"]
            kpi_card("❌", "Sin stock", fmt_num(_sin),
                     color_acento=COLORES["primario"] if _sin > 0 else COLORES["ok"])
        with _kc4:
            kpi_card("💰", "Valor a precio", fmt_clp(kpis_inv["valor_a_precio"]),
                     color_acento=COLORES["primario"])
        with _kc5:
            _sin_costo = len(ki.productos_sin_costo(df_trabajo))
            kpi_card("💵", "Valor a costo", fmt_clp(kpis_inv["valor_a_costo"]),
                     color_acento=COLORES["advertencia"] if _sin_costo > 0 else COLORES["acento"])

        ic_divider()

        # ================================================================
        # BLOQUE 2: TABLA COMPLETA CON FILTROS Y EDICIÓN
        # ================================================================
        section_header("Inventario completo", icono="🗃️")

        umbral = st.sidebar.number_input(
            "Umbral stock crítico", min_value=1, max_value=20, value=3,
            help="Productos con stock ≤ este valor se marcan como críticos"
        )

        # Nombres de propiedades (leídos desde los datos)
        def _prop_label(df: pd.DataFrame, nombre_col: str, fallback: str) -> str:
            if nombre_col in df.columns:
                v = df[nombre_col].replace("", pd.NA).dropna()
                if not v.empty:
                    return str(v.iloc[0])
            return fallback

        _p1_label = _prop_label(df_trabajo, "prop1_nombre", "Propiedad 1")
        _p2_label = _prop_label(df_trabajo, "prop2_nombre", "Propiedad 2")
        _p3_label = _prop_label(df_trabajo, "prop3_nombre", "Propiedad 3")

        # Columnas visibles (sin descripcion ni prop_nombre internas)
        _excluir_inv = {"descripcion", "prop1_nombre", "prop2_nombre", "prop3_nombre"}
        _cols_vis = [c for c in df_trabajo.columns if c not in _excluir_inv]
        df_tabla_base = df_trabajo[_cols_vis].copy()

        # Columnas auxiliares de categoría para filtros en cascada
        _max_cat_lvls = 3
        _cat_raw = df_tabla_base["categorias"].fillna("").str.split(r"\s*>\s*", regex=True)
        for _lvl in range(_max_cat_lvls):
            df_tabla_base[f"_cat{_lvl + 1}"] = (
                _cat_raw.str[_lvl].str.strip().replace("", pd.NA)
            )
        _niveles_activos = [
            lvl + 1 for lvl in range(_max_cat_lvls)
            if df_tabla_base[f"_cat{lvl + 1}"].notna().any()
        ]
        _aux_cols = [f"_cat{lvl}" for lvl in range(1, _max_cat_lvls + 1)]

        # Columnas editables (según InventarioEditsDB._COLS_EDITABLES)
        _COLS_EDIT = {
            "nombre", "prop1_valor", "categorias", "precio", "precio_promo", "costo",
            "stock_mirador", "stock_centro", "peso_kg", "alto_cm", "ancho_cm",
            "profundidad_cm", "sku",
        }
        _cols_no_edit = [
            c for c in df_tabla_base.columns
            if c not in _COLS_EDIT and not c.startswith("_cat")
        ]

        # Column config
        _inv_col_cfg: dict = {
            "prop1_valor":      st.column_config.TextColumn("Prop. 1"),
            "prop2_valor":      st.column_config.TextColumn("Prop. 2", disabled=True),
            "prop3_valor":      st.column_config.TextColumn("Prop. 3", disabled=True),
            "url_id":           st.column_config.TextColumn("URL ID", disabled=True),
            "nombre":           st.column_config.TextColumn("Producto"),
            "categorias":       st.column_config.TextColumn("Categorías"),
            "precio":           st.column_config.NumberColumn("Precio", format="$ %d"),
            "precio_promo":     st.column_config.NumberColumn("Precio promo", format="$ %d"),
            "costo":            st.column_config.NumberColumn("Costo", format="$ %d"),
            "stock_mirador":    st.column_config.NumberColumn("Stock Mirador"),
            "stock_centro":     st.column_config.NumberColumn("Stock Centro"),
            "stock_total":      st.column_config.NumberColumn("Stock total", disabled=True),
            "sku":              st.column_config.TextColumn("SKU"),
            "codigo_barras":    st.column_config.TextColumn("Código de barras", disabled=True),
            "peso_kg":          st.column_config.NumberColumn("Peso (kg)"),
            "alto_cm":          st.column_config.NumberColumn("Alto (cm)"),
            "ancho_cm":         st.column_config.NumberColumn("Ancho (cm)"),
            "profundidad_cm":   st.column_config.NumberColumn("Profundidad (cm)"),
            "mostrar_tienda":   st.column_config.TextColumn("Visible en tienda", disabled=True),
            "envio_sin_cargo":  st.column_config.TextColumn("Envío sin cargo", disabled=True),
            "tags":             st.column_config.TextColumn("Tags", disabled=True),
            "seo_titulo":       st.column_config.TextColumn("Título SEO", disabled=True),
            "seo_descripcion":  st.column_config.TextColumn("Descripción SEO", disabled=True),
            "marca":            st.column_config.TextColumn("Marca", disabled=True),
            "es_fisico":        st.column_config.TextColumn("Producto físico", disabled=True),
            "mpn":              st.column_config.TextColumn("MPN", disabled=True),
            "sexo":             st.column_config.TextColumn("Sexo", disabled=True),
            "rango_edad":       st.column_config.TextColumn("Rango de edad", disabled=True),
        }

        # ---- Filtros fila 1: búsqueda + stock -------------------------
        _if1, _if2, _if3 = st.columns([3, 2, 2])
        with _if1:
            _inv_buscar = st.text_input(
                "🔍 Buscar producto o SKU", placeholder="Escribe para filtrar...",
                key="inv_buscar",
            )
        with _if2:
            _inv_estado = st.selectbox(
                "Stock",
                ["Todos", "Con stock", "Sin stock", f"Crítico (≤ {umbral})"],
                key="inv_estado",
            )
        with _if3:
            _prop1_opts = (
                sorted(df_tabla_base["prop1_valor"].fillna("").replace("", pd.NA).dropna().unique().tolist())
                if "prop1_valor" in df_tabla_base.columns else []
            )
            _inv_p1_sel = st.multiselect(_p1_label, _prop1_opts, key="inv_idioma")

        # ---- Filtros fila 2: cascada de categorías --------------------
        _cat_lvl_labels = ["Categoría", "Subcategoría", "Sub-subcategoría"]
        _cat_sels: list[list[str]] = []
        _df_cat_cascade = df_tabla_base.copy()
        if _niveles_activos:
            _r2_cols = st.columns(len(_niveles_activos))
            for _ci, _lvl in enumerate(_niveles_activos):
                _ck = f"_cat{_lvl}"
                _opciones_cat = sorted(
                    _df_cat_cascade[_ck].dropna()
                    .astype(str).str.strip().replace("", pd.NA).dropna().unique().tolist()
                )
                with _r2_cols[_ci]:
                    _sel = st.multiselect(_cat_lvl_labels[_lvl - 1], _opciones_cat,
                                          key=f"inv_cat_{_lvl}")
                _cat_sels.append(_sel)
                if _sel:
                    _df_cat_cascade = _df_cat_cascade[_df_cat_cascade[_ck].isin(_sel)]

        # ---- Aplicar filtros ------------------------------------------
        _df_fil = df_tabla_base.copy()
        if _inv_buscar:
            _mask_b = pd.Series(False, index=_df_fil.index)
            for _bc in ["nombre", "sku", "prop1_valor", "prop2_valor", "prop3_valor"]:
                if _bc in _df_fil.columns:
                    _mask_b |= _df_fil[_bc].fillna("").str.contains(_inv_buscar, case=False, na=False)
            _df_fil = _df_fil[_mask_b]
        for _ci, _lvl in enumerate(_niveles_activos):
            if _cat_sels[_ci]:
                _df_fil = _df_fil[_df_fil[f"_cat{_lvl}"].isin(_cat_sels[_ci])]
        if _inv_p1_sel and "prop1_valor" in _df_fil.columns:
            _df_fil = _df_fil[_df_fil["prop1_valor"].isin(_inv_p1_sel)]
        if _inv_estado == "Con stock":
            _df_fil = _df_fil[_df_fil["stock_total"] > 0]
        elif _inv_estado == "Sin stock":
            _df_fil = _df_fil[_df_fil["stock_total"] == 0]
        elif _inv_estado.startswith("Crítico"):
            _df_fil = _df_fil[(_df_fil["stock_total"] > 0) & (_df_fil["stock_total"] <= umbral)]

        # Quitar columnas auxiliares de categoría antes de mostrar
        _df_display = _df_fil.drop(columns=[c for c in _aux_cols if c in _df_fil.columns])

        st.caption(
            f"{len(_df_display):,} variantes · {_df_display['nombre'].nunique():,} productos únicos  "
            f"— *Columnas editables: nombre, categorías, precio, costo, stock, SKU, dimensiones*"
        )

        _edited = st.data_editor(
            _df_display,
            column_config=_inv_col_cfg,
            width="stretch",
            hide_index=True,
            key="inv_tabla_editor",
            num_rows="fixed",
        )

        # ---- Persistir cambios del editor -----------------------------
        _orig_idx_list = list(_df_display.index)   # mapeo posición → índice en df_trabajo
        _cols_edit_presentes = [c for c in _COLS_EDIT if c in _edited.columns]
        _edited_r  = _edited.reset_index(drop=True)
        _display_r = _df_display.reset_index(drop=True)
        _hubo_cambios_inv = False
        for _ei, _orig_i in enumerate(_orig_idx_list):
            for _col in _cols_edit_presentes:
                _nuevo   = _edited_r.at[_ei, _col]
                _anterior = _display_r.at[_ei, _col]
                _ambos_na = pd.isna(_nuevo) and pd.isna(_anterior)
                if not _ambos_na and _nuevo != _anterior:
                    st.session_state["df_inv_editado"].at[_orig_i, _col] = _nuevo
                    _hubo_cambios_inv = True
        if _hubo_cambios_inv:
            _dfe = st.session_state["df_inv_editado"]
            if "stock_mirador" in _dfe.columns and "stock_centro" in _dfe.columns:
                _dfe["stock_total"] = (
                    _dfe["stock_mirador"].fillna(0) + _dfe["stock_centro"].fillna(0)
                ).astype(int)
            InventarioEditsDB().guardar(df_inventario, _dfe, _snap_activo_id or 0)
            df_trabajo = _dfe
            kpis_inv   = ki.calcular_kpis_globales_inv(df_trabajo)

        boton_descarga_csv(
            df_trabajo[[c for c in df_trabajo.columns if c != "descripcion"]],
            "inventario_editado.csv",
            "⬇️ Exportar inventario (CSV)",
        )

        ic_divider()

        # ---- Misiones: precios de costo faltantes ---------------------
        _render_misiones_costo()
        InventarioEditsDB().guardar(df_inventario, st.session_state["df_inv_editado"], _snap_activo_id or 0)
        df_trabajo = st.session_state["df_inv_editado"]

        ic_divider()

        # ================================================================
        # BLOQUE 3: INDICADORES Y GRÁFICOS
        # ================================================================

        # ---- Stock por categoría ----------------------------------------
        section_header("Stock por categoría", icono="🗂️")
        df_cats = ki.stock_por_categoria(df_trabajo)
        col_g1, col_t1 = st.columns([3, 2])
        with col_g1:
            cat_pivot = (
                df_cats.groupby("categoria_principal")
                .agg(stock_total=("stock_total", "sum"))
                .reset_index()
            )
            st.altair_chart(
                grafico_barras(
                    cat_pivot, x="categoria_principal", y="stock_total",
                    titulo="Unidades por categoría principal",
                    color=COLORES["secundario"],
                    tooltip=["categoria_principal", "stock_total"],
                    x_titulo="Categoría",
                    y_titulo="Unidades en stock",
                    label_limite=180,
                    label_angulo=-25,
                ),
                width="stretch",
            )
        with col_t1:
            st.dataframe(df_cats, width="stretch", hide_index=True)

        ic_divider()

        # ---- Valor en bodega -------------------------------------------
        section_header("Valor en bodega", icono="💰")
        df_valor = ki.valor_en_bodega(df_trabajo)
        total_val    = df_valor["valor_precio"].sum()
        total_margen = df_valor["margen_total"].sum()

        col_v1, col_v2 = st.columns(2)
        with col_v1:
            st.metric("Valor potencial total (precio)", fmt_clp(total_val))
        with col_v2:
            st.metric("Margen potencial total", fmt_clp(total_margen))

        st.dataframe(
            df_valor.style.format({
                "precio":        lambda v: fmt_clp(v),
                "costo":         lambda v: fmt_clp(v),
                "valor_precio":  lambda v: fmt_clp(v),
                "valor_costo":   lambda v: fmt_clp(v),
                "margen_unitario": lambda v: fmt_clp(v),
                "margen_total":  lambda v: fmt_clp(v),
            }),
            column_config={"prop1_valor": st.column_config.TextColumn("Prop. 1")},
            width="stretch",
            hide_index=True,
        )

        ic_divider()

        # ---- Alertas de stock -----------------------------------------
        df_sin  = ki.productos_sin_stock(df_trabajo)
        df_bajo = ki.productos_bajo_stock(df_trabajo, umbral=umbral)

        section_header("Alertas de stock", icono="🚨")
        if not df_sin.empty:
            alert_callout(
                f"{len(df_sin)} productos sin stock",
                "Estos productos no pueden venderse hasta reponer inventario.",
                tipo="danger",
            )
        if not df_bajo.empty:
            alert_callout(
                f"{len(df_bajo)} productos con stock crítico (≤ {umbral})",
                "Considera reponer estos productos pronto para evitar quiebres.",
                tipo="warn",
            )

        col_sin, col_bajo = st.columns(2)
        with col_sin:
            section_header("Sin stock", icono="🚫")
            if df_sin.empty:
                empty_state("✅", "¡Todo en stock!", "No hay productos con stock cero.")
            else:
                st.dataframe(df_sin, column_config={"prop1_valor": st.column_config.TextColumn("Prop. 1")}, width="stretch", hide_index=True)
        with col_bajo:
            section_header(f"Stock crítico (≤ {umbral})", icono="⚠️")
            if df_bajo.empty:
                empty_state("✅", "Sin alertas críticas", f"No hay productos con stock ≤ {umbral}.")
            else:
                st.dataframe(df_bajo, column_config={"prop1_valor": st.column_config.TextColumn("Prop. 1")}, width="stretch", hide_index=True)

        # ================================================================
        # BLOQUE 5: ALERTAS DE BAJA ROTACIÓN
        # ================================================================
        ic_divider()
        section_header("Alertas de baja rotación", icono="🐢")
        st.caption("Productos que no se vendieron o cuyo ritmo de venta alcanzaría para más de N días.")

        _fi_rot = pd.Timestamp(st.session_state["gf_inicio"])
        _ff_rot = pd.Timestamp(st.session_state["gf_fin"])
        _dias_rot_umbral = st.slider(
            "Días de cobertura máximos (umbral rotación)",
            min_value=30, max_value=365, value=90, step=10,
            key="inv_rot_umbral",
            help="Productos cuyo stock dura más que este umbral se consideran de baja rotación.",
        )

        if df_ventas is not None:
            _df_rot = ki.rotacion_inventario(
                df_trabajo, df_ventas,
                fecha_inicio=_fi_rot, fecha_fin=_ff_rot,
            )
            _df_alerta_rot = ki.alertas_baja_rotacion(_df_rot, dias_umbral=_dias_rot_umbral)

            if _df_alerta_rot.empty:
                empty_state(
                    "✅", "Sin alertas de rotación",
                    f"Todos los productos con stock rotan en menos de {_dias_rot_umbral} días.",
                )
            else:
                alert_callout(
                    f"{len(_df_alerta_rot)} producto(s) con baja rotación",
                    f"Sin ventas o cobertura superior a {_dias_rot_umbral} días. "
                    "Considera iniciar una promoción o liquidación.",
                    tipo="warn",
                )
                _df_alerta_show = _df_alerta_rot[[
                    c for c in [
                        "nombre", "stock_total", "unidades_vendidas",
                        "rotacion", "dias_para_agotarse", "accion_sugerida",
                    ] if c in _df_alerta_rot.columns
                ]].copy()
                _df_alerta_show["dias_para_agotarse"] = _df_alerta_show["dias_para_agotarse"].apply(
                    lambda v: "∞" if pd.isna(v) else f"{int(v)} días"
                )
                _df_alerta_show["rotacion"] = _df_alerta_show["rotacion"].apply(
                    lambda v: f"{v:.2f}" if pd.notna(v) else "—"
                )
                st.dataframe(
                    _df_alerta_show,
                    column_config={
                        "nombre":              st.column_config.TextColumn("Producto"),
                        "stock_total":         st.column_config.NumberColumn("Stock"),
                        "unidades_vendidas":   st.column_config.NumberColumn("Unidades vendidas"),
                        "rotacion":            st.column_config.TextColumn("Rotación"),
                        "dias_para_agotarse":  st.column_config.TextColumn("Cobertura"),
                        "accion_sugerida":     st.column_config.TextColumn("Acción sugerida"),
                    },
                    width="stretch",
                    hide_index=True,
                )
        else:
            st.info("Carga el CSV de ventas para ver alertas de rotación.", icon="ℹ️")


# ============================================================
# EDITOR DE INVENTARIO
# ============================================================
with _subtab_editor:
    if error_inventario:
        st.error(f"Error al cargar inventario: {error_inventario}")
    elif df_inventario is None:
        empty_state("✏️", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
    else:
        _db_inv_edits = InventarioEditsDB()
        _snap_id_editor = _snap_activo_id or 0

        # Cargar ediciones guardadas al inicializar
        if "df_inv_editado" not in st.session_state:
            st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
                _db_inv_edits.aplicar(df_inventario, _snap_id_editor),
                _snap_id_editor,
            )

        st.session_state["df_inv_editado"] = render_editor(
            st.session_state["df_inv_editado"],
            snapshot_id=_snap_id_editor,
        )

        # Persistir ediciones después de cada ciclo del editor
        _db_inv_edits.guardar(df_inventario, st.session_state["df_inv_editado"], _snap_id_editor)


# ============================================================
# CONTEO DE STOCK
# ============================================================
with _subtab_conteo:
    if error_inventario:
        st.error(f"Error al cargar inventario: {error_inventario}")
    elif df_inventario is None:
        empty_state("📋", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
    else:
        if "df_inv_editado" not in st.session_state:
            st.session_state["df_inv_editado"] = InventarioEditsDB().aplicar(df_inventario, _snap_activo_id or 0)

        _resultado_conteo = render_conteo_stock(st.session_state["df_inv_editado"])
        if _resultado_conteo is not None:
            st.session_state["df_inv_editado"] = _resultado_conteo
            InventarioEditsDB().guardar(df_inventario, st.session_state["df_inv_editado"], _snap_activo_id or 0)


# ============================================================
# SINGLES
# ============================================================
with _subtab_singles:
    if error_inventario:
        st.error(f"Error al cargar inventario: {error_inventario}")
    elif df_inventario is None:
        empty_state("🃏", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
    else:
        if "df_inv_editado" not in st.session_state:
            st.session_state["df_inv_editado"] = InventarioEditsDB().aplicar(df_inventario, _snap_activo_id or 0)
        render_singles(st.session_state["df_inv_editado"], df_original=df_inventario, snapshot_id=_snap_activo_id or 0)


# ============================================================
# FINANZAS — GASTOS E INVERSIONES
# ============================================================
with tab_gastos:
    section_header("Finanzas operacionales", icono="💸")

    _db_g    = GastosDB()
    _db_r    = RecurrentesDB()
    _db_ing  = IngresosDB()
    _db_ir   = IngresosRecurrentesDB()
    _db_rem  = RemuneracionesDB()

    (
        sub_resumen, sub_entradas, sub_salidas, sub_caja,
    ) = st.tabs([
        "📊 Resumen", "📥 Entradas", "📤 Salidas", "💵 Caja Chica",
    ])

    # ================================================================
    # SUB-TAB 0: RESUMEN FINANCIERO
    # ================================================================
    with sub_resumen:
        section_header("Resumen financiero", icono="📊")

        _pf_fi = pd.Timestamp(st.session_state.get("gf_inicio", "") or pd.Timestamp.today().replace(day=1))
        _pf_ff = pd.Timestamp(st.session_state.get("gf_fin",   "") or pd.Timestamp.today())
        _pf_ini_str = str(_pf_fi.date())
        _pf_fin_str = str(_pf_ff.date())

        st.caption(
            f"📅 Período: **{_pf_ini_str}** al **{_pf_fin_str}** · "
            "Cambia el rango en el panel lateral."
        )
        ic_divider()

        # Caja actual
        _caja_resumen = config_get("caja")
        st.metric("💵 Saldo en caja", fmt_clp(_caja_resumen))

        ic_divider()

        # Ingresos desde ventas TiendaNube
        _pf_ventas_ingresos = 0.0
        _pf_ticket_prom = 0.0
        _pf_pedidos = 0
        if df_ventas is not None:
            _df_v_pf = kv.filtrar_por_fechas(df_ventas, _pf_fi, _pf_ff)
            if not _df_v_pf.empty:
                _kpis_pf = kv.calcular_kpis_globales(_df_v_pf)
                _pf_ventas_ingresos = float(_kpis_pf.get("total_ingresos", 0))
                _pf_pedidos = int(_kpis_pf.get("total_pedidos", 0))
                _pf_ticket_prom = float(_kpis_pf.get("ticket_promedio", 0))

        _pf_db_g   = GastosDB()
        _pf_db_r   = RecurrentesDB()
        _pf_db_ing = IngresosDB()
        _pf_db_ir  = IngresosRecurrentesDB()

        _pf_gastos_fijos    = _pf_db_g.total_por_tipo("Fijo",     _pf_ini_str, _pf_fin_str)
        _pf_gastos_var      = _pf_db_g.total_por_tipo("Variable",  _pf_ini_str, _pf_fin_str)
        _pf_recurrentes     = _pf_db_r.total_pagado(_pf_ini_str, _pf_fin_str)
        _pf_remuneraciones  = _db_rem.total(_pf_ini_str, _pf_fin_str)
        _pf_ing_punt        = _pf_db_ing.total(_pf_ini_str, _pf_fin_str)
        _pf_ing_rec_c       = _pf_db_ir.total_cobrado(_pf_ini_str, _pf_fin_str)
        _pf_otros_ing       = _pf_ing_punt + _pf_ing_rec_c

        _pnl = calcular_estado_resultados(
            ingresos_ventas  = _pf_ventas_ingresos,
            ingresos_otros   = _pf_otros_ing,
            gastos_fijos     = _pf_gastos_fijos,
            gastos_variables = _pf_gastos_var,
            remuneraciones   = _pf_remuneraciones,
            recurrentes      = _pf_recurrentes,
        )

        section_header("Estado de resultados", icono="📋")
        pnl_c1, pnl_c2, pnl_c3 = st.columns(3)
        with pnl_c1:
            kpi_card("🛒", "Ingresos ventas", fmt_clp(_pnl["ingresos_ventas"]), color_acento=COLORES["ok"])
        with pnl_c2:
            kpi_card("💰", "Otros ingresos", fmt_clp(_pnl["ingresos_otros"]), color_acento=COLORES["ok"])
        with pnl_c3:
            kpi_card("📥", "Total ingresos", fmt_clp(_pnl["total_ingresos"]), color_acento=COLORES["ok"])

        ic_divider()
        pnl_e1, pnl_e2, pnl_e3, pnl_e4 = st.columns(4)
        with pnl_e1:
            kpi_card("🔒", "Gastos fijos", fmt_clp(_pnl["gastos_fijos"]), color_acento=COLORES["advertencia"])
        with pnl_e2:
            kpi_card("🔀", "Gastos variables", fmt_clp(_pnl["gastos_variables"]), color_acento=COLORES["advertencia"])
        with pnl_e3:
            kpi_card("👥", "Remuneraciones", fmt_clp(_pnl["remuneraciones"]), color_acento=COLORES["advertencia"])
        with pnl_e4:
            kpi_card("🔁", "Recurrentes", fmt_clp(_pnl["recurrentes"]), color_acento=COLORES["advertencia"])

        ic_divider()
        pnl_r1, pnl_r2, pnl_r3 = st.columns(3)
        with pnl_r1:
            kpi_card("📤", "Total egresos", fmt_clp(_pnl["total_egresos"]), color_acento=COLORES["primario"])
        with pnl_r2:
            resultado_color = COLORES["ok"] if _pnl["resultado_bruto"] >= 0 else COLORES["primario"]
            kpi_card("📊", "Resultado neto", fmt_clp(_pnl["resultado_bruto"]), color_acento=resultado_color)
        with pnl_r3:
            margen_str = f"{_pnl['margen_pct']:.1f}%"
            kpi_card("📈", "Margen neto", margen_str, color_acento=resultado_color)

        ic_divider()
        section_header("Punto de equilibrio", icono="⚖️")
        _sueldo_dueno = st.number_input(
            "💼 Sueldo objetivo del dueño ($)",
            min_value=0,
            step=50_000,
            value=int(config_get("sueldo_dueno_pe", default=0.0)),
            key="pe_sueldo_dueno",
            help="Agrega el sueldo del dueño como costo fijo en el cálculo del punto de equilibrio. "
                 "Se guarda automáticamente al modificar.",
        )
        if _sueldo_dueno != int(config_get("sueldo_dueno_pe", default=0.0)):
            config_set("sueldo_dueno_pe", float(_sueldo_dueno))

        _pe = calcular_punto_equilibrio(
            costos_fijos_mes       = _pnl["gastos_fijos"] + _pnl["remuneraciones"] + _pnl["recurrentes"],
            ingresos_variables_mes = _pf_ventas_ingresos,
            costos_variables_mes   = _pnl["gastos_variables"],
            ticket_promedio        = _pf_ticket_prom,
            sueldo_dueno           = float(_sueldo_dueno),
        )
        pe1, pe2, pe3, pe4 = st.columns(4)
        with pe1:
            kpi_card("🏗️", "Costos fijos", fmt_clp(_pe["costos_fijos_mes"]), color_acento=COLORES["secundario"])
        with pe2:
            kpi_card("📐", "Margen contribución", f"{_pe['margen_contribucion_pct']:.1f}%", color_acento=COLORES["secundario"])
        with pe3:
            _pe_ventas_str = fmt_clp(_pe["ventas_necesarias"]) if _pe["ventas_necesarias"] != float("inf") else "∞"
            kpi_card("🎯", "Ventas necesarias p/e", _pe_ventas_str, color_acento=COLORES["acento"])
        with pe4:
            _pe_ped_str = str(_pe["pedidos_necesarios"]) if _pe["pedidos_necesarios"] > 0 else "—"
            kpi_card("📦", "Pedidos necesarios", _pe_ped_str, color_acento=COLORES["acento"])

        if _pe["ventas_necesarias"] != float("inf") and _pe["ventas_necesarias"] > 0:
            _cobertura = min(_pf_ventas_ingresos / _pe["ventas_necesarias"] * 100, 200.0)
            st.progress(
                int(min(_cobertura, 100)),
                text=f"Cobertura del punto de equilibrio: {_cobertura:.1f}%",
            )

        ic_divider()

        # ── Flujo de caja mensual ─────────────────────────────────────────
        section_header("Flujo de caja mensual", icono="💧")
        st.caption("Ingresos y egresos agrupados por mes, con saldo acumulado.")

        # Construir serie de meses: usar rango global (máx 24 meses hacia atrás)
        _fc_fi = _pf_fi.replace(day=1)
        _fc_ff = (_pf_ff + pd.offsets.MonthEnd(0)).replace(hour=0, minute=0, second=0)
        _fc_meses: list[pd.Timestamp] = []
        _fc_cur = _fc_fi
        while _fc_cur <= _fc_ff:
            _fc_meses.append(_fc_cur)
            _fc_cur = _fc_cur + pd.offsets.MonthBegin(1)

        if len(_fc_meses) == 0:
            empty_state("💧", "Sin período", "Selecciona un rango de fechas en el panel lateral.")
        else:
            _fc_db_g   = GastosDB()
            _fc_db_r   = RecurrentesDB()
            _fc_db_ing = IngresosDB()
            _fc_db_ir  = IngresosRecurrentesDB()
            _fc_db_rem = RemuneracionesDB()

            _fc_periodos: list[str]  = []
            _fc_ingresos: list[float] = []
            _fc_egresos: list[float]  = []

            for _fc_mes in _fc_meses:
                _fc_mes_ini = str(_fc_mes.date())
                _fc_mes_fin = str((_fc_mes + pd.offsets.MonthEnd(1)).date())
                _fc_per_str = _fc_mes.strftime("%Y-%m")

                # Ingresos del mes
                _fc_v_ing = 0.0
                if df_ventas is not None:
                    _df_v_fc = kv.filtrar_por_fechas(
                        df_ventas,
                        pd.Timestamp(_fc_mes_ini),
                        pd.Timestamp(_fc_mes_fin),
                    )
                    if not _df_v_fc.empty:
                        _fc_v_ing = float(kv.calcular_kpis_globales(_df_v_fc).get("total_ingresos", 0))
                _fc_ing_punt = _fc_db_ing.total(_fc_mes_ini, _fc_mes_fin)
                _fc_ing_rec  = _fc_db_ir.total_cobrado(_fc_mes_ini, _fc_mes_fin)
                _fc_total_ing = _fc_v_ing + _fc_ing_punt + _fc_ing_rec

                # Egresos del mes
                _fc_gast   = _fc_db_g.total(_fc_mes_ini, _fc_mes_fin)
                _fc_recur  = _fc_db_r.total_pagado(_fc_mes_ini, _fc_mes_fin)
                _fc_rem    = _fc_db_rem.total(_fc_mes_ini, _fc_mes_fin)
                _fc_total_egr = _fc_gast + _fc_recur + _fc_rem

                _fc_periodos.append(_fc_per_str)
                _fc_ingresos.append(_fc_total_ing)
                _fc_egresos.append(_fc_total_egr)

            _fc_saldo_inicial = float(config_get("caja") or 0)
            _fc_resultado = calcular_flujo_caja(
                periodos             = _fc_periodos,
                ingresos_por_periodo = _fc_ingresos,
                egresos_por_periodo  = _fc_egresos,
                saldo_inicial        = _fc_saldo_inicial,
            )

            # ── Tabla ────────────────────────────────────────────────────
            import pandas as _pd_fc
            _df_fc = _pd_fc.DataFrame(_fc_resultado)
            _df_fc.columns = ["Período", "Ingresos", "Egresos", "Flujo neto", "Saldo acum."]
            _df_fc_fmt = _df_fc.style.format({
                "Ingresos":    lambda v: fmt_clp(v),
                "Egresos":     lambda v: fmt_clp(v),
                "Flujo neto":  lambda v: fmt_clp(v),
                "Saldo acum.": lambda v: fmt_clp(v),
            }).map(
                lambda v: "color: #22c55e" if isinstance(v, (int, float)) and v >= 0 else "color: #ef4444",
                subset=["Flujo neto", "Saldo acum."],
            )
            st.dataframe(_df_fc_fmt, hide_index=True, use_container_width=True)

            ic_divider()

            # ── Gráfico waterfall ────────────────────────────────────────
            if not _df_fc.empty:
                import altair as _alt_fc
                _df_fc_chart = _df_fc.copy()
                _df_fc_chart_long = _pd_fc.DataFrame({
                    "Período":  _df_fc_chart["Período"].tolist() * 3,
                    "Valor":    _df_fc_chart["Ingresos"].tolist()
                              + _df_fc_chart["Egresos"].tolist()
                              + _df_fc_chart["Saldo acum."].tolist(),
                    "Tipo":     ["Ingresos"] * len(_df_fc_chart)
                              + ["Egresos"] * len(_df_fc_chart)
                              + ["Saldo acumulado"] * len(_df_fc_chart),
                })
                _chart_fc = (
                    _alt_fc.Chart(_df_fc_chart_long)
                    .mark_bar(opacity=0.85, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                    .encode(
                        x=_alt_fc.X("Período:O", title="Mes", axis=_alt_fc.Axis(labelAngle=-45)),
                        y=_alt_fc.Y("Valor:Q", title="$ CLP", stack=False),
                        color=_alt_fc.Color(
                            "Tipo:N",
                            scale=_alt_fc.Scale(
                                domain=["Ingresos", "Egresos", "Saldo acumulado"],
                                range=["#22c55e", "#ef4444", "#3b82f6"],
                            ),
                            legend=_alt_fc.Legend(title=""),
                        ),
                        tooltip=[
                            _alt_fc.Tooltip("Período:O", title="Mes"),
                            _alt_fc.Tooltip("Tipo:N", title="Concepto"),
                            _alt_fc.Tooltip("Valor:Q", title="$", format=",.0f"),
                        ],
                        xOffset="Tipo:N",
                    )
                    .properties(height=260, title="Flujo de caja mensual")
                    .configure_view(strokeWidth=0)
                    .configure_axis(grid=False)
                )
                st.altair_chart(_chart_fc, use_container_width=True)

            # ── KPI resumen del período ──────────────────────────────────
            ic_divider()
            _fc_total_ing_sum = sum(_fc_ingresos)
            _fc_total_egr_sum = sum(_fc_egresos)
            _fc_flujo_total   = _fc_total_ing_sum - _fc_total_egr_sum
            _fc_saldo_final   = _fc_resultado[-1]["saldo_acumulado"] if _fc_resultado else _fc_saldo_inicial
            _fc_c1, _fc_c2, _fc_c3, _fc_c4 = st.columns(4)
            with _fc_c1:
                kpi_card("📥", "Total ingresos período", fmt_clp(_fc_total_ing_sum), color_acento=COLORES["ok"])
            with _fc_c2:
                kpi_card("📤", "Total egresos período", fmt_clp(_fc_total_egr_sum), color_acento=COLORES["advertencia"])
            with _fc_c3:
                _fc_col = COLORES["ok"] if _fc_flujo_total >= 0 else COLORES["primario"]
                kpi_card("💧", "Flujo neto período", fmt_clp(_fc_flujo_total), color_acento=_fc_col)
            with _fc_c4:
                _fc_sal_col = COLORES["ok"] if _fc_saldo_final >= 0 else COLORES["primario"]
                kpi_card("🏦", "Saldo final", fmt_clp(_fc_saldo_final), color_acento=_fc_sal_col)

            # ── Flujo proyectado (gastos/ingresos con es_proyeccion=1) ───
            ic_divider()
            section_header("Flujo proyectado", icono="🔮")
            st.caption(
                "Movimientos futuros registrados con la marca 'Proyección'. "
                "No afectan el P&L real ni los totales históricos."
            )
            _proy_db_g   = GastosDB()
            _proy_db_ing = IngresosDB()
            _proy_gastos   = _proy_db_g.listar_proyectados()
            _proy_ingresos = _proy_db_ing.listar_proyectados()
            _tiene_proyecciones = bool(_proy_gastos or _proy_ingresos)
            if not _tiene_proyecciones:
                st.info(
                    "Sin proyecciones registradas. "
                    "Cuando registres un gasto o ingreso con fecha futura y actives '📅 Fecha futura — registrar como proyección', "
                    "aparecerá aquí.",
                    icon="🔮",
                )
            else:
                _proy_c1, _proy_c2 = st.columns(2)
                with _proy_c1:
                    st.markdown("**📤 Egresos proyectados**")
                    if _proy_gastos:
                        import pandas as _pd_proy
                        _df_pg = _pd_proy.DataFrame(_proy_gastos)[["fecha", "detalle", "tipo", "monto"]]
                        _df_pg.columns = ["Fecha", "Detalle", "Tipo", "Monto"]
                        st.dataframe(
                            _df_pg.style.format({"Monto": lambda v: fmt_clp(v)}),
                            hide_index=True, use_container_width=True,
                        )
                        _total_pg = sum(r["monto"] for r in _proy_gastos)
                        st.caption(f"Total proyectado egresos: **{fmt_clp(_total_pg)}**")
                    else:
                        st.caption("Sin egresos proyectados.")
                with _proy_c2:
                    st.markdown("**📥 Ingresos proyectados**")
                    if _proy_ingresos:
                        import pandas as _pd_proy_i
                        _df_pi = _pd_proy_i.DataFrame(_proy_ingresos)[["fecha", "detalle", "tipo", "monto"]]
                        _df_pi.columns = ["Fecha", "Detalle", "Tipo", "Monto"]
                        st.dataframe(
                            _df_pi.style.format({"Monto": lambda v: fmt_clp(v)}),
                            hide_index=True, use_container_width=True,
                        )
                        _total_pi = sum(r["monto"] for r in _proy_ingresos)
                        st.caption(f"Total proyectado ingresos: **{fmt_clp(_total_pi)}**")
                    else:
                        st.caption("Sin ingresos proyectados.")
                # Saldo proyectado neto
                _proy_neto = sum(r["monto"] for r in _proy_ingresos) - sum(r["monto"] for r in _proy_gastos)
                _proy_col  = COLORES["ok"] if _proy_neto >= 0 else COLORES["peligro"]
                st.markdown(
                    f'<div class="ic-kpi-card" style="border-top:3px solid {_proy_col};margin-top:0.5rem">'
                    f'<div class="ic-kpi-label">Flujo proyectado neto</div>'
                    f'<div class="ic-kpi-value">{fmt_clp(_proy_neto)}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    # ================================================================
    # ================================================================
    # SUB-TAB 1: ENTRADAS DE DINERO
    # ================================================================
    with sub_entradas:
        section_header("Entradas de dinero", icono="📥")
        import math as _math_i
        ic_divider()

        # ---- Ventas TiendaNube (principal fuente de ingresos) ------
        section_header("Ventas (TiendaNube)", icono="🛒")
        _ent_fi = pd.Timestamp(st.session_state.get("gf_inicio", "") or pd.Timestamp.today().replace(day=1))
        _ent_ff = pd.Timestamp(st.session_state.get("gf_fin",   "") or pd.Timestamp.today())
        st.caption(
            f"📅 Período: **{str(_ent_fi.date())}** al **{str(_ent_ff.date())}** · "
            "Cambia el rango en el panel lateral."
        )
        if df_ventas is not None:
            _df_v_ent = kv.filtrar_por_fechas(df_ventas, _ent_fi, _ent_ff)
            if not _df_v_ent.empty:
                _kpis_ent = kv.calcular_kpis_globales(_df_v_ent)
                _ev1, _ev2, _ev3, _ev4 = st.columns(4)
                with _ev1:
                    kpi_card("💰", "Ingresos ventas", fmt_clp(_kpis_ent["total_ingresos"]), color_acento=COLORES["ok"])
                with _ev2:
                    kpi_card("🛒", "Pedidos", str(_kpis_ent["total_pedidos"]), color_acento=COLORES["ok"])
                with _ev3:
                    kpi_card("🏷️", "Unidades", str(_kpis_ent["total_unidades"]), color_acento=COLORES["ok"])
                with _ev4:
                    kpi_card("🧾", "Ticket promedio", fmt_clp(_kpis_ent["ticket_promedio"]), color_acento=COLORES["secundario"])
                ic_divider()
                _cols_show = [c for c in ["pedido_id", "fecha", "comprador", "total", "canal", "estado_pedido"] if c in _df_v_ent.columns]
                _df_ped_ent = (
                    _df_v_ent.drop_duplicates(subset="pedido_id")[_cols_show].copy()
                    if "pedido_id" in _df_v_ent.columns
                    else _df_v_ent[_cols_show].copy()
                )
                _df_ped_ent = _df_ped_ent.sort_values("fecha", ascending=False) if "fecha" in _df_ped_ent.columns else _df_ped_ent
                st.dataframe(
                    _df_ped_ent.style.format({"total": lambda v: fmt_clp(v) if _math_i.isfinite(float(v)) else v}),
                    hide_index=True, use_container_width=True,
                )
                ic_divider()
                boton_descarga_csv(_df_ped_ent, "ventas_periodo.csv", "⬇️ Descargar ventas del período")
            else:
                empty_state("🛒", "Sin ventas en el período",
                            "No hay ventas registradas en el rango de fechas seleccionado.")
        else:
            st.info("⚠️ Carga un archivo de ventas en **Configuración → Archivos** para ver tus ingresos.")
        ic_divider()

        section_header("Ingresos puntuales", icono="💰")
        st.caption(
            "Registra ingresos que no provienen de ventas directas: "
            "transferencias, aportes de capital, devoluciones, premios, etc."
        )
        ic_divider()

        # ---- Formulario nuevo ingreso --------------------------------
        st.markdown("#### Registrar nuevo ingreso")
        _ing_es_proj = st.checkbox(
            "📅 Fecha futura — registrar como proyección de flujo de caja",
            key="fi_ing_es_proyeccion",
        )
        with st.form("form_nuevo_ingreso", clear_on_submit=True):
            col_fi, col_ti, col_di, col_mi, col_bi = st.columns([1.2, 1.2, 3, 1.5, 1])
            with col_fi:
                nueva_fecha_ing = st.date_input("Fecha", value=pd.Timestamp.today().date(),
                                                key="fi_ing_fecha")
            with col_ti:
                nuevo_tipo_ing = st.selectbox("Tipo", IngresosDB.TIPOS, key="fi_ing_tipo")
            with col_di:
                nuevo_detalle_ing = st.text_input(
                    "Detalle",
                    placeholder="Ej: Aporte de capital, devolución, préstamo...",
                    key="fi_ing_detalle",
                )
            with col_mi:
                nuevo_monto_ing = st.number_input("Monto ($)", min_value=0, step=1000,
                                                  value=0, key="fi_ing_monto")
            with col_bi:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                agregar_ing = st.form_submit_button("➕ Agregar", type="primary",
                                                    width="stretch")

        if agregar_ing:
            if not nuevo_detalle_ing.strip():
                st.warning("Ingresa un detalle para el ingreso.")
            elif nuevo_monto_ing <= 0:
                st.warning("El monto debe ser mayor a 0.")
            else:
                try:
                    _db_ing.agregar(
                        nueva_fecha_ing, nuevo_detalle_ing, float(nuevo_monto_ing),
                        nuevo_tipo_ing, es_proyeccion=_ing_es_proj,
                    )
                    st.rerun()
                except ValueError as _e:
                    if str(_e) == "fecha_futura":
                        st.warning(
                            "⚠️ La fecha ingresada es futura. "
                            "Si querés registrar una proyección de flujo de caja, "
                            "marcá la casilla **'Fecha futura — registrar como proyección'** "
                            "e intentá de nuevo."
                        )
                    else:
                        raise

        ic_divider()

        if "editando_ingreso_id" not in st.session_state:
            st.session_state["editando_ingreso_id"] = None

        # Rango de fechas activo (se usa para filtrar la lista y los KPIs)
        _gf_ini_str_i = str(st.session_state.get("gf_inicio", "")) or None
        _gf_fin_str_i = str(st.session_state.get("gf_fin", "")) or None

        # ---- Ingresos fijos y variables por separado -----------------
        st.caption(f"📅 Mostrando ingresos del período **{str(st.session_state.get('gf_inicio', ''))}** al **{str(st.session_state.get('gf_fin', ''))}** · Cambia el rango en el panel lateral")
        for tipo_label_i, icono_tipo_i in [("Fijo", "🔒"), ("Variable", "🔀")]:
            ingresos_tipo = _db_ing.listar_por_tipo(tipo_label_i, _gf_ini_str_i, _gf_fin_str_i)
            total_tipo_i  = sum(ig["monto"] for ig in ingresos_tipo)
            section_header(
                f"Ingresos {tipo_label_i.lower()}s — {fmt_clp(total_tipo_i)}",
                icono=icono_tipo_i,
            )
            if not ingresos_tipo:
                empty_state(icono_tipo_i, f"Sin ingresos {tipo_label_i.lower()}s",
                            f"Agrega ingresos con tipo '{tipo_label_i}' usando el formulario de arriba.")
            else:
                for ig in ingresos_tipo:
                    iid = ig["id"]
                    if st.session_state["editando_ingreso_id"] == iid:
                        with st.form(key=f"edit_ingreso_{iid}"):
                            ei1, ei2, ei3, ei4, ei5, ei6 = st.columns([1.2, 1.2, 3, 1.5, 0.7, 0.7])
                            with ei1:
                                ei_fecha = st.date_input(
                                    "Fecha",
                                    value=pd.Timestamp(ig["fecha"]).date(),
                                    key=f"ei_f_{iid}",
                                )
                            with ei2:
                                ei_tipo = st.selectbox(
                                    "Tipo", IngresosDB.TIPOS,
                                    index=IngresosDB.TIPOS.index(ig.get("tipo", "Variable")),
                                    key=f"ei_t_{iid}",
                                )
                            with ei3:
                                ei_detalle = st.text_input("Detalle", value=ig["detalle"],
                                                           key=f"ei_d_{iid}")
                            with ei4:
                                ei_monto = st.number_input(
                                    "Monto ($)", min_value=1, step=1000,
                                    value=int(ig["monto"]), key=f"ei_m_{iid}",
                                )
                            with ei5:
                                guardar_ing = st.form_submit_button("✅", help="Guardar",
                                                                     width="stretch")
                            with ei6:
                                cancelar_ing = st.form_submit_button("✖", help="Cancelar",
                                                                      width="stretch")
                        if guardar_ing:
                            if ei_detalle.strip() and ei_monto > 0:
                                _db_ing.actualizar(iid, ei_fecha, ei_detalle,
                                                   float(ei_monto), ei_tipo)
                                st.session_state["editando_ingreso_id"] = None
                                st.rerun()
                        if cancelar_ing:
                            st.session_state["editando_ingreso_id"] = None
                            st.rerun()
                    else:
                        ci_fecha, ci_detalle, ci_monto, ci_edit, ci_del = st.columns(
                            [1.5, 4, 1.5, 0.6, 0.6]
                        )
                        with ci_fecha:
                            st.caption(str(ig["fecha"]))
                        with ci_detalle:
                            st.markdown(f"**{ig['detalle']}**")
                        with ci_monto:
                            st.markdown(f"`{fmt_clp(ig['monto'])}`")
                        with ci_edit:
                            if st.button("✏️", key=f"edit_ing_{iid}", help="Editar"):
                                st.session_state["editando_ingreso_id"] = iid
                                st.rerun()
                        with ci_del:
                            if st.button("🗑", key=f"del_ing_{iid}", help="Eliminar"):
                                _db_ing.eliminar(iid)
                                st.session_state["editando_ingreso_id"] = None
                                st.rerun()

            ic_divider()

        # ---- KPIs ingresos puntuales --------------------------------
        total_ing_punt   = _db_ing.total(_gf_ini_str_i, _gf_fin_str_i)
        total_ing_fijos  = _db_ing.total_por_tipo("Fijo", _gf_ini_str_i, _gf_fin_str_i)
        total_ing_var    = _db_ing.total_por_tipo("Variable", _gf_ini_str_i, _gf_fin_str_i)
        total_ing_rec_c  = _db_ir.total_cobrado(_gf_ini_str_i, _gf_fin_str_i)

        # Costo de envío cobrado en ventas (Tiendanube) en el período
        _fi_fin = pd.Timestamp(st.session_state["gf_inicio"])
        _ff_fin = pd.Timestamp(st.session_state["gf_fin"])
        _envio_ventas = 0.0
        if df_ventas is not None:
            _df_v_fin = kv.filtrar_por_fechas(df_ventas, _fi_fin, _ff_fin)
            if not _df_v_fin.empty and "costo_envio" in _df_v_fin.columns:
                _envio_ventas = float(
                    _df_v_fin.drop_duplicates(subset="pedido_id")["costo_envio"].sum()
                )

        total_ing_all    = total_ing_punt + total_ing_rec_c + _envio_ventas

        section_header("Resumen de ingresos extra", icono="📊")
        ik1, ik2, ik3, ik4, ik5 = st.columns(5)
        with ik1:
            kpi_card("🔒", "Ingresos fijos", fmt_clp(total_ing_fijos),
                     color_acento=COLORES["ok"])
        with ik2:
            kpi_card("🔀", "Ingresos variables", fmt_clp(total_ing_var),
                     color_acento=COLORES["ok"])
        with ik3:
            kpi_card("🔁", "Recurrentes cobrados", fmt_clp(total_ing_rec_c),
                     color_acento=COLORES["secundario"])
        with ik4:
            kpi_card("🚚", "Envíos cobrados (ventas)", fmt_clp(_envio_ventas),
                     color_acento=COLORES["acento"])
        with ik5:
            kpi_card("💰", "Total ingresos extra", fmt_clp(total_ing_all),
                     color_acento=COLORES["ok"])

        # ---- Gráfico temporal de ingresos puntuales ----------------
        ingresos_all = _db_ing.listar()
        cobros_all   = _db_ir.cobros_como_lista()

        if ingresos_all or cobros_all:
            ic_divider()
            section_header("Ingresos extra en el tiempo", icono="📈")
            _rows_chart_i: list[dict] = []
            for ig in ingresos_all:
                _rows_chart_i.append({"fecha": ig["fecha"], "monto": ig["monto"], "origen": "Puntual"})
            for c in cobros_all:
                if c.get("estado") == "cobrado":
                    _rows_chart_i.append({"fecha": c["fecha"], "monto": c["monto"], "origen": "Recurrente"})

            if _rows_chart_i:
                _df_ing_t = pd.DataFrame(_rows_chart_i)
                _df_ing_t["fecha"] = pd.to_datetime(_df_ing_t["fecha"])
                _gf_ini_ig = pd.Timestamp(st.session_state.get("gf_inicio", _df_ing_t["fecha"].min()))
                _gf_fin_ig = pd.Timestamp(st.session_state.get("gf_fin", _df_ing_t["fecha"].max()))
                _mask_ig = (_df_ing_t["fecha"] >= _gf_ini_ig) & (_df_ing_t["fecha"] <= _gf_fin_ig)
                _df_ing_t = _df_ing_t[_mask_ig]

                if not _df_ing_t.empty:
                    _gran_ig = st.session_state.get("gf_gran", "ME")
                    _df_ing_agg = (
                        _df_ing_t
                        .groupby(pd.Grouper(key="fecha", freq=_gran_ig))["monto"]
                        .sum().reset_index()
                    )
                    _df_ing_agg = _df_ing_agg[_df_ing_agg["monto"] > 0]
                    if not _df_ing_agg.empty:
                        st.altair_chart(
                            grafico_barras(
                                _df_ing_agg, x="fecha", y="monto",
                                titulo="Ingresos extra por período",
                                x_tipo="T", x_titulo="Período", y_titulo="Monto ($)",
                                x_formato="%d/%m/%y", y_formato="~s",
                                color=COLORES["ok"],
                            ),
                            width="stretch",
                        )
                else:
                    st.info("No hay ingresos extra en el rango de fechas seleccionado.")

            ic_divider()
            _df_export_i = pd.concat(
                [pd.DataFrame(ingresos_all),
                 pd.DataFrame(cobros_all).rename(columns={"estado": "estado_cobro"})
                 [["fecha", "detalle", "tipo", "monto", "estado_cobro"]]
                 if cobros_all else pd.DataFrame()],
                ignore_index=True,
            )
            boton_descarga_csv(_df_export_i, "ingresos_extra.csv", "⬇️ Descargar todos los ingresos extra")

        ic_divider()

        section_header("Ingresos recurrentes", icono="🔁")
        st.caption(
            "Ingresos que se repiten periódicamente: arriendos, pensiones, pagos programados de clientes, etc. "
            "Se generan cobros individuales que puedes editar."
        )

        _db_ir.sincronizar_subscripciones()
        ic_divider()

        # ---- Formulario nueva recurrencia de ingreso ---------------
        st.markdown("#### Registrar ingreso recurrente")
        import math as _math_i

        ir_modalidad = st.radio(
            "Modalidad",
            IngresosRecurrentesDB.MODALIDADES,
            horizontal=True,
            key="ir_mod",
            format_func=lambda m: "💳 Crédito / Cuotas" if m == "credito" else "🔄 Subscripción",
        )

        if ir_modalidad == "credito":
            with st.form("form_nuevo_ing_rec_credito", clear_on_submit=True):
                irc1, irc2 = st.columns([3, 1.2])
                with irc1:
                    ir_detalle = st.text_input(
                        "Detalle", placeholder="Ej: Cobro cuotas a cliente, arriendo...",
                        key="ir_detalle_c",
                    )
                with irc2:
                    ir_tipo = st.selectbox("Tipo", IngresosDB.TIPOS, key="ir_tipo_c")
                irc3, irc4, irc5 = st.columns([1.5, 1.5, 1.5])
                with irc3:
                    ir_fecha_ini = st.date_input(
                        "Fecha primer cobro", value=pd.Timestamp.today().date(),
                        key="ir_fi_c",
                    )
                with irc4:
                    ir_periodicidad = st.selectbox(
                        "Periodicidad", IngresosRecurrentesDB.PERIODICIDADES, key="ir_per_c",
                    )
                with irc5:
                    ir_monto_total = st.number_input(
                        "Monto total ($)", min_value=0, step=1000, value=0, key="ir_total_c",
                    )
                st.caption("Opción A: define cobros → se calcula el monto por cobro. "
                           "Opción B: define monto cobro → se calculan los cobros necesarios.")
                irc6, irc7 = st.columns(2)
                with irc6:
                    ir_cuotas = st.number_input(
                        "Cantidad de cobros (0 = calcular)", min_value=0, max_value=600,
                        value=0, key="ir_cuotas_c",
                    )
                with irc7:
                    ir_monto_cobro = st.number_input(
                        "Monto por cobro (0 = calcular)", min_value=0, step=1000,
                        value=0, key="ir_montocobro_c",
                    )
                agregar_ir = st.form_submit_button("➕ Crear crédito", type="primary",
                                                   width="stretch")

            if agregar_ir:
                if not ir_detalle.strip():
                    st.warning("Ingresa un detalle.")
                elif ir_monto_total <= 0:
                    st.warning("El monto total debe ser mayor a 0.")
                elif ir_cuotas <= 0 and ir_monto_cobro <= 0:
                    st.warning("Define la cantidad de cobros o el monto por cobro.")
                else:
                    if ir_cuotas > 0:
                        _n_cobros = int(ir_cuotas)
                        _m_cobro = ir_monto_total / _n_cobros
                    else:
                        _m_cobro = float(ir_monto_cobro)
                        _n_cobros = _math_i.ceil(ir_monto_total / _m_cobro)
                    _db_ir.agregar(
                        ir_detalle, ir_tipo, ir_periodicidad,
                        _m_cobro, ir_fecha_ini, _n_cobros,
                        modalidad="credito",
                        monto_total=float(ir_monto_total),
                    )
                    st.success(
                        f"✅ '{ir_detalle}' registrado: {_n_cobros} cobros "
                        f"de {fmt_clp(_m_cobro)} (total {fmt_clp(ir_monto_total)})"
                    )
                    st.rerun()

        else:
            with st.form("form_nuevo_ing_rec_sub", clear_on_submit=True):
                irs1, irs2 = st.columns([3, 1.2])
                with irs1:
                    ir_detalle = st.text_input(
                        "Detalle", placeholder="Ej: Arriendo oficina, pensión, membresía...",
                        key="ir_detalle_s",
                    )
                with irs2:
                    ir_tipo = st.selectbox("Tipo", IngresosDB.TIPOS, key="ir_tipo_s")
                irs3, irs4, irs5 = st.columns([1.5, 1.5, 1.5])
                with irs3:
                    ir_fecha_ini = st.date_input(
                        "Fecha primer cobro", value=pd.Timestamp.today().date(),
                        key="ir_fi_s",
                    )
                with irs4:
                    ir_periodicidad = st.selectbox(
                        "Periodicidad", IngresosRecurrentesDB.PERIODICIDADES, key="ir_per_s",
                    )
                with irs5:
                    ir_monto_sub = st.number_input(
                        "Monto del cobro ($)", min_value=0, step=1000, value=0, key="ir_monto_s",
                    )
                ir_tiene_fin = st.checkbox("Tiene fecha de término", value=False, key="ir_has_fin")
                if ir_tiene_fin:
                    ir_fecha_fin = st.date_input(
                        "Fecha de término", value=pd.Timestamp.today().date(), key="ir_ffin_s",
                    )
                else:
                    ir_fecha_fin = None
                agregar_ir = st.form_submit_button("➕ Crear subscripción", type="primary",
                                                   width="stretch")

            if agregar_ir:
                if not ir_detalle.strip():
                    st.warning("Ingresa un detalle.")
                elif ir_monto_sub <= 0:
                    st.warning("El monto del cobro debe ser mayor a 0.")
                else:
                    _rid_ir = _db_ir.agregar(
                        ir_detalle, ir_tipo, ir_periodicidad,
                        float(ir_monto_sub), ir_fecha_ini, 1,
                        modalidad="subscripcion",
                        fecha_fin=ir_fecha_fin,
                    )
                    _cobros_gen_ir = len(_db_ir.listar_cobros(_rid_ir))
                    st.success(
                        f"✅ Ingreso recurrente '{ir_detalle}' registrado "
                        f"con {_cobros_gen_ir} cobros generados hasta hoy."
                    )
                    st.rerun()

        ic_divider()

        # ---- Lista de recurrencias de ingresos ----------------------
        _ing_recurrentes = _db_ir.listar()

        if not _ing_recurrentes:
            empty_state("🔁", "Sin ingresos recurrentes",
                        "Agrega ingresos recurrentes usando el formulario de arriba.")
        else:
            if "editando_ing_rec_id" not in st.session_state:
                st.session_state["editando_ing_rec_id"] = None
            if "viendo_cobros_id" not in st.session_state:
                st.session_state["viendo_cobros_id"] = None

            _total_cobrado_ir    = _db_ir.total_cobrado()
            _total_proyectado_ir = _db_ir.total_proyectado()
            irk1, irk2, irk3 = st.columns(3)
            with irk1:
                kpi_card("✅", "Total cobrado", fmt_clp(_total_cobrado_ir),
                         color_acento=COLORES["ok"])
            with irk2:
                kpi_card("📅", "Proyectado (todos los cobros)", fmt_clp(_total_proyectado_ir),
                         color_acento=COLORES["advertencia"])
            with irk3:
                _pendiente_ir = _total_proyectado_ir - _total_cobrado_ir
                kpi_card("⏳", "Pendiente por cobrar", fmt_clp(_pendiente_ir),
                         color_acento=COLORES["secundario"])
            ic_divider()

            for irec in _ing_recurrentes:
                irid = irec["id"]
                _activo_ir = bool(irec["activo"])
                _modalidad_ir = irec.get("modalidad", "credito")
                _pct_ir = (irec["cobros_cobrados"] / irec["cuotas_totales"] * 100
                           if irec["cuotas_totales"] > 0 else 0)
                _icono_ir = "🟢" if _activo_ir else "⏸️"
                if _modalidad_ir == "subscripcion":
                    _fin_ir = irec.get("fecha_fin")
                    _fin_txt_ir = f" → {_fin_ir}" if _fin_ir else " → indefinida"
                    _resumen_ir = (
                        f"{_icono_ir} 🔄 **{irec['detalle']}** — "
                        f"subscripción {irec['periodicidad']} · {irec['tipo']} · "
                        f"{fmt_clp(irec['monto_base'])}/cobro · "
                        f"cobros {irec['cobros_cobrados']}/{irec['cuotas_totales']}{_fin_txt_ir}"
                    )
                else:
                    _mt_ir = irec.get("monto_total", 0) or 0
                    _total_txt_ir = f" · total {fmt_clp(_mt_ir)}" if _mt_ir > 0 else ""
                    _resumen_ir = (
                        f"{_icono_ir} 💳 **{irec['detalle']}** — "
                        f"crédito {irec['periodicidad']} · {irec['tipo']} · "
                        f"{fmt_clp(irec['monto_base'])}/cobro · "
                        f"cobro {irec['cobros_cobrados']}/{irec['cuotas_totales']} "
                        f"({_pct_ir:.0f}%){_total_txt_ir}"
                    )

                if st.session_state["editando_ing_rec_id"] == irid:
                    _mod_ir_act = irec.get("modalidad", "credito")
                    with st.form(key=f"edit_ing_rec_{irid}"):
                        ire1, ire2 = st.columns([3, 1.2])
                        with ire1:
                            ire_det = st.text_input("Detalle", value=irec["detalle"],
                                                    key=f"ire_det_{irid}")
                        with ire2:
                            ire_tipo = st.selectbox(
                                "Tipo", IngresosDB.TIPOS,
                                index=IngresosDB.TIPOS.index(irec.get("tipo", "Fijo")),
                                key=f"ire_tipo_{irid}",
                            )
                        ire_c1, ire_c2 = st.columns(2)
                        with ire_c1:
                            ire_fi = st.date_input(
                                "Primer cobro",
                                value=pd.Timestamp(irec["fecha_inicio"]).date(),
                                key=f"ire_fi_{irid}",
                            )
                        with ire_c2:
                            ire_per = st.selectbox(
                                "Periodicidad", IngresosRecurrentesDB.PERIODICIDADES,
                                index=IngresosRecurrentesDB.PERIODICIDADES.index(irec["periodicidad"]),
                                key=f"ire_per_{irid}",
                            )
                        if _mod_ir_act == "credito":
                            ire_m1, ire_m2, ire_m3 = st.columns(3)
                            with ire_m1:
                                ire_monto_total = st.number_input(
                                    "Monto total ($)", min_value=1, step=1000,
                                    value=int(irec.get("monto_total", 0) or irec["monto_base"] * irec["cuotas_totales"]),
                                    key=f"ire_mt_{irid}",
                                )
                            with ire_m2:
                                ire_cuotas = st.number_input(
                                    "Cobros totales", min_value=1, max_value=600,
                                    value=int(irec["cuotas_totales"]),
                                    key=f"ire_cuotas_{irid}",
                                )
                            with ire_m3:
                                _monto_cob = ire_monto_total / ire_cuotas if ire_cuotas > 0 else 0
                                st.metric("Monto/cobro", fmt_clp(int(_monto_cob)))
                        else:
                            ire_s1, ire_s2 = st.columns(2)
                            with ire_s1:
                                ire_monto_cobro = st.number_input(
                                    "Monto cobro ($)", min_value=1, step=1000,
                                    value=int(irec["monto_base"]),
                                    key=f"ire_mc_{irid}",
                                )
                            with ire_s2:
                                _ff_ir_act = irec.get("fecha_fin")
                                ire_tiene_fin = st.checkbox(
                                    "Tiene fecha de término",
                                    value=_ff_ir_act is not None,
                                    key=f"ire_tfin_{irid}",
                                )
                            if ire_tiene_fin:
                                _ff_ir_val = pd.Timestamp(_ff_ir_act).date() if _ff_ir_act else pd.Timestamp.today().date()
                                ire_fecha_fin = st.date_input(
                                    "Fecha de término", value=_ff_ir_val,
                                    key=f"ire_ff_{irid}",
                                )
                        irb1, irb2 = st.columns(2)
                        with irb1:
                            guardar_ir = st.form_submit_button("✅ Guardar",
                                                               width="stretch")
                        with irb2:
                            cancelar_ir = st.form_submit_button("✖ Cancelar",
                                                                width="stretch")
                    if guardar_ir and ire_det.strip():
                        if _mod_ir_act == "credito":
                            _mc_ir = int(_math_i.ceil(ire_monto_total / ire_cuotas)) if ire_cuotas > 0 else 0
                            _db_ir.actualizar(
                                irid, ire_det, ire_tipo, ire_per,
                                float(_mc_ir), ire_fi, int(ire_cuotas),
                                modalidad="credito",
                                monto_total=float(ire_monto_total),
                            )
                        else:
                            _ff_ir_str = str(ire_fecha_fin) if ire_tiene_fin else None
                            _db_ir.actualizar(
                                irid, ire_det, ire_tipo, ire_per,
                                float(ire_monto_cobro), ire_fi, 0,
                                modalidad="subscripcion",
                                monto_total=0.0,
                                fecha_fin=_ff_ir_str,
                            )
                        st.session_state["editando_ing_rec_id"] = None
                        st.rerun()
                    if cancelar_ir:
                        st.session_state["editando_ing_rec_id"] = None
                        st.rerun()
                else:
                    ircol_txt, ircol_edit, ircol_pausa, ircol_cobros, ircol_del = st.columns(
                        [5, 0.6, 0.6, 0.7, 0.6]
                    )
                    with ircol_txt:
                        st.markdown(_resumen_ir)
                    with ircol_edit:
                        if st.button("✏️", key=f"edit_ing_rec_{irid}", help="Editar cabecera"):
                            st.session_state["editando_ing_rec_id"] = irid
                            st.session_state["viendo_cobros_id"] = None
                            st.rerun()
                    with ircol_pausa:
                        _lbl_p_ir = "▶️" if not _activo_ir else "⏸️"
                        _hlp_p_ir = "Activar" if not _activo_ir else "Pausar"
                        if st.button(_lbl_p_ir, key=f"pausa_ing_rec_{irid}", help=_hlp_p_ir):
                            _db_ir.set_activo(irid, not _activo_ir)
                            st.rerun()
                    with ircol_cobros:
                        _ver_c_ir = "🙈 Cobros" if st.session_state["viendo_cobros_id"] == irid else "👁 Cobros"
                        if st.button(_ver_c_ir, key=f"ver_cobros_{irid}", width="stretch"):
                            st.session_state["viendo_cobros_id"] = (
                                None if st.session_state["viendo_cobros_id"] == irid else irid
                            )
                            st.rerun()
                    with ircol_del:
                        if st.button("🗑", key=f"del_ing_rec_{irid}", help="Eliminar recurrencia y cobros"):
                            _db_ir.eliminar(irid)
                            st.session_state["editando_ing_rec_id"] = None
                            st.session_state["viendo_cobros_id"] = None
                            st.rerun()

                    if st.session_state.get("viendo_cobros_id") == irid:
                        _cobros_ir = _db_ir.listar_cobros(irid)
                        if "editando_cobro_id" not in st.session_state:
                            st.session_state["editando_cobro_id"] = None

                        with st.container():
                            st.markdown("<div style='margin-left:2rem'>", unsafe_allow_html=True)
                            for cobro in _cobros_ir:
                                cbid = cobro["id"]
                                _estado_cb = cobro["estado"]
                                _icon_cb = "✅" if _estado_cb == "cobrado" else "⏳"

                                if st.session_state.get("editando_cobro_id") == cbid:
                                    with st.form(key=f"edit_cobro_{cbid}"):
                                        cb1, cb2, cb3, cb4, cb5 = st.columns([0.4, 1.5, 1.5, 1.5, 1])
                                        with cb1:
                                            st.markdown(f"**#{cobro['numero_cobro']}**")
                                        with cb2:
                                            ecb_fecha = st.date_input(
                                                "Fecha",
                                                value=pd.Timestamp(cobro["fecha"]).date(),
                                                key=f"ecb_f_{cbid}",
                                            )
                                        with cb3:
                                            ecb_monto = st.number_input(
                                                "Monto ($)", min_value=1, step=1000,
                                                value=int(cobro["monto"]),
                                                key=f"ecb_m_{cbid}",
                                            )
                                        with cb4:
                                            ecb_estado = st.selectbox(
                                                "Estado", ["pendiente", "cobrado"],
                                                index=0 if _estado_cb == "pendiente" else 1,
                                                key=f"ecb_e_{cbid}",
                                            )
                                        with cb5:
                                            _ok_cb = st.form_submit_button("✅",
                                                        width="stretch")
                                            _can_cb = st.form_submit_button("✖",
                                                        width="stretch")
                                    if _ok_cb:
                                        _db_ir.actualizar_cobro(
                                            cbid, ecb_fecha, float(ecb_monto), ecb_estado
                                        )
                                        st.session_state["editando_cobro_id"] = None
                                        st.rerun()
                                    if _can_cb:
                                        st.session_state["editando_cobro_id"] = None
                                        st.rerun()
                                else:
                                    cb1, cb2, cb3, cb4, cb5 = st.columns([0.5, 1.5, 2, 1.5, 0.6])
                                    with cb1:
                                        st.caption(f"#{cobro['numero_cobro']}")
                                    with cb2:
                                        st.caption(str(cobro["fecha"]))
                                    with cb3:
                                        st.markdown(f"`{fmt_clp(cobro['monto'])}`")
                                    with cb4:
                                        st.markdown(f"{_icon_cb} {_estado_cb}")
                                    with cb5:
                                        if st.button("✏️", key=f"edit_cobro_{cbid}",
                                                     help="Editar cobro"):
                                            st.session_state["editando_cobro_id"] = cbid
                                            st.rerun()
                            st.markdown("</div>", unsafe_allow_html=True)

                st.divider()

    # ================================================================
    # SUB-TAB 2: SALIDAS DE DINERO
    # ================================================================
    with sub_salidas:
        section_header("Salidas de dinero", icono="📤")
        import math as _math
        ic_divider()

        # ---- Caja --------------------------------------------------
        section_header("Caja", icono="💵")
        caja_actual = config_get("caja")

        st.metric("Saldo actual en caja", fmt_clp(caja_actual))

        _modo_caja = st.radio(
            "¿Qué deseas hacer?",
            ["📝 Establecer saldo", "➕ Registrar ingreso", "➖ Registrar egreso"],
            horizontal=True,
            key="modo_caja",
        )

        if _modo_caja == "📝 Establecer saldo":
            col_caja, col_caja_btn = st.columns([2, 1])
            with col_caja:
                nuevo_caja = st.number_input(
                    "Nuevo saldo en caja ($)",
                    min_value=0,
                    step=1000,
                    value=int(caja_actual),
                    help="Reemplaza el saldo actual con este valor exacto.",
                )
            with col_caja_btn:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                if st.button("💾 Guardar", type="primary", width="stretch",
                             key="btn_guardar_caja"):
                    config_set("caja", float(nuevo_caja))
                    st.success("Saldo de caja actualizado.")
                    st.rerun()

        elif _modo_caja == "➕ Registrar ingreso":
            with st.form("form_ingreso_caja", clear_on_submit=True):
                col_cin1, col_cin2, col_cin3 = st.columns([3, 2, 1])
                with col_cin1:
                    _cin_desc = st.text_input(
                        "Descripción",
                        placeholder="Ej: Venta en efectivo, retiro del banco…",
                        key="cin_desc",
                    )
                with col_cin2:
                    _cin_monto = st.number_input(
                        "Monto a ingresar ($)",
                        min_value=1,
                        step=1000,
                        value=1000,
                        key="cin_monto",
                    )
                with col_cin3:
                    st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                    _cin_submit = st.form_submit_button("➕ Ingresar", type="primary",
                                                        width="stretch")
            if _cin_submit:
                _nuevo_saldo_cin = caja_actual + float(_cin_monto)
                config_set("caja", _nuevo_saldo_cin)
                st.success(
                    f"✅ Se ingresaron **{fmt_clp(_cin_monto)}** a la caja. "
                    f"Nuevo saldo: **{fmt_clp(_nuevo_saldo_cin)}**."
                )
                st.rerun()

        else:  # Egreso
            with st.form("form_egreso_caja", clear_on_submit=True):
                col_ceg1, col_ceg2, col_ceg3 = st.columns([3, 2, 1])
                with col_ceg1:
                    _ceg_desc = st.text_input(
                        "Descripción",
                        placeholder="Ej: Pago proveedor, compra insumos…",
                        key="ceg_desc",
                    )
                with col_ceg2:
                    _ceg_monto = st.number_input(
                        "Monto a retirar ($)",
                        min_value=1,
                        step=1000,
                        value=1000,
                        key="ceg_monto",
                    )
                with col_ceg3:
                    st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                    _ceg_submit = st.form_submit_button("➖ Retirar", type="primary",
                                                        width="stretch")
            if _ceg_submit:
                _nuevo_saldo_ceg = caja_actual - float(_ceg_monto)
                config_set("caja", _nuevo_saldo_ceg)
                if _nuevo_saldo_ceg < 0:
                    st.warning(
                        f"⚠️ Caja en negativo tras retirar **{fmt_clp(_ceg_monto)}**. "
                        f"Nuevo saldo: **{fmt_clp(_nuevo_saldo_ceg)}**."
                    )
                else:
                    st.success(
                        f"✅ Se retiraron **{fmt_clp(_ceg_monto)}** de la caja. "
                        f"Nuevo saldo: **{fmt_clp(_nuevo_saldo_ceg)}**."
                    )
                st.rerun()

        ic_divider()

        # ---- Gastos operacionales ----------------------------------
        section_header("Gastos operacionales", icono="💸")
        st.caption("Gastos fijos (arriendo, servicios) y variables (publicidad, materiales, etc.).")
        ic_divider()

        # ---- Formulario nuevo gasto --------------------------------
        st.markdown("#### Registrar nuevo gasto")
        _fg_tipo_sel = st.radio("Tipo de gasto", GastosDB.TIPOS, horizontal=True, key="fg_tipo_radio")
        _gasto_es_proj = st.checkbox(
            "📅 Fecha futura — registrar como proyección de flujo de caja",
            key="fg_es_proyeccion",
        )
        with st.form("form_nuevo_gasto", clear_on_submit=True):
            if _fg_tipo_sel == "Fijo":
                col_f, col_per, col_d, col_m, col_btn = st.columns([1.3, 1.4, 3, 1.5, 1])
                with col_f:
                    nueva_fecha_g = st.date_input(
                        "Fecha inicio",
                        value=pd.Timestamp.today().date(),
                        key="fg_fecha",
                        help="Si es anterior a hoy, se crean todos los registros hasta hoy.",
                    )
                with col_per:
                    _PERIODOS_G = ["Diario", "Semanal", "Mensual", "Anual"]
                    nueva_per_g = st.selectbox("Periodicidad", _PERIODOS_G, index=2, key="fg_periodicidad")
                with col_d:
                    nuevo_detalle_g = st.text_input(
                        "Detalle",
                        placeholder="Ej: Arriendo bodega, Netflix, hosting...",
                        key="fg_detalle",
                    )
                with col_m:
                    nuevo_monto_g = st.number_input("Monto por ocurrencia ($)", min_value=0, step=1000,
                                                    value=0, key="fg_monto")
                with col_btn:
                    st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                    agregar_g = st.form_submit_button("➕ Agregar", type="primary", width="stretch")
            else:
                col_f, col_d, col_m, col_btn = st.columns([1.3, 3.5, 1.5, 1])
                with col_f:
                    nueva_fecha_g = st.date_input("Fecha", value=pd.Timestamp.today().date(), key="fg_fecha")
                with col_d:
                    nuevo_detalle_g = st.text_input(
                        "Detalle",
                        placeholder="Ej: Publicidad Meta, compra materiales, envío...",
                        key="fg_detalle",
                    )
                with col_m:
                    nuevo_monto_g = st.number_input("Monto ($)", min_value=0, step=1000,
                                                    value=0, key="fg_monto")
                with col_btn:
                    st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                    agregar_g = st.form_submit_button("➕ Agregar", type="primary", width="stretch")
                nueva_per_g = None

        if agregar_g:
            if not nuevo_detalle_g.strip():
                st.warning("Ingresa un detalle para el gasto.")
            elif nuevo_monto_g <= 0:
                st.warning("El monto debe ser mayor a 0.")
            elif _fg_tipo_sel == "Fijo":
                # Generar todos los registros desde la fecha de inicio hasta hoy
                from dateutil.relativedelta import relativedelta as _rdelta_g
                _fg_inicio = pd.Timestamp(nueva_fecha_g)
                _fg_hoy    = pd.Timestamp.today().normalize()
                _fg_delta_simple = {"Diario": pd.Timedelta(days=1), "Semanal": pd.Timedelta(weeks=1)}
                _fg_fecha_actual = _fg_inicio
                _fg_count = 0
                while _fg_fecha_actual <= _fg_hoy:
                    _db_g.agregar(_fg_fecha_actual.date(), nuevo_detalle_g, float(nuevo_monto_g), "Fijo")
                    _fg_count += 1
                    if nueva_per_g == "Mensual":
                        _fg_fecha_actual = _fg_fecha_actual + _rdelta_g(months=1)
                    elif nueva_per_g == "Anual":
                        _fg_fecha_actual = _fg_fecha_actual + _rdelta_g(years=1)
                    elif nueva_per_g in _fg_delta_simple:
                        _fg_fecha_actual = _fg_fecha_actual + _fg_delta_simple[nueva_per_g]
                    else:
                        break
                st.success(
                    f"✅ Se crearon **{_fg_count}** registro(s) de **{nuevo_detalle_g}** "
                    f"({nueva_per_g.lower()}, {fmt_clp(nuevo_monto_g)} c/u)."
                )
                st.rerun()
            else:
                try:
                    _db_g.agregar(
                        nueva_fecha_g, nuevo_detalle_g, float(nuevo_monto_g), "Variable",
                        es_proyeccion=_gasto_es_proj,
                    )
                    st.rerun()
                except ValueError as _e:
                    if str(_e) == "fecha_futura":
                        st.warning(
                            "⚠️ La fecha ingresada es futura. "
                            "Si querés registrar una proyección de flujo de caja, "
                            "marcá la casilla **'Fecha futura — registrar como proyección'** "
                            "e intentá de nuevo."
                        )
                    else:
                        raise

        ic_divider()

        # ---- Importar compras desde Mercado Libre ------------------
        section_header("Importar compras desde Mercado Libre", icono="🛒")
        with st.expander("📥 Subir reporte de compras (.csv)", expanded=False):
            st.caption(
                "Sube el reporte de compras exportado desde tu cuenta de Mercado Libre "
                "(Mis compras → Historial → Exportar CSV). Separador: punto y coma `;`."
            )
            _ml_upload = st.file_uploader(
                "Reporte de compras (CSV)",
                type=["csv"],
                key="ml_compras_upload",
                label_visibility="collapsed",
            )
            if _ml_upload is not None:
                try:
                    _df_ml = parsear_reporte_ml(_ml_upload)
                    _refs_exist = _db_g.refs_externas_existentes()
                    _df_nuevas, _df_dup = filtrar_nuevos_ml(_df_ml, _refs_exist)

                    if not _df_dup.empty:
                        st.info(
                            f"ℹ️ {len(_df_dup)} fila(s) ya importadas anteriormente "
                            "serán omitidas."
                        )

                    if _df_nuevas.empty:
                        st.success(
                            "✅ Todas las compras de este reporte ya fueron importadas."
                        )
                    else:
                        st.markdown(
                            f"**{len(_df_nuevas)} compra(s) nuevas** · "
                            f"Total: **{fmt_clp(_df_nuevas['_monto'].sum())}**"
                        )
                        st.dataframe(
                            _df_nuevas[["_fecha", "Producto", "_precio_total",
                                        "_envio", "_monto"]].rename(columns={
                                "_fecha": "Fecha",
                                "_precio_total": "Precio total",
                                "_envio": "Envío",
                                "_monto": "Total",
                            }).style.format({
                                "Precio total": lambda v: fmt_clp(v),
                                "Envío": lambda v: fmt_clp(v),
                                "Total": lambda v: fmt_clp(v),
                            }),
                            hide_index=True,
                            use_container_width=True,
                        )
                        if st.button(
                            f"✅ Importar {len(_df_nuevas)} gasto(s)",
                            type="primary",
                            key="btn_importar_ml",
                        ):
                            _filas_imp = df_a_registros_gasto(_df_nuevas)
                            _n_imp = _db_g.agregar_muchos(_filas_imp)
                            st.success(
                                f"✅ Se importaron **{_n_imp}** gastos por un total de "
                                f"**{fmt_clp(_df_nuevas['_monto'].sum())}**."
                            )
                            st.rerun()
                except ErrorFormatoML as _ml_fmt_exc:
                    st.error(f"Formato inválido: {_ml_fmt_exc}")
                except Exception as _ml_exc:
                    st.error(f"Error al procesar el archivo: {_ml_exc}")

        ic_divider()

        if "editando_gasto_id" not in st.session_state:
            st.session_state["editando_gasto_id"] = None

        # Rango de fechas activo (se usa para filtrar la lista y los KPIs)
        _gf_ini_str = str(st.session_state.get("gf_inicio", "")) or None
        _gf_fin_str = str(st.session_state.get("gf_fin", "")) or None

        # ---- Gastos fijos y variables por separado -----------------
        _fi_label = str(st.session_state.get("gf_inicio", ""))
        _ff_label = str(st.session_state.get("gf_fin", ""))
        st.caption(f"📅 Mostrando gastos del período **{_fi_label}** al **{_ff_label}** · Cambia el rango en el panel lateral")
        for tipo_label, icono_tipo in [("Fijo", "🔒"), ("Variable", "🔀")]:
            gastos_tipo = _db_g.listar_por_tipo(tipo_label, _gf_ini_str, _gf_fin_str)
            total_tipo  = sum(g["monto"] for g in gastos_tipo)
            section_header(
                f"Gastos {tipo_label.lower()}s — {fmt_clp(total_tipo)}",
                icono=icono_tipo,
            )
            if not gastos_tipo:
                empty_state(icono_tipo, f"Sin gastos {tipo_label.lower()}s",
                            f"Agrega gastos con tipo '{tipo_label}' usando el formulario de arriba.")
            else:
                for g in gastos_tipo:
                    gid = g["id"]
                    if st.session_state["editando_gasto_id"] == gid:
                        with st.form(key=f"edit_gasto_{gid}"):
                            ec1, ec2, ec3, ec4, ec5, ec6 = st.columns([1.2, 1.2, 3, 1.5, 0.7, 0.7])
                            with ec1:
                                e_fecha = st.date_input(
                                    "Fecha",
                                    value=pd.Timestamp(g["fecha"]).date(),
                                    key=f"ef_{gid}",
                                )
                            with ec2:
                                e_tipo = st.selectbox(
                                    "Tipo", GastosDB.TIPOS,
                                    index=GastosDB.TIPOS.index(g.get("tipo", "Variable")),
                                    key=f"et_{gid}",
                                )
                            with ec3:
                                e_detalle = st.text_input("Detalle", value=g["detalle"],
                                                          key=f"ed_{gid}")
                            with ec4:
                                e_monto = st.number_input(
                                    "Monto ($)", min_value=1, step=1000,
                                    value=int(g["monto"]), key=f"em_{gid}",
                                )
                            with ec5:
                                guardar_g = st.form_submit_button("✅", help="Guardar",
                                                                   width="stretch")
                            with ec6:
                                cancelar_g = st.form_submit_button("✖", help="Cancelar",
                                                                    width="stretch")
                        if guardar_g:
                            if e_detalle.strip() and e_monto > 0:
                                _db_g.actualizar(gid, e_fecha, e_detalle,
                                                 float(e_monto), e_tipo)
                                st.session_state["editando_gasto_id"] = None
                                st.rerun()
                        if cancelar_g:
                            st.session_state["editando_gasto_id"] = None
                            st.rerun()
                    else:
                        col_fecha, col_detalle, col_monto, col_edit, col_del = st.columns(
                            [1.5, 4, 1.5, 0.6, 0.6]
                        )
                        with col_fecha:
                            st.caption(str(g["fecha"]))
                        with col_detalle:
                            st.markdown(f"**{g['detalle']}**")
                        with col_monto:
                            st.markdown(f"`{fmt_clp(g['monto'])}`")
                        with col_edit:
                            if st.button("✏️", key=f"edit_gasto_{gid}", help="Editar"):
                                st.session_state["editando_gasto_id"] = gid
                                st.rerun()
                        with col_del:
                            if st.button("🗑", key=f"del_gasto_{gid}", help="Eliminar"):
                                _db_g.eliminar(gid)
                                st.session_state["editando_gasto_id"] = None
                                st.rerun()

            ic_divider()

        # ---- KPIs gastos + patrimonio --------------------------------
        total_gastos_punt   = _db_g.total(_gf_ini_str, _gf_fin_str)
        total_fijos         = _db_g.total_por_tipo("Fijo", _gf_ini_str, _gf_fin_str)
        total_variables     = _db_g.total_por_tipo("Variable", _gf_ini_str, _gf_fin_str)
        total_recurrentes_p = _db_r.total_pagado(_gf_ini_str, _gf_fin_str)
        total_gastos        = total_gastos_punt + total_recurrentes_p
        caja_guardada       = config_get("caja")

        section_header("Resumen de gastos", icono="🏦")
        ck1, ck2, ck3, ck4, ck5 = st.columns(5)
        with ck1:
            kpi_card("💵", "Caja", fmt_clp(caja_guardada), color_acento=COLORES["ok"])
        with ck2:
            kpi_card("🔒", "Gastos fijos", fmt_clp(total_fijos),
                     color_acento=COLORES["advertencia"])
        with ck3:
            kpi_card("🔀", "Gastos variables", fmt_clp(total_variables),
                     color_acento=COLORES["advertencia"])
        with ck4:
            kpi_card("🔁", "Suscripciones pagadas", fmt_clp(total_recurrentes_p),
                     color_acento=COLORES["secundario"])
        with ck5:
            kpi_card("💸", "Total salidas", fmt_clp(total_gastos),
                     color_acento=COLORES["primario"])

        gastos_all = _db_g.listar()
        cuotas_all = _db_r.cuotas_como_lista()

        # ---- Gráfico temporal de gastos ----------------------------
        if gastos_all or cuotas_all:
            ic_divider()
            section_header("Gastos en el tiempo", icono="📈")
            # Construir DataFrame unificado con fecha y monto
            _rows_chart: list[dict] = []
            for g in gastos_all:
                _rows_chart.append({"fecha": g["fecha"], "monto": g["monto"], "origen": "Puntual"})
            for c in cuotas_all:
                if c.get("estado") == "pagado":
                    _rows_chart.append({"fecha": c["fecha"], "monto": c["monto"], "origen": "Recurrente"})

            if _rows_chart:
                _df_gastos_t = pd.DataFrame(_rows_chart)
                _df_gastos_t["fecha"] = pd.to_datetime(_df_gastos_t["fecha"])
                # Filtrar por rango global
                _gf_ini_g = pd.Timestamp(st.session_state.get("gf_inicio", _df_gastos_t["fecha"].min()))
                _gf_fin_g = pd.Timestamp(st.session_state.get("gf_fin", _df_gastos_t["fecha"].max()))
                _mask_g = (_df_gastos_t["fecha"] >= _gf_ini_g) & (_df_gastos_t["fecha"] <= _gf_fin_g)
                _df_gastos_t = _df_gastos_t[_mask_g]

                if not _df_gastos_t.empty:
                    _gran_g = st.session_state.get("gf_gran", "ME")
                    _df_gastos_agg = (
                        _df_gastos_t
                        .groupby(pd.Grouper(key="fecha", freq=_gran_g))["monto"]
                        .sum()
                        .reset_index()
                    )
                    _df_gastos_agg = _df_gastos_agg[_df_gastos_agg["monto"] > 0]

                    if not _df_gastos_agg.empty:
                        st.altair_chart(
                            grafico_barras(
                                _df_gastos_agg,
                                x="fecha",
                                y="monto",
                                titulo="Gastos por período",
                                x_tipo="T",
                                x_titulo="Período",
                                y_titulo="Monto ($)",
                                x_formato="%d/%m/%y",
                                y_formato="~s",
                                color=COLORES["primario"],
                            ),
                            width="stretch",
                        )
                else:
                    st.info("No hay gastos en el rango de fechas seleccionado.")

            ic_divider()
            _df_export = pd.concat(
                [pd.DataFrame(gastos_all),
                 pd.DataFrame(cuotas_all).rename(columns={"estado": "estado_cuota"})
                 [["fecha", "detalle", "tipo", "monto", "estado_cuota"]]
                 if cuotas_all else pd.DataFrame()],
                ignore_index=True,
            )
            boton_descarga_csv(_df_export, "gastos.csv", "⬇️ Descargar todos los gastos")

        ic_divider()

        section_header("Suscripciones y créditos", icono="🔁")
        st.caption(
            "Subscripciones (cobros periódicos indefinidos) y cuotas (monto dividido en N pagos). "
            "Se generan cuotas individuales que puedes editar."
        )

        # Sincronizar subscripciones: genera cuotas nuevas hasta hoy
        _db_r.sincronizar_subscripciones()

        ic_divider()

        # ---- Formulario nueva recurrencia -------------------------
        st.markdown("#### Registrar recurrencia")
        import math as _math

        r_modalidad = st.radio(
            "Modalidad",
            RecurrentesDB.MODALIDADES,
            horizontal=True,
            key="rr_mod",
            format_func=lambda m: "💳 Crédito / Cuotas" if m == "credito" else "🔄 Subscripción",
        )

        if r_modalidad == "credito":
            # ── Formulario Crédito ──
            with st.form("form_nueva_recurrencia_credito", clear_on_submit=True):
                rc1, rc2 = st.columns([3, 1.2])
                with rc1:
                    r_detalle = st.text_input(
                        "Detalle",
                        placeholder="Ej: Cuotas préstamo, compra en cuotas...",
                        key="rr_detalle_c",
                    )
                with rc2:
                    r_tipo = st.selectbox("Tipo", GastosDB.TIPOS, key="rr_tipo_c")
                rc3, rc4, rc5 = st.columns([1.5, 1.5, 1.5])
                with rc3:
                    r_fecha_ini = st.date_input(
                        "Fecha primera cuota",
                        value=pd.Timestamp.today().date(),
                        key="rr_fi_c",
                    )
                with rc4:
                    r_periodicidad = st.selectbox(
                        "Periodicidad", RecurrentesDB.PERIODICIDADES, key="rr_per_c",
                    )
                with rc5:
                    r_monto_total = st.number_input(
                        "Monto total ($)", min_value=0, step=1000, value=0,
                        key="rr_total_c",
                    )
                rc_t1, rc_t2 = st.columns([3, 2])
                with rc_t1:
                    st.caption("Opción A: define cuotas → se calcula el monto por cuota. "
                               "Opción B: define monto cuota → se calculan las cuotas necesarias.")
                with rc_t2:
                    r_tasa = st.number_input(
                        "Tasa interés mensual (%)",
                        min_value=0.0, max_value=30.0, value=0.0, step=0.01,
                        format="%.2f",
                        key="rr_tasa_c",
                        help="Con tasa > 0 se aplica amortización francesa. Deja en 0 para cuotas sin interés.",
                    )
                rc6, rc7 = st.columns(2)
                with rc6:
                    r_cuotas = st.number_input(
                        "Cantidad de cuotas (0 = calcular)", min_value=0, max_value=600,
                        value=0, key="rr_cuotas_c",
                    )
                with rc7:
                    r_monto_cuota = st.number_input(
                        "Monto por cuota (0 = calcular)", min_value=0, step=1000,
                        value=0, key="rr_montocuota_c",
                    )
                agregar_r = st.form_submit_button("➕ Crear crédito", type="primary",
                                                  width="stretch")

            if agregar_r:
                if not r_detalle.strip():
                    st.warning("Ingresa un detalle.")
                elif r_monto_total <= 0:
                    st.warning("El monto total debe ser mayor a 0.")
                elif r_cuotas <= 0 and r_monto_cuota <= 0 and r_tasa == 0:
                    st.warning("Define la cantidad de cuotas o el monto por cuota.")
                else:
                    if r_tasa > 0:
                        # Amortización francesa: requiere cuotas definidas
                        _n_cuotas = int(r_cuotas) if r_cuotas > 0 else (
                            _math.ceil(r_monto_total / r_monto_cuota) if r_monto_cuota > 0 else 0
                        )
                        if _n_cuotas <= 0:
                            st.warning("Con tasa de interés debes definir la cantidad de cuotas.")
                        else:
                            from modules.finanzas import calcular_amortizacion as _calc_amort
                            _tabla = _calc_amort(float(r_monto_total), float(r_tasa), _n_cuotas)
                            _m_cuota = _tabla[0]["cuota"]
                            _db_r.agregar(
                                r_detalle, r_tipo, r_periodicidad,
                                _m_cuota, r_fecha_ini, _n_cuotas,
                                modalidad="credito",
                                monto_total=float(r_monto_total),
                                tasa_interes=float(r_tasa),
                            )
                            _total_pagar = sum(c["cuota"] for c in _tabla)
                            st.success(
                                f"✅ '{r_detalle}' registrado: {_n_cuotas} cuotas "
                                f"(primera: {fmt_clp(_m_cuota)} · total a pagar: {fmt_clp(_total_pagar)} · "
                                f"intereses: {fmt_clp(_total_pagar - r_monto_total)})"
                            )
                            st.rerun()
                    else:
                        if r_cuotas > 0:
                            _n_cuotas = int(r_cuotas)
                            _m_cuota = r_monto_total / _n_cuotas
                        else:
                            _m_cuota = float(r_monto_cuota)
                            _n_cuotas = _math.ceil(r_monto_total / _m_cuota)
                        _db_r.agregar(
                            r_detalle, r_tipo, r_periodicidad,
                            _m_cuota, r_fecha_ini, _n_cuotas,
                            modalidad="credito",
                            monto_total=float(r_monto_total),
                        )
                        st.success(
                            f"✅ '{r_detalle}' registrado: {_n_cuotas} cuotas "
                            f"de {fmt_clp(_m_cuota)} (total {fmt_clp(r_monto_total)})"
                        )
                        st.rerun()

        else:
            # ── Formulario Subscripción ──
            with st.form("form_nueva_recurrencia_sub", clear_on_submit=True):
                rs1, rs2 = st.columns([3, 1.2])
                with rs1:
                    r_detalle = st.text_input(
                        "Detalle",
                        placeholder="Ej: Canva Pro, Netflix, hosting...",
                        key="rr_detalle_s",
                    )
                with rs2:
                    r_tipo = st.selectbox("Tipo", GastosDB.TIPOS, key="rr_tipo_s")
                rs3, rs4, rs5 = st.columns([1.5, 1.5, 1.5])
                with rs3:
                    r_fecha_ini = st.date_input(
                        "Fecha primer cobro",
                        value=pd.Timestamp.today().date(),
                        key="rr_fi_s",
                    )
                with rs4:
                    r_periodicidad = st.selectbox(
                        "Periodicidad", RecurrentesDB.PERIODICIDADES, key="rr_per_s",
                    )
                with rs5:
                    r_monto_sub = st.number_input(
                        "Monto del cobro ($)", min_value=0, step=1000, value=0,
                        key="rr_monto_s",
                    )
                r_tiene_fin = st.checkbox(
                    "Tiene fecha de término", value=False, key="rr_has_fin",
                )
                if r_tiene_fin:
                    r_fecha_fin = st.date_input(
                        "Fecha de término",
                        value=pd.Timestamp.today().date(),
                        key="rr_ffin_s",
                    )
                else:
                    r_fecha_fin = None
                agregar_r = st.form_submit_button("➕ Crear subscripción", type="primary",
                                                  width="stretch")

            if agregar_r:
                if not r_detalle.strip():
                    st.warning("Ingresa un detalle.")
                elif r_monto_sub <= 0:
                    st.warning("El monto del cobro debe ser mayor a 0.")
                else:
                    _rid_new = _db_r.agregar(
                        r_detalle, r_tipo, r_periodicidad,
                        float(r_monto_sub), r_fecha_ini, 1,
                        modalidad="subscripcion",
                        fecha_fin=r_fecha_fin,
                    )
                    _cobros_gen = len(_db_r.listar_cuotas(_rid_new))
                    st.success(
                        f"✅ Subscripción '{r_detalle}' registrada "
                        f"con {_cobros_gen} cobros generados hasta hoy."
                    )
                    st.rerun()

        ic_divider()

        # ---- Lista de recurrencias --------------------------------
        _recurrentes = _db_r.listar()

        if not _recurrentes:
            empty_state("🔁", "Sin gastos recurrentes",
                        "Agrega subscripciones o cuotas usando el formulario de arriba.")
        else:
            if "editando_rec_id" not in st.session_state:
                st.session_state["editando_rec_id"] = None
            if "viendo_cuotas_id" not in st.session_state:
                st.session_state["viendo_cuotas_id"] = None

            _total_proyectado = _db_r.total_proyectado()
            _total_pagado     = _db_r.total_pagado()
            rk1, rk2, rk3 = st.columns(3)
            with rk1:
                kpi_card("✅", "Total pagado", fmt_clp(_total_pagado),
                         color_acento=COLORES["ok"])
            with rk2:
                kpi_card("📅", "Proyectado (todas las cuotas)", fmt_clp(_total_proyectado),
                         color_acento=COLORES["advertencia"])
            with rk3:
                _pendiente_rec = _total_proyectado - _total_pagado
                kpi_card("⏳", "Pendiente por pagar", fmt_clp(_pendiente_rec),
                         color_acento=COLORES["primario"])
            ic_divider()

            for rec in _recurrentes:
                rid       = rec["id"]
                _activo   = bool(rec["activo"])
                _modalidad_r = rec.get("modalidad", "credito")
                _pct      = (rec["cuotas_pagadas"] / rec["cuotas_totales"] * 100
                             if rec["cuotas_totales"] > 0 else 0)
                _icono_e  = "🟢" if _activo else "⏸️"
                if _modalidad_r == "subscripcion":
                    _fecha_fin_r = rec.get("fecha_fin")
                    _fin_txt = f" → {_fecha_fin_r}" if _fecha_fin_r else " → indefinida"
                    _resumen = (
                        f"{_icono_e} 🔄 **{rec['detalle']}** — "
                        f"subscripción {rec['periodicidad']} · {rec['tipo']} · "
                        f"{fmt_clp(rec['monto_base'])}/cobro · "
                        f"cobros {rec['cuotas_pagadas']}/{rec['cuotas_totales']}{_fin_txt}"
                    )
                else:
                    _mt = rec.get("monto_total", 0) or 0
                    _total_txt = f" · total {fmt_clp(_mt)}" if _mt > 0 else ""
                    _tasa_r = float(rec.get("tasa_interes", 0) or 0)
                    _tasa_txt = f" · tasa {_tasa_r:.2f}%/mes" if _tasa_r > 0 else ""
                    _resumen = (
                        f"{_icono_e} 💳 **{rec['detalle']}** — "
                        f"crédito {rec['periodicidad']} · {rec['tipo']} · "
                        f"{fmt_clp(rec['monto_base'])}/cuota · "
                        f"cuota {rec['cuotas_pagadas']}/{rec['cuotas_totales']} "
                        f"({_pct:.0f}%){_total_txt}{_tasa_txt}"
                    )

                if st.session_state["editando_rec_id"] == rid:
                    # ---- Formulario de edición de cabecera --------------
                    _mod_actual = rec.get("modalidad", "credito")
                    with st.form(key=f"edit_rec_{rid}"):
                        re1, re2 = st.columns([3, 1.2])
                        with re1:
                            re_det = st.text_input("Detalle", value=rec["detalle"],
                                                   key=f"re_det_{rid}")
                        with re2:
                            re_tipo = st.selectbox(
                                "Tipo", GastosDB.TIPOS,
                                index=GastosDB.TIPOS.index(rec.get("tipo", "Fijo")),
                                key=f"re_tipo_{rid}",
                            )
                        re_c1, re_c2 = st.columns(2)
                        with re_c1:
                            re_fi = st.date_input(
                                "Primera cuota" if _mod_actual == "credito" else "Primer cobro",
                                value=pd.Timestamp(rec["fecha_inicio"]).date(),
                                key=f"re_fi_{rid}",
                            )
                        with re_c2:
                            re_per = st.selectbox(
                                "Periodicidad", RecurrentesDB.PERIODICIDADES,
                                index=RecurrentesDB.PERIODICIDADES.index(rec["periodicidad"]),
                                key=f"re_per_{rid}",
                            )
                        if _mod_actual == "credito":
                            re_m1, re_m2, re_m3 = st.columns(3)
                            with re_m1:
                                re_monto_total = st.number_input(
                                    "Monto total ($)", min_value=1, step=1000,
                                    value=int(rec.get("monto_total", 0) or rec["monto_base"] * rec["cuotas_totales"]),
                                    key=f"re_mt_{rid}",
                                )
                            with re_m2:
                                re_cuotas = st.number_input(
                                    "Cuotas totales", min_value=1, max_value=600,
                                    value=int(rec["cuotas_totales"]),
                                    key=f"re_cuotas_{rid}",
                                )
                            with re_m3:
                                _monto_c = re_monto_total / re_cuotas if re_cuotas > 0 else 0
                                st.metric("Monto/cuota", fmt_clp(int(_monto_c)))
                        else:
                            re_s1, re_s2 = st.columns(2)
                            with re_s1:
                                re_monto_cobro = st.number_input(
                                    "Monto cobro ($)", min_value=1, step=1000,
                                    value=int(rec["monto_base"]),
                                    key=f"re_mc_{rid}",
                                )
                            with re_s2:
                                _ff_actual = rec.get("fecha_fin")
                                re_tiene_fin = st.checkbox(
                                    "Tiene fecha de término",
                                    value=_ff_actual is not None,
                                    key=f"re_tfin_{rid}",
                                )
                            if re_tiene_fin:
                                _ff_val = pd.Timestamp(_ff_actual).date() if _ff_actual else pd.Timestamp.today().date()
                                re_fecha_fin = st.date_input(
                                    "Fecha de término", value=_ff_val,
                                    key=f"re_ff_{rid}",
                                )
                        rb1, rb2 = st.columns(2)
                        with rb1:
                            guardar_rec = st.form_submit_button("✅ Guardar",
                                                                width="stretch")
                        with rb2:
                            cancelar_rec = st.form_submit_button("✖ Cancelar",
                                                                 width="stretch")
                    if guardar_rec and re_det.strip():
                        if _mod_actual == "credito":
                            _monto_cuota = int(_math.ceil(re_monto_total / re_cuotas)) if re_cuotas > 0 else 0
                            _db_r.actualizar(
                                rid, re_det, re_tipo, re_per,
                                float(_monto_cuota), re_fi, int(re_cuotas),
                                modalidad="credito",
                                monto_total=float(re_monto_total),
                            )
                        else:
                            _ff_str = str(re_fecha_fin) if re_tiene_fin else None
                            _db_r.actualizar(
                                rid, re_det, re_tipo, re_per,
                                float(re_monto_cobro), re_fi, 0,
                                modalidad="subscripcion",
                                monto_total=0.0,
                                fecha_fin=_ff_str,
                            )
                        st.session_state["editando_rec_id"] = None
                        st.rerun()
                    if cancelar_rec:
                        st.session_state["editando_rec_id"] = None
                        st.rerun()
                else:
                    # ---- Fila de resumen --------------------------------
                    rcol_txt, rcol_edit, rcol_pausa, rcol_cuotas, rcol_del = st.columns(
                        [5, 0.6, 0.6, 0.7, 0.6]
                    )
                    with rcol_txt:
                        st.markdown(_resumen)
                    with rcol_edit:
                        if st.button("✏️", key=f"edit_rec_{rid}", help="Editar cabecera"):
                            st.session_state["editando_rec_id"] = rid
                            st.session_state["viendo_cuotas_id"] = None
                            st.rerun()
                    with rcol_pausa:
                        _lbl_pausa = "▶️" if not _activo else "⏸️"
                        _hlp_pausa = "Activar" if not _activo else "Pausar"
                        if st.button(_lbl_pausa, key=f"pausa_rec_{rid}", help=_hlp_pausa):
                            _db_r.set_activo(rid, not _activo)
                            st.rerun()
                    with rcol_cuotas:
                        _ver_lbl = "🙈 Cuotas" if st.session_state["viendo_cuotas_id"] == rid else "👁 Cuotas"
                        if st.button(_ver_lbl, key=f"ver_cuotas_{rid}", width="stretch"):
                            st.session_state["viendo_cuotas_id"] = (
                                None if st.session_state["viendo_cuotas_id"] == rid else rid
                            )
                            st.rerun()
                    with rcol_del:
                        if st.button("🗑", key=f"del_rec_{rid}", help="Eliminar recurrencia y cuotas"):
                            _db_r.eliminar(rid)
                            st.session_state["editando_rec_id"] = None
                            st.session_state["viendo_cuotas_id"] = None
                            st.rerun()

                    # ---- Panel de cuotas (expandible) -------------------
                    if st.session_state.get("viendo_cuotas_id") == rid:
                        _cuotas = _db_r.listar_cuotas(rid)
                        if "editando_cuota_id" not in st.session_state:
                            st.session_state["editando_cuota_id"] = None

                        # Tabla de amortización (solo créditos con tasa > 0)
                        _tasa_viendo = float(rec.get("tasa_interes", 0) or 0)
                        _mt_viendo   = float(rec.get("monto_total",  0) or 0)
                        if _tasa_viendo > 0 and _mt_viendo > 0:
                            with st.expander("📊 Tabla de amortización", expanded=False):
                                from modules.finanzas import calcular_amortizacion as _ca_ui
                                _tabla_ui = _ca_ui(_mt_viendo, _tasa_viendo, rec["cuotas_totales"])
                                _df_amort = pd.DataFrame(_tabla_ui)
                                _total_int_ui = _df_amort["interes"].sum()
                                _total_pag_ui = _df_amort["cuota"].sum()
                                _ac1, _ac2, _ac3 = st.columns(3)
                                with _ac1:
                                    kpi_card("💰", "Capital", fmt_clp(_mt_viendo),
                                             color_acento=COLORES["secundario"])
                                with _ac2:
                                    kpi_card("📈", "Total intereses", fmt_clp(_total_int_ui),
                                             color_acento=COLORES["advertencia"])
                                with _ac3:
                                    kpi_card("💸", "Total a pagar", fmt_clp(_total_pag_ui),
                                             color_acento=COLORES["primario"])
                                st.dataframe(
                                    _df_amort.style.format({
                                        "cuota":    lambda v: fmt_clp(v),
                                        "capital":  lambda v: fmt_clp(v),
                                        "interes":  lambda v: fmt_clp(v),
                                        "saldo":    lambda v: fmt_clp(v),
                                    }),
                                    column_config={
                                        "numero":  st.column_config.NumberColumn("N°"),
                                        "cuota":   st.column_config.TextColumn("Cuota"),
                                        "capital": st.column_config.TextColumn("Capital"),
                                        "interes": st.column_config.TextColumn("Interés"),
                                        "saldo":   st.column_config.TextColumn("Saldo"),
                                    },
                                    hide_index=True,
                                    width="stretch",
                                )

                        with st.container():
                            st.markdown(
                                f"<div style='margin-left:2rem'>",
                                unsafe_allow_html=True,
                            )
                            for cuota in _cuotas:
                                cid = cuota["id"]
                                _estado_c = cuota["estado"]
                                _icon_c   = "✅" if _estado_c == "pagado" else "⏳"

                                if st.session_state.get("editando_cuota_id") == cid:
                                    with st.form(key=f"edit_cuota_{cid}"):
                                        cc1, cc2, cc3, cc4, cc5 = st.columns(
                                            [0.4, 1.5, 1.5, 1.5, 1]
                                        )
                                        with cc1:
                                            st.markdown(f"**#{cuota['numero_cuota']}**")
                                        with cc2:
                                            ec_fecha = st.date_input(
                                                "Fecha",
                                                value=pd.Timestamp(cuota["fecha"]).date(),
                                                key=f"ec_f_{cid}",
                                            )
                                        with cc3:
                                            ec_monto = st.number_input(
                                                "Monto ($)", min_value=1, step=1000,
                                                value=int(cuota["monto"]),
                                                key=f"ec_m_{cid}",
                                            )
                                        with cc4:
                                            ec_estado = st.selectbox(
                                                "Estado", ["pendiente", "pagado"],
                                                index=0 if _estado_c == "pendiente" else 1,
                                                key=f"ec_e_{cid}",
                                            )
                                        with cc5:
                                            _ok_c  = st.form_submit_button("✅",
                                                        width="stretch")
                                            _can_c = st.form_submit_button("✖",
                                                        width="stretch")
                                    if _ok_c:
                                        _db_r.actualizar_cuota(
                                            cid, ec_fecha, float(ec_monto), ec_estado
                                        )
                                        st.session_state["editando_cuota_id"] = None
                                        st.rerun()
                                    if _can_c:
                                        st.session_state["editando_cuota_id"] = None
                                        st.rerun()
                                else:
                                    cc1, cc2, cc3, cc4, cc5 = st.columns(
                                        [0.5, 1.5, 2, 1.5, 0.6]
                                    )
                                    with cc1:
                                        st.caption(f"#{cuota['numero_cuota']}")
                                    with cc2:
                                        st.caption(str(cuota["fecha"]))
                                    with cc3:
                                        st.markdown(f"`{fmt_clp(cuota['monto'])}`")
                                    with cc4:
                                        st.markdown(f"{_icon_c} {_estado_c}")
                                    with cc5:
                                        if st.button("✏️", key=f"edit_cuota_{cid}",
                                                     help="Editar cuota"):
                                            st.session_state["editando_cuota_id"] = cid
                                            st.rerun()
                            st.markdown("</div>", unsafe_allow_html=True)

                st.divider()

        ic_divider()

        section_header("Remuneraciones", icono="👥")
        st.caption(
            "Registra sueldos, bonos, honorarios y comisiones del equipo. "
            "Estos gastos se integran al Resumen financiero."
        )
        ic_divider()

        # ---- Formulario nueva remuneración -------------------------
        st.markdown("#### Registrar remuneración")
        with st.form("form_nueva_rem", clear_on_submit=True):
            rem_c1, rem_c2, rem_c3, rem_c4, rem_c5, rem_c6, rem_cbtn = st.columns([1.2, 2, 1.5, 1.5, 0.9, 1.4, 1])
            with rem_c1:
                rem_fecha = st.date_input("Fecha", value=pd.Timestamp.today().date(),
                                          key="rem_fecha")
            with rem_c2:
                rem_nombre = st.text_input("Nombre", placeholder="Ej: María García",
                                           key="rem_nombre")
            with rem_c3:
                rem_rol = st.text_input("Rol", placeholder="Ej: Vendedor, Dev",
                                        key="rem_rol")
            with rem_c4:
                rem_tipo = st.selectbox("Tipo", RemuneracionesDB.TIPOS, key="rem_tipo")
            with rem_c5:
                rem_pct = st.number_input("% ventas", min_value=0.0, max_value=100.0,
                                          step=0.5, value=0.0, key="rem_pct",
                                          help="Solo para tipo Comisión. Si monto=0 se calcula automáticamente.")
            with rem_c6:
                rem_monto = st.number_input("Monto ($)", min_value=0, step=10000,
                                             value=0, key="rem_monto")
            with rem_cbtn:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                rem_submit = st.form_submit_button("➕ Agregar", type="primary",
                                                   width="stretch")

        if rem_submit:
            if not rem_nombre.strip():
                st.warning("Ingresa el nombre de la persona.")
            else:
                monto_final = float(rem_monto)
                pct_final   = float(rem_pct)
                # Auto-calcular monto desde ventas si tipo=Comisión y monto no ingresado
                if rem_tipo == "Comisión" and pct_final > 0 and monto_final <= 0:
                    _ventas_base = 0.0
                    if df_ventas is not None:
                        _gf_i = pd.Timestamp(st.session_state.get("gf_inicio", "") or pd.Timestamp.today().replace(day=1))
                        _gf_f = pd.Timestamp(st.session_state.get("gf_fin",    "") or pd.Timestamp.today())
                        _dv_c = kv.filtrar_por_fechas(df_ventas, _gf_i, _gf_f)
                        if not _dv_c.empty:
                            _ventas_base = float(kv.calcular_kpis_globales(_dv_c).get("total_ingresos", 0))
                    monto_final = calcular_comision_ventas(_ventas_base, pct_final)
                if monto_final <= 0:
                    st.warning("El monto debe ser mayor a 0. Ingresá el monto o activá el % de ventas con ventas cargadas.")
                else:
                    _db_rem.agregar(rem_fecha, rem_nombre, rem_rol, rem_tipo,
                                    monto_final, pct_comision=pct_final)
                    st.rerun()

        ic_divider()

        # ---- KPIs remuneraciones -----------------------------------
        _rem_ini = str(st.session_state.get("gf_inicio", "")) or None
        _rem_fin = str(st.session_state.get("gf_fin",    "")) or None
        _rem_total     = _db_rem.total(_rem_ini, _rem_fin)
        _rem_sueldo    = _db_rem.total_por_tipo("Sueldo",    _rem_ini, _rem_fin)
        _rem_bono      = _db_rem.total_por_tipo("Bono",      _rem_ini, _rem_fin)
        _rem_honorario = _db_rem.total_por_tipo("Honorario", _rem_ini, _rem_fin)
        _rem_comision  = _db_rem.total_por_tipo("Comisión",  _rem_ini, _rem_fin)

        rk1, rk2, rk3, rk4, rk5 = st.columns(5)
        with rk1:
            kpi_card("💼", "Sueldos", fmt_clp(_rem_sueldo), color_acento=COLORES["secundario"])
        with rk2:
            kpi_card("🎁", "Bonos", fmt_clp(_rem_bono), color_acento=COLORES["acento"])
        with rk3:
            kpi_card("🧾", "Honorarios", fmt_clp(_rem_honorario), color_acento=COLORES["secundario"])
        with rk4:
            kpi_card("📊", "Comisiones", fmt_clp(_rem_comision), color_acento=COLORES["acento"])
        with rk5:
            kpi_card("👥", "Total nómina", fmt_clp(_rem_total), color_acento=COLORES["primario"])

        ic_divider()

        # ---- Lista de remuneraciones --------------------------------
        if "editando_rem_id" not in st.session_state:
            st.session_state["editando_rem_id"] = None

        section_header("Detalle de remuneraciones", icono="📋")
        st.caption(f"📅 Período: **{_rem_ini or '—'}** al **{_rem_fin or '—'}**")
        remuneraciones_lista = _db_rem.listar(_rem_ini, _rem_fin)

        if not remuneraciones_lista:
            empty_state("👥", "Sin remuneraciones registradas",
                        "Agrega sueldos y honorarios con el formulario de arriba.")
        else:
            for rem in remuneraciones_lista:
                rid = rem["id"]
                if st.session_state["editando_rem_id"] == rid:
                    with st.form(key=f"edit_rem_{rid}"):
                        er1, er2, er3, er4, er5, er6, er7, er8 = st.columns([1.2, 2, 1.5, 1.5, 0.9, 1.4, 0.7, 0.7])
                        with er1:
                            er_fecha = st.date_input("Fecha",
                                                     value=pd.Timestamp(rem["fecha"]).date(),
                                                     key=f"erf_{rid}")
                        with er2:
                            er_nombre = st.text_input("Nombre", value=rem["nombre"],
                                                      key=f"ern_{rid}")
                        with er3:
                            er_rol = st.text_input("Rol", value=rem["rol"],
                                                   key=f"err_{rid}")
                        with er4:
                            er_tipo = st.selectbox("Tipo", RemuneracionesDB.TIPOS,
                                                   index=RemuneracionesDB.TIPOS.index(
                                                       rem["tipo"]) if rem["tipo"] in RemuneracionesDB.TIPOS else 0,
                                                   key=f"ert_{rid}")
                        with er5:
                            er_pct = st.number_input("% ventas", min_value=0.0, max_value=100.0,
                                                     step=0.5, value=float(rem.get("pct_comision", 0)),
                                                     key=f"erp_{rid}")
                        with er6:
                            er_monto = st.number_input("Monto ($)", min_value=1, step=10000,
                                                       value=int(rem["monto"]),
                                                       key=f"erm_{rid}")
                        with er7:
                            guardar_rem = st.form_submit_button("✅", help="Guardar",
                                                                 width="stretch")
                        with er8:
                            cancelar_rem = st.form_submit_button("✖", help="Cancelar",
                                                                  width="stretch")
                    if guardar_rem:
                        if er_nombre.strip() and er_monto > 0:
                            _db_rem.actualizar(rid, er_fecha, er_nombre, er_rol, er_tipo,
                                               float(er_monto), pct_comision=float(er_pct))
                            st.session_state["editando_rem_id"] = None
                            st.rerun()
                    if cancelar_rem:
                        st.session_state["editando_rem_id"] = None
                        st.rerun()
                else:
                    rl_f, rl_n, rl_r, rl_t, rl_m, rl_e, rl_x = st.columns(
                        [1.2, 2, 1.5, 1.5, 1.5, 0.6, 0.6]
                    )
                    with rl_f:
                        st.caption(str(rem["fecha"]))
                    with rl_n:
                        st.markdown(f"**{rem['nombre']}**")
                    with rl_r:
                        st.caption(rem["rol"] or "—")
                    with rl_t:
                        st.caption(rem["tipo"])
                    with rl_m:
                        _pct_label = f" ({rem['pct_comision']:.1f}%)" if rem.get("pct_comision", 0) > 0 else ""
                        st.markdown(f"`{fmt_clp(rem['monto'])}`{_pct_label}")
                    with rl_e:
                        if st.button("✏️", key=f"edit_rem_{rid}", help="Editar"):
                            st.session_state["editando_rem_id"] = rid
                            st.rerun()
                    with rl_x:
                        if st.button("🗑", key=f"del_rem_{rid}", help="Eliminar"):
                            _db_rem.eliminar(rid)
                            st.session_state["editando_rem_id"] = None
                            st.rerun()

            ic_divider()
            boton_descarga_csv(
                pd.DataFrame(remuneraciones_lista),
                "remuneraciones.csv",
                "⬇️ Descargar remuneraciones",
            )

        ic_divider()

        section_header("Insumos de embalaje", icono="📦")
        st.caption(
            "Registra bolsas, cajas, sobres y otros materiales de embalaje. "
            "Lleva el control de stock con registros de compra y uso."
        )
        ic_divider()
        render_insumos()

    with sub_caja:
        render_caja_chica(CajaChicaDB())


# ============================================================
# CONFIGURACIÓN — OPCIONES
# ============================================================
with _subtab_opciones:
    section_header("Configuración del sistema", icono="⚙️")

    # ──────────────────────────────────────────────────────────────────────
    # Comisión MercadoPago
    # ──────────────────────────────────────────────────────────────────────
    st.markdown("### 💳 Comisión MercadoPago")
    st.caption(
        "Solo las ventas pagadas con MercadoPago pagan comisión. "
        "Las ventas por transferencia ya tienen el 4% de descuento reflejado en los precios."
    )
    _mp_actual = config_get("comision_mp_pct", default=3.49)
    _col_mp1, _col_mp2 = st.columns([3, 1])
    with _col_mp1:
        _mp_nuevo = st.number_input(
            "Comisión MP (%)",
            min_value=0.0,
            max_value=20.0,
            value=float(_mp_actual),
            step=0.01,
            format="%.2f",
            key="cfg_mp_pct",
            help="Valor configurado actualmente en el sistema.",
        )
    with _col_mp2:
        st.markdown("<div style='margin-top:28px'></div>", unsafe_allow_html=True)
        if st.button("💾 Guardar", key="cfg_mp_guardar", use_container_width=True):
            config_set("comision_mp_pct", _mp_nuevo)
            st.success(f"Comisión MP actualizada: {_mp_nuevo:.2f}%")

    ic_divider()

    st.markdown("### 📁 Rutas de datos")
    st.code(f"Directorio de datos: {DATA_DIR}", language="text")

    ventas_disponibles = list(DATA_DIR.glob(PATRON_VENTAS))
    inv_disponibles    = list(DATA_DIR.glob(PATRON_INVENTARIO))

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**Archivos de ventas encontrados:**")
        for f in sorted(ventas_disponibles, key=lambda p: p.stat().st_mtime, reverse=True):
            st.caption(f"  📄 {f.name}")
    with col_b:
        st.markdown("**Archivos de inventario encontrados:**")
        for f in sorted(inv_disponibles, key=lambda p: p.stat().st_mtime, reverse=True):
            st.caption(f"  📄 {f.name}")

    ic_divider()

    st.markdown("### 🧹 Caché")
    st.caption("Limpia el caché si los datos no se actualizan tras subir un nuevo archivo.")
    if st.button("🗑️ Limpiar caché de datos"):
        st.cache_data.clear()
        if "df_inv_editado" in st.session_state:
            del st.session_state["df_inv_editado"]
        st.success("Caché borrado. Recarga la página para ver los nuevos datos.")

    ic_divider()

    st.markdown("### 📖 Acerca del sistema")
    st.markdown(
        """
        **Intercards Analytics v1.0**

        Sistema de gestión y análisis de ventas e inventario desarrollado con:
        - Python 3.14 + Streamlit
        - Pandas para procesamiento de datos
        - Altair para visualizaciones

        **Módulos disponibles:**
        - `modules/data_loader.py` — Carga y normalización de CSVs
        - `modules/kpis_ventas.py` — KPIs y análisis de ventas
        - `modules/kpis_inventario.py` — KPIs de inventario
        - `modules/editor_inventario.py` — Edición masiva + exportación
        - `modules/utils.py` — Helpers, gráficos y estilos
        """
    )


# ============================================================
# DOCUMENTACIÓN
# ============================================================
with _subtab_docs:
    render_docs()
