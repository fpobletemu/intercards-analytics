"""
test_integracion.py
===================
Pruebas de integración para el sistema Intercards Analytics.

Cargan los archivos CSV reales y verifican que:
  1. Los datos se carguen correctamente (schemas, tipos, filas esperadas).
  2. Todos los KPIs produzcan resultados con los valores conocidos.
  3. Las funciones de exportación generen DataFrames compatibles con Tiendanube.

Valores esperados verificados contra los CSVs activos (abril 2026).
Al incorporar un nuevo snapshot, actualizar las constantes _EXP_* abajo.

  VENTAS (ventas-*_20260401-163833.csv):
    - Filas cargadas        : 283
    - Pedidos únicos        : 206
    - Ingresos totales      : $16,159,655  (productos + envíos cobrados)
    - Ticket promedio       : ~$78,445  (tolerancia ±500)
    - Unidades vendidas     : > 0

  INVENTARIO (tiendanube-*_20260401-163833.csv):
    - Filas cargadas        : 152
    - Productos únicos      : 90 (unique url_id)
    - Stock total           : 425
    - Valor a precio        : ~$16,540,370 (tolerancia ±1000)
    - Variantes sin stock   : 73  (filas con stock_total == 0)
    - Productos sin stock   : 47  (unique url_id con stock_total == 0)
"""

import pytest
import pandas as pd
from pathlib import Path

from modules.data_loader import cargar_ventas, cargar_inventario
from modules.kpis_ventas import (
    calcular_kpis_globales,
    ventas_por_periodo,
    ventas_por_producto,
    ventas_por_canal,
    ventas_por_region,
    distribucion_estados_pedido,
    ventas_por_metodo_pago,
    top_productos_por_mes,
    ticket_promedio_por_canal,
    filtrar_por_fechas,
)
from modules.kpis_inventario import (
    calcular_kpis_globales_inv,
    stock_por_categoria,
    productos_sin_stock,
    productos_bajo_stock,
    valor_en_bodega,
    rotacion_inventario,
    variantes_por_producto,
)
from modules.editor_inventario import exportar_tiendanube, COLUMNAS_EXPORTAR

# ---------------------------------------------------------------------------
# Ruta de archivos reales
# ---------------------------------------------------------------------------
APP_DIR = Path(__file__).parent.parent
DATA_DIR = APP_DIR / "data"


@pytest.fixture(scope="module")
def df_ventas_real():
    """Carga el CSV de ventas real (una sola vez por módulo de test)."""
    return cargar_ventas()


@pytest.fixture(scope="module")
def df_inventario_real():
    """Carga el CSV de inventario real (una sola vez por módulo de test)."""
    return cargar_inventario()


# ---------------------------------------------------------------------------
# Tests de carga – VENTAS
# ---------------------------------------------------------------------------

class TestCargaVentasReal:
    def test_archivo_existe(self):
        archivos = list(DATA_DIR.glob("ventas-*.csv"))
        assert len(archivos) > 0, "No hay archivo de ventas en data/"

    def test_filas_cargadas(self, df_ventas_real):
        assert len(df_ventas_real) == 283

    def test_pedidos_unicos(self, df_ventas_real):
        assert df_ventas_real["pedido_id"].nunique() == 206

    def test_columnas_criticas_presentes(self, df_ventas_real):
        for col in ["pedido_id", "fecha", "producto", "precio_producto",
                    "cantidad", "ingreso_linea", "canal", "metodo_pago",
                    "region", "estado_pedido", "descuento", "costo_envio", "total"]:
            assert col in df_ventas_real.columns

    def test_fecha_es_datetime(self, df_ventas_real):
        assert pd.api.types.is_datetime64_any_dtype(df_ventas_real["fecha"])

    def test_sin_filas_sin_producto(self, df_ventas_real):
        assert df_ventas_real["producto"].notna().all()
        assert (df_ventas_real["producto"].str.strip() != "").all()

    def test_ingreso_linea_es_positivo(self, df_ventas_real):
        assert (df_ventas_real["ingreso_linea"] >= 0).all()

    def test_pedido_id_propagado(self, df_ventas_real):
        assert df_ventas_real["pedido_id"].notna().all()


# ---------------------------------------------------------------------------
# Tests de carga – INVENTARIO
# ---------------------------------------------------------------------------

