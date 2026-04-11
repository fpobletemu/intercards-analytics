"""
caja_chica.py
=============
Vista Streamlit para la gestión de Caja Chica.

Exporta:
    render_caja_chica(db: CajaChicaDB) -> None
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from .database import CajaChicaDB

_UMBRAL_DIFERENCIA = 500.0  # ARS — alerta si |diferencia| supera este valor


def render_caja_chica(db: CajaChicaDB) -> None:
    """Renderiza el módulo completo de Caja Chica en la pestaña activa."""
    st.subheader("💵 Caja Chica")

    sesion = db.sesion_activa()

    if sesion is None:
        _render_apertura(db)
    else:
        _render_caja_abierta(db, sesion)

    st.divider()
    _render_historial(db)


# ---------------------------------------------------------------------------
# Estado 1 — Sin caja abierta
# ---------------------------------------------------------------------------

def _render_apertura(db: CajaChicaDB) -> None:
    st.info("No hay ninguna caja abierta. Abrí una nueva sesión para comenzar.")
    with st.form("form_apertura_caja", clear_on_submit=True):
        col1, col2 = st.columns(2)
        fecha = col1.date_input("Fecha", value=date.today())
        fondo = col2.number_input("Fondo inicial ($)", min_value=0.0, step=100.0, value=0.0)
        nota = st.text_input("Nota de apertura")
        if st.form_submit_button("🔓 Abrir caja", type="primary"):
            if fondo < 0:
                st.error("El fondo inicial no puede ser negativo.")
            else:
                db.abrir_caja(fecha, fondo, nota)
                st.success("Caja abierta correctamente.")
                st.rerun()


# ---------------------------------------------------------------------------
# Estado 2 — Caja abierta
# ---------------------------------------------------------------------------

def _render_caja_abierta(db: CajaChicaDB, sesion: dict) -> None:
    sesion_id = sesion["id"]
    saldo = db.saldo_teorico(sesion_id)

    col_info, col_saldo = st.columns([2, 1])
    col_info.markdown(
        f"**Sesión #{sesion_id}** — abierta el {sesion['fecha']}  \n"
        f"Fondo inicial: **${sesion['fondo_esperado']:,.2f}**"
    )
    col_saldo.metric("Saldo teórico", f"${saldo:,.2f}")

    # ── Registrar movimiento ───────────────────────────────────────────────
    with st.expander("➕ Registrar movimiento", expanded=True):
        with st.form("form_mov_caja", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            tipo = c1.selectbox("Tipo", CajaChicaDB.TIPOS_MOV)
            monto = c2.number_input("Monto ($)", min_value=0.01, step=10.0)
            categoria = c3.selectbox("Categoría", CajaChicaDB.CATEGORIAS)
            concepto = st.text_input("Concepto")
            if st.form_submit_button("Registrar"):
                if not concepto.strip():
                    st.error("El concepto no puede estar vacío.")
                else:
                    db.registrar_movimiento(sesion_id, tipo, monto, concepto, categoria)
                    st.success("Movimiento registrado.")
                    st.rerun()

    # ── Movimientos de la sesión ───────────────────────────────────────────
    movimientos = db.movimientos_sesion(sesion_id)
    if movimientos:
        df_mov = pd.DataFrame(movimientos)[["hora", "tipo", "concepto", "categoria", "monto"]]
        df_mov.columns = ["Hora", "Tipo", "Concepto", "Categoría", "Monto ($)"]
        st.dataframe(df_mov, use_container_width=True, hide_index=True)
    else:
        st.caption("Sin movimientos aún.")

    # ── Cierre de caja ────────────────────────────────────────────────────
    with st.expander("🔒 Cerrar caja"):
        with st.form("form_cierre_caja", clear_on_submit=True):
            fondo_contado = st.number_input(
                "Fondo contado ($)", min_value=0.0, step=100.0, value=float(saldo)
            )
            nota_cierre = st.text_input("Nota de cierre")
            if st.form_submit_button("Cerrar caja", type="primary"):
                resultado = db.cerrar_caja(sesion_id, fondo_contado, nota_cierre)
                diferencia = resultado["diferencia"]
                if abs(diferencia) > _UMBRAL_DIFERENCIA:
                    st.warning(
                        f"⚠️ Diferencia de **${diferencia:+,.2f}** supera el umbral de "
                        f"${_UMBRAL_DIFERENCIA:,.0f}. Revisá los movimientos."
                    )
                else:
                    st.success(
                        f"Caja cerrada. Diferencia: **${diferencia:+,.2f}**"
                    )
                st.rerun()


# ---------------------------------------------------------------------------
# Historial de sesiones
# ---------------------------------------------------------------------------

def _render_historial(db: CajaChicaDB) -> None:
    with st.expander("📋 Historial de sesiones"):
        sesiones = db.historial_sesiones(n=30)
        if not sesiones:
            st.caption("Sin sesiones registradas.")
            return
        df = pd.DataFrame(sesiones)
        df = df.rename(columns={
            "id": "ID", "fecha": "Fecha", "fondo_esperado": "Fondo inicial ($)",
            "fondo_contado": "Fondo contado ($)", "diferencia": "Diferencia ($)",
            "nota": "Nota", "estado": "Estado",
        })
        cols_show = ["ID", "Fecha", "Estado", "Fondo inicial ($)", "Fondo contado ($)", "Diferencia ($)", "Nota"]
        st.dataframe(df[cols_show], use_container_width=True, hide_index=True)
