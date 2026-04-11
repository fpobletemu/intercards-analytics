"""
kpis_inventario.py
==================
Módulo de análisis y KPIs del inventario de Tiendanube.

Contiene:
  - calcular_kpis_globales_inv()  → dict con métricas resumen de stock
  - stock_por_categoria()         → distribución de stock por categoría
  - productos_sin_stock()         → lista de productos agotados
  - productos_bajo_stock()        → productos con stock crítico
  - valor_en_bodega()             → stock × costo y stock × precio
  - rotacion_inventario()         → cruza ventas vs stock actual
  - variantes_por_producto()      → cantidad de variantes (EN/ESP/etc.)

Para agregar un nuevo KPI de inventario:
  1. Crea una función aquí.
  2. Agrégala al render de la pestaña "Inventario" en app.py.
"""

from __future__ import annotations

import pandas as pd


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _precio_efectivo(df: pd.DataFrame) -> pd.Series:
    """Retorna precio_promo cuando es > 0, si no usa precio normal."""
    promo = df["precio_promo"].fillna(0)
    return promo.where(promo > 0, df["precio"])


# ---------------------------------------------------------------------------
# KPIs globales de inventario
# ---------------------------------------------------------------------------

def calcular_kpis_globales_inv(df: pd.DataFrame) -> dict:
    """
    Métricas resumen del inventario.

    Args:
        df: DataFrame de inventario normalizado (output de cargar_inventario()).

    Returns:
        Diccionario con las claves:
          - total_productos       : int — productos únicos (por url_id)
          - total_variantes       : int — filas totales (incluyendo variantes)
          - total_stock           : int — unidades en todos los depósitos
          - stock_mirador         : int
          - stock_centro          : int
          - productos_sin_stock   : int — con stock_total == 0
          - valor_a_precio        : float — stock × precio
          - valor_a_costo         : float — stock × costo
    """
    df_prod = df.drop_duplicates(subset="url_id")
    sin_stock = (df_prod["stock_total"] == 0).sum()
    valor_precio = (df["stock_total"] * _precio_efectivo(df)).sum()
    valor_costo  = (df["stock_total"] * df["costo"]).sum()

    return {
        "total_productos":     df["url_id"].nunique(),
        "total_variantes":     len(df),
        "total_stock":         int(df["stock_total"].sum()),
        "stock_mirador":       int(df["stock_mirador"].sum()),
        "stock_centro":        int(df["stock_centro"].sum()),
        "productos_sin_stock": int(sin_stock),
        "valor_a_precio":      float(valor_precio),
        "valor_a_costo":       float(valor_costo),
    }


# ---------------------------------------------------------------------------
# Stock por categoría
# ---------------------------------------------------------------------------

