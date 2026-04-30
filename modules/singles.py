"""
singles.py
==========
Módulo dedicado a la gestión de productos Singles (cartas individuales).

Funcionalidad:
  1. Vista y edición de todos los singles del inventario.
  2. Creación de nuevos singles directamente en la app (se persisten en SQLite).
  3. Estadísticas de la categoría: precios, costos, stock, márgenes.
  4. Exportación al formato Tiendanube (CSV) con los singles actualizados y nuevos.
"""

from __future__ import annotations

import io
import re
import sqlite3
from difflib import SequenceMatcher
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

from modules.utils import boton_descarga_csv, fmt_clp, fmt_num
from modules.database import _get_conn, _init_db
from modules.editor_inventario import exportar_tiendanube, COLUMNAS_EXPORTAR

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

KEYWORD_SINGLES   = "singles"          # búsqueda case-insensitive en categorías
PROP1_NOMBRE      = "Idioma"           # nombre por defecto de prop1
PROP2_NOMBRE      = ""
PROP3_NOMBRE      = ""
_NUEVO_SINGLE_COL = "_nuevo_single"    # columna marcadora de filas de SinglesNuevosDB

# Medidas estándar de una carta coleccionable (Pokémon, Magic, etc.)
_CARD_PESO_KG   = 0.002   # ≈ 2 g
_CARD_ALTO_CM   = 8.8     # 88 mm
_CARD_ANCHO_CM  = 6.3     # 63 mm
_CARD_PROF_CM   = 0.03    # ≈ 0.3 mm

def _sanitize_url_id(text: str) -> str:
    """Convierte texto a un identificador de URL válido para Tiendanube.
    Solo letras minúsculas, números y guiones. Sin espacios ni caracteres especiales.
    """
    s = text.strip().lower()
    # Reemplazar caracteres conflictivos con guión
    s = s.replace("/", "-").replace(" ", "-").replace("'", "").replace(".", "")
    # Eliminar cualquier caracter que no sea letra ASCII, dígito o guión
    s = re.sub(r"[^a-z0-9\-]", "", s)
    # Colapsar guiones múltiples y quitar extremos
    s = re.sub(r"-+", "-", s).strip("-")
    return s


# Valores por defecto para un nuevo single
_DEFAULTS_NUEVO: dict = {
    "url_id":           "",
    "nombre":           "",
    "categorias":       "Singles > Pokémon",
    "prop1_nombre":     PROP1_NOMBRE,
    "prop1_valor":      "EN",
    "prop2_nombre":     "",
    "prop2_valor":      "",
    "prop3_nombre":     "",
    "prop3_valor":      "",
    "precio":           0.0,
    "precio_promo":     0.0,
    "peso_kg":          _CARD_PESO_KG,
    "alto_cm":          _CARD_ALTO_CM,
    "ancho_cm":         _CARD_ANCHO_CM,
    "profundidad_cm":   _CARD_PROF_CM,
    "stock_mirador":    0,
    "stock_centro":     0,
    "stock_total":      0,
    "sku":              "",
    "codigo_barras":    "",
    "mostrar_tienda":   "No",
    "envio_sin_cargo":  "NO",
    "descripcion":      "",
    "tags":             "cartas, coleccionable, pokemon",
    "seo_titulo":       "",
    "seo_descripcion":  "",
    "marca":            "",
    "es_fisico":        "Sí",
    "mpn":              "",
    "sexo":             "",
    "rango_edad":       "",
    "costo":            0.0,
}

# Columnas que se muestran en la tabla editable de singles
_COLS_TABLA = [
    "nombre", "prop1_valor", "prop2_valor", "categorias",
    "precio", "precio_promo", "costo",
    "stock_mirador", "stock_centro", "stock_total",
    "sku",
]

_CONFIG_COLS = {
    "nombre":        st.column_config.TextColumn("Nombre", width="large"),
    "prop1_valor":   st.column_config.TextColumn("Prop. 1 (Idioma)", width="small"),
    "prop2_valor":   st.column_config.TextColumn("Prop. 2", width="small"),
    "categorias":    st.column_config.TextColumn("Categorías", width="medium"),
    "precio":        st.column_config.NumberColumn("Precio", format="$%d", min_value=0),
    "precio_promo":  st.column_config.NumberColumn("Precio promo", format="$%d", min_value=0),
    "costo":         st.column_config.NumberColumn("Costo", format="$%d", min_value=0),
    "stock_mirador": st.column_config.NumberColumn("Stock Mirador", min_value=0, step=1),
    "stock_centro":  st.column_config.NumberColumn("Stock Centro", min_value=0, step=1),
    "stock_total":   st.column_config.NumberColumn("Stock total", disabled=True),
    "sku":           st.column_config.TextColumn("SKU"),
}

# Columnas editables (subset de _COLS_TABLA sin stock_total)
_COLS_EDITABLES = {
    "nombre", "prop1_valor", "prop2_valor", "prop3_valor", "categorias",
    "precio", "precio_promo", "costo",
    "stock_mirador", "stock_centro",
    "peso_kg", "alto_cm", "ancho_cm", "profundidad_cm", "sku",
}

# ---------------------------------------------------------------------------
# Persistencia — SinglesNuevosDB
# ---------------------------------------------------------------------------

