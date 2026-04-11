"""
pages/finanzas.py
=================
Página "💸 Finanzas" — renderiza las 4 sub-pestañas:
  1. 📊 Resumen   — estado de resultados, punto de equilibrio, flujo de caja
  2. 📥 Entradas  — ventas TN, ingresos puntuales, ingresos recurrentes
  3. 📤 Salidas   — caja, gastos, suscripciones, remuneraciones, insumos
  4. 💵 Caja Chica

Recibe AppContext; las fechas del período financiero se leen desde
st.session_state["gf_inicio"] / ["gf_fin"] / ["gf_gran"] (seteadas por sidebar).
"""

from __future__ import annotations

import math

import altair as alt
import pandas as pd
import streamlit as st
from dateutil.relativedelta import relativedelta as _rdelta

from modules import kpis_ventas as kv
from modules.caja_chica import render_caja_chica
from modules.database import (
    CajaChicaDB,
    GastosDB,
    IngresosDB,
    IngresosRecurrentesDB,
    RecurrentesDB,
    RemuneracionesDB,
    config_get,
    config_set,
)
from modules.finanzas import (
    calcular_amortizacion,
    calcular_comision_ventas,
    calcular_estado_resultados,
    calcular_flujo_caja,
    calcular_punto_equilibrio,
)
from modules.importador_ml import ErrorFormatoML, df_a_registros_gasto, filtrar_nuevos_ml, parsear_reporte_ml
from modules.insumos import render_insumos
from modules.pages._context import AppContext
from modules.utils import (
    COLORES,
    boton_descarga_csv,
    empty_state,
    fmt_clp,
    grafico_barras,
    ic_divider,
    kpi_card,
    section_header,
)


# ---------------------------------------------------------------------------
# Helpers de rango
# ---------------------------------------------------------------------------

def _rango_fi() -> pd.Timestamp:
    return pd.Timestamp(
        st.session_state.get("gf_inicio", "") or pd.Timestamp.today().replace(day=1)
    )


def _rango_ff() -> pd.Timestamp:
    return pd.Timestamp(
        st.session_state.get("gf_fin", "") or pd.Timestamp.today()
    )


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_finanzas(ctx: AppContext) -> None:
    section_header("Finanzas operacionales", icono="💸")

    db_g   = GastosDB()
    db_r   = RecurrentesDB()
    db_ing = IngresosDB()
    db_ir  = IngresosRecurrentesDB()
    db_rem = RemuneracionesDB()

    sub_resumen, sub_entradas, sub_salidas, sub_caja = st.tabs([
        "📊 Resumen", "📥 Entradas", "📤 Salidas", "💵 Caja Chica",
    ])

    with sub_resumen:
        _render_resumen(ctx, db_g, db_r, db_ing, db_ir, db_rem)

    with sub_entradas:
        _render_entradas(ctx, db_ing, db_ir)

    with sub_salidas:
        _render_salidas(ctx, db_g, db_r, db_rem)

    with sub_caja:
        render_caja_chica(CajaChicaDB())


# ---------------------------------------------------------------------------
# Sub-tab 0: Resumen
# ---------------------------------------------------------------------------