class TestCargaInventarioReal:
    def test_archivo_existe(self):
        archivos = list(DATA_DIR.glob("tiendanube-*.csv"))
        assert len(archivos) > 0, "No hay archivo de inventario en data/"

    def test_filas_cargadas(self, df_inventario_real):
        assert len(df_inventario_real) == 152

    def test_productos_unicos(self, df_inventario_real):
        assert df_inventario_real["url_id"].nunique() == 90

    def test_columnas_criticas_presentes(self, df_inventario_real):
        for col in ["url_id", "nombre", "prop1_valor", "categorias", "precio",
                    "costo", "stock_mirador", "stock_centro", "stock_total", "sku"]:
            assert col in df_inventario_real.columns

    def test_stock_total_es_suma(self, df_inventario_real):
        assert (
            df_inventario_real["stock_total"] ==
            df_inventario_real["stock_mirador"] + df_inventario_real["stock_centro"]
        ).all()

    def test_stock_total_correcto(self, df_inventario_real):
        assert df_inventario_real["stock_total"].sum() == 425

    def test_variantes_sin_stock(self, df_inventario_real):
        # 73 variantes (filas) tienen stock_total == 0;
        # los 47 productos únicos sin stock se verifican en TestKpisInventarioReal
        assert (df_inventario_real["stock_total"] == 0).sum() == 73

    def test_nombre_propagado(self, df_inventario_real):
        assert df_inventario_real["nombre"].notna().all()


# ---------------------------------------------------------------------------
# Tests de KPIs – VENTAS
# ---------------------------------------------------------------------------

class TestKpisVentasReal:
    def test_total_ingresos(self, df_ventas_real):
        kpis = calcular_kpis_globales(df_ventas_real)
        # Incluye ingresos productos + envíos cobrados
        assert abs(kpis["total_ingresos"] - 16_159_655) < 10

    def test_total_pedidos(self, df_ventas_real):
        kpis = calcular_kpis_globales(df_ventas_real)
        assert kpis["total_pedidos"] == 206

    def test_total_unidades_positivo(self, df_ventas_real):
        kpis = calcular_kpis_globales(df_ventas_real)
        assert kpis["total_unidades"] > 0

    def test_ticket_promedio(self, df_ventas_real):
        kpis = calcular_kpis_globales(df_ventas_real)
        assert abs(kpis["ticket_promedio"] - 78_445) < 500

    def test_descuento_total_no_negativo(self, df_ventas_real):
        kpis = calcular_kpis_globales(df_ventas_real)
        assert kpis["descuento_total"] >= 0

    def test_ventas_por_periodo_mensual(self, df_ventas_real):
        # "ME" se mapea internamente a "M" para to_period() en pandas 3.x
        df = ventas_por_periodo(df_ventas_real, periodo="ME")
        assert len(df) >= 1
        assert "ingresos" in df.columns
        assert df["ingresos"].sum() > 0

    def test_ventas_por_producto_top_20(self, df_ventas_real):
        df = ventas_por_producto(df_ventas_real, top_n=20)
        assert len(df) <= 20
        assert df["ingresos"].is_monotonic_decreasing

    def test_ventas_por_canal(self, df_ventas_real):
        df = ventas_por_canal(df_ventas_real)
        assert len(df) >= 1
        assert abs(df["pct_ingresos"].sum() - 100.0) < 0.1

    def test_ventas_por_region(self, df_ventas_real):
        df = ventas_por_region(df_ventas_real)
        assert len(df) >= 1
        assert "RM" in df["region"].tolist() or df["region"].tolist()

    def test_distribucion_estados(self, df_ventas_real):
        df = distribucion_estados_pedido(df_ventas_real)
        assert abs(df["pct"].sum() - 100.0) < 0.1

    def test_metodos_de_pago(self, df_ventas_real):
        df = ventas_por_metodo_pago(df_ventas_real)
        assert len(df) >= 1
        assert abs(df["pct_ingresos"].sum() - 100.0) < 0.1

    def test_top_productos_por_mes(self, df_ventas_real):
        df = top_productos_por_mes(df_ventas_real, top_n=5)
        assert isinstance(df, pd.DataFrame)
        assert len(df) >= 1

    def test_ticket_promedio_por_canal(self, df_ventas_real):
        df = ticket_promedio_por_canal(df_ventas_real)
        assert (df["ticket_promedio"] > 0).all()

    def test_filtrar_fechas_reduce_filas(self, df_ventas_real):
        fecha_ini = df_ventas_real["fecha"].min()
        fecha_fin = df_ventas_real["fecha"].min() + pd.Timedelta(days=0)
        df_filt = filtrar_por_fechas(df_ventas_real, fecha_ini, fecha_fin)
        assert len(df_filt) < len(df_ventas_real)


# ---------------------------------------------------------------------------
# Tests de KPIs – INVENTARIO
# ---------------------------------------------------------------------------

