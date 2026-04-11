"""
test_integracion_finanzas.py
============================
Tests de integración para la sección Finanzas.

Cubre flujos completos end-to-end que conectan varias capas:
  - kpis_ventas          : verifica claves de retorno exactas (previene bugs de nombres)
  - DB → finanzas.py     : datos reales de BD → P&L correcto
  - DB → meta vs real    : MetaVentasDB + kpis_ventas → comparación
  - DB → flujo de caja   : datos multi-período → saldo acumulado
  - RemuneracionesDB     : restricciones de integridad (monto > 0, etc.)
  - Presupuesto vs real  : pipeline completo

Todos los tests que tocan la BD usan `db_temporal` (BD aislada vía monkeypatch).
Los tests que usan ventas sintéticas reusan el fixture `df_ventas` de conftest.py.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

import modules.database as db_module
from modules.database import (
    GastosDB,
    IngresosDB,
    IngresosRecurrentesDB,
    RecurrentesDB,
    RemuneracionesDB,
    MetaVentasDB,
    PresupuestoDB,
)
from modules import kpis_ventas as kv
from modules.finanzas import (
    calcular_estado_resultados,
    calcular_punto_equilibrio,
    calcular_flujo_caja,
    comparar_presupuesto_vs_real,
)


# ---------------------------------------------------------------------------
# Fixture: base de datos temporal aislada
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    tmp_db = tmp_path / "test_integracion.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()
    yield tmp_db


# ===========================================================================
# Integración DB → calcular_estado_resultados (P&L completo)
# ===========================================================================

class TestIntegracionPnL:

    def test_pnl_con_todos_los_componentes(self, df_ventas):
        """
        Flujo completo: datos en BD + ventas del fixture → P&L correcto.
        """
        # Poblar BD con datos representativos
        gdb  = GastosDB()
        rdb  = RemuneracionesDB()
        ingdb = IngresosDB()

        gdb.agregar("2024-01-10", "Arriendo",    400_000, "Fijo")
        gdb.agregar("2024-01-15", "Publicidad",  150_000, "Variable")
        rdb.agregar("2024-01-31", "Ana López",   "Vendedor", "Sueldo", 500_000)
        rdb.agregar("2024-01-31", "Carlos Ruiz", "Dev",      "Sueldo", 600_000)
        ingdb.agregar("2024-01-25", "Bono proveedor", 80_000, "Variable")

        # Obtener valores del período enero 2024
        fi, ff = "2024-01-01", "2024-01-31"
        gastos_fijos    = gdb.total_por_tipo("Fijo",     fi, ff)
        gastos_var      = gdb.total_por_tipo("Variable", fi, ff)
        remuneraciones  = rdb.total(fi, ff)
        ing_otros       = ingdb.total(fi, ff)

        # Ingresos desde ventas (solo enero)
        df_v_ene = kv.filtrar_por_fechas(
            df_ventas,
            pd.Timestamp("2024-01-01"),
            pd.Timestamp("2024-01-31"),
        )
        kpis_v = kv.calcular_kpis_globales(df_v_ene)
        ing_ventas = kpis_v["total_ingresos"]

        pnl = calcular_estado_resultados(
            ingresos_ventas  = ing_ventas,
            ingresos_otros   = ing_otros,
            gastos_fijos     = gastos_fijos,
            gastos_variables = gastos_var,
            remuneraciones   = remuneraciones,
            recurrentes      = 0.0,
        )

        assert pnl["gastos_fijos"]     == pytest.approx(400_000)
        assert pnl["gastos_variables"] == pytest.approx(150_000)
        assert pnl["remuneraciones"]   == pytest.approx(1_100_000)
        assert pnl["ingresos_otros"]   == pytest.approx(80_000)
        assert pnl["total_egresos"]    == pytest.approx(1_650_000)
        # total_ingresos de enero = líneas (20000+5000+10000) + envío (1990) + otros (80000)
        assert pnl["total_ingresos"]   == pytest.approx(36990 + 80_000)

    def test_pnl_sin_ventas_solo_db(self):
        """Sin datos de ventas, el P&L refleja solo los datos de BD."""
        gdb = GastosDB()
        rdb = RemuneracionesDB()
        gdb.agregar("2024-01-01", "Hosting", 30_000, "Fijo")
        rdb.agregar("2024-01-31", "Dev", "Dev", "Honorario", 200_000)

        pnl = calcular_estado_resultados(
            ingresos_ventas  = 0,
            ingresos_otros   = 0,
            gastos_fijos     = gdb.total_por_tipo("Fijo"),
            gastos_variables = 0,
            remuneraciones   = rdb.total(),
            recurrentes      = 0,
        )
        assert pnl["total_ingresos"] == 0.0
        assert pnl["total_egresos"]  == pytest.approx(230_000)
        assert pnl["resultado_bruto"] == pytest.approx(-230_000)

    def test_pnl_resultado_bruto_correcto(self, df_ventas):
        """resultado_bruto = total_ingresos - total_egresos"""
        kpis = kv.calcular_kpis_globales(df_ventas)
        pnl = calcular_estado_resultados(
            ingresos_ventas  = kpis["total_ingresos"],
            ingresos_otros   = 0,
            gastos_fijos     = 10_000,
            gastos_variables = 5_000,
            remuneraciones   = 20_000,
            recurrentes      = 5_000,
        )
        expected = kpis["total_ingresos"] - 40_000
        assert pnl["resultado_bruto"] == pytest.approx(expected)

    def test_pnl_margen_pct_correcto(self, df_ventas):
        kpis = kv.calcular_kpis_globales(df_ventas)
        ing_total = kpis["total_ingresos"]
        egresos = 20_000
        pnl = calcular_estado_resultados(
            ingresos_ventas  = ing_total,
            ingresos_otros   = 0,
            gastos_fijos     = egresos,
            gastos_variables = 0,
            remuneraciones   = 0,
            recurrentes      = 0,
        )
        expected_pct = (ing_total - egresos) / ing_total * 100
        assert pnl["margen_pct"] == pytest.approx(expected_pct)


# ===========================================================================
# Integración MetaVentasDB + kpis_ventas (sub_metas)
# ===========================================================================

class TestIntegracionMetas:

    def test_meta_vs_real_enero(self, df_ventas):
        """
        Simula la lógica del sub_metas: obtener meta de BD y comparar con
        ingresos reales filtrados del df_ventas.
        """
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 1, meta_ingresos=50_000, meta_pedidos=3)

        meta = mvdb.obtener(2024, 1)
        assert meta is not None

        fi = pd.Timestamp(year=2024, month=1, day=1)
        ff = fi + pd.offsets.MonthEnd(0)
        df_m = kv.filtrar_por_fechas(df_ventas, fi, ff)
        kpis_m = kv.calcular_kpis_globales(df_m)

        real_ing = kpis_m["total_ingresos"]   # usa clave correcta
        real_ped = kpis_m["total_pedidos"]

        pct_ing = real_ing / meta["meta_ingresos"] * 100
        pct_ped = real_ped / meta["meta_pedidos"]  * 100

        # pedidos 1 y 2 están en enero → real_ped = 2
        assert real_ped == 2
        # pct ingreso debe ser calculable sin errores
        assert pct_ing == pytest.approx(real_ing / 50_000 * 100)
        assert pct_ped == pytest.approx(2 / 3 * 100)

    def test_meta_vs_real_mes_sin_ventas(self):
        """Mes con meta pero sin ventas → real = 0, pct = 0."""
        mvdb = MetaVentasDB()
        mvdb.upsert(2030, 6, meta_ingresos=1_000_000, meta_pedidos=50)

        meta = mvdb.obtener(2030, 6)
        # Sin ventas en df
        real_ing = 0.0
        real_ped = 0
        pct_ing = real_ing / meta["meta_ingresos"] * 100 if meta["meta_ingresos"] > 0 else 0.0
        pct_ped = real_ped / meta["meta_pedidos"]  * 100 if meta["meta_pedidos"]  > 0 else 0.0

        assert pct_ing == 0.0
        assert pct_ped == 0.0

    def test_upsert_no_duplica_filas(self):
        """Dos upserts para el mismo mes solo producen una fila."""
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 3, 800_000, 40)
        mvdb.upsert(2024, 3, 900_000, 45)
        assert len(mvdb.listar()) == 1
        meta = mvdb.obtener(2024, 3)
        assert meta["meta_ingresos"] == 900_000

    def test_meta_pedidos_cero_no_divide_por_cero(self):
        """Si meta_pedidos = 0, el cálculo de pct no debe lanzar ZeroDivisionError."""
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 4, 500_000, 0)
        meta = mvdb.obtener(2024, 4)
        # La lógica de la app usa: round(...) if meta_pedidos > 0 else 0.0
        pct = round(5 / meta["meta_pedidos"] * 100, 1) if meta["meta_pedidos"] > 0 else 0.0
        assert pct == 0.0


# ===========================================================================
# Integración RemuneracionesDB → punto de equilibrio
# ===========================================================================

class TestIntegracionPuntoEquilibrio:

    def test_pe_con_remuneraciones_de_db(self, df_ventas):
        """
        Costos fijos calculados desde BD + ingresos de ventas → PE consistente.
        """
        gdb = GastosDB()
        rdb = RemuneracionesDB()

        gdb.agregar("2024-01-05", "Arriendo",  400_000, "Fijo")
        gdb.agregar("2024-01-15", "Empaque",    5_000, "Variable")
        rdb.agregar("2024-01-31", "Ana", "V", "Sueldo", 500_000)

        fi, ff = "2024-01-01", "2024-01-31"
        costos_fijos    = gdb.total_por_tipo("Fijo",     fi, ff) + rdb.total(fi, ff)
        costos_variables = gdb.total_por_tipo("Variable", fi, ff)

        df_v_ene = kv.filtrar_por_fechas(
            df_ventas, pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-31")
        )
        kpis_ene = kv.calcular_kpis_globales(df_v_ene)
        ing_ene = kpis_ene["total_ingresos"]
        ticket  = kpis_ene["ticket_promedio"]

        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = costos_fijos,
            ingresos_variables_mes = ing_ene,
            costos_variables_mes   = costos_variables,
            ticket_promedio        = ticket,
        )

        assert costos_fijos == pytest.approx(900_000)   # 400k + 500k
        assert costos_variables == pytest.approx(5_000)
        # ing_ene > costos_variables → MC% es positivo
        mc_expected = max((ing_ene - 5_000) / ing_ene * 100, 0.0)
        assert pe["margen_contribucion_pct"] == pytest.approx(mc_expected, rel=1e-3)
        assert pe["costos_fijos_mes"] == pytest.approx(900_000)

    def test_pe_inviable_sin_ingresos(self):
        """Si no hay ingresos, el PE es infinito."""
        pe = calcular_punto_equilibrio(
            costos_fijos_mes       = 500_000,
            ingresos_variables_mes = 0,
            costos_variables_mes   = 0,
        )
        assert pe["ventas_necesarias"] == float("inf")
        assert pe["margen_contribucion_pct"] == 0.0


# ===========================================================================
# Integración flujo de caja multi-período con datos de BD
# ===========================================================================

class TestIntegracionFlujoCaja:

    def _totales_por_periodo(self, periodos: list[str]) -> tuple[list[float], list[float]]:
        """Helper: obtiene ingresos y egresos de BD para cada periodo YYYY-MM."""
        gdb  = GastosDB()
        ingdb = IngresosDB()
        ingresos, egresos = [], []
        for p in periodos:
            anio, mes = p.split("-")
            fi = f"{anio}-{mes}-01"
            # Último día del mes
            from calendar import monthrange
            ultimo = monthrange(int(anio), int(mes))[1]
            ff = f"{anio}-{mes}-{ultimo:02d}"
            ingresos.append(ingdb.total(fi, ff))
            egresos.append(gdb.total(fi, ff))
        return ingresos, egresos

    def test_flujo_tres_meses(self):
        """Datos en BD para 3 meses → flujo de caja acumulado correcto."""
        gdb   = GastosDB()
        ingdb = IngresosDB()

        # Enero
        gdb.agregar("2024-01-15", "Arriendo", 300_000, "Fijo")
        ingdb.agregar("2024-01-20", "Venta efectivo", 500_000, "Variable")
        # Febrero
        gdb.agregar("2024-02-10", "Insumos", 50_000, "Variable")
        ingdb.agregar("2024-02-15", "Venta efectivo", 400_000, "Variable")
        # Marzo
        gdb.agregar("2024-03-05", "Marketing", 80_000, "Variable")
        ingdb.agregar("2024-03-20", "Venta efectivo", 600_000, "Variable")

        periodos = ["2024-01", "2024-02", "2024-03"]
        ingresos, egresos = self._totales_por_periodo(periodos)

        fc = calcular_flujo_caja(periodos, ingresos, egresos, saldo_inicial=100_000)

        assert fc[0]["flujo_neto"]       == pytest.approx(200_000)  # 500k - 300k
        assert fc[0]["saldo_acumulado"]  == pytest.approx(300_000)  # 100k + 200k
        assert fc[1]["flujo_neto"]       == pytest.approx(350_000)  # 400k - 50k
        assert fc[1]["saldo_acumulado"]  == pytest.approx(650_000)
        assert fc[2]["flujo_neto"]       == pytest.approx(520_000)  # 600k - 80k
        assert fc[2]["saldo_acumulado"]  == pytest.approx(1_170_000)

    def test_flujo_sin_movimientos_periodo_vacio(self):
        """Un mes sin movimientos en DB produce flujo_neto = 0."""
        periodos = ["2024-05"]
        ingresos, egresos = self._totales_por_periodo(periodos)
        fc = calcular_flujo_caja(periodos, ingresos, egresos, saldo_inicial=50_000)
        assert fc[0]["flujo_neto"] == 0.0
        assert fc[0]["saldo_acumulado"] == pytest.approx(50_000)


# ===========================================================================
# Integración presupuesto vs real
# ===========================================================================

class TestIntegracionPresupuestoVsReal:

    def test_pipeline_completo(self):
        """BD de presupuestos → comparar con gastos reales de GastosDB."""
        pdb = PresupuestoDB()
        gdb = GastosDB()
        rdb = RemuneracionesDB()

        pdb.upsert(2024, 1, "Remuneraciones", 1_000_000)
        pdb.upsert(2024, 1, "Gastos operacionales", 500_000)

        gdb.agregar("2024-01-15", "Arriendo", 300_000, "Fijo")
        gdb.agregar("2024-01-20", "Insumos",  150_000, "Variable")
        rdb.agregar("2024-01-31", "Ana", "V", "Sueldo", 800_000)

        fi, ff = "2024-01-01", "2024-01-31"
        presupuestos   = pdb.listar(2024, 1)
        gastos_reales  = gdb.total(fi, ff)
        rem_reales     = rdb.total(fi, ff)

        resultado = comparar_presupuesto_vs_real(
            presupuestos          = presupuestos,
            gastos_reales         = gastos_reales,
            remuneraciones_reales = rem_reales,
        )

        assert len(resultado) == 2
        rem = next(r for r in resultado if r["categoria"] == "Remuneraciones")
        ops = next(r for r in resultado if r["categoria"] == "Gastos operacionales")

        assert rem["real"]        == pytest.approx(800_000)
        assert rem["presupuestado"] == pytest.approx(1_000_000)
        assert rem["diferencia"]  == pytest.approx(-200_000)  # gastó menos

        assert ops["real"]        == pytest.approx(450_000)   # 300k + 150k
        assert ops["presupuestado"] == pytest.approx(500_000)
        assert ops["diferencia"]  == pytest.approx(-50_000)

    def test_sobrepasar_presupuesto(self):
        """Si el real supera al presupuesto, la diferencia es positiva."""
        presupuestos = [{"categoria": "Marketing", "monto_presupuestado": 100_000}]
        resultado = comparar_presupuesto_vs_real(
            presupuestos          = presupuestos,
            gastos_reales         = 0,
            remuneraciones_reales = 0,
            otros_reales          = {"Marketing": 150_000},
        )
        assert resultado[0]["diferencia"]    == pytest.approx(50_000)
        assert resultado[0]["desviacion_pct"] == pytest.approx(50.0)


# ===========================================================================
# Restricciones de integridad de las tablas
# ===========================================================================

class TestIntegridadDB:

    def test_remuneraciones_monto_positivo(self):
        """SQLite debe rechazar monto <= 0 por el CHECK constraint."""
        rdb = RemuneracionesDB()
        import sqlite3
        with pytest.raises((sqlite3.IntegrityError, Exception)):
            rdb.agregar("2024-01-31", "Ana", "V", "Sueldo", -1)

    def test_remuneraciones_monto_cero_rechazado(self):
        """SQLite debe rechazar monto = 0 por el CHECK constraint."""
        rdb = RemuneracionesDB()
        import sqlite3
        with pytest.raises((sqlite3.IntegrityError, Exception)):
            rdb.agregar("2024-01-31", "Ana", "V", "Sueldo", 0)

    def test_meta_ventas_unique_anio_mes(self):
        """No se puede insertar dos metas para el mismo (anio, mes) — upsert sobrescribe."""
        mvdb = MetaVentasDB()
        mvdb.upsert(2024, 1, 1_000_000, 50)
        mvdb.upsert(2024, 1, 2_000_000, 80)  # upsert, no lanza
        assert len(mvdb.listar()) == 1

    def test_presupuesto_unique_anio_mes_categoria(self):
        """Upsert en presupuesto sobrescribe en conflicto, no duplica."""
        pdb = PresupuestoDB()
        pdb.upsert(2024, 1, "Remuneraciones", 500_000)
        pdb.upsert(2024, 1, "Remuneraciones", 600_000)
        items = pdb.listar(2024, 1)
        assert len(items) == 1
        assert items[0]["monto_presupuestado"] == pytest.approx(600_000)

    def test_eliminar_remuneracion_inexistente_no_lanza(self):
        """Eliminar un id que no existe no debe lanzar excepción."""
        rdb = RemuneracionesDB()
        rdb.eliminar(99999)  # no debe lanzar


# ===========================================================================
# Tests de regresión específicos para los bugs encontrados en la sesión
# ===========================================================================

class TestRegresion:

    def test_calcular_kpis_globales_nombre_correcto(self, df_ventas):
        """
        Regresión: el código de app.py usa kv.calcular_kpis_globales.
        Si alguien renombra la función, este test falla inmediatamente.
        """
        assert not hasattr(kv, "calcular_kpis"), (
            "kv.calcular_kpis existe — usar calcular_kpis_globales"
        )
        resultado = kv.calcular_kpis_globales(df_ventas)
        assert isinstance(resultado, dict)
        # La clave debe ser 'total_ingresos', no 'ingreso_total' (bug histórico)
        assert "total_ingresos" in resultado
        assert "ingreso_total" not in resultado, (
            "'ingreso_total' no debe existir — bug regresivo"
        )

    def test_clave_total_ingresos_para_panel(self, df_ventas):
        """
        Regresión: el panel financiero (sub_panel) usa
        _kpis_pf.get("total_ingresos", 0).
        Si la clave cambia, el panel mostraría $0 en ingresos ventas.
        """
        kpis = kv.calcular_kpis_globales(df_ventas)
        # Debe ser mayor que 0 con datos reales
        assert kpis.get("total_ingresos", 0) > 0

    def test_clave_ticket_promedio_para_punto_equilibrio(self, df_ventas):
        """
        Regresión: el panel usa _kpis_pf.get("ticket_promedio", 0) para
        calcular pedidos_necesarios en el punto de equilibrio.
        """
        kpis = kv.calcular_kpis_globales(df_ventas)
        assert kpis.get("ticket_promedio", 0) > 0

    def test_clave_total_pedidos_para_metas(self, df_ventas):
        """
        Regresión: sub_metas usa _kpis_m.get("total_pedidos", 0).
        Si esta clave cambia, las metas mostrarían 0 pedidos reales.
        """
        kpis = kv.calcular_kpis_globales(df_ventas)
        assert kpis.get("total_pedidos", 0) > 0

    def test_pnl_usa_ingresos_ventas_no_cero(self, df_ventas):
        """
        Regresión del bug original: si se usa 'ingreso_total' en vez de
        'total_ingresos', el pnl['ingresos_ventas'] sería 0.
        Con el fix, debe ser > 0 al pasar datos reales.
        """
        kpis = kv.calcular_kpis_globales(df_ventas)
        # Simular el código del sub_panel exactamente como está en app.py
        _pf_ventas_ingresos = float(kpis.get("total_ingresos", 0))
        pnl = calcular_estado_resultados(
            ingresos_ventas  = _pf_ventas_ingresos,
            ingresos_otros   = 0,
            gastos_fijos     = 0,
            gastos_variables = 0,
            remuneraciones   = 0,
            recurrentes      = 0,
        )
        assert pnl["ingresos_ventas"] > 0, (
            "ingresos_ventas es 0 — posible bug en la clave de kpis_ventas"
        )
