"""
conteo_stock.py
===============
Módulo de conteo físico de stock.

Permite cargar una planilla con el conteo real de productos, compararla
contra el inventario cargado en la app, visualizar diferencias y aplicar
ajustes al stock.

El CSV de conteo debe tener ``nombre`` y las columnas de conteo.  Además puede
incluir columnas de variantes (``idioma``, ``prop2_valor``, ``prop3_valor``)
para identificar cada variante de forma precisa.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from io import StringIO
from typing import Optional

import pandas as pd
import streamlit as st

from modules.utils import (
    boton_descarga_csv,
    fmt_num,
    section_header,
    alert_callout,
    empty_state,
    kpi_card,
    COLORES,
    ic_divider,
)

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

_COLS_VARIANTES = ["prop1_valor", "prop2_valor", "prop3_valor"]

# Maps variant value column → property name column in df_inv
_VARIANTE_NOMBRE_COL = {
    "prop1_valor": "prop1_nombre",
    "prop2_valor": "prop2_nombre",
    "prop3_valor": "prop3_nombre",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _detectar_variantes(df: pd.DataFrame) -> list[str]:
    """Columnas de variantes presentes en *df* con al menos un valor no vacío."""
    result: list[str] = []
    for c in _COLS_VARIANTES:
        if c in df.columns and df[c].fillna("").astype(str).str.strip().ne("").any():
            result.append(c)
    return result


def _display_nombre_variante(df_inv: pd.DataFrame, col: str) -> str:
    """Returns the human-readable property name for a variant value column.

    Reads the matching prop_nombre column from df_inv (e.g., prop2_nombre for
    prop2_valor). Falls back to a title-cased column name if not found.
    """
    nombre_col = _VARIANTE_NOMBRE_COL.get(col)
    if nombre_col and nombre_col in df_inv.columns:
        vals = df_inv[nombre_col].replace("", pd.NA).dropna()
        if not vals.empty:
            return str(vals.iloc[0])
    return col.replace("_", " ").title()


def _build_key(df: pd.DataFrame, cols_var: list[str]) -> pd.Series:
    """Construye una clave de matching a partir de nombre + columnas variantes."""
    key = df["nombre"].str.strip().str.lower()
    for col in cols_var:
        key = key + "|" + df[col].fillna("").str.strip().str.lower()
    return key


def generar_plantilla(df_inv: pd.DataFrame) -> pd.DataFrame:
    """Genera la plantilla de conteo pre-llenada con los productos del inventario."""
    cols_var = _detectar_variantes(df_inv)
    plantilla = df_inv[["nombre"] + cols_var].copy()
    plantilla["conteo_mirador"] = ""
    plantilla["conteo_centro"] = ""
    return plantilla


def _df_conteo_from_editor(edited: pd.DataFrame) -> pd.DataFrame:
    """Convierte la salida del data_editor al formato esperado por comparar_conteo."""
    df = edited.copy()
    for col in ("conteo_mirador", "conteo_centro"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = float("nan")
    df["nombre"] = df["nombre"].astype(str).str.strip()
    for col in _COLS_VARIANTES:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str).str.strip()
    return df


def parsear_conteo(contenido: bytes) -> pd.DataFrame:
    """Parsea el CSV de conteo subido por el usuario.

    Soporta separador ``;`` o ``,``, encoding ``utf-8`` o ``latin-1``.
    """
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            texto = contenido.decode(encoding)
            break
        except (UnicodeDecodeError, ValueError):
            continue
    else:
        raise ValueError("No se pudo decodificar el archivo. Usa UTF-8 o Latin-1.")

    sep = ";" if ";" in texto.split("\n")[0] else ","

    df = pd.read_csv(StringIO(texto), sep=sep, dtype=str)

    # Normalizar nombres de columna
    df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_")

    if "nombre" not in df.columns:
        raise ValueError("Falta la columna obligatoria: 'nombre'")

    # Convertir conteos a numérico, rellenar vacíos con NaN (se ignoran)
    for col in ("conteo_mirador", "conteo_centro"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = float("nan")

    df["nombre"] = df["nombre"].astype(str).str.strip()
    for col in _COLS_VARIANTES:
        if col in df.columns:
            df[col] = df[col].fillna("").astype(str).str.strip()

    return df


def sugerir_nombre(
    nombre: str,
    prop1_valor: str,
    nombres_inv: list[str],
    umbral: float = 0.5,
) -> tuple[str, float] | None:
    """Busca el nombre más similar en el inventario usando SequenceMatcher.

    Args:
        nombre: nombre del producto del conteo.
        prop1_valor: valor de propiedad 1 del conteo (se ignora para el matching).
        nombres_inv: lista de nombres únicos del inventario.
        umbral: similitud mínima (0-1) para considerar una sugerencia.

    Returns:
        Tupla (nombre_sugerido, score) o None si no hay match suficiente.
    """
    nombre_lower = nombre.strip().lower()
    mejor = None
    mejor_score = 0.0

    for inv_nombre in nombres_inv:
        score = SequenceMatcher(None, nombre_lower, inv_nombre.strip().lower()).ratio()
        if score > mejor_score:
            mejor_score = score
            mejor = inv_nombre

    if mejor is not None and mejor_score >= umbral:
        return (mejor, mejor_score)
    return None


def validar_matching(
    df_inv: pd.DataFrame,
    df_conteo: pd.DataFrame,
) -> dict:
    """Valida qué productos del conteo hacen match con el inventario.

    Retorna un dict con:
      matched         : DataFrame — filas del conteo que matchearon (con columna idx_inv)
      unmatched       : DataFrame — filas del conteo que NO matchearon, con sugerencia
      total_conteo    : int
      total_matched   : int
      total_unmatched : int
      cols_variantes  : list[str] — columnas de variantes usadas en el matching
    """
    cols_var_inv = _detectar_variantes(df_inv)
    cols_var_conteo = _detectar_variantes(df_conteo)
    cols_var = [c for c in cols_var_inv if c in cols_var_conteo]

    inv = df_inv[["nombre"] + cols_var].copy()
    inv["_key"] = _build_key(inv, cols_var)
    inv["idx_inv"] = inv.index

    conteo = df_conteo.copy()
    for col in cols_var:
        if col not in conteo.columns:
            conteo[col] = ""
    conteo["_key"] = _build_key(conteo, cols_var)

    # Matched: inner join
    matched = conteo.merge(inv[["_key", "idx_inv"]], on="_key", how="inner")
    # Unmatched: left anti-join
    unmatched = conteo[~conteo["_key"].isin(inv["_key"])].copy()

    matched = matched.drop(columns=["_key"])
    unmatched = unmatched.drop(columns=["_key"])

    # Buscar sugerencias para los que no matchearon
    if not unmatched.empty:
        nombres_inv = df_inv["nombre"].dropna().unique().tolist()
        sugerencias = []
        scores = []
        for _, row in unmatched.iterrows():
            resultado = sugerir_nombre(row["nombre"], row.get("prop1_valor", ""), nombres_inv)
            if resultado:
                sugerencias.append(resultado[0])
                scores.append(round(resultado[1] * 100))
            else:
                sugerencias.append("")
                scores.append(0)
        unmatched = unmatched.copy()
        unmatched["sugerencia"] = sugerencias
        unmatched["similitud_%"] = scores

    return {
        "matched": matched.reset_index(drop=True),
        "unmatched": unmatched.reset_index(drop=True),
        "total_conteo": len(df_conteo),
        "total_matched": len(matched),
        "total_unmatched": len(unmatched),
        "cols_variantes": cols_var,
    }


def comparar_conteo(
    df_inv: pd.DataFrame,
    df_conteo: pd.DataFrame,
) -> pd.DataFrame:
    """Compara el conteo físico con el inventario y devuelve un DataFrame de diferencias.

    Matching: nombre + columnas de variantes comunes (case-insensitive, stripped).

    Columnas del resultado:
      nombre, [variantes...], stock_mirador, stock_centro, stock_total,
      conteo_mirador, conteo_centro, conteo_total,
      dif_mirador, dif_centro, dif_total, idx_inv
    """
    cols_var_inv = _detectar_variantes(df_inv)
    cols_var_conteo = _detectar_variantes(df_conteo)
    cols_var = [c for c in cols_var_inv if c in cols_var_conteo]

    inv = df_inv[["nombre"] + cols_var + ["stock_mirador", "stock_centro", "stock_total"]].copy()
    inv["_key"] = _build_key(inv, cols_var)
    inv["idx_inv"] = inv.index

    conteo_cols = ["nombre"] + [c for c in cols_var if c in df_conteo.columns] + ["conteo_mirador", "conteo_centro"]
    conteo = df_conteo[conteo_cols].copy()
    for col in cols_var:
        if col not in conteo.columns:
            conteo[col] = ""
    conteo["_key"] = _build_key(conteo, cols_var)

    # Merge por clave
    merged = conteo.merge(inv, on="_key", how="inner", suffixes=("_conteo", "_inv"))

    if merged.empty:
        return pd.DataFrame(columns=[
            "nombre"] + cols_var + [
            "stock_mirador", "stock_centro", "stock_total",
            "conteo_mirador", "conteo_centro", "conteo_total",
            "dif_mirador", "dif_centro", "dif_total", "idx_inv",
        ])

    resultado = pd.DataFrame()
    resultado["nombre"] = merged["nombre_inv"]
    for col in cols_var:
        resultado[col] = merged[f"{col}_inv"]
    resultado["stock_mirador"] = merged["stock_mirador"].astype(int)
    resultado["stock_centro"] = merged["stock_centro"].astype(int)
    resultado["stock_total"] = merged["stock_total"].astype(int)
    resultado["conteo_mirador"] = merged["conteo_mirador"].astype(float)
    resultado["conteo_centro"] = merged["conteo_centro"].astype(float)
    resultado["conteo_total"] = resultado["conteo_mirador"].fillna(0) + resultado["conteo_centro"].fillna(0)
    resultado["dif_mirador"] = resultado["conteo_mirador"] - resultado["stock_mirador"]
    resultado["dif_centro"] = resultado["conteo_centro"] - resultado["stock_centro"]
    resultado["dif_total"] = resultado["conteo_total"] - resultado["stock_total"]
    resultado["idx_inv"] = merged["idx_inv"].values

    # Convertir conteos a int donde no sean NaN
    for col in ("conteo_mirador", "conteo_centro", "conteo_total",
                "dif_mirador", "dif_centro", "dif_total"):
        resultado[col] = resultado[col].astype("Int64")

    return resultado.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_conteo_stock(df_inv: pd.DataFrame) -> Optional[pd.DataFrame]:
    """Renderiza la UI de conteo de stock. Retorna el df_inv actualizado si se aplican cambios."""

    section_header("Conteo físico de stock", icono="📋")
    st.caption(
        "Completa las cantidades contadas directamente en la tabla o importa un CSV. "
        "La app comparará el conteo con el inventario actual y mostrará las diferencias."
    )

    cols_var_inv = _detectar_variantes(df_inv)

    # ── Tabla de conteo editable en la app ─────────────────────────────
    section_header("Lista de productos para contar", icono="📝")

    _base_key = f"conteo_editor_{len(df_inv)}_{hash(str(df_inv.columns.tolist()))}"

    # Construir el df base para el editor: nombre + variantes + stock actual (ref) + conteo vacío
    cols_template = ["nombre"] + cols_var_inv
    df_editor_base = df_inv[cols_template + ["stock_mirador", "stock_centro"]].copy()
    df_editor_base = df_editor_base.sort_values(cols_template, ignore_index=True)
    df_editor_base["conteo_mirador"] = pd.array([pd.NA] * len(df_editor_base), dtype="Int64")
    df_editor_base["conteo_centro"]  = pd.array([pd.NA] * len(df_editor_base), dtype="Int64")

    # Column config: nombre + variantes de solo lectura, stock de referencia, conteo editable
    _col_cfg: dict = {
        "nombre": st.column_config.TextColumn("Producto", disabled=True, width="large"),
        "stock_mirador": st.column_config.NumberColumn("Stock Mirador (actual)", disabled=True),
        "stock_centro":  st.column_config.NumberColumn("Stock Centro (actual)", disabled=True),
        "conteo_mirador": st.column_config.NumberColumn(
            "Conteo Mirador", min_value=0, step=1, help="Cantidad contada en Mirador"
        ),
        "conteo_centro": st.column_config.NumberColumn(
            "Conteo Centro", min_value=0, step=1, help="Cantidad contada en Centro"
        ),
    }
    for _vc in cols_var_inv:
        _col_cfg[_vc] = st.column_config.TextColumn(
            _display_nombre_variante(df_inv, _vc), disabled=True
        )

    st.caption(
        f"📦 {df_inv['nombre'].nunique()} productos · {len(df_editor_base)} variantes  "
        "— Completa las columnas **Conteo Mirador** y **Conteo Centro**. "
        "Deja vacío lo que no contaste."
    )

    df_edited = st.data_editor(
        df_editor_base,
        column_config=_col_cfg,
        hide_index=True,
        use_container_width=True,
        key=_base_key,
        num_rows="fixed",
    )

    _col_btn, _col_dl = st.columns([2, 2])
    with _col_btn:
        _procesar_tabla = st.button(
            "🔍 Procesar conteo",
            type="primary",
            key="btn_procesar_conteo_tabla",
            help="Compara las cantidades ingresadas con el inventario",
        )
    with _col_dl:
        # Download CSV of the blank template (for Excel users)
        _plantilla_dl = df_editor_base.drop(columns=["stock_mirador", "stock_centro"]).copy()
        _plantilla_dl["conteo_mirador"] = ""
        _plantilla_dl["conteo_centro"]  = ""
        boton_descarga_csv(
            _plantilla_dl,
            nombre_archivo="plantilla_conteo.csv",
            label="⬇️ Descargar plantilla CSV",
            sep=";",
        )

    ic_divider()

    # ── Alternativa: subir CSV (para quienes llenan fuera de la app) ───
    with st.expander("📂 Importar conteo desde CSV (alternativo)", expanded=False):
        st.markdown(
            "Si ya tienes el conteo en un CSV, súbelo acá. "
            "El archivo debe tener las columnas `nombre`, `conteo_mirador` y `conteo_centro`."
        )
        archivo = st.file_uploader(
            "CSV de conteo",
            type=["csv"],
            key="conteo_stock_uploader",
        )
        _procesar_csv = False
        df_conteo = None
        if archivo is not None:
            try:
                df_conteo = parsear_conteo(archivo.getvalue())
                st.success(f"✅ Archivo cargado: {len(df_conteo)} filas leídas")
                _procesar_csv = st.button(
                    "🔍 Procesar CSV",
                    type="primary",
                    key="btn_procesar_conteo_csv",
                )
            except ValueError as e:
                st.error(f"Error al leer el archivo: {e}")

    ic_divider()

    # ── Determinar la fuente del conteo a procesar ─────────────────────
    _usar_tabla = _procesar_tabla
    _usar_csv   = _procesar_csv if "df_conteo" in dir() and df_conteo is not None else False

    if _usar_tabla:
        # Filtrar solo filas donde se ingresó al menos un valor
        _mask = df_edited["conteo_mirador"].notna() | df_edited["conteo_centro"].notna()
        if not _mask.any():
            st.warning("⚠️ No ingresaste ningún valor en la tabla. Completa al menos una cantidad.")
            return None
        df_conteo = _df_conteo_from_editor(df_edited[_mask].reset_index(drop=True))
    elif not (_usar_csv and df_conteo is not None):
        # Ninguna fuente activa aún
        empty_state("📋", "Sin conteo cargado",
                    "Completa la tabla de arriba y presiona «Procesar conteo».")
        return None

    # ── Paso 1: Validación de matching ─────────────────────────────────
    section_header("Validación de productos", icono="🔍")

    validacion = validar_matching(df_inv, df_conteo)

    c_v1, c_v2, c_v3 = st.columns(3)
    with c_v1:
        kpi_card("📄", "En conteo", fmt_num(validacion["total_conteo"]),
                 color_acento=COLORES["secundario"])
    with c_v2:
        kpi_card("✅", "Encontrados", fmt_num(validacion["total_matched"]),
                 color_acento=COLORES["ok"])
    with c_v3:
        kpi_card("❌", "Sin match", fmt_num(validacion["total_unmatched"]),
                 color_acento=COLORES["primario"] if validacion["total_unmatched"] > 0 else COLORES["ok"])

    if not validacion["unmatched"].empty:
        with st.expander(f"⚠️ {validacion['total_unmatched']} producto(s) no encontrados en inventario", expanded=True):
            st.markdown(
                "Estos productos del conteo no coinciden con ningún producto del inventario. "
                "Revisa la columna **Sugerencia** con el nombre más parecido del inventario."
            )
            cols_unm = ["nombre"] + [c for c in _COLS_VARIANTES if c in validacion["unmatched"].columns] + ["sugerencia", "similitud_%"]
            col_cfg = {
                "nombre": st.column_config.TextColumn("Nombre en conteo"),
                "sugerencia": st.column_config.TextColumn("Sugerencia del inventario"),
                "similitud_%": st.column_config.ProgressColumn(
                    "Similitud", min_value=0, max_value=100, format="%d%%",
                ),
            }
            st.dataframe(
                validacion["unmatched"][cols_unm],
                width="stretch",
                hide_index=True,
                column_config=col_cfg,
            )

    if validacion["total_matched"] == 0:
        st.error("No se encontró ningún producto del conteo en el inventario.")
        return None

    if not validacion["unmatched"].empty:
        st.info(
            f"Se continuará solo con los **{validacion['total_matched']}** producto(s) que sí matchearon."
        )

    ic_divider()

    # ── Paso 2: Comparar ──────────────────────────────────────────────
    df_comp = comparar_conteo(df_inv, df_conteo)

    if df_comp.empty:
        st.warning("No hubo coincidencias entre el conteo y el inventario.")
        return None

    # ── KPIs de la comparación ─────────────────────────────────────────
    section_header("Resultado de la comparación", icono="📊")
    con_dif = df_comp[df_comp["dif_total"] != 0]
    sobrante = df_comp[df_comp["dif_total"] > 0]
    faltante = df_comp[df_comp["dif_total"] < 0]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        kpi_card("📋", "Comparados", fmt_num(len(df_comp)), color_acento=COLORES["secundario"])
    with c2:
        kpi_card("✅", "Coinciden", fmt_num(len(df_comp) - len(con_dif)), color_acento=COLORES["ok"])
    with c3:
        kpi_card("📈", "Sobrante", fmt_num(len(sobrante)),
                 color_acento=COLORES["advertencia"] if len(sobrante) > 0 else COLORES["ok"])
    with c4:
        kpi_card("📉", "Faltante", fmt_num(len(faltante)),
                 color_acento=COLORES["primario"] if len(faltante) > 0 else COLORES["ok"])

    ic_divider()

    # ── Filtro de vista ────────────────────────────────────────────────
    filtro = st.radio(
        "Mostrar:",
        ["Todos", "Solo con diferencias", "Solo sobrante", "Solo faltante"],
        horizontal=True,
        key="conteo_filtro",
    )

    if filtro == "Solo con diferencias":
        df_vista = con_dif
    elif filtro == "Solo sobrante":
        df_vista = sobrante
    elif filtro == "Solo faltante":
        df_vista = faltante
    else:
        df_vista = df_comp

    if df_vista.empty:
        empty_state("✅", "Sin resultados", "No hay productos en esta categoría.")
        return None

    # ── Tabla de comparación ───────────────────────────────────────────
    section_header("Detalle de comparación", icono="📊")

    _cols_var_comp = [c for c in _COLS_VARIANTES if c in df_comp.columns]
    cols_mostrar = [
        "nombre"] + _cols_var_comp + [
        "stock_mirador", "conteo_mirador", "dif_mirador",
        "stock_centro", "conteo_centro", "dif_centro",
        "stock_total", "conteo_total", "dif_total",
    ]

    def _colorear_dif(val):
        if pd.isna(val) or val == 0:
            return ""
        return "color: #d32f2f; font-weight: bold" if val < 0 else "color: #2e7d32; font-weight: bold"

    df_styled = df_vista[cols_mostrar].style.map(
        _colorear_dif, subset=["dif_mirador", "dif_centro", "dif_total"]
    )
    st.dataframe(df_styled, width="stretch", hide_index=True)

    # ── Descarga del reporte ───────────────────────────────────────────
    boton_descarga_csv(
        df_comp[cols_mostrar],
        nombre_archivo="reporte_conteo.csv",
        label="⬇️ Descargar reporte completo",
        sep=";",
    )

    ic_divider()

    # ── Aplicar ajustes ────────────────────────────────────────────────
    section_header("Aplicar ajustes al inventario", icono="🔄")

    st.markdown(
        "Al aplicar, el stock del inventario se actualizará con los valores "
        "del conteo físico para todos los productos que tienen diferencias."
    )

    if con_dif.empty:
        st.info("No hay diferencias que aplicar. El conteo coincide con el inventario.")
        return None

    st.warning(
        f"⚠️ Se actualizarán **{len(con_dif)}** producto(s) con los valores del conteo."
    )

    if st.button("✅ Aplicar conteo al inventario", type="primary", key="btn_aplicar_conteo"):
        df_actualizado = df_inv.copy()
        cambios = 0
        for _, row in con_dif.iterrows():
            idx = row["idx_inv"]
            if pd.notna(row["conteo_mirador"]):
                df_actualizado.at[idx, "stock_mirador"] = int(row["conteo_mirador"])
                cambios += 1
            if pd.notna(row["conteo_centro"]):
                df_actualizado.at[idx, "stock_centro"] = int(row["conteo_centro"])
                cambios += 1
        # Recalcular total
        df_actualizado["stock_total"] = (
            df_actualizado["stock_mirador"] + df_actualizado["stock_centro"]
        )
        st.success(f"✅ Se actualizaron {cambios} valores de stock en {len(con_dif)} productos.")
        return df_actualizado

    return None
