"""
data_loader.py
==============
Responsable de cargar y normalizar los archivos CSV de ventas e inventario.

Lógica de carga:
  - Busca en `data/` el archivo más reciente que coincida con el patrón.
  - Si el usuario sube un archivo nuevo desde la app, éste tiene precedencia.
  - Todos los campos de fecha se convierten a datetime.
  - Los campos numéricos (precios, stock, cantidades) se normalizan a float/int.

Patrón de archivos esperados:
  - Ventas:     ventas-*.csv         (exportado desde Tiendanube)
  - Inventario: tiendanube-*.csv     (exportado desde Tiendanube)

Convenciones:
  - Separador: ;
  - Encoding:  latin-1
  - Decimales en precios: coma (1.234,56) → se convierte a float
"""

from __future__ import annotations

import glob
import os
import re
import warnings
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd

# Pandas 3.x: opt-in al nuevo comportamiento de downcasting para evitar FutureWarning
pd.set_option("future.no_silent_downcasting", True)

# Silenciar FutureWarning de pandas 3.x con ffill/bfill sobre columnas object
warnings.filterwarnings("ignore", category=FutureWarning, module="pandas")

# ---------------------------------------------------------------------------
# Rutas base
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR / "data"

# ---------------------------------------------------------------------------
# Patrones de búsqueda
# ---------------------------------------------------------------------------
PATRON_VENTAS = "ventas-*.csv"
PATRON_INVENTARIO = "tiendanube-*.csv"


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _ultimo_archivo(patron: str) -> Optional[Path]:
    """Devuelve el archivo más reciente que coincide con el patrón en data/."""
    candidatos = sorted(
        DATA_DIR.glob(patron),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidatos[0] if candidatos else None


def listar_archivos(patron: str) -> list[dict]:
    """
    Lista todos los archivos que coinciden con el patrón, orden descendente por mtime.

    Retorna lista de dicts con keys: path (Path), name (str), mtime (pd.Timestamp).
    """
    candidatos = sorted(
        DATA_DIR.glob(patron),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return [
        {
            "path": p,
            "name": p.name,
            "mtime": pd.Timestamp.fromtimestamp(p.stat().st_mtime),
        }
        for p in candidatos
    ]


def _ffill_bfill(s: pd.Series) -> pd.Series:
    """ffill + bfill para groupby.transform con columnas object."""
    return s.ffill().bfill()


def _limpiar_numero(serie: pd.Series) -> pd.Series:
    """Convierte strings con formato '1.234,56' o '34,990.00' a float."""
    s = serie.astype(str).str.strip()
    # Detectar si el separador decimal es coma (formato europeo/latam: 1.234,56)
    tiene_coma_decimal = s.str.contains(r"\d,\d\d$")
    if tiene_coma_decimal.any():
        s = s.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    else:
        s = s.str.replace(",", "", regex=False)
    return pd.to_numeric(s, errors="coerce").fillna(0.0)


def _normalizar_fecha(serie: pd.Series) -> pd.Series:
    """Convierte strings de fecha a datetime, tolerando formatos mixtos."""
    return pd.to_datetime(serie, format="mixed", dayfirst=True, errors="coerce")


# ---------------------------------------------------------------------------
# Carga de VENTAS
# ---------------------------------------------------------------------------

def cargar_ventas(ruta: Optional[Path] = None) -> pd.DataFrame:
    """
    Carga el CSV de ventas y devuelve un DataFrame normalizado.

    Columnas clave del resultado:
      - pedido_id       : int   — número de pedido
      - fecha           : datetime
      - fecha_pago      : datetime
      - fecha_envio     : datetime
      - estado_pedido   : str
      - estado_pago     : str
      - estado_envio    : str
      - comprador       : str
      - ciudad          : str
      - region          : str
      - canal           : str   — Web / Móvil / INTERCARDS La Florida / etc.
      - metodo_pago     : str
      - producto        : str
      - precio_producto : float
      - cantidad        : int
      - sku             : str
      - subtotal        : float
      - descuento       : float
      - costo_envio     : float
      - total           : float
      - sucursal        : str
    """
    if ruta is None:
        ruta = _ultimo_archivo(PATRON_VENTAS)
    if ruta is None:
        raise FileNotFoundError(
            f"No se encontró ningún archivo de ventas en '{DATA_DIR}' "
            f"con patrón '{PATRON_VENTAS}'"
        )

    df = pd.read_csv(ruta, sep=";", encoding="latin-1", dtype=str)

    # Renombrar columnas a nombres cortos y en snake_case
    rename = {
        "Número de pedido":                        "pedido_id",
        "Correo electrónico":                      "email",
        "Fecha":                                   "fecha",
        "Estado del pedido":                       "estado_pedido",
        "Estado del pago":                         "estado_pago",
        "Estado del envío":                        "estado_envio",
        "Moneda":                                  "moneda",
        "Subtotal de productos":                   "subtotal",
        "Descuento":                               "descuento",
        "Costo de envío":                          "costo_envio",
        "Total":                                   "total",
        "Nombre del comprador":                    "comprador",
        "INE / CUIT":                              "ine_cuit",
        "Teléfono":                                "telefono",
        "Nombre para envío":                       "nombre_envio",
        "Teléfono para envío":                     "telefono_envio",
        "Dirección":                               "direccion",
        "Ciudad":                                  "ciudad",
        "Código postal":                           "codigo_postal",
        "Estado":                                  "region",
        "País":                                    "pais",
        "Forma de envío":                          "forma_envio",
        "Método de pago":                          "metodo_pago",
        "Cupón de descuento":                      "cupon",
        "Notas del comprador":                     "notas_comprador",
        "Notas del vendedor":                      "notas_vendedor",
        "Fecha de pago":                           "fecha_pago",
        "Fecha de envío":                          "fecha_envio",
        "Nombre del producto":                     "producto",
        "Precio del producto":                     "precio_producto",
        "Cantidad del producto":                   "cantidad",
        "SKU":                                     "sku",
        "Canal":                                   "canal",
        "Código de seguimiento del envío":         "tracking",
        "Identificador de la transacción en el método de pago": "id_transaccion",
        "Identificador del pedido":                "id_pedido_interno",
        "Producto Físico":                         "es_fisico",
        "Persona que registró la venta":           "registrado_por",
        "Sucursal de venta":                       "sucursal",
        "Vendedor":                                "vendedor",
        "Fecha y hora de cancelación":             "fecha_cancelacion",
        "Motivo de cancelación":                   "motivo_cancelacion",
    }
    df = df.rename(columns=rename)

    # La primera fila con datos tiene el pedido_id; las filas de líneas
    # adicionales del mismo pedido no tienen pedido_id → propagar hacia abajo.
    df["pedido_id"] = df["pedido_id"].ffill()

    # Propagar campos del pedido (fecha, comprador, etc.) a todas las líneas
    cols_pedido = [
        "fecha", "estado_pedido", "estado_pago", "estado_envio", "moneda",
        "subtotal", "descuento", "costo_envio", "total", "comprador",
        "email", "ciudad", "region", "pais", "metodo_pago", "canal",
        "fecha_pago", "fecha_envio", "sucursal",
    ]
    for col in cols_pedido:
        if col in df.columns:
            df[col] = (
                df.groupby("pedido_id")[col]
                .transform(_ffill_bfill)
            )

    # Convertir tipos
    df["pedido_id"] = pd.to_numeric(df["pedido_id"], errors="coerce")
    for col in ["subtotal", "descuento", "costo_envio", "total", "precio_producto"]:
        if col in df.columns:
            df[col] = _limpiar_numero(df[col])
    df["cantidad"] = pd.to_numeric(df.get("cantidad", 0), errors="coerce").fillna(0).astype(int)
    for col in ["fecha", "fecha_pago", "fecha_envio", "fecha_cancelacion"]:
        if col in df.columns:
            df[col] = _normalizar_fecha(df[col])

    # Calcular ingresos por línea
    df["ingreso_linea"] = df["precio_producto"] * df["cantidad"]

    # Descartar filas sin producto (líneas vacías)
    df = df[df["producto"].notna() & (df["producto"].str.strip() != "")]

    df = df.reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Carga de INVENTARIO
# ---------------------------------------------------------------------------

def cargar_inventario(ruta: Optional[Path] = None) -> pd.DataFrame:
    """
    Carga el CSV de inventario de Tiendanube y devuelve un DataFrame normalizado.

    Estructura del CSV: un producto puede tener múltiples filas (variantes).
    La primera fila de cada producto tiene nombre, descripción, etc.
    Las filas siguientes solo cambian las propiedades y el SKU.

    Columnas clave del resultado:
      - url_id          : str   — identificador de URL del producto
      - nombre          : str   — nombre del producto
      - categorias      : str
      - idioma          : str   — valor de la propiedad 1 (EN / ESP / etc.)
      - precio          : float
      - precio_promo    : float
      - stock_mirador   : int
      - stock_centro    : int
      - stock_total     : int   — suma de todas las sucursales
      - sku             : str
      - codigo_barras   : str
      - costo           : float
      - es_fisico       : str
      - peso_kg         : float
    """
    if ruta is None:
        ruta = _ultimo_archivo(PATRON_INVENTARIO)
    if ruta is None:
        raise FileNotFoundError(
            f"No se encontró ningún archivo de inventario en '{DATA_DIR}' "
            f"con patrón '{PATRON_INVENTARIO}'"
        )

    df = pd.read_csv(ruta, sep=";", encoding="latin-1", dtype=str)

    rename = {
        "Identificador de URL":              "url_id",
        "Nombre":                            "nombre",
        "Categorías":                        "categorias",
        "Nombre de propiedad 1":             "prop1_nombre",
        "Valor de propiedad 1":              "prop1_valor",
        "Nombre de propiedad 2":             "prop2_nombre",
        "Valor de propiedad 2":              "prop2_valor",
        "Nombre de propiedad 3":             "prop3_nombre",
        "Valor de propiedad 3":              "prop3_valor",
        "Precio":                            "precio",
        "Precio promocional":                "precio_promo",
        "Peso (kg)":                         "peso_kg",
        "Alto (cm)":                         "alto_cm",
        "Ancho (cm)":                        "ancho_cm",
        "Profundidad (cm)":                  "profundidad_cm",
        "Stock (Mirador)":                   "stock_mirador",
        "Stock (INTERCARDS Centro)":         "stock_centro",
        "SKU":                               "sku",
        "Código de barras":                  "codigo_barras",
        "Mostrar en mi tienda en línea":     "mostrar_tienda",
        "Mostrar en tienda":                 "mostrar_tienda",
        "Envío sin cargo":                   "envio_sin_cargo",
        "Descripción":                       "descripcion",
        "Tags":                              "tags",
        "Título para SEO":                   "seo_titulo",
        "Descripción para SEO":              "seo_descripcion",
        "Marca":                             "marca",
        "Producto Físico":                   "es_fisico",
        "MPN (Número de pieza del fabricante)": "mpn",
        "Sexo":                              "sexo",
        "Rango de edad":                     "rango_edad",
        "Costo":                             "costo",
    }
    df = df.rename(columns=rename)

    # Propagar url_id y nombre hacia abajo (multi-variante)
    df["url_id"] = df["url_id"].ffill().infer_objects(copy=False)
    df["nombre"] = df.groupby("url_id")["nombre"].transform(_ffill_bfill)
    for col in ["categorias", "descripcion", "tags", "es_fisico", "marca"]:
        if col in df.columns:
            df[col] = (
                df.groupby("url_id")[col].transform(_ffill_bfill)
            )

    # Convertir numéricos
    for col in ["precio", "precio_promo", "costo", "peso_kg",
                "alto_cm", "ancho_cm", "profundidad_cm"]:
        if col in df.columns:
            df[col] = _limpiar_numero(df[col])

    for col in ["stock_mirador", "stock_centro"]:
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col].astype(str).str.strip().replace("ND", "0"),
                errors="coerce"
            ).fillna(0).astype(int)

    df["stock_total"] = df["stock_mirador"] + df["stock_centro"]

    df = df.reset_index(drop=True)
    return df


# ---------------------------------------------------------------------------
# Acceso rápido con caché (se invalida si cambia el mtime del archivo)
# ---------------------------------------------------------------------------

def _mtime_ventas() -> float:
    p = _ultimo_archivo(PATRON_VENTAS)
    return p.stat().st_mtime if p else 0.0


def _mtime_inventario() -> float:
    p = _ultimo_archivo(PATRON_INVENTARIO)
    return p.stat().st_mtime if p else 0.0


# Streamlit cachea por parámetros; usar st.cache_data en la app
# para que el caché se invalide cuando cambia el archivo.
