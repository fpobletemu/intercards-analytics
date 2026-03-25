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
from modules.database import GastosDB, InversionesDB, ActivosDB, RecurrentesDB, InventarioEditsDB, IngresosDB, IngresosRecurrentesDB, config_get, config_set, SnapshotDB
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
    posibles: prop1_nombre/idioma, prop2_nombre/prop2_valor, prop3_nombre/prop3_valor.
    Resultado ejemplo: "Idioma: EN / Tamaño: Grande"
    """
    parts = []
    for nombre_col, valor_col in [
        ("prop1_nombre", "idioma"),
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
    _subtab_inv_vista, _subtab_editor, _subtab_conteo = st.tabs([
        "📦 Inventario",
        "✏️ Editor",
        "📋 Conteo de stock",
    ])

# Sub-pestañas de Configuración (Archivos + Opciones + Docs)
with tab_config:
    _subtab_archivos, _subtab_opciones, _subtab_docs = st.tabs([
        "📁 Archivos",
        "⚙️ Opciones",
        "📚 Documentación",
    ])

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
            st.session_state["df_inv_editado"] = InventarioEditsDB().aplicar(df_inventario, _snap_activo_id or 0)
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
            "nombre", "idioma", "categorias", "precio", "precio_promo", "costo",
            "stock_mirador", "stock_centro", "peso_kg", "alto_cm", "ancho_cm",
            "profundidad_cm", "sku",
        }
        _cols_no_edit = [
            c for c in df_tabla_base.columns
            if c not in _COLS_EDIT and not c.startswith("_cat")
        ]

        # Column config
        _inv_col_cfg: dict = {
            "idioma":           st.column_config.TextColumn("Prop. 1"),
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
                sorted(df_tabla_base["idioma"].fillna("").replace("", pd.NA).dropna().unique().tolist())
                if "idioma" in df_tabla_base.columns else []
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
            for _bc in ["nombre", "sku", "idioma", "prop2_valor", "prop3_valor"]:
                if _bc in _df_fil.columns:
                    _mask_b |= _df_fil[_bc].fillna("").str.contains(_inv_buscar, case=False, na=False)
            _df_fil = _df_fil[_mask_b]
        for _ci, _lvl in enumerate(_niveles_activos):
            if _cat_sels[_ci]:
                _df_fil = _df_fil[_df_fil[f"_cat{_lvl}"].isin(_cat_sels[_ci])]
        if _inv_p1_sel and "idioma" in _df_fil.columns:
            _df_fil = _df_fil[_df_fil["idioma"].isin(_inv_p1_sel)]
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
            column_config={"idioma": st.column_config.TextColumn("Prop. 1")},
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
                st.dataframe(df_sin, column_config={"idioma": st.column_config.TextColumn("Prop. 1")}, width="stretch", hide_index=True)
        with col_bajo:
            section_header(f"Stock crítico (≤ {umbral})", icono="⚠️")
            if df_bajo.empty:
                empty_state("✅", "Sin alertas críticas", f"No hay productos con stock ≤ {umbral}.")
            else:
                st.dataframe(df_bajo, column_config={"idioma": st.column_config.TextColumn("Prop. 1")}, width="stretch", hide_index=True)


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
            st.session_state["df_inv_editado"] = _db_inv_edits.aplicar(df_inventario, _snap_id_editor)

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
# FINANZAS — GASTOS E INVERSIONES
# ============================================================
with tab_gastos:
    section_header("Finanzas operacionales", icono="💸")

    _db_g  = GastosDB()
    _db_i  = InversionesDB()
    _db_a  = ActivosDB()
    _db_r  = RecurrentesDB()
    _db_ing = IngresosDB()
    _db_ir  = IngresosRecurrentesDB()

    sub_gastos, sub_recurrentes, sub_ingresos, sub_ingresos_rec, sub_inv, sub_activos, sub_insumos = st.tabs(
        ["💸 Gastos", "🔁 Recurrentes", "💰 Ingresos", "🔁 Ingresos recurrentes",
         "🔄 Inversiones pendientes", "🏢 Activos", "📦 Insumos"]
    )

    # ================================================================
    # SUB-TAB 1: GASTOS
    # ================================================================
    with sub_gastos:

        # ---- Caja --------------------------------------------------
        section_header("Caja", icono="💵")
        caja_actual = config_get("caja")
        col_caja, col_caja_btn = st.columns([2, 1])
        with col_caja:
            nuevo_caja = st.number_input(
                "Dinero en caja ($)",
                min_value=0,
                step=1000,
                value=int(caja_actual),
                help="Ingresa el total de dinero en efectivo disponible actualmente.",
            )
        with col_caja_btn:
            st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
            if st.button("💾 Guardar caja", type="primary", width="stretch",
                         key="btn_guardar_caja"):
                config_set("caja", float(nuevo_caja))
                st.success("Caja actualizada.")
                st.rerun()

        ic_divider()

        # ---- Formulario nuevo gasto --------------------------------
        st.markdown("#### Registrar nuevo gasto")
        with st.form("form_nuevo_gasto", clear_on_submit=True):
            col_f, col_t, col_d, col_m, col_btn = st.columns([1.2, 1.2, 3, 1.5, 1])
            with col_f:
                nueva_fecha_g = st.date_input("Fecha", value=pd.Timestamp.today().date(),
                                              key="fg_fecha")
            with col_t:
                nuevo_tipo_g = st.selectbox("Tipo", GastosDB.TIPOS, key="fg_tipo")
            with col_d:
                nuevo_detalle_g = st.text_input(
                    "Detalle",
                    placeholder="Ej: Arriendo bodega, publicidad Meta, insumos...",
                    key="fg_detalle",
                )
            with col_m:
                nuevo_monto_g = st.number_input("Monto ($)", min_value=0, step=1000,
                                                value=0, key="fg_monto")
            with col_btn:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                agregar_g = st.form_submit_button("➕ Agregar", type="primary",
                                                  width="stretch")

        if agregar_g:
            if not nuevo_detalle_g.strip():
                st.warning("Ingresa un detalle para el gasto.")
            elif nuevo_monto_g <= 0:
                st.warning("El monto debe ser mayor a 0.")
            else:
                _db_g.agregar(nueva_fecha_g, nuevo_detalle_g, float(nuevo_monto_g),
                              nuevo_tipo_g)
                st.rerun()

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

        if df_inventario is not None:
            df_pat = st.session_state.get("df_inv_editado", df_inventario)
            valor_costo_inv = ki.calcular_kpis_globales_inv(df_pat)["valor_a_costo"]
        else:
            valor_costo_inv = 0.0

        total_activos_g  = _db_a.total()
        patrimonio_g     = valor_costo_inv + caja_guardada + total_activos_g - total_gastos

        section_header("Resumen de gastos", icono="🏦")
        ck1, ck2, ck3, ck4, ck5, ck6 = st.columns(6)
        with ck1:
            kpi_card("💵", "Caja", fmt_clp(caja_guardada), color_acento=COLORES["ok"])
        with ck2:
            kpi_card("🔒", "Gastos fijos", fmt_clp(total_fijos),
                     color_acento=COLORES["advertencia"])
        with ck3:
            kpi_card("🔀", "Gastos variables", fmt_clp(total_variables),
                     color_acento=COLORES["advertencia"])
        with ck4:
            kpi_card("🔁", "Recurrentes pagados", fmt_clp(total_recurrentes_p),
                     color_acento=COLORES["secundario"])
        with ck5:
            kpi_card("💸", "Total gastos", fmt_clp(total_gastos),
                     color_acento=COLORES["primario"])
        with ck6:
            kpi_card(
                "🏦", "Patrimonio neto", fmt_clp(patrimonio_g),
                color_acento=COLORES["ok"] if patrimonio_g >= 0 else COLORES["primario"],
            )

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

    # ================================================================
    # SUB-TAB 2: GASTOS RECURRENTES
    # ================================================================
    with sub_recurrentes:
        section_header("Gastos recurrentes", icono="🔁")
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
                st.caption("Opción A: define cuotas → se calcula el monto por cuota. "
                           "Opción B: define monto cuota → se calculan las cuotas necesarias.")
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
                elif r_cuotas <= 0 and r_monto_cuota <= 0:
                    st.warning("Define la cantidad de cuotas o el monto por cuota.")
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
                    _resumen = (
                        f"{_icono_e} 💳 **{rec['detalle']}** — "
                        f"crédito {rec['periodicidad']} · {rec['tipo']} · "
                        f"{fmt_clp(rec['monto_base'])}/cuota · "
                        f"cuota {rec['cuotas_pagadas']}/{rec['cuotas_totales']} "
                        f"({_pct:.0f}%){_total_txt}"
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

    # ================================================================
    # SUB-TAB 3: INGRESOS PUNTUALES
    # ================================================================
    with sub_ingresos:
        section_header("Ingresos puntuales", icono="💰")
        st.caption(
            "Registra ingresos que no provienen de ventas directas: "
            "transferencias, aportes de capital, devoluciones, premios, etc."
        )
        ic_divider()

        # ---- Formulario nuevo ingreso --------------------------------
        st.markdown("#### Registrar nuevo ingreso")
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
                _db_ing.agregar(nueva_fecha_ing, nuevo_detalle_ing, float(nuevo_monto_ing),
                                nuevo_tipo_ing)
                st.rerun()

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

    # ================================================================
    # SUB-TAB 4: INGRESOS RECURRENTES
    # ================================================================
    with sub_ingresos_rec:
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
    # SUB-TAB 5: INVERSIONES PENDIENTES
    # ================================================================
    with sub_inv:

        section_header(
            "Inversiones pendientes",
            icono="🔄",
        )
        st.caption(
            "Registra compras que ya pagaste pero que aún no han llegado. "
            "El dinero está comprometido hasta que marques la inversión como recibida."
        )
        ic_divider()

        # ---- Formulario nueva inversión ----------------------------
        st.markdown("#### Registrar nueva inversión")
        with st.form("form_nueva_inversion", clear_on_submit=True):
            ci_f, ci_d, ci_m, ci_btn = st.columns([1.2, 3.5, 1.5, 1])
            with ci_f:
                nueva_fecha_i = st.date_input("Fecha", value=pd.Timestamp.today().date(),
                                              key="fi_fecha")
            with ci_d:
                nueva_desc_i = st.text_input(
                    "Descripción",
                    placeholder="Ej: Pedido cartas MTG, compra display TCG...",
                    key="fi_desc",
                )
            with ci_m:
                nuevo_monto_i = st.number_input("Monto ($)", min_value=0, step=1000,
                                                value=0, key="fi_monto")
            with ci_btn:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                agregar_i = st.form_submit_button("➕ Agregar", type="primary",
                                                  width="stretch")

        if agregar_i:
            if not nueva_desc_i.strip():
                st.warning("Ingresa una descripción para la inversión.")
            elif nuevo_monto_i <= 0:
                st.warning("El monto debe ser mayor a 0.")
            else:
                _db_i.agregar(nueva_fecha_i, nueva_desc_i, float(nuevo_monto_i))
                st.rerun()

        ic_divider()

        if "editando_inv_id" not in st.session_state:
            st.session_state["editando_inv_id"] = None

        inversiones = _db_i.listar()
        total_pend  = _db_i.total_pendiente()

        # KPIs inversiones
        ki1, ki2, ki3 = st.columns(3)
        with ki1:
            pend_count = sum(1 for v in inversiones if v["estado"] == "Pendiente")
            kpi_card("⏳", "Inversiones pendientes", str(pend_count),
                     color_acento=COLORES["advertencia"])
        with ki2:
            kpi_card("💰", "Total comprometido", fmt_clp(total_pend),
                     color_acento=COLORES["primario"])
        with ki3:
            rcv_total = sum(v["monto"] for v in inversiones if v["estado"] == "Recibido")
            kpi_card("✅", "Total recibido", fmt_clp(rcv_total), color_acento=COLORES["ok"])

        ic_divider()
        section_header("Detalle de inversiones", icono="📋")

        if not inversiones:
            empty_state("🔄", "Sin inversiones registradas",
                        "Agrega tus compras comprometidas usando el formulario de arriba.")
        else:
            for inv in inversiones:
                iid    = inv["id"]
                estado = inv["estado"]
                color_estado = COLORES["advertencia"] if estado == "Pendiente" else COLORES["ok"]
                badge = (
                    f"<span style='background:{color_estado}20; color:{color_estado};"
                    f"border:1px solid {color_estado}50; border-radius:12px;"
                    f"padding:0.15rem 0.6rem; font-size:0.75rem; font-weight:600;'>"
                    f"{estado}</span>"
                )

                if st.session_state["editando_inv_id"] == iid:
                    with st.form(key=f"edit_inv_{iid}"):
                        ei1, ei2, ei3, ei4, ei5, ei6 = st.columns([1.2, 3.5, 1.5, 1.2, 0.7, 0.7])
                        with ei1:
                            ei_fecha = st.date_input(
                                "Fecha",
                                value=pd.Timestamp(inv["fecha"]).date(),
                                key=f"eif_{iid}",
                            )
                        with ei2:
                            ei_desc = st.text_input("Descripción", value=inv["descripcion"],
                                                    key=f"eid_{iid}")
                        with ei3:
                            ei_monto = st.number_input(
                                "Monto ($)", min_value=1, step=1000,
                                value=int(inv["monto"]), key=f"eim_{iid}",
                            )
                        with ei4:
                            ei_estado = st.selectbox(
                                "Estado", InversionesDB.ESTADOS,
                                index=InversionesDB.ESTADOS.index(estado),
                                key=f"eie_{iid}",
                            )
                        with ei5:
                            guardar_i = st.form_submit_button("✅", help="Guardar",
                                                               width="stretch")
                        with ei6:
                            cancelar_i = st.form_submit_button("✖", help="Cancelar",
                                                                width="stretch")
                    if guardar_i:
                        if ei_desc.strip() and ei_monto > 0:
                            _db_i.actualizar(iid, ei_fecha, ei_desc,
                                             float(ei_monto), ei_estado)
                            st.session_state["editando_inv_id"] = None
                            st.rerun()
                    if cancelar_i:
                        st.session_state["editando_inv_id"] = None
                        st.rerun()
                else:
                    ci_fecha, ci_desc, ci_monto, ci_badge, ci_rcv, ci_edit, ci_del = st.columns(
                        [1.3, 3.5, 1.4, 1.2, 1.2, 0.55, 0.55]
                    )
                    with ci_fecha:
                        st.caption(str(inv["fecha"]))
                    with ci_desc:
                        st.markdown(f"**{inv['descripcion']}**")
                    with ci_monto:
                        st.markdown(f"`{fmt_clp(inv['monto'])}`")
                    with ci_badge:
                        st.markdown(badge, unsafe_allow_html=True)
                    with ci_rcv:
                        if estado == "Pendiente":
                            if st.button("✅ Recibido", key=f"rcv_inv_{iid}",
                                         width="stretch",
                                         help="Marcar como recibido"):
                                _db_i.marcar_recibido(iid)
                                st.rerun()
                    with ci_edit:
                        if st.button("✏️", key=f"edit_inv_{iid}", help="Editar"):
                            st.session_state["editando_inv_id"] = iid
                            st.rerun()
                    with ci_del:
                        if st.button("🗑", key=f"del_inv_{iid}", help="Eliminar"):
                            _db_i.eliminar(iid)
                            st.session_state["editando_inv_id"] = None
                            st.rerun()

        if inversiones:
            ic_divider()
            boton_descarga_csv(
                pd.DataFrame(inversiones), "inversiones.csv", "⬇️ Descargar inversiones"
            )

    # ================================================================
    # SUB-TAB 6: ACTIVOS
    # ================================================================
    with sub_activos:

        section_header("Activos de la empresa", icono="🏢")
        st.caption(
            "Registra los bienes que son propiedad de la empresa: equipos, mobiliario, "
            "tecnología, etc. El valor total suma al patrimonio."
        )
        ic_divider()

        # ---- Formulario nuevo activo --------------------------------
        st.markdown("#### Registrar nuevo activo")
        with st.form("form_nuevo_activo", clear_on_submit=True):
            ca1, ca2, ca3, ca4 = st.columns([1.2, 2.5, 1.5, 1.5])
            with ca1:
                nueva_fecha_a = st.date_input("Fecha de compra",
                                              value=pd.Timestamp.today().date(),
                                              key="fa_fecha")
            with ca2:
                nuevo_nombre_a = st.text_input(
                    "Nombre",
                    placeholder="Ej: Impresora térmica, POS, silla oficina...",
                    key="fa_nombre",
                )
            with ca3:
                nueva_cat_a = st.selectbox("Categoría", ActivosDB.CATEGORIAS, key="fa_cat")
            with ca4:
                nuevo_costo_a = st.number_input("Costo ($)", min_value=0, step=1000,
                                                value=0, key="fa_costo")
            ca_desc = st.text_input("Descripción (opcional)",
                                    placeholder="Notas adicionales...", key="fa_desc")
            ca_btn = st.form_submit_button("➕ Agregar activo", type="primary")

        if ca_btn:
            if not nuevo_nombre_a.strip():
                st.warning("Ingresa el nombre del activo.")
            elif nuevo_costo_a <= 0:
                st.warning("El costo debe ser mayor a 0.")
            else:
                _db_a.agregar(nueva_fecha_a, nuevo_nombre_a, nueva_cat_a,
                              float(nuevo_costo_a), ca_desc)
                st.rerun()

        ic_divider()

        if "editando_activo_id" not in st.session_state:
            st.session_state["editando_activo_id"] = None

        activos = _db_a.listar()
        total_activos = _db_a.total()

        # KPIs activos
        ak1, ak2, ak3 = st.columns(3)
        with ak1:
            kpi_card("🏢", "Activos registrados", str(len(activos)),
                     color_acento=COLORES["secundario"])
        with ak2:
            kpi_card("💰", "Valor total activos", fmt_clp(total_activos),
                     color_acento=COLORES["ok"])
        with ak3:
            cats_unicas = len({a["categoria"] for a in activos}) if activos else 0
            kpi_card("🗂️", "Categorías", str(cats_unicas),
                     color_acento=COLORES["secundario"])

        ic_divider()

        # Agrupar por categoría
        if activos:
            from collections import defaultdict
            por_cat: dict[str, list[dict]] = defaultdict(list)
            for a in activos:
                por_cat[a["categoria"]].append(a)

            for cat, items in sorted(por_cat.items()):
                total_cat = sum(i["costo"] for i in items)
                section_header(f"{cat} — {fmt_clp(total_cat)}", icono="📦")

                for a in items:
                    aid = a["id"]
                    if st.session_state["editando_activo_id"] == aid:
                        with st.form(key=f"edit_activo_{aid}"):
                            ea1, ea2, ea3, ea4 = st.columns([1.2, 2.5, 1.5, 1.5])
                            with ea1:
                                ea_fecha = st.date_input(
                                    "Fecha de compra",
                                    value=pd.Timestamp(a["fecha_compra"]).date(),
                                    key=f"eaf_{aid}",
                                )
                            with ea2:
                                ea_nombre = st.text_input("Nombre", value=a["nombre"],
                                                          key=f"ean_{aid}")
                            with ea3:
                                ea_cat = st.selectbox(
                                    "Categoría", ActivosDB.CATEGORIAS,
                                    index=ActivosDB.CATEGORIAS.index(a["categoria"])
                                    if a["categoria"] in ActivosDB.CATEGORIAS else 0,
                                    key=f"eac_{aid}",
                                )
                            with ea4:
                                ea_costo = st.number_input(
                                    "Costo ($)", min_value=1, step=1000,
                                    value=int(a["costo"]), key=f"eaco_{aid}",
                                )
                            ea_desc = st.text_input("Descripción", value=a["descripcion"],
                                                    key=f"ead_{aid}")
                            eab1, eab2 = st.columns(2)
                            with eab1:
                                guardar_a = st.form_submit_button("✅ Guardar",
                                                                   width="stretch")
                            with eab2:
                                cancelar_a = st.form_submit_button("✖ Cancelar",
                                                                    width="stretch")
                        if guardar_a:
                            if ea_nombre.strip() and ea_costo > 0:
                                _db_a.actualizar(aid, ea_fecha, ea_nombre, ea_cat,
                                                 float(ea_costo), ea_desc)
                                st.session_state["editando_activo_id"] = None
                                st.rerun()
                        if cancelar_a:
                            st.session_state["editando_activo_id"] = None
                            st.rerun()
                    else:
                        col_f, col_n, col_d, col_c, col_e, col_x = st.columns(
                            [1.2, 2.5, 2.5, 1.3, 0.55, 0.55]
                        )
                        with col_f:
                            st.caption(str(a["fecha_compra"]))
                        with col_n:
                            st.markdown(f"**{a['nombre']}**")
                        with col_d:
                            if a["descripcion"]:
                                st.caption(a["descripcion"])
                        with col_c:
                            st.markdown(f"`{fmt_clp(a['costo'])}`")
                        with col_e:
                            if st.button("✏️", key=f"edit_activo_{aid}", help="Editar"):
                                st.session_state["editando_activo_id"] = aid
                                st.rerun()
                        with col_x:
                            if st.button("🗑", key=f"del_activo_{aid}", help="Eliminar"):
                                _db_a.eliminar(aid)
                                st.session_state["editando_activo_id"] = None
                                st.rerun()

            ic_divider()
            boton_descarga_csv(
                pd.DataFrame(activos), "activos.csv", "⬇️ Descargar activos"
            )
        else:
            empty_state("🏢", "Sin activos registrados",
                        "Registra los bienes de la empresa con el formulario de arriba.")

    # ================================================================
    # SUB-TAB 7: INSUMOS DE EMBALAJE
    # ================================================================
    with sub_insumos:
        section_header("Insumos de embalaje", icono="📦")
        st.caption(
            "Registra bolsas, cajas, sobres y otros materiales de embalaje. "
            "Lleva el control de stock con registros de compra y uso."
        )
        ic_divider()
        render_insumos()


# ============================================================
# CONFIGURACIÓN — OPCIONES
# ============================================================
with _subtab_opciones:
    section_header("Configuración del sistema", icono="⚙️")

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
