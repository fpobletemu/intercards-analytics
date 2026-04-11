"""
resumen.py
==========
Panel consolidado de salud financiera de Intercards.
Integra ventas, inventario, gastos e inversiones en una sola vista ejecutiva.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import altair as alt

from modules import kpis_ventas as kv
from modules import kpis_inventario as ki
from modules.database import GastosDB, InversionesDB, ActivosDB, RecurrentesDB, IngresosDB, IngresosRecurrentesDB, config_get
from modules.utils import (
    COLORES,
    fmt_clp,
    fmt_num,
    fmt_pct,
    grafico_barras,
    grafico_dona,
    grafico_linea,
    ic_divider,
    kpi_card,
    section_header,
)


# ---------------------------------------------------------------------------
# Helpers privados
# ---------------------------------------------------------------------------

def _kpis_periodo(df: pd.DataFrame, dias: int) -> tuple[dict, dict]:
    """KPIs de los últimos N días y del período anterior de igual duración."""
    hoy = pd.Timestamp.today().normalize()
    ini = hoy - pd.Timedelta(days=dias - 1)
    ini_ant = ini - pd.Timedelta(days=dias)
    fin_ant = ini - pd.Timedelta(days=1)
    df_act = kv.filtrar_por_fechas(df, ini, hoy)
    df_ant = kv.filtrar_por_fechas(df, ini_ant, fin_ant)
    return kv.calcular_kpis_globales(df_act), kv.calcular_kpis_globales(df_ant)


def _kpis_rango(df: pd.DataFrame, ini: pd.Timestamp, fin: pd.Timestamp) -> tuple[dict, dict]:
    """KPIs del rango explícito y del período anterior de igual duración."""
    dias = max((fin.normalize() - ini.normalize()).days + 1, 1)
    ini_ant = ini - pd.Timedelta(days=dias)
    fin_ant = ini - pd.Timedelta(days=1)
    df_act = kv.filtrar_por_fechas(df, ini, fin)
    df_ant = kv.filtrar_por_fechas(df, ini_ant, fin_ant)
    return kv.calcular_kpis_globales(df_act), kv.calcular_kpis_globales(df_ant)


def _delta_pct(actual: float, anterior: float) -> float | None:
    return (actual - anterior) / anterior * 100 if anterior else None


def _delta_label(pct: float | None) -> tuple[str, bool | None]:
    """(label_str, is_positive)"""
    if pct is None:
        return "sin datos prev.", None
    signo = "▲" if pct >= 0 else "▼"
    return f"{signo} {abs(pct):.1f}%", pct >= 0


def _calcular_salud(
    kpis_inv: dict,
    patrimonio: float,
    df_inv: pd.DataFrame | None,
    ingresos_30d: float,
) -> tuple[int, int, list[tuple[str, str]]]:
    """Score de salud (0-5) + lista de items con estado."""
    puntos = 0
    items: list[tuple[str, str]] = []

    # 1. Patrimonio neto
    if patrimonio > 0:
        puntos += 1
        items.append(("ok", f"Patrimonio neto positivo ({fmt_clp(patrimonio)})"))
    else:
        items.append(("danger", f"Patrimonio neto negativo ({fmt_clp(patrimonio)})"))

    # 2. Margen bruto del inventario
    vp = kpis_inv.get("valor_a_precio", 0.0)
    vc = kpis_inv.get("valor_a_costo", 0.0)
    if vp > 0:
        margen = (vp - vc) / vp
        if margen >= 0.25:
            puntos += 1
            items.append(("ok", f"Margen bruto inventario {fmt_pct(margen * 100)} ✓"))
        else:
            items.append(("warn", f"Margen bruto inventario bajo: {fmt_pct(margen * 100)}"))
    else:
        items.append(("warn", "Sin valor de inventario calculado"))

    # 3. Cobertura de stock
    total_prods = max(kpis_inv.get("total_productos", 1), 1)
    sin_stock = kpis_inv.get("productos_sin_stock", 0)
    pct_sin = sin_stock / total_prods
    if pct_sin < 0.35:
        puntos += 1
        items.append(("ok", f"Solo {fmt_pct(pct_sin * 100)} del catálogo sin stock"))
    else:
        items.append(("warn", f"{fmt_pct(pct_sin * 100)} del catálogo sin stock ({sin_stock} productos)"))

    # 4. Costos completos (ninguna misión pendiente)
    n_sin_costo = len(ki.productos_sin_costo(df_inv)) if df_inv is not None else 0
    if n_sin_costo == 0:
        puntos += 1
        items.append(("ok", "Todos los productos tienen costo registrado"))
    else:
        items.append(("warn", f"{n_sin_costo} productos sin costo — KPIs incompletos"))

    # 5. Actividad de ventas reciente
    if ingresos_30d > 0:
        puntos += 1
        items.append(("ok", f"Ventas activas: {fmt_clp(ingresos_30d)} últimos 30 días"))
    else:
        items.append(("danger", "Sin ingresos en los últimos 30 días"))

    return puntos, 5, items


def _estado_salud(puntos: int, max_puntos: int) -> tuple[str, str, str]:
    """(emoji, texto, color_hex)"""
    pct = puntos / max_puntos
    if pct >= 0.8:
        return "✅", "Saludable", COLORES["ok"]
    elif pct >= 0.5:
        return "⚠️", "Atención", COLORES["advertencia"]
    return "🔴", "Crítico", COLORES["primario"]


_KPIS_VACIOS: dict = {
    "total_ingresos": 0.0,
    "total_pedidos": 0,
    "ticket_promedio": 0.0,
    "total_unidades": 0,
}

_KINV_VACIOS: dict = {
    "total_productos": 0,
    "total_variantes": 0,
    "total_stock": 0,
    "stock_mirador": 0,
    "stock_centro": 0,
    "productos_sin_stock": 0,
    "valor_a_precio": 0.0,
    "valor_a_costo": 0.0,
}


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_resumen(
    df_ventas: pd.DataFrame | None,
    df_inv: pd.DataFrame | None,
    fecha_inicio: pd.Timestamp | None = None,
    fecha_fin: pd.Timestamp | None = None,
    granularidad: str = "ME",
) -> None:
    """Renderiza el panel ejecutivo de salud financiera."""

    # ── Datos financieros — todo el tiempo (balance) ─────────────────────
    _db_g = GastosDB()
    _db_i = InversionesDB()
    _db_a = ActivosDB()
    _db_r = RecurrentesDB()
    _db_ing = IngresosDB()
    _db_ir  = IngresosRecurrentesDB()
    total_gastos         = _db_g.total()
    total_gastos_fijos   = _db_g.total_por_tipo("Fijo")
    total_gastos_var     = _db_g.total_por_tipo("Variable")
    total_inv_pendiente  = _db_i.total_pendiente()
    total_activos        = _db_a.total()
    caja_guardada        = config_get("caja")
    total_ingresos_extra = _db_ing.total() + _db_ir.total_cobrado()
    ingresos_lista       = _db_ing.listar()

    if df_inv is not None:
        kpis_inv = ki.calcular_kpis_globales_inv(df_inv)
    else:
        kpis_inv = _KINV_VACIOS.copy()

    valor_costo_inv  = kpis_inv["valor_a_costo"]
    valor_precio_inv = kpis_inv["valor_a_precio"]
    # Patrimonio = Caja + Inventario (costo) + Activos + Ingresos extra - Gastos (todo el tiempo)
    patrimonio = valor_costo_inv + caja_guardada + total_activos + total_ingresos_extra - total_gastos

    # ── Período seleccionado y 30d para score de salud ────────────────────
    hoy = pd.Timestamp.today().normalize()
    fi = fecha_inicio if fecha_inicio is not None else hoy - pd.Timedelta(days=29)
    ff = fecha_fin if fecha_fin is not None else hoy
    _fi_str = str(fi.date())
    _ff_str = str(ff.date())

    # Datos financieros filtrados por el período seleccionado
    _gastos_per     = _db_g.total(_fi_str, _ff_str)
    _recur_per      = _db_r.total_pagado(_fi_str, _ff_str)
    _ing_extra_per  = _db_ing.total(_fi_str, _ff_str) + _db_ir.total_cobrado(_fi_str, _ff_str)
    _gastos_lista_per = _db_g.listar(_fi_str, _ff_str)
    _ing_lista_per    = _db_ing.listar(_fi_str, _ff_str)

    if df_ventas is not None:
        kpis_sel, kpis_sel_ant = _kpis_rango(df_ventas, fi, ff)
        kpis_30d_salud, _ = _kpis_periodo(df_ventas, 30)
    else:
        kpis_sel = kpis_sel_ant = _KPIS_VACIOS.copy()
        kpis_30d_salud = _KPIS_VACIOS.copy()

    ingresos_30d = kpis_30d_salud["total_ingresos"]
    _ventas_per  = kpis_sel["total_ingresos"]
    _envio_per   = kpis_sel.get("costo_envio_total", 0.0)
    _egresos_per = _gastos_per + _recur_per
    _ing_per_total = _ventas_per + _ing_extra_per
    _flujo_neto_per = _ing_per_total - _egresos_per

    # ── Margen de Contribución del período ────────────────────────────────
    _mc: dict | None = None
    if df_ventas is not None and df_inv is not None:
        _df_v_per = kv.filtrar_por_fechas(df_ventas, fi, ff)
        if not _df_v_per.empty:
            _mp_pct = float(config_get("comision_mp_pct", default=3.49))
            _df_clasif = kv.clasificar_productos(_df_v_per, df_inv, comision_mp_pct=_mp_pct)
            _total_cogs       = float(_df_clasif["cogs"].sum())
            _total_comision   = float(_df_clasif["comision_mp"].sum())
            _costo_emp_ped    = float(config_get("costo_empaque_por_pedido", default=0.0) or 0)
            _n_pedidos_per    = int(kpis_sel.get("total_pedidos", 0))
            _costo_empaque    = _costo_emp_ped * _n_pedidos_per
            _mc = kv.calcular_margen_contribucion(
                ingresos_totales=_ventas_per,
                cogs=_total_cogs,
                comision_mp=_total_comision,
                costo_empaque=_costo_empaque,
            )

    # ── Score de salud ────────────────────────────────────────────────────
    puntos, max_pts, items_salud = _calcular_salud(kpis_inv, patrimonio, df_inv, ingresos_30d)
    emoji_sal, texto_sal, color_sal = _estado_salud(puntos, max_pts)
    pct_score = int(puntos / max_pts * 100)

    # ── Banner ────────────────────────────────────────────────────────────
    st.markdown(
        f"""
        <div style="
            background: linear-gradient(135deg, {color_sal}1A 0%, {color_sal}06 100%);
            border: 1.5px solid {color_sal}50;
            border-radius: 14px;
            padding: 1.1rem 1.6rem;
            display: flex;
            align-items: center;
            gap: 1.4rem;
            margin-bottom: 0.2rem;
        ">
            <div style="font-size: 2.6rem; line-height: 1; user-select:none;">{emoji_sal}</div>
            <div style="flex: 1; min-width: 0;">
                <div style="font-size:0.72rem; text-transform:uppercase; letter-spacing:0.09em;
                            color:#6B7A8D; margin-bottom:0.2rem;">
                    Salud financiera general
                </div>
                <div style="font-size:1.55rem; font-weight:700; color:{color_sal}; line-height:1.2;">
                    {texto_sal}
                </div>
                <div style="height:6px; border-radius:3px; background:#e5e9ef;
                            margin-top:0.45rem; width:clamp(160px,30%,280px); overflow:hidden;">
                    <div style="width:{pct_score}%; height:100%; background:{color_sal};
                                border-radius:3px;"></div>
                </div>
            </div>
            <div style="text-align:right; white-space:nowrap;">
                <div style="font-weight:700; font-size:1.6rem; color:{color_sal};
                            line-height:1;">{puntos}/{max_pts}</div>
                <div style="font-size:0.72rem; color:#6B7A8D; margin-top:0.1rem;">
                    indicadores OK
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # ── KPIs macro (fila 1) — balance todo el tiempo ─────────────────────
    ic_divider()
    section_header("Panorama financiero", icono="💰")

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        kpi_card(
            "🏦", "Patrimonio neto", fmt_clp(patrimonio),
            color_acento=COLORES["ok"] if patrimonio >= 0 else COLORES["primario"],
        )
    with c2:
        kpi_card("💵", "Caja disponible", fmt_clp(caja_guardada), color_acento=COLORES["ok"])
    with c3:
        kpi_card("📦", "Inventario (costo)", fmt_clp(valor_costo_inv), color_acento=COLORES["secundario"])
    with c4:
        kpi_card("🏢", "Activos", fmt_clp(total_activos), color_acento=COLORES["ok"])
    with c5:
        kpi_card("💸", "Total gastos (hist.)", fmt_clp(total_gastos), color_acento=COLORES["primario"])
    with c6:
        kpi_card("⏳", "Inversiones pendientes", fmt_clp(total_inv_pendiente),
                 color_acento=COLORES["advertencia"])

    # ── KPIs del período seleccionado (fila 2) ────────────────────────────
    ic_divider()
    _dias_per = max((ff.normalize() - fi.normalize()).days + 1, 1)
    section_header(
        f"Flujo del período ({fi.strftime('%d/%m/%Y')} – {ff.strftime('%d/%m/%Y')})",
        icono="📅",
    )
    fp1, fp2, fp3, fp4, fp5 = st.columns(5)
    with fp1:
        kpi_card("📊", "Ventas período", fmt_clp(_ventas_per), color_acento=COLORES["ok"])
    with fp2:
        kpi_card("🚚", "Envíos cobrados", fmt_clp(_envio_per), color_acento=COLORES["secundario"])
    with fp3:
        kpi_card("💰", "Ingresos extra", fmt_clp(_ing_extra_per), color_acento=COLORES["ok"])
    with fp4:
        kpi_card("💸", "Gastos período", fmt_clp(_egresos_per), color_acento=COLORES["primario"])
    with fp5:
        _color_fn = COLORES["ok"] if _flujo_neto_per >= 0 else COLORES["primario"]
        kpi_card("📈", "Flujo neto", fmt_clp(_flujo_neto_per), color_acento=_color_fn)

    # ── MC del período ────────────────────────────────────────────────────
    if _mc is not None:
        ic_divider()
        section_header("Margen de Contribución del período", icono="🎯")
        mc1, mc2, mc3, mc4, mc5 = st.columns(5)
        _mc_color = COLORES["ok"] if _mc["mc_neto"] >= 0 else COLORES["primario"]
        with mc1:
            kpi_card("🎯", "MC neto", fmt_clp(_mc["mc_neto"]),
                     color_acento=_mc_color)
        with mc2:
            kpi_card("📊", "MC %", fmt_pct(_mc["mc_pct"]),
                     color_acento=_mc_color)
        with mc3:
            kpi_card("🏭", "COGS", fmt_clp(_mc["cogs"]),
                     color_acento=COLORES["advertencia"])
        with mc4:
            kpi_card("💳", "Comisión MP", fmt_clp(_mc["comision_mp"]),
                     color_acento=COLORES["muted"])
        with mc5:
            kpi_card("📦", "Costo empaque", fmt_clp(_mc["costo_empaque"]),
                     color_acento=COLORES["secundario"])

    # ── Ventas | Inventario (fila 2) ─────────────────────────────────────
    ic_divider()
    col_v, col_i = st.columns(2, gap="large")

    # ─ Ventas recientes ──────────────────────────────────────────
    with col_v:
        section_header("Ventas recientes", icono="📊")

        d_ing = kpis_sel["total_ingresos"]
        d_ped = kpis_sel["total_pedidos"]
        d_tkt = kpis_sel["ticket_promedio"]
        d_uni = kpis_sel["total_unidades"]
        d_ing_ant = kpis_sel_ant["total_ingresos"]
        d_ped_ant = kpis_sel_ant["total_pedidos"]

        delta_ing, pos_ing = _delta_label(_delta_pct(d_ing, d_ing_ant))
        delta_ped, pos_ped = _delta_label(_delta_pct(d_ped, d_ped_ant))

        cv1, cv2 = st.columns(2)
        with cv1:
            kpi_card("💰", "Ingresos período", fmt_clp(d_ing),
                     delta=delta_ing, delta_positivo=pos_ing)
        with cv2:
            kpi_card("🛒", "Pedidos período", fmt_num(d_ped),
                     delta=delta_ped, delta_positivo=pos_ped)
        cv3, cv4 = st.columns(2)
        with cv3:
            kpi_card("🎫", "Ticket promedio", fmt_clp(d_tkt))
        with cv4:
            kpi_card("📦", "Unidades vendidas", fmt_num(d_uni))

        # Gráfico: ventas agrupadas por granularidad del período seleccionado
        if df_ventas is not None:
            _df_sel = kv.filtrar_por_fechas(df_ventas, fi, ff)
            if len(_df_sel) > 0:
                _df_agr = kv.ventas_por_periodo(_df_sel, granularidad)
                if len(_df_agr) > 1:
                    _gran_labels_r = {
                        "D": "día", "W": "semana", "ME": "mes",
                        "QE": "trimestre", "YE": "año",
                    }
                    _gran_label_r = _gran_labels_r.get(granularidad, "período")
                    _gran_x_fmt_r = {
                        "D":  "%d %b %Y",
                        "W":  "%d %b %Y",
                        "ME": "%b %Y",
                        "QE": "%b %Y",
                        "YE": "%Y",
                    }.get(granularidad, "%b %Y")
                    chart = grafico_barras(
                        _df_agr,
                        x="periodo",
                        y="ingresos",
                        titulo=f"Ingresos por {_gran_label_r}",
                        tooltip=["periodo", "ingresos", "pedidos"],
                        x_tipo="T",
                        x_formato=_gran_x_fmt_r,
                        y_formato="~s",
                        ordenar=False,
                        height=220,
                    )
                    st.altair_chart(chart, width="stretch")

        # Resumen del período seleccionado vs anterior
        _dias_res = max((ff.normalize() - fi.normalize()).days + 1, 1)
        st.caption(
            f"📅 {fi.strftime('%d/%m/%Y')} → {ff.strftime('%d/%m/%Y')} "
            f"({_dias_res} días) · vs anterior: {delta_ing}"
        )

    # ─ Estado del inventario ─────────────────────────────────────
    with col_i:
        section_header("Estado del inventario", icono="📦")

        margen_bruto = valor_precio_inv - valor_costo_inv
        pct_margen = (margen_bruto / valor_precio_inv * 100) if valor_precio_inv > 0 else 0.0

        ci1, ci2 = st.columns(2)
        with ci1:
            kpi_card(
                "📈", "Margen bruto potencial", fmt_clp(margen_bruto),
                color_acento=COLORES["ok"] if margen_bruto > 0 else COLORES["primario"],
            )
        with ci2:
            kpi_card(
                "🎯", "% Margen inventario", fmt_pct(pct_margen),
                color_acento=COLORES["ok"] if pct_margen >= 25 else COLORES["advertencia"],
            )
        ci3, ci4 = st.columns(2)
        with ci3:
            kpi_card("📦", "Stock total", fmt_num(kpis_inv["total_stock"]),
                     color_acento=COLORES["secundario"])
        with ci4:
            n_ss = kpis_inv["productos_sin_stock"]
            kpi_card(
                "⚠️", "Sin stock", fmt_num(n_ss),
                color_acento=COLORES["primario"] if n_ss > 0 else COLORES["ok"],
            )

        # Dona: valor a precio por categoría
        if df_inv is not None:
            df_cat = ki.stock_por_categoria(df_inv)
            if len(df_cat) > 0:
                df_cat_agg = (
                    df_cat
                    .groupby("categoria_principal", as_index=False)["valor_a_precio"]
                    .sum()
                    .sort_values("valor_a_precio", ascending=False)
                    .head(8)
                )
                df_cat_agg = df_cat_agg[df_cat_agg["valor_a_precio"] > 0]
                if len(df_cat_agg) > 0:
                    chart_dona = grafico_dona(
                        df_cat_agg,
                        categoria="categoria_principal",
                        valor="valor_a_precio",
                        titulo="Valor a precio por categoría",
                        height=240,
                        valor_formato="~s",
                    )
                    st.altair_chart(chart_dona, width="stretch")

    # ── Composición patrimonial | Top productos (fila 3) ─────────────────
    ic_divider()
    col_g, col_top = st.columns(2, gap="large")

    # ─ Composición del patrimonio ────────────────────────────────
    with col_g:
        section_header("Composición del patrimonio", icono="🏦")

        _componentes = [
            ("💵 Caja disponible",         caja_guardada,       COLORES["ok"],           False),
            ("📦 Inventario (costo)",       valor_costo_inv,     COLORES["secundario"],   False),
            ("🏢 Activos",                  total_activos,       COLORES["ok"],           False),
            ("💰 Ingresos extra",           total_ingresos_extra, COLORES["ok"],          False),
            ("💸 Gastos",                   total_gastos,        COLORES["primario"],     True),
            ("⏳ Inversiones pendientes",   total_inv_pendiente, COLORES["advertencia"],  False),
        ]
        _activos_total = caja_guardada + valor_costo_inv + total_activos + total_ingresos_extra
        _base = max(_activos_total, total_gastos + 1)

        for nombre, val, color, es_gasto in _componentes:
            pct_bar = min(abs(val) / _base * 100, 100)
            signo = "−" if es_gasto else ""
            st.markdown(
                f"""
                <div style="margin-bottom:0.75rem;">
                    <div style="display:flex; justify-content:space-between;
                                font-size:0.83rem; margin-bottom:0.3rem;">
                        <span style="font-weight:500; color:var(--ic-text,#1D3557);">{nombre}</span>
                        <span style="font-weight:700; color:{color};">
                            {signo}{fmt_clp(abs(val))}
                        </span>
                    </div>
                    <div style="height:8px; border-radius:4px; background:#e5e9ef; overflow:hidden;">
                        <div style="width:{pct_bar:.1f}%; height:100%; background:{color};
                                    border-radius:4px;"></div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        color_pat = COLORES["ok"] if patrimonio >= 0 else COLORES["primario"]
        st.markdown(
            f"""
            <div style="border-top: 2px solid var(--ic-border,#e5e9ef);
                        padding-top:0.6rem; margin-top:0.2rem;
                        display:flex; justify-content:space-between;
                        font-weight:700; font-size:0.95rem;">
                <span>🏦 Patrimonio neto</span>
                <span style="color:{color_pat};">{fmt_clp(patrimonio)}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Gastos del período
        if _gastos_lista_per:
            ic_divider()
            st.caption(f"📅 Gastos del período ({fi.strftime('%d/%m/%Y')} – {ff.strftime('%d/%m/%Y')})")
            df_g = pd.DataFrame(_gastos_lista_per)
            df_g["monto"] = df_g["monto"].apply(fmt_clp)
            cols_g = [c for c in ["fecha", "tipo", "detalle", "monto"] if c in df_g.columns]
            st.dataframe(
                df_g[cols_g].rename(
                    columns={"fecha": "Fecha", "tipo": "Tipo",
                             "detalle": "Detalle", "monto": "Monto"}
                ),
                hide_index=True,
                width="stretch",
            )

        # Ingresos extra del período
        if _ing_lista_per:
            ic_divider()
            st.caption(f"💰 Ingresos extra del período ({fi.strftime('%d/%m/%Y')} – {ff.strftime('%d/%m/%Y')})")
            df_ie = pd.DataFrame(_ing_lista_per)
            df_ie["monto"] = df_ie["monto"].apply(fmt_clp)
            cols_ie = [c for c in ["fecha", "tipo", "detalle", "monto"] if c in df_ie.columns]
            st.dataframe(
                df_ie[cols_ie].rename(
                    columns={"fecha": "Fecha", "tipo": "Tipo",
                             "detalle": "Detalle", "monto": "Monto"}
                ),
                hide_index=True,
                width="stretch",
            )

    # ─ Top productos por valor en bodega ──────────────────────────
    with col_top:
        section_header("Top 10 productos por valor en bodega", icono="🏆")

        if df_inv is not None:
            df_bodega = ki.valor_en_bodega(df_inv).head(10)
            if len(df_bodega) > 0:
                df_show = df_bodega[[
                    "nombre", "prop1_valor", "stock_total",
                    "valor_precio", "margen_total",
                ]].copy()
                df_show["valor_precio"] = df_show["valor_precio"].apply(fmt_clp)
                df_show["margen_total"] = df_show["margen_total"].apply(fmt_clp)
                df_show.columns = ["Producto", "Prop. 1", "Stock", "Valor precio", "Margen total"]
                st.dataframe(df_show, hide_index=True, width="stretch")
            else:
                st.caption("Sin productos con stock disponible")
        else:
            st.caption("Sin datos de inventario")

    # ── Indicadores de salud (fila 4) ────────────────────────────────────
    ic_divider()
    section_header("Indicadores de salud", icono="🔍")

    _tipo_color = {"ok": COLORES["ok"], "warn": COLORES["advertencia"], "danger": COLORES["primario"]}
    _tipo_icono = {"ok": "✅", "warn": "⚠️", "danger": "🔴"}

    cols_sal = st.columns(len(items_salud))
    for col_s, (tipo, msg) in zip(cols_sal, items_salud):
        c_hex = _tipo_color.get(tipo, "#6B7A8D")
        ico = _tipo_icono.get(tipo, "ℹ️")
        with col_s:
            st.markdown(
                f"""
                <div style="
                    background:{c_hex}12; border:1px solid {c_hex}45;
                    border-radius:10px; padding:0.75rem 0.9rem;
                    font-size:0.8rem; line-height:1.5;
                ">
                    <div style="font-size:1.3rem; margin-bottom:0.25rem;">{ico}</div>
                    <div style="color:{c_hex}; font-weight:600;">{msg}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ── Flujo financiero: Ingresos vs Egresos (fila 5) ───────────────────
    ic_divider()
    section_header("Flujo financiero en el tiempo", icono="📊")

    _gran_labels_f = {
        "D": "día", "W": "semana", "ME": "mes",
        "QE": "trimestre", "YE": "año",
    }
    _gran_label_f = _gran_labels_f.get(granularidad, "período")

    # --- Construir filas de ingresos ---
    _rows_flujo: list[dict] = []
    if df_ventas is not None:
        _df_ventas_fil = kv.filtrar_por_fechas(df_ventas, fi, ff)
        if len(_df_ventas_fil) > 0:
            for _, row in _df_ventas_fil.iterrows():
                _rows_flujo.append({
                    "fecha": row["fecha"],
                    "monto": float(row.get("ingreso_linea", 0)),
                    "tipo": "Ingresos",
                })

    # --- Construir filas de ingresos extra (puntuales + recurrentes cobrados) ---
    _ingresos_extra_all = _db_ing.listar()
    _cobros_ing_all = _db_ir.cobros_como_lista()

    for ie in _ingresos_extra_all:
        _rows_flujo.append({
            "fecha": ie["fecha"],
            "monto": float(ie["monto"]),
            "tipo": "Ingresos",
        })
    for ci in _cobros_ing_all:
        if ci.get("estado") == "cobrado":
            _rows_flujo.append({
                "fecha": ci["fecha"],
                "monto": float(ci["monto"]),
                "tipo": "Ingresos",
            })

    # --- Construir filas de egresos (gastos puntuales + recurrentes pagados) ---
    _db_r = RecurrentesDB()
    _gastos_all = _db_g.listar()
    _cuotas_all = _db_r.cuotas_como_lista()

    for g in _gastos_all:
        _rows_flujo.append({
            "fecha": g["fecha"],
            "monto": float(g["monto"]),
            "tipo": "Egresos",
        })
    for c in _cuotas_all:
        if c.get("estado") == "pagado":
            _rows_flujo.append({
                "fecha": c["fecha"],
                "monto": float(c["monto"]),
                "tipo": "Egresos",
            })

    if _rows_flujo:
        _df_flujo = pd.DataFrame(_rows_flujo)
        _df_flujo["fecha"] = pd.to_datetime(_df_flujo["fecha"], errors="coerce")
        _df_flujo = _df_flujo.dropna(subset=["fecha"])

        # Filtrar por rango global
        _fi_norm = fi.normalize()
        _ff_limit = ff.normalize() + pd.Timedelta(days=1)
        _mask_f = (_df_flujo["fecha"] >= _fi_norm) & (_df_flujo["fecha"] < _ff_limit)
        _df_flujo = _df_flujo[_mask_f]

        if len(_df_flujo) > 0:
            # Agrupar por período y tipo
            _df_flujo_agg = (
                _df_flujo
                .groupby([pd.Grouper(key="fecha", freq=granularidad), "tipo"])["monto"]
                .sum()
                .reset_index()
            )
            _df_flujo_agg = _df_flujo_agg[_df_flujo_agg["monto"] > 0]

            if len(_df_flujo_agg) > 0:
                # Calcular margen (ingresos - egresos) por período
                _df_pivot = _df_flujo_agg.pivot_table(
                    index="fecha", columns="tipo", values="monto", fill_value=0,
                ).reset_index()
                _ing_col = "Ingresos" if "Ingresos" in _df_pivot.columns else None
                _egr_col = "Egresos" if "Egresos" in _df_pivot.columns else None
                _df_pivot["Margen"] = (
                    (_df_pivot.get("Ingresos", 0)) - (_df_pivot.get("Egresos", 0))
                )

                # KPIs de totales
                _total_ing = _df_pivot["Ingresos"].sum() if _ing_col else 0
                _total_egr = _df_pivot["Egresos"].sum() if _egr_col else 0
                _total_margen = _total_ing - _total_egr

                kf1, kf2, kf3 = st.columns(3)
                with kf1:
                    kpi_card("💰", "Total ingresos", fmt_clp(_total_ing),
                             color_acento=COLORES["ok"])
                with kf2:
                    kpi_card("💸", "Total egresos", fmt_clp(_total_egr),
                             color_acento=COLORES["primario"])
                with kf3:
                    _color_m = COLORES["ok"] if _total_margen >= 0 else COLORES["primario"]
                    kpi_card("📈", "Margen neto", fmt_clp(_total_margen),
                             color_acento=_color_m)

                # --- Gráfico combinado: barras ingresos/egresos + línea margen ---
                _x_fmt = "%d/%m" if granularidad in ("D", "W") else "%b %Y"

                # Pre-formatear fechas como strings ordinales para evitar ticks repetidos
                _df_flujo_agg = _df_flujo_agg.copy().sort_values("fecha")
                _df_flujo_agg["_periodo"] = _df_flujo_agg["fecha"].dt.strftime(_x_fmt)
                _df_pivot = _df_pivot.copy().sort_values("fecha")
                _df_pivot["_periodo"] = _df_pivot["fecha"].dt.strftime(_x_fmt)
                # Tooltip de fecha legible
                _df_flujo_agg["_fecha_str"] = _df_flujo_agg["fecha"].dt.strftime("%d/%m/%Y")
                _df_pivot["_fecha_str"] = _df_pivot["fecha"].dt.strftime("%d/%m/%Y")

                # Barras apiladas de ingresos y egresos
                _bars = (
                    alt.Chart(_df_flujo_agg)
                    .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                    .encode(
                        x=alt.X("_periodo:O", sort=None, title="Período",
                                axis=alt.Axis(labelAngle=-30)),
                        y=alt.Y("monto:Q", title="Monto ($)", axis=alt.Axis(format="~s")),
                        color=alt.Color(
                            "tipo:N",
                            scale=alt.Scale(
                                domain=["Ingresos", "Egresos"],
                                range=[COLORES["ok"], COLORES["primario"]],
                            ),
                            legend=alt.Legend(title=None, orient="bottom"),
                        ),
                        xOffset="tipo:N",
                        tooltip=[
                            alt.Tooltip("_fecha_str:N", title="Período"),
                            alt.Tooltip("tipo:N", title="Tipo"),
                            alt.Tooltip("monto:Q", title="Monto", format=",.0f"),
                        ],
                    )
                )

                # Línea punteada de margen
                _margin_line = (
                    alt.Chart(_df_pivot)
                    .mark_line(
                        strokeDash=[6, 4],
                        strokeWidth=2.5,
                        point=alt.OverlayMarkDef(filled=True, size=40),
                    )
                    .encode(
                        x=alt.X("_periodo:O", sort=None),
                        y=alt.Y("Margen:Q"),
                        color=alt.value(COLORES["secundario"]),
                        tooltip=[
                            alt.Tooltip("_fecha_str:N", title="Período"),
                            alt.Tooltip("Margen:Q", title="Margen", format=",.0f"),
                        ],
                    )
                )

                # Zero line
                _zero_rule = (
                    alt.Chart(pd.DataFrame({"y": [0]}))
                    .mark_rule(strokeDash=[2, 2], color="#aaa")
                    .encode(y="y:Q")
                )

                _chart_flujo = (
                    (_bars + _margin_line + _zero_rule)
                    .resolve_scale(color="independent")
                    .properties(
                        title=alt.Title(
                            text=f"Ingresos vs Egresos por {_gran_label_f} (línea: margen neto)",
                            anchor="start",
                            offset=14,
                        ),
                        height=360,
                        autosize=alt.AutoSizeParams(type="fit", contains="padding"),
                        padding={"top": 30, "left": 5, "right": 5, "bottom": 5},
                    )
                    .configure_axis(
                        labelFontSize=11, titleFontSize=12,
                        labelColor=COLORES["muted"], titleColor=COLORES["muted"],
                        gridColor="#EEEFF2",
                        domainColor=COLORES["borde"], tickColor=COLORES["borde"],
                    )
                    .configure_title(
                        fontSize=14, fontWeight=700,
                        color=COLORES["texto"],
                    )
                    .configure_view(strokeWidth=0)
                )

                st.altair_chart(_chart_flujo, width="stretch")

                st.caption(
                    f"📅 {fi.strftime('%d/%m/%Y')} → {ff.strftime('%d/%m/%Y')} · "
                    f"Granularidad: {_gran_label_f} · "
                    f"Línea punteada azul = margen (ingresos − egresos)"
                )
    else:
        st.caption("Sin datos de ingresos ni egresos en el período seleccionado.")
