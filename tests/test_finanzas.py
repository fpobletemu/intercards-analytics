"""
test_finanzas.py
================
Pruebas unitarias para:
  - modules/database.py — RemuneracionesDB, MetaVentasDB, PresupuestoDB
  - modules/finanzas.py — calcular_estado_resultados, calcular_punto_equilibrio,
                           calcular_flujo_caja, comparar_presupuesto_vs_real

Cada clase DB redirige _DB_PATH a un archivo temporal para aislamiento total.
"""

from __future__ import annotations

from datetime import date

import pytest

import modules.database as db_module
from modules.database import (
    RemuneracionesDB,
    MetaVentasDB,
    PresupuestoDB,
)
from modules.finanzas import (
    calcular_amortizacion,
    calcular_comision_ventas,
    calcular_estado_resultados,
    calcular_punto_equilibrio,
    calcular_flujo_caja,
    comparar_presupuesto_vs_real,
    prorratear_por_periodo,
)


# ---------------------------------------------------------------------------
# Fixture: base de datos temporal aislada
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    """Redirige _DB_PATH a un SQLite temporal y reinicializa las tablas."""
    tmp_db = tmp_path / "test_finanzas.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()
    yield tmp_db


# ===========================================================================
# RemuneracionesDB
# ===========================================================================