def _ensure_table() -> None:
    """Crea la tabla de singles nuevos si no existe (idempotente)."""
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS singles_nuevos (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                snapshot_id     INTEGER NOT NULL DEFAULT 0,
                url_id          TEXT    NOT NULL DEFAULT '',
                nombre          TEXT    NOT NULL DEFAULT '',
                categorias      TEXT    NOT NULL DEFAULT 'Singles > Pokémon',
                prop1_nombre    TEXT    NOT NULL DEFAULT 'Idioma',
                prop1_valor     TEXT    NOT NULL DEFAULT 'EN',
                prop2_nombre    TEXT    NOT NULL DEFAULT '',
                prop2_valor     TEXT    NOT NULL DEFAULT '',
                prop3_nombre    TEXT    NOT NULL DEFAULT '',
                prop3_valor     TEXT    NOT NULL DEFAULT '',
                precio          REAL    NOT NULL DEFAULT 0,
                precio_promo    REAL    NOT NULL DEFAULT 0,
                peso_kg         REAL    NOT NULL DEFAULT 0.01,
                alto_cm         REAL    NOT NULL DEFAULT 0,
                ancho_cm        REAL    NOT NULL DEFAULT 0,
                profundidad_cm  REAL    NOT NULL DEFAULT 0,
                stock_mirador   INTEGER NOT NULL DEFAULT 0,
                stock_centro    INTEGER NOT NULL DEFAULT 0,
                sku             TEXT    NOT NULL DEFAULT '',
                codigo_barras   TEXT    NOT NULL DEFAULT '',
                mostrar_tienda  TEXT    NOT NULL DEFAULT 'No',
                envio_sin_cargo TEXT    NOT NULL DEFAULT 'NO',
                descripcion     TEXT    NOT NULL DEFAULT '',
                tags            TEXT    NOT NULL DEFAULT 'cartas, coleccionable, pokemon',
                seo_titulo      TEXT    NOT NULL DEFAULT '',
                seo_descripcion TEXT    NOT NULL DEFAULT '',
                marca           TEXT    NOT NULL DEFAULT '',
                es_fisico       TEXT    NOT NULL DEFAULT 'Sí',
                mpn             TEXT    NOT NULL DEFAULT '',
                sexo            TEXT    NOT NULL DEFAULT '',
                rango_edad      TEXT    NOT NULL DEFAULT '',
                costo           REAL    NOT NULL DEFAULT 0
            )
        """)


_ensure_table()


class SinglesNuevosDB:
    """CRUD para singles creados desde la app (no existen en el CSV original)."""

    _COLS = [
        "id", "snapshot_id",
        "url_id", "nombre", "categorias",
        "prop1_nombre", "prop1_valor",
        "prop2_nombre", "prop2_valor",
        "prop3_nombre", "prop3_valor",
        "precio", "precio_promo",
        "peso_kg", "alto_cm", "ancho_cm", "profundidad_cm",
        "stock_mirador", "stock_centro",
        "sku", "codigo_barras",
        "mostrar_tienda", "envio_sin_cargo",
        "descripcion", "tags",
        "seo_titulo", "seo_descripcion",
        "marca", "es_fisico", "mpn", "sexo", "rango_edad",
        "costo",
    ]

    def agregar(self, row: dict, snapshot_id: int = 0) -> int:
        """Inserta un nuevo single. Retorna el id generado."""
        cols = [c for c in self._COLS if c not in ("id",)]
        vals = []
        for c in cols:
            v = row.get(c, _DEFAULTS_NUEVO.get(c, ""))
            default = _DEFAULTS_NUEVO.get(c, "")
            if v is None or (isinstance(v, float) and pd.isna(v)):
                v = default
            vals.append(v)
        placeholders = ", ".join("?" for _ in cols)
        col_names    = ", ".join(cols)
        with _get_conn() as conn:
            cur = conn.execute(
                f"INSERT INTO singles_nuevos ({col_names}) VALUES ({placeholders})",
                vals,
            )
            return cur.lastrowid

    def listar(self, snapshot_id: int = 0) -> pd.DataFrame:
        """Retorna todos los singles nuevos del snapshot como DataFrame."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM singles_nuevos WHERE snapshot_id = ? ORDER BY id",
                (snapshot_id,),
            ).fetchall()
        if not rows:
            return pd.DataFrame(columns=[c for c in self._COLS] + ["stock_total"])
        df = pd.DataFrame([dict(r) for r in rows])
        df["stock_total"] = df["stock_mirador"].fillna(0) + df["stock_centro"].fillna(0)
        return df

    def actualizar(self, row_id: int, campo: str, valor) -> None:
        """Actualiza un campo de un single existente."""
        with _get_conn() as conn:
            conn.execute(
                f"UPDATE singles_nuevos SET {campo} = ? WHERE id = ?",
                (valor, row_id),
            )

    def eliminar(self, row_id: int) -> None:
        """Elimina un single por su id."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM singles_nuevos WHERE id = ?", (row_id,))

    def eliminar_todos(self, snapshot_id: int = 0) -> None:
        """Elimina todos los singles nuevos del snapshot."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM singles_nuevos WHERE snapshot_id = ?", (snapshot_id,)
            )

    def guardar_lote(self, df: pd.DataFrame, snapshot_id: int = 0) -> None:
        """Reemplaza todos los singles nuevos del snapshot con los del DataFrame."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM singles_nuevos WHERE snapshot_id = ?", (snapshot_id,)
            )
            for _, row in df.iterrows():
                row_dict = row.to_dict()
                row_dict["snapshot_id"] = snapshot_id
                row_dict.pop("stock_total", None)
                row_dict.pop("id", None)
                cols = [c for c in self._COLS if c not in ("id",)]
                vals = []
                for c in cols:
                    v = row_dict.get(c, _DEFAULTS_NUEVO.get(c, ""))
                    default = _DEFAULTS_NUEVO.get(c, "")
                    if v is None or (isinstance(v, float) and pd.isna(v)):
                        v = default
                    vals.append(v)
                placeholders = ", ".join("?" for _ in cols)
                col_names    = ", ".join(cols)
                conn.execute(
                    f"INSERT INTO singles_nuevos ({col_names}) VALUES ({placeholders})",
                    vals,
                )

    def cantidad(self, snapshot_id: int = 0) -> int:
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM singles_nuevos WHERE snapshot_id = ?", (snapshot_id,)
            ).fetchone()
        return row[0] if row else 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _filtrar_singles(df: pd.DataFrame) -> pd.DataFrame:
    """Retorna solo las variantes cuya categoría contiene 'singles'."""
    return df[df["categorias"].str.contains(KEYWORD_SINGLES, case=False, na=False)].copy()


def _nuevo_single_df(snapshot_id: int = 0) -> pd.DataFrame:
    """DataFrame con una fila en blanco para agregar un nuevo single."""
    row = dict(_DEFAULTS_NUEVO)
    row["snapshot_id"] = snapshot_id
    return pd.DataFrame([row])


def _estadisticas(df: pd.DataFrame) -> dict:
    """Calcula estadísticas básicas del DataFrame de singles."""
    total_variantes = len(df)
    total_productos = df["nombre"].nunique()
    stock_total     = int(df["stock_total"].sum())
    sin_stock       = int((df["stock_total"] == 0).sum())
    con_stock       = int((df["stock_total"] > 0).sum())

    p_validos = df[df["precio"] > 0]["precio"]
    c_validos = df[(df["precio"] > 0) & (df["costo"] > 0)].copy()
    c_validos["margen_pct"] = (c_validos["precio"] - c_validos["costo"]) / c_validos["precio"] * 100

    sin_costo       = int((df["costo"] == 0).sum())
    valor_precio    = float((df["precio"] * df["stock_total"]).sum())
    valor_costo_inv = float((df["costo"] * df["stock_total"]).sum())

    return {
        "total_variantes": total_variantes,
        "total_productos":  total_productos,
        "stock_total":      stock_total,
        "sin_stock":        sin_stock,
        "con_stock":        con_stock,
        "sin_costo":        sin_costo,
        "precio_min":       float(p_validos.min()) if len(p_validos) else 0,
        "precio_mediana":   float(p_validos.median()) if len(p_validos) else 0,
        "precio_media":     float(p_validos.mean()) if len(p_validos) else 0,
        "precio_max":       float(p_validos.max()) if len(p_validos) else 0,
        "margen_mediana":   float(c_validos["margen_pct"].median()) if len(c_validos) else None,
        "valor_precio":     valor_precio,
        "valor_costo":      valor_costo_inv,
    }


# ---------------------------------------------------------------------------
# Carga masiva — plantilla CSV
# ---------------------------------------------------------------------------

# Columnas de la plantilla de carga masiva (solo lo estrictamente necesario)
_PLANTILLA_COLS_ORDEN: list[str] = [
    "nombre",
    "prop1_nombre", "prop1_valor",
    "prop2_nombre", "prop2_valor",
    "prop3_nombre", "prop3_valor",
    "precio", "precio_promo", "costo",
    "stock_mirador", "stock_centro",
]

_PLANTILLA_EJEMPLO: dict = {
    "nombre":       "Charizard EX PFL-125",
    "prop1_nombre": "Idioma",
    "prop1_valor":  "EN",
    "prop2_nombre": "",
    "prop2_valor":  "",
    "prop3_nombre": "",
    "prop3_valor":  "",
    "precio":       5000,
    "precio_promo": 0,
    "costo":        2500,
    "stock_mirador": 1,
    "stock_centro":  0,
}

# Descripción de cada columna de la plantilla (para mostrar al usuario)
_PLANTILLA_COL_DESC: dict[str, str] = {
    "nombre":       "Nombre del producto **[obligatorio]**",
    "prop1_nombre": "Nombre de la propiedad 1 (ej: `Idioma`)",
    "prop1_valor":  "Valor de la propiedad 1 (ej: `EN` o `ESP`) **[obligatorio]**",
    "prop2_nombre": "Nombre de la propiedad 2 — dejar vacío si no aplica",
    "prop2_valor":  "Valor de la propiedad 2",
    "prop3_nombre": "Nombre de la propiedad 3 — dejar vacío si no aplica",
    "prop3_valor":  "Valor de la propiedad 3",
    "precio":       "Precio de venta (número, ej: `5000`) **[obligatorio]**",
    "precio_promo": "Precio promocional — dejar en `0` si no hay promo",
    "costo":        "Costo de adquisición",
    "stock_mirador": "Unidades disponibles en sucursal Mirador",
    "stock_centro":  "Unidades disponibles en sucursal Centro",
}


def aplicar_singles_nuevos(df: pd.DataFrame, snapshot_id: int = 0) -> pd.DataFrame:
    """
    Agrega las filas de SinglesNuevosDB al DataFrame de inventario.

    - Elimina las filas que ya fueron agregadas en una llamada anterior (marcadas con
      ``_NUEVO_SINGLE_COL = True``) para evitar duplicados.
    - Alinea las columnas de los singles nuevos al esquema del inventario.
    - Marca las filas nuevas con ``_NUEVO_SINGLE_COL = True``.

    Esto permite que toda la app (KPIs, resumen, editor) refleje los singles
    creados en la sección de Singles sin modificar el CSV original.
    """
    # Quitar filas que ya habíamos agregado antes
    if _NUEVO_SINGLE_COL in df.columns:
        df_base = df[~df[_NUEVO_SINGLE_COL].fillna(False).astype(bool)].copy()
    else:
        df_base = df.copy()

    df_base[_NUEVO_SINGLE_COL] = False

    df_n = SinglesNuevosDB().listar(snapshot_id)
    if df_n.empty:
        return df_base

    # Alinear columnas: copiar las que coinciden, rellenar el resto con cero / cadena vacía
    rows: list[dict] = []
    for _, r in df_n.iterrows():
        row: dict = {}
        for col in df_base.columns:
            if col == _NUEVO_SINGLE_COL:
                row[col] = True
            elif col in r.index:
                row[col] = r[col]
            else:
                dtype = df_base[col].dtype
                if pd.api.types.is_integer_dtype(dtype):
                    row[col] = 0
                elif pd.api.types.is_float_dtype(dtype):
                    row[col] = 0.0
                else:
                    row[col] = ""
        rows.append(row)

    df_nuevos_alineado = pd.DataFrame(rows, columns=df_base.columns)
    return pd.concat([df_base, df_nuevos_alineado], ignore_index=True)


def _generar_plantilla_bytes() -> bytes:
    """Genera el CSV de plantilla con una fila de ejemplo. Encoding UTF-8 con BOM (Excel-friendly)."""
    df = pd.DataFrame([_PLANTILLA_EJEMPLO])[_PLANTILLA_COLS_ORDEN]
    buf = io.BytesIO()
    df.to_csv(buf, index=False, sep=";", encoding="utf-8-sig")
    return buf.getvalue()


def _parse_plantilla_upload(
    uploaded_file,
) -> tuple[pd.DataFrame, list[str]]:
    """
    Parsea el CSV subido por el usuario.

    Returns:
        (df_ok, errores) — df_ok tiene las filas válidas con tipos correctos;
        errores es una lista de mensajes por cada fila omitida.
    """
    errors: list[str] = []
    try:
        content = uploaded_file.read()
        # Probar separador ; (exportado por la plantilla) y luego ,
        try:
            df = pd.read_csv(io.BytesIO(content), sep=";", encoding="utf-8-sig")
            if len(df.columns) <= 1:
                df = pd.read_csv(io.BytesIO(content), sep=",", encoding="utf-8-sig")
        except Exception:
            df = pd.read_csv(io.BytesIO(content), sep=",", encoding="utf-8-sig")
    except Exception as exc:
        return pd.DataFrame(), [f"No se pudo leer el archivo: {exc}"]

    if df.empty:
        return pd.DataFrame(), ["El archivo está vacío."]

    # Normalizar nombres de columnas
    df.columns = [str(c).strip() for c in df.columns]

    # Descartar columnas extra / sin nombre (ej: "costo_usd", "precio usd", columnas vacías)
    _COLS_CONOCIDAS = set(_PLANTILLA_COLS_ORDEN)
    df = df[[c for c in df.columns if c in _COLS_CONOCIDAS]]

    if "nombre" not in df.columns:
        return pd.DataFrame(), [
            "El archivo no contiene la columna 'nombre'. "
            "Descarga la plantilla oficial y complétala sin cambiar los nombres de columna."
        ]

    # Rellenar columnas faltantes con defaults (campos no incluidos en la plantilla simplificada)
    for col in _PLANTILLA_COLS_ORDEN:
        if col not in df.columns:
            df[col] = _DEFAULTS_NUEVO.get(col, "")

    validas: list[dict] = []
    for idx, row in df.iterrows():
        fila_num = int(idx) + 2  # nro de fila en Excel (encabezado = 1)
        nombre = str(row.get("nombre", "")).strip()
        if not nombre or nombre.lower() in ("nombre", "nan", "none"):
            errors.append(f"Fila {fila_num}: columna 'nombre' vacía o inválida — omitida.")
            continue

        row_d = row.to_dict()
        row_d["nombre"] = nombre

        # Convertir campos numéricos (acepta $1.234, $1,234, 1234.56, 1.234,56, etc.)
        for num_col in ["precio", "precio_promo", "costo"]:
            try:
                raw = str(row_d.get(num_col, "0")).strip()
                # Quitar símbolo $ y espacios
                raw = raw.replace("$", "").strip()
                # Detectar formato: si hay punto Y coma, el último separador es decimal
                if "," in raw and "." in raw:
                    # $1.234,56 → 1234.56  o  $1,234.56 → 1234.56
                    if raw.rfind(",") > raw.rfind("."):
                        raw = raw.replace(".", "").replace(",", ".")
                    else:
                        raw = raw.replace(",", "")
                elif "," in raw:
                    # Puede ser separador de miles (1,234) o decimal (1,5)
                    # Si hay exactamente 3 dígitos después de la coma → miles
                    parts = raw.split(",")
                    if len(parts) == 2 and len(parts[1]) == 3 and parts[1].isdigit():
                        raw = raw.replace(",", "")
                    else:
                        raw = raw.replace(",", ".")
                elif "." in raw:
                    # Si hay exactamente 3 dígitos después del único punto → separador de miles
                    # Ej: 3.000 → 3000, pero 3.50 → 3.50
                    after_dot = raw[raw.rfind(".") + 1:]
                    if len(after_dot) == 3 and after_dot.isdigit() and raw.count(".") == 1:
                        raw = raw.replace(".", "")
                row_d[num_col] = float(raw) if raw not in ("", "nan", "None") else 0.0
            except (ValueError, TypeError):
                row_d[num_col] = 0.0

        # Dimensiones: usar estándar de carta si la celda está vacía o es 0
        for dim_col, std_val in [
            ("peso_kg",        _CARD_PESO_KG),
            ("alto_cm",        _CARD_ALTO_CM),
            ("ancho_cm",       _CARD_ANCHO_CM),
            ("profundidad_cm", _CARD_PROF_CM),
        ]:
            try:
                val = str(row_d.get(dim_col, "")).replace(",", ".").strip()
                parsed = float(val) if val not in ("", "nan", "None", "0", "0.0") else std_val
                row_d[dim_col] = parsed if parsed > 0 else std_val
            except (ValueError, TypeError):
                row_d[dim_col] = std_val

        for int_col in ["stock_mirador", "stock_centro"]:
            try:
                val = str(row_d.get(int_col, "0")).strip()
                row_d[int_col] = int(float(val)) if val not in ("", "nan", "None") else 0
            except (ValueError, TypeError):
                row_d[int_col] = 0

        # Generar url_id automáticamente (no está en la plantilla simplificada)
        row_d["url_id"] = _sanitize_url_id(nombre)

        # Defaults para texto
        if not str(row_d.get("categorias", "")).strip():
            row_d["categorias"] = _DEFAULTS_NUEVO["categorias"]
        if not str(row_d.get("prop1_nombre", "")).strip():
            row_d["prop1_nombre"] = _DEFAULTS_NUEVO["prop1_nombre"]
        if not str(row_d.get("prop1_valor", "")).strip():
            row_d["prop1_valor"] = _DEFAULTS_NUEVO["prop1_valor"]
        if not str(row_d.get("tags", "")).strip():
            row_d["tags"] = _DEFAULTS_NUEVO["tags"]

        # Sanitizar campos de texto opcionales que pueden llegar como NaN cuando la celda está vacía
        for txt_col in ["prop2_nombre", "prop2_valor", "prop3_nombre", "prop3_valor"]:
            v = row_d.get(txt_col)
            if v is None or (isinstance(v, float) and pd.isna(v)):
                row_d[txt_col] = _DEFAULTS_NUEVO.get(txt_col, "")

        # Columnas de persistencia que pueden no estar en la plantilla
        for extra in ["mostrar_tienda", "envio_sin_cargo", "es_fisico",
                      "seo_titulo", "seo_descripcion", "marca", "mpn", "sexo", "rango_edad"]:
            if extra not in row_d or str(row_d[extra]).strip() in ("", "nan", "None"):
                row_d[extra] = _DEFAULTS_NUEVO.get(extra, "")

        validas.append(row_d)

    if not validas:
        return pd.DataFrame(), errors + ["No hay filas válidas para importar."]

    df_ok = pd.DataFrame(validas)
    return df_ok, errors


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_singles(
    df_inventario: pd.DataFrame,
    df_original: Optional[pd.DataFrame] = None,
    snapshot_id: int = 0,
) -> None:
    """
    Renderiza la sección completa de gestión de Singles.

    Args:
        df_inventario: DataFrame de inventario con las ediciones ya aplicadas.
        df_original:   DataFrame de inventario original (sin editar). Se usa para
                       detectar qué singles tienen cambios reales al exportar.
        snapshot_id:   ID del snapshot activo.
    """
    st.subheader("🃏 Singles")

    db_nuevos = SinglesNuevosDB()

    # ---- Filtrar singles del inventario existente -------------------------
    df_singles = _filtrar_singles(df_inventario)
    df_nuevos  = db_nuevos.listar(snapshot_id)

    # ---- KPIs rápidos -------------------------------------------------------
    stats = _estadisticas(df_singles)
    n_nuevos = db_nuevos.cantidad(snapshot_id)

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        st.metric("🃏 Productos", stats["total_productos"])
    with k2:
        st.metric("🔢 Variantes", stats["total_variantes"])
    with k3:
        st.metric("📦 Stock total", fmt_num(stats["stock_total"]))
    with k4:
        st.metric("❌ Sin stock", stats["sin_stock"])
    with k5:
        st.metric("➕ Nuevos (sin subir)", n_nuevos)

    if stats["sin_costo"] > 0:
        st.warning(
            f"⚠️ {stats['sin_costo']} variante(s) no tienen costo definido — "
            "los márgenes no se pueden calcular correctamente.",
            icon="⚠️",
        )

    st.divider()

    # ---- Tabs internos: Ver/Editar | Nuevo | Carga masiva | Estadísticas | Exportar ------
    _t_ver, _t_nuevo, _t_carga, _t_stats, _t_export = st.tabs([
        "📋 Ver y editar",
        "➕ Crear single",
        "📥 Carga masiva",
        "📊 Estadísticas",
        "📤 Exportar",
    ])

    # =================== TAB: VER Y EDITAR ===================================
    with _t_ver:
        _render_ver_editar(df_singles, df_inventario, db_nuevos, snapshot_id)

    # =================== TAB: NUEVO ==========================================
    with _t_nuevo:
        _render_crear_single(db_nuevos, df_singles, snapshot_id)

    # =================== TAB: CARGA MASIVA ===================================
    with _t_carga:
        _render_carga_masiva(db_nuevos, df_singles, snapshot_id, df_inventario=df_inventario)

    # =================== TAB: ESTADÍSTICAS ===================================
    with _t_stats:
        _render_estadisticas(df_singles, stats)

    # =================== TAB: EXPORTAR =======================================
    with _t_export:
        _render_exportar(df_singles, df_nuevos, df_inventario, snapshot_id, df_original=df_original)


# ---------------------------------------------------------------------------
# Sub-renderizadores — helpers de diff
# ---------------------------------------------------------------------------

def _fmt_val(v) -> str:
    """Formatea un valor para mostrarlo en la tabla de diff."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    if isinstance(v, float):
        if v == int(v):
            return str(int(v))
        return f"{v:.4f}".rstrip("0").rstrip(".")
    return str(v)


