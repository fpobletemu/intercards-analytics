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
    calcular_kpis_globales,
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

    def test_retorna_dataframe(self, df_ventas):
        df = top_productos_por_mes(df_ventas)
        assert isinstance(df, pd.DataFrame)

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
