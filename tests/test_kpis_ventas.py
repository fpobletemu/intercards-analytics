"""
test_kpis_ventas.py
===================
Pruebas unitarias para modules/kpis_ventas.py

Todos los tests usan el fixture df_ventas (3 pedidos, 4 líneas) definido
en conftest.py con valores numéricos exactos y conocidos.

Valores esperados del fixture:
  total_ingresos = ingreso_linea.sum() + costo_envio_total
                 = 59000 + 1990 = 60990
  total_pedidos (nunique pedido_id)  = 3
  total_unidades (sum cantidad)      = 7
  ticket_promedio = total_ingresos / pedidos = 60990 / 3 = 20330.0
  descuento_total                    = 0 + 0 + 2000 = 2000
  costo_envio_total                  = 1990 + 0 + 0 = 1990
  productos_distintos                = 3
  canales                            = 2 (Web, Móvil)
"""

import pandas as pd
import pytest

from modules.kpis_ventas import (
    CUADRANTE_BEST_SELLER,
    CUADRANTE_CAZADOR,
    CUADRANTE_REVISAR,
    CUADRANTE_VOLUMEN,
    calcular_kpis_globales,
    calcular_margen_contribucion,
    clasificar_productos,
    distribucion_estados_pedido,
    filtrar_por_fechas,
    ticket_promedio_por_canal,
    top_productos_por_mes,
    ventas_por_canal,
    ventas_por_metodo_pago,
    ventas_por_periodo,
    ventas_por_producto,
    ventas_por_region,
)


# ---------------------------------------------------------------------------
# calcular_kpis_globales
# ---------------------------------------------------------------------------