def _df_diff_resumen(cambios: list[dict]) -> pd.DataFrame:
    """Convierte lista de cambios en DataFrame visualizable."""
    return pd.DataFrame([
        {
            "Producto": str(c.get("fila", "")),
            "Campo":    str(c.get("campo", "")),
            "Antes":    _fmt_val(c.get("antes")),
            "Después":  _fmt_val(c.get("despues")),
        }
        for c in cambios
    ])


def _render_diff_panel(cambios: list[dict], key_prefix: str) -> tuple[bool, bool]:
    """
    Muestra resumen de cambios pendientes con botones Confirmar / Descartar.
    Retorna (confirmar_clicked, descartar_clicked).
    """
    st.warning(
        f"⚠️ **{len(cambios)} campo(s) con cambios pendientes** — "
        "revisá y confirmá antes de guardar.",
        icon="⚠️",
    )
    st.dataframe(
        _df_diff_resumen(cambios),
        column_config={
            "Producto": st.column_config.TextColumn(width="large"),
            "Campo":    st.column_config.TextColumn(width="small"),
            "Antes":    st.column_config.TextColumn(width="medium"),
            "Después":  st.column_config.TextColumn(width="medium"),
        },
        hide_index=True,
        height=min(35 * len(cambios) + 38, 400),
        width="stretch",
    )
    c1, c2, _ = st.columns([1, 1, 3])
    with c1:
        confirmar = st.button("✅ Confirmar cambios", key=f"{key_prefix}_confirm",
                              type="primary")
    with c2:
        descartar = st.button("❌ Descartar", key=f"{key_prefix}_discard",
                              type="secondary")
    return confirmar, descartar