def _render_resumen(
    ctx: AppContext,
    db_g: GastosDB,
    db_r: RecurrentesDB,
    db_ing: IngresosDB,
    db_ir: IngresosRecurrentesDB,
    db_rem: RemuneracionesDB,
) -> None:
    section_header("Resumen financiero", icono="📊")
    pf_fi = _rango_fi()
    pf_ff = _rango_ff()
    pf_ini = str(pf_fi.date())
    pf_fin = str(pf_ff.date())

    st.caption(
        f"📅 Período: **{pf_ini}** al **{pf_fin}** · "
        "Cambia el rango en el panel lateral."
    )
    ic_divider()

    caja_resumen = config_get("caja")
    st.metric("💵 Saldo en caja", fmt_clp(caja_resumen))
    ic_divider()

    # Ingresos desde ventas TiendaNube
    pf_ventas_ingresos = 0.0
    pf_ticket_prom = 0.0
    pf_pedidos = 0
    if ctx.df_ventas is not None:
        df_v_pf = kv.filtrar_por_fechas(ctx.df_ventas, pf_fi, pf_ff)
        if not df_v_pf.empty:
            kpis_pf = kv.calcular_kpis_globales(df_v_pf)
            pf_ventas_ingresos = float(kpis_pf.get("total_ingresos", 0))
            pf_pedidos = int(kpis_pf.get("total_pedidos", 0))
            pf_ticket_prom = float(kpis_pf.get("ticket_promedio", 0))

    pf_gastos_fijos     = db_g.total_por_tipo("Fijo",     pf_ini, pf_fin)
    pf_gastos_var       = db_g.total_por_tipo("Variable", pf_ini, pf_fin)
    pf_recurrentes      = db_r.total_pagado(pf_ini, pf_fin)
    pf_remuneraciones   = db_rem.total(pf_ini, pf_fin)
    pf_ing_punt         = db_ing.total(pf_ini, pf_fin)
    pf_ing_rec_c        = db_ir.total_cobrado(pf_ini, pf_fin)
    pf_otros_ing        = pf_ing_punt + pf_ing_rec_c

    pnl = calcular_estado_resultados(
        ingresos_ventas  = pf_ventas_ingresos,
        ingresos_otros   = pf_otros_ing,
        gastos_fijos     = pf_gastos_fijos,
        gastos_variables = pf_gastos_var,
        remuneraciones   = pf_remuneraciones,
        recurrentes      = pf_recurrentes,
    )

    section_header("Estado de resultados", icono="📋")
    pnl_c1, pnl_c2, pnl_c3 = st.columns(3)
    with pnl_c1:
        kpi_card("🛒", "Ingresos ventas", fmt_clp(pnl["ingresos_ventas"]), color_acento=COLORES["ok"])
    with pnl_c2:
        kpi_card("💰", "Otros ingresos", fmt_clp(pnl["ingresos_otros"]), color_acento=COLORES["ok"])
    with pnl_c3:
        kpi_card("📥", "Total ingresos", fmt_clp(pnl["total_ingresos"]), color_acento=COLORES["ok"])

    ic_divider()
    pnl_e1, pnl_e2, pnl_e3, pnl_e4 = st.columns(4)
    with pnl_e1:
        kpi_card("🔒", "Gastos fijos", fmt_clp(pnl["gastos_fijos"]), color_acento=COLORES["advertencia"])
    with pnl_e2:
        kpi_card("🔀", "Gastos variables", fmt_clp(pnl["gastos_variables"]), color_acento=COLORES["advertencia"])
    with pnl_e3:
        kpi_card("👥", "Remuneraciones", fmt_clp(pnl["remuneraciones"]), color_acento=COLORES["advertencia"])
    with pnl_e4:
        kpi_card("🔁", "Recurrentes", fmt_clp(pnl["recurrentes"]), color_acento=COLORES["advertencia"])

    ic_divider()
    pnl_r1, pnl_r2, pnl_r3 = st.columns(3)
    with pnl_r1:
        kpi_card("📤", "Total egresos", fmt_clp(pnl["total_egresos"]), color_acento=COLORES["primario"])
    with pnl_r2:
        resultado_color = COLORES["ok"] if pnl["resultado_bruto"] >= 0 else COLORES["primario"]
        kpi_card("📊", "Resultado neto", fmt_clp(pnl["resultado_bruto"]), color_acento=resultado_color)
    with pnl_r3:
        kpi_card("📈", "Margen neto", f"{pnl['margen_pct']:.1f}%", color_acento=resultado_color)

    ic_divider()
    section_header("Punto de equilibrio", icono="⚖️")
    sueldo_dueno = st.number_input(
        "💼 Sueldo objetivo del dueño ($)",
        min_value=0, step=50_000,
        value=int(config_get("sueldo_dueno_pe", default=0.0)),
        key="pe_sueldo_dueno",
        help="Agrega el sueldo del dueño como costo fijo. Se guarda automáticamente.",
    )
    if sueldo_dueno != int(config_get("sueldo_dueno_pe", default=0.0)):
        config_set("sueldo_dueno_pe", float(sueldo_dueno))

    pe = calcular_punto_equilibrio(
        costos_fijos_mes       = pnl["gastos_fijos"] + pnl["remuneraciones"] + pnl["recurrentes"],
        ingresos_variables_mes = pf_ventas_ingresos,
        costos_variables_mes   = pnl["gastos_variables"],
        ticket_promedio        = pf_ticket_prom,
        sueldo_dueno           = float(sueldo_dueno),
    )
    pe1, pe2, pe3, pe4 = st.columns(4)
    with pe1:
        kpi_card("🏗️", "Costos fijos", fmt_clp(pe["costos_fijos_mes"]), color_acento=COLORES["secundario"])
    with pe2:
        kpi_card("📐", "Margen contribución", f"{pe['margen_contribucion_pct']:.1f}%", color_acento=COLORES["secundario"])
    with pe3:
        pe_ventas_str = fmt_clp(pe["ventas_necesarias"]) if pe["ventas_necesarias"] != float("inf") else "∞"
        kpi_card("🎯", "Ventas necesarias p/e", pe_ventas_str, color_acento=COLORES["acento"])
    with pe4:
        pe_ped_str = str(pe["pedidos_necesarios"]) if pe["pedidos_necesarios"] > 0 else "—"
        kpi_card("📦", "Pedidos necesarios", pe_ped_str, color_acento=COLORES["acento"])

    if pe["ventas_necesarias"] != float("inf") and pe["ventas_necesarias"] > 0:
        cobertura = min(pf_ventas_ingresos / pe["ventas_necesarias"] * 100, 200.0)
        st.progress(int(min(cobertura, 100)),
                    text=f"Cobertura del punto de equilibrio: {cobertura:.1f}%")

    ic_divider()
    section_header("Flujo de caja mensual", icono="💧")
    st.caption("Ingresos y egresos agrupados por mes, con saldo acumulado.")

    fc_fi = pf_fi.replace(day=1)
    fc_ff = (pf_ff + pd.offsets.MonthEnd(0)).replace(hour=0, minute=0, second=0)
    fc_meses: list[pd.Timestamp] = []
    fc_cur = fc_fi
    while fc_cur <= fc_ff:
        fc_meses.append(fc_cur)
        fc_cur = fc_cur + pd.offsets.MonthBegin(1)

    if not fc_meses:
        empty_state("💧", "Sin período", "Selecciona un rango de fechas en el panel lateral.")
        return

    fc_db_g   = GastosDB()
    fc_db_r   = RecurrentesDB()
    fc_db_ing = IngresosDB()
    fc_db_ir  = IngresosRecurrentesDB()
    fc_db_rem = RemuneracionesDB()

    fc_periodos: list[str] = []
    fc_ingresos: list[float] = []
    fc_egresos:  list[float] = []

    for fc_mes in fc_meses:
        fc_mes_ini = str(fc_mes.date())
        fc_mes_fin = str((fc_mes + pd.offsets.MonthEnd(1)).date())
        fc_per_str = fc_mes.strftime("%Y-%m")

        fc_v_ing = 0.0
        if ctx.df_ventas is not None:
            df_v_fc = kv.filtrar_por_fechas(ctx.df_ventas,
                                             pd.Timestamp(fc_mes_ini),
                                             pd.Timestamp(fc_mes_fin))
            if not df_v_fc.empty:
                fc_v_ing = float(kv.calcular_kpis_globales(df_v_fc).get("total_ingresos", 0))
        fc_ing_punt = fc_db_ing.total(fc_mes_ini, fc_mes_fin)
        fc_ing_rec  = fc_db_ir.total_cobrado(fc_mes_ini, fc_mes_fin)
        fc_total_ing = fc_v_ing + fc_ing_punt + fc_ing_rec

        fc_gast  = fc_db_g.total(fc_mes_ini, fc_mes_fin)
        fc_recur = fc_db_r.total_pagado(fc_mes_ini, fc_mes_fin)
        fc_rem   = fc_db_rem.total(fc_mes_ini, fc_mes_fin)
        fc_total_egr = fc_gast + fc_recur + fc_rem

        fc_periodos.append(fc_per_str)
        fc_ingresos.append(fc_total_ing)
        fc_egresos.append(fc_total_egr)

    fc_saldo_inicial = float(config_get("caja") or 0)
    fc_resultado = calcular_flujo_caja(
        periodos             = fc_periodos,
        ingresos_por_periodo = fc_ingresos,
        egresos_por_periodo  = fc_egresos,
        saldo_inicial        = fc_saldo_inicial,
    )

    df_fc = pd.DataFrame(fc_resultado)
    df_fc.columns = ["Período", "Ingresos", "Egresos", "Flujo neto", "Saldo acum."]
    df_fc_fmt = df_fc.style.format({
        "Ingresos":    lambda v: fmt_clp(v),
        "Egresos":     lambda v: fmt_clp(v),
        "Flujo neto":  lambda v: fmt_clp(v),
        "Saldo acum.": lambda v: fmt_clp(v),
    }).map(
        lambda v: "color: #22c55e" if isinstance(v, (int, float)) and v >= 0 else "color: #ef4444",
        subset=["Flujo neto", "Saldo acum."],
    )
    st.dataframe(df_fc_fmt, hide_index=True, use_container_width=True)

    ic_divider()
    if not df_fc.empty:
        df_fc_long = pd.DataFrame({
            "Período": df_fc["Período"].tolist() * 3,
            "Valor":   df_fc["Ingresos"].tolist()
                     + df_fc["Egresos"].tolist()
                     + df_fc["Saldo acum."].tolist(),
            "Tipo":    ["Ingresos"] * len(df_fc)
                     + ["Egresos"] * len(df_fc)
                     + ["Saldo acumulado"] * len(df_fc),
        })
        chart_fc = (
            alt.Chart(df_fc_long)
            .mark_bar(opacity=0.85, cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
            .encode(
                x=alt.X("Período:O", title="Mes", axis=alt.Axis(labelAngle=-45)),
                y=alt.Y("Valor:Q", title="$ CLP", stack=False),
                color=alt.Color(
                    "Tipo:N",
                    scale=alt.Scale(
                        domain=["Ingresos", "Egresos", "Saldo acumulado"],
                        range=["#22c55e", "#ef4444", "#3b82f6"],
                    ),
                    legend=alt.Legend(title=""),
                ),
                tooltip=[
                    alt.Tooltip("Período:O", title="Mes"),
                    alt.Tooltip("Tipo:N", title="Concepto"),
                    alt.Tooltip("Valor:Q", title="$", format=",.0f"),
                ],
                xOffset="Tipo:N",
            )
            .properties(height=260, title="Flujo de caja mensual")
            .configure_view(strokeWidth=0)
            .configure_axis(grid=False)
        )
        st.altair_chart(chart_fc, use_container_width=True)

    ic_divider()
    fc_total_ing_sum = sum(fc_ingresos)
    fc_total_egr_sum = sum(fc_egresos)
    fc_flujo_total   = fc_total_ing_sum - fc_total_egr_sum
    fc_saldo_final   = fc_resultado[-1]["saldo_acumulado"] if fc_resultado else fc_saldo_inicial
    fc_c1, fc_c2, fc_c3, fc_c4 = st.columns(4)
    with fc_c1:
        kpi_card("📥", "Total ingresos período", fmt_clp(fc_total_ing_sum), color_acento=COLORES["ok"])
    with fc_c2:
        kpi_card("📤", "Total egresos período", fmt_clp(fc_total_egr_sum), color_acento=COLORES["advertencia"])
    with fc_c3:
        fc_col = COLORES["ok"] if fc_flujo_total >= 0 else COLORES["primario"]
        kpi_card("💧", "Flujo neto período", fmt_clp(fc_flujo_total), color_acento=fc_col)
    with fc_c4:
        fc_sal_col = COLORES["ok"] if fc_saldo_final >= 0 else COLORES["primario"]
        kpi_card("🏦", "Saldo final", fmt_clp(fc_saldo_final), color_acento=fc_sal_col)

    ic_divider()
    section_header("Flujo proyectado", icono="🔮")
    st.caption(
        "Movimientos futuros registrados con la marca 'Proyección'. "
        "No afectan el P&L real ni los totales históricos."
    )
    proy_gastos   = db_g.listar_proyectados()
    proy_ingresos = db_ing.listar_proyectados()
    if not proy_gastos and not proy_ingresos:
        st.info(
            "Sin proyecciones registradas. Cuando registres un gasto o ingreso con fecha futura "
            "y actives '📅 Fecha futura — registrar como proyección', aparecerá aquí.",
            icon="🔮",
        )
    else:
        proy_c1, proy_c2 = st.columns(2)
        with proy_c1:
            st.markdown("**📤 Egresos proyectados**")
            if proy_gastos:
                df_pg = pd.DataFrame(proy_gastos)[["fecha", "detalle", "tipo", "monto"]]
                df_pg.columns = ["Fecha", "Detalle", "Tipo", "Monto"]
                st.dataframe(df_pg.style.format({"Monto": lambda v: fmt_clp(v)}),
                             hide_index=True, use_container_width=True)
                st.caption(f"Total: **{fmt_clp(sum(r['monto'] for r in proy_gastos))}**")
            else:
                st.caption("Sin egresos proyectados.")
        with proy_c2:
            st.markdown("**📥 Ingresos proyectados**")
            if proy_ingresos:
                df_pi = pd.DataFrame(proy_ingresos)[["fecha", "detalle", "tipo", "monto"]]
                df_pi.columns = ["Fecha", "Detalle", "Tipo", "Monto"]
                st.dataframe(df_pi.style.format({"Monto": lambda v: fmt_clp(v)}),
                             hide_index=True, use_container_width=True)
                st.caption(f"Total: **{fmt_clp(sum(r['monto'] for r in proy_ingresos))}**")
            else:
                st.caption("Sin ingresos proyectados.")
        proy_neto = sum(r["monto"] for r in proy_ingresos) - sum(r["monto"] for r in proy_gastos)
        proy_col  = COLORES["ok"] if proy_neto >= 0 else COLORES["primario"]
        st.markdown(
            f'<div class="ic-kpi-card" style="border-top:3px solid {proy_col};margin-top:0.5rem">'
            f'<div class="ic-kpi-label">Flujo proyectado neto</div>'
            f'<div class="ic-kpi-value">{fmt_clp(proy_neto)}</div></div>',
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# Sub-tab 1: Entradas
# ---------------------------------------------------------------------------

def _render_entradas(ctx: AppContext, db_ing: IngresosDB, db_ir: IngresosRecurrentesDB) -> None:
    section_header("Entradas de dinero", icono="📥")
    ic_divider()

    section_header("Ventas (TiendaNube)", icono="🛒")
    ent_fi = _rango_fi()
    ent_ff = _rango_ff()
    st.caption(
        f"📅 Período: **{str(ent_fi.date())}** al **{str(ent_ff.date())}** · "
        "Cambia el rango en el panel lateral."
    )
    if ctx.df_ventas is not None:
        df_v_ent = kv.filtrar_por_fechas(ctx.df_ventas, ent_fi, ent_ff)
        if not df_v_ent.empty:
            kpis_ent = kv.calcular_kpis_globales(df_v_ent)
            ev1, ev2, ev3, ev4 = st.columns(4)
            with ev1:
                kpi_card("💰", "Ingresos ventas", fmt_clp(kpis_ent["total_ingresos"]), color_acento=COLORES["ok"])
            with ev2:
                kpi_card("🛒", "Pedidos", str(kpis_ent["total_pedidos"]), color_acento=COLORES["ok"])
            with ev3:
                kpi_card("🏷️", "Unidades", str(kpis_ent["total_unidades"]), color_acento=COLORES["ok"])
            with ev4:
                kpi_card("🧾", "Ticket promedio", fmt_clp(kpis_ent["ticket_promedio"]), color_acento=COLORES["secundario"])
            ic_divider()
            cols_show = [c for c in ["pedido_id", "fecha", "comprador", "total", "canal", "estado_pedido"] if c in df_v_ent.columns]
            df_ped_ent = (
                df_v_ent.drop_duplicates(subset="pedido_id")[cols_show].copy()
                if "pedido_id" in df_v_ent.columns
                else df_v_ent[cols_show].copy()
            )
            if "fecha" in df_ped_ent.columns:
                df_ped_ent = df_ped_ent.sort_values("fecha", ascending=False)
            st.dataframe(
                df_ped_ent.style.format({"total": lambda v: fmt_clp(v) if math.isfinite(float(v)) else v}),
                hide_index=True, use_container_width=True,
            )
            ic_divider()
            boton_descarga_csv(df_ped_ent, "ventas_periodo.csv", "⬇️ Descargar ventas del período")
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

    st.markdown("#### Registrar nuevo ingreso")
    ing_es_proj = st.checkbox(
        "📅 Fecha futura — registrar como proyección de flujo de caja",
        key="fi_ing_es_proyeccion",
    )
    with st.form("form_nuevo_ingreso", clear_on_submit=True):
        col_fi, col_ti, col_di, col_mi, col_bi = st.columns([1.2, 1.2, 3, 1.5, 1])
        with col_fi:
            nueva_fecha_ing = st.date_input("Fecha", value=pd.Timestamp.today().date(), key="fi_ing_fecha")
        with col_ti:
            nuevo_tipo_ing = st.selectbox("Tipo", IngresosDB.TIPOS, key="fi_ing_tipo")
        with col_di:
            nuevo_detalle_ing = st.text_input("Detalle",
                                              placeholder="Ej: Aporte de capital, devolución, préstamo...",
                                              key="fi_ing_detalle")
        with col_mi:
            nuevo_monto_ing = st.number_input("Monto ($)", min_value=0, step=1000, value=0, key="fi_ing_monto")
        with col_bi:
            st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
            agregar_ing = st.form_submit_button("➕ Agregar", type="primary", width="stretch")

    if agregar_ing:
        if not nuevo_detalle_ing.strip():
            st.warning("Ingresa un detalle para el ingreso.")
        elif nuevo_monto_ing <= 0:
            st.warning("El monto debe ser mayor a 0.")
        else:
            try:
                db_ing.agregar(nueva_fecha_ing, nuevo_detalle_ing, float(nuevo_monto_ing),
                               nuevo_tipo_ing, es_proyeccion=ing_es_proj)
                st.rerun()
            except ValueError as e:
                if str(e) == "fecha_futura":
                    st.warning(
                        "⚠️ La fecha ingresada es futura. "
                        "Si querés registrar una proyección, marcá la casilla "
                        "'Fecha futura — registrar como proyección' e intentá de nuevo."
                    )
                else:
                    raise

    ic_divider()

    if "editando_ingreso_id" not in st.session_state:
        st.session_state["editando_ingreso_id"] = None

    gf_ini_str = str(st.session_state.get("gf_inicio", "")) or None
    gf_fin_str = str(st.session_state.get("gf_fin", "")) or None

    st.caption(
        f"📅 Mostrando ingresos del período **{gf_ini_str or '—'}** al **{gf_fin_str or '—'}** "
        "· Cambia el rango en el panel lateral"
    )
    for tipo_label_i, icono_tipo_i in [("Fijo", "🔒"), ("Variable", "🔀")]:
        ingresos_tipo = db_ing.listar_por_tipo(tipo_label_i, gf_ini_str, gf_fin_str)
        total_tipo_i  = sum(ig["monto"] for ig in ingresos_tipo)
        section_header(f"Ingresos {tipo_label_i.lower()}s — {fmt_clp(total_tipo_i)}", icono=icono_tipo_i)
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
                            ei_fecha = st.date_input("Fecha", value=pd.Timestamp(ig["fecha"]).date(), key=f"ei_f_{iid}")
                        with ei2:
                            ei_tipo = st.selectbox("Tipo", IngresosDB.TIPOS,
                                                   index=IngresosDB.TIPOS.index(ig.get("tipo", "Variable")),
                                                   key=f"ei_t_{iid}")
                        with ei3:
                            ei_detalle = st.text_input("Detalle", value=ig["detalle"], key=f"ei_d_{iid}")
                        with ei4:
                            ei_monto = st.number_input("Monto ($)", min_value=1, step=1000,
                                                       value=int(ig["monto"]), key=f"ei_m_{iid}")
                        with ei5:
                            guardar_ing = st.form_submit_button("✅", help="Guardar", width="stretch")
                        with ei6:
                            cancelar_ing = st.form_submit_button("✖", help="Cancelar", width="stretch")
                    if guardar_ing:
                        if ei_detalle.strip() and ei_monto > 0:
                            db_ing.actualizar(iid, ei_fecha, ei_detalle, float(ei_monto), ei_tipo)
                            st.session_state["editando_ingreso_id"] = None
                            st.rerun()
                    if cancelar_ing:
                        st.session_state["editando_ingreso_id"] = None
                        st.rerun()
                else:
                    ci_fecha, ci_detalle, ci_monto, ci_edit, ci_del = st.columns([1.5, 4, 1.5, 0.6, 0.6])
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
                            db_ing.eliminar(iid)
                            st.session_state["editando_ingreso_id"] = None
                            st.rerun()
        ic_divider()

    total_ing_punt  = db_ing.total(gf_ini_str, gf_fin_str)
    total_ing_fijos = db_ing.total_por_tipo("Fijo",     gf_ini_str, gf_fin_str)
    total_ing_var   = db_ing.total_por_tipo("Variable", gf_ini_str, gf_fin_str)
    total_ing_rec_c = db_ir.total_cobrado(gf_ini_str, gf_fin_str)

    fi_fin = _rango_fi()
    ff_fin = _rango_ff()
    envio_ventas = 0.0
    if ctx.df_ventas is not None:
        df_v_fin = kv.filtrar_por_fechas(ctx.df_ventas, fi_fin, ff_fin)
        if not df_v_fin.empty and "costo_envio" in df_v_fin.columns:
            envio_ventas = float(
                df_v_fin.drop_duplicates(subset="pedido_id")["costo_envio"].sum()
            )
    total_ing_all = total_ing_punt + total_ing_rec_c + envio_ventas

    section_header("Resumen de ingresos extra", icono="📊")
    ik1, ik2, ik3, ik4, ik5 = st.columns(5)
    with ik1:
        kpi_card("🔒", "Ingresos fijos", fmt_clp(total_ing_fijos), color_acento=COLORES["ok"])
    with ik2:
        kpi_card("🔀", "Ingresos variables", fmt_clp(total_ing_var), color_acento=COLORES["ok"])
    with ik3:
        kpi_card("🔁", "Recurrentes cobrados", fmt_clp(total_ing_rec_c), color_acento=COLORES["secundario"])
    with ik4:
        kpi_card("🚚", "Envíos cobrados (ventas)", fmt_clp(envio_ventas), color_acento=COLORES["acento"])
    with ik5:
        kpi_card("💰", "Total ingresos extra", fmt_clp(total_ing_all), color_acento=COLORES["ok"])

    ingresos_all = db_ing.listar()
    cobros_all   = db_ir.cobros_como_lista()
    if ingresos_all or cobros_all:
        ic_divider()
        section_header("Ingresos extra en el tiempo", icono="📈")
        rows_chart_i: list[dict] = []
        for ig in ingresos_all:
            rows_chart_i.append({"fecha": ig["fecha"], "monto": ig["monto"], "origen": "Puntual"})
        for c in cobros_all:
            if c.get("estado") == "cobrado":
                rows_chart_i.append({"fecha": c["fecha"], "monto": c["monto"], "origen": "Recurrente"})
        if rows_chart_i:
            df_ing_t = pd.DataFrame(rows_chart_i)
            df_ing_t["fecha"] = pd.to_datetime(df_ing_t["fecha"])
            gf_ini_ig = _rango_fi()
            gf_fin_ig = _rango_ff()
            mask_ig = (df_ing_t["fecha"] >= gf_ini_ig) & (df_ing_t["fecha"] <= gf_fin_ig)
            df_ing_t = df_ing_t[mask_ig]
            if not df_ing_t.empty:
                gran_ig = st.session_state.get("gf_gran", "ME")
                df_ing_agg = (
                    df_ing_t.groupby(pd.Grouper(key="fecha", freq=gran_ig))["monto"]
                    .sum().reset_index()
                )
                df_ing_agg = df_ing_agg[df_ing_agg["monto"] > 0]
                if not df_ing_agg.empty:
                    st.altair_chart(
                        grafico_barras(df_ing_agg, x="fecha", y="monto",
                                       titulo="Ingresos extra por período",
                                       x_tipo="T", x_titulo="Período", y_titulo="Monto ($)",
                                       x_formato="%d/%m/%y", y_formato="~s",
                                       color=COLORES["ok"]),
                        width="stretch",
                    )
            else:
                st.info("No hay ingresos extra en el rango de fechas seleccionado.")
        ic_divider()
        df_export_i = pd.concat(
            [pd.DataFrame(ingresos_all),
             pd.DataFrame(cobros_all).rename(columns={"estado": "estado_cobro"})[
                 ["fecha", "detalle", "tipo", "monto", "estado_cobro"]]
             if cobros_all else pd.DataFrame()],
            ignore_index=True,
        )
        boton_descarga_csv(df_export_i, "ingresos_extra.csv", "⬇️ Descargar todos los ingresos extra")

    ic_divider()
    section_header("Ingresos recurrentes", icono="🔁")
    st.caption(
        "Ingresos que se repiten periódicamente: arriendos, pensiones, pagos programados de clientes, etc."
    )
    db_ir.sincronizar_subscripciones()
    ic_divider()
    _render_ingresos_recurrentes(ctx, db_ing, db_ir)


def _render_ingresos_recurrentes(ctx: AppContext, db_ing: IngresosDB, db_ir: IngresosRecurrentesDB) -> None:
    st.markdown("#### Registrar ingreso recurrente")

    ir_modalidad = st.radio(
        "Modalidad", IngresosRecurrentesDB.MODALIDADES, horizontal=True, key="ir_mod",
        format_func=lambda m: "💳 Crédito / Cuotas" if m == "credito" else "🔄 Subscripción",
    )

    if ir_modalidad == "credito":
        with st.form("form_nuevo_ing_rec_credito", clear_on_submit=True):
            irc1, irc2 = st.columns([3, 1.2])
            with irc1:
                ir_detalle = st.text_input("Detalle", placeholder="Ej: Cobro cuotas a cliente...", key="ir_detalle_c")
            with irc2:
                ir_tipo = st.selectbox("Tipo", IngresosDB.TIPOS, key="ir_tipo_c")
            irc3, irc4, irc5 = st.columns([1.5, 1.5, 1.5])
            with irc3:
                ir_fecha_ini = st.date_input("Fecha primer cobro", value=pd.Timestamp.today().date(), key="ir_fi_c")
            with irc4:
                ir_periodicidad = st.selectbox("Periodicidad", IngresosRecurrentesDB.PERIODICIDADES, key="ir_per_c")
            with irc5:
                ir_monto_total = st.number_input("Monto total ($)", min_value=0, step=1000, value=0, key="ir_total_c")
            st.caption("Opción A: define cobros → calcula monto/cobro. "
                       "Opción B: define monto cobro → calcula cantidad de cobros.")
            irc6, irc7 = st.columns(2)
            with irc6:
                ir_cuotas = st.number_input("Cantidad de cobros (0 = calcular)", min_value=0, max_value=600,
                                            value=0, key="ir_cuotas_c")
            with irc7:
                ir_monto_cobro = st.number_input("Monto por cobro (0 = calcular)", min_value=0, step=1000,
                                                 value=0, key="ir_montocobro_c")
            agregar_ir = st.form_submit_button("➕ Crear crédito", type="primary", width="stretch")
        if agregar_ir:
            if not ir_detalle.strip():
                st.warning("Ingresa un detalle.")
            elif ir_monto_total <= 0:
                st.warning("El monto total debe ser mayor a 0.")
            elif ir_cuotas <= 0 and ir_monto_cobro <= 0:
                st.warning("Define la cantidad de cobros o el monto por cobro.")
            else:
                if ir_cuotas > 0:
                    n_cobros = int(ir_cuotas)
                    m_cobro  = ir_monto_total / n_cobros
                else:
                    m_cobro  = float(ir_monto_cobro)
                    n_cobros = math.ceil(ir_monto_total / m_cobro)
                db_ir.agregar(ir_detalle, ir_tipo, ir_periodicidad, m_cobro, ir_fecha_ini, n_cobros,
                              modalidad="credito", monto_total=float(ir_monto_total))
                st.success(f"✅ '{ir_detalle}': {n_cobros} cobros de {fmt_clp(m_cobro)}")
                st.rerun()
    else:
        with st.form("form_nuevo_ing_rec_sub", clear_on_submit=True):
            irs1, irs2 = st.columns([3, 1.2])
            with irs1:
                ir_detalle = st.text_input("Detalle", placeholder="Ej: Arriendo, pensión...", key="ir_detalle_s")
            with irs2:
                ir_tipo = st.selectbox("Tipo", IngresosDB.TIPOS, key="ir_tipo_s")
            irs3, irs4, irs5 = st.columns([1.5, 1.5, 1.5])
            with irs3:
                ir_fecha_ini = st.date_input("Fecha primer cobro", value=pd.Timestamp.today().date(), key="ir_fi_s")
            with irs4:
                ir_periodicidad = st.selectbox("Periodicidad", IngresosRecurrentesDB.PERIODICIDADES, key="ir_per_s")
            with irs5:
                ir_monto_sub = st.number_input("Monto del cobro ($)", min_value=0, step=1000, value=0, key="ir_monto_s")
            ir_tiene_fin = st.checkbox("Tiene fecha de término", value=False, key="ir_has_fin")
            if ir_tiene_fin:
                ir_fecha_fin = st.date_input("Fecha de término", value=pd.Timestamp.today().date(), key="ir_ffin_s")
            else:
                ir_fecha_fin = None
            agregar_ir = st.form_submit_button("➕ Crear subscripción", type="primary", width="stretch")
        if agregar_ir:
            if not ir_detalle.strip():
                st.warning("Ingresa un detalle.")
            elif ir_monto_sub <= 0:
                st.warning("El monto del cobro debe ser mayor a 0.")
            else:
                rid_ir = db_ir.agregar(ir_detalle, ir_tipo, ir_periodicidad, float(ir_monto_sub),
                                       ir_fecha_ini, 1, modalidad="subscripcion", fecha_fin=ir_fecha_fin)
                cobros_gen = len(db_ir.listar_cobros(rid_ir))
                st.success(f"✅ '{ir_detalle}': {cobros_gen} cobros generados hasta hoy.")
                st.rerun()

    ic_divider()
    ing_recurrentes = db_ir.listar()
    if not ing_recurrentes:
        empty_state("🔁", "Sin ingresos recurrentes",
                    "Agrega ingresos recurrentes usando el formulario de arriba.")
        return

    if "editando_ing_rec_id" not in st.session_state:
        st.session_state["editando_ing_rec_id"] = None
    if "viendo_cobros_id" not in st.session_state:
        st.session_state["viendo_cobros_id"] = None

    total_cobrado_ir    = db_ir.total_cobrado()
    total_proyectado_ir = db_ir.total_proyectado()
    irk1, irk2, irk3 = st.columns(3)
    with irk1:
        kpi_card("✅", "Total cobrado", fmt_clp(total_cobrado_ir), color_acento=COLORES["ok"])
    with irk2:
        kpi_card("📅", "Proyectado (todos los cobros)", fmt_clp(total_proyectado_ir), color_acento=COLORES["advertencia"])
    with irk3:
        kpi_card("⏳", "Pendiente por cobrar", fmt_clp(total_proyectado_ir - total_cobrado_ir), color_acento=COLORES["secundario"])
    ic_divider()

    for irec in ing_recurrentes:
        irid = irec["id"]
        activo_ir   = bool(irec["activo"])
        modalidad_ir = irec.get("modalidad", "credito")
        pct_ir = (irec["cobros_cobrados"] / irec["cuotas_totales"] * 100
                  if irec["cuotas_totales"] > 0 else 0)
        icono_ir = "🟢" if activo_ir else "⏸️"
        if modalidad_ir == "subscripcion":
            fin_ir = irec.get("fecha_fin")
            fin_txt_ir = f" → {fin_ir}" if fin_ir else " → indefinida"
            resumen_ir = (
                f"{icono_ir} 🔄 **{irec['detalle']}** — subscripción {irec['periodicidad']} · "
                f"{irec['tipo']} · {fmt_clp(irec['monto_base'])}/cobro · "
                f"cobros {irec['cobros_cobrados']}/{irec['cuotas_totales']}{fin_txt_ir}"
            )
        else:
            mt_ir = irec.get("monto_total", 0) or 0
            total_txt_ir = f" · total {fmt_clp(mt_ir)}" if mt_ir > 0 else ""
            resumen_ir = (
                f"{icono_ir} 💳 **{irec['detalle']}** — crédito {irec['periodicidad']} · "
                f"{irec['tipo']} · {fmt_clp(irec['monto_base'])}/cobro · "
                f"cobro {irec['cobros_cobrados']}/{irec['cuotas_totales']} ({pct_ir:.0f}%){total_txt_ir}"
            )

        if st.session_state["editando_ing_rec_id"] == irid:
            mod_ir_act = irec.get("modalidad", "credito")
            with st.form(key=f"edit_ing_rec_{irid}"):
                ire1, ire2 = st.columns([3, 1.2])
                with ire1:
                    ire_det = st.text_input("Detalle", value=irec["detalle"], key=f"ire_det_{irid}")
                with ire2:
                    ire_tipo = st.selectbox("Tipo", IngresosDB.TIPOS,
                                            index=IngresosDB.TIPOS.index(irec.get("tipo", "Fijo")),
                                            key=f"ire_tipo_{irid}")
                ire_c1, ire_c2 = st.columns(2)
                with ire_c1:
                    ire_fi = st.date_input("Primer cobro", value=pd.Timestamp(irec["fecha_inicio"]).date(),
                                           key=f"ire_fi_{irid}")
                with ire_c2:
                    ire_per = st.selectbox("Periodicidad", IngresosRecurrentesDB.PERIODICIDADES,
                                           index=IngresosRecurrentesDB.PERIODICIDADES.index(irec["periodicidad"]),
                                           key=f"ire_per_{irid}")
                if mod_ir_act == "credito":
                    ire_m1, ire_m2, ire_m3 = st.columns(3)
                    with ire_m1:
                        ire_monto_total = st.number_input("Monto total ($)", min_value=1, step=1000,
                                                          value=int(irec.get("monto_total", 0) or irec["monto_base"] * irec["cuotas_totales"]),
                                                          key=f"ire_mt_{irid}")
                    with ire_m2:
                        ire_cuotas = st.number_input("Cobros totales", min_value=1, max_value=600,
                                                     value=int(irec["cuotas_totales"]), key=f"ire_cuotas_{irid}")
                    with ire_m3:
                        mc = ire_monto_total / ire_cuotas if ire_cuotas > 0 else 0
                        st.metric("Monto/cobro", fmt_clp(int(mc)))
                else:
                    ire_s1, ire_s2 = st.columns(2)
                    with ire_s1:
                        ire_monto_cobro = st.number_input("Monto cobro ($)", min_value=1, step=1000,
                                                          value=int(irec["monto_base"]), key=f"ire_mc_{irid}")
                    with ire_s2:
                        ff_ir_act = irec.get("fecha_fin")
                        ire_tiene_fin = st.checkbox("Tiene fecha de término", value=ff_ir_act is not None,
                                                    key=f"ire_tfin_{irid}")
                    if ire_tiene_fin:
                        ff_ir_val = pd.Timestamp(ff_ir_act).date() if ff_ir_act else pd.Timestamp.today().date()
                        ire_fecha_fin = st.date_input("Fecha de término", value=ff_ir_val, key=f"ire_ff_{irid}")
                irb1, irb2 = st.columns(2)
                with irb1:
                    guardar_ir = st.form_submit_button("✅ Guardar", width="stretch")
                with irb2:
                    cancelar_ir = st.form_submit_button("✖ Cancelar", width="stretch")
            if guardar_ir and ire_det.strip():
                if mod_ir_act == "credito":
                    mc_ir = int(math.ceil(ire_monto_total / ire_cuotas)) if ire_cuotas > 0 else 0
                    db_ir.actualizar(irid, ire_det, ire_tipo, ire_per, float(mc_ir), ire_fi,
                                     int(ire_cuotas), modalidad="credito", monto_total=float(ire_monto_total))
                else:
                    ff_ir_str = str(ire_fecha_fin) if ire_tiene_fin else None
                    db_ir.actualizar(irid, ire_det, ire_tipo, ire_per, float(ire_monto_cobro), ire_fi, 0,
                                     modalidad="subscripcion", monto_total=0.0, fecha_fin=ff_ir_str)
                st.session_state["editando_ing_rec_id"] = None
                st.rerun()
            if cancelar_ir:
                st.session_state["editando_ing_rec_id"] = None
                st.rerun()
        else:
            ircol_txt, ircol_edit, ircol_pausa, ircol_cobros, ircol_del = st.columns([5, 0.6, 0.6, 0.7, 0.6])
            with ircol_txt:
                st.markdown(resumen_ir)
            with ircol_edit:
                if st.button("✏️", key=f"edit_ing_rec_{irid}", help="Editar cabecera"):
                    st.session_state["editando_ing_rec_id"] = irid
                    st.session_state["viendo_cobros_id"] = None
                    st.rerun()
            with ircol_pausa:
                lbl_p = "▶️" if not activo_ir else "⏸️"
                if st.button(lbl_p, key=f"pausa_ing_rec_{irid}", help="Activar/Pausar"):
                    db_ir.set_activo(irid, not activo_ir)
                    st.rerun()
            with ircol_cobros:
                ver_c = "🙈 Cobros" if st.session_state["viendo_cobros_id"] == irid else "👁 Cobros"
                if st.button(ver_c, key=f"ver_cobros_{irid}", width="stretch"):
                    st.session_state["viendo_cobros_id"] = (
                        None if st.session_state["viendo_cobros_id"] == irid else irid
                    )
                    st.rerun()
            with ircol_del:
                if st.button("🗑", key=f"del_ing_rec_{irid}", help="Eliminar"):
                    db_ir.eliminar(irid)
                    st.session_state["editando_ing_rec_id"] = None
                    st.session_state["viendo_cobros_id"] = None
                    st.rerun()

            if st.session_state.get("viendo_cobros_id") == irid:
                cobros_ir = db_ir.listar_cobros(irid)
                if "editando_cobro_id" not in st.session_state:
                    st.session_state["editando_cobro_id"] = None
                with st.container():
                    st.markdown("<div style='margin-left:2rem'>", unsafe_allow_html=True)
                    for cobro in cobros_ir:
                        cbid = cobro["id"]
                        estado_cb = cobro["estado"]
                        icon_cb   = "✅" if estado_cb == "cobrado" else "⏳"
                        if st.session_state.get("editando_cobro_id") == cbid:
                            with st.form(key=f"edit_cobro_{cbid}"):
                                cb1, cb2, cb3, cb4, cb5 = st.columns([0.4, 1.5, 1.5, 1.5, 1])
                                with cb1:
                                    st.markdown(f"**#{cobro['numero_cobro']}**")
                                with cb2:
                                    ecb_fecha = st.date_input("Fecha", value=pd.Timestamp(cobro["fecha"]).date(), key=f"ecb_f_{cbid}")
                                with cb3:
                                    ecb_monto = st.number_input("Monto ($)", min_value=1, step=1000, value=int(cobro["monto"]), key=f"ecb_m_{cbid}")
                                with cb4:
                                    ecb_estado = st.selectbox("Estado", ["pendiente", "cobrado"],
                                                              index=0 if estado_cb == "pendiente" else 1, key=f"ecb_e_{cbid}")
                                with cb5:
                                    ok_cb  = st.form_submit_button("✅", width="stretch")
                                    can_cb = st.form_submit_button("✖", width="stretch")
                            if ok_cb:
                                db_ir.actualizar_cobro(cbid, ecb_fecha, float(ecb_monto), ecb_estado)
                                st.session_state["editando_cobro_id"] = None
                                st.rerun()
                            if can_cb:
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
                                st.markdown(f"{icon_cb} {estado_cb}")
                            with cb5:
                                if st.button("✏️", key=f"edit_cobro_{cbid}", help="Editar cobro"):
                                    st.session_state["editando_cobro_id"] = cbid
                                    st.rerun()
                    st.markdown("</div>", unsafe_allow_html=True)
        st.divider()


# ---------------------------------------------------------------------------
# Sub-tab 2: Salidas
# ---------------------------------------------------------------------------

def _render_salidas(ctx: AppContext, db_g: GastosDB, db_r: RecurrentesDB, db_rem: RemuneracionesDB) -> None:
    section_header("Salidas de dinero", icono="📤")
    ic_divider()

    # --- Caja ---
    section_header("Caja", icono="💵")
    caja_actual = config_get("caja")
    st.metric("Saldo actual en caja", fmt_clp(caja_actual))

    modo_caja = st.radio(
        "¿Qué deseas hacer?",
        ["📝 Establecer saldo", "➕ Registrar ingreso", "➖ Registrar egreso"],
        horizontal=True, key="modo_caja",
    )
    if modo_caja == "📝 Establecer saldo":
        col_caja, col_caja_btn = st.columns([2, 1])
        with col_caja:
            nuevo_caja = st.number_input("Nuevo saldo en caja ($)", min_value=0, step=1000,
                                         value=int(caja_actual), help="Reemplaza el saldo actual.")
        with col_caja_btn:
            st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
            if st.button("💾 Guardar", type="primary", width="stretch", key="btn_guardar_caja"):
                config_set("caja", float(nuevo_caja))
                st.success("Saldo de caja actualizado.")
                st.rerun()
    elif modo_caja == "➕ Registrar ingreso":
        with st.form("form_ingreso_caja", clear_on_submit=True):
            col_cin1, col_cin2, col_cin3 = st.columns([3, 2, 1])
            with col_cin1:
                cin_desc = st.text_input("Descripción", placeholder="Ej: Venta en efectivo, retiro del banco…", key="cin_desc")
            with col_cin2:
                cin_monto = st.number_input("Monto a ingresar ($)", min_value=1, step=1000, value=1000, key="cin_monto")
            with col_cin3:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                cin_submit = st.form_submit_button("➕ Ingresar", type="primary", width="stretch")
        if cin_submit:
            nuevo_saldo_cin = caja_actual + float(cin_monto)
            config_set("caja", nuevo_saldo_cin)
            st.success(f"✅ {fmt_clp(cin_monto)} ingresados. Nuevo saldo: {fmt_clp(nuevo_saldo_cin)}.")
            st.rerun()
    else:
        with st.form("form_egreso_caja", clear_on_submit=True):
            col_ceg1, col_ceg2, col_ceg3 = st.columns([3, 2, 1])
            with col_ceg1:
                ceg_desc = st.text_input("Descripción", placeholder="Ej: Pago proveedor, compra insumos…", key="ceg_desc")
            with col_ceg2:
                ceg_monto = st.number_input("Monto a retirar ($)", min_value=1, step=1000, value=1000, key="ceg_monto")
            with col_ceg3:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                ceg_submit = st.form_submit_button("➖ Retirar", type="primary", width="stretch")
        if ceg_submit:
            nuevo_saldo_ceg = caja_actual - float(ceg_monto)
            config_set("caja", nuevo_saldo_ceg)
            if nuevo_saldo_ceg < 0:
                st.warning(f"⚠️ Caja en negativo. Nuevo saldo: {fmt_clp(nuevo_saldo_ceg)}.")
            else:
                st.success(f"✅ {fmt_clp(ceg_monto)} retirados. Nuevo saldo: {fmt_clp(nuevo_saldo_ceg)}.")
            st.rerun()

    ic_divider()
    section_header("Gastos operacionales", icono="💸")
    st.caption("Gastos fijos (arriendo, servicios) y variables (publicidad, materiales, etc.).")
    ic_divider()

    st.markdown("#### Registrar nuevo gasto")
    fg_tipo_sel = st.radio("Tipo de gasto", GastosDB.TIPOS, horizontal=True, key="fg_tipo_radio")
    gasto_es_proj = st.checkbox("📅 Fecha futura — registrar como proyección", key="fg_es_proyeccion")
    with st.form("form_nuevo_gasto", clear_on_submit=True):
        if fg_tipo_sel == "Fijo":
            col_f, col_per, col_d, col_m, col_btn = st.columns([1.3, 1.4, 3, 1.5, 1])
            with col_f:
                nueva_fecha_g = st.date_input("Fecha inicio", value=pd.Timestamp.today().date(), key="fg_fecha",
                                              help="Si es anterior a hoy, se crean todos los registros hasta hoy.")
            with col_per:
                nueva_per_g = st.selectbox("Periodicidad", ["Diario", "Semanal", "Mensual", "Anual"],
                                           index=2, key="fg_periodicidad")
            with col_d:
                nuevo_detalle_g = st.text_input("Detalle", placeholder="Ej: Arriendo, hosting...", key="fg_detalle")
            with col_m:
                nuevo_monto_g = st.number_input("Monto por ocurrencia ($)", min_value=0, step=1000, value=0, key="fg_monto")
            with col_btn:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                agregar_g = st.form_submit_button("➕ Agregar", type="primary", width="stretch")
        else:
            col_f, col_d, col_m, col_btn = st.columns([1.3, 3.5, 1.5, 1])
            with col_f:
                nueva_fecha_g = st.date_input("Fecha", value=pd.Timestamp.today().date(), key="fg_fecha")
            with col_d:
                nuevo_detalle_g = st.text_input("Detalle", placeholder="Ej: Publicidad Meta, materiales...", key="fg_detalle")
            with col_m:
                nuevo_monto_g = st.number_input("Monto ($)", min_value=0, step=1000, value=0, key="fg_monto")
            with col_btn:
                st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
                agregar_g = st.form_submit_button("➕ Agregar", type="primary", width="stretch")
            nueva_per_g = None

    if agregar_g:
        if not nuevo_detalle_g.strip():
            st.warning("Ingresa un detalle para el gasto.")
        elif nuevo_monto_g <= 0:
            st.warning("El monto debe ser mayor a 0.")
        elif fg_tipo_sel == "Fijo":
            fg_inicio   = pd.Timestamp(nueva_fecha_g)
            fg_hoy      = pd.Timestamp.today().normalize()
            fg_delta_s  = {"Diario": pd.Timedelta(days=1), "Semanal": pd.Timedelta(weeks=1)}
            fg_cur      = fg_inicio
            fg_count    = 0
            while fg_cur <= fg_hoy:
                db_g.agregar(fg_cur.date(), nuevo_detalle_g, float(nuevo_monto_g), "Fijo")
                fg_count += 1
                if nueva_per_g == "Mensual":
                    fg_cur = fg_cur + _rdelta(months=1)
                elif nueva_per_g == "Anual":
                    fg_cur = fg_cur + _rdelta(years=1)
                elif nueva_per_g in fg_delta_s:
                    fg_cur = fg_cur + fg_delta_s[nueva_per_g]
                else:
                    break
            st.success(f"✅ {fg_count} registro(s) de **{nuevo_detalle_g}** creados.")
            st.rerun()
        else:
            try:
                db_g.agregar(nueva_fecha_g, nuevo_detalle_g, float(nuevo_monto_g), "Variable",
                             es_proyeccion=gasto_es_proj)
                st.rerun()
            except ValueError as e:
                if str(e) == "fecha_futura":
                    st.warning(
                        "⚠️ La fecha es futura. "
                        "Marcá la casilla 'Fecha futura — registrar como proyección' e intentá de nuevo."
                    )
                else:
                    raise

    ic_divider()
    section_header("Importar compras desde Mercado Libre", icono="🛒")
    with st.expander("📥 Subir reporte de compras (.csv)", expanded=False):
        st.caption("Sube el reporte de compras exportado desde tu cuenta de Mercado Libre. Separador: `;`.")
        ml_upload = st.file_uploader("Reporte de compras (CSV)", type=["csv"],
                                     key="ml_compras_upload", label_visibility="collapsed")
        if ml_upload is not None:
            try:
                df_ml = parsear_reporte_ml(ml_upload)
                refs_exist = db_g.refs_externas_existentes()
                df_nuevas, df_dup = filtrar_nuevos_ml(df_ml, refs_exist)
                if not df_dup.empty:
                    st.info(f"ℹ️ {len(df_dup)} fila(s) ya importadas serán omitidas.")
                if df_nuevas.empty:
                    st.success("✅ Todas las compras ya fueron importadas.")
                else:
                    st.markdown(f"**{len(df_nuevas)} compra(s) nuevas** · Total: **{fmt_clp(df_nuevas['_monto'].sum())}**")
                    st.dataframe(
                        df_nuevas[["_fecha", "Producto", "_precio_total", "_envio", "_monto"]].rename(columns={
                            "_fecha": "Fecha", "_precio_total": "Precio total",
                            "_envio": "Envío", "_monto": "Total",
                        }).style.format({
                            "Precio total": lambda v: fmt_clp(v),
                            "Envío": lambda v: fmt_clp(v),
                            "Total": lambda v: fmt_clp(v),
                        }),
                        hide_index=True, use_container_width=True,
                    )
                    if st.button(f"✅ Importar {len(df_nuevas)} gasto(s)", type="primary", key="btn_importar_ml"):
                        n_imp = db_g.agregar_muchos(df_a_registros_gasto(df_nuevas))
                        st.success(f"✅ {n_imp} gastos importados.")
                        st.rerun()
            except ErrorFormatoML as exc:
                st.error(f"Formato inválido: {exc}")
            except Exception as exc:
                st.error(f"Error al procesar el archivo: {exc}")

    ic_divider()
    if "editando_gasto_id" not in st.session_state:
        st.session_state["editando_gasto_id"] = None

    gf_ini_str = str(st.session_state.get("gf_inicio", "")) or None
    gf_fin_str = str(st.session_state.get("gf_fin", "")) or None
    fi_label   = str(st.session_state.get("gf_inicio", ""))
    ff_label   = str(st.session_state.get("gf_fin", ""))
    st.caption(f"📅 Mostrando gastos del período **{fi_label}** al **{ff_label}** · Cambia el rango en el panel lateral")

    for tipo_label, icono_tipo in [("Fijo", "🔒"), ("Variable", "🔀")]:
        gastos_tipo = db_g.listar_por_tipo(tipo_label, gf_ini_str, gf_fin_str)
        total_tipo  = sum(g["monto"] for g in gastos_tipo)
        section_header(f"Gastos {tipo_label.lower()}s — {fmt_clp(total_tipo)}", icono=icono_tipo)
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
                            e_fecha = st.date_input("Fecha", value=pd.Timestamp(g["fecha"]).date(), key=f"ef_{gid}")
                        with ec2:
                            e_tipo = st.selectbox("Tipo", GastosDB.TIPOS,
                                                  index=GastosDB.TIPOS.index(g.get("tipo", "Variable")),
                                                  key=f"et_{gid}")
                        with ec3:
                            e_detalle = st.text_input("Detalle", value=g["detalle"], key=f"ed_{gid}")
                        with ec4:
                            e_monto = st.number_input("Monto ($)", min_value=1, step=1000,
                                                      value=int(g["monto"]), key=f"em_{gid}")
                        with ec5:
                            guardar_g = st.form_submit_button("✅", help="Guardar", width="stretch")
                        with ec6:
                            cancelar_g = st.form_submit_button("✖", help="Cancelar", width="stretch")
                    if guardar_g:
                        if e_detalle.strip() and e_monto > 0:
                            db_g.actualizar(gid, e_fecha, e_detalle, float(e_monto), e_tipo)
                            st.session_state["editando_gasto_id"] = None
                            st.rerun()
                    if cancelar_g:
                        st.session_state["editando_gasto_id"] = None
                        st.rerun()
                else:
                    col_fecha, col_detalle, col_monto, col_edit, col_del = st.columns([1.5, 4, 1.5, 0.6, 0.6])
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
                            db_g.eliminar(gid)
                            st.session_state["editando_gasto_id"] = None
                            st.rerun()
        ic_divider()

    total_gastos_punt   = db_g.total(gf_ini_str, gf_fin_str)
    total_fijos         = db_g.total_por_tipo("Fijo",     gf_ini_str, gf_fin_str)
    total_variables     = db_g.total_por_tipo("Variable", gf_ini_str, gf_fin_str)
    total_recurrentes_p = db_r.total_pagado(gf_ini_str, gf_fin_str)
    total_gastos        = total_gastos_punt + total_recurrentes_p
    caja_guardada       = config_get("caja")

    section_header("Resumen de gastos", icono="🏦")
    ck1, ck2, ck3, ck4, ck5 = st.columns(5)
    with ck1:
        kpi_card("💵", "Caja", fmt_clp(caja_guardada), color_acento=COLORES["ok"])
    with ck2:
        kpi_card("🔒", "Gastos fijos", fmt_clp(total_fijos), color_acento=COLORES["advertencia"])
    with ck3:
        kpi_card("🔀", "Gastos variables", fmt_clp(total_variables), color_acento=COLORES["advertencia"])
    with ck4:
        kpi_card("🔁", "Suscripciones pagadas", fmt_clp(total_recurrentes_p), color_acento=COLORES["secundario"])
    with ck5:
        kpi_card("💸", "Total salidas", fmt_clp(total_gastos), color_acento=COLORES["primario"])

    gastos_all = db_g.listar()
    cuotas_all = db_r.cuotas_como_lista()
    if gastos_all or cuotas_all:
        ic_divider()
        section_header("Gastos en el tiempo", icono="📈")
        rows_chart: list[dict] = []
        for g in gastos_all:
            rows_chart.append({"fecha": g["fecha"], "monto": g["monto"], "origen": "Puntual"})
        for c in cuotas_all:
            if c.get("estado") == "pagado":
                rows_chart.append({"fecha": c["fecha"], "monto": c["monto"], "origen": "Recurrente"})
        if rows_chart:
            df_gastos_t = pd.DataFrame(rows_chart)
            df_gastos_t["fecha"] = pd.to_datetime(df_gastos_t["fecha"])
            gf_ini_g = _rango_fi()
            gf_fin_g = _rango_ff()
            mask_g = (df_gastos_t["fecha"] >= gf_ini_g) & (df_gastos_t["fecha"] <= gf_fin_g)
            df_gastos_t = df_gastos_t[mask_g]
            if not df_gastos_t.empty:
                gran_g = st.session_state.get("gf_gran", "ME")
                df_gastos_agg = (
                    df_gastos_t.groupby(pd.Grouper(key="fecha", freq=gran_g))["monto"]
                    .sum().reset_index()
                )
                df_gastos_agg = df_gastos_agg[df_gastos_agg["monto"] > 0]
                if not df_gastos_agg.empty:
                    st.altair_chart(
                        grafico_barras(df_gastos_agg, x="fecha", y="monto", titulo="Gastos por período",
                                       x_tipo="T", x_titulo="Período", y_titulo="Monto ($)",
                                       x_formato="%d/%m/%y", y_formato="~s", color=COLORES["primario"]),
                        width="stretch",
                    )
            else:
                st.info("No hay gastos en el rango de fechas seleccionado.")
        ic_divider()
        df_export_g = pd.concat(
            [pd.DataFrame(gastos_all),
             pd.DataFrame(cuotas_all).rename(columns={"estado": "estado_cuota"})[
                 ["fecha", "detalle", "tipo", "monto", "estado_cuota"]]
             if cuotas_all else pd.DataFrame()],
            ignore_index=True,
        )
        boton_descarga_csv(df_export_g, "gastos.csv", "⬇️ Descargar todos los gastos")

    ic_divider()
    section_header("Suscripciones y créditos", icono="🔁")
    st.caption("Subscripciones y cuotas. Se generan cuotas individuales que puedes editar.")
    db_r.sincronizar_subscripciones()
    ic_divider()
    _render_recurrentes_gastos(db_r)

    ic_divider()
    section_header("Remuneraciones", icono="👥")
    st.caption("Registra sueldos, bonos, honorarios y comisiones del equipo.")
    ic_divider()
    _render_remuneraciones(ctx, db_rem)

    ic_divider()
    section_header("Insumos de embalaje", icono="📦")
    st.caption("Bolsas, cajas, sobres y otros materiales. Lleva el control de stock.")
    ic_divider()
    render_insumos()


def _render_recurrentes_gastos(db_r: RecurrentesDB) -> None:
    st.markdown("#### Registrar recurrencia")

    r_modalidad = st.radio(
        "Modalidad", RecurrentesDB.MODALIDADES, horizontal=True, key="rr_mod",
        format_func=lambda m: "💳 Crédito / Cuotas" if m == "credito" else "🔄 Subscripción",
    )

    if r_modalidad == "credito":
        with st.form("form_nueva_recurrencia_credito", clear_on_submit=True):
            rc1, rc2 = st.columns([3, 1.2])
            with rc1:
                r_detalle = st.text_input("Detalle", placeholder="Ej: Cuotas préstamo...", key="rr_detalle_c")
            with rc2:
                r_tipo = st.selectbox("Tipo", GastosDB.TIPOS, key="rr_tipo_c")
            rc3, rc4, rc5 = st.columns([1.5, 1.5, 1.5])
            with rc3:
                r_fecha_ini = st.date_input("Fecha primera cuota", value=pd.Timestamp.today().date(), key="rr_fi_c")
            with rc4:
                r_periodicidad = st.selectbox("Periodicidad", RecurrentesDB.PERIODICIDADES, key="rr_per_c")
            with rc5:
                r_monto_total = st.number_input("Monto total ($)", min_value=0, step=1000, value=0, key="rr_total_c")
            rc_t1, rc_t2 = st.columns([3, 2])
            with rc_t1:
                st.caption("Opción A: define cuotas → calcula monto/cuota. Opción B: define monto → calcula cuotas.")
            with rc_t2:
                r_tasa = st.number_input(
                    "Tasa interés mensual (%)", min_value=0.0, max_value=30.0, value=0.0, step=0.01,
                    format="%.2f", key="rr_tasa_c",
                    help="Con tasa > 0 se aplica amortización francesa.",
                )
            rc6, rc7 = st.columns(2)
            with rc6:
                r_cuotas = st.number_input("Cantidad de cuotas (0 = calcular)", min_value=0, max_value=600,
                                           value=0, key="rr_cuotas_c")
            with rc7:
                r_monto_cuota = st.number_input("Monto por cuota (0 = calcular)", min_value=0, step=1000,
                                                value=0, key="rr_montocuota_c")
            agregar_r = st.form_submit_button("➕ Crear crédito", type="primary", width="stretch")

        if agregar_r:
            if not r_detalle.strip():
                st.warning("Ingresa un detalle.")
            elif r_monto_total <= 0:
                st.warning("El monto total debe ser mayor a 0.")
            elif r_cuotas <= 0 and r_monto_cuota <= 0 and r_tasa == 0:
                st.warning("Define la cantidad de cuotas o el monto por cuota.")
            else:
                if r_tasa > 0:
                    n_cuotas = int(r_cuotas) if r_cuotas > 0 else (
                        math.ceil(r_monto_total / r_monto_cuota) if r_monto_cuota > 0 else 0
                    )
                    if n_cuotas <= 0:
                        st.warning("Con tasa de interés debes definir la cantidad de cuotas.")
                    else:
                        tabla = calcular_amortizacion(float(r_monto_total), float(r_tasa), n_cuotas)
                        m_cuota = tabla[0]["cuota"]
                        db_r.agregar(r_detalle, r_tipo, r_periodicidad, m_cuota, r_fecha_ini, n_cuotas,
                                     modalidad="credito", monto_total=float(r_monto_total), tasa_interes=float(r_tasa))
                        total_pagar = sum(c["cuota"] for c in tabla)
                        st.success(
                            f"✅ '{r_detalle}': {n_cuotas} cuotas "
                            f"(primera: {fmt_clp(m_cuota)} · total: {fmt_clp(total_pagar)} · "
                            f"intereses: {fmt_clp(total_pagar - r_monto_total)})"
                        )
                        st.rerun()
                else:
                    if r_cuotas > 0:
                        n_cuotas = int(r_cuotas)
                        m_cuota  = r_monto_total / n_cuotas
                    else:
                        m_cuota  = float(r_monto_cuota)
                        n_cuotas = math.ceil(r_monto_total / m_cuota)
                    db_r.agregar(r_detalle, r_tipo, r_periodicidad, m_cuota, r_fecha_ini, n_cuotas,
                                 modalidad="credito", monto_total=float(r_monto_total))
                    st.success(f"✅ '{r_detalle}': {n_cuotas} cuotas de {fmt_clp(m_cuota)}")
                    st.rerun()
    else:
        with st.form("form_nueva_recurrencia_sub", clear_on_submit=True):
            rs1, rs2 = st.columns([3, 1.2])
            with rs1:
                r_detalle = st.text_input("Detalle", placeholder="Ej: Canva Pro, Netflix, hosting...", key="rr_detalle_s")
            with rs2:
                r_tipo = st.selectbox("Tipo", GastosDB.TIPOS, key="rr_tipo_s")
            rs3, rs4, rs5 = st.columns([1.5, 1.5, 1.5])
            with rs3:
                r_fecha_ini = st.date_input("Fecha primer cobro", value=pd.Timestamp.today().date(), key="rr_fi_s")
            with rs4:
                r_periodicidad = st.selectbox("Periodicidad", RecurrentesDB.PERIODICIDADES, key="rr_per_s")
            with rs5:
                r_monto_sub = st.number_input("Monto del cobro ($)", min_value=0, step=1000, value=0, key="rr_monto_s")
            r_tiene_fin = st.checkbox("Tiene fecha de término", value=False, key="rr_has_fin")
            if r_tiene_fin:
                r_fecha_fin = st.date_input("Fecha de término", value=pd.Timestamp.today().date(), key="rr_ffin_s")
            else:
                r_fecha_fin = None
            agregar_r = st.form_submit_button("➕ Crear subscripción", type="primary", width="stretch")

        if agregar_r:
            if not r_detalle.strip():
                st.warning("Ingresa un detalle.")
            elif r_monto_sub <= 0:
                st.warning("El monto del cobro debe ser mayor a 0.")
            else:
                rid_new = db_r.agregar(r_detalle, r_tipo, r_periodicidad, float(r_monto_sub), r_fecha_ini, 1,
                                       modalidad="subscripcion", fecha_fin=r_fecha_fin)
                cobros_gen = len(db_r.listar_cuotas(rid_new))
                st.success(f"✅ '{r_detalle}': {cobros_gen} cobros generados.")
                st.rerun()

    ic_divider()
    recurrentes = db_r.listar()
    if not recurrentes:
        empty_state("🔁", "Sin gastos recurrentes",
                    "Agrega subscripciones o cuotas usando el formulario de arriba.")
        return

    if "editando_rec_id" not in st.session_state:
        st.session_state["editando_rec_id"] = None
    if "viendo_cuotas_id" not in st.session_state:
        st.session_state["viendo_cuotas_id"] = None

    total_proyectado = db_r.total_proyectado()
    total_pagado     = db_r.total_pagado()
    rk1, rk2, rk3 = st.columns(3)
    with rk1:
        kpi_card("✅", "Total pagado", fmt_clp(total_pagado), color_acento=COLORES["ok"])
    with rk2:
        kpi_card("📅", "Proyectado (todas las cuotas)", fmt_clp(total_proyectado), color_acento=COLORES["advertencia"])
    with rk3:
        kpi_card("⏳", "Pendiente por pagar", fmt_clp(total_proyectado - total_pagado), color_acento=COLORES["primario"])
    ic_divider()

    for rec in recurrentes:
        rid       = rec["id"]
        activo    = bool(rec["activo"])
        modalidad_r = rec.get("modalidad", "credito")
        pct       = (rec["cuotas_pagadas"] / rec["cuotas_totales"] * 100
                     if rec["cuotas_totales"] > 0 else 0)
        icono_e   = "🟢" if activo else "⏸️"
        if modalidad_r == "subscripcion":
            fecha_fin_r = rec.get("fecha_fin")
            fin_txt     = f" → {fecha_fin_r}" if fecha_fin_r else " → indefinida"
            resumen     = (
                f"{icono_e} 🔄 **{rec['detalle']}** — subscripción {rec['periodicidad']} · "
                f"{rec['tipo']} · {fmt_clp(rec['monto_base'])}/cobro · "
                f"cobros {rec['cuotas_pagadas']}/{rec['cuotas_totales']}{fin_txt}"
            )
        else:
            mt       = rec.get("monto_total", 0) or 0
            total_txt = f" · total {fmt_clp(mt)}" if mt > 0 else ""
            tasa_r   = float(rec.get("tasa_interes", 0) or 0)
            tasa_txt = f" · tasa {tasa_r:.2f}%/mes" if tasa_r > 0 else ""
            resumen  = (
                f"{icono_e} 💳 **{rec['detalle']}** — crédito {rec['periodicidad']} · "
                f"{rec['tipo']} · {fmt_clp(rec['monto_base'])}/cuota · "
                f"cuota {rec['cuotas_pagadas']}/{rec['cuotas_totales']} ({pct:.0f}%){total_txt}{tasa_txt}"
            )

        if st.session_state["editando_rec_id"] == rid:
            mod_actual = rec.get("modalidad", "credito")
            with st.form(key=f"edit_rec_{rid}"):
                re1, re2 = st.columns([3, 1.2])
                with re1:
                    re_det = st.text_input("Detalle", value=rec["detalle"], key=f"re_det_{rid}")
                with re2:
                    re_tipo = st.selectbox("Tipo", GastosDB.TIPOS,
                                           index=GastosDB.TIPOS.index(rec.get("tipo", "Fijo")),
                                           key=f"re_tipo_{rid}")
                re_c1, re_c2 = st.columns(2)
                with re_c1:
                    re_fi = st.date_input(
                        "Primera cuota" if mod_actual == "credito" else "Primer cobro",
                        value=pd.Timestamp(rec["fecha_inicio"]).date(), key=f"re_fi_{rid}",
                    )
                with re_c2:
                    re_per = st.selectbox("Periodicidad", RecurrentesDB.PERIODICIDADES,
                                          index=RecurrentesDB.PERIODICIDADES.index(rec["periodicidad"]),
                                          key=f"re_per_{rid}")
                if mod_actual == "credito":
                    re_m1, re_m2, re_m3 = st.columns(3)
                    with re_m1:
                        re_monto_total = st.number_input(
                            "Monto total ($)", min_value=1, step=1000,
                            value=int(rec.get("monto_total", 0) or rec["monto_base"] * rec["cuotas_totales"]),
                            key=f"re_mt_{rid}",
                        )
                    with re_m2:
                        re_cuotas = st.number_input("Cuotas totales", min_value=1, max_value=600,
                                                    value=int(rec["cuotas_totales"]), key=f"re_cuotas_{rid}")
                    with re_m3:
                        mc_val = re_monto_total / re_cuotas if re_cuotas > 0 else 0
                        st.metric("Monto/cuota", fmt_clp(int(mc_val)))
                else:
                    re_s1, re_s2 = st.columns(2)
                    with re_s1:
                        re_monto_cobro = st.number_input("Monto cobro ($)", min_value=1, step=1000,
                                                         value=int(rec["monto_base"]), key=f"re_mc_{rid}")
                    with re_s2:
                        ff_actual = rec.get("fecha_fin")
                        re_tiene_fin = st.checkbox("Tiene fecha de término",
                                                   value=ff_actual is not None, key=f"re_tfin_{rid}")
                    if re_tiene_fin:
                        ff_val = pd.Timestamp(ff_actual).date() if ff_actual else pd.Timestamp.today().date()
                        re_fecha_fin = st.date_input("Fecha de término", value=ff_val, key=f"re_ff_{rid}")
                rb1, rb2 = st.columns(2)
                with rb1:
                    guardar_rec = st.form_submit_button("✅ Guardar", width="stretch")
                with rb2:
                    cancelar_rec = st.form_submit_button("✖ Cancelar", width="stretch")
            if guardar_rec and re_det.strip():
                if mod_actual == "credito":
                    mc_calc = int(math.ceil(re_monto_total / re_cuotas)) if re_cuotas > 0 else 0
                    db_r.actualizar(rid, re_det, re_tipo, re_per, float(mc_calc), re_fi,
                                    int(re_cuotas), modalidad="credito", monto_total=float(re_monto_total))
                else:
                    ff_str = str(re_fecha_fin) if re_tiene_fin else None
                    db_r.actualizar(rid, re_det, re_tipo, re_per, float(re_monto_cobro), re_fi, 0,
                                    modalidad="subscripcion", monto_total=0.0, fecha_fin=ff_str)
                st.session_state["editando_rec_id"] = None
                st.rerun()
            if cancelar_rec:
                st.session_state["editando_rec_id"] = None
                st.rerun()
        else:
            rcol_txt, rcol_edit, rcol_pausa, rcol_cuotas, rcol_del = st.columns([5, 0.6, 0.6, 0.7, 0.6])
            with rcol_txt:
                st.markdown(resumen)
            with rcol_edit:
                if st.button("✏️", key=f"edit_rec_{rid}", help="Editar cabecera"):
                    st.session_state["editando_rec_id"] = rid
                    st.session_state["viendo_cuotas_id"] = None
                    st.rerun()
            with rcol_pausa:
                lbl_pausa = "▶️" if not activo else "⏸️"
                if st.button(lbl_pausa, key=f"pausa_rec_{rid}", help="Activar/Pausar"):
                    db_r.set_activo(rid, not activo)
                    st.rerun()
            with rcol_cuotas:
                ver_lbl = "🙈 Cuotas" if st.session_state["viendo_cuotas_id"] == rid else "👁 Cuotas"
                if st.button(ver_lbl, key=f"ver_cuotas_{rid}", width="stretch"):
                    st.session_state["viendo_cuotas_id"] = (
                        None if st.session_state["viendo_cuotas_id"] == rid else rid
                    )
                    st.rerun()
            with rcol_del:
                if st.button("🗑", key=f"del_rec_{rid}", help="Eliminar recurrencia y cuotas"):
                    db_r.eliminar(rid)
                    st.session_state["editando_rec_id"] = None
                    st.session_state["viendo_cuotas_id"] = None
                    st.rerun()

            if st.session_state.get("viendo_cuotas_id") == rid:
                cuotas = db_r.listar_cuotas(rid)
                if "editando_cuota_id" not in st.session_state:
                    st.session_state["editando_cuota_id"] = None

                tasa_viendo = float(rec.get("tasa_interes", 0) or 0)
                mt_viendo   = float(rec.get("monto_total",  0) or 0)
                if tasa_viendo > 0 and mt_viendo > 0:
                    with st.expander("📊 Tabla de amortización", expanded=False):
                        tabla_ui = calcular_amortizacion(mt_viendo, tasa_viendo, rec["cuotas_totales"])
                        df_amort = pd.DataFrame(tabla_ui)
                        total_int_ui = df_amort["interes"].sum()
                        total_pag_ui = df_amort["cuota"].sum()
                        ac1, ac2, ac3 = st.columns(3)
                        with ac1:
                            kpi_card("💰", "Capital", fmt_clp(mt_viendo), color_acento=COLORES["secundario"])
                        with ac2:
                            kpi_card("📈", "Total intereses", fmt_clp(total_int_ui), color_acento=COLORES["advertencia"])
                        with ac3:
                            kpi_card("💸", "Total a pagar", fmt_clp(total_pag_ui), color_acento=COLORES["primario"])
                        st.dataframe(
                            df_amort.style.format({
                                "cuota": lambda v: fmt_clp(v), "capital": lambda v: fmt_clp(v),
                                "interes": lambda v: fmt_clp(v), "saldo": lambda v: fmt_clp(v),
                            }),
                            column_config={
                                "numero":  st.column_config.NumberColumn("N°"),
                                "cuota":   st.column_config.TextColumn("Cuota"),
                                "capital": st.column_config.TextColumn("Capital"),
                                "interes": st.column_config.TextColumn("Interés"),
                                "saldo":   st.column_config.TextColumn("Saldo"),
                            },
                            hide_index=True, width="stretch",
                        )

                with st.container():
                    st.markdown("<div style='margin-left:2rem'>", unsafe_allow_html=True)
                    for cuota in cuotas:
                        cid     = cuota["id"]
                        estado_c = cuota["estado"]
                        icon_c   = "✅" if estado_c == "pagado" else "⏳"
                        if st.session_state.get("editando_cuota_id") == cid:
                            with st.form(key=f"edit_cuota_{cid}"):
                                cc1, cc2, cc3, cc4, cc5 = st.columns([0.4, 1.5, 1.5, 1.5, 1])
                                with cc1:
                                    st.markdown(f"**#{cuota['numero_cuota']}**")
                                with cc2:
                                    ec_fecha = st.date_input("Fecha", value=pd.Timestamp(cuota["fecha"]).date(), key=f"ec_f_{cid}")
                                with cc3:
                                    ec_monto = st.number_input("Monto ($)", min_value=1, step=1000,
                                                               value=int(cuota["monto"]), key=f"ec_m_{cid}")
                                with cc4:
                                    ec_estado = st.selectbox("Estado", ["pendiente", "pagado"],
                                                             index=0 if estado_c == "pendiente" else 1, key=f"ec_e_{cid}")
                                with cc5:
                                    ok_c  = st.form_submit_button("✅", width="stretch")
                                    can_c = st.form_submit_button("✖", width="stretch")
                            if ok_c:
                                db_r.actualizar_cuota(cid, ec_fecha, float(ec_monto), ec_estado)
                                st.session_state["editando_cuota_id"] = None
                                st.rerun()
                            if can_c:
                                st.session_state["editando_cuota_id"] = None
                                st.rerun()
                        else:
                            cc1, cc2, cc3, cc4, cc5 = st.columns([0.5, 1.5, 2, 1.5, 0.6])
                            with cc1:
                                st.caption(f"#{cuota['numero_cuota']}")
                            with cc2:
                                st.caption(str(cuota["fecha"]))
                            with cc3:
                                st.markdown(f"`{fmt_clp(cuota['monto'])}`")
                            with cc4:
                                st.markdown(f"{icon_c} {estado_c}")
                            with cc5:
                                if st.button("✏️", key=f"edit_cuota_{cid}", help="Editar cuota"):
                                    st.session_state["editando_cuota_id"] = cid
                                    st.rerun()
                    st.markdown("</div>", unsafe_allow_html=True)
        st.divider()


def _render_remuneraciones(ctx: AppContext, db_rem: RemuneracionesDB) -> None:
    st.markdown("#### Registrar remuneración")
    with st.form("form_nueva_rem", clear_on_submit=True):
        rem_c1, rem_c2, rem_c3, rem_c4, rem_c5, rem_c6, rem_cbtn = st.columns([1.2, 2, 1.5, 1.5, 0.9, 1.4, 1])
        with rem_c1:
            rem_fecha = st.date_input("Fecha", value=pd.Timestamp.today().date(), key="rem_fecha")
        with rem_c2:
            rem_nombre = st.text_input("Nombre", placeholder="Ej: María García", key="rem_nombre")
        with rem_c3:
            rem_rol = st.text_input("Rol", placeholder="Ej: Vendedor, Dev", key="rem_rol")
        with rem_c4:
            rem_tipo = st.selectbox("Tipo", RemuneracionesDB.TIPOS, key="rem_tipo")
        with rem_c5:
            rem_pct = st.number_input("% ventas", min_value=0.0, max_value=100.0, step=0.5, value=0.0,
                                      key="rem_pct", help="Solo para tipo Comisión.")
        with rem_c6:
            rem_monto = st.number_input("Monto ($)", min_value=0, step=10000, value=0, key="rem_monto")
        with rem_cbtn:
            st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
            rem_submit = st.form_submit_button("➕ Agregar", type="primary", width="stretch")

    if rem_submit:
        if not rem_nombre.strip():
            st.warning("Ingresa el nombre de la persona.")
        else:
            monto_final = float(rem_monto)
            pct_final   = float(rem_pct)
            if rem_tipo == "Comisión" and pct_final > 0 and monto_final <= 0:
                ventas_base = 0.0
                if ctx.df_ventas is not None:
                    gf_i = _rango_fi()
                    gf_f = _rango_ff()
                    dv_c = kv.filtrar_por_fechas(ctx.df_ventas, gf_i, gf_f)
                    if not dv_c.empty:
                        ventas_base = float(kv.calcular_kpis_globales(dv_c).get("total_ingresos", 0))
                monto_final = calcular_comision_ventas(ventas_base, pct_final)
            if monto_final <= 0:
                st.warning("El monto debe ser mayor a 0.")
            else:
                db_rem.agregar(rem_fecha, rem_nombre, rem_rol, rem_tipo, monto_final, pct_comision=pct_final)
                st.rerun()

    ic_divider()
    rem_ini = str(st.session_state.get("gf_inicio", "")) or None
    rem_fin = str(st.session_state.get("gf_fin",    "")) or None
    rem_total     = db_rem.total(rem_ini, rem_fin)
    rem_sueldo    = db_rem.total_por_tipo("Sueldo",    rem_ini, rem_fin)
    rem_bono      = db_rem.total_por_tipo("Bono",      rem_ini, rem_fin)
    rem_honorario = db_rem.total_por_tipo("Honorario", rem_ini, rem_fin)
    rem_comision  = db_rem.total_por_tipo("Comisión",  rem_ini, rem_fin)

    rk1, rk2, rk3, rk4, rk5 = st.columns(5)
    with rk1:
        kpi_card("💼", "Sueldos", fmt_clp(rem_sueldo), color_acento=COLORES["secundario"])
    with rk2:
        kpi_card("🎁", "Bonos", fmt_clp(rem_bono), color_acento=COLORES["acento"])
    with rk3:
        kpi_card("🧾", "Honorarios", fmt_clp(rem_honorario), color_acento=COLORES["secundario"])
    with rk4:
        kpi_card("📊", "Comisiones", fmt_clp(rem_comision), color_acento=COLORES["acento"])
    with rk5:
        kpi_card("👥", "Total nómina", fmt_clp(rem_total), color_acento=COLORES["primario"])

    ic_divider()
    if "editando_rem_id" not in st.session_state:
        st.session_state["editando_rem_id"] = None

    section_header("Detalle de remuneraciones", icono="📋")
    st.caption(f"📅 Período: **{rem_ini or '—'}** al **{rem_fin or '—'}**")
    remuneraciones_lista = db_rem.listar(rem_ini, rem_fin)

    if not remuneraciones_lista:
        empty_state("👥", "Sin remuneraciones registradas",
                    "Agrega sueldos y honorarios con el formulario de arriba.")
        return

    for rem in remuneraciones_lista:
        rid = rem["id"]
        if st.session_state["editando_rem_id"] == rid:
            with st.form(key=f"edit_rem_{rid}"):
                er1, er2, er3, er4, er5, er6, er7, er8 = st.columns([1.2, 2, 1.5, 1.5, 0.9, 1.4, 0.7, 0.7])
                with er1:
                    er_fecha = st.date_input("Fecha", value=pd.Timestamp(rem["fecha"]).date(), key=f"erf_{rid}")
                with er2:
                    er_nombre = st.text_input("Nombre", value=rem["nombre"], key=f"ern_{rid}")
                with er3:
                    er_rol = st.text_input("Rol", value=rem["rol"], key=f"err_{rid}")
                with er4:
                    er_tipo = st.selectbox("Tipo", RemuneracionesDB.TIPOS,
                                           index=RemuneracionesDB.TIPOS.index(rem["tipo"])
                                           if rem["tipo"] in RemuneracionesDB.TIPOS else 0,
                                           key=f"ert_{rid}")
                with er5:
                    er_pct = st.number_input("% ventas", min_value=0.0, max_value=100.0, step=0.5,
                                             value=float(rem.get("pct_comision", 0)), key=f"erp_{rid}")
                with er6:
                    er_monto = st.number_input("Monto ($)", min_value=1, step=10000,
                                               value=int(rem["monto"]), key=f"erm_{rid}")
                with er7:
                    guardar_rem = st.form_submit_button("✅", help="Guardar", width="stretch")
                with er8:
                    cancelar_rem = st.form_submit_button("✖", help="Cancelar", width="stretch")
            if guardar_rem:
                if er_nombre.strip() and er_monto > 0:
                    db_rem.actualizar(rid, er_fecha, er_nombre, er_rol, er_tipo,
                                      float(er_monto), pct_comision=float(er_pct))
                    st.session_state["editando_rem_id"] = None
                    st.rerun()
            if cancelar_rem:
                st.session_state["editando_rem_id"] = None
                st.rerun()
        else:
            rl_f, rl_n, rl_r, rl_t, rl_m, rl_e, rl_x = st.columns([1.2, 2, 1.5, 1.5, 1.5, 0.6, 0.6])
            with rl_f:
                st.caption(str(rem["fecha"]))
            with rl_n:
                st.markdown(f"**{rem['nombre']}**")
            with rl_r:
                st.caption(rem["rol"] or "—")
            with rl_t:
                st.caption(rem["tipo"])
            with rl_m:
                pct_label = f" ({rem['pct_comision']:.1f}%)" if rem.get("pct_comision", 0) > 0 else ""
                st.markdown(f"`{fmt_clp(rem['monto'])}`{pct_label}")
            with rl_e:
                if st.button("✏️", key=f"edit_rem_{rid}", help="Editar"):
                    st.session_state["editando_rem_id"] = rid
                    st.rerun()
            with rl_x:
                if st.button("🗑", key=f"del_rem_{rid}", help="Eliminar"):
                    db_rem.eliminar(rid)
                    st.session_state["editando_rem_id"] = None
                    st.rerun()

    ic_divider()
    boton_descarga_csv(pd.DataFrame(remuneraciones_lista), "remuneraciones.csv", "⬇️ Descargar remuneraciones")
