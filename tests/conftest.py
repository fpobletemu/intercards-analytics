"""
conftest.py
===========
Fixtures compartidas para todas las pruebas del proyecto Intercards.

Las fixtures generan DataFrames sintéticos que replican exactamente el
esquema que producen cargar_ventas() y cargar_inventario() con datos reales.
Los valores son conocidos para que los tests puedan hacer asserts exactos.

Ventas sintéticas (3 pedidos, 4 líneas):
------------------------------------------
  Pedido 1 (2024-01-15, Web, RM, Tarjeta):
    - Línea 1: Pokemon A EN, precio=10000, cantidad=2 → ingreso=20000
    - Línea 2: Pokemon B ESP, precio=5000,  cantidad=1 → ingreso=5000
    total=26990, descuento=0, costo_envio=1990

  Pedido 2 (2024-01-20, Móvil, RM, Tarjeta):
    - Línea 1: Pokemon A EN, precio=10000, cantidad=1 → ingreso=10000
    total=10000, descuento=0, costo_envio=0

  Pedido 3 (2024-02-10, Web, Valparaíso, Transferencia, Cancelado):
    - Línea 1: Pokemon C ESP, precio=8000, cantidad=3 → ingreso=24000
    total=24000, descuento=2000, costo_envio=0

Totales esperados:
  total_ingresos (sum ingreso_linea) = 59000
  total_pedidos (nunique pedido_id)  = 3
  total_unidades (sum cantidad)      = 7
  ticket_prom (mean de total/pedido) = (26990 + 10000 + 24000) / 3 ≈ 20330
  descuento_total (sum dedup)        = 2000
  costo_envio_total (sum dedup)      = 1990

Inventario sintético (3 productos, 4 variantes):
-------------------------------------------------
  Pokemon A (url_id=pa): EN stock=8 (5+3), ESP stock=3 (2+1)
  Pokemon B (url_id=pb): EN stock=0 (sin stock)
  Pokemon C (url_id=pc): ESP stock=3 (1+2)

  total_variantes = 4
  total_productos = 3 (unique url_id)
  total_stock     = 8 + 3 + 0 + 3 = 14
  stock_mirador   = 5 + 2 + 0 + 1 = 8
  stock_centro    = 3 + 1 + 0 + 2 = 6
  sin_stock       = 1 (Pokemon B)
  valor_a_precio  = 8*10000 + 3*8000 + 0*15000 + 3*20000 = 164000
  valor_a_costo   = 8*5000  + 3*4000 + 0*8000  + 3*10000 = 82000
"""

import sys
from pathlib import Path

import pandas as pd
import pytest

# Añadir el directorio de la app al sys.path para poder importar "modules.*"
APP_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(APP_DIR))


# ---------------------------------------------------------------------------
# Fixture: ventas sintéticas
# ---------------------------------------------------------------------------

@pytest.fixture
def df_ventas():
    """DataFrame de ventas sintético – exactamente el esquema de cargar_ventas()."""
    data = {
        "pedido_id":        [1,              1,              2,              3],
        "fecha":            pd.to_datetime(["2024-01-15", "2024-01-15", "2024-01-20", "2024-02-10"]),
        "fecha_pago":       pd.to_datetime(["2024-01-15", "2024-01-15", "2024-01-20", "2024-02-10"]),
        "fecha_envio":      pd.to_datetime(["2024-01-16", "2024-01-16", "2024-01-21", "2024-02-11"]),
        "fecha_cancelacion":pd.to_datetime([pd.NaT,        pd.NaT,        pd.NaT,        pd.NaT]),
        "estado_pedido":    ["Archivado",    "Archivado",    "Archivado",    "Cancelado"],
        "estado_pago":      ["Pago",         "Pago",         "Pago",         "Pendiente"],
        "estado_envio":     ["Enviado",      "Enviado",      "Enviado",      "Cancelado"],
        "moneda":           ["CLP",          "CLP",          "CLP",          "CLP"],
        "producto":         ["Pokemon A EN", "Pokemon B ESP", "Pokemon A EN", "Pokemon C ESP"],
        "precio_producto":  [10000.0,        5000.0,         10000.0,        8000.0],
        "cantidad":         [2,              1,              1,              3],
        "ingreso_linea":    [20000.0,        5000.0,         10000.0,        24000.0],
        "subtotal":         [25000.0,        25000.0,        10000.0,        26000.0],
        "descuento":        [0.0,            0.0,            0.0,            2000.0],
        "costo_envio":      [1990.0,         1990.0,         0.0,            0.0],
        "total":            [26990.0,        26990.0,        10000.0,        24000.0],
        "canal":            ["Web",          "Web",          "Móvil",        "Web"],
        "region":           ["RM",           "RM",           "RM",           "Valparaíso"],
        "metodo_pago":      ["Tarjeta",      "Tarjeta",      "Tarjeta",      "Transferencia"],
        "comprador":        ["Juan Pérez",   "Juan Pérez",   "María García", "Carlos López"],
        "email":            ["j@test.com",   "j@test.com",   "m@test.com",   "c@test.com"],
        "ciudad":           ["Santiago",     "Santiago",     "Santiago",     "Valparaíso"],
        "pais":             ["Chile",        "Chile",        "Chile",        "Chile"],
        "sku":              ["PA-EN-001",    "PB-ESP-001",   "PA-EN-001",    "PC-ESP-001"],
        "sucursal":         ["Mirador",      "Mirador",      "Centro",       "Centro"],
    }
    return pd.DataFrame(data)


