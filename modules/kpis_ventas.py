"""
kpis_ventas.py
==============
Módulo de análisis y KPIs de ventas.

Contiene:
  - calcular_kpis_globales()   → dict con métricas resumen
  - ventas_por_periodo()       → DataFrame agrupado por día/semana/mes
  - ventas_por_producto()      → ranking de productos más vendidos
  - ventas_por_canal()         → distribución por canal de venta
  - ventas_por_region()        → distribución geográfica
  - ticket_promedio()          → ticket promedio por pedido
  - tasa_conversion_estados()  → distribución de estados de pedido

Para agregar un nuevo KPI:
  1. Crea una función en este módulo siguiendo la misma firma.
  2. Agrégala al render en la pestaña correspondiente de app.py.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd

# ---------------------------------------------------------------------------
# KPIs globales
# ---------------------------------------------------------------------------

def calcular_kpis_globales(df: pd.DataFrame) -> dict:
    """
    Calcula las métricas resumen del negocio.

    Args:
        df: DataFrame de ventas normalizado (output de cargar_ventas()).

    Returns:
        Diccionario con las siguientes claves:
          - total_ingresos      : float — suma de (precio_producto × cantidad) + costo_envío
          - total_pedidos       : int   — pedidos únicos
          - total_unidades      : int   — unidades vendidas
          - ticket_promedio     : float — ingreso total / pedidos únicos
          - descuento_total     : float
          - costo_envio_total   : float
          - productos_distintos : int
          - canales             : list[str]
    """
    pedidos_unicos = df["pedido_id"].nunique()

    # Descuento y costo de envío: suma a nivel de pedido (no duplicar por línea)
    df_pedidos = df.drop_duplicates(subset="pedido_id")
    descuento_total   = df_pedidos["descuento"].sum()
    costo_envio_total = df_pedidos["costo_envio"].sum()

    # Ingresos = productos vendidos + envío cobrado al cliente
    ingresos_totales = df["ingreso_linea"].sum() + costo_envio_total

    return {
        "total_ingresos":      ingresos_totales,
        "total_pedidos":       pedidos_unicos,
        "total_unidades":      int(df["cantidad"].sum()),
        "ticket_promedio":     ingresos_totales / pedidos_unicos if pedidos_unicos else 0,
        "descuento_total":     descuento_total,
        "costo_envio_total":   costo_envio_total,
        "productos_distintos": df["producto"].nunique(),
        "canales":             sorted(df["canal"].dropna().unique().tolist()),
    }


# ---------------------------------------------------------------------------
# Ventas por periodo
# ---------------------------------------------------------------------------

def ventas_por_periodo(
    df: pd.DataFrame,
    periodo: Literal["D", "W", "ME", "QE", "YE"] = "ME",
) -> pd.DataFrame:
    """
    Agrupa las ventas por periodo temporal.

    Args:
        df:      DataFrame de ventas.
        periodo: 'D' (día), 'W' (semana), 'ME' (mes), 'QE' (trimestre), 'YE' (año).

    Returns:
        DataFrame con columnas:
          - periodo      : datetime — inicio del periodo
          - ingresos     : float
          - pedidos      : int
          - unidades     : int
          - ticket_prom  : float
    """
    # Pandas 3.x: to_period() requiere el alias corto ("M", "Y", "Q"),
    # no los nuevos aliases de resample ("ME", "YE", "QE").
    _MAP = {"ME": "M", "YE": "Y", "QE": "Q"}
    periodo_period = _MAP.get(periodo, periodo)

    df = df.copy()
    df["periodo"] = df["fecha"].dt.to_period(periodo_period).dt.to_timestamp()

    agg_lineas = (
        df.groupby("periodo")
        .agg(
            ingresos_productos=("ingreso_linea", "sum"),
            unidades=("cantidad", "sum"),
        )
        .reset_index()
    )

    # Agregar costo de envío por período (dedup por pedido para no duplicar)
    agg_envio = (
        df.drop_duplicates(subset=["pedido_id", "periodo"])
        .groupby("periodo")
        .agg(costo_envio=("costo_envio", "sum"))
        .reset_index()
    )

    agg_pedidos = (
        df.drop_duplicates(subset=["pedido_id"])
        .groupby("periodo")
        .agg(pedidos=("pedido_id", "nunique"))
        .reset_index()
    )

    resultado = agg_lineas.merge(agg_envio, on="periodo", how="left")
    resultado = resultado.merge(agg_pedidos, on="periodo", how="left")
    resultado["ingresos"] = resultado["ingresos_productos"] + resultado["costo_envio"].fillna(0)
    resultado["ticket_prom"] = resultado["ingresos"] / resultado["pedidos"].replace(0, pd.NA)
    return resultado[["periodo", "ingresos", "pedidos", "unidades", "ticket_prom"]].sort_values("periodo")


# ---------------------------------------------------------------------------
# Ventas por producto
# ---------------------------------------------------------------------------

def ventas_por_producto(df: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    """
    Ranking de productos por ingresos y unidades vendidas.

    Returns:
        DataFrame con columnas: producto, ingresos, unidades, precio_prom, pct_ingresos
    """
    res = (
        df.groupby("producto")
        .agg(
            ingresos=("ingreso_linea", "sum"),
            unidades=("cantidad", "sum"),
        )
        .reset_index()
    )
    res["precio_prom"] = res["ingresos"] / res["unidades"].replace(0, pd.NA)
    total = res["ingresos"].sum()
    res["pct_ingresos"] = (res["ingresos"] / total * 100).round(2) if total else 0

    return (
        res.sort_values("ingresos", ascending=False)
        .head(top_n)
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------------------
# Ventas por canal
# ---------------------------------------------------------------------------

def ventas_por_canal(df: pd.DataFrame) -> pd.DataFrame:
    """
    Distribución de ventas por canal (Web, Móvil, tienda física, etc.).

    Returns:
        DataFrame con columnas: canal, ingresos, pedidos, pct_ingresos, pct_pedidos
    """
    lineas = (
        df.groupby("canal")
        .agg(ingresos=("ingreso_linea", "sum"))
        .reset_index()
    )
    pedidos = (
        df.drop_duplicates(subset="pedido_id")
        .groupby("canal")
        .agg(pedidos=("pedido_id", "nunique"))
        .reset_index()
    )
    res = lineas.merge(pedidos, on="canal", how="left")
    total_ing = res["ingresos"].sum()
    total_ped = res["pedidos"].sum()
    res["pct_ingresos"] = (res["ingresos"] / total_ing * 100).round(2) if total_ing else 0
    res["pct_pedidos"]  = (res["pedidos"]  / total_ped * 100).round(2) if total_ped else 0
    return res.sort_values("ingresos", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Ventas por región
# ---------------------------------------------------------------------------

def ventas_por_region(df: pd.DataFrame) -> pd.DataFrame:
    """
    Distribución geográfica de ventas por región/estado.

    Returns:
        DataFrame con columnas: region, ingresos, pedidos
    """
    df_ped = df.drop_duplicates(subset="pedido_id")
    pedidos = (
        df_ped.groupby("region")
        .agg(pedidos=("pedido_id", "nunique"), ingresos=("total", "sum"))
        .reset_index()
    )
    return pedidos.sort_values("ingresos", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Ticket promedio
# ---------------------------------------------------------------------------

def ticket_promedio_por_canal(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ticket promedio por canal de venta.

    Returns:
        DataFrame con columnas: canal, ticket_promedio, pedidos
    """
    df_ped = df.drop_duplicates(subset="pedido_id")
    res = (
        df_ped.groupby("canal")
        .agg(
            ingresos=("total", "sum"),
            pedidos=("pedido_id", "nunique"),
        )
        .reset_index()
    )
    res["ticket_promedio"] = res["ingresos"] / res["pedidos"].replace(0, pd.NA)
    return res.sort_values("ticket_promedio", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Productos más vendidos por periodo
# ---------------------------------------------------------------------------

def top_productos_por_mes(df: pd.DataFrame, top_n: int = 5) -> pd.DataFrame:
    """
    Top N productos por ingresos, desglosados por mes.

    Útil para detectar estacionalidad.

    Returns:
        DataFrame con columnas: mes, producto, ingresos, unidades
    """
    df = df.copy()
    df["mes"] = df["fecha"].dt.to_period("M").dt.to_timestamp()

    top = ventas_por_producto(df, top_n=top_n)["producto"].tolist()
    df_top = df[df["producto"].isin(top)]

    return (
        df_top.groupby(["mes", "producto"])
        .agg(ingresos=("ingreso_linea", "sum"), unidades=("cantidad", "sum"))
        .reset_index()
        .sort_values(["mes", "ingresos"], ascending=[True, False])
    )


# ---------------------------------------------------------------------------
# Estados de pedido
# ---------------------------------------------------------------------------

def distribucion_estados_pedido(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cuenta pedidos únicos por estado (Abierto, Archivado, Cancelado, etc.).

    Returns:
        DataFrame con columnas: estado_pedido, pedidos, pct
    """
    df_ped = df.drop_duplicates(subset="pedido_id")
    res = (
        df_ped.groupby("estado_pedido")
        .agg(pedidos=("pedido_id", "nunique"))
        .reset_index()
    )
    total = res["pedidos"].sum()
    res["pct"] = (res["pedidos"] / total * 100).round(2) if total else 0
    return res.sort_values("pedidos", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Métodos de pago
# ---------------------------------------------------------------------------

def ventas_por_metodo_pago(df: pd.DataFrame) -> pd.DataFrame:
    """
    Distribución de ventas por método de pago.

    Returns:
        DataFrame con columnas: metodo_pago, pedidos, ingresos, pct_ingresos
    """
    df_ped = df.drop_duplicates(subset="pedido_id")
    res = (
        df_ped.groupby("metodo_pago")
        .agg(
            pedidos=("pedido_id", "nunique"),
            ingresos=("total", "sum"),
        )
        .reset_index()
    )
    total = res["ingresos"].sum()
    res["pct_ingresos"] = (res["ingresos"] / total * 100).round(2) if total else 0
    return res.sort_values("ingresos", ascending=False).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Filtro de fechas
# ---------------------------------------------------------------------------

def filtrar_por_fechas(
    df: pd.DataFrame,
    fecha_inicio: pd.Timestamp | None = None,
    fecha_fin: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """
    Filtra el DataFrame de ventas por rango de fechas.

    Args:
        fecha_inicio: Si None, no aplica límite inferior.
        fecha_fin:    Si None, no aplica límite superior.
                      Se normaliza para incluir todo el día final.
    """
    if fecha_inicio is not None:
        df = df[df["fecha"] >= pd.Timestamp(fecha_inicio).normalize()]
    if fecha_fin is not None:
        # Incluir todo el día final (hasta las 23:59:59)
        df = df[df["fecha"] < pd.Timestamp(fecha_fin).normalize() + pd.Timedelta(days=1)]
    return df


# ---------------------------------------------------------------------------
# Clasificación de productos: Best Sellers y Cazadores de Margen
# ---------------------------------------------------------------------------

# Cuadrantes de clasificación
CUADRANTE_BEST_SELLER   = "🏆 Best Seller"
CUADRANTE_CAZADOR       = "⭐ Cazador de Margen"
CUADRANTE_VOLUMEN       = "🔄 Volumen"
CUADRANTE_REVISAR       = "⚠️ Revisar"


def clasificar_productos(
    df_ventas: pd.DataFrame,
    df_inventario: pd.DataFrame,
    comision_mp_pct: float = 0.0,
) -> pd.DataFrame:
    """
    Cruza ventas con costos de inventario para clasificar cada producto
    en uno de cuatro cuadrantes de rentabilidad.

    Cuadrantes (basados en percentiles del dataset):
      🏆 Best Seller   — rotación alta  + margen alto
      ⭐ Cazador        — rotación baja  + margen alto
      🔄 Volumen        — rotación alta  + margen bajo
      ⚠️ Revisar        — rotación baja  + margen bajo (o sin costo)

    Parameters
    ----------
    df_ventas     : DataFrame de ventas normalizado (output de cargar_ventas).
    df_inventario : DataFrame de inventario con columna 'costo'.
    comision_mp_pct: Porcentaje de comisión de MercadoPago (0-100).
                    Se aplica solo a ventas cuyo método de pago contenga "Mercado".

    Returns
    -------
    DataFrame con columnas:
      producto, unidades_vendidas, ingresos, cogs, comision_mp,
      margen_bruto, margen_pct, stock_actual, rotacion, cuadrante
    """
    if df_ventas.empty:
        return pd.DataFrame(columns=[
            "producto", "unidades_vendidas", "ingresos", "cogs",
            "comision_mp", "margen_bruto", "margen_pct",
            "stock_actual", "rotacion", "cuadrante",
        ])

    # ── Ventas por producto ───────────────────────────────────────────────
    ventas_agg = (
        df_ventas.groupby("producto")
        .agg(
            unidades_vendidas=("cantidad", "sum"),
            ingresos=("ingreso_linea", "sum"),
        )
        .reset_index()
    )

    # Comisión MP: solo sobre líneas con método de pago MercadoPago
    if comision_mp_pct > 0 and "metodo_pago" in df_ventas.columns:
        mask_mp = df_ventas["metodo_pago"].fillna("").str.contains(
            r"mercado|mp", case=False, regex=True
        )
        comision_mp_por_prod = (
            df_ventas[mask_mp]
            .groupby("producto")["ingreso_linea"]
            .sum()
            .reset_index()
            .rename(columns={"ingreso_linea": "_ing_mp"})
        )
        ventas_agg = ventas_agg.merge(comision_mp_por_prod, on="producto", how="left")
        ventas_agg["comision_mp"] = (
            ventas_agg["_ing_mp"].fillna(0) * comision_mp_pct / 100
        )
        ventas_agg.drop(columns=["_ing_mp"], inplace=True)
    else:
        ventas_agg["comision_mp"] = 0.0

    # ── Costo promedio por producto desde inventario ──────────────────────
    # Normalizar nombre de producto (puede tener sufijo variante: "Pokemon A EN")
    # Intentamos match exacto primero; si no, match parcial por nombre base.
    costo_inv = (
        df_inventario.groupby("nombre")
        .agg(costo=("costo", "mean"))
        .reset_index()
    )

    ventas_agg = ventas_agg.merge(costo_inv, left_on="producto", right_on="nombre", how="left")
    ventas_agg.drop(columns=["nombre"], inplace=True, errors="ignore")

    # Para ventas cuyo producto incluye el nombre + variante (ej: "Pokemon A EN"),
    # intentar match parcial si el costo quedó NaN.
    if ventas_agg["costo"].isna().any():
        prod_nombres = costo_inv["nombre"].tolist()
        def _buscar_costo(prod: str) -> float | None:
            for nombre in prod_nombres:
                if nombre.lower() in prod.lower():
                    return float(costo_inv.loc[costo_inv["nombre"] == nombre, "costo"].iloc[0])
            return None

        mask_sin = ventas_agg["costo"].isna()
        ventas_agg["costo"] = ventas_agg["costo"].astype(object)
        ventas_agg.loc[mask_sin, "costo"] = (
            ventas_agg.loc[mask_sin, "producto"].map(_buscar_costo)
        )

    import pandas as _pd
    ventas_agg["costo"] = _pd.to_numeric(ventas_agg["costo"], errors="coerce").fillna(0.0)

    # ── COGS y márgenes ───────────────────────────────────────────────────
    ventas_agg["cogs"] = ventas_agg["unidades_vendidas"] * ventas_agg["costo"]
    ventas_agg["margen_bruto"] = (
        ventas_agg["ingresos"] - ventas_agg["cogs"] - ventas_agg["comision_mp"]
    )
    total_ingresos_col = ventas_agg["ingresos"].replace(0, float("nan"))
    ventas_agg["margen_pct"] = (
        ventas_agg["margen_bruto"] / total_ingresos_col * 100
    ).fillna(0.0).round(2)

    # ── Stock actual por producto ─────────────────────────────────────────
    stock_agg = (
        df_inventario.groupby("nombre")
        .agg(stock_actual=("stock_total", "sum"))
        .reset_index()
    )
    ventas_agg = ventas_agg.merge(
        stock_agg, left_on="producto", right_on="nombre", how="left"
    )
    ventas_agg.drop(columns=["nombre"], inplace=True, errors="ignore")
    ventas_agg["stock_actual"] = ventas_agg["stock_actual"].fillna(0).astype(int)

    # ── Rotación (unidades vendidas / stock actual) ───────────────────────
    stock_nz = ventas_agg["stock_actual"].replace(0, float("nan"))
    ventas_agg["rotacion"] = (
        ventas_agg["unidades_vendidas"] / stock_nz
    ).fillna(0.0).round(3)

    # ── Clasificación por cuadrante ───────────────────────────────────────
    # Percentiles calculados solo sobre filas con costo > 0 (datos completos)
    df_con_costo = ventas_agg[ventas_agg["costo"] > 0]
    if len(df_con_costo) >= 4:
        p50_rot = df_con_costo["rotacion"].quantile(0.50)
        p50_mg  = df_con_costo["margen_pct"].quantile(0.50)
    else:
        # Dataset muy pequeño: usar medianas del conjunto completo
        p50_rot = ventas_agg["rotacion"].median()
        p50_mg  = ventas_agg["margen_pct"].median()

    def _cuadrante(row: pd.Series) -> str:
        if row["costo"] <= 0:
            return CUADRANTE_REVISAR
        alta_rot = row["rotacion"] >= p50_rot
        alto_mg  = row["margen_pct"] >= p50_mg
        if alta_rot and alto_mg:
            return CUADRANTE_BEST_SELLER
        if not alta_rot and alto_mg:
            return CUADRANTE_CAZADOR
        if alta_rot and not alto_mg:
            return CUADRANTE_VOLUMEN
        return CUADRANTE_REVISAR

    ventas_agg["cuadrante"] = ventas_agg.apply(_cuadrante, axis=1)

    cols = [
        "producto", "unidades_vendidas", "ingresos", "cogs",
        "comision_mp", "margen_bruto", "margen_pct",
        "stock_actual", "rotacion", "cuadrante",
    ]
    return (
        ventas_agg[cols]
        .sort_values("margen_bruto", ascending=False)
        .reset_index(drop=True)
    )


def calcular_margen_contribucion(
    ingresos_totales: float,
    cogs: float,
    comision_mp: float,
    costo_empaque: float = 0.0,
) -> dict:
    """
    Calcula el Margen de Contribución neto.

    MC = Ingresos − COGS − Comisión MercadoPago − Costo Empaque

    Returns
    -------
    dict con: mc_bruto, mc_neto, mc_pct
    """
    mc_bruto = ingresos_totales - cogs
    mc_neto  = mc_bruto - comision_mp - costo_empaque
    mc_pct   = (mc_neto / ingresos_totales * 100) if ingresos_totales > 0 else 0.0
    return {
        "mc_bruto":  round(mc_bruto, 2),
        "mc_neto":   round(mc_neto, 2),
        "mc_pct":    round(mc_pct, 2),
        "cogs":      round(cogs, 2),
        "comision_mp": round(comision_mp, 2),
        "costo_empaque": round(costo_empaque, 2),
    }
