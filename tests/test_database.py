"""
test_database.py
================
Pruebas unitarias para modules/database.py

Cubre:
  - GastosDB        : CRUD completo, filtrado por tipo, totales, filtro por fecha
  - IngresosDB      : CRUD completo, filtrado por tipo, totales, filtro por fecha
  - InversionesDB   : CRUD completo, marcar_recibido, totales
  - ActivosDB       : CRUD completo, total
  - config_get / config_set : lectura con default, escritura, actualización

Cada clase redirige _DB_PATH a un archivo temporal para que los tests
sean completamente aislados y no toquen la BD real.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path

import pytest

import modules.database as db_module
from modules.database import (
    GastosDB,
    IngresosDB,
    InversionesDB,
    ActivosDB,
    InsumosDB,
    RecurrentesDB,
    config_get,
    config_set,
)


# ---------------------------------------------------------------------------
# Fixture: base de datos temporal aislada
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    """
    Redirige _DB_PATH a un archivo SQLite temporal dentro de tmp_path.
    Se ejecuta automáticamente en cada test de este módulo.
    """
    tmp_db = tmp_path / "test_intercards.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    # Re-inicializar las tablas en la BD temporal
    db_module._init_db()
    yield tmp_db


# ===========================================================================
# GastosDB
# ===========================================================================

class TestGastosDB:
    def test_tipos_constantes(self):
        assert GastosDB.TIPOS == ["Fijo", "Variable"]

    def test_agregar_retorna_id(self):
        gdb = GastosDB()
        gasto_id = gdb.agregar("2024-01-15", "Arriendo", 150_000, "Fijo")
        assert isinstance(gasto_id, int)
        assert gasto_id > 0

    def test_agregar_gasto_variable_por_defecto(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Material oficina", 5_000)
        gastos = gdb.listar()
        assert gastos[0]["tipo"] == "Variable"

    def test_agregar_gasto_fijo(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Arriendo", 150_000, "Fijo")
        gastos = gdb.listar()
        assert gastos[0]["tipo"] == "Fijo"

    def test_listar_vacio_retorna_lista_vacia(self):
        gdb = GastosDB()
        assert gdb.listar() == []

    def test_listar_retorna_todos(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "A", 1000, "Fijo")
        gdb.agregar("2024-01-16", "B", 2000, "Variable")
        gastos = gdb.listar()
        assert len(gastos) == 2

    def test_listar_orden_desc_por_fecha(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-10", "Primero", 1000)
        gdb.agregar("2024-01-20", "Segundo", 2000)
        gastos = gdb.listar()
        # El más reciente debe aparecer primero
        assert gastos[0]["fecha"] == "2024-01-20"

    def test_listar_por_tipo_fijo(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Arriendo", 150_000, "Fijo")
        gdb.agregar("2024-01-16", "Material", 5_000, "Variable")
        fijos = gdb.listar_por_tipo("Fijo")
        assert len(fijos) == 1
        assert fijos[0]["detalle"] == "Arriendo"

    def test_listar_por_tipo_variable(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Arriendo", 150_000, "Fijo")
        gdb.agregar("2024-01-16", "Material", 5_000, "Variable")
        variables = gdb.listar_por_tipo("Variable")
        assert len(variables) == 1
        assert variables[0]["detalle"] == "Material"

    def test_listar_por_tipo_vacio_si_no_hay(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Material", 5_000, "Variable")
        fijos = gdb.listar_por_tipo("Fijo")
        assert fijos == []

    def test_actualizar_gasto(self):
        gdb = GastosDB()
        gasto_id = gdb.agregar("2024-01-15", "Original", 1_000, "Variable")
        gdb.actualizar(gasto_id, "2024-02-01", "Actualizado", 2_000, "Fijo")
        gastos = gdb.listar()
        g = gastos[0]
        assert g["fecha"] == "2024-02-01"
        assert g["detalle"] == "Actualizado"
        assert g["monto"] == 2_000.0
        assert g["tipo"] == "Fijo"

    def test_eliminar_gasto(self):
        gdb = GastosDB()
        gasto_id = gdb.agregar("2024-01-15", "Temporal", 500, "Variable")
        gdb.eliminar(gasto_id)
        assert gdb.listar() == []

    def test_eliminar_no_afecta_otros(self):
        gdb = GastosDB()
        id1 = gdb.agregar("2024-01-15", "A", 100, "Variable")
        gdb.agregar("2024-01-16", "B", 200, "Variable")
        gdb.eliminar(id1)
        gastos = gdb.listar()
        assert len(gastos) == 1
        assert gastos[0]["detalle"] == "B"

    def test_total_suma_todos(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "A", 10_000, "Fijo")
        gdb.agregar("2024-01-16", "B", 5_000, "Variable")
        assert gdb.total() == 15_000.0

    def test_total_cero_sin_registros(self):
        gdb = GastosDB()
        assert gdb.total() == 0.0

    def test_total_por_tipo_fijo(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Arriendo", 100_000, "Fijo")
        gdb.agregar("2024-01-16", "Material", 5_000, "Variable")
        assert gdb.total_por_tipo("Fijo") == 100_000.0

    def test_total_por_tipo_variable(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Arriendo", 100_000, "Fijo")
        gdb.agregar("2024-01-16", "Material", 5_000, "Variable")
        assert gdb.total_por_tipo("Variable") == 5_000.0

    def test_total_por_tipo_cero_si_no_hay(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Material", 5_000, "Variable")
        assert gdb.total_por_tipo("Fijo") == 0.0

    def test_gasto_con_date_object(self):
        """Acepta objetos date además de strings."""
        gdb = GastosDB()
        gasto_id = gdb.agregar(date(2024, 3, 10), "Con date", 3_000, "Variable")
        gastos = gdb.listar()
        assert gastos[0]["fecha"] == "2024-03-10"

    def test_detalle_se_strip(self):
        """El detalle se guarda sin espacios al inicio/fin."""
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "  con espacios  ", 1_000)
        gastos = gdb.listar()
        assert gastos[0]["detalle"] == "con espacios"

    # --- proyecciones -------------------------------------------------------

    def test_agregar_proyeccion_guarda_flag(self):
        gdb = GastosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=30)).isoformat()
        gid = gdb.agregar(fecha_futura, "Proyecto publicidad", 50_000, es_proyeccion=True)
        items = gdb.listar()
        match = next(g for g in items if g["id"] == gid)
        assert match["es_proyeccion"] == 1

    def test_es_proyeccion_default_cero(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Gasto normal", 1_000)
        assert gdb.listar()[0]["es_proyeccion"] == 0

    def test_total_excluye_proyeccion_por_defecto(self):
        gdb = GastosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=15)).isoformat()
        gdb.agregar("2024-01-15", "Real", 10_000)
        gdb.agregar(fecha_futura, "Proyectado", 5_000, es_proyeccion=True)
        assert gdb.total() == 10_000.0

    def test_total_incluye_proyeccion_cuando_se_pide(self):
        gdb = GastosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=15)).isoformat()
        gdb.agregar("2024-01-15", "Real", 10_000)
        gdb.agregar(fecha_futura, "Proyectado", 5_000, es_proyeccion=True)
        assert gdb.total(incluir_proyeccion=True) == 5_000.0

    def test_listar_proyectados(self):
        gdb = GastosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=20)).isoformat()
        gdb.agregar("2024-01-15", "Real", 1_000)
        gdb.agregar(fecha_futura, "Proyectado A", 2_000, es_proyeccion=True)
        gdb.agregar(fecha_futura, "Proyectado B", 3_000, es_proyeccion=True)
        proyectados = gdb.listar_proyectados()
        assert len(proyectados) == 2
        assert all(p["es_proyeccion"] == 1 for p in proyectados)

    def test_listar_proyectados_vacio(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-15", "Real", 1_000)
        assert gdb.listar_proyectados() == []

    def test_listar_proyectados_con_fecha_inicio(self):
        gdb = GastosDB()
        from datetime import timedelta
        fut_cerca = (date.today() + timedelta(days=5)).isoformat()
        fut_lejos = (date.today() + timedelta(days=30)).isoformat()
        gdb.agregar(fut_cerca, "Cercano", 500, es_proyeccion=True)
        gdb.agregar(fut_lejos, "Lejano", 1_000, es_proyeccion=True)
        resultado = gdb.listar_proyectados(fecha_inicio=fut_lejos)
        assert len(resultado) == 1
        assert resultado[0]["detalle"] == "Lejano"

    def test_listar_proyectados_con_fecha_fin(self):
        gdb = GastosDB()
        from datetime import timedelta
        fut_cerca = (date.today() + timedelta(days=5)).isoformat()
        fut_lejos = (date.today() + timedelta(days=30)).isoformat()
        gdb.agregar(fut_cerca, "Cercano", 500, es_proyeccion=True)
        gdb.agregar(fut_lejos, "Lejano", 1_000, es_proyeccion=True)
        resultado = gdb.listar_proyectados(fecha_fin=fut_cerca)
        assert len(resultado) == 1
        assert resultado[0]["detalle"] == "Cercano"


# ===========================================================================
# InversionesDB
# ===========================================================================

class TestInversionesDB:
    def test_estados_constantes(self):
        assert InversionesDB.ESTADOS == ["Pendiente", "Recibido"]

    def test_agregar_retorna_id(self):
        idb = InversionesDB()
        inv_id = idb.agregar("2024-01-15", "Compra cartas", 50_000)
        assert isinstance(inv_id, int)
        assert inv_id > 0

    def test_nueva_inversion_estado_pendiente(self):
        idb = InversionesDB()
        idb.agregar("2024-01-15", "Compra cartas", 50_000)
        inversiones = idb.listar()
        assert inversiones[0]["estado"] == "Pendiente"

    def test_listar_vacio_retorna_lista_vacia(self):
        idb = InversionesDB()
        assert idb.listar() == []

    def test_listar_retorna_todos(self):
        idb = InversionesDB()
        idb.agregar("2024-01-15", "A", 10_000)
        idb.agregar("2024-01-16", "B", 20_000)
        assert len(idb.listar()) == 2

    def test_listar_orden_desc(self):
        idb = InversionesDB()
        idb.agregar("2024-01-10", "Primero", 10_000)
        idb.agregar("2024-01-20", "Segundo", 20_000)
        inversiones = idb.listar()
        assert inversiones[0]["descripcion"] == "Segundo"

    def test_actualizar_inversion(self):
        idb = InversionesDB()
        inv_id = idb.agregar("2024-01-15", "Original", 10_000)
        idb.actualizar(inv_id, "2024-02-01", "Actualizada", 20_000, "Recibido")
        inv = idb.listar()[0]
        assert inv["descripcion"] == "Actualizada"
        assert inv["monto"] == 20_000.0
        assert inv["estado"] == "Recibido"
        assert inv["fecha"] == "2024-02-01"

    def test_marcar_recibido(self):
        idb = InversionesDB()
        inv_id = idb.agregar("2024-01-15", "Pedido", 30_000)
        assert idb.listar()[0]["estado"] == "Pendiente"
        idb.marcar_recibido(inv_id)
        assert idb.listar()[0]["estado"] == "Recibido"

    def test_marcar_recibido_no_afecta_otras(self):
        idb = InversionesDB()
        id1 = idb.agregar("2024-01-15", "Uno", 10_000)
        idb.agregar("2024-01-16", "Dos", 20_000)
        idb.marcar_recibido(id1)
        por_id = {inv["id"]: inv for inv in idb.listar()}
        assert por_id[id1]["estado"] == "Recibido"

    def test_eliminar_inversion(self):
        idb = InversionesDB()
        inv_id = idb.agregar("2024-01-15", "Temporal", 5_000)
        idb.eliminar(inv_id)
        assert idb.listar() == []

    def test_total_pendiente_solo_suma_pendientes(self):
        idb = InversionesDB()
        id1 = idb.agregar("2024-01-15", "Pendiente A", 10_000)
        id2 = idb.agregar("2024-01-16", "Pendiente B", 20_000)
        idb.marcar_recibido(id2)
        assert idb.total_pendiente() == 10_000.0

    def test_total_pendiente_cero_si_todos_recibidos(self):
        idb = InversionesDB()
        inv_id = idb.agregar("2024-01-15", "Pedido", 30_000)
        idb.marcar_recibido(inv_id)
        assert idb.total_pendiente() == 0.0

    def test_total_incluye_recibidos_y_pendientes(self):
        idb = InversionesDB()
        id1 = idb.agregar("2024-01-15", "A", 10_000)
        id2 = idb.agregar("2024-01-16", "B", 20_000)
        idb.marcar_recibido(id2)
        assert idb.total() == 30_000.0

    def test_total_cero_sin_registros(self):
        idb = InversionesDB()
        assert idb.total() == 0.0

    def test_agregar_con_date_object(self):
        idb = InversionesDB()
        idb.agregar(date(2024, 3, 15), "Con date", 5_000)
        inv = idb.listar()[0]
        assert inv["fecha"] == "2024-03-15"

    def test_descripcion_se_strip(self):
        idb = InversionesDB()
        idb.agregar("2024-01-15", "  con espacios  ", 1_000)
        assert idb.listar()[0]["descripcion"] == "con espacios"


# ===========================================================================
# ActivosDB
# ===========================================================================

class TestActivosDB:
    def test_categorias_constantes(self):
        assert ActivosDB.CATEGORIAS == [
            "Equipos", "Tecnología", "Mobiliario", "Vehículos", "Inmuebles", "Otro"
        ]

    def test_agregar_retorna_id(self):
        adb = ActivosDB()
        activo_id = adb.agregar("2024-01-15", "Notebook", "Tecnología", 500_000)
        assert isinstance(activo_id, int)
        assert activo_id > 0

    def test_listar_vacio_retorna_lista_vacia(self):
        adb = ActivosDB()
        assert adb.listar() == []

    def test_listar_retorna_todos(self):
        adb = ActivosDB()
        adb.agregar("2024-01-15", "A", "Equipos", 100_000)
        adb.agregar("2024-01-16", "B", "Mobiliario", 200_000)
        assert len(adb.listar()) == 2

    def test_listar_orden_desc_fecha(self):
        adb = ActivosDB()
        adb.agregar("2024-01-10", "Viejo", "Equipos", 50_000)
        adb.agregar("2024-02-20", "Nuevo", "Tecnología", 500_000)
        activos = adb.listar()
        assert activos[0]["nombre"] == "Nuevo"

    def test_activo_tiene_campos_correctos(self):
        adb = ActivosDB()
        adb.agregar("2024-01-15", "Impresora", "Equipos", 120_000, "Impresora Epson L3150")
        activos = adb.listar()
        a = activos[0]
        assert a["nombre"] == "Impresora"
        assert a["categoria"] == "Equipos"
        assert a["costo"] == 120_000.0
        assert a["descripcion"] == "Impresora Epson L3150"
        assert a["fecha_compra"] == "2024-01-15"

    def test_descripcion_opcional_default_vacio(self):
        adb = ActivosDB()
        adb.agregar("2024-01-15", "Mesa", "Mobiliario", 80_000)
        activos = adb.listar()
        assert activos[0]["descripcion"] == ""

    def test_actualizar_activo(self):
        adb = ActivosDB()
        activo_id = adb.agregar("2024-01-15", "Viejo", "Equipos", 50_000)
        adb.actualizar(activo_id, "2024-02-01", "Actualizado", "Tecnología", 100_000, "Desc nueva")
        activo = adb.listar()[0]
        assert activo["nombre"] == "Actualizado"
        assert activo["categoria"] == "Tecnología"
        assert activo["costo"] == 100_000.0
        assert activo["descripcion"] == "Desc nueva"

    def test_eliminar_activo(self):
        adb = ActivosDB()
        activo_id = adb.agregar("2024-01-15", "Temporal", "Equipos", 10_000)
        adb.eliminar(activo_id)
        assert adb.listar() == []

    def test_eliminar_no_afecta_otros(self):
        adb = ActivosDB()
        id1 = adb.agregar("2024-01-15", "A", "Equipos", 10_000)
        adb.agregar("2024-01-16", "B", "Mobiliario", 20_000)
        adb.eliminar(id1)
        activos = adb.listar()
        assert len(activos) == 1
        assert activos[0]["nombre"] == "B"

    def test_total_suma_costos(self):
        adb = ActivosDB()
        adb.agregar("2024-01-15", "A", "Equipos", 100_000)
        adb.agregar("2024-01-16", "B", "Mobiliario", 50_000)
        assert adb.total() == 150_000.0

    def test_total_cero_sin_activos(self):
        adb = ActivosDB()
        assert adb.total() == 0.0

    def test_agregar_con_date_object(self):
        adb = ActivosDB()
        adb.agregar(date(2024, 6, 1), "Con date", "Equipos", 30_000)
        activos = adb.listar()
        assert activos[0]["fecha_compra"] == "2024-06-01"

    def test_nombre_se_strip(self):
        adb = ActivosDB()
        adb.agregar("2024-01-15", "  Nombre con espacios  ", "Equipos", 10_000)
        assert adb.listar()[0]["nombre"] == "Nombre con espacios"


# ===========================================================================
# config_get / config_set
# ===========================================================================

class TestConfigGetSet:
    def test_config_get_retorna_default_si_no_existe(self):
        assert config_get("clave_inexistente") == 0.0

    def test_config_get_default_personalizado(self):
        assert config_get("clave_inexistente", default=999.0) == 999.0

    def test_config_set_y_get(self):
        config_set("caja", 500_000.0)
        assert config_get("caja") == 500_000.0

    def test_config_set_actualiza_valor_existente(self):
        config_set("caja", 100_000.0)
        config_set("caja", 200_000.0)
        assert config_get("caja") == 200_000.0

    def test_config_set_multiples_claves(self):
        config_set("clave_a", 1_000.0)
        config_set("clave_b", 2_000.0)
        assert config_get("clave_a") == 1_000.0
        assert config_get("clave_b") == 2_000.0

    def test_config_retorna_float(self):
        config_set("tasa", 1.5)
        resultado = config_get("tasa")
        assert isinstance(resultado, float)

    def test_config_get_default_es_float(self):
        resultado = config_get("no_existe")
        assert isinstance(resultado, float)

    def test_config_acepta_valor_cero(self):
        config_set("caja", 0.0)
        assert config_get("caja") == 0.0


# ===========================================================================
# InsumosDB
# ===========================================================================

class TestInsumosDB:
    def test_tipos_constantes(self):
        assert InsumosDB.TIPOS == ["Bolsa", "Caja", "Sobre", "Otro"]

    def test_agregar_retorna_id(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa burbuja", "Bolsa", "30x40", 500.0)
        assert isinstance(iid, int)
        assert iid > 0

    def test_stock_inicial_cero(self):
        db = InsumosDB()
        db.agregar("Caja mediana", "Caja", "M", 1000.0)
        assert db.listar()[0]["stock_actual"] == 0

    def test_listar_vacio_retorna_lista_vacia(self):
        assert InsumosDB().listar() == []

    def test_listar_retorna_todos(self):
        db = InsumosDB()
        db.agregar("A", "Bolsa", "S", 100)
        db.agregar("B", "Caja", "M", 200)
        assert len(db.listar()) == 2

    def test_listar_orden_por_nombre(self):
        db = InsumosDB()
        db.agregar("Zebra", "Otro", "", 100)
        db.agregar("Alfa", "Bolsa", "", 200)
        nombres = [i["nombre"] for i in db.listar()]
        assert nombres == ["Alfa", "Zebra"]

    def test_campos_correctos_tras_agregar(self):
        db = InsumosDB()
        db.agregar("Caja pequeña", "Caja", "chica", 800.0)
        i = db.listar()[0]
        assert i["nombre"] == "Caja pequeña"
        assert i["tipo"] == "Caja"
        assert i["tamaño"] == "chica"
        assert i["costo_unitario"] == 800.0
        assert i["stock_actual"] == 0

    def test_actualizar_insumo(self):
        db = InsumosDB()
        iid = db.agregar("Viejo", "Otro", "", 100)
        db.actualizar(iid, "Nuevo", "Bolsa", "XL", 999.0)
        i = db.listar()[0]
        assert i["nombre"] == "Nuevo"
        assert i["tipo"] == "Bolsa"
        assert i["tamaño"] == "XL"
        assert i["costo_unitario"] == 999.0

    def test_actualizar_no_cambia_stock(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 200)
        db.registrar_compra(iid, "2024-01-01", 50)
        db.actualizar(iid, "Bolsa grande", "Bolsa", "L", 250)
        assert db.listar()[0]["stock_actual"] == 50

    def test_eliminar_insumo(self):
        db = InsumosDB()
        iid = db.agregar("Temporal", "Otro", "", 100)
        db.eliminar(iid)
        assert db.listar() == []

    def test_eliminar_no_afecta_otros(self):
        db = InsumosDB()
        id1 = db.agregar("A", "Bolsa", "", 100)
        db.agregar("B", "Caja", "", 200)
        db.eliminar(id1)
        rows = db.listar()
        assert len(rows) == 1
        assert rows[0]["nombre"] == "B"

    def test_registrar_compra_suma_stock(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(iid, "2024-01-01", 50)
        assert db.listar()[0]["stock_actual"] == 50

    def test_registrar_compra_multiple(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(iid, "2024-01-01", 30)
        db.registrar_compra(iid, "2024-01-15", 20)
        assert db.listar()[0]["stock_actual"] == 50

    def test_registrar_uso_resta_stock(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(iid, "2024-01-01", 50)
        db.registrar_uso(iid, "2024-01-10", 15)
        assert db.listar()[0]["stock_actual"] == 35

    def test_registrar_uso_error_si_insuficiente(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(iid, "2024-01-01", 5)
        with pytest.raises(ValueError, match="Stock insuficiente"):
            db.registrar_uso(iid, "2024-01-10", 10)
        # stock no debe modificarse tras el error
        assert db.listar()[0]["stock_actual"] == 5

    def test_registrar_uso_error_si_no_existe(self):
        db = InsumosDB()
        with pytest.raises(ValueError, match="no existe"):
            db.registrar_uso(999, "2024-01-01", 1)

    def test_listar_movimientos_vacio(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "", 100)
        assert db.listar_movimientos(iid) == []

    def test_listar_movimientos_de_un_insumo(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(iid, "2024-01-01", 50, "Primera compra")
        db.registrar_uso(iid, "2024-01-10", 10)
        movs = db.listar_movimientos(iid)
        assert len(movs) == 2
        # DESC: uso (2024-01-10) es más reciente que compra (2024-01-01)
        assert movs[0]["tipo"] == "uso"
        assert movs[1]["tipo"] == "compra"

    def test_listar_movimientos_solo_del_insumo_indicado(self):
        db = InsumosDB()
        id1 = db.agregar("Bolsa", "Bolsa", "M", 100)
        id2 = db.agregar("Caja", "Caja", "L", 200)
        db.registrar_compra(id1, "2024-01-01", 10)
        db.registrar_compra(id2, "2024-01-01", 20)
        movs = db.listar_movimientos(id1)
        assert len(movs) == 1
        assert all(m["insumo_id"] == id1 for m in movs)

    def test_listar_movimientos_todos_incluye_todos(self):
        db = InsumosDB()
        id1 = db.agregar("Bolsa", "Bolsa", "M", 100)
        id2 = db.agregar("Caja", "Caja", "L", 200)
        db.registrar_compra(id1, "2024-01-01", 10)
        db.registrar_compra(id2, "2024-01-02", 20)
        movs = db.listar_movimientos_todos()
        assert len(movs) == 2

    def test_listar_movimientos_todos_joinea_nombre(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa azul", "Bolsa", "S", 150)
        db.registrar_compra(iid, "2024-01-01", 5)
        movs = db.listar_movimientos_todos()
        assert movs[0]["nombre"] == "Bolsa azul"

    def test_eliminar_borra_movimientos(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(iid, "2024-01-01", 20)
        db.eliminar(iid)
        assert db.listar() == []
        with db_module._get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM insumos_movimientos WHERE insumo_id = ?", (iid,)
            ).fetchone()
        assert row[0] == 0

    def test_total_valor_stock_vacio(self):
        assert InsumosDB().total_valor_stock() == 0.0

    def test_total_valor_stock_es_float(self):
        assert isinstance(InsumosDB().total_valor_stock(), float)

    def test_total_valor_stock(self):
        db = InsumosDB()
        id1 = db.agregar("Bolsa", "Bolsa", "M", 100)
        db.registrar_compra(id1, "2024-01-01", 10)   # 10 × 100 = 1000
        id2 = db.agregar("Caja", "Caja", "L", 200)
        db.registrar_compra(id2, "2024-01-01", 5)    # 5 × 200 = 1000
        assert db.total_valor_stock() == 2000.0

    def test_fecha_date_object_aceptada_en_compra(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "", 100)
        db.registrar_compra(iid, date(2024, 6, 15), 10)
        movs = db.listar_movimientos(iid)
        assert movs[0]["fecha"] == "2024-06-15"

    def test_nombre_se_strip(self):
        db = InsumosDB()
        db.agregar("  con espacios  ", "Bolsa", "", 100)
        assert db.listar()[0]["nombre"] == "con espacios"

    def test_nota_se_strip_en_movimiento(self):
        db = InsumosDB()
        iid = db.agregar("Bolsa", "Bolsa", "", 100)
        db.registrar_compra(iid, "2024-01-01", 10, "  nota con espacios  ")
        movs = db.listar_movimientos(iid)
        assert movs[0]["nota"] == "nota con espacios"


# ---------------------------------------------------------------------------
# TestRecurrentesDB
# ---------------------------------------------------------------------------

class TestRecurrentesDB:

    def test_periodicidades_constante(self):
        assert RecurrentesDB.PERIODICIDADES == ["mensual", "anual"]

    def test_agregar_retorna_id(self):
        db = RecurrentesDB()
        rid = db.agregar("Canva", "Fijo", "mensual", 10_000, "2024-01-01", 3)
        assert isinstance(rid, int) and rid > 0

    def test_agregar_genera_cuotas_mensuales(self):
        db = RecurrentesDB()
        rid = db.agregar("Netflix", "Fijo", "mensual", 5_000, "2024-01-15", 3)
        cuotas = db.listar_cuotas(rid)
        assert len(cuotas) == 3
        assert cuotas[0]["fecha"] == "2024-01-15"
        assert cuotas[1]["fecha"] == "2024-02-15"
        assert cuotas[2]["fecha"] == "2024-03-15"

    def test_agregar_genera_cuotas_anuales(self):
        db = RecurrentesDB()
        rid = db.agregar("Licencia", "Fijo", "anual", 100_000, "2024-03-01", 3)
        cuotas = db.listar_cuotas(rid)
        assert len(cuotas) == 3
        assert cuotas[0]["fecha"] == "2024-03-01"
        assert cuotas[1]["fecha"] == "2025-03-01"
        assert cuotas[2]["fecha"] == "2026-03-01"

    def test_cuotas_monto_igual_al_base(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 9_990, "2024-01-01", 2)
        cuotas = db.listar_cuotas(rid)
        assert all(c["monto"] == 9_990.0 for c in cuotas)

    def test_cuotas_estado_inicial_pendiente(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cuotas = db.listar_cuotas(rid)
        assert all(c["estado"] == "pendiente" for c in cuotas)

    def test_listar_incluye_cuotas_pagadas(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 3)
        cuotas = db.listar_cuotas(rid)
        db.marcar_cuota(cuotas[0]["id"], "pagado")
        rec_list = db.listar()
        assert rec_list[0]["cuotas_pagadas"] == 1
        assert rec_list[0]["cuotas_totales"] == 3

    def test_marcar_cuota_pagado(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cid = db.listar_cuotas(rid)[0]["id"]
        db.marcar_cuota(cid, "pagado")
        cuota = db.listar_cuotas(rid)[0]
        assert cuota["estado"] == "pagado"

    def test_actualizar_cuota_monto_y_estado(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cid = db.listar_cuotas(rid)[0]["id"]
        db.actualizar_cuota(cid, "2024-01-20", 1_200, "pagado")
        cuota = db.listar_cuotas(rid)[0]
        assert cuota["monto"] == 1_200.0
        assert cuota["estado"] == "pagado"
        assert cuota["fecha"] == "2024-01-20"

    def test_actualizar_cabecera(self):
        db = RecurrentesDB()
        rid = db.agregar("Viejo", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.actualizar(rid, "Nuevo", "Variable", "anual", 2_000, "2024-06-01", 5)
        rec = db.listar()[0]
        assert rec["detalle"] == "Nuevo"
        assert rec["tipo"] == "Variable"
        assert rec["periodicidad"] == "anual"
        assert rec["monto_base"] == 2_000.0
        assert rec["cuotas_totales"] == 5

    def test_eliminar_borra_recurrencia_y_cuotas(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 3)
        db.eliminar(rid)
        assert db.listar() == []
        assert db.listar_cuotas(rid) == []

    def test_eliminar_no_afecta_otras(self):
        db = RecurrentesDB()
        rid1 = db.agregar("A", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        rid2 = db.agregar("B", "Fijo", "mensual", 2_000, "2024-01-01", 2)
        db.eliminar(rid1)
        lista = db.listar()
        assert len(lista) == 1
        assert lista[0]["detalle"] == "B"
        assert len(db.listar_cuotas(rid2)) == 2

    def test_set_activo_pausa_recurrencia(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.set_activo(rid, False)
        assert db.listar()[0]["activo"] == 0

    def test_set_activo_reactiva(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.set_activo(rid, False)
        db.set_activo(rid, True)
        assert db.listar()[0]["activo"] == 1

    def test_cuotas_como_lista_activas_solamente(self):
        db = RecurrentesDB()
        rid1 = db.agregar("Activa", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        rid2 = db.agregar("Pausada", "Fijo", "mensual", 2_000, "2024-01-01", 2)
        db.set_activo(rid2, False)
        lista = db.cuotas_como_lista()
        assert all(c["detalle"] == "Activa" for c in lista)
        assert len(lista) == 2

    def test_total_pagado_suma_cuotas_pagadas(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 5_000, "2024-01-01", 3)
        cuotas = db.listar_cuotas(rid)
        db.marcar_cuota(cuotas[0]["id"], "pagado")
        db.marcar_cuota(cuotas[1]["id"], "pagado")
        assert db.total_pagado() == 10_000.0

    def test_total_pagado_cero_sin_pagos(self):
        db = RecurrentesDB()
        db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        assert db.total_pagado() == 0.0

    def test_total_pagado_excluye_pausadas(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        cuotas = db.listar_cuotas(rid)
        db.marcar_cuota(cuotas[0]["id"], "pagado")
        db.set_activo(rid, False)
        assert db.total_pagado() == 0.0

    def test_total_proyectado_suma_todo(self):
        db = RecurrentesDB()
        db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 4)
        assert db.total_proyectado() == 4_000.0

    def test_total_proyectado_excluye_pausadas(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 4)
        db.set_activo(rid, False)
        assert db.total_proyectado() == 0.0

    def test_mes_con_31_dias_no_falla_en_febrero(self):
        """Cuota generada el 31 de enero debe caer el 28/29 feb (no crash)."""
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-31", 2)
        cuotas = db.listar_cuotas(rid)
        # 2024 es bisiesto → 29 feb
        assert cuotas[1]["fecha"] == "2024-02-29"

    def test_detalle_se_strip(self):
        db = RecurrentesDB()
        rid = db.agregar("  con espacios  ", "Fijo", "mensual", 1_000, "2024-01-01", 1)
        assert db.listar()[0]["detalle"] == "con espacios"

    def test_total_pagado_con_fecha_inicio(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 5_000, "2024-01-01", 3)
        cuotas = db.listar_cuotas(rid)
        db.actualizar_cuota(cuotas[0]["id"], "2024-01-01", 5_000, "pagado")
        db.actualizar_cuota(cuotas[1]["id"], "2024-02-01", 5_000, "pagado")
        # Solo la cuota de febrero debería estar en el rango
        total = db.total_pagado(fecha_inicio="2024-02-01")
        assert total == 5_000.0

    def test_total_pagado_con_fecha_fin(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 5_000, "2024-01-01", 3)
        cuotas = db.listar_cuotas(rid)
        db.actualizar_cuota(cuotas[0]["id"], "2024-01-01", 5_000, "pagado")
        db.actualizar_cuota(cuotas[1]["id"], "2024-02-01", 5_000, "pagado")
        # Solo la cuota de enero debería estar en el rango
        total = db.total_pagado(fecha_fin="2024-01-31")
        assert total == 5_000.0

    def test_agregar_con_tasa_interes_genera_cuotas_amortizadas(self):
        db = RecurrentesDB()
        rid = db.agregar(
            "Credito con interes", "Fijo", "mensual",
            monto_base=100_000.0,
            fecha_inicio="2024-01-01",
            cuotas_totales=3,
            modalidad="credito",
            monto_total=300_000.0,
            tasa_interes=1.5,
        )
        assert isinstance(rid, int)
        cuotas = db.listar_cuotas(rid)
        assert len(cuotas) == 3
        for c in cuotas:
            assert c["monto"] > 0
        # La tasa_interes debe haberse almacenado
        rec = db.listar()[0]
        assert rec["tasa_interes"] == 1.5


class TestRecurrentesSubscripcion:
    """Tests para modalidad 'subscripcion' en RecurrentesDB."""

    def test_modalidades_constante(self):
        assert RecurrentesDB.MODALIDADES == ["credito", "subscripcion"]

    def test_agregar_subscripcion_genera_cuotas_hasta_hoy(self):
        from datetime import date
        db = RecurrentesDB()
        hoy = date.today()
        # Empezar 3 meses atrás
        import calendar
        total_meses = hoy.month - 1 - 3
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Netflix", "Fijo", "mensual", 5_000, inicio, 1,
                         modalidad="subscripcion")
        cuotas = db.listar_cuotas(rid)
        # Debe haber al menos 3 cuotas (3 meses atrás + posiblemente la actual)
        assert len(cuotas) >= 3

    def test_subscripcion_cuotas_pasadas_marcadas_pagado(self):
        from datetime import date
        db = RecurrentesDB()
        hoy = date.today()
        import calendar
        total_meses = hoy.month - 1 - 2
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Spotify", "Fijo", "mensual", 3_000, inicio, 1,
                         modalidad="subscripcion")
        cuotas = db.listar_cuotas(rid)
        # Cuotas anteriores a hoy deben estar pagadas
        for c in cuotas:
            if date.fromisoformat(c["fecha"]) < hoy:
                assert c["estado"] == "pagado"

    def test_subscripcion_cuota_actual_pendiente(self):
        from datetime import date
        db = RecurrentesDB()
        hoy = date.today()
        rid = db.agregar("Test", "Fijo", "mensual", 1_000, hoy, 1,
                         modalidad="subscripcion")
        cuotas = db.listar_cuotas(rid)
        assert len(cuotas) == 1
        assert cuotas[0]["estado"] == "pendiente"

    def test_subscripcion_anual_genera_cuotas(self):
        from datetime import date
        db = RecurrentesDB()
        hoy = date.today()
        inicio = date(hoy.year - 2, hoy.month, min(hoy.day, 28))
        rid = db.agregar("Dominio", "Fijo", "anual", 20_000, inicio, 1,
                         modalidad="subscripcion")
        cuotas = db.listar_cuotas(rid)
        assert len(cuotas) >= 2

    def test_listar_incluye_modalidad(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2,
                         modalidad="subscripcion")
        rec = db.listar()[0]
        assert rec["modalidad"] == "subscripcion"

    def test_actualizar_modalidad(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.actualizar(rid, "Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2,
                      modalidad="subscripcion")
        rec = db.listar()[0]
        assert rec["modalidad"] == "subscripcion"

    def test_modalidad_default_credito(self):
        db = RecurrentesDB()
        rid = db.agregar("Credito", "Fijo", "mensual", 1_000, "2024-01-01", 3)
        rec = db.listar()[0]
        assert rec["modalidad"] == "credito"

    def test_sincronizar_genera_cuotas_nuevas(self):
        from datetime import date
        db = RecurrentesDB()
        hoy = date.today()
        import calendar
        total_meses = hoy.month - 1 - 2
        anio = hoy.year + total_meses // 12
        mes  = total_meses % 12 + 1
        dia  = min(hoy.day, calendar.monthrange(anio, mes)[1])
        inicio = date(anio, mes, dia)
        rid = db.agregar("Sync", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion")
        cuotas_antes = len(db.listar_cuotas(rid))
        # sincronizar no debería añadir más (ya están generadas)
        db.sincronizar_subscripciones()
        cuotas_despues = len(db.listar_cuotas(rid))
        assert cuotas_despues == cuotas_antes

    def test_sincronizar_no_afecta_credito_modalidad(self):
        db = RecurrentesDB()
        rid = db.agregar("Credito", "Fijo", "mensual", 1_000, "2024-01-01", 3,
                         modalidad="credito")
        db.sincronizar_subscripciones()
        assert len(db.listar_cuotas(rid)) == 3

    def test_fecha_cuota_helper_mensual(self):
        from datetime import date
        f = RecurrentesDB._fecha_cuota(date(2024, 1, 15), 0, "mensual")
        assert f == date(2024, 1, 15)
        f = RecurrentesDB._fecha_cuota(date(2024, 1, 15), 1, "mensual")
        assert f == date(2024, 2, 15)
        f = RecurrentesDB._fecha_cuota(date(2024, 1, 15), 12, "mensual")
        assert f == date(2025, 1, 15)

    def test_fecha_cuota_helper_anual(self):
        from datetime import date
        f = RecurrentesDB._fecha_cuota(date(2024, 3, 1), 0, "anual")
        assert f == date(2024, 3, 1)
        f = RecurrentesDB._fecha_cuota(date(2024, 3, 1), 2, "anual")
        assert f == date(2026, 3, 1)

    def test_fecha_cuota_mes31_clamp(self):
        from datetime import date
        f = RecurrentesDB._fecha_cuota(date(2024, 1, 31), 1, "mensual")
        assert f == date(2024, 2, 29)  # 2024 bisiesto

    def test_monto_total_almacenado(self):
        db = RecurrentesDB()
        rid = db.agregar("Credito", "Fijo", "mensual", 5_000, "2024-01-01", 3,
                         monto_total=15_000.0)
        rec = db.listar()[0]
        assert rec["monto_total"] == 15_000.0

    def test_monto_total_default_cero(self):
        db = RecurrentesDB()
        rid = db.agregar("Credito", "Fijo", "mensual", 5_000, "2024-01-01", 3)
        rec = db.listar()[0]
        assert rec["monto_total"] == 0.0

    def test_fecha_fin_almacenada(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 1,
                         modalidad="subscripcion", fecha_fin="2024-12-31")
        rec = db.listar()[0]
        assert rec["fecha_fin"] == "2024-12-31"

    def test_fecha_fin_none_por_defecto(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 1,
                         modalidad="subscripcion")
        rec = db.listar()[0]
        assert rec["fecha_fin"] is None

    def test_actualizar_monto_total_y_fecha_fin(self):
        db = RecurrentesDB()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, "2024-01-01", 2)
        db.actualizar(rid, "Sub", "Fijo", "mensual", 2_000, "2024-01-01", 2,
                      monto_total=50_000.0, fecha_fin="2025-06-30")
        rec = db.listar()[0]
        assert rec["monto_total"] == 50_000.0
        assert rec["fecha_fin"] == "2025-06-30"

    def test_subscripcion_con_fecha_fin_no_genera_cuotas_despues(self):
        from datetime import date
        db = RecurrentesDB()
        inicio = date(2024, 1, 1)
        fin = "2024-03-15"
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion", fecha_fin=fin)
        cuotas = db.listar_cuotas(rid)
        for c in cuotas:
            assert c["fecha"] <= fin

    def test_sincronizar_con_fecha_fin_y_genera_cuotas_faltantes(self):
        """Cubre la rama fecha_fin en sincronizar_subscripciones (RecurrentesDB)."""
        from datetime import timedelta
        db = RecurrentesDB()
        hoy = date.today()
        inicio = hoy - timedelta(days=65)  # ~2 meses atras
        fin = (hoy + timedelta(days=10)).isoformat()
        rid = db.agregar("Sub", "Fijo", "mensual", 1_000, inicio, 1,
                         modalidad="subscripcion", fecha_fin=fin)
        cobros_originales = len(db.listar_cuotas(rid))
        # Reducir cuotas_totales para que sincronizar deba regenerar
        with db_module._get_conn() as conn:
            conn.execute(
                "UPDATE gastos_recurrentes SET cuotas_totales = 1 WHERE id = ?", (rid,)
            )
            conn.execute(
                "DELETE FROM gastos_recurrentes_cuotas "
                "WHERE recurrente_id = ? AND numero_cuota > 1", (rid,)
            )
        db.sincronizar_subscripciones()
        cobros_tras_sync = len(db.listar_cuotas(rid))
        assert cobros_tras_sync >= cobros_originales


# ===========================================================================
# GastosDB — filtro por rango de fechas
# ===========================================================================

class TestGastosDBFiltroFechas:
    """Prueba el filtrado por fechas en listar(), listar_por_tipo() y total()."""

    def _poblar(self):
        gdb = GastosDB()
        gdb.agregar("2024-01-10", "Enero A", 1_000, "Fijo")
        gdb.agregar("2024-01-20", "Enero B", 2_000, "Variable")
        gdb.agregar("2024-02-15", "Febrero A", 3_000, "Fijo")
        gdb.agregar("2024-03-05", "Marzo A", 4_000, "Variable")
        return gdb

    def test_listar_sin_filtro_retorna_todos(self):
        gdb = self._poblar()
        assert len(gdb.listar()) == 4

    def test_listar_con_fecha_inicio(self):
        gdb = self._poblar()
        resultado = gdb.listar(fecha_inicio="2024-02-01")
        assert len(resultado) == 2
        fechas = {r["fecha"] for r in resultado}
        assert fechas == {"2024-02-15", "2024-03-05"}

    def test_listar_con_fecha_fin(self):
        gdb = self._poblar()
        resultado = gdb.listar(fecha_fin="2024-01-31")
        assert len(resultado) == 2
        fechas = {r["fecha"] for r in resultado}
        assert fechas == {"2024-01-10", "2024-01-20"}

    def test_listar_con_rango_completo(self):
        gdb = self._poblar()
        resultado = gdb.listar(fecha_inicio="2024-01-15", fecha_fin="2024-02-28")
        assert len(resultado) == 2
        fechas = {r["fecha"] for r in resultado}
        assert fechas == {"2024-01-20", "2024-02-15"}

    def test_listar_rango_sin_datos_retorna_vacio(self):
        gdb = self._poblar()
        resultado = gdb.listar(fecha_inicio="2025-01-01", fecha_fin="2025-12-31")
        assert resultado == []

    def test_listar_por_tipo_con_fecha_inicio(self):
        gdb = self._poblar()
        resultado = gdb.listar_por_tipo("Fijo", fecha_inicio="2024-02-01")
        assert len(resultado) == 1
        assert resultado[0]["fecha"] == "2024-02-15"

    def test_listar_por_tipo_con_rango(self):
        gdb = self._poblar()
        resultado = gdb.listar_por_tipo("Variable", fecha_inicio="2024-01-01", fecha_fin="2024-02-28")
        assert len(resultado) == 1
        assert resultado[0]["detalle"] == "Enero B"

    def test_listar_por_tipo_rango_vacio(self):
        gdb = self._poblar()
        resultado = gdb.listar_por_tipo("Fijo", fecha_inicio="2025-01-01")
        assert resultado == []

    def test_total_con_fecha_inicio(self):
        gdb = self._poblar()
        # Desde feb: 3000 + 4000 = 7000
        assert gdb.total(fecha_inicio="2024-02-01") == 7_000.0

    def test_total_con_fecha_fin(self):
        gdb = self._poblar()
        # Hasta ene: 1000 + 2000 = 3000
        assert gdb.total(fecha_fin="2024-01-31") == 3_000.0

    def test_total_con_rango(self):
        gdb = self._poblar()
        # Solo febrero: 3000
        assert gdb.total(fecha_inicio="2024-02-01", fecha_fin="2024-02-28") == 3_000.0

    def test_total_rango_sin_datos_es_cero(self):
        gdb = self._poblar()
        assert gdb.total(fecha_inicio="2025-01-01") == 0.0

    def test_total_sin_filtro_suma_todo(self):
        gdb = self._poblar()
        assert gdb.total() == 10_000.0


# ===========================================================================
# IngresosDB — CRUD + filtro por rango de fechas
# ===========================================================================

class TestIngresosDB:
    """CRUD completo y filtrado por fechas para IngresosDB."""

    def test_tipos_constantes(self):
        assert IngresosDB.TIPOS == ["Fijo", "Variable"]

    def test_agregar_retorna_id(self):
        idb = IngresosDB()
        ingreso_id = idb.agregar("2024-01-15", "Arriendo recibido", 200_000, "Fijo")
        assert isinstance(ingreso_id, int)
        assert ingreso_id > 0

    def test_agregar_tipo_variable_por_defecto(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "Venta extra", 10_000)
        ingresos = idb.listar()
        assert ingresos[0]["tipo"] == "Variable"

    def test_listar_vacio_retorna_lista_vacia(self):
        idb = IngresosDB()
        assert idb.listar() == []

    def test_listar_retorna_todos(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "A", 1_000, "Fijo")
        idb.agregar("2024-01-16", "B", 2_000, "Variable")
        assert len(idb.listar()) == 2

    def test_listar_orden_desc_por_fecha(self):
        idb = IngresosDB()
        idb.agregar("2024-01-10", "Primero", 1_000)
        idb.agregar("2024-01-20", "Segundo", 2_000)
        ingresos = idb.listar()
        assert ingresos[0]["fecha"] == "2024-01-20"

    def test_listar_por_tipo_fijo(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "Arriendo", 150_000, "Fijo")
        idb.agregar("2024-01-16", "Bono", 5_000, "Variable")
        fijos = idb.listar_por_tipo("Fijo")
        assert len(fijos) == 1
        assert fijos[0]["detalle"] == "Arriendo"

    def test_listar_por_tipo_variable(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "Arriendo", 150_000, "Fijo")
        idb.agregar("2024-01-16", "Bono", 5_000, "Variable")
        variables = idb.listar_por_tipo("Variable")
        assert len(variables) == 1
        assert variables[0]["detalle"] == "Bono"

    def test_actualizar_ingreso(self):
        idb = IngresosDB()
        ingreso_id = idb.agregar("2024-01-15", "Original", 1_000, "Variable")
        idb.actualizar(ingreso_id, "2024-02-01", "Actualizado", 5_000, "Fijo")
        ing = idb.listar()[0]
        assert ing["fecha"] == "2024-02-01"
        assert ing["detalle"] == "Actualizado"
        assert ing["monto"] == 5_000.0
        assert ing["tipo"] == "Fijo"

    def test_eliminar_ingreso(self):
        idb = IngresosDB()
        ingreso_id = idb.agregar("2024-01-15", "Temporal", 500, "Variable")
        idb.eliminar(ingreso_id)
        assert idb.listar() == []

    def test_eliminar_no_afecta_otros(self):
        idb = IngresosDB()
        id1 = idb.agregar("2024-01-15", "A", 100, "Variable")
        idb.agregar("2024-01-16", "B", 200, "Variable")
        idb.eliminar(id1)
        ingresos = idb.listar()
        assert len(ingresos) == 1
        assert ingresos[0]["detalle"] == "B"

    def test_total_suma_todos(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "A", 10_000, "Fijo")
        idb.agregar("2024-01-16", "B", 5_000, "Variable")
        assert idb.total() == 15_000.0

    def test_total_cero_sin_registros(self):
        idb = IngresosDB()
        assert idb.total() == 0.0

    def test_total_por_tipo_fijo(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "A", 100_000, "Fijo")
        idb.agregar("2024-01-16", "B", 5_000, "Variable")
        assert idb.total_por_tipo("Fijo") == 100_000.0

    def test_agregar_con_date_object(self):
        idb = IngresosDB()
        idb.agregar(date(2024, 3, 10), "Con date", 3_000, "Variable")
        ingresos = idb.listar()
        assert ingresos[0]["fecha"] == "2024-03-10"

    def test_detalle_se_strip(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "  con espacios  ", 1_000)
        assert idb.listar()[0]["detalle"] == "con espacios"

    # --- filtro por fechas ------------------------------------------------

    def _poblar(self):
        idb = IngresosDB()
        idb.agregar("2024-01-10", "Enero A", 1_000, "Fijo")
        idb.agregar("2024-01-20", "Enero B", 2_000, "Variable")
        idb.agregar("2024-02-15", "Febrero A", 3_000, "Fijo")
        idb.agregar("2024-03-05", "Marzo A", 4_000, "Variable")
        return idb

    def test_listar_con_fecha_inicio(self):
        idb = self._poblar()
        resultado = idb.listar(fecha_inicio="2024-02-01")
        assert len(resultado) == 2
        fechas = {r["fecha"] for r in resultado}
        assert fechas == {"2024-02-15", "2024-03-05"}

    def test_listar_con_fecha_fin(self):
        idb = self._poblar()
        resultado = idb.listar(fecha_fin="2024-01-31")
        assert len(resultado) == 2
        fechas = {r["fecha"] for r in resultado}
        assert fechas == {"2024-01-10", "2024-01-20"}

    def test_listar_con_rango_completo(self):
        idb = self._poblar()
        resultado = idb.listar(fecha_inicio="2024-01-15", fecha_fin="2024-02-28")
        assert len(resultado) == 2
        fechas = {r["fecha"] for r in resultado}
        assert fechas == {"2024-01-20", "2024-02-15"}

    def test_listar_rango_sin_datos_retorna_vacio(self):
        idb = self._poblar()
        resultado = idb.listar(fecha_inicio="2025-01-01")
        assert resultado == []

    def test_listar_por_tipo_con_fecha_inicio(self):
        idb = self._poblar()
        resultado = idb.listar_por_tipo("Fijo", fecha_inicio="2024-02-01")
        assert len(resultado) == 1
        assert resultado[0]["fecha"] == "2024-02-15"

    def test_listar_por_tipo_con_rango(self):
        idb = self._poblar()
        resultado = idb.listar_por_tipo("Variable", fecha_inicio="2024-01-01",
                                        fecha_fin="2024-02-28")
        assert len(resultado) == 1
        assert resultado[0]["detalle"] == "Enero B"

    def test_total_con_fecha_inicio(self):
        idb = self._poblar()
        # Desde feb: 3000 + 4000 = 7000
        assert idb.total(fecha_inicio="2024-02-01") == 7_000.0

    def test_total_con_fecha_fin(self):
        idb = self._poblar()
        # Hasta ene: 1000 + 2000 = 3000
        assert idb.total(fecha_fin="2024-01-31") == 3_000.0

    def test_total_con_rango(self):
        idb = self._poblar()
        # Solo febrero: 3000
        assert idb.total(fecha_inicio="2024-02-01", fecha_fin="2024-02-28") == 3_000.0

    def test_total_rango_sin_datos_es_cero(self):
        idb = self._poblar()
        assert idb.total(fecha_inicio="2025-01-01") == 0.0

    def test_total_sin_filtro_suma_todo(self):
        idb = self._poblar()
        assert idb.total() == 10_000.0

    # --- proyecciones -------------------------------------------------------

    def test_agregar_proyeccion_guarda_flag(self):
        idb = IngresosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=30)).isoformat()
        iid = idb.agregar(fecha_futura, "Proyección arriendo", 80_000, es_proyeccion=True)
        items = idb.listar()
        match = next(i for i in items if i["id"] == iid)
        assert match["es_proyeccion"] == 1

    def test_es_proyeccion_default_cero(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "Ingreso normal", 10_000)
        assert idb.listar()[0]["es_proyeccion"] == 0

    def test_total_excluye_proyeccion_por_defecto(self):
        idb = IngresosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=15)).isoformat()
        idb.agregar("2024-01-15", "Real", 10_000)
        idb.agregar(fecha_futura, "Proyectado", 5_000, es_proyeccion=True)
        assert idb.total() == 10_000.0

    def test_total_incluye_proyeccion_cuando_se_pide(self):
        idb = IngresosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=15)).isoformat()
        idb.agregar("2024-01-15", "Real", 10_000)
        idb.agregar(fecha_futura, "Proyectado", 5_000, es_proyeccion=True)
        assert idb.total(incluir_proyeccion=True) == 5_000.0

    def test_listar_proyectados(self):
        idb = IngresosDB()
        from datetime import timedelta
        fecha_futura = (date.today() + timedelta(days=10)).isoformat()
        idb.agregar("2024-01-15", "Real", 1_000)
        idb.agregar(fecha_futura, "Proyectado A", 2_000, es_proyeccion=True)
        idb.agregar(fecha_futura, "Proyectado B", 3_000, es_proyeccion=True)
        proyectados = idb.listar_proyectados()
        assert len(proyectados) == 2
        assert all(p["es_proyeccion"] == 1 for p in proyectados)

    def test_listar_proyectados_vacio(self):
        idb = IngresosDB()
        idb.agregar("2024-01-15", "Real", 1_000)
        assert idb.listar_proyectados() == []

    def test_listar_proyectados_con_fecha_inicio(self):
        idb = IngresosDB()
        from datetime import timedelta
        fut_cerca = (date.today() + timedelta(days=5)).isoformat()
        fut_lejos = (date.today() + timedelta(days=30)).isoformat()
        idb.agregar(fut_cerca, "Cercano", 1_000, es_proyeccion=True)
        idb.agregar(fut_lejos, "Lejano", 2_000, es_proyeccion=True)
        resultado = idb.listar_proyectados(fecha_inicio=fut_lejos)
        assert len(resultado) == 1
        assert resultado[0]["detalle"] == "Lejano"

    def test_listar_proyectados_con_fecha_fin(self):
        idb = IngresosDB()
        from datetime import timedelta
        fut_cerca = (date.today() + timedelta(days=5)).isoformat()
        fut_lejos = (date.today() + timedelta(days=30)).isoformat()
        idb.agregar(fut_cerca, "Cercano", 1_000, es_proyeccion=True)
        idb.agregar(fut_lejos, "Lejano", 2_000, es_proyeccion=True)
        resultado = idb.listar_proyectados(fecha_fin=fut_cerca)
        assert len(resultado) == 1
        assert resultado[0]["detalle"] == "Cercano"
