"""
pages/sidebar.py
================
Renderiza el panel lateral y construye el AppContext compartido.

Responsabilidades:
  1. Mostrar el logo y el selector de snapshots.
  2. Proveer los presets de fecha y el selector de granularidad.
  3. Cargar (con caché) los DataFrames de ventas e inventario.
  4. Devolver el AppContext que consumirán las páginas.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from modules.data_loader import cargar_inventario, cargar_ventas
from modules.database import SnapshotDB
from modules.utils import logo_b64
from modules.pages._context import AppContext


# ---------------------------------------------------------------------------
# Caché de datos — invalidada automáticamente si cambia la ruta fuente
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def _get_ventas(ruta: str) -> pd.DataFrame:
    return cargar_ventas(Path(ruta))


@st.cache_data(show_spinner=False)
def _get_inventario(ruta: str) -> pd.DataFrame:
    return cargar_inventario(Path(ruta))


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_sidebar() -> AppContext:
    """Renderiza el sidebar y devuelve el AppContext con datos y fechas."""

    _snap_db = SnapshotDB()
    _snaps_lista = _snap_db.listar()

    # ── Inicializar snapshot activo ───────────────────────────────────────
    if "snapshot_id_activo" not in st.session_state:
        if _snaps_lista:
            st.session_state["snapshot_id_activo"] = _snaps_lista[0]["id"]
        else:
            st.session_state["snapshot_id_activo"] = None

    _snap_activo_id = st.session_state["snapshot_id_activo"]
    _snap_activo = _snap_db.obtener(_snap_activo_id) if _snap_activo_id else None

    # ── Sidebar UI ────────────────────────────────────────────────────────
    with st.sidebar:
        _logo = logo_b64()
        if _logo:
            st.markdown(
                f'<div style="padding:1.4rem 1.2rem 1rem;text-align:center;">'
                f'<img src="data:image/png;base64,{_logo}" '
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

        # Snapshot activo
        if _snap_activo:
            _ts_disp = _snap_activo["timestamp"][:16].replace("T", " ")
            st.markdown("**Snapshot activo**")
            st.caption(f"📅 {_ts_disp}  —  {_snap_activo['nombre']}")
        else:
            st.caption("Sin snapshot activo. Ve a **⚙️ Configuración → Archivos** para subir datos.")

        # Cambiar snapshot desde la barra lateral
        if _snaps_lista:
            st.markdown("**Cambiar snapshot:**")
            for _s in _snaps_lista[:8]:
                _ts_s = _s["timestamp"][:16].replace("T", " ")
                _label = f"{_ts_s}  —  {_s['nombre']}"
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

        # ── Filtro global de fecha ────────────────────────────────────────
        _hoy = pd.Timestamp.today().normalize()
        if "gf_inicio" not in st.session_state:
            st.session_state["gf_inicio"] = (_hoy - pd.Timedelta(days=29)).date()
            st.session_state["gf_fin"] = _hoy.date()
            st.session_state["gf_preset"] = "30 días"
            st.session_state["gf_gen"] = 0
            st.session_state["gf_gran"] = "ME"

        st.markdown("### 📅 Período de análisis")
        _mes_ini = _hoy.replace(day=1)
        _mes_ant = (_mes_ini - pd.Timedelta(days=1)).replace(day=1)
        _mes_ant_fin = _mes_ini - pd.Timedelta(days=1)
        _3m = (_hoy - pd.DateOffset(months=3) + pd.Timedelta(days=1)).normalize()
        _anio = _hoy.replace(month=1, day=1)

        # Fecha mínima de datos (para preset "Todo")
        _min_data = pd.Timestamp("2020-01-01")
        if _snap_activo:
            try:
                _df_v_tmp = _get_ventas(_snap_activo["ruta_ventas"])
                if "fecha" in _df_v_tmp.columns:
                    _min_tmp = _df_v_tmp["fecha"].min()
                    if pd.notna(_min_tmp):
                        _min_data = _min_tmp.normalize()
            except Exception:
                pass

        _PRESETS = [
            ("Hoy", _hoy, _hoy),
            ("Ayer", _hoy - pd.Timedelta(days=1), _hoy - pd.Timedelta(days=1)),
            ("7 días", _hoy - pd.Timedelta(days=6), _hoy),
            ("30 días", _hoy - pd.Timedelta(days=29), _hoy),
            ("Este mes", _mes_ini, _hoy),
            ("Mes ant.", _mes_ant, _mes_ant_fin),
            ("3 meses", _3m, _hoy),
            ("Este año", _anio, _hoy),
            ("Todo", _min_data, _hoy),
        ]

        for _i in range(0, len(_PRESETS), 2):
            _pair = _PRESETS[_i : _i + 2]
            _pcols = st.columns(len(_pair))
            for _pc, (_lbl, _ps, _pe) in zip(_pcols, _pair):
                with _pc:
                    if st.button(
                        _lbl,
                        key=f"gfp_{_lbl}",
                        type="primary" if st.session_state.get("gf_preset") == _lbl else "secondary",
                        width="stretch",
                    ):
                        st.session_state["gf_inicio"] = _ps.date()
                        st.session_state["gf_fin"] = _pe.date()
                        st.session_state["gf_preset"] = _lbl
                        st.session_state["gf_gen"] = st.session_state.get("gf_gen", 0) + 1
                        st.rerun()

        _gen = st.session_state.get("gf_gen", 0)
        _fi_sb = st.date_input(
            "Desde",
            value=st.session_state["gf_inicio"],
            key=f"gf_desde_{_gen}",
        )
        _ff_sb = st.date_input(
            "Hasta",
            value=st.session_state["gf_fin"],
            min_value=_fi_sb,
            key=f"gf_hasta_{_gen}",
        )
        if _fi_sb != st.session_state["gf_inicio"] or _ff_sb != st.session_state["gf_fin"]:
            st.session_state["gf_inicio"] = _fi_sb
            st.session_state["gf_fin"] = _ff_sb
            st.session_state["gf_preset"] = None

        _GRAN_OPTS = ["Día", "Semana", "Mes", "Trimestre", "Año"]
        _GRAN_MAP = {"Día": "D", "Semana": "W", "Mes": "ME", "Trimestre": "QE", "Año": "YE"}
        _GRAN_INV = {v: k for k, v in _GRAN_MAP.items()}
        _gran_lbl = _GRAN_INV.get(st.session_state.get("gf_gran", "ME"), "Mes")
        _gran_sel = st.selectbox(
            "Granularidad de gráficos",
            _GRAN_OPTS,
            index=_GRAN_OPTS.index(_gran_lbl),
            key="gf_gran_select",
            help="Define cómo se agrupan los datos temporales en todos los gráficos",
        )
        st.session_state["gf_gran"] = _GRAN_MAP[_gran_sel]

        st.divider()
        st.caption("Intercards Analytics v1.0")

    # ── Cargar datos desde el snapshot activo ─────────────────────────────
    df_ventas: pd.DataFrame | None = None
    df_inventario: pd.DataFrame | None = None
    error_ventas: str | None = None
    error_inventario: str | None = None
    ruta_inv_original: Path | None = None

    if _snap_activo:
        try:
            df_ventas = _get_ventas(_snap_activo["ruta_ventas"])
        except Exception as _e:
            error_ventas = str(_e)

        try:
            df_inventario = _get_inventario(_snap_activo["ruta_inventario"])
            ruta_inv_original = Path(_snap_activo["ruta_inventario"])
        except Exception as _e:
            error_inventario = str(_e)

    return AppContext(
        df_ventas=df_ventas,
        df_inventario=df_inventario,
        error_ventas=error_ventas,
        error_inventario=error_inventario,
        snap_activo=_snap_activo,
        snap_activo_id=_snap_activo_id,
        ruta_inv_original=ruta_inv_original,
        fecha_inicio=pd.Timestamp(st.session_state["gf_inicio"]),
        fecha_fin=pd.Timestamp(st.session_state["gf_fin"]),
        granularidad=st.session_state.get("gf_gran", "ME"),
    )