class TestRemuneracionesDB:

    def test_tipos_constantes(self):
        assert RemuneracionesDB.TIPOS == ["Sueldo", "Bono", "Honorario", "Comisión"]

    def test_agregar_retorna_id(self):
        rdb = RemuneracionesDB()
        rid = rdb.agregar("2024-01-31", "Ana López", "Vendedor", "Sueldo", 500_000)
        assert isinstance(rid, int)
        assert rid > 0

    def test_agregar_acepta_date_object(self):
        rdb = RemuneracionesDB()
        rdb.agregar(date(2024, 2, 29), "Carlos Ruiz", "Dev", "Honorario", 300_000)
        items = rdb.listar()
        assert len(items) == 1
        assert items[0]["fecha"] == "2024-02-29"

    def test_listar_orden_descendente(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana",    "Vendedor", "Sueldo", 500_000)
        rdb.agregar("2024-02-28", "Carlos", "Dev",      "Sueldo", 600_000)
        items = rdb.listar()
        assert items[0]["nombre"] == "Carlos"
        assert items[1]["nombre"] == "Ana"

    def test_listar_filtro_fecha_inicio(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana",    "Vendedor", "Sueldo", 500_000)
        rdb.agregar("2024-02-28", "Carlos", "Dev",      "Sueldo", 600_000)
        items = rdb.listar(fecha_inicio="2024-02-01")
        assert len(items) == 1
        assert items[0]["nombre"] == "Carlos"

    def test_listar_filtro_fecha_fin(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana",    "Vendedor", "Sueldo", 500_000)
        rdb.agregar("2024-02-28", "Carlos", "Dev",      "Sueldo", 600_000)
        items = rdb.listar(fecha_fin="2024-01-31")
        assert len(items) == 1
        assert items[0]["nombre"] == "Ana"

    def test_listar_vacio(self):
        rdb = RemuneracionesDB()
        assert rdb.listar() == []

    def test_actualizar(self):
        rdb = RemuneracionesDB()
        rid = rdb.agregar("2024-01-31", "Ana", "Vendedor", "Sueldo", 500_000)
        rdb.actualizar(rid, "2024-01-31", "Ana López", "Jefe Ventas", "Sueldo", 650_000)
        items = rdb.listar()
        assert items[0]["nombre"] == "Ana López"
        assert items[0]["rol"]    == "Jefe Ventas"
        assert items[0]["monto"]  == 650_000.0

    def test_eliminar(self):
        rdb = RemuneracionesDB()
        rid = rdb.agregar("2024-01-31", "Ana", "Vendedor", "Sueldo", 500_000)
        rdb.eliminar(rid)
        assert rdb.listar() == []

    def test_total_sin_filtro(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana",    "Vendedor", "Sueldo",    500_000)
        rdb.agregar("2024-01-31", "Carlos", "Dev",      "Honorario", 300_000)
        assert rdb.total() == 800_000.0

    def test_total_con_filtro_fecha(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana",    "Vendedor", "Sueldo",    500_000)
        rdb.agregar("2024-02-28", "Carlos", "Dev",      "Honorario", 300_000)
        assert rdb.total(fecha_inicio="2024-02-01") == 300_000.0

    def test_total_por_tipo(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana",    "Vendedor", "Sueldo",    500_000)
        rdb.agregar("2024-01-31", "Bono A", "",         "Bono",      100_000)
        rdb.agregar("2024-01-31", "Carlos", "Dev",      "Honorario", 300_000)
        assert rdb.total_por_tipo("Sueldo")    == 500_000.0
        assert rdb.total_por_tipo("Bono")      == 100_000.0
        assert rdb.total_por_tipo("Honorario") == 300_000.0
        assert rdb.total_por_tipo("Comisión")  == 0.0

    def test_listar_por_nombre(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-31", "Ana", "Vendedor", "Sueldo", 500_000)
        rdb.agregar("2024-02-28", "Ana", "Vendedor", "Sueldo", 550_000)
        rdb.agregar("2024-01-31", "Carlos", "Dev",   "Sueldo", 600_000)
        items = rdb.listar_por_nombre("Ana")
        assert len(items) == 2
        for item in items:
            assert item["nombre"] == "Ana"

    def test_total_vacio_es_cero(self):
        rdb = RemuneracionesDB()
        assert rdb.total() == 0.0

    def test_agregar_con_pct_comision(self):
        rdb = RemuneracionesDB()
        rid = rdb.agregar("2024-03-31", "Lucas", "Vendedor", "Comisión", 25_000, pct_comision=5.0)
        item = rdb.listar()[0]
        assert item["id"] == rid
        assert item["pct_comision"] == 5.0

    def test_pct_comision_default_cero(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-03-31", "Ana", "Vendedor", "Sueldo", 500_000)
        item = rdb.listar()[0]
        assert item["pct_comision"] == 0.0

    def test_actualizar_pct_comision(self):
        rdb = RemuneracionesDB()
        rid = rdb.agregar("2024-03-31", "Lucas", "Vendedor", "Comisión", 25_000, pct_comision=5.0)
        rdb.actualizar(rid, "2024-03-31", "Lucas", "Vendedor", "Comisión", 30_000, pct_comision=6.0)
        item = rdb.listar()[0]
        assert item["monto"] == 30_000.0
        assert item["pct_comision"] == 6.0

    def test_listar_por_nombre_incluye_pct(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-03-31", "Lucas", "Vendedor", "Comisión", 25_000, pct_comision=5.0)
        items = rdb.listar_por_nombre("Lucas")
        assert items[0]["pct_comision"] == 5.0

    def test_total_por_tipo_con_fecha_inicio(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-15", "Ana", "Dev", "Sueldo", 800_000)
        rdb.agregar("2024-02-15", "Ana", "Dev", "Sueldo", 820_000)
        total = rdb.total_por_tipo("Sueldo", fecha_inicio="2024-02-01")
        assert total == 820_000.0

    def test_total_por_tipo_con_fecha_fin(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-15", "Ana", "Dev", "Sueldo", 800_000)
        rdb.agregar("2024-02-15", "Ana", "Dev", "Sueldo", 820_000)
        total = rdb.total_por_tipo("Sueldo", fecha_fin="2024-01-31")
        assert total == 800_000.0

    def test_listar_por_nombre_con_fecha_inicio(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-10", "Carlos", "Dev", "Bono", 50_000)
        rdb.agregar("2024-03-10", "Carlos", "Dev", "Bono", 60_000)
        items = rdb.listar_por_nombre("Carlos", fecha_inicio="2024-03-01")
        assert len(items) == 1
        assert items[0]["monto"] == 60_000.0

    def test_listar_por_nombre_con_fecha_fin(self):
        rdb = RemuneracionesDB()
        rdb.agregar("2024-01-10", "Carlos", "Dev", "Bono", 50_000)
        rdb.agregar("2024-03-10", "Carlos", "Dev", "Bono", 60_000)
        items = rdb.listar_por_nombre("Carlos", fecha_fin="2024-01-31")
        assert len(items) == 1
        assert items[0]["monto"] == 50_000.0


# ===========================================================================
# calcular_comision_ventas
# ===========================================================================

class TestCalcularComisionVentas:

    def test_calculo_basico(self):
        assert calcular_comision_ventas(100_000, 5.0) == 5_000.0

    def test_redondeo(self):
        # 100_000 * 3.49% = 3490.0 exacto; probamos fracción
        assert calcular_comision_ventas(100_001, 10.0) == 10_000.1

    def test_pct_cero_retorna_cero(self):
        assert calcular_comision_ventas(500_000, 0.0) == 0.0

    def test_ventas_cero_retorna_cero(self):
        assert calcular_comision_ventas(0.0, 5.0) == 0.0

    def test_pct_negativo_retorna_cero(self):
        assert calcular_comision_ventas(500_000, -3.0) == 0.0

    def test_ventas_negativas_retorna_cero(self):
        assert calcular_comision_ventas(-100_000, 5.0) == 0.0

    def test_retorna_float(self):
        result = calcular_comision_ventas(200_000, 3.0)
        assert isinstance(result, float)

    def test_pct_100(self):
        assert calcular_comision_ventas(75_000, 100.0) == 75_000.0


# ===========================================================================
# MetaVentasDB
# ===========================================================================

class TestMetaVentasDB:

    def test_upsert_crea_nueva(self):
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 1, 1_000_000, 50)
        meta = mvdb.obtener(2024, 1)
        assert meta is not None
        assert meta["meta_ingresos"] == 1_000_000.0
        assert meta["meta_pedidos"]  == 50

    def test_upsert_actualiza_existente(self):
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 1, 1_000_000, 50)
        mvdb.upsert(2024, 1, 2_000_000, 80)
        meta = mvdb.obtener(2024, 1)
        assert meta["meta_ingresos"] == 2_000_000.0
        assert meta["meta_pedidos"]  == 80
        assert len(mvdb.listar()) == 1

    def test_obtener_no_existente_retorna_none(self):
        mvdb = MetaVentasDB()
        assert mvdb.obtener(2099, 12) is None

    def test_listar_orden_descendente(self):
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 1, 1_000_000, 50)
        mvdb.upsert(2024, 2, 1_200_000, 60)
        mvdb.upsert(2024, 3, 1_100_000, 55)
        metas = mvdb.listar()
        assert metas[0]["mes"] == 3
        assert metas[-1]["mes"] == 1

    def test_eliminar(self):
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 1, 1_000_000, 50)
        mvdb.eliminar(2024, 1)
        assert mvdb.obtener(2024, 1) is None
        assert mvdb.listar() == []

    def test_eliminar_no_existente_no_lanza(self):
        mvdb = MetaVentasDB()
        mvdb.eliminar(9999, 12)  # no debe lanzar excepción

    def test_listar_vacio(self):
        mvdb = MetaVentasDB()
        assert mvdb.listar() == []


# ===========================================================================
# PresupuestoDB
# ===========================================================================

class TestPresupuestoDB:

    def test_categorias_constantes(self):
        pdb = PresupuestoDB()
        assert "Remuneraciones" in PresupuestoDB.CATEGORIAS
        assert "Insumos" in PresupuestoDB.CATEGORIAS

    def test_upsert_crea_nueva(self):
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 800_000)
        items = pdb.listar(2024, 1)
        assert len(items) == 1
        assert items[0]["categoria"] == "Remuneraciones"
        assert items[0]["monto_presupuestado"] == 800_000.0

    def test_upsert_actualiza_existente(self):
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 800_000)
        pdb.upsert(2024, 1, "Remuneraciones", 900_000)
        items = pdb.listar(2024, 1)
        assert len(items) == 1
        assert items[0]["monto_presupuestado"] == 900_000.0

    def test_listar_filtro_anio(self):
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 800_000)
        pdb.upsert(2025, 1, "Remuneraciones", 900_000)
        items = pdb.listar(anio=2024)
        assert all(i["anio"] == 2024 for i in items)

    def test_listar_sin_filtro_retorna_todos(self):
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 800_000)
        pdb.upsert(2024, 1, "Insumos",        200_000)
        pdb.upsert(2024, 2, "Marketing",      150_000)
        assert len(pdb.listar()) == 3

    def test_eliminar(self):
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 800_000)
        pdb.eliminar(2024, 1, "Remuneraciones")
        assert pdb.listar(2024, 1) == []

    def test_total_presupuestado(self):
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 800_000)
        pdb.upsert(2024, 1, "Insumos",        200_000)
        pdb.upsert(2024, 1, "Marketing",      100_000)
        assert pdb.total_presupuestado(2024, 1) == 1_100_000.0

    def test_total_presupuestado_mes_vacio(self):
        pdb = PresupuestoDB()
        assert pdb.total_presupuestado(2024, 1) == 0.0


# ===========================================================================
# calcular_estado_resultados
# ===========================================================================

class TestCalcularEstadoResultados:

    def test_resultado_positivo(self):
        pnl = calcular_estado_resultados(
            ingresos_ventas  = 2_000_000,
            ingresos_otros   =   200_000,
            gastos_fijos     =   500_000,
            gastos_variables =   300_000,
            remuneraciones   =   600_000,
            recurrentes      =   100_000,
        )
        assert pnl["total_ingresos"] == 2_200_000
        assert pnl["total_egresos"]  == 1_500_000
        assert pnl["resultado_bruto"] == 700_000
        assert abs(pnl["margen_pct"] - 700_000 / 2_200_000 * 100) < 0.01

    def test_resultado_negativo(self):
        pnl = calcular_estado_resultados(
            ingresos_ventas  =   500_000,
            ingresos_otros   =         0,
            gastos_fijos     =   800_000,
            gastos_variables =   200_000,
            remuneraciones   =   300_000,
            recurrentes      =    50_000,
        )
        assert pnl["resultado_bruto"] < 0
        assert pnl["margen_pct"] < 0

    def test_margen_con_cero_ingresos(self):
        pnl = calcular_estado_resultados(
            ingresos_ventas  = 0,
            ingresos_otros   = 0,
            gastos_fijos     = 500_000,
            gastos_variables = 0,
            remuneraciones   = 0,
            recurrentes      = 0,
        )
        assert pnl["margen_pct"] == 0.0

    def test_todos_cero(self):
        pnl = calcular_estado_resultados(0, 0, 0, 0, 0, 0)
        assert pnl["total_ingresos"] == 0.0
        assert pnl["total_egresos"]  == 0.0
        assert pnl["resultado_bruto"] == 0.0
        assert pnl["margen_pct"] == 0.0

    def test_llaves_presentes(self):
        pnl = calcular_estado_resultados(1_000_000, 0, 200_000, 100_000, 300_000, 50_000)
        claves_esperadas = {
            "ingresos_ventas", "ingresos_otros", "total_ingresos",
            "gastos_fijos", "gastos_variables", "remuneraciones", "recurrentes",
            "total_egresos", "resultado_bruto", "margen_pct",
        }
        assert claves_esperadas.issubset(pnl.keys())


# ===========================================================================
# calcular_punto_equilibrio
# ===========================================================================

class TestCalcularPuntoEquilibrio:

    def test_caso_basico(self):
        # MC% = (1_000_000 - 200_000) / 1_000_000 = 80%
        # PE ventas = 400_000 / 0.80 = 500_000
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 400_000,
            ingresos_variables_mes = 1_000_000,
            costos_variables_mes   = 200_000,
            ticket_promedio        = 10_000,
        )
        assert abs(pe["ventas_necesarias"] - 500_000) < 1
        assert pe["pedidos_necesarios"] == 51  # int(500_000 / 10_000) + 1
        assert abs(pe["margen_contribucion_pct"] - 80.0) < 0.01

    def test_margen_cero_retorna_inf(self):
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 400_000,
            ingresos_variables_mes = 0,
            costos_variables_mes   = 0,
        )
        assert pe["ventas_necesarias"] == float("inf")
        assert pe["pedidos_necesarios"] == 0

    def test_costos_var_mayores_que_ingresos_retorna_inf(self):
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 100_000,
            ingresos_variables_mes = 500_000,
            costos_variables_mes   = 600_000,
        )
        assert pe["ventas_necesarias"] == float("inf")

    def test_sin_ticket_pedidos_es_cero(self):
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 400_000,
            ingresos_variables_mes = 1_000_000,
            costos_variables_mes   = 200_000,
            ticket_promedio        = 0,
        )
        assert pe["pedidos_necesarios"] == 0

    def test_llaves_presentes(self):
        pe = calcular_punto_equilibrio(100_000, 500_000, 100_000)
        assert "ventas_necesarias" in pe
        assert "pedidos_necesarios" in pe
        assert "costos_fijos_mes" in pe
        assert "margen_contribucion_pct" in pe