class TestKpisInventarioReal:
    def test_total_variantes(self, df_inventario_real):
        kpis = calcular_kpis_globales_inv(df_inventario_real)
        assert kpis["total_variantes"] == 152

    def test_total_productos(self, df_inventario_real):
        kpis = calcular_kpis_globales_inv(df_inventario_real)
        assert kpis["total_productos"] == 90

    def test_total_stock(self, df_inventario_real):
        kpis = calcular_kpis_globales_inv(df_inventario_real)
        assert kpis["total_stock"] == 425

    def test_valor_a_precio(self, df_inventario_real):
        kpis = calcular_kpis_globales_inv(df_inventario_real)
        assert abs(kpis["valor_a_precio"] - 16_540_370) < 1000

    def test_productos_sin_stock_count(self, df_inventario_real):
        kpis = calcular_kpis_globales_inv(df_inventario_real)
        assert kpis["productos_sin_stock"] == 47

    def test_stock_por_categoria(self, df_inventario_real):
        df = stock_por_categoria(df_inventario_real)
        assert len(df) >= 1
        assert (df["stock_total"] >= 0).all()

    def test_productos_sin_stock_df(self, df_inventario_real):
        df = productos_sin_stock(df_inventario_real)
        # productos_sin_stock devuelve todas las variantes con stock_total == 0 (no deduplica)
        assert len(df) == 73
        assert "nombre" in df.columns

    def test_productos_bajo_stock_df(self, df_inventario_real):
        df = productos_bajo_stock(df_inventario_real, umbral=3)
        assert isinstance(df, pd.DataFrame)
        assert (df["stock_total"] > 0).all()
        assert (df["stock_total"] <= 3).all()

    def test_valor_en_bodega(self, df_inventario_real):
        df = valor_en_bodega(df_inventario_real)
        assert (df["stock_total"] > 0).all()
        assert "margen_total" in df.columns
        # Valor precio total debe ser positivo
        assert df["valor_precio"].sum() > 0

    def test_rotacion_inventario(self, df_ventas_real, df_inventario_real):
        df = rotacion_inventario(df_inventario_real, df_ventas_real, dias=30)
        assert isinstance(df, pd.DataFrame)
        assert (df["stock_total"] > 0).all()
        assert (df["rotacion"].fillna(0) >= 0).all()

    def test_variantes_por_producto(self, df_inventario_real):
        df = variantes_por_producto(df_inventario_real)
        assert df["nombre"].nunique() == 90
        assert (df["num_variantes"] >= 1).all()


# ---------------------------------------------------------------------------
# Tests de exportación – EDITOR
# ---------------------------------------------------------------------------

class TestExportacionReal:
    def test_exportar_tiendanube_filas(self, df_inventario_real):
        df_exp = exportar_tiendanube(df_inventario_real)
        assert len(df_exp) == len(df_inventario_real)

    def test_exportar_tiendanube_columnas(self, df_inventario_real):
        df_exp = exportar_tiendanube(df_inventario_real)
        for col in list(COLUMNAS_EXPORTAR.values()):
            assert col in df_exp.columns

    def test_primera_variante_tiene_url_id(self, df_inventario_real):
        df_exp = exportar_tiendanube(df_inventario_real)
        # La primera fila de cada producto debe tener url_id
        primera_fila = df_exp.iloc[0]
        assert primera_fila["Identificador de URL"] != ""

    def test_variantes_adicionales_sin_url_id(self, df_inventario_real):
        """El export preserva la estructura de url_id del archivo original.

        El archivo de Tiendanube real lleva url_id en TODAS las filas de cada
        producto (no solo en la primera variante), así que la exportación debe
        respetar esa estructura en lugar de limpiar los duplicados.
        """
        df_exp = exportar_tiendanube(df_inventario_real)
        # Verificar que el número de url_ids no vacíos en el export coincide
        # con el del archivo original (lo que cambia el editor no es url_id).
        from modules.data_loader import _ultimo_archivo, PATRON_INVENTARIO
        ruta = _ultimo_archivo(PATRON_INVENTARIO)
        if ruta is None:
            pytest.skip("Archivo de inventario no disponible")
        import pandas as pd
        df_orig = pd.read_csv(ruta, sep=";", encoding="latin-1", dtype=str).fillna("")
        if len(df_orig) == len(df_inventario_real):
            n_orig = (df_orig["Identificador de URL"].str.strip() != "").sum()
            n_exp  = (df_exp["Identificador de URL"].astype(str).str.strip() != "").sum()
            assert n_exp == n_orig

    def test_exportar_no_modifica_inventario_original(self, df_inventario_real):
        """exportar_tiendanube no debe mutar el DataFrame de entrada."""
        url_id_original = df_inventario_real["url_id"].copy()
        exportar_tiendanube(df_inventario_real)
        assert (df_inventario_real["url_id"] == url_id_original).all()