def _single_key(row) -> tuple:
    """Clave compuesta (nombre, prop1_valor, prop2_valor, prop3_valor) para identificar variantes."""
    return (
        str(row.get("nombre", "")).strip().lower(),
        str(row.get("prop1_valor", "")).strip().lower(),
        str(row.get("prop2_valor", "")).strip().lower(),
        str(row.get("prop3_valor", "")).strip().lower(),
    )


def _categorizar_bulk(
    df_incoming: pd.DataFrame,
    df_nuevos_db: pd.DataFrame,
    df_singles_inv: pd.DataFrame,
) -> dict[str, pd.DataFrame]:
    """
    Clasifica las filas entrantes por clave (nombre + prop1_valor + prop2_valor + prop3_valor):
    - 'nuevas':           no están en la DB de la app ni en el inventario
    - 'actualizaciones':  ya están en singles_nuevos DB (se actualizarían)
    - 'ya_en_inventario': ya existen en el inventario cargado
    """
    nue_keys: set = set()
    if not df_nuevos_db.empty and "nombre" in df_nuevos_db.columns:
        nue_keys = {_single_key(r) for _, r in df_nuevos_db.iterrows()}

    inv_keys: set = set()
    if not df_singles_inv.empty and "nombre" in df_singles_inv.columns:
        inv_keys = {_single_key(r) for _, r in df_singles_inv.iterrows()}

    nuevas, actualizaciones, ya_en_inv = [], [], []
    for _, row in df_incoming.iterrows():
        k = _single_key(row)
        if k in inv_keys:
            ya_en_inv.append(row)
        elif k in nue_keys:
            actualizaciones.append(row)
        else:
            nuevas.append(row)

    cols = df_incoming.columns.tolist()
    return {
        "nuevas":           pd.DataFrame(nuevas,         columns=cols).reset_index(drop=True) if nuevas else pd.DataFrame(columns=cols),
        "actualizaciones":  pd.DataFrame(actualizaciones, columns=cols).reset_index(drop=True) if actualizaciones else pd.DataFrame(columns=cols),
        "ya_en_inventario": pd.DataFrame(ya_en_inv,       columns=cols).reset_index(drop=True) if ya_en_inv else pd.DataFrame(columns=cols),
    }


# ---------------------------------------------------------------------------
# Sub-renderizadores
# ---------------------------------------------------------------------------

def _render_ver_editar(
    df_singles: pd.DataFrame,
    df_inventario: pd.DataFrame,
    db_nuevos: SinglesNuevosDB,
    snapshot_id: int,
) -> None:
    """Tabla editable de singles del inventario + singles nuevos persistidos."""

    # ---- Filtros -----------------------------------------------------------
    fcol1, fcol2, fcol3 = st.columns([3, 2, 1])
    with fcol1:
        buscar = st.text_input(
            "🔍 Buscar por nombre", placeholder="Ej: Charizard, PFL-125...",
            key="sg_buscar",
        )
    with fcol2:
        opts_p1 = ["Todos"] + sorted(
            df_singles["prop1_valor"].replace("", None).dropna().unique().tolist()
        )
        filtro_p1 = st.selectbox("🌐 Propiedad 1 (Idioma)", opts_p1, key="sg_filtro_p1")
    with fcol3:
        solo_sin_stock = st.checkbox("Sin stock", key="sg_sin_stock")

    _fc1, _fc2 = st.columns(2)
    with _fc1:
        precio_min = st.number_input("💰 Precio mín.", min_value=0, value=0,
                                     step=1000, key="sg_precio_min")
    with _fc2:
        precio_max = st.number_input("💰 Precio máx.", min_value=0, value=0,
                                     step=1000, key="sg_precio_max",
                                     help="0 = sin límite")

    # Aplicar filtros
    df_fil = df_singles.copy()
    if buscar:
        df_fil = df_fil[df_fil["nombre"].str.contains(buscar, case=False, na=False)]
    if filtro_p1 != "Todos":
        df_fil = df_fil[df_fil["prop1_valor"] == filtro_p1]
    if solo_sin_stock:
        df_fil = df_fil[df_fil["stock_total"] == 0]
    if precio_min > 0:
        df_fil = df_fil[df_fil["precio"] >= precio_min]
    if precio_max > 0:
        df_fil = df_fil[df_fil["precio"] <= precio_max]

    st.caption(f"**{len(df_fil)}** de **{len(df_singles)}** variantes del inventario")

    # ---- Tabla editable de singles existentes ----------------------------
    cols_mostrar = [c for c in _COLS_TABLA if c in df_fil.columns]
    col_cfg = {k: v for k, v in _CONFIG_COLS.items() if k in cols_mostrar}

    inv_editor_key = f"sg_editor_existentes_{st.session_state.get('sg_inv_ek', 0)}"
    df_editado = st.data_editor(
        df_fil[cols_mostrar].reset_index(drop=True),
        column_config=col_cfg,
        width="stretch",
        num_rows="fixed",
        hide_index=True,
        key=inv_editor_key,
    )

    # ---- Detectar cambios (sin comprometerse aún) ------------------------
    df_orig_r    = df_fil[cols_mostrar].reset_index(drop=True)
    orig_indices = list(df_fil.index)
    cambios_inv: list[dict] = []
    for i, orig_i in enumerate(orig_indices):
        fila_nombre = str(df_orig_r.at[i, "nombre"]) if "nombre" in df_orig_r.columns else f"Fila {i+1}"
        for col in [c for c in _COLS_EDITABLES if c in df_editado.columns]:
            nuevo    = df_editado.at[i, col]
            anterior = df_orig_r.at[i, col]
            _both_na = pd.isna(nuevo) and pd.isna(anterior)
            if not _both_na and _fmt_val(nuevo) != _fmt_val(anterior):
                cambios_inv.append({
                    "fila":       fila_nombre,
                    "campo":      col,
                    "antes":      anterior,
                    "despues":    nuevo,
                    "orig_index": orig_i,
                })

    # ---- Panel confirmar / descartar -------------------------------------
    if cambios_inv:
        st.divider()
        confirmar, descartar = _render_diff_panel(cambios_inv, "sg_inv")

        if confirmar:
            for c in cambios_inv:
                st.session_state["df_inv_editado"].at[c["orig_index"], c["campo"]] = c["despues"]
            _dfe = st.session_state["df_inv_editado"]
            _dfe["stock_total"] = (
                _dfe["stock_mirador"].fillna(0) + _dfe["stock_centro"].fillna(0)
            ).astype(int)
            from modules.database import InventarioEditsDB
            InventarioEditsDB().guardar(df_inventario, _dfe, snapshot_id)
            st.session_state["sg_inv_ek"] = st.session_state.get("sg_inv_ek", 0) + 1
            st.toast("✅ Cambios guardados en inventario", icon="✅")
            st.rerun()

        if descartar:
            st.session_state["sg_inv_ek"] = st.session_state.get("sg_inv_ek", 0) + 1
            st.rerun()

    # ---- Singles nuevos (creados en la app) ------------------------------
    df_nuevos = db_nuevos.listar(snapshot_id)
    if len(df_nuevos) > 0:
        st.divider()
        st.markdown(f"#### ➕ Singles nuevos ({len(df_nuevos)}) — pendientes de subir a Tiendanube")

        cols_nuevos = [c for c in _COLS_TABLA if c in df_nuevos.columns]
        col_cfg_n   = {k: v for k, v in _CONFIG_COLS.items() if k in cols_nuevos}

        nue_editor_key = f"sg_editor_nuevos_{st.session_state.get('sg_nue_ek', 0)}"
        df_nuevos_edit = st.data_editor(
            df_nuevos[cols_nuevos].reset_index(drop=True),
            column_config=col_cfg_n,
            width="stretch",
            num_rows="dynamic",
            hide_index=True,
            key=nue_editor_key,
        )

        orig_r = df_nuevos[cols_nuevos].reset_index(drop=True)
        ids_db = df_nuevos["id"].tolist()
        cambios_nuevos: list[dict] = []

        # Filas eliminadas
        n_eliminadas = len(df_nuevos) - len(df_nuevos_edit)
        if n_eliminadas > 0:
            for i in range(len(df_nuevos_edit), len(df_nuevos)):
                fila_nombre = str(orig_r.at[i, "nombre"]) if "nombre" in orig_r.columns else f"Fila {i+1}"
                cambios_nuevos.append({
                    "fila":    fila_nombre,
                    "campo":   "— ELIMINAR FILA —",
                    "antes":   f"precio: {_fmt_val(orig_r.at[i, 'precio'])}",
                    "despues": "❌ Eliminada",
                    "tipo":    "delete",
                    "row_id":  ids_db[i] if i < len(ids_db) else None,
                })

        # Celdas editadas (solo si no hay eliminaciones — evita conflictos de índice)
        if n_eliminadas == 0:
            for i, row_id in enumerate(ids_db):
                if i >= len(df_nuevos_edit):
                    break
                fila_nombre = str(orig_r.at[i, "nombre"]) if "nombre" in orig_r.columns else f"Fila {i+1}"
                for col in [c for c in _COLS_EDITABLES if c in df_nuevos_edit.columns]:
                    nuevo    = df_nuevos_edit.at[i, col]
                    anterior = orig_r.at[i, col]
                    _both_na = pd.isna(nuevo) and pd.isna(anterior)
                    if not _both_na and _fmt_val(nuevo) != _fmt_val(anterior):
                        cambios_nuevos.append({
                            "fila":    fila_nombre,
                            "campo":   col,
                            "antes":   anterior,
                            "despues": nuevo,
                            "tipo":    "edit",
                            "row_id":  row_id,
                        })

        if cambios_nuevos:
            st.divider()
            confirmar_n, descartar_n = _render_diff_panel(cambios_nuevos, "sg_nue")

            if confirmar_n:
                for c in cambios_nuevos:
                    if c["tipo"] == "delete" and c["row_id"] is not None:
                        db_nuevos.eliminar(c["row_id"])
                    elif c["tipo"] == "edit":
                        db_nuevos.actualizar(c["row_id"], c["campo"], c["despues"])
                # Sincronizar inventario general con los singles actualizados
                if "df_inv_editado" in st.session_state:
                    st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
                        st.session_state["df_inv_editado"], snapshot_id
                    )
                st.session_state["sg_nue_ek"] = st.session_state.get("sg_nue_ek", 0) + 1
                st.toast("✅ Singles nuevos actualizados", icon="✅")
                st.rerun()

            if descartar_n:
                st.session_state["sg_nue_ek"] = st.session_state.get("sg_nue_ek", 0) + 1
                st.rerun()

        _bcols = st.columns([3, 1])
        with _bcols[1]:
            if st.button("🗑️ Borrar todos los nuevos", key="sg_borrar_nuevos",
                         type="secondary"):
                db_nuevos.eliminar_todos(snapshot_id)
                if "df_inv_editado" in st.session_state:
                    st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
                        st.session_state["df_inv_editado"], snapshot_id
                    )
                st.rerun()