# ===========================================================================
# calcular_flujo_caja
# ===========================================================================

class TestCalcularFlujoCaja:

    def test_flujo_basico(self):
        resultado = calcular_flujo_caja(
            periodos             = ["2024-01", "2024-02"],
            ingresos_por_periodo = [1_000_000, 1_200_000],
            egresos_por_periodo  = [800_000,   900_000],
            saldo_inicial        = 100_000,
        )
        assert len(resultado) == 2
        assert resultado[0]["periodo"]         == "2024-01"
        assert resultado[0]["flujo_neto"]      == 200_000
        assert resultado[0]["saldo_acumulado"] == 300_000
        assert resultado[1]["flujo_neto"]      == 300_000
        assert resultado[1]["saldo_acumulado"] == 600_000

    def test_flujo_negativo_acumulado(self):
        resultado = calcular_flujo_caja(
            periodos             = ["2024-01"],
            ingresos_por_periodo = [500_000],
            egresos_por_periodo  = [700_000],
            saldo_inicial        = 0,
        )
        assert resultado[0]["flujo_neto"]      == -200_000
        assert resultado[0]["saldo_acumulado"] == -200_000

    def test_lista_vacia(self):
        resultado = calcular_flujo_caja([], [], [])
        assert resultado == []

    def test_saldo_inicial_cero_por_defecto(self):
        resultado = calcular_flujo_caja(
            periodos             = ["2024-01"],
            ingresos_por_periodo = [1_000_000],
            egresos_por_periodo  = [800_000],
        )
        assert resultado[0]["saldo_acumulado"] == 200_000

    def test_largo_diferente_lanza_error(self):
        with pytest.raises(ValueError):
            calcular_flujo_caja(
                periodos             = ["2024-01", "2024-02"],
                ingresos_por_periodo = [1_000_000],
                egresos_por_periodo  = [800_000, 900_000],
            )

    def test_llaves_presentes(self):
        resultado = calcular_flujo_caja(["2024-01"], [1_000_000], [800_000])
        assert "periodo" in resultado[0]
        assert "ingresos" in resultado[0]
        assert "egresos" in resultado[0]
        assert "flujo_neto" in resultado[0]
        assert "saldo_acumulado" in resultado[0]


