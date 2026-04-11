"""
insumos.py
==========
Módulo de gestión de insumos de embalaje: bolsas, cajas, sobres, etc.

Permite registrar stock inicial, compras y usos, con historial de movimientos.
"""

from __future__ import annotations

import streamlit as st
import pandas as pd

from modules.database import InsumosDB, config_get, config_set
from modules.utils import (
    alert_callout,
    boton_descarga_csv,
    COLORES,
    fmt_clp,
    fmt_num,
    empty_state,
    ic_divider,
    kpi_card,
    section_header,
)

_STOCK_ALERTA = 10  # umbral para advertencia de stock bajo


# ---------------------------------------------------------------------------
# Lógica pura: costo de kit de empaque por pedido
# ---------------------------------------------------------------------------

def calcular_costo_empaque_por_pedido(
    insumos_con_kit: list[dict],
) -> float:
    """
    Calcula el costo total de insumos de embalaje por pedido.

    Parameters
    ----------
    insumos_con_kit : lista de dicts con claves ``costo_unitario`` y
        ``unidades_por_pedido``. Ambos valores deben ser numéricos >= 0.

    Returns
    -------
    float — suma de ``costo_unitario × unidades_por_pedido`` para cada item.
    """
    total = 0.0
    for item in insumos_con_kit:
        cu  = float(item.get("costo_unitario",   0) or 0)
        upd = float(item.get("unidades_por_pedido", 0) or 0)
        total += cu * upd
    return round(total, 2)


