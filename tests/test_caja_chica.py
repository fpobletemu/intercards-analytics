"""
test_caja_chica.py
==================
Pruebas unitarias para CajaChicaDB (modules/database.py) y
la validación de fecha futura en GastosDB / IngresosDB.

Cubre:
  TestCajaChicaDB
    - abrir_caja retorna int > 0
    - sesion_activa retorna la sesión abierta
    - sesion_activa retorna None cuando no hay sesión
    - registrar_movimiento ingreso/egreso
    - tipo de movimiento inválido lanza ValueError
    - saldo_teorico: fondo + ingresos − egresos
    - saldo_teorico sesion inexistente lanza ValueError
    - cerrar_caja actualiza estado y calcula diferencia
    - cerrar_caja diferencia positiva (sobre)
    - cerrar_caja diferencia negativa (faltante)
    - sesion_activa retorna None después del cierre
    - movimientos_sesion retorna solo los de la sesión
    - historial_sesiones retorna lista correcta
    - historial_sesiones limite n
    - ciclo completo: abrir → movimientos → cerrar → verificar

  TestValidacionFechaFutura
    - GastosDB.agregar fecha pasada → OK
    - GastosDB.agregar fecha hoy → OK
    - GastosDB.agregar fecha futura sin flag → ValueError
    - GastosDB.agregar fecha futura con es_proyeccion=True → OK
    - IngresosDB.agregar fecha futura sin flag → ValueError
    - IngresosDB.agregar fecha futura con es_proyeccion=True → OK
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

import modules.database as db_module
from modules.database import CajaChicaDB, GastosDB, IngresosDB


# ---------------------------------------------------------------------------
# Fixture: base de datos temporal aislada
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    """Redirige _DB_PATH a una BD temporal para cada test."""
    tmp_db = tmp_path / "test_caja.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()
    yield tmp_db


# ===========================================================================
# CajaChicaDB
# ===========================================================================

class TestCajaChicaDB:

    # ── abrir_caja ─────────────────────────────────────────────────────────

    def test_abrir_caja_retorna_id(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 5000.0)
        assert isinstance(sid, int)
        assert sid > 0

    def test_abrir_caja_fondo_cero(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 0.0)
        sesion = db.sesion_activa()
        assert sesion["fondo_esperado"] == 0.0

    # ── sesion_activa ──────────────────────────────────────────────────────

    def test_sesion_activa_retorna_sesion(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 1000.0, "Apertura test")
        sesion = db.sesion_activa()
        assert sesion is not None
        assert sesion["id"] == sid
        assert sesion["estado"] == "abierta"

    def test_sesion_activa_ninguna(self):
        db = CajaChicaDB()
        assert db.sesion_activa() is None

    def test_sesion_activa_retorna_ultima_abierta(self):
        db = CajaChicaDB()
        sid1 = db.abrir_caja(date.today(), 500.0)
        db.cerrar_caja(sid1, 500.0)
        sid2 = db.abrir_caja(date.today(), 1000.0)
        sesion = db.sesion_activa()
        assert sesion["id"] == sid2

    # ── registrar_movimiento ───────────────────────────────────────────────

    def test_registrar_movimiento_ingreso(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 0.0)
        mid = db.registrar_movimiento(sid, "ingreso", 500.0, "Venta efectivo", "Ventas efectivo")
        assert isinstance(mid, int)
        assert mid > 0

    def test_registrar_movimiento_egreso(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 0.0)
        mid = db.registrar_movimiento(sid, "egreso", 200.0, "Cambio cliente")
        assert isinstance(mid, int)

    def test_registrar_movimiento_tipo_invalido(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 0.0)
        with pytest.raises(ValueError):
            db.registrar_movimiento(sid, "otro", 100.0, "Test")

    # ── saldo_teorico ──────────────────────────────────────────────────────

    def test_saldo_teorico_solo_fondo(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 3000.0)
        assert db.saldo_teorico(sid) == pytest.approx(3000.0)

    def test_saldo_teorico_con_ingresos(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 1000.0)
        db.registrar_movimiento(sid, "ingreso", 500.0, "Venta")
        db.registrar_movimiento(sid, "ingreso", 300.0, "Venta 2")
        assert db.saldo_teorico(sid) == pytest.approx(1800.0)

    def test_saldo_teorico_con_egresos(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 2000.0)
        db.registrar_movimiento(sid, "egreso", 400.0, "Compra")
        assert db.saldo_teorico(sid) == pytest.approx(1600.0)

    def test_saldo_teorico_ingresos_y_egresos(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 1000.0)
        db.registrar_movimiento(sid, "ingreso", 500.0, "Venta A")
        db.registrar_movimiento(sid, "egreso", 200.0, "Gasto B")
        db.registrar_movimiento(sid, "ingreso", 100.0, "Venta C")
        # 1000 + 500 + 100 - 200 = 1400
        assert db.saldo_teorico(sid) == pytest.approx(1400.0)

    def test_saldo_teorico_sesion_inexistente(self):
        db = CajaChicaDB()
        with pytest.raises(ValueError):
            db.saldo_teorico(9999)

    # ── cerrar_caja ────────────────────────────────────────────────────────

    def test_cerrar_caja_diferencia_cero(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 1000.0)
        resultado = db.cerrar_caja(sid, 1000.0)
        assert resultado["diferencia"] == pytest.approx(0.0)
        assert resultado["saldo_teorico"] == pytest.approx(1000.0)
        assert resultado["fondo_contado"] == pytest.approx(1000.0)

    def test_cerrar_caja_diferencia_positiva(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 1000.0)
        resultado = db.cerrar_caja(sid, 1200.0)
        assert resultado["diferencia"] == pytest.approx(200.0)

    def test_cerrar_caja_diferencia_negativa(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 1000.0)
        resultado = db.cerrar_caja(sid, 800.0)
        assert resultado["diferencia"] == pytest.approx(-200.0)

    def test_cerrar_caja_cambia_estado(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 500.0)
        db.cerrar_caja(sid, 500.0)
        sesiones = db.historial_sesiones()
        cerrada = next(s for s in sesiones if s["id"] == sid)
        assert cerrada["estado"] == "cerrada"

    def test_sesion_activa_none_tras_cierre(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 500.0)
        db.cerrar_caja(sid, 500.0)
        assert db.sesion_activa() is None

    # ── movimientos_sesion ─────────────────────────────────────────────────

    def test_movimientos_sesion_vacia(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 0.0)
        assert db.movimientos_sesion(sid) == []

    def test_movimientos_sesion_solo_de_sesion(self):
        db = CajaChicaDB()
        sid1 = db.abrir_caja(date.today(), 0.0)
        db.registrar_movimiento(sid1, "ingreso", 100.0, "A")
        db.cerrar_caja(sid1, 100.0)
        sid2 = db.abrir_caja(date.today(), 0.0)
        db.registrar_movimiento(sid2, "ingreso", 200.0, "B")
        movs1 = db.movimientos_sesion(sid1)
        movs2 = db.movimientos_sesion(sid2)
        assert len(movs1) == 1
        assert len(movs2) == 1
        assert movs1[0]["concepto"] == "A"
        assert movs2[0]["concepto"] == "B"

    def test_movimientos_campos_correctos(self):
        db = CajaChicaDB()
        sid = db.abrir_caja(date.today(), 0.0)
        db.registrar_movimiento(sid, "ingreso", 150.0, "Venta tarjeta", "Ventas efectivo")
        mov = db.movimientos_sesion(sid)[0]
        assert mov["tipo"] == "ingreso"
        assert mov["monto"] == pytest.approx(150.0)
        assert mov["concepto"] == "Venta tarjeta"
        assert mov["categoria"] == "Ventas efectivo"

    # ── historial_sesiones ─────────────────────────────────────────────────

    def test_historial_sesiones_vacio(self):
        db = CajaChicaDB()
        assert db.historial_sesiones() == []

    def test_historial_sesiones_retorna_sesiones(self):
        db = CajaChicaDB()
        sid1 = db.abrir_caja(date.today(), 1000.0)
        db.cerrar_caja(sid1, 1000.0)
        db.abrir_caja(date.today(), 2000.0)
        historial = db.historial_sesiones()
        assert len(historial) == 2

    def test_historial_sesiones_limite_n(self):
        db = CajaChicaDB()
        for i in range(5):
            sid = db.abrir_caja(date.today(), float(i * 100))
            db.cerrar_caja(sid, float(i * 100))
        historial = db.historial_sesiones(n=3)
        assert len(historial) == 3

    def test_historial_sesiones_orden_descendente(self):
        db = CajaChicaDB()
        sid1 = db.abrir_caja(date.today(), 100.0)
        db.cerrar_caja(sid1, 100.0)
        sid2 = db.abrir_caja(date.today(), 200.0)
        db.cerrar_caja(sid2, 200.0)
        historial = db.historial_sesiones()
        assert historial[0]["id"] > historial[1]["id"]

    # ── ciclo completo ────────────────────────────────────────────────────

    def test_ciclo_completo(self):
        db = CajaChicaDB()
        # Abrir
        sid = db.abrir_caja(date(2024, 3, 1), 2000.0, "Apertura día")
        assert db.sesion_activa() is not None

        # Movimientos
        db.registrar_movimiento(sid, "ingreso", 1500.0, "Venta efectivo", "Ventas efectivo")
        db.registrar_movimiento(sid, "egreso", 300.0, "Gastos limpieza", "Gastos operacionales")
        db.registrar_movimiento(sid, "ingreso", 200.0, "Depósito", "Depósito")

        # 2000 + 1500 + 200 - 300 = 3400
        assert db.saldo_teorico(sid) == pytest.approx(3400.0)

        # Cerrar con diferencia
        resultado = db.cerrar_caja(sid, 3350.0, "Cierre fin de día")
        assert resultado["diferencia"] == pytest.approx(-50.0)
        assert db.sesion_activa() is None

        # Historial
        historial = db.historial_sesiones()
        assert len(historial) == 1
        assert historial[0]["estado"] == "cerrada"
        assert historial[0]["fondo_contado"] == pytest.approx(3350.0)
        assert historial[0]["diferencia"] == pytest.approx(-50.0)


# ===========================================================================
# Validación de Fecha Futura
# ===========================================================================

class TestValidacionFechaFutura:

    HOY = date.today()
    AYER = HOY - timedelta(days=1)
    MANANA = HOY + timedelta(days=1)
    EN_30 = HOY + timedelta(days=30)

    # ── GastosDB ──────────────────────────────────────────────────────────

    def test_gasto_fecha_pasada_ok(self):
        gdb = GastosDB()
        gid = gdb.agregar(self.AYER, "Gasto pasado", 100.0)
        assert gid > 0

    def test_gasto_fecha_hoy_ok(self):
        gdb = GastosDB()
        gid = gdb.agregar(self.HOY, "Gasto hoy", 100.0)
        assert gid > 0

    def test_gasto_fecha_futura_sin_flag_lanza_error(self):
        gdb = GastosDB()
        with pytest.raises(ValueError, match="fecha_futura"):
            gdb.agregar(self.MANANA, "Gasto futuro", 100.0)

    def test_gasto_fecha_futura_con_flag_ok(self):
        gdb = GastosDB()
        gid = gdb.agregar(self.EN_30, "Proyección gasto", 100.0, es_proyeccion=True)
        assert gid > 0

    def test_gasto_fecha_futura_string_sin_flag_lanza_error(self):
        gdb = GastosDB()
        fecha_str = self.MANANA.isoformat()
        with pytest.raises(ValueError, match="fecha_futura"):
            gdb.agregar(fecha_str, "Gasto futuro string", 200.0)

    def test_gasto_fecha_futura_string_con_flag_ok(self):
        gdb = GastosDB()
        fecha_str = self.EN_30.isoformat()
        gid = gdb.agregar(fecha_str, "Proyección string", 200.0, es_proyeccion=True)
        assert gid > 0

    def test_gasto_se_guarda_correctamente_con_flag(self):
        gdb = GastosDB()
        gdb.agregar(self.EN_30, "Proyección", 500.0, es_proyeccion=True)
        gastos = gdb.listar()
        assert len(gastos) == 1
        assert gastos[0]["monto"] == pytest.approx(500.0)

    # ── IngresosDB ────────────────────────────────────────────────────────

    def test_ingreso_fecha_pasada_ok(self):
        idb = IngresosDB()
        iid = idb.agregar(self.AYER, "Ingreso pasado", 100.0)
        assert iid > 0

    def test_ingreso_fecha_hoy_ok(self):
        idb = IngresosDB()
        iid = idb.agregar(self.HOY, "Ingreso hoy", 100.0)
        assert iid > 0

    def test_ingreso_fecha_futura_sin_flag_lanza_error(self):
        idb = IngresosDB()
        with pytest.raises(ValueError, match="fecha_futura"):
            idb.agregar(self.MANANA, "Ingreso futuro", 100.0)

    def test_ingreso_fecha_futura_con_flag_ok(self):
        idb = IngresosDB()
        iid = idb.agregar(self.EN_30, "Proyección ingreso", 100.0, es_proyeccion=True)
        assert iid > 0

    def test_ingreso_fecha_futura_string_sin_flag_lanza_error(self):
        idb = IngresosDB()
        fecha_str = self.MANANA.isoformat()
        with pytest.raises(ValueError, match="fecha_futura"):
            idb.agregar(fecha_str, "Ingreso futuro string", 200.0)

    def test_ingreso_fecha_futura_string_con_flag_ok(self):
        idb = IngresosDB()
        fecha_str = self.EN_30.isoformat()
        iid = idb.agregar(fecha_str, "Proyección string", 200.0, es_proyeccion=True)
        assert iid > 0

    def test_ingreso_se_guarda_correctamente_con_flag(self):
        idb = IngresosDB()
        idb.agregar(self.EN_30, "Proyección", 800.0, es_proyeccion=True)
        ingresos = idb.listar()
        assert len(ingresos) == 1
        assert ingresos[0]["monto"] == pytest.approx(800.0)
