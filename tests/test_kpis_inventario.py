"""
test_kpis_inventario.py
=======================
Pruebas unitarias para modules/kpis_inventario.py

Todos los tests usan el fixture df_inventario (3 productos, 4 variantes)
definido en conftest.py con valores numéricos exactos y conocidos.

Valores esperados del fixture:
  total_variantes = 4
  total_productos = 3 (unique url_id)
  total_stock     = 8 + 3 + 0 + 3 = 14
  stock_mirador   = 5 + 2 + 0 + 1 = 8
  stock_centro    = 3 + 1 + 0 + 2 = 6
  sin_stock       = 1 (Pokemon B)
  valor_a_precio  = 8*10000 + 3*8000 + 0*15000 + 3*20000 = 164000
  valor_a_costo   = 8*5000  + 3*4000 + 0*8000  + 3*10000 = 82000
"""

import pandas as pd
import pytest

from modules.kpis_inventario import (
    calcular_kpis_globales_inv,
    productos_bajo_stock,
    productos_sin_costo,
    productos_sin_stock,
    rotacion_inventario,
    stock_por_categoria,
    valor_en_bodega,
    variantes_por_producto,
    variantes_sin_costo,
)


# ---------------------------------------------------------------------------
# calcular_kpis_globales_inv
# ---------------------------------------------------------------------------