def render_insumos() -> None:
    """Renderiza la sección de gestión de insumos de embalaje."""
    db = InsumosDB()
    insumos = db.listar()

    # ── KPIs ──────────────────────────────────────────────────────────────
    total_tipos    = len(insumos)
    total_unidades = sum(i["stock_actual"] for i in insumos)
    valor_stock    = db.total_valor_stock()
    bajo_stock     = [i for i in insumos if i["stock_actual"] < _STOCK_ALERTA]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        kpi_card("📦", "Tipos de insumos", str(total_tipos),
                 color_acento=COLORES["secundario"])
    with k2:
        kpi_card("🔢", "Unidades en stock", fmt_num(float(total_unidades)),
                 color_acento=COLORES["secundario"])
    with k3:
        kpi_card("💰", "Valor en stock", fmt_clp(valor_stock),
                 color_acento=COLORES["ok"])
    with k4:
        color_alerta = COLORES["primario"] if bajo_stock else COLORES["ok"]
        kpi_card("⚠️", "Stock bajo", str(len(bajo_stock)),
                 color_acento=color_alerta)

    if bajo_stock:
        nombres_alerta = ", ".join(
            f"{i['nombre']} ({i['stock_actual']} u.)" for i in bajo_stock
        )
        alert_callout(
            "Stock bajo detectado",
            f"Insumos con menos de {_STOCK_ALERTA} unidades: {nombres_alerta}",
            tipo="warn",
        )

    ic_divider()

    # ── Formulario nuevo insumo ───────────────────────────────────────────
    st.markdown("#### Registrar nuevo insumo")
    with st.form("form_nuevo_insumo", clear_on_submit=True):
        fn1, fn2, fn3, fn4, fn5 = st.columns([2.5, 1.5, 1.5, 1.5, 1])
        with fn1:
            nuevo_nombre = st.text_input(
                "Nombre",
                placeholder="Ej: Bolsa burbuja chica, Caja doble onda 30x30...",
                key="fi_nombre",
            )
        with fn2:
            nuevo_tipo = st.selectbox("Tipo", InsumosDB.TIPOS, key="fi_tipo")
        with fn3:
            nuevo_tamaño = st.text_input(
                "Tamaño",
                placeholder="Ej: 30x40, S, Grande",
                key="fi_tamaño",
            )
        with fn4:
            nuevo_costo = st.number_input(
                "Costo unitario ($)", min_value=0, step=100, value=0, key="fi_costo"
            )
        with fn5:
            st.markdown("<div style='margin-top:1.68rem'></div>", unsafe_allow_html=True)
            agregar_insumo = st.form_submit_button(
                "➕ Agregar", type="primary", width="stretch"
            )

    if agregar_insumo:
        if not nuevo_nombre.strip():
            st.warning("Ingresa un nombre para el insumo.")
        elif nuevo_costo <= 0:
            st.warning("El costo unitario debe ser mayor a 0.")
        else:
            db.agregar(nuevo_nombre, nuevo_tipo, nuevo_tamaño, float(nuevo_costo))
            st.rerun()

    ic_divider()

    # ── Session states ────────────────────────────────────────────────────
    for _key in ("editando_insumo_id", "comprando_insumo_id", "usando_insumo_id"):
        if _key not in st.session_state:
            st.session_state[_key] = None

    # ── Listado ───────────────────────────────────────────────────────────
    section_header("Insumos registrados", icono="📋")

    if not insumos:
        empty_state(
            "📦",
            "Sin insumos registrados",
            "Agrega bolsas, cajas u otros materiales de embalaje con el formulario de arriba.",
        )
    else:
        _tipo_colores = {
            "Bolsa": COLORES["acento"],
            "Caja":  COLORES["secundario"],
            "Sobre": COLORES["advertencia"],
            "Otro":  COLORES["muted"],
        }

        for insumo in insumos:
            iid   = insumo["id"]
            stock = insumo["stock_actual"]
            stock_color = COLORES["primario"] if stock < _STOCK_ALERTA else COLORES["ok"]
            stock_badge = (
                f"<span style='background:{stock_color}20; color:{stock_color};"
                f"border:1px solid {stock_color}50; border-radius:12px;"
                f"padding:0.15rem 0.6rem; font-size:0.8rem; font-weight:700;'>"
                f"{stock} u.</span>"
            )
            t_color = _tipo_colores.get(insumo["tipo"], COLORES["secundario"])
            tipo_badge = (
                f"<span style='background:{t_color}20; color:{t_color};"
                f"border:1px solid {t_color}50; border-radius:12px;"
                f"padding:0.15rem 0.5rem; font-size:0.75rem;'>"
                f"{insumo['tipo']}</span>"
            )

            # ---- Modo edición ----------------------------------------
            if st.session_state["editando_insumo_id"] == iid:
                with st.form(key=f"edit_insumo_{iid}"):
                    ei1, ei2, ei3, ei4, ei5, ei6 = st.columns([2.5, 1.5, 1.5, 1.5, 0.7, 0.7])
                    with ei1:
                        ei_nombre = st.text_input("Nombre", value=insumo["nombre"],
                                                  key=f"ein_{iid}")
                    with ei2:
                        _tipo_idx = (
                            InsumosDB.TIPOS.index(insumo["tipo"])
                            if insumo["tipo"] in InsumosDB.TIPOS else 0
                        )
                        ei_tipo = st.selectbox("Tipo", InsumosDB.TIPOS,
                                               index=_tipo_idx, key=f"eit_{iid}")
                    with ei3:
                        ei_tamaño = st.text_input("Tamaño", value=insumo["tamaño"],
                                                  key=f"eiz_{iid}")
                    with ei4:
                        ei_costo = st.number_input(
                            "Costo unitario ($)", min_value=1, step=100,
                            value=max(1, int(insumo["costo_unitario"])), key=f"eic_{iid}",
                        )
                    with ei5:
                        guardar_e = st.form_submit_button("✅", help="Guardar",
                                                          width="stretch")
                    with ei6:
                        cancelar_e = st.form_submit_button("✖", help="Cancelar",
                                                           width="stretch")
                if guardar_e:
                    if ei_nombre.strip() and ei_costo > 0:
                        db.actualizar(iid, ei_nombre, ei_tipo, ei_tamaño, float(ei_costo))
                        st.session_state["editando_insumo_id"] = None
                        st.rerun()
                if cancelar_e:
                    st.session_state["editando_insumo_id"] = None
                    st.rerun()

            # ---- Modo compra ----------------------------------------
            elif st.session_state["comprando_insumo_id"] == iid:
                st.markdown(f"**➕ Registrar compra: {insumo['nombre']}**")
                with st.form(key=f"compra_insumo_{iid}"):
                    cc1, cc2, cc3, cc4 = st.columns([1.5, 1.5, 3, 1])
                    with cc1:
                        cc_fecha = st.date_input(
                            "Fecha", value=pd.Timestamp.today().date(), key=f"ccf_{iid}"
                        )
                    with cc2:
                        cc_cantidad = st.number_input(
                            "Cantidad", min_value=1, step=1, value=1, key=f"ccq_{iid}"
                        )
                    with cc3:
                        cc_nota = st.text_input(
                            "Nota (opcional)",
                            placeholder="Ej: Proveedor Alibaba, pedido #123",
                            key=f"ccn_{iid}",
                        )
                    with cc4:
                        st.markdown("<div style='margin-top:1.68rem'></div>",
                                    unsafe_allow_html=True)
                        guardar_c = st.form_submit_button(
                            "✅ Confirmar", type="primary", width="stretch"
                        )
                    cancelar_c_btn = st.form_submit_button("✖ Cancelar")
                if guardar_c:
                    db.registrar_compra(iid, cc_fecha, int(cc_cantidad), cc_nota)
                    st.session_state["comprando_insumo_id"] = None
                    st.rerun()
                if cancelar_c_btn:
                    st.session_state["comprando_insumo_id"] = None
                    st.rerun()

            # ---- Modo uso -------------------------------------------
            elif st.session_state["usando_insumo_id"] == iid:
                st.markdown(f"**➖ Registrar uso: {insumo['nombre']}**")
                with st.form(key=f"uso_insumo_{iid}"):
                    uc1, uc2, uc3, uc4 = st.columns([1.5, 1.5, 3, 1])
                    with uc1:
                        uc_fecha = st.date_input(
                            "Fecha", value=pd.Timestamp.today().date(), key=f"ucf_{iid}"
                        )
                    with uc2:
                        uc_cantidad = st.number_input(
                            "Cantidad", min_value=1, max_value=max(stock, 1),
                            step=1, value=1, key=f"ucq_{iid}",
                        )
                    with uc3:
                        uc_nota = st.text_input(
                            "Nota (opcional)",
                            placeholder="Ej: Utilizado en pedidos del día",
                            key=f"ucn_{iid}",
                        )
                    with uc4:
                        st.markdown("<div style='margin-top:1.68rem'></div>",
                                    unsafe_allow_html=True)
                        guardar_u = st.form_submit_button(
                            "✅ Confirmar", type="primary", width="stretch"
                        )
                    cancelar_u_btn = st.form_submit_button("✖ Cancelar")
                if guardar_u:
                    try:
                        db.registrar_uso(iid, uc_fecha, int(uc_cantidad), uc_nota)
                        st.session_state["usando_insumo_id"] = None
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
                if cancelar_u_btn:
                    st.session_state["usando_insumo_id"] = None
                    st.rerun()

            # ---- Vista normal ---------------------------------------
            else:
                c_nom, c_tip, c_tam, c_cu, c_stk, c_buy, c_use, c_edit, c_del = st.columns(
                    [2.5, 1.1, 1.2, 1.3, 1.1, 1.1, 1.0, 0.55, 0.55]
                )
                with c_nom:
                    st.markdown(f"**{insumo['nombre']}**")
                with c_tip:
                    st.markdown(tipo_badge, unsafe_allow_html=True)
                with c_tam:
                    st.caption(insumo["tamaño"] or "—")
                with c_cu:
                    st.caption(fmt_clp(insumo["costo_unitario"]) + "/u.")
                with c_stk:
                    st.markdown(stock_badge, unsafe_allow_html=True)
                with c_buy:
                    if st.button("➕ Compra", key=f"buy_{iid}", width="stretch",
                                 help="Registrar entrada de stock"):
                        st.session_state["comprando_insumo_id"] = iid
                        st.rerun()
                with c_use:
                    if st.button("➖ Uso", key=f"use_{iid}", width="stretch",
                                 help="Registrar uso de stock", disabled=(stock == 0)):
                        st.session_state["usando_insumo_id"] = iid
                        st.rerun()
                with c_edit:
                    if st.button("✏️", key=f"edit_ins_{iid}", help="Editar insumo"):
                        st.session_state["editando_insumo_id"] = iid
                        st.rerun()
                with c_del:
                    if st.button("🗑", key=f"del_ins_{iid}", help="Eliminar insumo"):
                        db.eliminar(iid)
                        st.rerun()

        ic_divider()

        # ── Historial de movimientos ──────────────────────────────────────
        with st.expander("📜 Ver historial de movimientos"):
            movs = db.listar_movimientos_todos()
            if not movs:
                st.info("Sin movimientos registrados aún.")
            else:
                for m in movs:
                    tipo_color = COLORES["ok"] if m["tipo"] == "compra" else COLORES["primario"]
                    tipo_label = "🟢 Compra" if m["tipo"] == "compra" else "🔴 Uso"
                    mv1, mv2, mv3, mv4, mv5 = st.columns([1.3, 2.5, 1.2, 1.2, 3])
                    with mv1:
                        st.caption(str(m["fecha"]))
                    with mv2:
                        st.markdown(f"**{m['nombre']}**")
                    with mv3:
                        st.markdown(
                            f"<span style='color:{tipo_color};font-weight:600;'>"
                            f"{tipo_label}</span>",
                            unsafe_allow_html=True,
                        )
                    with mv4:
                        st.markdown(f"`{m['cantidad']} u.`")
                    with mv5:
                        if m["nota"]:
                            st.caption(m["nota"])
                ic_divider()
                boton_descarga_csv(
                    pd.DataFrame(movs),
                    "insumos_movimientos.csv",
                    "⬇️ Descargar historial",
                )

        boton_descarga_csv(pd.DataFrame(insumos), "insumos.csv", "⬇️ Descargar insumos")

    # ── Kit de empaque por pedido ─────────────────────────────────────────
    ic_divider()
    section_header("Kit de empaque por pedido", icono="📦")
    st.caption(
        "Define cuántas unidades de cada insumo se usan por pedido. "
        "El costo resultante se descuenta del Margen de Contribución en el Resumen."
    )

    if not insumos:
        empty_state(
            "📦",
            "Sin insumos registrados",
            "Agrega insumos arriba para configurar el kit de empaque.",
        )
    else:
        _kit_items: list[dict] = []
        _cols_kit  = st.columns(min(len(insumos), 4))
        for _idx, _ins in enumerate(insumos):
            _iid    = _ins["id"]
            _cu     = _ins["costo_unitario"]
            _stored = int(float(config_get(f"kit_emp_{_iid}", default="0") or 0))
            with _cols_kit[_idx % len(_cols_kit)]:
                _upd = st.number_input(
                    _ins["nombre"],
                    min_value=0,
                    max_value=100,
                    value=_stored,
                    step=1,
                    key=f"kit_emp_input_{_iid}",
                    help=f"{fmt_clp(_cu)}/u.",
                )
            if int(_upd) != _stored:
                config_set(f"kit_emp_{_iid}", str(int(_upd)))
            _kit_items.append({"costo_unitario": _cu, "unidades_por_pedido": int(_upd)})

        _costo_kit = calcular_costo_empaque_por_pedido(_kit_items)
        # Persist the total so resumen.py can read it without re-calculating
        config_set("costo_empaque_por_pedido", str(_costo_kit))

        st.markdown("")
        _kk1, _kk2, _kk3 = st.columns([1, 1, 2])
        with _kk1:
            kpi_card(
                "📦", "Costo empaque / pedido", fmt_clp(_costo_kit),
                color_acento=COLORES["secundario"],
            )
        with _kk2:
            _items_activos = sum(1 for i in _kit_items if i["unidades_por_pedido"] > 0)
            kpi_card(
                "🔢", "Insumos en kit", str(_items_activos),
                color_acento=COLORES["ok"] if _items_activos > 0 else COLORES["advertencia"],
            )
        if _costo_kit == 0:
            with _kk3:
                st.info(
                    "Asigna al menos 1 unidad a cada insumo que uses por pedido "
                    "para activar el cálculo de Margen de Contribución.",
                    icon="ℹ️",
                )