# ===========================================================================
# comparar_presupuesto_vs_real
# ===========================================================================

class TestCompararPresupuestoVsReal:

    def test_caso_basico(self):
        presupuestos = [
            {"categoria": "Remuneraciones",      "monto_presupuestado": 800_000},
            {"categoria": "Gastos operacionales", "monto_presupuestado": 300_000},
        ]
        resultado = comparar_presupuesto_vs_real(
            presupuestos          = presupuestos,
            gastos_reales         = 350_000,
            remuneraciones_reales = 750_000,
        )
        assert len(resultado) == 2
        rem = next(r for r in resultado if r["categoria"] == "Remuneraciones")
        assert rem["real"]       == 750_000
        assert rem["diferencia"] == -50_000
        assert abs(rem["desviacion_pct"] - (-50_000 / 800_000 * 100)) < 0.01

    def test_sin_presupuesto_lista_vacia(self):
        resultado = comparar_presupuesto_vs_real([], 100_000, 200_000)
        assert resultado == []

    def test_desviacion_pct_presupuesto_cero(self):
        presupuestos = [{"categoria": "Remuneraciones", "monto_presupuestado": 0}]
        resultado = comparar_presupuesto_vs_real(
            presupuestos          = presupuestos,
            gastos_reales         = 0,
            remuneraciones_reales = 500_000,
        )
        assert resultado[0]["desviacion_pct"] == 0.0

    def test_otros_reales_incluidos(self):
        presupuestos = [{"categoria": "Marketing", "monto_presupuestado": 200_000}]
        resultado = comparar_presupuesto_vs_real(
            presupuestos          = presupuestos,
            gastos_reales         = 0,
            remuneraciones_reales = 0,
            otros_reales          = {"Marketing": 180_000},
        )
        assert resultado[0]["real"] == 180_000
        assert resultado[0]["diferencia"] == -20_000


