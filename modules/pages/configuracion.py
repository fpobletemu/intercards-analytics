"""
pages/configuracion.py
======================
Página "⚙️ Configuración" — renderiza las 3 sub-pestañas:
  1. 📁 Archivos    — gestión de snapshots (upload + lista + activar + eliminar)
  2. ⚙️ Opciones   — comisión MP, rutas, caché, acerca-de
  3. 📚 Documentación
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import streamlit as st

from modules.data_loader import DATA_DIR, PATRON_INVENTARIO, PATRON_VENTAS
from modules.database import InventarioEditsDB, SnapshotDB, config_get, config_set
from modules.docs import render_docs
from modules.pages._context import AppContext
from modules.utils import empty_state, ic_divider, section_header


def render_configuracion(ctx: AppContext) -> None:
    subtab_archivos, subtab_opciones, subtab_docs = st.tabs([
        "📁 Archivos",
        "⚙️ Opciones",
        "📚 Documentación",
    ])

    with subtab_archivos:
        _render_archivos(ctx)

    with subtab_opciones:
        _render_opciones()

    with subtab_docs:
        render_docs()


# ---------------------------------------------------------------------------
# Sub-tab 1: Archivos
# ---------------------------------------------------------------------------

def _render_archivos(ctx: AppContext) -> None:
    section_header("Cargar nuevos archivos", icono="📤")
    st.caption(
        "Sube el par de archivos CSV (ventas + inventario) para crear un nuevo snapshot. "
        "Cada snapshot guarda el par de archivos y sus ediciones de forma independiente."
    )

    arc_nombre = st.text_input(
        "Nombre del snapshot",
        placeholder="Ej: Enero 2025, Post-feria, Stock inicial...",
        key="arc_nombre",
    )

    upload_reset_key = st.session_state.get("arc_upload_reset", 0)

    arc_col_v, arc_col_i = st.columns(2)
    with arc_col_v:
        arc_ventas = st.file_uploader(
            "CSV de Ventas", type=["csv"],
            key=f"arc_upload_ventas_{upload_reset_key}",
            help="Exportado desde Tiendanube → Pedidos → Exportar",
        )
    with arc_col_i:
        arc_inv = st.file_uploader(
            "CSV de Inventario", type=["csv"],
            key=f"arc_upload_inv_{upload_reset_key}",
            help="Exportado desde Tiendanube → Productos → Exportar",
        )

    arc_ready = arc_ventas is not None and arc_inv is not None
    if not arc_ready and (arc_ventas or arc_inv):
        st.warning("⚠️ Debes subir ambos archivos (ventas e inventario) para crear el snapshot.")

    if st.button(
        "✅ Crear snapshot",
        disabled=not arc_ready,
        type="primary",
        key="arc_crear_btn",
    ):
        ts_arc  = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        vbase   = Path(arc_ventas.name).stem
        vext    = Path(arc_ventas.name).suffix or ".csv"
        ruta_v  = DATA_DIR / f"{vbase}_{ts_arc}{vext}"
        ruta_v.write_bytes(arc_ventas.read())

        ibase   = Path(arc_inv.name).stem
        iext    = Path(arc_inv.name).suffix or ".csv"
        ruta_i  = DATA_DIR / f"{ibase}_{ts_arc}{iext}"
        ruta_i.write_bytes(arc_inv.read())

        nombre_arc = arc_nombre.strip() or ts_arc
        nuevo_id   = SnapshotDB().crear(nombre_arc, str(ruta_v), str(ruta_i))
        st.session_state["snapshot_id_activo"] = nuevo_id
        st.session_state["arc_upload_reset"]   = upload_reset_key + 1
        st.session_state.pop("df_inv_editado", None)
        st.cache_data.clear()
        st.success(f"✅ Snapshot «{nombre_arc}» creado.")
        st.rerun()

    ic_divider()
    section_header("Snapshots existentes", icono="🗂️")

    snaps_tab = SnapshotDB().listar()
    if not snaps_tab:
        empty_state("📂", "Sin snapshots", "Sube los archivos CSV arriba para comenzar.")
    else:
        snap_act_id_tab = st.session_state.get("snapshot_id_activo")
        for st_snap in snaps_tab:
            is_active = st_snap["id"] == snap_act_id_tab
            n_edits_s = InventarioEditsDB().cantidad_cambios(st_snap["id"])
            ts_s      = st_snap["timestamp"][:16].replace("T", " ")
            with st.container(border=True):
                sc1, sc2, sc3 = st.columns([4, 2, 1])
                with sc1:
                    badge = " 🟢 **activo**" if is_active else ""
                    st.markdown(f"**{st_snap['nombre']}**{badge}")
                    st.caption(
                        f"📅 {ts_s}  ·  "
                        f"📊 {Path(st_snap['ruta_ventas']).name}  ·  "
                        f"📦 {Path(st_snap['ruta_inventario']).name}"
                    )
                with sc2:
                    if n_edits_s > 0:
                        st.caption(f"✏️ {n_edits_s} edición(es)")
                    else:
                        st.caption("Sin ediciones")
                with sc3:
                    if not is_active:
                        if st.button("Activar", key=f"arc_activar_{st_snap['id']}",
                                     type="primary", use_container_width=True):
                            st.session_state["snapshot_id_activo"] = st_snap["id"]
                            st.session_state.pop("df_inv_editado", None)
                            st.cache_data.clear()
                            st.rerun()
                    else:
                        st.caption("— activo —")

        ic_divider()
        section_header("Eliminar snapshot", icono="🗑️")
        del_opts    = {s["nombre"]: s["id"] for s in snaps_tab}
        del_nombre  = st.selectbox("Selecciona snapshot a eliminar", list(del_opts.keys()), key="arc_del_select")
        del_id      = del_opts[del_nombre]
        del_confirm = st.checkbox(f"Confirmo eliminar «{del_nombre}» y todas sus ediciones", key="arc_del_confirm")
        if st.button("🗑️ Eliminar", disabled=not del_confirm, type="secondary", key="arc_del_btn"):
            SnapshotDB().eliminar(del_id)
            if st.session_state.get("snapshot_id_activo") == del_id:
                restantes = [s for s in snaps_tab if s["id"] != del_id]
                st.session_state["snapshot_id_activo"] = restantes[0]["id"] if restantes else None
                st.session_state.pop("df_inv_editado", None)
            st.cache_data.clear()
            st.success(f"Snapshot «{del_nombre}» eliminado.")
            st.rerun()


# ---------------------------------------------------------------------------
# Sub-tab 2: Opciones
# ---------------------------------------------------------------------------

def _render_opciones() -> None:
    section_header("Configuración del sistema", icono="⚙️")

    st.markdown("### 💳 Comisión MercadoPago")
    st.caption(
        "Solo las ventas pagadas con MercadoPago pagan comisión. "
        "Las ventas por transferencia ya tienen el 4% de descuento reflejado en los precios."
    )
    mp_actual = config_get("comision_mp_pct", default=3.49)
    col_mp1, col_mp2 = st.columns([3, 1])
    with col_mp1:
        mp_nuevo = st.number_input(
            "Comisión MP (%)", min_value=0.0, max_value=20.0,
            value=float(mp_actual), step=0.01, format="%.2f",
            key="cfg_mp_pct",
        )
    with col_mp2:
        st.markdown("<div style='margin-top:28px'></div>", unsafe_allow_html=True)
        if st.button("💾 Guardar", key="cfg_mp_guardar", use_container_width=True):
            config_set("comision_mp_pct", mp_nuevo)
            st.success(f"Comisión MP actualizada: {mp_nuevo:.2f}%")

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
        - `modules/pages/` — Módulos de página (Page Module Pattern)
        """
    )