def _render_crear_single(
    db_nuevos: SinglesNuevosDB,
    df_singles: pd.DataFrame,
    snapshot_id: int,
) -> None:
    """Formulario para crear un nuevo single."""

    st.markdown("### Agregar nuevo single")
    st.caption(
        "Completa los campos básicos. El producto se guardará de forma local y aparecerá "
        "en la tabla de 'Singles nuevos' hasta que lo exportes e importes en Tiendanube."
    )

    # Obtener prop1_nombre real del inventario
    _p1_nombre_real = "Idioma"
    if "prop1_nombre" in df_singles.columns:
        v = df_singles["prop1_nombre"].replace("", None).dropna()
        if not v.empty:
            _p1_nombre_real = str(v.iloc[0])

    # Opciones existentes en prop1 para facilitar el ingreso
    opts_p1_existentes = sorted(df_singles["prop1_valor"].replace("", None).dropna().unique().tolist())
    opts_cats_existentes = sorted(set(
        c.strip()
        for cats in df_singles["categorias"].dropna()
        for c in str(cats).split(",")
        if "singles" in c.lower()
    ))

    with st.form("form_nuevo_single", clear_on_submit=True):
        st.markdown("**Información del producto**")
        fc1, fc2 = st.columns(2)
        with fc1:
            f_nombre = st.text_input("Nombre *", placeholder="Ej: Charizard EX PFL-125",
                                     key="sg_f_nombre")
        with fc2:
            f_url_id = st.text_input(
                "Identificador URL",
                placeholder="Se genera automático si se deja vacío",
                key="sg_f_url_id",
            )

        fp1, fp2, fp3 = st.columns(3)
        with fp1:
            f_p1_nombre = st.text_input(f"Nombre prop. 1", value=_p1_nombre_real,
                                        key="sg_f_p1_nombre")
            f_p1_valor  = st.selectbox(
                f"Valor prop. 1 ({_p1_nombre_real})",
                opts_p1_existentes if opts_p1_existentes else ["EN", "ESP"],
                key="sg_f_p1_valor",
            )
        with fp2:
            f_p2_nombre = st.text_input("Nombre prop. 2", value="", key="sg_f_p2_nombre")
            f_p2_valor  = st.text_input("Valor prop. 2", value="", key="sg_f_p2_valor")
        with fp3:
            f_p3_nombre = st.text_input("Nombre prop. 3", value="", key="sg_f_p3_nombre")
            f_p3_valor  = st.text_input("Valor prop. 3", value="", key="sg_f_p3_valor")

        f_cats = st.selectbox(
            "Categoría",
            opts_cats_existentes if opts_cats_existentes else ["Singles > Pokémon"],
            key="sg_f_cats",
        )

        st.markdown("**Precios y costos**")
        pp1, pp2, pp3 = st.columns(3)
        with pp1:
            f_precio = st.number_input("Precio *", min_value=0, step=500, key="sg_f_precio")
        with pp2:
            f_precio_promo = st.number_input("Precio promo", min_value=0, step=500, key="sg_f_promo")
        with pp3:
            f_costo = st.number_input("Costo", min_value=0, step=500, key="sg_f_costo")

        st.markdown("**Stock inicial**")
        ps1, ps2 = st.columns(2)
        with ps1:
            f_stock_mirador = st.number_input("Stock Mirador", min_value=0, step=1, key="sg_f_st_mir")
        with ps2:
            f_stock_centro  = st.number_input("Stock Centro",  min_value=0, step=1, key="sg_f_st_cen")

        st.markdown("**Logística (opcional)**")
        pd1, pd2, pd3, pd4 = st.columns(4)
        with pd1:
            f_peso = st.number_input("Peso (kg)", value=0.01, min_value=0.0, step=0.001,
                                     format="%.3f", key="sg_f_peso")
        with pd2:
            f_alto = st.number_input("Alto (cm)", value=0.0, min_value=0.0, step=0.1,
                                     format="%.1f", key="sg_f_alto")
        with pd3:
            f_ancho = st.number_input("Ancho (cm)", value=0.0, min_value=0.0, step=0.1,
                                      format="%.1f", key="sg_f_ancho")
        with pd4:
            f_prof = st.number_input("Prof. (cm)", value=0.0, min_value=0.0, step=0.1,
                                     format="%.1f", key="sg_f_prof")

        pk1, pk2 = st.columns(2)
        with pk1:
            f_sku   = st.text_input("SKU", placeholder="Opcional", key="sg_f_sku")
        with pk2:
            f_tags  = st.text_input("Tags", value="cartas, coleccionable, pokemon",
                                    key="sg_f_tags")

        f_descripcion = st.text_area("Descripción (opcional)", height=80, key="sg_f_desc")

        submitted = st.form_submit_button("➕ Guardar nuevo single", type="primary")

    if submitted:
        if not f_nombre.strip():
            st.error("El nombre del producto es obligatorio.")
            return
        if f_precio <= 0:
            st.warning("⚠️ El precio es 0 — el producto no se podrá vender en Tiendanube.")

        # Generar url_id automático si se dejó vacío
        _url_id = _sanitize_url_id(f_url_id) if f_url_id.strip() else _sanitize_url_id(f_nombre.strip())

        row = {
            "snapshot_id":    snapshot_id,
            "url_id":         _url_id,
            "nombre":         f_nombre.strip(),
            "categorias":     f_cats,
            "prop1_nombre":   f_p1_nombre.strip() or "Idioma",
            "prop1_valor":    f_p1_valor,
            "prop2_nombre":   f_p2_nombre.strip(),
            "prop2_valor":    f_p2_valor.strip(),
            "prop3_nombre":   f_p3_nombre.strip(),
            "prop3_valor":    f_p3_valor.strip(),
            "precio":         float(f_precio),
            "precio_promo":   float(f_precio_promo),
            "peso_kg":        float(f_peso),
            "alto_cm":        float(f_alto),
            "ancho_cm":       float(f_ancho),
            "profundidad_cm": float(f_prof),
            "stock_mirador":  int(f_stock_mirador),
            "stock_centro":   int(f_stock_centro),
            "sku":            f_sku.strip(),
            "codigo_barras":  "",
            "mostrar_tienda": "No",
            "envio_sin_cargo":"NO",
            "descripcion":    f_descripcion.strip(),
            "tags":           f_tags.strip(),
            "seo_titulo":     "",
            "seo_descripcion":"",
            "marca":          "",
            "es_fisico":      "Sí",
            "mpn":            "",
            "sexo":           "",
            "rango_edad":     "",
            "costo":          float(f_costo),
        }
        db_nuevos.agregar(row, snapshot_id)
        # Sincronizar inventario general con el nuevo single
        if "df_inv_editado" in st.session_state:
            st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
                st.session_state["df_inv_editado"], snapshot_id
            )
        st.success(f"✅ **{f_nombre.strip()}** guardado correctamente.")
        st.rerun()


