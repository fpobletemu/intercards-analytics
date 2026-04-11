"""
editor_inventario.py
====================
Módulo para edición masiva del inventario y exportación al formato Tiendanube.

Funcionalidad:
  1. Presentar el inventario en una tabla editable (st.data_editor).
  2. Aplicar cambios masivos por filtro: cambiar precio, stock, categoría, etc.
  3. Exportar el inventario editado en el formato exacto del CSV de Tiendanube,
     listo para importar desde el panel de administración.

Formato de exportación:
  - La plantilla de Tiendanube (productos.csv) define las columnas exactas.
  - Se respetan los nombres de columna originales en español.
  - separador ; | encoding utf-8-sig (compatible con Excel Windows).

Columnas de la plantilla Tiendanube (productos.csv):
  Identificador de URL; Nombre; Categorías; Nombre de propiedad 1;
  Valor de propiedad 1; ...; Precio; Precio promocional; Peso (kg);
  Alto (cm); Ancho (cm); Profundidad (cm); Stock (Mirador);
  Stock (INTERCARDS Centro); SKU; Código de barras; Mostrar en mi tienda en línea;
  Envío sin cargo; Descripción; Tags; Título para SEO; Descripción para SEO;
  Marca; Producto Físico; MPN; Sexo; Rango de edad; Costo
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pandas as pd
import streamlit as st

from modules.utils import boton_descarga_csv, fmt_clp

# ---------------------------------------------------------------------------
# Columnas editables (campo interno → columna Tiendanube)
# ---------------------------------------------------------------------------

# Mapa de columnas internas (snake_case) a nombres de columna Tiendanube
COLUMNAS_EXPORTAR = {
    "url_id":           "Identificador de URL",
    "nombre":           "Nombre",
    "categorias":       "Categorías",
    "prop1_nombre":     "Nombre de propiedad 1",
    "prop1_valor":       "Valor de propiedad 1",
    "prop2_nombre":     "Nombre de propiedad 2",
    "prop2_valor":      "Valor de propiedad 2",
    "prop3_nombre":     "Nombre de propiedad 3",
    "prop3_valor":      "Valor de propiedad 3",
    "precio":           "Precio",
    "precio_promo":     "Precio promocional",
    "peso_kg":          "Peso (kg)",
    "alto_cm":          "Alto (cm)",
    "ancho_cm":         "Ancho (cm)",
    "profundidad_cm":   "Profundidad (cm)",
    "stock_mirador":    "Stock (Mirador)",
    "stock_centro":     "Stock (INTERCARDS Centro)",
    "sku":              "SKU",
    "codigo_barras":    "Código de barras",
    "mostrar_tienda":   "Mostrar en mi tienda en línea",
    "envio_sin_cargo":  "Envío sin cargo",
    "descripcion":      "Descripción",
    "tags":             "Tags",
    "seo_titulo":       "Título para SEO",
    "seo_descripcion":  "Descripción para SEO",
    "marca":            "Marca",
    "es_fisico":        "Producto Físico",
    "mpn":              "MPN (Número de pieza del fabricante)",
    "sexo":             "Sexo",
    "rango_edad":       "Rango de edad",
    "costo":            "Costo",
}

# Columnas que se muestran en la tabla de edición (las más relevantes)
COLUMNAS_EDITOR = [
    "nombre", "prop1_valor", "prop2_valor", "prop3_valor", "categorias",
    "precio", "precio_promo", "costo",
    "stock_mirador", "stock_centro", "stock_total",
    "peso_kg", "alto_cm", "ancho_cm", "profundidad_cm",
    "sku",
]

# Configuración de columnas para st.data_editor
CONFIG_COLUMNAS = {
    "nombre":          st.column_config.TextColumn("Nombre", width="large"),
    "prop1_valor":     st.column_config.TextColumn("Prop. 1", width="small"),
    "prop2_valor":     st.column_config.TextColumn("Prop. 2", width="small"),
    "prop3_valor":     st.column_config.TextColumn("Prop. 3", width="small"),
    "categorias":      st.column_config.TextColumn("Categorías", width="large"),
    "precio":          st.column_config.NumberColumn("Precio", format="$%d", min_value=0),
    "precio_promo":    st.column_config.NumberColumn("Precio Promo", format="$%d", min_value=0),
    "costo":           st.column_config.NumberColumn("Costo", format="$%d", min_value=0),
    "stock_mirador":   st.column_config.NumberColumn("Stock Mirador", min_value=0, step=1),
    "stock_centro":    st.column_config.NumberColumn("Stock Centro", min_value=0, step=1),
    "stock_total":     st.column_config.NumberColumn("Stock Total", disabled=True),
    "peso_kg":         st.column_config.NumberColumn("Peso (kg)", format="%.3f", min_value=0.0, step=0.001),
    "alto_cm":         st.column_config.NumberColumn("Alto (cm)", format="%.1f", min_value=0.0, step=0.1),
    "ancho_cm":        st.column_config.NumberColumn("Ancho (cm)", format="%.1f", min_value=0.0, step=0.1),
    "profundidad_cm":  st.column_config.NumberColumn("Prof. (cm)", format="%.1f", min_value=0.0, step=0.1),
    "sku":             st.column_config.TextColumn("SKU"),
}

# Grupos de campos para el cambio masivo
_GRUPOS_CAMPOS: dict[str, dict[str, str]] = {
    "💰 Precios": {
        "precio":       "Precio",
        "precio_promo": "Precio promo",
        "costo":        "Costo",
    },
    "📦 Stock": {
        "stock_mirador": "Stock Mirador",
        "stock_centro":  "Stock Centro",
    },
    "📐 Dimensiones / Peso": {
        "peso_kg":        "Peso (kg)",
        "alto_cm":        "Alto (cm)",
        "ancho_cm":       "Ancho (cm)",
        "profundidad_cm": "Profundidad (cm)",
    },
    "🔤 Propiedades": {
        "prop1_valor": "Prop. 1",
        "prop2_valor": "Prop. 2",
        "prop3_valor": "Prop. 3",
    },
    "🏷️ Categorías / SKU": {
        "categorias": "Categorías",
        "sku":        "SKU",
    },
}

# Grupos que usan texto libre (no operaciones numéricas)
_GRUPOS_TEXTO: set[str] = {"🔤 Propiedades", "🏷️ Categorías / SKU"}


# ---------------------------------------------------------------------------
# Helpers de filtro por niveles de categoría
# ---------------------------------------------------------------------------

def _opciones_nivel(df: pd.DataFrame, nivel: int, prefijos: list[str]) -> list[str]:
    """
    Devuelve los valores únicos del segmento `nivel` (0-indexed) de las
    categorías, incluyendo solo rutas cuyos primeros segmentos coincidan
    exactamente con `prefijos`.

    Args:
        df:       DataFrame con columna 'categorias'.
        nivel:    Índice del segmento a extraer (0 = primer nivel).
        prefijos: Lista de segmentos requeridos en posiciones 0..len-1.

    Returns:
        Lista ordenada de valores únicos sin duplicados.
    """
    opciones: set[str] = set()
    for cats_str in df["categorias"].dropna():
        for path in str(cats_str).split(","):
            segs = [s.strip() for s in path.split(">") if s.strip()]
            if len(segs) > nivel and all(
                i < len(segs) and segs[i] == p for i, p in enumerate(prefijos)
            ):
                opciones.add(segs[nivel])
    return sorted(opciones)


def _matches_categoria_niveles(cats_str: str, niveles: list[str]) -> bool:
    """
    Retorna True si alguna de las rutas en `cats_str` comienza con la
    secuencia exacta de `niveles`.

    Args:
        cats_str: String con una o más rutas separadas por coma
                  (ej: "TCG > Pokemon > Inglés, Sellado > PREVENTA").
        niveles:  Lista de segmentos seleccionados (ej: ["TCG", "Pokemon"]).

    Returns:
        True si al menos una ruta coincide; False en caso contrario.
        Si `niveles` está vacío siempre retorna True.
    """
    if not niveles:
        return True
    if not cats_str:
        return False
    for path in str(cats_str).split(","):
        segs = [s.strip() for s in path.split(">") if s.strip()]
        if len(segs) >= len(niveles) and all(
            segs[i] == n for i, n in enumerate(niveles)
        ):
            return True
    return False


# ---------------------------------------------------------------------------
# Render principal del editor
# ---------------------------------------------------------------------------

def render_editor(df_inv: pd.DataFrame, snapshot_id: int = 0) -> pd.DataFrame:
    """
    Renderiza la interfaz de edición masiva del inventario.

    Args:
        df_inv: DataFrame de inventario (output de cargar_inventario()).
        snapshot_id: ID del snapshot activo (para persistir ediciones por snapshot).

    Returns:
        DataFrame con los cambios aplicados por el usuario.
    """
    st.subheader("✏️ Editor de Inventario")

    # ---- Indicador de ediciones guardadas + botón reset -----------------
    from modules.database import InventarioEditsDB as _InvEditsDB

    _db_edits = _InvEditsDB()
    _n_edits = _db_edits.cantidad_cambios(snapshot_id)

    _hdr_cols = st.columns([5, 1])
    with _hdr_cols[0]:
        if _n_edits > 0:
            st.caption(
                f"✏️ {_n_edits} edición(es) guardada(s) — los cambios persisten al cerrar la app. "
                "Al terminar, descarga el CSV listo para importar a Tiendanube."
            )
        else:
            st.caption(
                "Filtra por categoría, aplica cambios masivos y edita directamente en la tabla. "
                "Los cambios se guardan automáticamente. "
                "Al terminar, descarga el CSV listo para importar a Tiendanube."
            )
    with _hdr_cols[1]:
        if _n_edits > 0 and st.button("🔄 Resetear", key="ed_reset_edits", type="secondary"):
            _db_edits.limpiar(snapshot_id)
            st.session_state.pop("df_inv_editado", None)
            st.rerun()

    # ---- Etiquetas de propiedades -------------------------------------
    def _prop_label(n: int) -> str:
        col = f"prop{n}_nombre"
        if col in df_inv.columns:
            v = df_inv[col].replace("", None).dropna()
            if not v.empty:
                return str(v.iloc[0])
        return f"Prop. {n}"

    _p1_label = _prop_label(1)
    _p2_label = _prop_label(2)
    _p3_label = _prop_label(3)

    # ---- Filtros fila 1: nombre + sin stock ----------------------------
    fcol1, fcol2 = st.columns([5, 1])
    with fcol1:
        filtro_nombre = st.text_input(
            "🔍 Buscar por nombre", "",
            placeholder="Ej: Booster, Pikachu...",
            key="ed_filtro_nombre",
        )
    with fcol2:
        mostrar_sin_stock = st.checkbox("Sin stock", value=False, key="ed_filtro_sinstock")

    # ---- Filtros fila 2: categorías cascading (3 niveles) ---------------
    _niv1_cur = st.session_state.get("ed_filtro_niv1", "Todas")
    _niv2_cur = st.session_state.get("ed_filtro_niv2", "Todas")

    opciones_niv1 = ["Todas"] + _opciones_nivel(df_inv, 0, [])
    opciones_niv2 = (
        ["Todas"] + _opciones_nivel(df_inv, 1, [_niv1_cur])
        if _niv1_cur != "Todas" else ["Todas"]
    )
    opciones_niv3 = (
        ["Todas"] + _opciones_nivel(df_inv, 2, [_niv1_cur, _niv2_cur])
        if _niv1_cur != "Todas" and _niv2_cur != "Todas" else ["Todas"]
    )

    for _key, _opts in [("ed_filtro_niv2", opciones_niv2), ("ed_filtro_niv3", opciones_niv3)]:
        if st.session_state.get(_key, "Todas") not in _opts:
            st.session_state.pop(_key, None)

    ncol1, ncol2, ncol3 = st.columns(3)
    with ncol1:
        filtro_niv1 = st.selectbox("🗂️ Categoría nivel 1", opciones_niv1, key="ed_filtro_niv1")
    with ncol2:
        filtro_niv2 = st.selectbox(
            "🗂️ Categoría nivel 2", opciones_niv2, key="ed_filtro_niv2",
            disabled=(filtro_niv1 == "Todas"),
        )
    with ncol3:
        filtro_niv3 = st.selectbox(
            "🗂️ Categoría nivel 3", opciones_niv3, key="ed_filtro_niv3",
            disabled=(filtro_niv2 == "Todas"),
        )

    # ---- Filtros fila 3: propiedades 1, 2, 3 (multiselect) --------------
    _opts_p1 = sorted(df_inv["prop1_valor"].replace("", None).dropna().unique().tolist()) \
        if "prop1_valor" in df_inv.columns else []
    _opts_p2 = sorted(df_inv["prop2_valor"].replace("", None).dropna().unique().tolist()) \
        if "prop2_valor" in df_inv.columns else []
    _opts_p3 = sorted(df_inv["prop3_valor"].replace("", None).dropna().unique().tolist()) \
        if "prop3_valor" in df_inv.columns else []

    _prop_active = [(f"🔤 {_p1_label}", _opts_p1, "ed_filtro_prop1")]
    if _opts_p2:
        _prop_active.append((f"🔤 {_p2_label}", _opts_p2, "ed_filtro_prop2"))
    if _opts_p3:
        _prop_active.append((f"🔤 {_p3_label}", _opts_p3, "ed_filtro_prop3"))

    _pcols = st.columns(len(_prop_active))
    _prop_sel: dict[str, list[str]] = {}
    for _pcol, (_plabel, _popts, _pkey) in zip(_pcols, _prop_active):
        with _pcol:
            _prop_sel[_pkey] = st.multiselect(_plabel, _popts, placeholder="Todos", key=_pkey)

    filtro_prop1 = _prop_sel.get("ed_filtro_prop1", [])
    filtro_prop2 = _prop_sel.get("ed_filtro_prop2", [])
    filtro_prop3 = _prop_sel.get("ed_filtro_prop3", [])

    # ---- Filtros numéricos (precio, costo, stock) ----------------------
    with st.expander("🔢 Filtros numéricos"):
        _fn1, _fn2, _fn3, _fn4, _fn5, _fn6 = st.columns(6)
        with _fn1:
            precio_min = st.number_input("💰 Precio mín.", min_value=0, value=0,
                                         step=1000, key="ed_filtro_precio_min")
        with _fn2:
            precio_max = st.number_input("💰 Precio máx.", min_value=0, value=0,
                                         step=1000, key="ed_filtro_precio_max",
                                         help="0 = sin límite superior")
        with _fn3:
            costo_min = st.number_input("🏷️ Costo mín.", min_value=0, value=0,
                                        step=1000, key="ed_filtro_costo_min")
        with _fn4:
            costo_max = st.number_input("🏷️ Costo máx.", min_value=0, value=0,
                                        step=1000, key="ed_filtro_costo_max",
                                        help="0 = sin límite superior")
        with _fn5:
            stock_min = st.number_input("📦 Stock mín.", min_value=0, value=0,
                                        step=1, key="ed_filtro_stock_min")
        with _fn6:
            stock_max = st.number_input("📦 Stock máx.", min_value=0, value=0,
                                        step=1, key="ed_filtro_stock_max",
                                        help="0 = sin límite superior")

    # ---- Aplicar todos los filtros -------------------------------------
    df_filtrado = df_inv.copy()

    if filtro_nombre:
        df_filtrado = df_filtrado[
            df_filtrado["nombre"].str.contains(filtro_nombre, case=False, na=False)
        ]

    _niveles_cat: list[str] = []
    for _n in [filtro_niv1, filtro_niv2, filtro_niv3]:
        if _n == "Todas":
            break
        _niveles_cat.append(_n)
    if _niveles_cat:
        df_filtrado = df_filtrado[
            df_filtrado["categorias"].apply(
                lambda cats: _matches_categoria_niveles(cats or "", _niveles_cat)
            )
        ]

    if filtro_prop1 and "prop1_valor" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["prop1_valor"].isin(filtro_prop1)]
    if filtro_prop2 and "prop2_valor" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["prop2_valor"].isin(filtro_prop2)]
    if filtro_prop3 and "prop3_valor" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["prop3_valor"].isin(filtro_prop3)]

    if mostrar_sin_stock and "stock_total" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["stock_total"] == 0]
    if precio_min > 0 and "precio" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["precio"] >= precio_min]
    if precio_max > 0 and "precio" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["precio"] <= precio_max]
    if costo_min > 0 and "costo" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["costo"] >= costo_min]
    if costo_max > 0 and "costo" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["costo"] <= costo_max]
    if stock_min > 0 and "stock_total" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["stock_total"] >= stock_min]
    if stock_max > 0 and "stock_total" in df_filtrado.columns:
        df_filtrado = df_filtrado[df_filtrado["stock_total"] <= stock_max]

    # ---- Resumen del filtro -------------------------------------------
    filtros_activos = []
    if filtro_nombre:   filtros_activos.append(f'nombre contiene "{filtro_nombre}"')
    if _niveles_cat:    filtros_activos.append(f"cat. = {' > '.join(_niveles_cat)}")
    if filtro_prop1:    filtros_activos.append(f"{_p1_label} ∈ {{{', '.join(filtro_prop1)}}}")
    if filtro_prop2:    filtros_activos.append(f"{_p2_label} ∈ {{{', '.join(filtro_prop2)}}}")
    if filtro_prop3:    filtros_activos.append(f"{_p3_label} ∈ {{{', '.join(filtro_prop3)}}}")
    if mostrar_sin_stock: filtros_activos.append("sin stock")
    if precio_min > 0:  filtros_activos.append(f"precio ≥ ${precio_min:,}")
    if precio_max > 0:  filtros_activos.append(f"precio ≤ ${precio_max:,}")
    if costo_min > 0:   filtros_activos.append(f"costo ≥ ${costo_min:,}")
    if costo_max > 0:   filtros_activos.append(f"costo ≤ ${costo_max:,}")
    if stock_min > 0:   filtros_activos.append(f"stock ≥ {stock_min}")
    if stock_max > 0:   filtros_activos.append(f"stock ≤ {stock_max}")
    resumen_filtro = " · ".join(filtros_activos) if filtros_activos else "Sin filtros activos"
    st.caption(f"**{len(df_filtrado)}** de **{len(df_inv)}** variantes · {resumen_filtro}")

    # ---- Cambio masivo (siempre visible, aplica al filtro) -------------
    with st.expander("⚡ Cambio Masivo (aplica al filtro actual)", expanded=True):
        _render_cambio_masivo(df_filtrado, df_inv)

    # ---- Tabla editable ------------------------------------------------
    cols_mostrar = [c for c in COLUMNAS_EDITOR if c in df_filtrado.columns]
    col_config = {k: v for k, v in CONFIG_COLUMNAS.items() if k in cols_mostrar}

    df_editado = st.data_editor(
        df_filtrado[cols_mostrar],
        column_config=col_config,
        width="stretch",
        num_rows="fixed",
        key="editor_inv",
        hide_index=True,
    )

    # Actualizar stock_total tras edición
    if "stock_mirador" in df_editado.columns and "stock_centro" in df_editado.columns:
        df_editado["stock_total"] = (
            df_editado["stock_mirador"].fillna(0) +
            df_editado["stock_centro"].fillna(0)
        ).astype(int)

    # Propagar cambios al df completo
    df_resultado = _aplicar_cambios(df_inv, df_filtrado.index, df_editado)

    # ---- Botones de descarga -------------------------------------------
    st.divider()
    _render_descarga(df_resultado)

    return df_resultado


# ---------------------------------------------------------------------------
# Cambio masivo
# ---------------------------------------------------------------------------

def _render_cambio_masivo(df_filtrado: pd.DataFrame, df_completo: pd.DataFrame):
    """Panel de cambio masivo agrupado por tipo de campo."""
    n = len(df_filtrado)
    if n == 0:
        st.info("El filtro no tiene resultados — ajusta los filtros para seleccionar variantes.")
        return

    st.markdown(
        f"<div style='font-size:0.83rem; color:#6B7A8D; margin-bottom:0.5rem;'>"
        f"⚡ <strong>Cambio masivo</strong> — se aplicará a las "
        f"<strong>{n} variante(s)</strong> del filtro actual"
        f"</div>",
        unsafe_allow_html=True,
    )

    grupo_tabs = st.tabs(list(_GRUPOS_CAMPOS.keys()))

    for tab_widget, (grupo_label, campos_grupo) in zip(grupo_tabs, _GRUPOS_CAMPOS.items()):
        with tab_widget:
            campos_disponibles = {
                k: v for k, v in campos_grupo.items() if k in df_completo.columns
            }
            if not campos_disponibles:
                st.caption("No hay campos disponibles para este grupo.")
                continue

            es_texto = grupo_label in _GRUPOS_TEXTO

            if es_texto:
                # Campos de texto: solo "Establecer valor" con text_input
                valor_texto = st.text_input(
                    "Nuevo valor (texto)",
                    key=f"cm_val_{grupo_label}",
                    placeholder="Ingresa el valor a establecer en todas las variantes filtradas...",
                )
                tipo_op = "Establecer valor"
            else:
                # Campos numéricos: selectbox de operación + number_input
                if "Precio" in grupo_label:
                    ops  = ["Establecer valor", "Aumentar %", "Reducir %"]
                    step = 1.0
                    fmt  = "%.0f"
                elif "Stock" in grupo_label:
                    ops  = ["Establecer valor", "Aumentar cantidad", "Reducir cantidad"]
                    step = 1.0
                    fmt  = "%.0f"
                else:
                    ops  = ["Establecer valor"]
                    step = 0.001
                    fmt  = "%.3f"

                mc1, mc2 = st.columns([3, 2])
                with mc1:
                    tipo_op = st.selectbox(
                        "Operación",
                        ops,
                        key=f"cm_op_{grupo_label}",
                    )
                with mc2:
                    valor_op = st.number_input(
                        "Valor",
                        min_value=0.0,
                        value=0.0,
                        step=step,
                        format=fmt,
                        key=f"cm_val_num_{grupo_label}",
                    )

            st.markdown("**Aplicar a:**")
            check_cols = st.columns(min(len(campos_disponibles), 5))
            seleccionados: dict[str, bool] = {}
            for col_w, (campo, etiqueta) in zip(check_cols, campos_disponibles.items()):
                with col_w:
                    seleccionados[campo] = st.checkbox(
                        etiqueta, value=True, key=f"cm_chk_{grupo_label}_{campo}"
                    )

            campos_aplicar = [c for c, sel in seleccionados.items() if sel]

            if st.button(
                f"✅ Aplicar a {n} variante(s)",
                type="primary",
                key=f"cm_btn_{grupo_label}",
                disabled=(len(campos_aplicar) == 0),
            ):
                indices = df_filtrado.index
                for campo in campos_aplicar:
                    if es_texto:
                        df_completo.loc[indices, campo] = valor_texto
                    else:
                        col_actual = df_completo.loc[indices, campo]
                        if tipo_op == "Establecer valor":
                            df_completo.loc[indices, campo] = valor_op
                        elif tipo_op == "Aumentar %":
                            df_completo.loc[indices, campo] = (
                                col_actual * (1 + valor_op / 100)
                            ).round(0)
                        elif tipo_op == "Reducir %":
                            df_completo.loc[indices, campo] = (
                                col_actual * (1 - valor_op / 100)
                            ).round(0)
                        elif tipo_op == "Aumentar cantidad":
                            df_completo.loc[indices, campo] = (
                                col_actual + valor_op
                            ).clip(lower=0)
                        elif tipo_op == "Reducir cantidad":
                            df_completo.loc[indices, campo] = (
                                col_actual - valor_op
                            ).clip(lower=0)

                campos_str = ", ".join(campos_disponibles[c] for c in campos_aplicar)
                st.success(
                    f"✅ '{tipo_op}' aplicado en **{campos_str}** "
                    f"a **{len(indices)} variante(s)**."
                )
                st.rerun()


# ---------------------------------------------------------------------------
# Aplicar cambios al DataFrame completo
# ---------------------------------------------------------------------------

def _aplicar_cambios(
    df_original: pd.DataFrame,
    indices_filtrados: pd.Index,
    df_editado: pd.DataFrame,
) -> pd.DataFrame:
    """Propaga los cambios del editor al DataFrame original."""
    df_resultado = df_original.copy()
    cols_editables = [c for c in df_editado.columns if c != "stock_total"]
    for col in cols_editables:
        if col in df_resultado.columns:
            df_resultado.loc[indices_filtrados, col] = df_editado[col].values
    if "stock_mirador" in df_resultado.columns and "stock_centro" in df_resultado.columns:
        df_resultado["stock_total"] = (
            df_resultado["stock_mirador"].fillna(0) +
            df_resultado["stock_centro"].fillna(0)
        ).astype(int)
    return df_resultado


# ---------------------------------------------------------------------------
# Exportar al formato Tiendanube
# ---------------------------------------------------------------------------

def exportar_tiendanube(
    df: pd.DataFrame,
    ruta_original: Optional[Path] = None,
) -> pd.DataFrame:
    """
    Convierte el DataFrame interno al formato CSV de Tiendanube para importar.

    Estrategia principal: usa el archivo original de Tiendanube como base y
    aplica solo los cambios del editor (precio, stock, costo, SKU, nombre,
    categorías). Todo lo demás (descripciones HTML, SEO, metadatos) queda
    exactamente igual que en el archivo original, sin ningún riesgo de corrupción.

    Estrategia de respaldo (cuando no hay archivo original o los tamaños no
    coinciden): reconstruye el CSV completo a partir del DataFrame interno,
    respetando la estructura multi-variante de Tiendanube.

    Returns:
        DataFrame listo para exportar como CSV con sep=';'.
    """
    # ── Intentar estrategia: merge sobre el archivo original ──────────────────
    from modules.data_loader import _ultimo_archivo, PATRON_INVENTARIO  # noqa

    if ruta_original is None:
        ruta_original = _ultimo_archivo(PATRON_INVENTARIO)

    if ruta_original is not None and Path(ruta_original).exists() and len(df) > 0:
        df_orig = pd.read_csv(
            ruta_original, sep=";", encoding="latin-1", dtype=str,
        ).fillna("")

        if len(df_orig) == len(df):
            df_exp = df_orig.copy()

            # ── Campos numéricos (reemplaza columna completa) ──────────────
            for col_int, col_tn in [
                ("precio",       "Precio"),
                ("precio_promo", "Precio promocional"),
                ("costo",        "Costo"),
            ]:
                if col_int not in df.columns:
                    continue
                # Buscar columna en df_exp (ignora ligeras variaciones de nombre)
                col_dest = next(
                    (c for c in df_exp.columns if c.lower() == col_tn.lower()),
                    col_tn,
                )
                if col_dest not in df_exp.columns:
                    continue
                df_exp[col_dest] = df[col_int].apply(
                    lambda v: f"{float(v):.2f}" if pd.notna(v) and float(v) > 0 else ""
                ).values

            # ── Stock (preserva "ND" cuando el usuario no lo modificó) ─────
            for col_int, col_tn in [
                ("stock_mirador", "Stock (Mirador)"),
                ("stock_centro",  "Stock (INTERCARDS Centro)"),
            ]:
                if col_int not in df.columns or col_tn not in df_exp.columns:
                    continue
                orig_vals = df_orig[col_tn].astype(str).str.strip()
                new_ints  = df[col_int]
                # Mantener "ND" solo cuando el stock no fue modificado (sigue en 0)
                result = orig_vals.copy()
                mask_update = ~((orig_vals.str.upper() == "ND") & (new_ints == 0))
                result[mask_update] = new_ints[mask_update].apply(
                    lambda v: str(int(float(v)))
                ).values
                df_exp[col_tn] = result.values

            # ── SKU ────────────────────────────────────────────────────────
            if "sku" in df.columns and "SKU" in df_exp.columns:
                df_exp["SKU"] = df["sku"].fillna("").astype(str).values

            # ── Campos de texto (solo actualiza filas que originalmente
            #    tenían valor, preservando la estructura multi-variante) ─────
            for col_int, col_tn in [
                ("nombre",    "Nombre"),
                ("categorias", "Categorías"),
            ]:
                if col_int not in df.columns:
                    continue
                col_dest = next(
                    (c for c in df_exp.columns if c.lower() == col_tn.lower()),
                    col_tn,
                )
                if col_dest not in df_exp.columns:
                    continue
                orig_vals = df_orig[col_dest].astype(str).str.strip()
                new_vals  = df[col_int].fillna("").astype(str)
                # Solo sobreescribir las filas donde el original tenía dato
                # (primera variante de cada producto), dejando vacías las demás.
                mask_had_value = orig_vals != ""
                df_exp.loc[mask_had_value, col_dest] = new_vals[mask_had_value].values

            return df_exp

    # ── Respaldo: reconstrucción completa ─────────────────────────────────────
    df_exp = pd.DataFrame()

    for col_int, col_tn in COLUMNAS_EXPORTAR.items():
        if col_int in df.columns:
            df_exp[col_tn] = df[col_int]
        else:
            df_exp[col_tn] = ""

    # En Tiendanube, la primera variante tiene nombre y descripción;
    # las variantes adicionales del mismo producto los dejan en blanco.
    cols_solo_primera = [
        "Nombre", "Categorías", "Descripción", "Tags",
        "Título para SEO", "Descripción para SEO",
        "Marca", "Producto Físico", "Mostrar en mi tienda en línea",
        "Envío sin cargo",
    ]
    mask_primera = df.duplicated(subset="url_id", keep="first")
    for col in cols_solo_primera:
        if col in df_exp.columns:
            df_exp.loc[mask_primera, col] = ""

    # La primera fila de cada producto lleva el Identificador de URL;
    # las adicionales lo dejan en blanco (así lo espera Tiendanube).
    df_exp.loc[mask_primera, "Identificador de URL"] = ""

    # Formatear precios como string con punto decimal
    for col in ["Precio", "Precio promocional", "Costo"]:
        if col in df_exp.columns:
            df_exp[col] = df_exp[col].apply(
                lambda v: f"{float(v):.2f}" if str(v).strip() not in ("", "nan") else ""
            )

    return df_exp


def _render_descarga(df: pd.DataFrame):
    """Renderiza los botones de descarga del inventario."""
    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**📥 Exportar para Tiendanube**")
        st.caption("CSV listo para importar desde Tiendanube → Productos → Importar")
        df_export = exportar_tiendanube(df)
        boton_descarga_csv(
            df_export,
            "inventario_tiendanube.csv",
            label="⬇️ Descargar CSV Tiendanube",
            sep=";",
            encoding="utf-8-sig",
        )

    with col2:
        st.markdown("**📊 Exportar inventario completo**")
        st.caption("CSV con todos los campos internos para análisis")
        boton_descarga_csv(
            df,
            "inventario_completo.csv",
            label="⬇️ Descargar inventario completo",
        )
