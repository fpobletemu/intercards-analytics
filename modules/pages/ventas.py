"""
pages/ventas.py
===============
Página "📊 Ventas" — renderiza todo el contenido de la pestaña de ventas.

Incluye:
  - KPIs globales del período
  - Meta de ventas mensual
  - Tabla filtrable de transacciones
  - Gráficos de evolución, ranking por producto, canales, regiones, pagos
  - Análisis de rentabilidad por cuadrante (Best Seller / Cazador / Volumen / Revisar)
"""

from __future__ import annotations

import altair as _alt

import pandas as pd
import streamlit as st

from modules import kpis_ventas as kv
from modules.database import MetaVentasDB, config_get
from modules.utils import (
    COLORES,
    boton_descarga_csv,
    empty_state,
    fmt_clp,
    fmt_num,
    grafico_barras,
    grafico_dona,
    grafico_linea,
    ic_divider,
    kpi_card,
    section_header,
)
from modules.pages._context import AppContext

_GRAN_LABELS = {"D": "día", "W": "semana", "ME": "mes", "QE": "trimestre", "YE": "año"}
_GF_X_FMT = {"D": "%d %b %Y", "W": "%d %b %Y", "ME": "%b %Y", "QE": "%b %Y", "YE": "%Y"}


def render_ventas(ctx: AppContext) -> None:
    """Renderiza la pestaña completa de ventas."""
    if ctx.error_ventas:
        st.error(f"Error al cargar ventas: {ctx.error_ventas}")
        return
    if ctx.df_ventas is None:
        empty_state("📂", "Sin datos de ventas", "Sube el CSV de Tiendanube desde el panel lateral.")
        return

    _fi = ctx.fecha_inicio
    _ff = ctx.fecha_fin
    _gran = ctx.granularidad
    _gran_label = _GRAN_LABELS.get(_gran, "período")
    _x_fmt = _GF_X_FMT.get(_gran, "%b %Y")

    df_v = kv.filtrar_por_fechas(ctx.df_ventas, _fi, _ff)
    if df_v.empty:
        ic_divider()
        empty_state("🔍", "Sin ventas en este período", "Elige un rango de fechas diferente o carga más datos.")
        return

    kpis = kv.calcular_kpis_globales(df_v)

    # ==================================================================
    # BLOQUE 1: KPIs
    # ==================================================================
    section_header("Resumen del período", icono="📈")
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    _ingresos_productos = kpis["total_ingresos"] - kpis["costo_envio_total"]
    with c1:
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
        f"Los envíos cobrados ({fmt_clp(kpis['costo_envio_total'])}) son recaudados de clientes y deben "
        f"liquidarse con la plataforma de envío. Registra ese pago en **Finanzas → Salidas** para cuadrar el saldo.",
        icon="ℹ️",
    )

    # ==================================================================
    # BLOQUE 2: META DE VENTAS
    # ==================================================================
    _mv_db = MetaVentasDB()
    _mv_anio = _fi.year
    _mv_mes = _fi.month
    _mv_meta = _mv_db.obtener(_mv_anio, _mv_mes)

    ic_divider()
    section_header("Meta de ventas", icono="🎯")
    _mv_col_info, _mv_col_form = st.columns([3, 2])

    with _mv_col_info:
        if _mv_meta:
            _ing_real = kpis["total_ingresos"]
            _ped_real = kpis["total_pedidos"]
            _ing_meta = _mv_meta["meta_ingresos"]
            _ped_meta = _mv_meta["meta_pedidos"]
            _ing_pct = (_ing_real / _ing_meta * 100) if _ing_meta > 0 else 0.0
            _ped_pct = (_ped_real / _ped_meta * 100) if _ped_meta > 0 else 0.0
            _color_ing = COLORES["ok"] if _ing_pct >= 100 else (COLORES["advertencia"] if _ing_pct >= 70 else COLORES["peligro"])
            _color_ped = COLORES["ok"] if _ped_pct >= 100 else (COLORES["advertencia"] if _ped_pct >= 70 else COLORES["peligro"])
            _k1, _k2, _k3, _k4 = st.columns(4)
            with _k1:
                kpi_card("💰", "Ingresos reales", fmt_clp(_ing_real), color_acento=COLORES["primario"])
            with _k2:
                kpi_card("🎯", "Meta ingresos", fmt_clp(_ing_meta), color_acento=_color_ing,
                         delta=f"{_ing_pct:.1f}% cumplido", delta_positivo=_ing_pct >= 100)
            with _k3:
                kpi_card("🛒", "Pedidos reales", fmt_num(_ped_real), color_acento=COLORES["primario"])
            with _k4:
                kpi_card("🎯", "Meta pedidos", fmt_num(_ped_meta), color_acento=_color_ped,
                         delta=f"{_ped_pct:.1f}% cumplido", delta_positivo=_ped_pct >= 100)
            st.caption(f"Ingresos: {fmt_clp(_ing_real)} / {fmt_clp(_ing_meta)}")
            st.progress(min(_ing_pct / 100, 1.0))
            st.caption(f"Pedidos: {fmt_num(_ped_real)} / {fmt_num(_ped_meta)}")
            st.progress(min(_ped_pct / 100, 1.0))
        else:
            st.info("Sin meta configurada para este mes. Definila en el panel de la derecha.", icon="📋")

    with _mv_col_form:
        with st.form("form_meta_ventas", clear_on_submit=False):
            st.markdown(f"**Meta para {_mv_anio}/{_mv_mes:02d}**")
            _meta_ing_val = int(_mv_meta["meta_ingresos"]) if _mv_meta else 0
            _meta_ped_val = int(_mv_meta["meta_pedidos"]) if _mv_meta else 0
            _new_meta_ing = st.number_input("Meta ingresos ($)", min_value=0, step=50_000,
                                            value=_meta_ing_val, key="mv_meta_ing")
            _new_meta_ped = st.number_input("Meta pedidos (#)", min_value=0, step=10,
                                            value=_meta_ped_val, key="mv_meta_ped")
            _mv_guardar = st.form_submit_button("💾 Guardar meta", type="primary", width="stretch")
        if _mv_guardar:
            _mv_db.upsert(_mv_anio, _mv_mes, float(_new_meta_ing), int(_new_meta_ped))
            st.rerun()

    ic_divider()

    # ==================================================================
    # BLOQUE 3: TABLA COMPLETA CON FILTROS
    # ==================================================================
    section_header("Todas las ventas", icono="📋")
    _vf0, _vf1, _vf2 = st.columns([2, 3, 3])
    with _vf0:
        _v_num_pedido = st.text_input("🔢 N° de pedido", placeholder="Ej: 12345", key="v_num_pedido")
    with _vf1:
        _v_buscar = st.text_input("🔍 Buscar producto o comprador",
                                  placeholder="Escribe para filtrar...", key="v_buscar")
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

    _df_tabla = df_v.copy()
    if _v_num_pedido and "pedido_id" in _df_tabla.columns:
        _df_tabla = _df_tabla[_df_tabla["pedido_id"].astype(str).str.contains(_v_num_pedido.strip(), na=False)]
    if _v_buscar:
        _mask = pd.Series(False, index=_df_tabla.index)
        for _bc in ["producto", "comprador", "sku"]:
            if _bc in _df_tabla.columns:
                _mask |= _df_tabla[_bc].fillna("").str.contains(_v_buscar, case=False, na=False)
        _df_tabla = _df_tabla[_mask]
    if _v_canal_sel and "canal" in _df_tabla.columns:
        _df_tabla = _df_tabla[_df_tabla["canal"].isin(_v_canal_sel)]
    if _v_estado_sel and "estado_pedido" in _df_tabla.columns:
        _df_tabla = _df_tabla[_df_tabla["estado_pedido"].isin(_v_estado_sel)]
    if _v_suc_sel and "sucursal" in _df_tabla.columns:
        _df_tabla = _df_tabla[_df_tabla["sucursal"].fillna("Sin sucursal").isin(_v_suc_sel)]
    if _v_metodo_sel and "metodo_pago" in _df_tabla.columns:
        _df_tabla = _df_tabla[_df_tabla["metodo_pago"].isin(_v_metodo_sel)]
    _df_tabla = _df_tabla.sort_values("fecha", ascending=False)

    _df_display = _df_tabla.copy()
    for _fc in ["fecha", "fecha_pago", "fecha_envio", "fecha_cancelacion"]:
        if _fc in _df_display.columns:
            _df_display[_fc] = pd.to_datetime(_df_display[_fc], errors="coerce").dt.strftime("%d/%m/%Y")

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

    _n_ped_fil = _df_tabla["pedido_id"].nunique() if "pedido_id" in _df_tabla.columns else "-"
    st.caption(f"{len(_df_tabla):,} registros · {_n_ped_fil} pedidos")
    st.dataframe(_df_display, column_config=_v_col_cfg, width="stretch", hide_index=True, height=460)
    boton_descarga_csv(_df_tabla, "ventas_filtradas.csv", "⬇️ Descargar ventas (CSV)")

    ic_divider()

    # ==================================================================
    # BLOQUE 4: GRÁFICOS Y RANKINGS
    # ==================================================================
    section_header("Evolución de ventas", icono="📅")
    df_tiempo = kv.ventas_por_periodo(df_v, periodo=_gran)

    col_g1, col_g2 = st.columns(2)
    with col_g1:
        st.altair_chart(
            grafico_linea(df_tiempo, x="periodo", y="ingresos",
                          titulo=f"Ingresos por {_gran_label}",
                          tooltip=["periodo", "ingresos", "pedidos"],
                          x_titulo="Período", y_titulo="Ingresos",
                          x_formato=_x_fmt, y_formato="~s"),
            width="stretch",
        )
    with col_g2:
        st.altair_chart(
            grafico_barras(df_tiempo, x="periodo", y="pedidos",
                           titulo=f"Pedidos por {_gran_label}",
                           color=COLORES["secundario"],
                           tooltip=["periodo", "pedidos", "unidades"],
                           x_tipo="T", x_formato=_x_fmt, ordenar=False,
                           x_titulo="Período", y_titulo="Pedidos"),
            width="stretch",
        )

    ic_divider()
    section_header("Ranking de productos", icono="🏆")
    top_n = st.slider("Top N productos", 5, 30, 15, key="v_top_n")
    df_prods = kv.ventas_por_producto(df_v, top_n=top_n)

    col_g3, col_tabla1 = st.columns([3, 2])
    with col_g3:
        st.altair_chart(
            grafico_barras(df_prods, x="producto", y="ingresos",
                           titulo="Ingresos por producto", horizontal=True,
                           tooltip=["producto", "ingresos", "unidades", "pct_ingresos"],
                           x_titulo="Ingresos", y_titulo="Producto",
                           y_formato="~s", label_limite=300),
            width="stretch",
        )
    with col_tabla1:
        st.dataframe(
            df_prods[["producto", "unidades", "ingresos", "pct_ingresos"]].style.format({
                "ingresos": lambda v: fmt_clp(v),
                "pct_ingresos": lambda v: f"{v:.1f}%",
            }),
            width="stretch", hide_index=True,
        )

    ic_divider()
    col_canal, col_region = st.columns(2)
    with col_canal:
        section_header("Por canal", icono="📡")
        df_canal = kv.ventas_por_canal(df_v)
        st.altair_chart(
            grafico_dona(df_canal, "canal", "ingresos", "Distribución por canal", valor_formato="~s"),
            width="stretch",
        )
        st.dataframe(
            df_canal.style.format({
                "ingresos": lambda v: fmt_clp(v),
                "pct_ingresos": lambda v: f"{v:.1f}%",
            }),
            width="stretch", hide_index=True,
        )
    with col_region:
        section_header("Por región", icono="🗺️")
        df_region = kv.ventas_por_region(df_v)
        st.dataframe(
            df_region.style.format({"ingresos": lambda v: fmt_clp(v)}),
            width="stretch", hide_index=True,
        )

    ic_divider()
    col_pago, col_estado = st.columns(2)
    with col_pago:
        section_header("Métodos de pago", icono="💳")
        df_pago = kv.ventas_por_metodo_pago(df_v)
        st.altair_chart(
            grafico_dona(df_pago, "metodo_pago", "ingresos", "Métodos de pago", valor_formato="~s"),
            width="stretch",
        )
    with col_estado:
        section_header("Estados de pedido", icono="📋")
        df_estados = kv.distribucion_estados_pedido(df_v)
        st.dataframe(
            df_estados.style.format({"pct": lambda v: f"{v:.1f}%"}),
            width="stretch", hide_index=True,
        )

    ic_divider()

    # ==================================================================
    # BLOQUE 5: ANÁLISIS DE RENTABILIDAD POR PRODUCTO
    # ==================================================================
    section_header("Análisis de rentabilidad por producto", icono="🏆")
    st.caption(
        "Cruza ventas con costos de inventario para clasificar cada producto "
        "en cuatro cuadrantes: 🏆 Best Seller · ⭐ Cazador de Margen · 🔄 Volumen · ⚠️ Revisar"
    )

    _df_inv_renta = st.session_state.get("df_inv_editado", ctx.df_inventario)
    if _df_inv_renta is None:
        st.info("ℹ️ Carga el CSV de inventario para habilitar el análisis de rentabilidad.", icon="ℹ️")
        return

    _mp_pct = float(config_get("comision_mp_pct", default=3.49))
    _mp_override = st.slider(
        "Comisión MercadoPago (%)",
        min_value=0.0, max_value=20.0, value=_mp_pct, step=0.01, format="%.2f%%",
        key="v_mp_slider",
        help="Ajusta para simular distintas tasas. Guarda el valor definitivo en Configuración → Opciones.",
    )

    df_renta = kv.clasificar_productos(df_v, _df_inv_renta, comision_mp_pct=_mp_override)
    if df_renta.empty:
        empty_state("📊", "Sin datos de rentabilidad", "No hay ventas con datos de costo para analizar.")
        return

    _CUAD_COLORS = {
        kv.CUADRANTE_BEST_SELLER: COLORES["ok"],
        kv.CUADRANTE_CAZADOR:     COLORES["primario"],
        kv.CUADRANTE_VOLUMEN:     COLORES["acento"],
        kv.CUADRANTE_REVISAR:     COLORES["advertencia"],
    }
    _cq1, _cq2, _cq3, _cq4 = st.columns(4)
    for _col_q, _cuad in zip(
        [_cq1, _cq2, _cq3, _cq4],
        [kv.CUADRANTE_BEST_SELLER, kv.CUADRANTE_CAZADOR, kv.CUADRANTE_VOLUMEN, kv.CUADRANTE_REVISAR],
    ):
        _n_q = int((df_renta["cuadrante"] == _cuad).sum())
        with _col_q:
            kpi_card(_cuad.split()[0], _cuad.split(None, 1)[1], fmt_num(_n_q),
                     color_acento=_CUAD_COLORS[_cuad])

    st.markdown("")

    _color_scale = _alt.Scale(
        domain=[kv.CUADRANTE_BEST_SELLER, kv.CUADRANTE_CAZADOR, kv.CUADRANTE_VOLUMEN, kv.CUADRANTE_REVISAR],
        range=["#27AE60", "#3498DB", "#E67E22", "#E74C3C"],
    )
    _scatter = (
        _alt.Chart(df_renta)
        .mark_circle(opacity=0.8, stroke="white", strokeWidth=0.5)
        .encode(
            x=_alt.X("rotacion:Q", title="Rotación (unidades vendidas / stock)",
                     axis=_alt.Axis(format=".2f")),
            y=_alt.Y("margen_pct:Q", title="Margen bruto (%)",
                     axis=_alt.Axis(format=".1f")),
            size=_alt.Size("unidades_vendidas:Q", title="Unidades vendidas",
                           scale=_alt.Scale(range=[60, 600])),
            color=_alt.Color("cuadrante:N", title="Cuadrante", scale=_color_scale),
            tooltip=[
                _alt.Tooltip("producto:N", title="Producto"),
                _alt.Tooltip("cuadrante:N", title="Cuadrante"),
                _alt.Tooltip("unidades_vendidas:Q", title="Unidades"),
                _alt.Tooltip("ingresos:Q", title="Ingresos", format=",.0f"),
                _alt.Tooltip("margen_pct:Q", title="Margen %", format=".1f"),
                _alt.Tooltip("rotacion:Q", title="Rotación", format=".2f"),
            ],
        )
        .properties(title="Rentabilidad: Rotación vs Margen", width="container", height=420)
        .interactive()
    )
    st.altair_chart(_scatter, width="stretch")

    ic_divider()
    section_header("Detalle por producto", icono="📋")
    _col_cuad_filter, _ = st.columns([2, 3])
    with _col_cuad_filter:
        _cuad_opts = ["Todos", kv.CUADRANTE_BEST_SELLER, kv.CUADRANTE_CAZADOR,
                      kv.CUADRANTE_VOLUMEN, kv.CUADRANTE_REVISAR]
        _cuad_sel = st.selectbox("Filtrar cuadrante", _cuad_opts, key="v_cuad_filter")

    df_renta_fil = df_renta if _cuad_sel == "Todos" else df_renta[df_renta["cuadrante"] == _cuad_sel]
    st.dataframe(
        df_renta_fil[[
            "producto", "cuadrante", "unidades_vendidas", "ingresos",
            "cogs", "comision_mp", "margen_bruto", "margen_pct", "rotacion",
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
        width="stretch", hide_index=True,
    )
    boton_descarga_csv(df_renta_fil, "rentabilidad_productos.csv", "⬇️ Descargar análisis (CSV)")
