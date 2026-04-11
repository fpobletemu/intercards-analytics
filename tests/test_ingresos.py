"""
test_ingresos.py
================
Pruebas unitarias para IngresosDB e IngresosRecurrentesDB (modules/database.py).

Cubre:
  - IngresosDB      : CRUD completo, filtrado por tipo, totales con rango de fecha
  - IngresosRecurrentesDB : CRUD, cobros, subscripciones, sincronización, totales

Cada clase redirige _DB_PATH a un archivo temporal para que los tests
sean completamente aislados y no toquen la BD real.
"""

from __future__ import annotations

import calendar
from datetime import date

import pytest

import modules.database as db_module
from modules.database import IngresosDB, IngresosRecurrentesDB


# ---------------------------------------------------------------------------
# Fixture: base de datos temporal aislada
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    tmp_db = tmp_path / "test_intercards.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()


# ===========================================================================
# TestIngresosDB
# ===========================================================================

class TestIngresosDB:

    def test_tipos_constantes(self):
        assert IngresosDB.TIPOS == ["Fijo", "Variable"]

    def test_agregar_retorna_id(self):
        db = IngresosDB()
        iid = db.agregar("2024-06-01", "Aporte capital", 500_000)
        assert isinstance(iid, int) and iid > 0

    def test_agregar_tipo_variable_por_defecto(self):
        db = IngresosDB()
        db.agregar("2024-06-01", "Test", 10_000)
        ing = db.listar()[0]
        assert ing["tipo"] == "Variable"

    def test_agregar_tipo_fijo(self):
        db = IngresosDB()
        db.agregar("2024-06-01", "Arriendo", 200_000, tipo="Fijo")
        ing = db.listar()[0]
        assert ing["tipo"] == "Fijo"

    def test_listar_vacio(self):
        db = IngresosDB()
        assert db.listar() == []

    def test_listar_retorna_todos(self):
        db = IngresosDB()
        db.agregar("2024-06-01", "A", 1_000)
        db.agregar("2024-06-02", "B", 2_000)
        assert len(db.listar()) == 2

    def test_listar_orden_desc_por_fecha(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Antiguo", 1_000)
        db.agregar("2024-06-01", "Reciente", 2_000)
        lista = db.listar()
        assert lista[0]["detalle"] == "Reciente"
        assert lista[1]["detalle"] == "Antiguo"

    def test_listar_por_tipo_fijo(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Fijo1", 1_000, "Fijo")
        db.agregar("2024-01-01", "Var1", 2_000, "Variable")
        fijos = db.listar_por_tipo("Fijo")
        assert len(fijos) == 1
        assert fijos[0]["detalle"] == "Fijo1"

    def test_listar_por_tipo_variable(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Fijo1", 1_000, "Fijo")
        db.agregar("2024-01-01", "Var1", 2_000, "Variable")
        variables = db.listar_por_tipo("Variable")
        assert len(variables) == 1
        assert variables[0]["detalle"] == "Var1"

    def test_listar_por_tipo_vacio_si_no_hay(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Var1", 1_000, "Variable")
        assert db.listar_por_tipo("Fijo") == []

    def test_actualizar_ingreso(self):
        db = IngresosDB()
        iid = db.agregar("2024-01-01", "Viejo", 1_000, "Variable")
        db.actualizar(iid, "2024-02-01", "Nuevo", 5_000, "Fijo")
        ing = db.listar()[0]
        assert ing["detalle"] == "Nuevo"
        assert ing["monto"] == 5_000.0
        assert ing["tipo"] == "Fijo"
        assert ing["fecha"] == "2024-02-01"

    def test_eliminar_ingreso(self):
        db = IngresosDB()
        iid = db.agregar("2024-01-01", "Borrar", 1_000)
        db.eliminar(iid)
        assert db.listar() == []

    def test_eliminar_no_afecta_otros(self):
        db = IngresosDB()
        id1 = db.agregar("2024-01-01", "A", 1_000)
        id2 = db.agregar("2024-01-02", "B", 2_000)
        db.eliminar(id1)
        lista = db.listar()
        assert len(lista) == 1
        assert lista[0]["detalle"] == "B"

    def test_total_suma_todos(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "A", 10_000)
        db.agregar("2024-01-02", "B", 20_000)
        assert db.total() == 30_000.0

    def test_total_cero_sin_registros(self):
        db = IngresosDB()
        assert db.total() == 0.0

    def test_total_por_tipo_fijo(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Fijo", 10_000, "Fijo")
        db.agregar("2024-01-01", "Var", 20_000, "Variable")
        assert db.total_por_tipo("Fijo") == 10_000.0

    def test_total_por_tipo_variable(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Fijo", 10_000, "Fijo")
        db.agregar("2024-01-01", "Var", 20_000, "Variable")
        assert db.total_por_tipo("Variable") == 20_000.0

    def test_total_por_tipo_cero_si_no_hay(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Var", 10_000, "Variable")
        assert db.total_por_tipo("Fijo") == 0.0

    def test_total_con_fecha_inicio(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Viejo", 5_000)
        db.agregar("2024-06-01", "Nuevo", 10_000)
        assert db.total(fecha_inicio="2024-03-01") == 10_000.0

    def test_total_con_fecha_fin(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Viejo", 5_000)
        db.agregar("2024-06-01", "Nuevo", 10_000)
        assert db.total(fecha_fin="2024-03-01") == 5_000.0

    def test_total_con_rango_fechas(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "A", 1_000)
        db.agregar("2024-03-15", "B", 2_000)
        db.agregar("2024-06-01", "C", 3_000)
        assert db.total(fecha_inicio="2024-02-01", fecha_fin="2024-04-01") == 2_000.0

    def test_total_por_tipo_con_rango(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "A", 1_000, "Fijo")
        db.agregar("2024-03-15", "B", 2_000, "Fijo")
        db.agregar("2024-06-01", "C", 3_000, "Fijo")
        assert db.total_por_tipo("Fijo", fecha_inicio="2024-02-01", fecha_fin="2024-04-01") == 2_000.0

    def test_ingreso_con_date_object(self):
        db = IngresosDB()
        db.agregar(date(2024, 7, 15), "Con date obj", 25_000)
        ing = db.listar()[0]
        assert ing["fecha"] == "2024-07-15"

    def test_detalle_se_strip(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "  con espacios  ", 1_000)
        assert db.listar()[0]["detalle"] == "con espacios"

    def test_monto_se_guarda_como_float(self):
        db = IngresosDB()
        db.agregar("2024-01-01", "Test", 99_999)
        assert isinstance(db.listar()[0]["monto"], float)


# ===========================================================================
# TestIngresosRecurrentesDB
# ===========================================================================

class TestIngresosRecurrentesDB:

    def test_periodicidades_constante(self):
        assert IngresosRecurrentesDB.PERIODICIDADES == ["mensual", "anual"]

    def test_modalidades_constante(self):
        assert IngresosRecurrentesDB.MODALIDADES == ["credito", "subscripcion"]

    def test_agregar_retorna_id(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Arriendo", "Fijo", "mensual", 10_000, "2024-01-01", 3)
        assert isinstance(rid, int) and rid > 0

    def test_agregar_genera_cobros_mensuales(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Arriendo", "Fijo", "mensual", 100_000, "2024-01-15", 3)
        cobros = db.listar_cobros(rid)
        assert len(cobros) == 3
        assert cobros[0]["fecha"] == "2024-01-15"
        assert cobros[1]["fecha"] == "2024-02-15"
        assert cobros[2]["fecha"] == "2024-03-15"

    def test_agregar_genera_cobros_anuales(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Pensión", "Fijo", "anual", 1_000_000, "2024-03-01", 3)
        cobros = db.listar_cobros(rid)
        assert len(cobros) == 3
        assert cobros[0]["fecha"] == "2024-03-01"
        assert cobros[1]["fecha"] == "2025-03-01"
        assert cobros[2]["fecha"] == "2026-03-01"

    def test_cobros_monto_igual_al_base(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 50_000, "2024-01-01", 2)
        cobros = db.listar_cobros(rid)
        assert all(c["monto"] == 50_000.0 for c in cobros)

    def test_cobros_estado_inicial_pendiente_credito(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Cuotas", "Fijo", "mensual", 1_000, "2024-01-01", 2,
                         modalidad="credito")
        cobros = db.listar_cobros(rid)
        assert all(c["estado"] == "pendiente" for c in cobros)

    def test_listar_incluye_cobros_cobrados(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 3)
        cobros = db.listar_cobros(rid)
        db.marcar_cobro(cobros[0]["id"], "cobrado")
        rec_list = db.listar()
        assert rec_list[0]["cobros_cobrados"] == 1
        assert rec_list[0]["cuotas_totales"] == 3

    def test_marcar_cobro_cobrado(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cid = db.listar_cobros(rid)[0]["id"]
        db.marcar_cobro(cid, "cobrado")
        cobro = db.listar_cobros(rid)[0]
        assert cobro["estado"] == "cobrado"

    def test_marcar_cobro_pendiente(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cid = db.listar_cobros(rid)[0]["id"]
        db.marcar_cobro(cid, "cobrado")
        db.marcar_cobro(cid, "pendiente")
        cobro = db.listar_cobros(rid)[0]
        assert cobro["estado"] == "pendiente"

    def test_actualizar_cobro_monto_y_estado(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cid = db.listar_cobros(rid)[0]["id"]
        db.actualizar_cobro(cid, "2024-01-20", 1_500, "cobrado")
        cobro = db.listar_cobros(rid)[0]
        assert cobro["monto"] == 1_500.0
        assert cobro["estado"] == "cobrado"
        assert cobro["fecha"] == "2024-01-20"

    def test_actualizar_cabecera(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Viejo", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.actualizar(rid, "Nuevo", "Variable", "anual", 2_000, "2024-06-01", 5)
        rec = db.listar()[0]
        assert rec["detalle"] == "Nuevo"
        assert rec["tipo"] == "Variable"
        assert rec["periodicidad"] == "anual"
        assert rec["monto_base"] == 2_000.0
        assert rec["cuotas_totales"] == 5

    def test_eliminar_borra_recurrencia_y_cobros(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 3)
        db.eliminar(rid)
        assert db.listar() == []
        assert db.listar_cobros(rid) == []

    def test_eliminar_no_afecta_otras(self):
        db = IngresosRecurrentesDB()
        rid1 = db.agregar("A", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        rid2 = db.agregar("B", "Fijo", "mensual", 2_000, "2024-01-01", 2)
        db.eliminar(rid1)
        lista = db.listar()
        assert len(lista) == 1
        assert lista[0]["detalle"] == "B"
        assert len(db.listar_cobros(rid2)) == 2

    def test_set_activo_pausa(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.set_activo(rid, False)
        assert db.listar()[0]["activo"] == 0

    def test_set_activo_reactiva(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.set_activo(rid, False)
        db.set_activo(rid, True)
        assert db.listar()[0]["activo"] == 1

    def test_cobros_como_lista_activas_solamente(self):
        db = IngresosRecurrentesDB()
        db.agregar("Activa", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        rid2 = db.agregar("Pausada", "Fijo", "mensual", 2_000, "2024-01-01", 2)
        db.set_activo(rid2, False)
        lista = db.cobros_como_lista()
        assert all(c["detalle"] == "Activa" for c in lista)
        assert len(lista) == 2

    def test_total_cobrado_suma_solo_cobrados(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 5_000, "2024-01-01", 3)
        cobros = db.listar_cobros(rid)
        db.marcar_cobro(cobros[0]["id"], "cobrado")
        db.marcar_cobro(cobros[1]["id"], "cobrado")
        assert db.total_cobrado() == 10_000.0

    def test_total_cobrado_cero_sin_cobros(self):
        db = IngresosRecurrentesDB()
        db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        assert db.total_cobrado() == 0.0

    def test_total_cobrado_excluye_pausadas(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cobros = db.listar_cobros(rid)
        db.marcar_cobro(cobros[0]["id"], "cobrado")
        db.set_activo(rid, False)
        assert db.total_cobrado() == 0.0

    def test_total_cobrado_con_rango_fechas(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 5_000, "2024-01-01", 4)
        cobros = db.listar_cobros(rid)
        for c in cobros:
            db.marcar_cobro(c["id"], "cobrado")
        # Cobros: 2024-01-01, 2024-02-01, 2024-03-01, 2024-04-01
        total = db.total_cobrado(fecha_inicio="2024-02-01", fecha_fin="2024-03-01")
        assert total == 10_000.0

    def test_total_proyectado_suma_todo(self):
        db = IngresosRecurrentesDB()
        db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 4)
        assert db.total_proyectado() == 4_000.0

    def test_total_proyectado_excluye_pausadas(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 4)
        db.set_activo(rid, False)
        assert db.total_proyectado() == 0.0

    def test_modalidad_default_credito(self):
        db = IngresosRecurrentesDB()
        db.agregar("Credito", "Fijo", "mensual", 1_000, "2024-01-01", 3)
        rec = db.listar()[0]
        assert rec["modalidad"] == "credito"

    def test_listar_incluye_modalidad(self):
        db = IngresosRecurrentesDB()
        db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2,
                   modalidad="subscripcion")
        rec = db.listar()[0]
        assert rec["modalidad"] == "subscripcion"

    def test_monto_total_almacenado(self):
        db = IngresosRecurrentesDB()
        db.agregar("Credito", "Fijo", "mensual", 5_000, "2024-01-01", 3,
                   monto_total=15_000.0)
        rec = db.listar()[0]
        assert rec["monto_total"] == 15_000.0

    def test_monto_total_default_cero(self):
        db = IngresosRecurrentesDB()
        db.agregar("Credito", "Fijo", "mensual", 5_000, "2024-01-01", 3)
        rec = db.listar()[0]
        assert rec["monto_total"] == 0.0

    def test_fecha_fin_almacenada(self):
        db = IngresosRecurrentesDB()
        db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 1,
                   modalidad="subscripcion", fecha_fin="2024-12-31")
        rec = db.listar()[0]
        assert rec["fecha_fin"] == "2024-12-31"

    def test_fecha_fin_none_por_defecto(self):
        db = IngresosRecurrentesDB()
        db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 1,
                   modalidad="subscripcion")
        rec = db.listar()[0]
        assert rec["fecha_fin"] is None

    def test_actualizar_monto_total_y_fecha_fin(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.actualizar(rid, "Sub", "Fijo", "mensual", 2_000, "2024-01-01", 2,
                      monto_total=50_000.0, fecha_fin="2025-06-30")
        rec = db.listar()[0]
        assert rec["monto_total"] == 50_000.0
        assert rec["fecha_fin"] == "2025-06-30"

    def test_actualizar_modalidad(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.actualizar(rid, "Test", "Fijo", "mensual", 1_000, "2024-01-01", 2,
                      modalidad="subscripcion")
        rec = db.listar()[0]
        assert rec["modalidad"] == "subscripcion"

    def test_detalle_se_strip(self):
        db = IngresosRecurrentesDB()
        db.agregar("  con espacios  ", "Fijo", "mensual", 1_000, "2024-01-01", 1)
        assert db.listar()[0]["detalle"] == "con espacios"

    def test_mes_31_no_falla_en_febrero(self):
        """Cobro generado el 31 de enero debe caer el 28/29 feb."""
        db = IngresosRecurrentesDB()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, "2024-01-31", 2)
        cobros = db.listar_cobros(rid)
        assert cobros[1]["fecha"] == "2024-02-29"  # 2024 es bisiesto

    def test_listar_vacio_sin_recurrencias(self):
        db = IngresosRecurrentesDB()
        assert db.listar() == []

    def test_cobros_como_lista_vacio(self):
        db = IngresosRecurrentesDB()
        assert db.cobros_como_lista() == []

    def test_total_cobrado_vacio(self):
        db = IngresosRecurrentesDB()
        assert db.total_cobrado() == 0.0

    def test_total_proyectado_vacio(self):
        db = IngresosRecurrentesDB()
        assert db.total_proyectado() == 0.0


# ===========================================================================
# TestIngresosRecurrentesSubscripcion
# ===========================================================================

class TestIngresosRecurrentesSubscripcion:
    """Tests para modalidad 'subscripcion' en IngresosRecurrentesDB."""

    def test_subscripcion_genera_cobros_hasta_hoy(self):
        db = IngresosRecurrentesDB()
        hoy = date.today()
        total_meses = hoy.month - 1 - 3
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Arriendo", "Fijo", "mensual", 100_000, inicio, 1,
                         modalidad="subscripcion")
        cobros = db.listar_cobros(rid)
        assert len(cobros) >= 3

    def test_subscripcion_cobros_pasados_marcados_cobrado(self):
        db = IngresosRecurrentesDB()
        hoy = date.today()
        total_meses = hoy.month - 1 - 2
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Pensión", "Fijo", "mensual", 50_000, inicio, 1,
                         modalidad="subscripcion")
        cobros = db.listar_cobros(rid)
        for c in cobros:
            if date.fromisoformat(c["fecha"]) < hoy:
                assert c["estado"] == "cobrado"

    def test_subscripcion_cobro_hoy_pendiente(self):
        db = IngresosRecurrentesDB()
        hoy = date.today()
        rid = db.agregar("Hoy", "Fijo", "mensual", 1_000, hoy, 1,
                         modalidad="subscripcion")
        cobros = db.listar_cobros(rid)
        assert len(cobros) == 1
        assert cobros[0]["estado"] == "pendiente"

    def test_subscripcion_anual_genera_cobros(self):
        db = IngresosRecurrentesDB()
        hoy = date.today()
        inicio = date(hoy.year - 2, hoy.month, min(hoy.day, 28))
        rid = db.agregar("Dominio", "Fijo", "anual", 20_000, inicio, 1,
                         modalidad="subscripcion")
        cobros = db.listar_cobros(rid)
        assert len(cobros) >= 2

    def test_subscripcion_con_fecha_fin_no_genera_cobros_despues(self):
        db = IngresosRecurrentesDB()
        inicio = date(2024, 1, 1)
        fin = "2024-03-15"
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion", fecha_fin=fin)
        cobros = db.listar_cobros(rid)
        for c in cobros:
            assert c["fecha"] <= fin

    def test_sincronizar_no_afecta_credito(self):
        db = IngresosRecurrentesDB()
        rid = db.agregar("Credito", "Fijo", "mensual", 1_000, "2024-01-01", 3,
                         modalidad="credito")
        db.sincronizar_subscripciones()
        assert len(db.listar_cobros(rid)) == 3

    def test_sincronizar_genera_cobros_faltantes(self):
        db = IngresosRecurrentesDB()
        hoy = date.today()
        total_meses = hoy.month - 1 - 2
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Sync", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion")
        cobros_antes = len(db.listar_cobros(rid))
        db.sincronizar_subscripciones()
        cobros_despues = len(db.listar_cobros(rid))
        # Already synced at agregar(), so no new ones
        assert cobros_despues == cobros_antes

    def test_sincronizar_no_genera_para_pausadas(self):
        """Pausar y luego sincronizar no debe generar nuevos cobros."""
        db = IngresosRecurrentesDB()
        hoy = date.today()
        total_meses = hoy.month - 1 - 2
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Pausada", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion")
        cobros_antes = len(db.listar_cobros(rid))
        db.set_activo(rid, False)
        db.sincronizar_subscripciones()
        cobros_despues = len(db.listar_cobros(rid))
        assert cobros_despues == cobros_antes

    def test_sincronizar_con_fecha_fin_y_genera_cobros_faltantes(self):
        """Cubre la rama fecha_fin en sincronizar_subscripciones (IngresosRecurrentesDB)."""
        from datetime import timedelta
        db = IngresosRecurrentesDB()
        hoy = date.today()
        inicio = hoy - timedelta(days=65)  # ~2 meses atras
        fin = (hoy + timedelta(days=10)).isoformat()
        rid = db.agregar("Sub con fin", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion", fecha_fin=fin)
        cobros_originales = len(db.listar_cobros(rid))
        # Reducir cuotas_totales para que sincronizar deba regenerar
        with db_module._get_conn() as conn:
            conn.execute(
                "UPDATE ingresos_recurrentes SET cuotas_totales = 1 WHERE id = ?", (rid,)
            )
            conn.execute(
                "DELETE FROM ingresos_recurrentes_cobros "
                "WHERE recurrente_id = ? AND numero_cobro > 1", (rid,)
            )
        db.sincronizar_subscripciones()
        cobros_tras_sync = len(db.listar_cobros(rid))
        assert cobros_tras_sync >= cobros_originales


# ===========================================================================
# TestFechaCobro
# ===========================================================================

class TestFechaCobro:
    """Tests para el helper _fecha_cobro de IngresosRecurrentesDB."""

    def test_mensual_n0(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 1, 15), 0, "mensual")
        assert f == date(2024, 1, 15)

    def test_mensual_n1(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 1, 15), 1, "mensual")
        assert f == date(2024, 2, 15)

    def test_mensual_n12(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 1, 15), 12, "mensual")
        assert f == date(2025, 1, 15)

    def test_anual_n0(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 3, 1), 0, "anual")
        assert f == date(2024, 3, 1)

    def test_anual_n2(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 3, 1), 2, "anual")
        assert f == date(2026, 3, 1)

    def test_mes_31_clamp_febrero_bisiesto(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 1, 31), 1, "mensual")
        assert f == date(2024, 2, 29)

    def test_mes_31_clamp_febrero_no_bisiesto(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2023, 1, 31), 1, "mensual")
        assert f == date(2023, 2, 28)

    def test_mes_30_en_febrero(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 1, 30), 1, "mensual")
        assert f == date(2024, 2, 29)

    def test_diciembre_a_enero(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 12, 15), 1, "mensual")
        assert f == date(2025, 1, 15)

    def test_multiples_cruces_anio(self):
        f = IngresosRecurrentesDB._fecha_cobro(date(2024, 11, 1), 3, "mensual")
        assert f == date(2025, 2, 1)
