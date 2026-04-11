"""
pages/inventario.py
===================
Página "📦 Inventario" — renderiza las 4 sub-pestañas:
  1. 📦 Inventario  (vista + edición inline + alertas + rotación)
  2. ✏️ Editor      (editor masivo con exportación Tiendanube)
  3. 📋 Conteo de stock
  4. 🃏 Singles
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from modules import kpis_inventario as ki
from modules import kpis_ventas as kv
from modules.conteo_stock import render_conteo_stock
from modules.database import InventarioEditsDB
from modules.editor_inventario import render_editor
from modules.singles import aplicar_singles_nuevos, render_singles
from modules.utils import (
    COLORES,
    alert_callout,
    boton_descarga_csv,
    empty_state,
    fmt_clp,
    fmt_num,
    grafico_barras,
    ic_divider,
    kpi_card,
    section_header,
)
from modules.pages._context import AppContext


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _label_variante(var: pd.Series) -> str:
    """Construye un label legible para una variante a partir de sus propiedades."""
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
    """Panel de misiones: guía para completar el precio de costo faltante."""
    df = st.session_state["df_inv_editado"]

    if "misiones_saltadas" not in st.session_state:
        st.session_state["misiones_saltadas"] = set()

    total_variantes = len(df)
    df_sin = ki.variantes_sin_costo(df)
    total_sin = len(df_sin)
    completados = total_variantes - total_sin
    prods_sin = df_sin["url_id"].unique()

    if total_sin == 0:
        st.markdown(
            '<div class="ic-mission-done">'
            '<span class="ic-mission-done-icon">🏆</span>'
            '<div>'
            '<div class="ic-mission-done-title">¡Misiones completas!</div>'
            f'<p class="ic-mission-done-body">Las {total_variantes} variantes tienen precio de costo. '
            'El cálculo de márgenes es preciso.</p></div></div>',
            unsafe_allow_html=True,
        )
        st.session_state["misiones_saltadas"] = set()
        return

    saltadas = st.session_state["misiones_saltadas"]
    pendientes = [uid for uid in prods_sin if uid not in saltadas]
    if not pendientes:
        st.session_state["misiones_saltadas"] = set()
        pendientes = list(prods_sin)

    uid_actual = pendientes[0]
    variantes = df_sin[df_sin["url_id"] == uid_actual].reset_index(drop=True)
    nombre_prod = variantes.iloc[0]["nombre"]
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

    cat = variantes.iloc[0].get("categorias", "") or ""
    cat_label = cat.split(">")[0].strip() if cat else "Sin categoría"
    st.markdown(
        f'<p class="ic-mission-product">{nombre_prod}</p>'
        f'<p class="ic-mission-meta">Categoría: {cat_label} &nbsp;·&nbsp; '
        f'{len(variantes)} variante{"s" if len(variantes) > 1 else ""} sin costo</p>',
        unsafe_allow_html=True,
    )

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
                f'<br><span style="font-size:0.75rem;color:#6B7A8D;">Precio de venta: {precio_label}</span></div>',
                unsafe_allow_html=True,
            )
        with col_inp:
            val = st.number_input(
                f"Costo {label_var}", min_value=0, value=0, step=100,
                key=f"mision_costo_{uid_actual}_{i}", label_visibility="collapsed",
            )
            costos_ingresados[i] = val

    col_save, col_skip = st.columns(2)
    with col_save:
        if st.button("💾 Guardar costos", key=f"mision_save_{uid_actual}",
                     type="primary", width="stretch"):
            alguno_valido = any(v > 0 for v in costos_ingresados.values())
            if not alguno_valido:
                st.warning("Ingresa al menos un costo mayor a 0.")
            else:
                df_edit = st.session_state["df_inv_editado"]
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
        if st.button("⏭ Saltar", key=f"mision_skip_{uid_actual}", width="stretch"):
            st.session_state["misiones_saltadas"].add(uid_actual)
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)


def _prop_label(df: pd.DataFrame, nombre_col: str, fallback: str) -> str:
    if nombre_col in df.columns:
        v = df[nombre_col].replace("", pd.NA).dropna()
        if not v.empty:
            return str(v.iloc[0])
    return fallback


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_inventario(ctx: AppContext) -> None:
    """Renderiza la pestaña de inventario con sus 4 sub-pestañas."""
    subtab_vista, subtab_editor, subtab_conteo, subtab_singles = st.tabs([
        "📦 Inventario",
        "✏️ Editor",
        "📋 Conteo de stock",
        "🃏 Singles",
    ])

    with subtab_vista:
        _render_vista(ctx)

    with subtab_editor:
        _render_editor(ctx)

    with subtab_conteo:
        _render_conteo(ctx)

    with subtab_singles:
        _render_singles(ctx)


# ---------------------------------------------------------------------------
# Sub-renderizadores
# ---------------------------------------------------------------------------

def _render_vista(ctx: AppContext) -> None:
    if ctx.error_inventario:
        st.error(f"Error al cargar inventario: {ctx.error_inventario}")
        return
    if ctx.df_inventario is None:
        empty_state("📦", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
        return

    _snap_id = ctx.snap_activo_id or 0

    if "df_inv_editado" not in st.session_state:
        st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
            InventarioEditsDB().aplicar(ctx.df_inventario, _snap_id), _snap_id
        )
    df_trabajo = st.session_state["df_inv_editado"]
    kpis_inv = ki.calcular_kpis_globales_inv(df_trabajo)

    section_header("Resumen del inventario", icono="📦")
    _kc1, _kc2, _kc3, _kc4, _kc5 = st.columns(5)
    with _kc1:
        kpi_card("📦", "Productos", fmt_num(kpis_inv["total_productos"]), color_acento=COLORES["secundario"])
    with _kc2:
        kpi_card("🔢", "Stock total", fmt_num(kpis_inv["total_stock"]), color_acento=COLORES["ok"])
    with _kc3:
        _sin = kpis_inv["productos_sin_stock"]
        kpi_card("❌", "Sin stock", fmt_num(_sin),
                 color_acento=COLORES["primario"] if _sin > 0 else COLORES["ok"])
    with _kc4:
        kpi_card("💰", "Valor a precio", fmt_clp(kpis_inv["valor_a_precio"]), color_acento=COLORES["primario"])
    with _kc5:
        _sin_costo = len(ki.productos_sin_costo(df_trabajo))
        kpi_card("💵", "Valor a costo", fmt_clp(kpis_inv["valor_a_costo"]),
                 color_acento=COLORES["advertencia"] if _sin_costo > 0 else COLORES["acento"])

    ic_divider()
    section_header("Inventario completo", icono="🗃️")

    umbral = st.sidebar.number_input(
        "Umbral stock crítico", min_value=1, max_value=20, value=3,
        help="Productos con stock ≤ este valor se marcan como críticos",
    )

    _p1_label = _prop_label(df_trabajo, "prop1_nombre", "Propiedad 1")
    _p2_label = _prop_label(df_trabajo, "prop2_nombre", "Propiedad 2")
    _p3_label = _prop_label(df_trabajo, "prop3_nombre", "Propiedad 3")

    _excluir_inv = {"descripcion", "prop1_nombre", "prop2_nombre", "prop3_nombre"}
    _cols_vis = [c for c in df_trabajo.columns if c not in _excluir_inv]
    df_tabla_base = df_trabajo[_cols_vis].copy()

    _max_cat_lvls = 3
    _cat_raw = df_tabla_base["categorias"].fillna("").str.split(r"\s*>\s*", regex=True)
    for _lvl in range(_max_cat_lvls):
        df_tabla_base[f"_cat{_lvl + 1}"] = _cat_raw.str[_lvl].str.strip().replace("", pd.NA)
    _niveles_activos = [
        lvl + 1 for lvl in range(_max_cat_lvls)
        if df_tabla_base[f"_cat{lvl + 1}"].notna().any()
    ]
    _aux_cols = [f"_cat{lvl}" for lvl in range(1, _max_cat_lvls + 1)]

    _COLS_EDIT = {
        "nombre", "prop1_valor", "categorias", "precio", "precio_promo", "costo",
        "stock_mirador", "stock_centro", "peso_kg", "alto_cm", "ancho_cm",
        "profundidad_cm", "sku",
    }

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

    _if1, _if2, _if3 = st.columns([3, 2, 2])
    with _if1:
        _inv_buscar = st.text_input("🔍 Buscar producto o SKU",
                                    placeholder="Escribe para filtrar...", key="inv_buscar")
    with _if2:
        _inv_estado = st.selectbox(
            "Stock", ["Todos", "Con stock", "Sin stock", f"Crítico (≤ {umbral})"], key="inv_estado"
        )
    with _if3:
        _prop1_opts = (
            sorted(df_tabla_base["prop1_valor"].fillna("").replace("", pd.NA).dropna().unique().tolist())
            if "prop1_valor" in df_tabla_base.columns else []
        )
        _inv_p1_sel = st.multiselect(_p1_label, _prop1_opts, key="inv_idioma")

    _cat_sels: list[list[str]] = []
    _df_cat_cascade = df_tabla_base.copy()
    if _niveles_activos:
        _cat_lvl_labels = ["Categoría", "Subcategoría", "Sub-subcategoría"]
        _r2_cols = st.columns(len(_niveles_activos))
        for _ci, _lvl in enumerate(_niveles_activos):
            _ck = f"_cat{_lvl}"
            _opciones_cat = sorted(
                _df_cat_cascade[_ck].dropna().astype(str).str.strip()
                .replace("", pd.NA).dropna().unique().tolist()
            )
            with _r2_cols[_ci]:
                _sel = st.multiselect(_cat_lvl_labels[_lvl - 1], _opciones_cat, key=f"inv_cat_{_lvl}")
            _cat_sels.append(_sel)
            if _sel:
                _df_cat_cascade = _df_cat_cascade[_df_cat_cascade[_ck].isin(_sel)]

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

    _df_display = _df_fil.drop(columns=[c for c in _aux_cols if c in _df_fil.columns])

    st.caption(
        f"{len(_df_display):,} variantes · {_df_display['nombre'].nunique():,} productos únicos  "
        "— *Columnas editables: nombre, categorías, precio, costo, stock, SKU, dimensiones*"
    )

    _edited = st.data_editor(
        _df_display, column_config=_inv_col_cfg, width="stretch",
        hide_index=True, key="inv_tabla_editor", num_rows="fixed",
    )

    _orig_idx_list = list(_df_display.index)
    _cols_edit_presentes = [c for c in _COLS_EDIT if c in _edited.columns]
    _edited_r = _edited.reset_index(drop=True)
    _display_r = _df_display.reset_index(drop=True)
    _hubo_cambios = False
    for _ei, _orig_i in enumerate(_orig_idx_list):
        for _col in _cols_edit_presentes:
            _nuevo = _edited_r.at[_ei, _col]
            _anterior = _display_r.at[_ei, _col]
            _ambos_na = pd.isna(_nuevo) and pd.isna(_anterior)
            if not _ambos_na and _nuevo != _anterior:
                st.session_state["df_inv_editado"].at[_orig_i, _col] = _nuevo
                _hubo_cambios = True

    if _hubo_cambios:
        _dfe = st.session_state["df_inv_editado"]
        if "stock_mirador" in _dfe.columns and "stock_centro" in _dfe.columns:
            _dfe["stock_total"] = (
                _dfe["stock_mirador"].fillna(0) + _dfe["stock_centro"].fillna(0)
            ).astype(int)
        InventarioEditsDB().guardar(ctx.df_inventario, _dfe, _snap_id)
        df_trabajo = _dfe
        kpis_inv = ki.calcular_kpis_globales_inv(df_trabajo)

    boton_descarga_csv(
        df_trabajo[[c for c in df_trabajo.columns if c != "descripcion"]],
        "inventario_editado.csv", "⬇️ Exportar inventario (CSV)",
    )
    ic_divider()

    _render_misiones_costo()
    InventarioEditsDB().guardar(ctx.df_inventario, st.session_state["df_inv_editado"], _snap_id)
    df_trabajo = st.session_state["df_inv_editado"]

    ic_divider()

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
            grafico_barras(cat_pivot, x="categoria_principal", y="stock_total",
                           titulo="Unidades por categoría principal",
                           color=COLORES["secundario"],
                           tooltip=["categoria_principal", "stock_total"],
                           x_titulo="Categoría", y_titulo="Unidades en stock",
                           label_limite=180, label_angulo=-25),
            width="stretch",
        )
    with col_t1:
        st.dataframe(df_cats, width="stretch", hide_index=True)

    ic_divider()

    # ---- Valor en bodega -------------------------------------------
    section_header("Valor en bodega", icono="💰")
    df_valor = ki.valor_en_bodega(df_trabajo)
    total_val = df_valor["valor_precio"].sum()
    total_margen = df_valor["margen_total"].sum()

    col_v1, col_v2 = st.columns(2)
    with col_v1:
        st.metric("Valor potencial total (precio)", fmt_clp(total_val))
    with col_v2:
        st.metric("Margen potencial total", fmt_clp(total_margen))

    st.dataframe(
        df_valor.style.format({
            "precio": lambda v: fmt_clp(v), "costo": lambda v: fmt_clp(v),
            "valor_precio": lambda v: fmt_clp(v), "valor_costo": lambda v: fmt_clp(v),
            "margen_unitario": lambda v: fmt_clp(v), "margen_total": lambda v: fmt_clp(v),
        }),
        column_config={"prop1_valor": st.column_config.TextColumn("Prop. 1")},
        width="stretch", hide_index=True,
    )

    ic_divider()

    # ---- Alertas de stock -----------------------------------------
    df_sin = ki.productos_sin_stock(df_trabajo)
    df_bajo = ki.productos_bajo_stock(df_trabajo, umbral=umbral)

    section_header("Alertas de stock", icono="🚨")
    if not df_sin.empty:
        alert_callout(f"{len(df_sin)} productos sin stock",
                      "Estos productos no pueden venderse hasta reponer inventario.", tipo="danger")
    if not df_bajo.empty:
        alert_callout(f"{len(df_bajo)} productos con stock crítico (≤ {umbral})",
                      "Considera reponer estos productos pronto para evitar quiebres.", tipo="warn")

    col_sin, col_bajo = st.columns(2)
    with col_sin:
        section_header("Sin stock", icono="🚫")
        if df_sin.empty:
            empty_state("✅", "¡Todo en stock!", "No hay productos con stock cero.")
        else:
            st.dataframe(df_sin, column_config={"prop1_valor": st.column_config.TextColumn("Prop. 1")},
                         width="stretch", hide_index=True)
    with col_bajo:
        section_header(f"Stock crítico (≤ {umbral})", icono="⚠️")
        if df_bajo.empty:
            empty_state("✅", "Sin alertas críticas", f"No hay productos con stock ≤ {umbral}.")
        else:
            st.dataframe(df_bajo, column_config={"prop1_valor": st.column_config.TextColumn("Prop. 1")},
                         width="stretch", hide_index=True)

    ic_divider()

    # ---- Alertas de baja rotación ---------------------------------
    section_header("Alertas de baja rotación", icono="🐢")
    st.caption("Productos que no se vendieron o cuyo ritmo de venta alcanzaría para más de N días.")

    _dias_rot_umbral = st.slider(
        "Días de cobertura máximos (umbral rotación)", 30, 365, 90, step=10,
        key="inv_rot_umbral",
        help="Productos cuyo stock dura más que este umbral se consideran de baja rotación.",
    )

    if ctx.df_ventas is not None:
        _df_rot = ki.rotacion_inventario(
            df_trabajo, ctx.df_ventas,
            fecha_inicio=ctx.fecha_inicio, fecha_fin=ctx.fecha_fin,
        )
        _df_alerta_rot = ki.alertas_baja_rotacion(_df_rot, dias_umbral=_dias_rot_umbral)

        if _df_alerta_rot.empty:
            empty_state("✅", "Sin alertas de rotación",
                        f"Todos los productos con stock rotan en menos de {_dias_rot_umbral} días.")
        else:
            alert_callout(
                f"{len(_df_alerta_rot)} producto(s) con baja rotación",
                f"Sin ventas o cobertura superior a {_dias_rot_umbral} días. "
                "Considera iniciar una promoción o liquidación.",
                tipo="warn",
            )
            _show = _df_alerta_rot[[
                c for c in ["nombre", "stock_total", "unidades_vendidas",
                             "rotacion", "dias_para_agotarse", "accion_sugerida"]
                if c in _df_alerta_rot.columns
            ]].copy()
            _show["dias_para_agotarse"] = _show["dias_para_agotarse"].apply(
                lambda v: "∞" if pd.isna(v) else f"{int(v)} días"
            )
            _show["rotacion"] = _show["rotacion"].apply(lambda v: f"{v:.2f}" if pd.notna(v) else "—")
            st.dataframe(
                _show,
                column_config={
                    "nombre": st.column_config.TextColumn("Producto"),
                    "stock_total": st.column_config.NumberColumn("Stock"),
                    "unidades_vendidas": st.column_config.NumberColumn("Unidades vendidas"),
                    "rotacion": st.column_config.TextColumn("Rotación"),
                    "dias_para_agotarse": st.column_config.TextColumn("Cobertura"),
                    "accion_sugerida": st.column_config.TextColumn("Acción sugerida"),
                },
                width="stretch", hide_index=True,
            )
    else:
        st.info("Carga el CSV de ventas para ver alertas de rotación.", icon="ℹ️")


def _render_editor(ctx: AppContext) -> None:
    if ctx.error_inventario:
        st.error(f"Error al cargar inventario: {ctx.error_inventario}")
        return
    if ctx.df_inventario is None:
        empty_state("✏️", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
        return

    _snap_id = ctx.snap_activo_id or 0
    _db_inv = InventarioEditsDB()

    if "df_inv_editado" not in st.session_state:
        st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
            _db_inv.aplicar(ctx.df_inventario, _snap_id), _snap_id
        )

    st.session_state["df_inv_editado"] = render_editor(
        st.session_state["df_inv_editado"], snapshot_id=_snap_id
    )
    _db_inv.guardar(ctx.df_inventario, st.session_state["df_inv_editado"], _snap_id)


def _render_conteo(ctx: AppContext) -> None:
    if ctx.error_inventario:
        st.error(f"Error al cargar inventario: {ctx.error_inventario}")
        return
    if ctx.df_inventario is None:
        empty_state("📋", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
        return

    _snap_id = ctx.snap_activo_id or 0
    if "df_inv_editado" not in st.session_state:
        st.session_state["df_inv_editado"] = InventarioEditsDB().aplicar(ctx.df_inventario, _snap_id)

    _resultado = render_conteo_stock(st.session_state["df_inv_editado"])
    if _resultado is not None:
        st.session_state["df_inv_editado"] = _resultado
        InventarioEditsDB().guardar(ctx.df_inventario, st.session_state["df_inv_editado"], _snap_id)


def _render_singles(ctx: AppContext) -> None:
    if ctx.error_inventario:
        st.error(f"Error al cargar inventario: {ctx.error_inventario}")
        return
    if ctx.df_inventario is None:
        empty_state("🃏", "Sin datos de inventario", "Sube el CSV de productos desde el panel lateral.")
        return

    _snap_id = ctx.snap_activo_id or 0
    if "df_inv_editado" not in st.session_state:
        st.session_state["df_inv_editado"] = InventarioEditsDB().aplicar(ctx.df_inventario, _snap_id)

    render_singles(
        st.session_state["df_inv_editado"],
        df_original=ctx.df_inventario,
        snapshot_id=_snap_id,
    )
