"""
importador_ml.py
================
Lógica pura (sin Streamlit) para procesar el reporte de compras de
Mercado Libre y convertirlo en registros de gasto.

Exportado por:
    parsear_reporte_ml(file_or_df)  → pd.DataFrame con columnas normalizadas
    filtrar_nuevos_ml(df, refs)     → (df_nuevas, df_duplicadas)
    df_a_registros_gasto(df)        → list[dict] listos para GastosDB.agregar_muchos()
"""

from __future__ import annotations

from typing import IO

import pandas as pd

# Columnas mínimas requeridas en el CSV de ML
COLUMNAS_REQUERIDAS: set[str] = {
    "N° de orden",
    "N° de compra",
    "Fecha de compra",
    "Producto",
    "Precio total",
    "Costo de envío",
}


class ErrorFormatoML(ValueError):
    """El CSV no tiene el formato esperado de Mercado Libre."""


def parsear_reporte_ml(fuente: "str | bytes | IO[bytes] | pd.DataFrame") -> pd.DataFrame:
    """
    Lee y normaliza el reporte de compras de Mercado Libre.

    Acepta:
    - Un DataFrame ya cargado (para tests o reutilización).
    - Un objeto file-like / bytes / ruta de archivo con CSV separado por ';'.

    Retorna un DataFrame con columnas:
        _ref            str   "ML-{N°_de_orden}"
        _detalle        str   "[ML] {Producto}"
        _precio_total   float precio sin envío
        _envio          float costo de envío
        _monto          float precio + envío
        _fecha          date  fecha de compra (datetime.date)

    Solo incluye filas con fecha válida y monto > 0.

    Lanza ErrorFormatoML si faltan columnas obligatorias.
    """
    if isinstance(fuente, pd.DataFrame):
        df_raw = fuente.copy()
    else:
        df_raw = pd.read_csv(fuente, sep=";", encoding="utf-8-sig", dtype=str)

    faltantes = COLUMNAS_REQUERIDAS - set(df_raw.columns)
    if faltantes:
        raise ErrorFormatoML(
            f"El CSV no tiene las columnas esperadas: {', '.join(sorted(faltantes))}"
        )

    df = df_raw.copy()
    df["_precio_total"] = pd.to_numeric(df["Precio total"], errors="coerce").fillna(0.0)
    df["_envio"] = pd.to_numeric(df["Costo de envío"], errors="coerce").fillna(0.0)
    df["_monto"] = df["_precio_total"] + df["_envio"]
    df["_fecha"] = pd.to_datetime(
        df["Fecha de compra"], format="%d/%m/%Y", errors="coerce"
    ).dt.date
    df["_ref"] = "ML-" + df["N° de orden"].astype(str).str.strip()
    df["_detalle"] = "[ML] " + df["Producto"].astype(str).str.strip()

    # Descartar filas sin fecha o sin monto positivo
    df = df.dropna(subset=["_fecha"])
    df = df[df["_monto"] > 0].copy()

    return df


def filtrar_nuevos_ml(
    df: pd.DataFrame,
    refs_existentes: "set[str]",
) -> "tuple[pd.DataFrame, pd.DataFrame]":
    """
    Separa el DataFrame en dos grupos respecto a refs_existentes:

    Returns:
        (df_nuevas, df_duplicadas)
        - df_nuevas     : filas cuya _ref NO está en refs_existentes
        - df_duplicadas : filas cuya _ref YA está en refs_existentes
    """
    mask_dup = df["_ref"].isin(refs_existentes)
    return df[~mask_dup].copy(), df[mask_dup].copy()


def df_a_registros_gasto(df: pd.DataFrame) -> list[dict]:
    """
    Convierte un DataFrame procesado por parsear_reporte_ml() en una lista
    de dicts compatibles con GastosDB.agregar_muchos().
    """
    registros = []
    for _, row in df.iterrows():
        registros.append({
            "fecha": row["_fecha"],
            "detalle": row["_detalle"],
            "monto": float(row["_monto"]),
            "tipo": "Variable",
            "ref_externa": row["_ref"],
        })
    return registros
