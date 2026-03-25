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