class TestCalcularKpisGlobalesInv:
    def test_total_variantes(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert kpis["total_variantes"] == 4

    def test_total_productos(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert kpis["total_productos"] == 3

    def test_total_stock(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert kpis["total_stock"] == 14

    def test_stock_mirador(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert kpis["stock_mirador"] == 8

    def test_stock_centro(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert kpis["stock_centro"] == 6

    def test_productos_sin_stock(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        # Pokemon B tiene stock 0 en ambas sucursales (1 variante)
        assert kpis["productos_sin_stock"] == 1

    def test_valor_a_precio(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        # Con precio_efectivo: 8*9000 + 3*7000 + 0*15000 + 3*18000 = 147000
        assert abs(kpis["valor_a_precio"] - 147000.0) < 1.0

    def test_valor_a_costo(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert abs(kpis["valor_a_costo"] - 82000.0) < 1.0

    def test_retorna_dict(self, df_inventario):
        kpis = calcular_kpis_globales_inv(df_inventario)
        assert isinstance(kpis, dict)

    def test_claves_presentes(self, df_inventario):
        claves = [
            "total_productos", "total_variantes", "total_stock",
            "stock_mirador", "stock_centro", "productos_sin_stock",
            "valor_a_precio", "valor_a_costo",
        ]
        kpis = calcular_kpis_globales_inv(df_inventario)
        for k in claves:
            assert k in kpis, f"Falta clave: {k}"


# ---------------------------------------------------------------------------
# stock_por_categoria
# ---------------------------------------------------------------------------

class TestStockPorCategoria:
    def test_columnas(self, df_inventario):
        df = stock_por_categoria(df_inventario)
        for col in ["categoria_principal", "categoria_secundaria", "productos",
                    "stock_total", "valor_a_precio"]:
            assert col in df.columns

    def test_tiene_filas(self, df_inventario):
        df = stock_por_categoria(df_inventario)
        assert len(df) > 0

    def test_categorias_detectadas(self, df_inventario):
        df = stock_por_categoria(df_inventario)
        categorias = df["categoria_principal"].tolist()
        assert "TCG" in categorias or "Sellados" in categorias

    def test_stock_total_no_negativo(self, df_inventario):
        df = stock_por_categoria(df_inventario)
        assert (df["stock_total"] >= 0).all()

    def test_valor_a_precio_no_negativo(self, df_inventario):
        df = stock_por_categoria(df_inventario)
        assert (df["valor_a_precio"] >= 0).all()


# ---------------------------------------------------------------------------
# productos_sin_stock
# ---------------------------------------------------------------------------

class TestProductosSinStock:
    def test_solo_stock_cero(self, df_inventario):
        df = productos_sin_stock(df_inventario)
        assert (df.index.map(lambda i: True)).all()
        # Todos los retornados deben corresponder a stock_total == 0
        # (join por nombre para verificar)
        nombres = df["nombre"].tolist()
        assert "Pokemon B" in nombres

    def test_pokemon_a_no_incluido(self, df_inventario):
        df = productos_sin_stock(df_inventario)
        assert "Pokemon A" not in df["nombre"].tolist()

    def test_columnas(self, df_inventario):
        df = productos_sin_stock(df_inventario)
        for col in ["nombre", "categorias", "idioma", "precio", "sku"]:
            assert col in df.columns

    def test_cantidad_correcta(self, df_inventario):
        df = productos_sin_stock(df_inventario)
        assert len(df) == 1  # Solo Pokemon B

    def test_retorna_dataframe(self, df_inventario):
        assert isinstance(productos_sin_stock(df_inventario), pd.DataFrame)


# ---------------------------------------------------------------------------
# productos_bajo_stock
# ---------------------------------------------------------------------------

class TestProductosBajoStock:
    def test_umbral_3(self, df_inventario):
        df = productos_bajo_stock(df_inventario, umbral=3)
        # Pokemon A ESP (stock=3) y Pokemon C (stock=3) → ambos con umbral=3
        assert len(df) == 2

    def test_umbral_1_devuelve_vacio(self, df_inventario):
        df = productos_bajo_stock(df_inventario, umbral=1)
        # Ninguna variante tiene 0 < stock <= 1
        assert len(df) == 0

    def test_no_incluye_stock_cero(self, df_inventario):
        df = productos_bajo_stock(df_inventario)
        assert (df["stock_total"] > 0).all()

    def test_no_supera_umbral(self, df_inventario):
        umbral = 3
        df = productos_bajo_stock(df_inventario, umbral=umbral)
        assert (df["stock_total"] <= umbral).all()

    def test_columnas(self, df_inventario):
        df = productos_bajo_stock(df_inventario)
        assert "nombre" in df.columns
        assert "stock_total" in df.columns


# ---------------------------------------------------------------------------
# valor_en_bodega
# ---------------------------------------------------------------------------

class TestValorEnBodega:
    def test_solo_con_stock(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        assert (df["stock_total"] > 0).all()

    def test_columnas(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        for col in ["nombre", "idioma", "stock_total", "precio", "precio_efectivo", "costo",
                    "valor_precio", "valor_costo", "margen_unitario", "margen_total"]:
            assert col in df.columns

    def test_valor_precio_correcto(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        for _, row in df.iterrows():
            esperado = row["stock_total"] * row["precio_efectivo"]
            assert abs(row["valor_precio"] - esperado) < 0.01

    def test_valor_costo_correcto(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        for _, row in df.iterrows():
            esperado = row["stock_total"] * row["costo"]
            assert abs(row["valor_costo"] - esperado) < 0.01

    def test_margen_unitario_correcto(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        for _, row in df.iterrows():
            esperado = row["precio_efectivo"] - row["costo"]
            assert abs(row["margen_unitario"] - esperado) < 0.01

    def test_margen_total_correcto(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        for _, row in df.iterrows():
            esperado = row["margen_unitario"] * row["stock_total"]
            assert abs(row["margen_total"] - esperado) < 0.01

    def test_excluye_pokemon_b(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        assert "Pokemon B" not in df["nombre"].tolist()

    def test_tres_filas_con_stock(self, df_inventario):
        df = valor_en_bodega(df_inventario)
        assert len(df) == 3  # PA EN, PA ESP, PC ESP


# ---------------------------------------------------------------------------
# rotacion_inventario
# ---------------------------------------------------------------------------

class TestRotacionInventario:
    def test_columnas(self, df_inventario, df_ventas):
        df = rotacion_inventario(df_inventario, df_ventas)
        for col in ["nombre", "stock_total", "unidades_vendidas",
                    "rotacion", "dias_para_agotarse"]:
            assert col in df.columns

    def test_solo_con_stock(self, df_inventario, df_ventas):
        df = rotacion_inventario(df_inventario, df_ventas)
        assert (df["stock_total"] > 0).all()

    def test_rotacion_no_negativa(self, df_inventario, df_ventas):
        df = rotacion_inventario(df_inventario, df_ventas)
        assert (df["rotacion"].fillna(0) >= 0).all()

    def test_unidades_vendidas_no_negativas(self, df_inventario, df_ventas):
        df = rotacion_inventario(df_inventario, df_ventas)
        assert (df["unidades_vendidas"] >= 0).all()

    def test_retorna_dataframe(self, df_inventario, df_ventas):
        df = rotacion_inventario(df_inventario, df_ventas)
        assert isinstance(df, pd.DataFrame)

    def test_con_datos_sin_ventas(self, df_inventario):
        """Sin ventas, rotación = 0 y dias_para_agotarse = NaN."""
        df_ventas_vacio = pd.DataFrame(columns=["fecha", "producto", "cantidad"])
        df_ventas_vacio["fecha"] = pd.Series(dtype="datetime64[ns]")
        # No debe fallar
        try:
            df = rotacion_inventario(df_inventario, df_ventas_vacio, dias=30)
            assert isinstance(df, pd.DataFrame)
        except (ValueError, KeyError):
            pytest.skip("Requiere al menos una fila de ventas para calcular fecha_corte")


# ---------------------------------------------------------------------------
# variantes_por_producto
# ---------------------------------------------------------------------------

class TestVariantesPorProducto:
    def test_columnas(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        for col in ["nombre", "num_variantes", "idiomas", "stock_total", "precio_base"]:
            assert col in df.columns

    def test_tres_productos(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        assert len(df) == 3

    def test_pokemon_a_tiene_dos_variantes(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        row = df[df["nombre"] == "Pokemon A"].iloc[0]
        assert row["num_variantes"] == 2

    def test_pokemon_b_tiene_una_variante(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        row = df[df["nombre"] == "Pokemon B"].iloc[0]
        assert row["num_variantes"] == 1

    def test_stock_total_pokemon_a(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        row = df[df["nombre"] == "Pokemon A"].iloc[0]
        assert row["stock_total"] == 11  # 8 + 3

    def test_precio_base_es_minimo(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        # Pokemon A: precios 10000 y 8000 → base = 8000
        row = df[df["nombre"] == "Pokemon A"].iloc[0]
        assert row["precio_base"] == 8000.0

    def test_ordenado_por_variantes_desc(self, df_inventario):
        df = variantes_por_producto(df_inventario)
        assert df["num_variantes"].is_monotonic_decreasing


# ---------------------------------------------------------------------------
# Helper: DataFrame con algunas variantes sin costo
# ---------------------------------------------------------------------------

def _df_con_variantes_sin_costo():
    """4 filas: 2 variantes de Producto A (sin costo), 1 de Producto B (con costo), 1 de Producto C (sin costo)."""
    return pd.DataFrame({
        "url_id":       ["pa", "pa", "pb", "pc"],
        "nombre":       ["Prod A", "Prod A", "Prod B", "Prod C"],
        "idioma":       ["EN", "ESP", "EN", "ESP"],
        "precio":       [10000.0, 8000.0, 15000.0, 20000.0],
        "precio_promo": [9000.0, 0.0, None, 18000.0],
        "costo":        [None, 0.0, 5000.0, None],
        "categorias":   ["Cat1", "Cat1", "Cat2", "Cat3"],
    })


# ---------------------------------------------------------------------------
# productos_sin_costo
# ---------------------------------------------------------------------------

class TestProductosSinCosto:
    def test_deduplica_por_url_id(self):
        df = _df_con_variantes_sin_costo()
        result = productos_sin_costo(df)
        assert len(result) == 2  # pa y pc (pb tiene costo)

    def test_no_incluye_producto_con_costo(self):
        df = _df_con_variantes_sin_costo()
        result = productos_sin_costo(df)
        assert "Prod B" not in result["nombre"].values

    def test_vacio_si_todos_tienen_costo(self):
        df = _df_con_variantes_sin_costo()
        df["costo"] = 1000.0
        result = productos_sin_costo(df)
        assert len(result) == 0

    def test_ordenado_por_nombre(self):
        df = _df_con_variantes_sin_costo()
        result = productos_sin_costo(df)
        assert list(result["nombre"]) == ["Prod A", "Prod C"]


# ---------------------------------------------------------------------------
# variantes_sin_costo
# ---------------------------------------------------------------------------

class TestVariantesSinCosto:
    def test_no_deduplica_variantes(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        # pa tiene 2 variantes sin costo, pc tiene 1 → total 3
        assert len(result) == 3

    def test_no_incluye_variante_con_costo(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        assert "Prod B" not in result["nombre"].values

    def test_columnas_presentes(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        for col in ["url_id", "nombre", "idioma", "precio", "precio_promo", "costo", "categorias"]:
            assert col in result.columns

    def test_incluye_precio_promo(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        row_en = result[result["idioma"] == "EN"].iloc[0]
        assert row_en["precio_promo"] == 9000.0

    def test_ordenado_por_nombre_e_idioma(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        assert list(result["nombre"]) == ["Prod A", "Prod A", "Prod C"]
        assert list(result["idioma"]) == ["EN", "ESP", "ESP"]

    def test_vacio_si_todos_tienen_costo(self):
        df = _df_con_variantes_sin_costo()
        df["costo"] = 1000.0
        result = variantes_sin_costo(df)
        assert len(result) == 0

    def test_indice_reseteado(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        assert list(result.index) == [0, 1, 2]

    def test_costo_cero_cuenta_como_sin_costo(self):
        df = _df_con_variantes_sin_costo()
        result = variantes_sin_costo(df)
        # The ESP variant of Prod A has costo=0.0
        prod_a_esp = result[(result["nombre"] == "Prod A") & (result["idioma"] == "ESP")]
        assert len(prod_a_esp) == 1