# ===========================================================================
# calcular_punto_equilibrio — sueldo_dueno
# ===========================================================================

class TestPuntoEquilibrioSueldoDueno:
    """Verifica el param sueldo_dueno agregado en Sprint 2."""

    def test_sin_sueldo_igual_a_anterior(self):
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 500_000,
            ingresos_variables_mes = 2_000_000,
            costos_variables_mes   = 800_000,
            ticket_promedio        = 20_000,
        )
        # costos_fijos_mes no debe crecer si sueldo_dueno = 0
        assert pe["costos_fijos_mes"] == 500_000
        assert pe["sueldo_dueno"] == 0.0

    def test_sueldo_se_suma_a_costos(self):
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 500_000,
            ingresos_variables_mes = 2_000_000,
            costos_variables_mes   = 800_000,
            ticket_promedio        = 20_000,
            sueldo_dueno           = 300_000,
        )
        assert pe["costos_fijos_mes"] == 800_000
        assert pe["sueldo_dueno"] == 300_000

    def test_ventas_necesarias_mayores_con_sueldo(self):
        base = calcular_punto_equilibrio(
            costos_fijos_mes=500_000, ingresos_variables_mes=2_000_000,
            costos_variables_mes=800_000,
        )
        con_sueldo = calcular_punto_equilibrio(
            costos_fijos_mes=500_000, ingresos_variables_mes=2_000_000,
            costos_variables_mes=800_000, sueldo_dueno=300_000,
        )
        assert con_sueldo["ventas_necesarias"] > base["ventas_necesarias"]

    def test_clave_sueldo_dueno_en_resultado(self):
        pe = calcular_punto_equilibrio(
            costos_fijos_mes=100_000, ingresos_variables_mes=500_000,
            costos_variables_mes=200_000, sueldo_dueno=50_000,
        )
        assert "sueldo_dueno" in pe


