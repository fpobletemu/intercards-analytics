"""
test_inventario_edits.py
========================
Pruebas unitarias para InventarioEditsDB (modules/database.py).

Cubre:
  - guardar: detección de cambios, solo celdas diferentes
  - aplicar: carga y aplicación de cambios, validación de tamaño CSV
  - limpiar, hay_cambios, cantidad_cambios
  - round-trip: editar → guardar → recargar → verificar
  - recálculo de stock_total
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

import modules.database as db_module
from modules.database import InventarioEditsDB, SnapshotDB


# ---------------------------------------------------------------------------
# Fixture: base de datos temporal aislada
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    tmp_db = tmp_path / "test_intercards.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()


@pytest.fixture
def df_original():
    return pd.DataFrame({
        "nombre": ["Pikachu", "Charizard", "Mewtwo"],
        "precio": [5000.0, 15000.0, 25000.0],
        "precio_promo": [0.0, 12000.0, 0.0],
        "costo": [2000.0, 8000.0, 12000.0],
        "stock_mirador": [5, 3, 0],
        "stock_centro": [2, 1, 4],
        "stock_total": [7, 4, 4],
        "sku": ["PKC-001", "CHA-002", "MEW-003"],
    })


class TestInventarioEditsDB:

    def test_hay_cambios_false_inicialmente(self):
        db = InventarioEditsDB()
        assert db.hay_cambios() is False

    def test_cantidad_cambios_cero_inicialmente(self):
        db = InventarioEditsDB()
        assert db.cantidad_cambios() == 0

    def test_guardar_detecta_cambios(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        n = db.guardar(df_original, df_edit)
        assert n == 1
        assert db.hay_cambios() is True

    def test_guardar_solo_celdas_diferentes(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        df_edit.at[1, "costo"] = 9000.0
        n = db.guardar(df_original, df_edit)
        assert n == 2
        assert db.cantidad_cambios() == 2

    def test_guardar_sin_cambios_guarda_cero(self, df_original):
        db = InventarioEditsDB()
        n = db.guardar(df_original, df_original.copy())
        assert n == 0
        assert db.hay_cambios() is False

    def test_aplicar_carga_cambios_guardados(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit)
        df_result = db.aplicar(df_original)
        assert df_result.at[0, "precio"] == 6000.0
        # Los demás no cambian
        assert df_result.at[1, "precio"] == 15000.0

    def test_aplicar_no_modifica_original(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit)
        original_val = df_original.at[0, "precio"]
        db.aplicar(df_original)
        assert df_original.at[0, "precio"] == original_val

    def test_aplicar_valida_tamano_csv(self, df_original):
        """Si el CSV cambió de tamaño, las ediciones se ignoran."""
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit)

        # Simular CSV con más filas
        df_bigger = pd.concat([df_original, df_original.iloc[[0]]], ignore_index=True)
        df_result = db.aplicar(df_bigger)
        # Ediciones ignoradas → precio sin cambio
        assert df_result.at[0, "precio"] == 5000.0

    def test_aplicar_recalcula_stock_total(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "stock_mirador"] = 10
        db.guardar(df_original, df_edit)
        df_result = db.aplicar(df_original)
        assert df_result.at[0, "stock_total"] == 12  # 10 + 2

    def test_limpiar_elimina_todo(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit)
        db.limpiar()
        assert db.hay_cambios() is False
        assert db.cantidad_cambios() == 0

    def test_round_trip_edit_save_reload(self, df_original):
        """Edit → save → reload → verify change persists."""
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[1, "nombre"] = "Charizard V"
        df_edit.at[2, "stock_centro"] = 10
        db.guardar(df_original, df_edit)

        # Simulate reload
        db2 = InventarioEditsDB()
        df_result = db2.aplicar(df_original)
        assert df_result.at[1, "nombre"] == "Charizard V"
        assert df_result.at[2, "stock_centro"] == 10
        assert df_result.at[2, "stock_total"] == 10  # 0 + 10

    def test_guardar_sobreescribe_anteriores(self, df_original):
        """Guardar nuevamente reemplaza ediciones anteriores."""
        db = InventarioEditsDB()

        df_edit1 = df_original.copy()
        df_edit1.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit1)
        assert db.cantidad_cambios() == 1

        df_edit2 = df_original.copy()
        df_edit2.at[1, "costo"] = 9000.0
        db.guardar(df_original, df_edit2)
        # Only the new change persists, previous one cleared
        assert db.cantidad_cambios() == 1
        df_result = db.aplicar(df_original)
        assert df_result.at[0, "precio"] == 5000.0  # reverted
        assert df_result.at[1, "costo"] == 9000.0   # new edit

    def test_columnas_no_editables_se_ignoran(self, df_original):
        """Columns not in _COLS_EDITABLES are not saved."""
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "stock_total"] = 999  # not in _COLS_EDITABLES
        n = db.guardar(df_original, df_edit)
        assert n == 0  # stock_total is NOT editable directly

    def test_aplicar_sin_ediciones_retorna_copia(self, df_original):
        db = InventarioEditsDB()
        df_result = db.aplicar(df_original)
        pd.testing.assert_frame_equal(df_result, df_original)

    def test_guardar_con_nan_iguales(self):
        """NaN == NaN should count as equal (no change detected)."""
        db = InventarioEditsDB()
        df = pd.DataFrame({
            "nombre": ["A"],
            "precio": [np.nan],
        })
        n = db.guardar(df, df.copy())
        assert n == 0


class TestInventarioEditsDBConSnapshot:
    """Pruebas de aislamiento de ediciones por snapshot_id."""

    def test_ediciones_aisladas_por_snapshot(self, df_original):
        """Ediciones de distintos snapshots no se mezclan."""
        db = InventarioEditsDB()
        df_edit1 = df_original.copy()
        df_edit1.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit1, snapshot_id=1)

        df_edit2 = df_original.copy()
        df_edit2.at[1, "precio"] = 99000.0
        db.guardar(df_original, df_edit2, snapshot_id=2)

        result1 = db.aplicar(df_original, snapshot_id=1)
        result2 = db.aplicar(df_original, snapshot_id=2)

        assert result1.at[0, "precio"] == 6000.0
        assert result1.at[1, "precio"] == 15000.0  # sin cambio en snap 1
        assert result2.at[1, "precio"] == 99000.0
        assert result2.at[0, "precio"] == 5000.0   # sin cambio en snap 2

    def test_limpiar_solo_afecta_snapshot(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit, snapshot_id=1)
        db.guardar(df_original, df_edit, snapshot_id=2)

        db.limpiar(snapshot_id=1)

        assert db.hay_cambios(1) is False
        assert db.hay_cambios(2) is True

    def test_cantidad_cambios_por_snapshot(self, df_original):
        db = InventarioEditsDB()
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_original, df_edit, snapshot_id=5)
        # snapshot_id=0 must be unaffected
        assert db.cantidad_cambios(5) == 1
        assert db.cantidad_cambios(0) == 0


class TestSnapshotDB:

    def test_crear_y_listar(self):
        db = SnapshotDB()
        sid = db.crear("Test snap", "/data/ventas.csv", "/data/inv.csv")
        assert isinstance(sid, int)
        snaps = db.listar()
        assert len(snaps) == 1
        assert snaps[0]["nombre"] == "Test snap"
        assert snaps[0]["ruta_ventas"] == "/data/ventas.csv"

    def test_obtener_snapshot(self):
        db = SnapshotDB()
        sid = db.crear("Mi snap", "/v.csv", "/i.csv")
        snap = db.obtener(sid)
        assert snap is not None
        assert snap["id"] == sid
        assert snap["nombre"] == "Mi snap"

    def test_obtener_inexistente(self):
        db = SnapshotDB()
        assert db.obtener(9999) is None

    def test_eliminar_snapshot(self, df_original):
        snap_db = SnapshotDB()
        edit_db = InventarioEditsDB()

        sid = snap_db.crear("Para borrar", "/v.csv", "/i.csv")
        df_edit = df_original.copy()
        df_edit.at[0, "precio"] = 6000.0
        edit_db.guardar(df_original, df_edit, snapshot_id=sid)

        snap_db.eliminar(sid)

        assert snap_db.obtener(sid) is None
        assert edit_db.cantidad_cambios(sid) == 0

    def test_listar_orden_descendente(self):
        db = SnapshotDB()
        id1 = db.crear("Primero", "/v1.csv", "/i1.csv")
        id2 = db.crear("Segundo", "/v2.csv", "/i2.csv")
        snaps = db.listar()
        assert snaps[0]["id"] == id2  # más reciente primero
        assert snaps[1]["id"] == id1