def _render_estadisticas(df_singles: pd.DataFrame, stats: dict) -> None:
    """KPIs y gráficos estadísticos de la categoría Singles."""
    import altair as alt

    st.markdown("### Estadísticas de singles")

    # Precios
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Precio mínimo",  fmt_clp(stats["precio_min"]))
    with col2:
        st.metric("Precio mediana", fmt_clp(stats["precio_mediana"]))
    with col3:
        st.metric("Precio media",   fmt_clp(stats["precio_media"]))
    with col4:
        st.metric("Precio máximo",  fmt_clp(stats["precio_max"]))

    col5, col6 = st.columns(2)
    with col5:
        st.metric("📦 Valor en bodega (a precio)", fmt_clp(stats["valor_precio"]))
    with col6:
        st.metric("💵 Valor en bodega (a costo)",  fmt_clp(stats["valor_costo"]))

    if stats["margen_mediana"] is not None:
        st.metric("Margen bruto mediana", f"{stats['margen_mediana']:.1f}%")

    st.divider()

    # Distribución de precios
    st.markdown("#### Distribución de precios")
    df_p = df_singles[df_singles["precio"] > 0][["nombre", "precio", "prop1_valor", "costo"]].copy()
    if len(df_p) > 0:
        df_p["margen_pct"] = df_p.apply(
            lambda r: (r["precio"] - r["costo"]) / r["precio"] * 100 if r["precio"] > 0 and r["costo"] > 0 else None,
            axis=1,
        )
        chart = (
            alt.Chart(df_p)
            .mark_bar(opacity=0.85)
            .encode(
                alt.X("precio:Q", bin=alt.Bin(maxbins=20), title="Precio ($)"),
                alt.Y("count()", title="Cantidad de variantes"),
                alt.Color("prop1_valor:N", title="Prop. 1"),
                alt.Tooltip(["nombre:N", "precio:Q", "prop1_valor:N"]),
            )
            .properties(height=300)
        )
        st.altair_chart(chart, use_container_width=True)

    # Tabla resumen por producto (única fila por nombre)
    st.markdown("#### Resumen por producto")
    df_res = (
        df_singles.groupby("nombre")
        .agg(
            variantes=("prop1_valor", "count"),
            stock_total=("stock_total", "sum"),
            precio_max=("precio", "max"),
            costo_max=("costo", "max"),
        )
        .reset_index()
    )
    df_res["margen_pct"] = df_res.apply(
        lambda r: (r["precio_max"] - r["costo_max"]) / r["precio_max"] * 100
        if r["precio_max"] > 0 and r["costo_max"] > 0 else None,
        axis=1,
    )
    df_res = df_res.sort_values("precio_max", ascending=False)
    st.dataframe(
        df_res.style.format({
            "precio_max":  lambda v: fmt_clp(v),
            "costo_max":   lambda v: fmt_clp(v),
            "margen_pct":  lambda v: f"{v:.1f}%" if v is not None and not pd.isna(v) else "—",
        }),
        column_config={
            "nombre":       st.column_config.TextColumn("Producto", width="large"),
            "variantes":    st.column_config.NumberColumn("Variantes"),
            "stock_total":  st.column_config.NumberColumn("Stock"),
            "precio_max":   st.column_config.TextColumn("Precio máx."),
            "costo_max":    st.column_config.TextColumn("Costo máx."),
            "margen_pct":   st.column_config.TextColumn("Margen %"),
        },
        hide_index=True,
        width="stretch",
    )

    # Alerta: sin costo
    sin_costo_df = df_singles[df_singles["costo"] == 0][["nombre", "precio", "stock_total"]].drop_duplicates("nombre")
    if len(sin_costo_df) > 0:
        st.divider()
        st.markdown(f"#### ⚠️ Productos sin costo ({len(sin_costo_df)})")
        st.caption("No se puede calcular el margen para estos productos. Cárgalos desde el Editor de Inventario.")
        st.dataframe(
            sin_costo_df.style.format({"precio": lambda v: fmt_clp(v)}),
            hide_index=True,
            column_config={
                "nombre":      st.column_config.TextColumn("Producto", width="large"),
                "precio":      st.column_config.TextColumn("Precio"),
                "stock_total": st.column_config.NumberColumn("Stock"),
            },
        )


def _detectar_similares(
    df_subido: pd.DataFrame,
    nombres_existentes: list[str],
    umbral: float = 0.82,
) -> list[dict]:
    """Detecta nombres del CSV subido muy similares (pero no idénticos) a nombres existentes.
    Retorna lista de {nombre_subido, nombre_sugerido, similitud}.
    """
    candidatos: list[dict] = []
    existentes_norm = [(n, n.lower().strip()) for n in nombres_existentes if n]
    vistos: set[str] = set()

    for _, row in df_subido.iterrows():
        nombre = str(row.get("nombre", "")).strip()
        if not nombre or nombre in vistos:
            continue
        vistos.add(nombre)
        nombre_lower = nombre.lower()

        # Exacto → no es candidato
        if any(nombre_lower == el for _, el in existentes_norm):
            continue

        best_score, best_match = 0.0, None
        for existente, existente_lower in existentes_norm:
            score = SequenceMatcher(None, nombre_lower, existente_lower).ratio()
            if score > best_score:
                best_score, best_match = score, existente

        if best_score >= umbral and best_match:
            candidatos.append({
                "nombre_subido":   nombre,
                "nombre_sugerido": best_match,
                "similitud":       round(best_score * 100, 1),
            })

    return candidatos