# ===========================================================================
# calcular_amortizacion
# ===========================================================================

class TestCalcularAmortizacion:

    def test_sin_tasa_cuotas_iguales(self):
        tabla = calcular_amortizacion(1_200_000, 0.0, 12)
        assert len(tabla) == 12
        for c in tabla:
            # sin interés → cuota = capital
            assert c["interes"] == 0.0
            assert abs(c["cuota"] - c["capital"]) < 0.01

    def test_sin_tasa_suma_capital_igual_saldo(self):
        tabla = calcular_amortizacion(1_200_000, 0.0, 12)
        suma_capital = sum(c["capital"] for c in tabla)
        assert abs(suma_capital - 1_200_000) < 0.01

    def test_con_tasa_suma_capital_igual_saldo(self):
        tabla = calcular_amortizacion(1_000_000, 1.5, 12)
        suma_capital = sum(c["capital"] for c in tabla)
        assert abs(suma_capital - 1_000_000) < 1.0  # tolerancia $1 por redondeo

    def test_con_tasa_intereses_positivos(self):
        tabla = calcular_amortizacion(1_000_000, 1.5, 12)
        for c in tabla:
            assert c["interes"] >= 0

    def test_con_tasa_cuota_aproximadamente_constante(self):
        # El método francés produce cuota fija (tolerancia por redondeo)
        tabla = calcular_amortizacion(1_000_000, 1.5, 12)
        cuotas = [c["cuota"] for c in tabla[:-1]]  # última puede ajustarse
        rango = max(cuotas) - min(cuotas)
        assert rango < 2.0  # máx $2 de diferencia por redondeo

    def test_saldo_final_es_cero(self):
        tabla = calcular_amortizacion(500_000, 2.0, 6)
        assert tabla[-1]["saldo"] == 0.0

    def test_saldo_decrece_monotonicamente(self):
        tabla = calcular_amortizacion(500_000, 1.0, 6)
        saldos = [c["saldo"] for c in tabla]
        for i in range(1, len(saldos)):
            assert saldos[i] <= saldos[i - 1]

    def test_capital_crece_monotonicamente(self):
        # En amortización francesa el capital crece cada período
        tabla = calcular_amortizacion(1_000_000, 1.5, 12)
        caps = [c["capital"] for c in tabla]
        for i in range(1, len(caps)):
            assert caps[i] >= caps[i - 1]

    def test_interes_decrece_monotonicamente(self):
        tabla = calcular_amortizacion(1_000_000, 1.5, 12)
        ints = [c["interes"] for c in tabla]
        for i in range(1, len(ints)):
            assert ints[i] <= ints[i - 1]

    def test_longitud_igual_plazo(self):
        for n in [1, 6, 12, 24, 36]:
            tabla = calcular_amortizacion(1_000_000, 1.0, n)
            assert len(tabla) == n

    def test_saldo_inicial_invalido_lanza_error(self):
        with pytest.raises(ValueError):
            calcular_amortizacion(0, 1.0, 12)
        with pytest.raises(ValueError):
            calcular_amortizacion(-100, 1.0, 12)

    def test_plazo_invalido_lanza_error(self):
        with pytest.raises(ValueError):
            calcular_amortizacion(1_000_000, 1.0, 0)

    def test_columnas_retornadas(self):
        tabla = calcular_amortizacion(300_000, 1.0, 3)
        for c in tabla:
            for key in ["numero", "cuota", "capital", "interes", "saldo"]:
                assert key in c

    def test_numero_cuota_incremental(self):
        tabla = calcular_amortizacion(300_000, 1.0, 3)
        nums = [c["numero"] for c in tabla]
        assert nums == [1, 2, 3]