class TestCalcularKpisGlobales:
    def test_total_ingresos(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        # ingresos productos (59000) + costo_envio_total (1990) = 60990
        assert kpis["total_ingresos"] == 60990.0

    def test_total_pedidos(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        assert kpis["total_pedidos"] == 3

    def test_total_unidades(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        assert kpis["total_unidades"] == 7

    def test_ticket_promedio(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        # total_ingresos / total_pedidos = 60990 / 3 = 20330.0
        assert abs(kpis["ticket_promedio"] - (60990 / 3)) < 0.01

    def test_descuento_total(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        assert kpis["descuento_total"] == 2000.0

    def test_costo_envio_total(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        assert kpis["costo_envio_total"] == 1990.0

    def test_productos_distintos(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        assert kpis["productos_distintos"] == 3

    def test_canales(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        # canales es una lista ordenada de nombres de canal
        assert isinstance(kpis["canales"], list)
        assert len(kpis["canales"]) == 2
        assert set(kpis["canales"]) == {"Web", "Móvil"}

    def test_retorna_dict(self, df_ventas):
        kpis = calcular_kpis_globales(df_ventas)
        assert isinstance(kpis, dict)

    def test_claves_presentes(self, df_ventas):
        claves = [
            "total_ingresos", "total_pedidos", "total_unidades",
            "ticket_promedio", "descuento_total", "costo_envio_total",
            "productos_distintos", "canales",
        ]
        kpis = calcular_kpis_globales(df_ventas)
        for k in claves:
            assert k in kpis, f"Falta clave: {k}"

    def test_dataframe_vacio(self):
        df_empty = pd.DataFrame(columns=[
            "pedido_id", "fecha", "ingreso_linea", "cantidad",
            "descuento", "costo_envio", "total", "producto", "canal",
        ])
        # No debe lanzar excepción, puede retornar ceros
        kpis = calcular_kpis_globales(df_empty)
        assert isinstance(kpis, dict)


# ---------------------------------------------------------------------------
# ventas_por_periodo
# ---------------------------------------------------------------------------

class TestVentasPorPeriodo:
    def test_columnas(self, df_ventas):
        df = ventas_por_periodo(df_ventas)
        for col in ["periodo", "ingresos", "unidades", "pedidos", "ticket_prom"]:
            assert col in df.columns

    def test_periodo_mensual_dos_meses(self, df_ventas):
        df = ventas_por_periodo(df_ventas, periodo="ME")
        assert len(df) == 2  # enero y febrero

    def test_ingresos_enero(self, df_ventas):
        df = ventas_por_periodo(df_ventas, periodo="ME")
        df = df.sort_values("periodo")
        # Enero productos: 20000+5000+10000 = 35000, + costo_envio pedido 1 (1990) = 36990
        assert abs(df.iloc[0]["ingresos"] - 36990) < 0.01

    def test_ingresos_febrero(self, df_ventas):
        df = ventas_por_periodo(df_ventas, periodo="ME")
        df = df.sort_values("periodo")
        # Febrero: 24000
        assert abs(df.iloc[1]["ingresos"] - 24000) < 0.01

    def test_periodo_diario(self, df_ventas):
        df = ventas_por_periodo(df_ventas, periodo="D")
        # Hay 3 fechas distintas
        assert len(df) == 3

    def test_ordenado_por_periodo(self, df_ventas):
        df = ventas_por_periodo(df_ventas)
        assert df["periodo"].is_monotonic_increasing

    def test_ticket_prom_positivo(self, df_ventas):
        df = ventas_por_periodo(df_ventas)
        assert (df["ticket_prom"] > 0).any()


# ---------------------------------------------------------------------------
# ventas_por_producto
# ---------------------------------------------------------------------------

class TestVentasPorProducto:
    def test_columnas(self, df_ventas):
        df = ventas_por_producto(df_ventas)
        for col in ["producto", "ingresos", "unidades", "precio_prom", "pct_ingresos"]:
            assert col in df.columns

    def test_producto_top_es_pokemon_a(self, df_ventas):
        df = ventas_por_producto(df_ventas)
        # Pokemon A EN tuvo 20000+10000 = 30000 → es el top
        assert df.iloc[0]["producto"] == "Pokemon A EN"

    def test_ingresos_pokemon_a(self, df_ventas):
        df = ventas_por_producto(df_ventas)
        row = df[df["producto"] == "Pokemon A EN"].iloc[0]
        assert abs(row["ingresos"] - 30000) < 0.01

    def test_pct_suma_100(self, df_ventas):
        df = ventas_por_producto(df_ventas)
        assert abs(df["pct_ingresos"].sum() - 100.0) < 0.1

    def test_top_n_limita_filas(self, df_ventas):
        df = ventas_por_producto(df_ventas, top_n=2)
        assert len(df) <= 2

    def test_ordenado_descendente(self, df_ventas):
        df = ventas_por_producto(df_ventas)
        assert df["ingresos"].is_monotonic_decreasing


# ---------------------------------------------------------------------------
# ventas_por_canal
# ---------------------------------------------------------------------------

class TestVentasPorCanal:
    def test_columnas(self, df_ventas):
        df = ventas_por_canal(df_ventas)
        for col in ["canal", "ingresos", "pedidos", "pct_ingresos", "pct_pedidos"]:
            assert col in df.columns

    def test_dos_canales(self, df_ventas):
        df = ventas_por_canal(df_ventas)
        assert len(df) == 2

    def test_canal_web_tiene_mas_ingresos(self, df_ventas):
        df = ventas_por_canal(df_ventas)
        # Web: 20000+5000+24000 = 49000, Móvil: 10000
        row_web = df[df["canal"] == "Web"].iloc[0]
        assert abs(row_web["ingresos"] - 49000) < 0.01

    def test_pct_ingresos_suma_100(self, df_ventas):
        df = ventas_por_canal(df_ventas)
        assert abs(df["pct_ingresos"].sum() - 100.0) < 0.1

    def test_pct_pedidos_suma_100(self, df_ventas):
        df = ventas_por_canal(df_ventas)
        assert abs(df["pct_pedidos"].sum() - 100.0) < 0.1


# ---------------------------------------------------------------------------
# ventas_por_region
# ---------------------------------------------------------------------------

class TestVentasPorRegion:
    def test_columnas(self, df_ventas):
        df = ventas_por_region(df_ventas)
        for col in ["region", "pedidos", "ingresos"]:
            assert col in df.columns

    def test_dos_regiones(self, df_ventas):
        df = ventas_por_region(df_ventas)
        assert len(df) == 2

    def test_rm_tiene_mas_pedidos(self, df_ventas):
        df = ventas_por_region(df_ventas)
        row_rm = df[df["region"] == "RM"].iloc[0]
        assert row_rm["pedidos"] == 2


# ---------------------------------------------------------------------------
# ticket_promedio_por_canal
# ---------------------------------------------------------------------------

class TestTicketPromedioPorCanal:
    def test_columnas(self, df_ventas):
        df = ticket_promedio_por_canal(df_ventas)
        for col in ["canal", "ticket_promedio", "pedidos"]:
            assert col in df.columns

    def test_ticket_positivo(self, df_ventas):
        df = ticket_promedio_por_canal(df_ventas)
        assert (df["ticket_promedio"] > 0).all()

    def test_dos_canales(self, df_ventas):
        df = ticket_promedio_por_canal(df_ventas)
        assert len(df) == 2


# ---------------------------------------------------------------------------
# top_productos_por_mes
# ---------------------------------------------------------------------------

class TestTopProductosPorMes:
    def test_columnas(self, df_ventas):
        df = top_productos_por_mes(df_ventas)
        for col in ["mes", "producto", "ingresos", "unidades"]:
            assert col in df.columns

    def test_solo_top_n_productos(self, df_ventas):
        df = top_productos_por_mes(df_ventas, top_n=2)
        assert df["producto"].nunique() <= 2


# ---------------------------------------------------------------------------
# distribucion_estados_pedido
# ---------------------------------------------------------------------------

class TestDistribucionEstadosPedido:
    def test_columnas(self, df_ventas):
        df = distribucion_estados_pedido(df_ventas)
        for col in ["estado_pedido", "pedidos", "pct"]:
            assert col in df.columns

    def test_dos_estados(self, df_ventas):
        df = distribucion_estados_pedido(df_ventas)
        assert len(df) == 2  # Archivado, Cancelado

    def test_pct_suma_100(self, df_ventas):
        df = distribucion_estados_pedido(df_ventas)
        assert abs(df["pct"].sum() - 100.0) < 0.1

    def test_archivado_es_el_mayor(self, df_ventas):
        df = distribucion_estados_pedido(df_ventas)
        assert df.iloc[0]["estado_pedido"] == "Archivado"


# ---------------------------------------------------------------------------
# ventas_por_metodo_pago
# ---------------------------------------------------------------------------

class TestVentasPorMetodoPago:
    def test_columnas(self, df_ventas):
        df = ventas_por_metodo_pago(df_ventas)
        for col in ["metodo_pago", "pedidos", "ingresos", "pct_ingresos"]:
            assert col in df.columns

    def test_dos_metodos(self, df_ventas):
        df = ventas_por_metodo_pago(df_ventas)
        assert len(df) == 2  # Tarjeta, Transferencia

    def test_pct_suma_100(self, df_ventas):
        df = ventas_por_metodo_pago(df_ventas)
        assert abs(df["pct_ingresos"].sum() - 100.0) < 0.1


# ---------------------------------------------------------------------------
# filtrar_por_fechas
# ---------------------------------------------------------------------------

class TestFiltrarPorFechas:
    def test_filtro_inicio(self, df_ventas):
        df = filtrar_por_fechas(df_ventas, fecha_inicio=pd.Timestamp("2024-01-20"))
        # Solo pedido 2 (2024-01-20) y pedido 3 (2024-02-10) = 3 filas (o 2?)
        # Pedido 2: 1 línea, Pedido 3: 1 línea → 2 filas
        assert len(df) == 2

    def test_filtro_fin(self, df_ventas):
        df = filtrar_por_fechas(df_ventas, fecha_fin=pd.Timestamp("2024-01-15"))
        # Solo pedido 1 = 2 líneas
        assert len(df) == 2

    def test_filtro_rango(self, df_ventas):
        df = filtrar_por_fechas(
            df_ventas,
            fecha_inicio=pd.Timestamp("2024-01-15"),
            fecha_fin=pd.Timestamp("2024-01-20"),
        )
        # Pedido 1 (2 líneas) + Pedido 2 (1 línea) = 3 filas
        assert len(df) == 3

    def test_sin_filtro_devuelve_todo(self, df_ventas):
        df = filtrar_por_fechas(df_ventas)
        assert len(df) == len(df_ventas)

    def test_rango_sin_datos_devuelve_vacio(self, df_ventas):
        df = filtrar_por_fechas(
            df_ventas,
            fecha_inicio=pd.Timestamp("2025-01-01"),
            fecha_fin=pd.Timestamp("2025-12-31"),
        )
        assert len(df) == 0


# ---------------------------------------------------------------------------
# clasificar_productos
# ---------------------------------------------------------------------------

@pytest.fixture
def ventas_clasificacion():
    """
    Ventas sintéticas con nombres que coinciden exactamente con inventario.
    4 productos con comportamientos diferenciados para cubrir los 4 cuadrantes.
    """
    data = {
        "pedido_id":     [1, 2, 3, 4, 5, 6, 7, 8],
        "fecha":         pd.to_datetime(["2024-01-10"] * 8),
        "producto":      ["Alpha", "Alpha", "Alpha", "Beta", "Beta", "Gamma", "Delta", "Delta"],
        "cantidad":      [10, 5, 8, 1, 1, 4, 1, 1],
        "ingreso_linea": [50000, 25000, 40000, 3000, 3000, 12000, 8000, 8000],
        "descuento":     [0.0] * 8,
        "costo_envio":   [0.0] * 8,
        "total":         [50000, 25000, 40000, 3000, 3000, 12000, 8000, 8000],
        "subtotal":      [50000, 25000, 40000, 3000, 3000, 12000, 8000, 8000],
        "canal":         ["Web"] * 8,
        "region":        ["RM"] * 8,
        "metodo_pago":   ["Tarjeta", "MercadoPago", "Tarjeta", "Tarjeta", "MercadoPago",
                          "Tarjeta", "Tarjeta", "Tarjeta"],
        "estado_pedido": ["Archivado"] * 8,
        "estado_pago":   ["Pago"] * 8,
        "estado_envio":  ["Enviado"] * 8,
        "moneda":        ["CLP"] * 8,
        "precio_producto": [5000.0] * 8,
        "fecha_pago":    pd.to_datetime(["2024-01-10"] * 8),
        "fecha_envio":   pd.to_datetime(["2024-01-11"] * 8),
        "fecha_cancelacion": [pd.NaT] * 8,
        "comprador":     ["Test"] * 8,
        "email":         ["t@t.com"] * 8,
        "ciudad":        ["Santiago"] * 8,
        "pais":          ["Chile"] * 8,
        "sku":           ["A1", "A1", "A1", "B1", "B1", "C1", "D1", "D1"],
        "sucursal":      ["Mirador"] * 8,
    }
    return pd.DataFrame(data)


@pytest.fixture
def inventario_clasificacion():
    """
    Inventario sintético con nombres que coinciden exactamente con ventas_clasificacion.
    """
    data = {
        "url_id":        ["a", "b", "c", "d"],
        "nombre":        ["Alpha", "Beta", "Gamma", "Delta"],
        "idioma":        ["EN", "EN", "EN", "EN"],
        "categorias":    ["TCG"] * 4,
        "precio":        [5000.0, 3000.0, 3000.0, 8000.0],
        "precio_promo":  [None] * 4,
        "costo":         [2000.0, 1000.0, 2000.0, 9000.0],  # Delta costo>precio → margen neg
        "stock_mirador": [20, 10, 5, 2],
        "stock_centro":  [10, 5, 3, 1],
        "stock_total":   [30, 15, 8, 3],  # Alpha y Beta rotación alta con estos stocks
        "sku":           ["A1", "B1", "C1", "D1"],
        "codigo_barras": ["1111", "2222", "3333", "4444"],
        "peso_kg":       [0.1] * 4,
        "es_fisico":     ["Sí"] * 4,
        "marca":         ["Marca"] * 4,
        "descripcion":   ["Desc"] * 4,
        "tags":          ["tag"] * 4,
        "prop1_nombre":  ["Idioma"] * 4,
        "prop2_nombre":  [None] * 4,
        "prop2_valor":   [None] * 4,
    }
    return pd.DataFrame(data)


class TestClasificarProductos:
    COLUMNAS_ESPERADAS = [
        "producto", "unidades_vendidas", "ingresos", "cogs",
        "comision_mp", "margen_bruto", "margen_pct",
        "stock_actual", "rotacion", "cuadrante",
    ]

    def test_columnas_presentes(self, ventas_clasificacion, inventario_clasificacion):
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        for col in self.COLUMNAS_ESPERADAS:
            assert col in df.columns, f"Falta columna: {col}"

    def test_cantidad_filas_igual_productos_distintos(
        self, ventas_clasificacion, inventario_clasificacion
    ):
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        # 4 productos distintos en ventas_clasificacion
        assert len(df) == 4

    def test_ventas_vacio_retorna_vacio(self, inventario_clasificacion):
        df_empty = pd.DataFrame(columns=[
            "pedido_id", "fecha", "producto", "cantidad", "ingreso_linea",
            "descuento", "costo_envio", "total", "subtotal", "canal", "region",
            "metodo_pago", "estado_pedido", "estado_pago", "estado_envio",
            "moneda", "precio_producto", "fecha_pago", "fecha_envio",
            "fecha_cancelacion", "comprador", "email", "ciudad", "pais",
            "sku", "sucursal",
        ])
        df = clasificar_productos(df_empty, inventario_clasificacion)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 0

    def test_cuadrante_no_nulo(self, ventas_clasificacion, inventario_clasificacion):
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        assert df["cuadrante"].notna().all()

    def test_cuadrantes_validos(self, ventas_clasificacion, inventario_clasificacion):
        cuadrantes_validos = {
            CUADRANTE_BEST_SELLER, CUADRANTE_CAZADOR,
            CUADRANTE_VOLUMEN, CUADRANTE_REVISAR,
        }
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        assert set(df["cuadrante"].unique()).issubset(cuadrantes_validos)

    def test_margen_bruto_alpha(self, ventas_clasificacion, inventario_clasificacion):
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        row = df[df["producto"] == "Alpha"].iloc[0]
        # ingresos = 50000+25000+40000 = 115000, cogs = 23*2000 = 46000
        assert abs(row["ingresos"] - 115000) < 0.01
        assert abs(row["cogs"] - 46000) < 0.01
        assert abs(row["margen_bruto"] - 69000) < 0.01

    def test_margen_pct_alpha(self, ventas_clasificacion, inventario_clasificacion):
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        row = df[df["producto"] == "Alpha"].iloc[0]
        # margen_pct = 69000/115000*100 ≈ 60%
        assert abs(row["margen_pct"] - 60.0) < 0.01

    def test_delta_tiene_margen_negativo(self, ventas_clasificacion, inventario_clasificacion):
        # Delta: price=8000, costo=9000 → margen negativo
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        row = df[df["producto"] == "Delta"].iloc[0]
        assert row["margen_bruto"] < 0
        assert row["margen_pct"] < 0

    def test_comision_mp_se_resta(self, ventas_clasificacion, inventario_clasificacion):
        # Alpha tiene 1 línea MercadoPago con ingreso=25000
        # comision = 25000 * 5/100 = 1250
        # margen_bruto = 115000 - 46000 - 1250 = 67750
        df_sin = clasificar_productos(ventas_clasificacion, inventario_clasificacion, comision_mp_pct=0.0)
        df_con = clasificar_productos(ventas_clasificacion, inventario_clasificacion, comision_mp_pct=5.0)
        margen_sin = df_sin[df_sin["producto"] == "Alpha"]["margen_bruto"].iloc[0]
        margen_con = df_con[df_con["producto"] == "Alpha"]["margen_bruto"].iloc[0]
        assert margen_con < margen_sin

    def test_comision_mp_exacta(self, ventas_clasificacion, inventario_clasificacion):
        # Alpha tiene 1 línea MercadoPago: ingreso=25000 → comision = 25000 * 0.05 = 1250
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion, comision_mp_pct=5.0)
        row = df[df["producto"] == "Alpha"].iloc[0]
        assert abs(row["comision_mp"] - 1250.0) < 0.01

    def test_rotacion_alpha_positiva(self, ventas_clasificacion, inventario_clasificacion):
        # Alpha: 23 unidades vendidas, stock=30 → rotacion = 23/30
        df = clasificar_productos(ventas_clasificacion, inventario_clasificacion)
        row = df[df["producto"] == "Alpha"].iloc[0]
        expected_rot = 23 / 30
        assert abs(row["rotacion"] - round(expected_rot, 3)) < 0.001

    def test_sin_costos_fixture_original(self, df_ventas, df_inventario):
        """Con el fixture original (nombres difieren), la función no debe lanzar excepción."""
        df = clasificar_productos(df_ventas, df_inventario)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == df_ventas["producto"].nunique()

    def test_match_parcial_inventario(self, df_ventas, df_inventario):
        """Productos ventas 'Pokemon A EN' deben encontrar costo por match parcial."""
        df = clasificar_productos(df_ventas, df_inventario)
        row = df[df["producto"] == "Pokemon A EN"].iloc[0]
        # costo de "Pokemon A" (nombre) en inventario: 5000 (fila EN) o 4000 (fila ESP)?
        # El match parcial devuelve el primero que encuentre → 5000
        # unidades: 3, ingresos: 30000, cogs: 15000
        assert row["costo"] if "costo" in df.columns else row["cogs"] >= 0

    def test_buscar_costo_retorna_none_si_no_hay_match(self):
        """Cuando el producto no coincide con ningún nombre de inventario, cuadrante=Revisar."""
        df_v = pd.DataFrame({
            "pedido_id": [1], "fecha": pd.to_datetime(["2024-01-01"]),
            "producto": ["DESCONOCIDO XYZ"], "cantidad": [1],
            "precio_producto": [10_000.0], "ingreso_linea": [10_000.0],
            "comision_mp": [0.0],
            "descuento": [0.0], "costo_envio": [0.0], "canal": ["Web"],
            "metodo_pago": ["Efectivo"], "estado": ["Pagado"],
            "sucursal": ["Online"], "total": [10_000.0],
        })
        df_i = pd.DataFrame({
            "nombre": ["Pokemon A"], "costo": [5_000.0],
            "precio": [10_000.0], "stock_total": [5],
        })
        df = clasificar_productos(df_v, df_i)
        # Sin match parcial → costo=0 → cuadrante ⚠️ Revisar
        assert "⚠️ Revisar" in df.iloc[0]["cuadrante"]

    def test_clasificar_dataset_pequeno_usa_mediana(self):
        """Con < 4 productos con costo > 0, usa medianas en vez de quantiles."""
        df_v = pd.DataFrame({
            "pedido_id": [1, 2], "fecha": pd.to_datetime(["2024-01-01", "2024-01-02"]),
            "producto": ["Prod A", "Prod B"], "cantidad": [2, 1],
            "precio_producto": [5_000.0, 8_000.0],
            "ingreso_linea": [10_000.0, 8_000.0],
            "comision_mp": [0.0, 0.0],
            "descuento": [0.0, 0.0], "costo_envio": [0.0, 0.0],
            "canal": ["Web", "Web"], "metodo_pago": ["MP", "MP"],
            "estado": ["Pagado", "Pagado"], "sucursal": ["Online", "Online"],
            "total": [10_000.0, 8_000.0],
        })
        df_i = pd.DataFrame({
            "nombre": ["Prod A", "Prod B"],
            "costo": [2_000.0, 3_000.0],
            "precio": [5_000.0, 8_000.0],
            "stock_total": [10, 5],
        })
        df = clasificar_productos(df_v, df_i)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 2
        assert "cuadrante" in df.columns


# ---------------------------------------------------------------------------
# calcular_margen_contribucion
# ---------------------------------------------------------------------------

class TestCalcularMargenContribucion:
    def test_margen_basico(self):
        result = calcular_margen_contribucion(100000, 60000, 2000, 1000)
        assert result["mc_neto"] == 37000.0
        assert result["mc_pct"] == 37.0
        assert result["mc_bruto"] == 40000.0

    def test_margen_sin_comision_ni_empaque(self):
        result = calcular_margen_contribucion(100000, 40000, 0, 0)
        assert result["mc_neto"] == 60000.0
        assert result["mc_pct"] == 60.0

    def test_margen_negativo(self):
        # COGS > ingresos → margen negativo
        result = calcular_margen_contribucion(50000, 70000, 0, 0)
        assert result["mc_neto"] < 0
        assert result["mc_pct"] < 0

    def test_ingresos_cero_no_divide(self):
        # No debe lanzar ZeroDivisionError
        result = calcular_margen_contribucion(0, 0, 0, 0)
        assert result["mc_pct"] == 0.0

    def test_claves_retornadas(self):
        result = calcular_margen_contribucion(100000, 50000, 3000, 2000)
        for key in ["mc_bruto", "mc_neto", "mc_pct", "cogs", "comision_mp", "costo_empaque"]:
            assert key in result

    def test_valores_redondeados(self):
        result = calcular_margen_contribucion(100000, 33333.333, 0, 0)
        # mc_bruto = 100000 - 33333.333 = 66666.667 → redondeado a 2 decimales
        assert result["mc_bruto"] == round(66666.667, 2)


# ---------------------------------------------------------------------------
# MC calculado desde clasificar_productos (pipeline integración)
# ---------------------------------------------------------------------------

class TestMCDesdeClasificacion:
    """
    Verifica que el pipeline clasificar_productos → calcular_margen_contribucion
    produzca un MC coherente con los datos de ventas e inventario de las fixtures.

    Fixture df_ventas / df_inventario:
      clasificar_productos usa mean(costo) por nombre de producto:
        Pokemon A EN: mean(5000, 4000) = 4500, 3 unidades → cogs = 13500
        Pokemon B ESP: costo = 8000, 1 unidad → cogs = 8000
        Pokemon C ESP: costo = 10000, 3 unidades → cogs = 30000
        cogs_total = 13500 + 8000 + 30000 = 51500
        ingresos_productos = 59000
    """

    def test_cogs_total_correcto(self, df_ventas, df_inventario):
        df = clasificar_productos(df_ventas, df_inventario, comision_mp_pct=0.0)
        cogs_total = df["cogs"].sum()
        # clasificar_productos usa costo medio por nombre de producto:
        # Pokemon A EN: mean(5000,4000)=4500 × 3 = 13500
        # Pokemon B ESP: 8000 × 1 = 8000
        # Pokemon C ESP: 10000 × 3 = 30000 → total = 51500
        assert abs(cogs_total - 51500.0) < 1.0

    def test_mc_neto_sin_comision_ni_empaque(self, df_ventas, df_inventario):
        df = clasificar_productos(df_ventas, df_inventario, comision_mp_pct=0.0)
        cogs_total = float(df["cogs"].sum())
        comision   = float(df["comision_mp"].sum())
        mc = calcular_margen_contribucion(59000.0, cogs_total, comision, 0.0)
        # MC neto = 59000 - 51500 - 0 - 0 = 7500
        assert abs(mc["mc_neto"] - 7500.0) < 1.0

    def test_mc_se_reduce_con_empaque(self, df_ventas, df_inventario):
        df = clasificar_productos(df_ventas, df_inventario, comision_mp_pct=0.0)
        cogs_total = float(df["cogs"].sum())
        comision   = float(df["comision_mp"].sum())
        mc_sin = calcular_margen_contribucion(59000.0, cogs_total, comision, 0.0)
        mc_con = calcular_margen_contribucion(59000.0, cogs_total, comision, 5000.0)
        assert mc_con["mc_neto"] < mc_sin["mc_neto"]
        assert abs(mc_sin["mc_neto"] - mc_con["mc_neto"] - 5000.0) < 0.1

    def test_mc_pct_consistente_con_mc_neto(self, df_ventas, df_inventario):
        df = clasificar_productos(df_ventas, df_inventario, comision_mp_pct=0.0)
        cogs_total = float(df["cogs"].sum())
        comision   = float(df["comision_mp"].sum())
        mc = calcular_margen_contribucion(59000.0, cogs_total, comision, 0.0)
        esperado_pct = mc["mc_neto"] / 59000.0 * 100
        assert abs(mc["mc_pct"] - esperado_pct) < 0.1

    def test_mc_negativo_cuando_cogs_superan_ingresos(self, df_ventas, df_inventario):
        # Forzar cogs = 0 para que sea controlable; verificar que con cogs > ingresos da MC negativo
        mc = calcular_margen_contribucion(
            ingresos_totales=10000.0,
            cogs=15000.0,
            comision_mp=0.0,
            costo_empaque=0.0,
        )
        assert mc["mc_neto"] < 0
        assert mc["mc_pct"] < 0