def _render_carga_masiva(
    db_nuevos: SinglesNuevosDB,
    df_singles: pd.DataFrame,
    snapshot_id: int,
    df_inventario: Optional[pd.DataFrame] = None,
) -> None:
    """
    Sub-tab: descarga la plantilla CSV y permite importar varios singles de una vez.
    Flujo: 1) Descargar plantilla → 2) Subir CSV → 3) Revisar diff → 4) Confirmar / Cancelar.
    """
    st.markdown("### Carga masiva de singles")

    # ─── PASO 1: Descargar plantilla ────────────────────────────────────────
    st.markdown("#### 1️⃣ Descarga la plantilla")
    st.caption(
        "La plantilla es un CSV separado por `;` (compatible con Excel y Google Sheets). "
        "Incluye una fila de ejemplo que podés reemplazar o eliminar."
    )

    st.download_button(
        label="⬇️ Descargar plantilla (CSV)",
        data=_generar_plantilla_bytes(),
        file_name="plantilla_singles.csv",
        mime="text/csv",
        key="sg_download_plantilla",
        type="secondary",
    )

    with st.expander("📋 Descripción de columnas"):
        for col, desc in _PLANTILLA_COL_DESC.items():
            st.markdown(f"- **`{col}`**: {desc}")

    st.divider()

    # ─── PASO 2: Subir ──────────────────────────────────────────────────────
    st.markdown("#### 2️⃣ Sube la plantilla completada")
    uploaded = st.file_uploader(
        "Selecciona el archivo CSV con los singles",
        type=["csv"],
        key="sg_upload_plantilla",
        help="Separador `;` o `,`. Codificación UTF-8 (con o sin BOM).",
    )

    if uploaded is None:
        st.info("⬆️ Descarga la plantilla, completala y subila aquí.")
        return

    # ─── Parsear ────────────────────────────────────────────────────────────
    df_parsed, errores = _parse_plantilla_upload(uploaded)

    if errores:
        with st.expander(f"⚠️ {len(errores)} advertencia(s) de validación"):
            for e in errores:
                st.warning(e, icon="⚠️")

    if df_parsed.empty:
        st.error("No se encontraron filas válidas. Revisá el formato y volvé a subir.")
        return

    # Calcular stock_total para preview
    if "stock_mirador" in df_parsed.columns and "stock_centro" in df_parsed.columns:
        df_parsed["stock_total"] = (
            df_parsed["stock_mirador"].fillna(0).astype(int)
            + df_parsed["stock_centro"].fillna(0).astype(int)
        )

    cols_prev  = [c for c in _COLS_TABLA if c in df_parsed.columns]
    col_cfg_prev = {k: v for k, v in _CONFIG_COLS.items() if k in cols_prev}

    # ─── PASO 2.5: Categorización ────────────────────────────────────────────
    df_nuevos_db = db_nuevos.listar(snapshot_id)

    st.divider()

    # ─── PASO 3: Revisión de cambios ────────────────────────────────────────
    st.markdown("#### 3️⃣ Revisión de cambios")

    cat      = _categorizar_bulk(df_parsed, df_nuevos_db, df_singles)
    n_nuevas = len(cat["nuevas"])

    # Lookups para matching eficiente
    nuevos_db_map    = {_single_key(r): r    for _, r in df_nuevos_db.iterrows()} if not df_nuevos_db.empty else {}
    nuevos_db_id_map = {_single_key(r): int(r["id"]) for _, r in df_nuevos_db.iterrows()} if not df_nuevos_db.empty else {}

    # Diffs para actualizaciones (ya en singles_nuevos DB)
    cambios_upd: list[dict] = []
    rows_sin_cambios: list[pd.Series] = []
    for _, row_new in cat["actualizaciones"].iterrows():
        k       = _single_key(row_new)
        row_old = nuevos_db_map.get(k)
        if row_old is None:
            continue
        fila_nombre = str(row_new.get("nombre", ""))
        diffs_fila = []
        for col in [c for c in _PLANTILLA_COLS_ORDEN
                    if c in df_nuevos_db.columns and c in row_new.index]:
            antes   = row_old.get(col, "")
            despues = row_new.get(col, "")
            if _fmt_val(antes) != _fmt_val(despues):
                diffs_fila.append({"fila": fila_nombre, "campo": col,
                                   "antes": antes, "despues": despues})
        if diffs_fila:
            cambios_upd.extend(diffs_fila)
        else:
            rows_sin_cambios.append(row_new)

    # Diffs para ya_en_inventario (ya en CSV de inventario)
    _KEY_COLS = {"nombre", "prop1_valor", "prop2_valor", "prop3_valor"}
    inv_map: dict = {}
    if not df_singles.empty:
        inv_map = {_single_key(r): (idx, r) for idx, r in df_singles.iterrows()}

    _cols_cmp_inv = [c for c in _PLANTILLA_COLS_ORDEN
                     if c in df_singles.columns and c not in _KEY_COLS]
    cambios_inv_exist: list[dict] = []
    rows_inv_sin_cambios: list[pd.Series] = []
    for _, row_new in cat["ya_en_inventario"].iterrows():
        k      = _single_key(row_new)
        result = inv_map.get(k)
        if result is None:
            rows_inv_sin_cambios.append(row_new)
            continue
        orig_idx, row_old = result
        fila_nombre = str(row_new.get("nombre", ""))
        diffs_fila = []
        for col in _cols_cmp_inv:
            antes   = row_old.get(col, "")
            despues = row_new.get(col, "")
            if _fmt_val(antes) != _fmt_val(despues):
                diffs_fila.append({
                    "fila": fila_nombre, "campo": col,
                    "antes": antes, "despues": despues,
                    "orig_index": orig_idx,
                })
        if diffs_fila:
            cambios_inv_exist.extend(diffs_fila)
        else:
            rows_inv_sin_cambios.append(row_new)

    n_updates         = len({c["fila"] for c in cambios_upd})
    n_sin_cambios     = len(rows_sin_cambios)
    n_inv_updates     = len({c["fila"] for c in cambios_inv_exist})
    n_inv_sin_cambios = len(rows_inv_sin_cambios)

    m1, m2, m3, m4, m5 = st.columns(5)
    with m1:
        st.metric("🆕 Singles nuevos", n_nuevas)
    with m2:
        st.metric("✏️ Actualizar (app)", n_updates,
                  help="Ya en la app — tienen al menos un campo modificado")
    with m3:
        st.metric("📦 Actualizar (inventario)", n_inv_updates,
                  help="Ya en el CSV de inventario — tienen al menos un campo modificado")
    with m4:
        st.metric("✅ Sin cambios (app)", n_sin_cambios,
                  help="Ya en la app con los mismos valores — se omiten")
    with m5:
        st.metric("✅ Sin cambios (inv)", n_inv_sin_cambios,
                  help="Ya en el inventario con los mismos valores — se omiten")

    if n_nuevas > 0:
        with st.expander(f"🆕 {n_nuevas} singles nuevos a agregar", expanded=True):
            st.dataframe(cat["nuevas"][cols_prev], column_config=col_cfg_prev,
                         hide_index=True, width="stretch")

    if n_updates > 0:
        with st.expander(f"✏️ {n_updates} a actualizar en la app", expanded=True):
            st.dataframe(_df_diff_resumen(cambios_upd), hide_index=True, width="stretch")

    if n_inv_updates > 0:
        with st.expander(f"📦 {n_inv_updates} a actualizar en inventario", expanded=True):
            st.dataframe(_df_diff_resumen(cambios_inv_exist), hide_index=True, width="stretch")

    if n_sin_cambios > 0:
        cols_sin = [c for c in cols_prev if c in pd.DataFrame(rows_sin_cambios).columns]
        with st.expander(f"✅ {n_sin_cambios} ya en app sin cambios (se omiten)"):
            st.dataframe(pd.DataFrame(rows_sin_cambios)[cols_sin],
                         column_config=col_cfg_prev, hide_index=True, width="stretch")

    if n_inv_sin_cambios > 0:
        cols_inv_sin = [c for c in cols_prev if c in pd.DataFrame(rows_inv_sin_cambios).columns]
        with st.expander(f"✅ {n_inv_sin_cambios} ya en inventario sin cambios (se omiten)"):
            st.dataframe(pd.DataFrame(rows_inv_sin_cambios)[cols_inv_sin],
                         column_config=col_cfg_prev, hide_index=True, width="stretch")

    if n_nuevas == 0 and n_updates == 0 and n_inv_updates == 0:
        st.info("ℹ️ No hay cambios para aplicar: todos los singles del archivo ya existen sin modificaciones.")
        return

    st.divider()

    # ─── PASO 4: Confirmar / Cancelar ───────────────────────────────────────
    st.markdown("#### 4️⃣ Confirmar importación")
    st.caption(
        "Revisá los cambios arriba. Los datos **se guardan en SQLite** y persisten "
        "aunque reinicies la app."
    )

    c1, c2, _ = st.columns([1, 1, 3])
    with c1:
        confirmar_bulk = st.button(
            f"✅ Confirmar ({n_nuevas} nuevos, {n_updates} app, {n_inv_updates} inv)",
            type="primary", key="sg_import_btn",
        )
    with c2:
        rechazar_bulk = st.button("❌ Cancelar", key="sg_import_cancel", type="secondary")

    if rechazar_bulk:
        st.info("Importación cancelada — no se realizó ningún cambio.")
        return

    if confirmar_bulk:
        # 1. Agregar filas nuevas
        for _, row in cat["nuevas"].iterrows():
            row_d = row.to_dict()
            row_d["snapshot_id"] = snapshot_id
            row_d.pop("stock_total", None)
            db_nuevos.agregar(row_d, snapshot_id)

        # 2. Actualizar en singles_nuevos DB los que tienen cambios reales
        nombres_con_cambios = {c["fila"] for c in cambios_upd}
        for _, row_new in cat["actualizaciones"].iterrows():
            fila_nombre = str(row_new.get("nombre", ""))
            if fila_nombre not in nombres_con_cambios:
                continue
            k      = _single_key(row_new)
            row_id = nuevos_db_id_map.get(k)
            if row_id is None:
                continue
            for col in [c for c in _PLANTILLA_COLS_ORDEN if c in df_nuevos_db.columns]:
                db_nuevos.actualizar(row_id, col,
                                     row_new.get(col, _DEFAULTS_NUEVO.get(col, "")))

        # 3. Actualizar en inventario los ya_en_inventario con cambios reales
        if cambios_inv_exist and "df_inv_editado" in st.session_state:
            _dfe = st.session_state["df_inv_editado"]
            for c in cambios_inv_exist:
                orig_i = c.get("orig_index")
                if orig_i is not None and orig_i in _dfe.index:
                    _dfe.at[orig_i, c["campo"]] = c["despues"]
            if "stock_mirador" in _dfe.columns and "stock_centro" in _dfe.columns:
                _dfe["stock_total"] = (
                    _dfe["stock_mirador"].fillna(0) + _dfe["stock_centro"].fillna(0)
                ).astype(int)
            st.session_state["df_inv_editado"] = _dfe
            if df_inventario is not None:
                from modules.database import InventarioEditsDB
                InventarioEditsDB().guardar(df_inventario, _dfe, snapshot_id)

        total = n_nuevas + n_updates + n_inv_updates
        if "df_inv_editado" in st.session_state:
            st.session_state["df_inv_editado"] = aplicar_singles_nuevos(
                st.session_state["df_inv_editado"], snapshot_id
            )
        st.success(
            f"✅ **{total}** single(s) procesado(s): "
            f"{n_nuevas} nuevos, {n_updates} actualizados (app), {n_inv_updates} actualizados (inventario). "
            "Los cambios están guardados."
        )
        st.rerun()