# ===========================================================================
# prorratear_por_periodo
# ===========================================================================

class TestProrratearPorPeriodo:

    def test_anual_a_mensual(self):
        # $1.200.000 anuales → $100.000/mes
        assert prorratear_por_periodo(1_200_000, "anual") == 100_000.0

    def test_trimestral_a_mensual(self):
        # $300.000 cada 3 meses → $100.000/mes
        assert prorratear_por_periodo(300_000, "trimestral") == 100_000.0

    def test_semestral_a_mensual(self):
        # $600.000 cada 6 meses → $100.000/mes
        assert prorratear_por_periodo(600_000, "semestral") == 100_000.0

    def test_mensual_a_mensual_identidad(self):
        assert prorratear_por_periodo(100_000, "mensual") == 100_000.0

    def test_mensual_a_anual(self):
        # $100.000/mes → $1.200.000/año
        assert prorratear_por_periodo(100_000, "mensual", "anual") == 1_200_000.0

    def test_anual_a_semestral(self):
        # $1.200.000/año → $600.000 c/6 meses
        assert prorratear_por_periodo(1_200_000, "anual", "semestral") == 600_000.0

    def test_bimestral_a_mensual(self):
        # $200.000 c/2 meses → $100.000/mes
        assert prorratear_por_periodo(200_000, "bimestral") == 100_000.0