def stock_por_categoria(df: pd.DataFrame) -> pd.DataFrame:
    """
    Distribución del stock por categoría principal del producto.

    La categoría principal se extrae como el primer segmento de la cadena
    de categorías (ej: "Sellado > Pokemon > Booster Box" → "Sellado").

    Returns:
        DataFrame con columnas: categoria, productos, stock_total, valor_a_precio
    """
    df = df.copy()
    df["categoria_principal"] = (
        df["categorias"]
        .fillna("Sin categoría")
        .str.split(">")
        .str[0]
        .str.strip()
    )
    df["categoria_secundaria"] = (
        df["categorias"]
        .fillna("Sin categoría")
        .str.split(">")
        .str[1]
        .str.strip()
        .fillna("Sin subcategoría")
    )

    df["_precio_efec"] = _precio_efectivo(df)
    res = (
        df.groupby(["categoria_principal", "categoria_secundaria"])
        .agg(
            productos=("url_id", "nunique"),
            stock_total=("stock_total", "sum"),
            valor_a_precio=("_precio_efec", lambda s: (s * df.loc[s.index, "stock_total"]).sum()),
        )
        .reset_index()
    )
    return res.sort_values("stock_total", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Productos sin stock
# ---------------------------------------------------------------------------

def productos_sin_stock(df: pd.DataFrame) -> pd.DataFrame:
    """
    Lista de productos con stock_total == 0 en todas sus variantes.

    Returns:
        DataFrame con columnas: nombre, categorias, idioma, precio, sku
    """
    mask = df["stock_total"] == 0
    cols = ["nombre", "categorias", "prop1_valor", "precio", "sku", "url_id"]
    return df.loc[mask, [c for c in cols if c in df.columns]].reset_index(drop=True)


# ---------------------------------------------------------------------------
# Misiones: productos sin precio de costo
# ---------------------------------------------------------------------------

def productos_sin_costo(df: pd.DataFrame) -> pd.DataFrame:
    """
    Productos únicos que no tienen precio de costo (costo es NaN o 0).

    Usa drop_duplicates por url_id para contar un producto por misión.

    Returns:
        DataFrame con columnas: url_id, nombre, precio, costo, categorias
        ordenado por nombre.
    """
    mask = df["costo"].isna() | (df["costo"] <= 0)
    cols = ["url_id", "nombre", "precio", "costo", "categorias"]
    return (
        df.loc[mask, [c for c in cols if c in df.columns]]
        .drop_duplicates(subset="url_id")
        .sort_values("nombre")
        .reset_index(drop=True)
    )


def variantes_sin_costo(df: pd.DataFrame) -> pd.DataFrame:
    """
    Todas las variantes (filas) que no tienen precio de costo (NaN o 0).

    A diferencia de ``productos_sin_costo``, NO deduplica por url_id.
    Cada fila es una variante individual con su propio precio y costo.

    Returns:
        DataFrame con columnas: url_id, nombre, idioma, precio,
        precio_promo, costo, categorias — ordenado por nombre, idioma.
    """
    mask = df["costo"].isna() | (df["costo"] <= 0)
    cols = ["url_id", "nombre", "prop1_valor", "precio", "precio_promo", "costo", "categorias"]
    return (
        df.loc[mask, [c for c in cols if c in df.columns]]
        .sort_values(["nombre", "prop1_valor"])
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------
# Productos con stock bajo
# ---------------------------------------------------------------------------

def productos_bajo_stock(df: pd.DataFrame, umbral: int = 3) -> pd.DataFrame:
    """
    Productos con stock_total > 0 pero por debajo del umbral crítico.

    Args:
        umbral: Número mínimo de unidades para considerar stock normal.

    Returns:
        DataFrame con columnas: nombre, idioma, stock_total, precio, categoria
    """
    mask = (df["stock_total"] > 0) & (df["stock_total"] <= umbral)
    cols = ["nombre", "prop1_valor", "stock_total", "stock_mirador", "stock_centro",
            "precio", "categorias", "sku"]
    return (
        df.loc[mask, [c for c in cols if c in df.columns]]
        .sort_values("stock_total")
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------
# Valor en bodega
# ---------------------------------------------------------------------------

def valor_en_bodega(df: pd.DataFrame) -> pd.DataFrame:
    """
    Calcula el valor potencial del stock actual por producto.

    Returns:
        DataFrame con columnas:
          nombre, idioma, stock_total, precio, costo,
          valor_precio (stock × precio), valor_costo (stock × costo),
          margen_unitario, margen_total
    """
    df = df.copy()
    df = df[df["stock_total"] > 0].copy()
    df["precio_efectivo"] = _precio_efectivo(df)
    df["valor_precio"] = df["stock_total"] * df["precio_efectivo"]
    df["valor_costo"]  = df["stock_total"] * df["costo"]
    df["margen_unitario"] = df["precio_efectivo"] - df["costo"]
    df["margen_total"]   = df["margen_unitario"] * df["stock_total"]

    cols = ["nombre", "prop1_valor", "stock_total", "precio", "precio_efectivo", "costo",
            "valor_precio", "valor_costo", "margen_unitario", "margen_total",
            "categorias"]
    return (
        df[[c for c in cols if c in df.columns]]
        .sort_values("valor_precio", ascending=False)
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------
# Rotación de inventario (cruce ventas × stock)
# ---------------------------------------------------------------------------

def rotacion_inventario(
    df_inventario: pd.DataFrame,
    df_ventas: pd.DataFrame,
    fecha_inicio: pd.Timestamp | None = None,
    fecha_fin: pd.Timestamp | None = None,
    dias: int = 30,
) -> pd.DataFrame:
    """
    Cruza el stock actual con las ventas recientes para estimar rotación.

    Rotación = unidades_vendidas_en_periodo / stock_actual

    Args:
        df_inventario: DataFrame de inventario.
        df_ventas:     DataFrame de ventas.
        fecha_inicio:  Inicio del período de ventas (tiene precedencia sobre dias).
        fecha_fin:     Fin del período de ventas.
        dias:          Ventana hacia atrás desde max(fecha) si no se dan fechas explícitas.

    Returns:
        DataFrame con columnas:
          nombre, stock_total, unidades_vendidas, rotacion,
          dias_para_agotarse (stock / (unidades_vendidas/dias_periodo))
    """
    if fecha_inicio is not None:
        _fi = fecha_inicio
        _ff = fecha_fin if fecha_fin is not None else df_ventas["fecha"].max()
        df_rec = df_ventas[
            (df_ventas["fecha"] >= _fi) & (df_ventas["fecha"] <= _ff)
        ]
        _dias_periodo = max((_ff.normalize() - _fi.normalize()).days + 1, 1)
    else:
        fecha_corte = df_ventas["fecha"].max() - pd.Timedelta(days=dias)
        df_rec = df_ventas[df_ventas["fecha"] >= fecha_corte]
        _dias_periodo = dias

    ventas_prod = (
        df_rec.groupby("producto")
        .agg(unidades_vendidas=("cantidad", "sum"))
        .reset_index()
        .rename(columns={"producto": "nombre"})
    )

    # Agrupar inventario por nombre (puede haber variantes EN/ESP)
    _df_inv = df_inventario.copy()
    _df_inv["precio_efectivo"] = _precio_efectivo(_df_inv)
    inv_agr = (
        _df_inv.groupby("nombre")
        .agg(stock_total=("stock_total", "sum"), precio=("precio_efectivo", "first"))
        .reset_index()
    )

    merged = inv_agr.merge(ventas_prod, on="nombre", how="left")
    merged["unidades_vendidas"] = merged["unidades_vendidas"].fillna(0).astype(int)
    merged["stock_total"] = pd.to_numeric(merged["stock_total"], errors="coerce").fillna(0)
    stock_nonzero = merged["stock_total"].replace(0, float("nan"))
    merged["rotacion"] = (merged["unidades_vendidas"] / stock_nonzero).round(3)
    velocidad_diaria = merged["unidades_vendidas"] / _dias_periodo
    merged["dias_para_agotarse"] = (
        merged["stock_total"] / velocidad_diaria.replace(0, float("nan"))
    ).round(0)

    return (
        merged[merged["stock_total"] > 0]
        .sort_values("rotacion", ascending=False)
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------
# Alertas de baja rotación
# ---------------------------------------------------------------------------

def alertas_baja_rotacion(
    df_rotacion: pd.DataFrame,
    dias_umbral: int = 90,
) -> pd.DataFrame:
    """
    Filtra productos de baja rotación que requieren atención comercial.

    Un producto genera alerta cuando:
      - ``unidades_vendidas == 0``  (sin salida en el período)
      - ``dias_para_agotarse > dias_umbral``  (ritmo de venta demasiado lento)

    La columna ``dias_para_agotarse`` puede ser NaN (productos sin ventas cuyo
    tiempo de agotamiento es infinito); esos casos se incluyen siempre.

    Parameters
    ----------
    df_rotacion : DataFrame, output de ``rotacion_inventario()``.
    dias_umbral : Umbral de días de cobertura. Default 90.

    Returns
    -------
    DataFrame con las mismas columnas que df_rotacion más ``accion_sugerida``,
    ordenado por ``unidades_vendidas`` ascendente.
    """
    if df_rotacion.empty:
        return df_rotacion.assign(accion_sugerida=pd.Series(dtype="str"))

    mask_sin_ventas = df_rotacion["unidades_vendidas"] == 0
    mask_lento      = df_rotacion["dias_para_agotarse"].isna() | (
        df_rotacion["dias_para_agotarse"] > dias_umbral
    )
    df_alertas = df_rotacion[mask_sin_ventas | mask_lento].copy()
    df_alertas["accion_sugerida"] = "Liquidar"
    return df_alertas.sort_values("unidades_vendidas").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Variantes por producto
# ---------------------------------------------------------------------------

def variantes_por_producto(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cuántas variantes (filas) tiene cada producto y su stock combinado.

    Returns:
        DataFrame con columnas: nombre, num_variantes, idiomas, stock_total, precio_base
    """
    res = (
        df.groupby("nombre")
        .agg(
            num_variantes=("url_id", "count"),
            prop1_vals=("prop1_valor", lambda s: " / ".join(s.dropna().unique())),
            stock_total=("stock_total", "sum"),
            precio_base=("precio", "min"),
        )
        .reset_index()
    )
    return res.sort_values("num_variantes", ascending=False).reset_index(drop=True)