def _render_exportar(
    df_singles: pd.DataFrame,
    df_nuevos: pd.DataFrame,
    df_inventario_completo: pd.DataFrame,
    snapshot_id: int,
    df_original: Optional[pd.DataFrame] = None,
) -> None:
    """Panel de exportación: solo singles con cambios reales + nuevos → CSV Tiendanube."""

    st.markdown("### Exportar para Tiendanube")
    st.caption(
        "Genera un CSV listo para importar en **Tiendanube → Productos → Importar**. "
        "Solo incluye singles que tienen cambios respecto al inventario original "
        "más los nuevos creados en la app."
    )

    # Calcular qué singles existentes fueron modificados
    df_orig_singles = _filtrar_singles(df_original) if df_original is not None else pd.DataFrame()
    df_modificados  = _singles_modificados(df_singles, df_orig_singles)
    n_modificados   = len(df_modificados)
    n_nuevos        = len(df_nuevos)

    c1, c2, c3 = st.columns(3)
    with c1:
        st.metric("✏️ Singles modificados", n_modificados)
    with c2:
        st.metric("🆕 Singles nuevos", n_nuevos)
    with c3:
        st.metric("📤 Total a exportar", n_modificados + n_nuevos)

    if n_modificados == 0 and n_nuevos == 0:
        st.info("ℹ️ No hay singles nuevos ni con cambios para exportar.")
        return

    st.divider()

    # ---- Vista previa de modificados ------------------------------------
    if n_modificados > 0:
        with st.expander(f"✏️ Modificados ({n_modificados}) — ver cambios", expanded=False):
            cols_prev = [c for c in _COLS_TABLA if c in df_modificados.columns]
            st.dataframe(
                df_modificados[cols_prev],
                column_config={k: v for k, v in _CONFIG_COLS.items() if k in cols_prev},
                hide_index=True, width="stretch",
            )

    # ---- Vista previa de nuevos -----------------------------------------
    if n_nuevos > 0:
        with st.expander(f"🆕 Nuevos ({n_nuevos})", expanded=False):
            cols_prev = [c for c in _COLS_TABLA if c in df_nuevos.columns]
            st.dataframe(
                df_nuevos[cols_prev],
                column_config={k: v for k, v in _CONFIG_COLS.items() if k in cols_prev},
                hide_index=True, width="stretch",
            )

    st.divider()

    # ---- Botón generar CSV -----------------------------------------------
    if st.button("📥 Generar CSV para Tiendanube", type="primary", key="sg_export_btn"):
        df_export = _build_export_df(df_modificados, df_nuevos, df_inventario_completo)
        boton_descarga_csv(
            df_export,
            "singles_tiendanube.csv",
            label="⬇️ Descargar CSV (Singles)",
            sep=";",
            encoding="utf-8-sig",
        )


def _singles_modificados(
    df_editado: pd.DataFrame,
    df_original: pd.DataFrame,
) -> pd.DataFrame:
    """
    Retorna solo las filas de df_editado que difieren respecto a df_original.
    La clave de matching es (nombre, prop1_valor).
    Si df_original está vacío, retorna todas las filas de df_editado.
    """
    if df_original.empty:
        return df_editado.copy()

    # Columnas numéricas a comparar (texto también se incluye)
    cols_cmp = [
        c for c in _COLS_EDITABLES
        if c in df_editado.columns and c in df_original.columns
    ]

    orig_map: dict[tuple, pd.Series] = {
        _single_key(row): row for _, row in df_original.iterrows()
    }

    modificadas: list[pd.Series] = []
    for _, row in df_editado.iterrows():
        k = _single_key(row)
        if k not in orig_map:
            # No estaba en el original → es nueva (incluir)
            modificadas.append(row)
            continue
        orig_row = orig_map[k]
        for col in cols_cmp:
            if _fmt_val(row.get(col)) != _fmt_val(orig_row.get(col)):
                modificadas.append(row)
                break

    if not modificadas:
        return pd.DataFrame(columns=df_editado.columns)
    return pd.DataFrame(modificadas).reset_index(drop=True)


def _build_export_df(
    df_modificados: pd.DataFrame,
    df_nuevos: pd.DataFrame,
    df_inventario_completo: pd.DataFrame,
) -> pd.DataFrame:
    """
    Construye el DataFrame de exportación para Tiendanube.
    Solo incluye los singles modificados y los singles nuevos (creados en la app).
    """
    partes: list[pd.DataFrame] = []

    if len(df_modificados) > 0:
        partes.append(_df_to_tiendanube(df_modificados))

    if len(df_nuevos) > 0:
        partes.append(_df_to_tiendanube(df_nuevos))

    if not partes:
        return pd.DataFrame()

    return pd.concat(partes, ignore_index=True)


def _df_to_tiendanube(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte un DataFrame interno al formato columnas Tiendanube (sin archivo original)."""
    df_exp = pd.DataFrame()
    for col_int, col_tn in COLUMNAS_EXPORTAR.items():
        if col_int in df.columns:
            df_exp[col_tn] = df[col_int]
        else:
            df_exp[col_tn] = ""

    # Sanitizar Identificador de URL (sin espacios ni caracteres especiales)
    if "Identificador de URL" in df_exp.columns:
        df_exp["Identificador de URL"] = df_exp["Identificador de URL"].apply(
            lambda v: _sanitize_url_id(str(v))
        )

    # Formatear precios
    for col in ["Precio", "Precio promocional", "Costo"]:
        if col in df_exp.columns:
            df_exp[col] = df_exp[col].apply(
                lambda v: f"{float(v):.2f}" if str(v).strip() not in ("", "nan", "0.0", "0") else ""
            )

    # Formatear stocks
    for col_int, col_tn in [("stock_mirador", "Stock (Mirador)"),
                             ("stock_centro", "Stock (INTERCARDS Centro)")]:
        if col_int in df.columns and col_tn in df_exp.columns:
            df_exp[col_tn] = df[col_int].apply(
                lambda v: str(int(float(v))) if str(v).strip() not in ("", "nan") else "0"
            )

    # Producto Físico siempre "SÍ" para singles exportados a Tiendanube (Tiendanube exige mayúsculas)
    if "Producto Físico" in df_exp.columns:
        df_exp["Producto Físico"] = df_exp["Producto Físico"].apply(
            lambda v: "SÍ" if str(v).strip().upper().replace("Í", "I") in ("", "NAN", "NONE", "SI", "S", "YES", "Y", "1", "TRUE", "VERDADERO") else "NO"
        )
    else:
        df_exp["Producto Físico"] = "SÍ"

    # Categorías: rellenar vacíos con el default de singles
    if "Categorías" in df_exp.columns:
        df_exp["Categorías"] = df_exp["Categorías"].apply(
            lambda v: "Singles > Pokémon" if str(v).strip() in ("", "nan", "None") else v
        )
    else:
        df_exp["Categorías"] = "Singles > Pokémon"

    # Medidas y peso estándar de carta cuando estén vacíos o en cero
    _DIM_DEFAULTS = {
        "Peso (kg)":       _CARD_PESO_KG,
        "Alto (cm)":       _CARD_ALTO_CM,
        "Ancho (cm)":      _CARD_ANCHO_CM,
        "Profundidad (cm)": _CARD_PROF_CM,
    }
    for col_tn, default in _DIM_DEFAULTS.items():
        if col_tn in df_exp.columns:
            df_exp[col_tn] = df_exp[col_tn].apply(
                lambda v, d=default: d if str(v).strip() in ("", "nan", "None", "0", "0.0") else v
            )
        else:
            df_exp[col_tn] = default

    # Mostrar en tienda: normalizar a "SÍ" o "NO" (mayúsculas con tilde)
    _COL_MOSTRAR = "Mostrar en mi tienda en línea"
    if _COL_MOSTRAR in df_exp.columns:
        df_exp[_COL_MOSTRAR] = df_exp[_COL_MOSTRAR].apply(
            lambda v: "SÍ" if str(v).strip().upper().replace("Í", "I") in ("SI", "S", "YES", "Y", "1", "TRUE", "VERDADERO") else "NO"
        )

    return df_exp