# ---------------------------------------------------------------------------
# Fixture: inventario sintético
# ---------------------------------------------------------------------------

@pytest.fixture
def df_inventario():
    """DataFrame de inventario sintético – exactamente el esquema de cargar_inventario()."""
    data = {
        "url_id":           ["pa",               "pa",               "pb",               "pc"],
        "nombre":           ["Pokemon A",         "Pokemon A",        "Pokemon B",        "Pokemon C"],
        "prop1_valor":      ["EN",               "ESP",              "EN",               "ESP"],
        "categorias":       [
            "TCG > Pokemon > Inglés",
            "TCG > Pokemon > Español",
            "TCG > Pokemon > Inglés",
            "Sellados > Español",
        ],
        "precio":           [10000.0,            8000.0,             15000.0,            20000.0],
        "precio_promo":     [9000.0,             7000.0,             None,               18000.0],
        "costo":            [5000.0,             4000.0,             8000.0,             10000.0],
        "stock_mirador":    [5,                  2,                  0,                  1],
        "stock_centro":     [3,                  1,                  0,                  2],
        "stock_total":      [8,                  3,                  0,                  3],
        "sku":              ["PA-EN-001",         "PA-ESP-001",       "PB-EN-001",        "PC-ESP-001"],
        "codigo_barras":    ["1111",             "2222",             "3333",             "4444"],
        "peso_kg":          [0.1,                0.1,                0.1,                0.2],
        "es_fisico":        ["Sí",              "Sí",              "Sí",              "Sí"],
        "marca":            ["TCG A",            "TCG A",            "TCG B",            "TCG C"],
        "descripcion":      ["Desc A",           "Desc A",           "Desc B",           "Desc C"],
        "tags":             ["pokemon, en",      "pokemon, esp",     "pokemon, en",      "sellados, esp"],
        "prop1_nombre":     ["Idioma",           "Idioma",           "Idioma",           "Idioma"],
        "prop2_nombre":     [None,               None,               None,               None],
        "prop2_valor":      [None,               None,               None,               None],
        "prop3_nombre":     [None,               None,               None,               None],
        "prop3_valor":      [None,               None,               None,               None],
        "alto_cm":          [0.5,                0.5,                0.5,                0.5],
        "ancho_cm":         [6.3,                6.3,                6.3,                6.3],
        "profundidad_cm":   [8.8,                8.8,                8.8,                8.8],
        "mostrar_tienda":   ["Sí",              "Sí",              "Sí",              "Sí"],
        "envio_sin_cargo":  ["No",               "No",               "No",               "No"],
        "seo_titulo":       ["SEO A",            "SEO A",            "SEO B",            "SEO C"],
        "seo_descripcion":  ["SEO desc A",       "SEO desc A",       "SEO desc B",       "SEO desc C"],
        "mpn":              [None,               None,               None,               None],
        "sexo":             [None,               None,               None,               None],
        "rango_edad":       [None,               None,               None,               None],
    }
    return pd.DataFrame(data)
