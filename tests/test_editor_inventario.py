"""
test_editor_inventario.py
=========================
Pruebas unitarias para modules/editor_inventario.py

Cubre las funciones puras (sin interacción con Streamlit):
  - exportar_tiendanube : convierte DataFrame interno al formato Tiendanube
  - _aplicar_cambios    : propaga ediciones del editor al DataFrame completo
  - COLUMNAS_EXPORTAR   : mapeo interno ↔ nombre Tiendanube completo
  - COLUMNAS_EDITOR     : lista de columnas del editor
"""

import pandas as pd
import pytest

from modules.editor_inventario import (
    COLUMNAS_EDITOR,
    COLUMNAS_EXPORTAR,
    _GRUPOS_CAMPOS,
    _aplicar_cambios,
    _matches_categoria_niveles,
    _opciones_nivel,
    exportar_tiendanube,
)


# ---------------------------------------------------------------------------
# COLUMNAS_EXPORTAR
# ---------------------------------------------------------------------------

class TestColumnasExportar:
    COLUMNAS_CLAVE_INTERNAS = [
        "url_id", "nombre", "categorias", "prop1_valor",
        "precio", "precio_promo", "costo",
        "stock_mirador", "stock_centro",
        "sku",
    ]

    def test_columnas_clave_estan_mapeadas(self):
        for col in self.COLUMNAS_CLAVE_INTERNAS:
            assert col in COLUMNAS_EXPORTAR, f"Falta mapeo para: {col}"

    def test_nombres_tiendanube_son_strings(self):
        for interno, tn in COLUMNAS_EXPORTAR.items():
            assert isinstance(tn, str), f"Nombre Tiendanube no es str: {tn!r}"

    def test_url_id_mapea_a_identificador(self):
        assert COLUMNAS_EXPORTAR["url_id"] == "Identificador de URL"

    def test_nombre_mapea_a_nombre(self):
        assert COLUMNAS_EXPORTAR["nombre"] == "Nombre"

    def test_prop1_valor_mapea_a_valor_propiedad_1(self):
        assert COLUMNAS_EXPORTAR["prop1_valor"] == "Valor de propiedad 1"


# ---------------------------------------------------------------------------
# COLUMNAS_EDITOR
# ---------------------------------------------------------------------------

class TestColumnasEditor:
    COLUMNAS_ESPERADAS = [
        "nombre", "prop1_valor", "precio", "precio_promo", "costo",
        "stock_mirador", "stock_centro", "stock_total", "sku", "categorias",
    ]
    COLUMNAS_DIMENSIONES = ["peso_kg", "alto_cm", "ancho_cm", "profundidad_cm"]

    def test_columnas_obligatorias_presentes(self):
        for col in self.COLUMNAS_ESPERADAS:
            assert col in COLUMNAS_EDITOR, f"Falta columna del editor: {col}"

    def test_columnas_dimensiones_presentes(self):
        """Las columnas de dimensiones físicas deben estar en el editor."""
        for col in self.COLUMNAS_DIMENSIONES:
            assert col in COLUMNAS_EDITOR, f"Falta columna de dimensión: {col}"

    def test_sku_al_final(self):
        """SKU aparece como última columna visible."""
        assert COLUMNAS_EDITOR[-1] == "sku"


# ---------------------------------------------------------------------------
# _GRUPOS_CAMPOS
# ---------------------------------------------------------------------------

class TestGruposCampos:
    def test_tiene_tres_grupos(self):
        assert len(_GRUPOS_CAMPOS) == 5

    def test_grupo_precios_existe(self):
        assert "💰 Precios" in _GRUPOS_CAMPOS

    def test_grupo_stock_existe(self):
        assert "📦 Stock" in _GRUPOS_CAMPOS

    def test_grupo_dimensiones_existe(self):
        assert "📐 Dimensiones / Peso" in _GRUPOS_CAMPOS

    def test_grupo_precios_contiene_campos_esperados(self):
        campos = _GRUPOS_CAMPOS["💰 Precios"]
        assert "precio" in campos
        assert "precio_promo" in campos
        assert "costo" in campos

    def test_grupo_stock_contiene_campos_esperados(self):
        campos = _GRUPOS_CAMPOS["📦 Stock"]
        assert "stock_mirador" in campos
        assert "stock_centro" in campos

    def test_grupo_dimensiones_contiene_campos_esperados(self):
        campos = _GRUPOS_CAMPOS["📐 Dimensiones / Peso"]
        assert "peso_kg" in campos
        assert "alto_cm" in campos
        assert "ancho_cm" in campos
        assert "profundidad_cm" in campos

    def test_todos_los_valores_son_strings(self):
        """Las etiquetas de cada campo deben ser strings."""
        for grupo, campos in _GRUPOS_CAMPOS.items():
            for campo, etiqueta in campos.items():
                assert isinstance(etiqueta, str), (
                    f"Etiqueta no es str: _GRUPOS_CAMPOS[{grupo!r}][{campo!r}] = {etiqueta!r}"
                )

    def test_campos_de_grupos_estan_en_columnas_editor(self):
        """Cada campo de los grupos debe existir en COLUMNAS_EDITOR (excepto stock_total)."""
        excluidos = {"stock_total"}  # calculado automáticamente
        for grupo, campos in _GRUPOS_CAMPOS.items():
            for campo in campos:
                assert campo in COLUMNAS_EDITOR or campo in excluidos, (
                    f"{campo!r} de grupo {grupo!r} no está en COLUMNAS_EDITOR"
                )


# ---------------------------------------------------------------------------
# exportar_tiendanube
# ---------------------------------------------------------------------------

class TestExportarTiendanube:
    def test_devuelve_dataframe(self, df_inventario):
        df_exp = exportar_tiendanube(df_inventario)
        assert isinstance(df_exp, pd.DataFrame)

    def test_columnas_son_nombres_tiendanube(self, df_inventario):
        df_exp = exportar_tiendanube(df_inventario)
        nombres_tn = list(COLUMNAS_EXPORTAR.values())
        # Todas las columnas del resultado deben ser nombres Tiendanube
        for col in df_exp.columns:
            assert col in nombres_tn, f"Columna inesperada: {col!r}"

    def test_mismas_filas_que_inventario(self, df_inventario):
        df_exp = exportar_tiendanube(df_inventario)
        assert len(df_exp) == len(df_inventario)

    def test_primera_variante_tiene_url_id(self, df_inventario):
        """La primera fila de cada producto conserva su url_id."""
        df_exp = exportar_tiendanube(df_inventario)
        # Índice 0 = primera variante de Pokemon A → debe tener url_id
        assert df_exp.iloc[0]["Identificador de URL"] == "pa"

    def test_segunda_variante_url_id_en_blanco(self, df_inventario):
        """La segunda variante del mismo producto deja url_id en blanco."""
        df_exp = exportar_tiendanube(df_inventario)
        # Índice 1 = segunda variante de Pokemon A (ESP) → url_id vacío
        assert df_exp.iloc[1]["Identificador de URL"] == ""

    def test_segunda_variante_nombre_en_blanco(self, df_inventario):
        """La segunda variante deja 'Nombre' en blanco."""
        df_exp = exportar_tiendanube(df_inventario)
        assert df_exp.iloc[1]["Nombre"] == ""

    def test_primera_variante_tiene_nombre(self, df_inventario):
        df_exp = exportar_tiendanube(df_inventario)
        assert df_exp.iloc[0]["Nombre"] == "Pokemon A"

    def test_tercer_producto_tiene_url_id_y_nombre(self, df_inventario):
        """Pokemon B es un producto nuevo en índice 2, debe tener url_id y nombre."""
        df_exp = exportar_tiendanube(df_inventario)
        assert df_exp.iloc[2]["Identificador de URL"] == "pb"
        assert df_exp.iloc[2]["Nombre"] == "Pokemon B"

    def test_precios_como_string_decimal(self, df_inventario):
        """Los precios deben exportarse como string con punto decimal."""
        df_exp = exportar_tiendanube(df_inventario)
        precio_str = df_exp.iloc[0]["Precio"]
        assert isinstance(precio_str, str)
        # Debe estar en formato decimal con punto (ej: "10000.00")
        assert "." in precio_str

    def test_precio_cero_stock_no_invalida_export(self, df_inventario):
        """Producto sin precio_promo (None) no debe causar error."""
        df_exp = exportar_tiendanube(df_inventario)
        # Pokemon B no tiene precio_promo, debe exportarse como vacío
        precio_promo_pb = df_exp.iloc[2]["Precio promocional"]
        assert precio_promo_pb == "" or precio_promo_pb == "0.00"


# ---------------------------------------------------------------------------
# _aplicar_cambios
# ---------------------------------------------------------------------------

class TestAplicarCambios:
    def test_actualiza_precio(self, df_inventario):
        """Cambio de precio en una fila filtrada se propaga al df completo."""
        indices = df_inventario.index[:2]  # Primeras 2 filas (Pokemon A)
        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()
        df_filtrado_editado["precio"] = 12000.0  # Nuevo precio

        df_resultado = _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert (df_resultado.loc[indices, "precio"] == 12000.0).all()

    def test_no_modifica_filas_fuera_del_filtro(self, df_inventario):
        """Las filas fuera del filtro no cambian."""
        indices = df_inventario.index[:1]  # Solo primera fila
        precio_original_fila2 = df_inventario.loc[1, "precio"]

        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()
        df_filtrado_editado["precio"] = 99999.0

        df_resultado = _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert df_resultado.loc[1, "precio"] == precio_original_fila2

    def test_recalcula_stock_total(self, df_inventario):
        """Tras aplicar cambios, stock_total = stock_mirador + stock_centro."""
        indices = df_inventario.index[:1]
        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()
        df_filtrado_editado["stock_mirador"] = 10
        df_filtrado_editado["stock_centro"] = 5

        df_resultado = _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert df_resultado.loc[0, "stock_total"] == 15

    def test_devuelve_dataframe_con_mismo_indice(self, df_inventario):
        """El DataFrame resultado conserva el índice original."""
        indices = df_inventario.index[:1]
        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()

        df_resultado = _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert list(df_resultado.index) == list(df_inventario.index)

    def test_no_modifica_dataframe_original(self, df_inventario):
        """_aplicar_cambios no debe mutar el DataFrame original."""
        precio_orig = df_inventario.loc[0, "precio"]
        indices = df_inventario.index[:1]
        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()
        df_filtrado_editado["precio"] = 99999.0

        _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert df_inventario.loc[0, "precio"] == precio_orig

    def test_actualiza_dimensiones(self, df_inventario):
        """Los cambios en columnas de dimensiones se propagan correctamente."""
        indices = df_inventario.index[:2]
        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()
        df_filtrado_editado["peso_kg"] = 0.250
        df_filtrado_editado["alto_cm"] = 15.0

        df_resultado = _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert (df_resultado.loc[indices, "peso_kg"] == 0.250).all()
        assert (df_resultado.loc[indices, "alto_cm"] == 15.0).all()

    def test_dimensiones_fuera_filtro_no_cambian(self, df_inventario):
        """Filas fuera del índice filtrado no son afectadas por cambios de dimensión."""
        peso_orig_fila2 = df_inventario.loc[2, "peso_kg"]
        indices = df_inventario.index[:1]
        df_filtrado_editado = df_inventario.loc[indices, COLUMNAS_EDITOR[:-1]].copy()
        df_filtrado_editado["peso_kg"] = 9.999

        df_resultado = _aplicar_cambios(df_inventario, indices, df_filtrado_editado)
        assert df_resultado.loc[2, "peso_kg"] == peso_orig_fila2


# ---------------------------------------------------------------------------
# _opciones_nivel
# ---------------------------------------------------------------------------

@pytest.fixture
def df_cats_multinivel():
    """DataFrame con categorías de 2 y 3 niveles, incluyendo múltiples rutas."""
    return pd.DataFrame({
        "categorias": [
            "TCG > Pokemon > Inglés",
            "TCG > Pokemon > Español",
            "TCG > Pokemon > Inglés",      # duplicado intencional
            "Sellados > Español",           # solo 2 niveles
            "TCG > Magic > Inglés, Sellados > Inglés",  # múltiples rutas
            None,                           # NaN
        ]
    })


class TestOpcionesNivel:
    def test_nivel1_retorna_raices_unicas(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 0, [])
        assert result == ["Sellados", "TCG"]

    def test_nivel1_no_duplica(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 0, [])
        assert len(result) == len(set(result))

    def test_nivel2_filtrado_por_tcg(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 1, ["TCG"])
        assert "Pokemon" in result
        assert "Magic" in result
        assert "Español" not in result   # es nivel2 bajo Sellados

    def test_nivel2_filtrado_por_sellados(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 1, ["Sellados"])
        assert "Español" in result
        assert "Inglés" in result

    def test_nivel3_filtrado_por_tcg_pokemon(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 2, ["TCG", "Pokemon"])
        assert "Inglés" in result
        assert "Español" in result
        assert "Magic" not in result

    def test_nivel3_vacio_cuando_ruta_sin_tercer_nivel(self):
        df = pd.DataFrame({"categorias": ["Sellados > Español"]})
        result = _opciones_nivel(df, 2, ["Sellados", "Español"])
        assert result == []

    def test_prefijo_inexistente_retorna_vacio(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 1, ["NoExiste"])
        assert result == []

    def test_maneja_nan_sin_error(self):
        df = pd.DataFrame({"categorias": [None, float("nan"), "TCG > Pokemon"]})
        result = _opciones_nivel(df, 0, [])
        assert result == ["TCG"]

    def test_retorna_lista_ordenada(self, df_cats_multinivel):
        result = _opciones_nivel(df_cats_multinivel, 0, [])
        assert result == sorted(result)


# ---------------------------------------------------------------------------
# _matches_categoria_niveles
# ---------------------------------------------------------------------------

class TestMatchsCategoriaNiveles:
    def test_niv1_coincide(self):
        assert _matches_categoria_niveles("TCG > Pokemon > Inglés", ["TCG"]) is True

    def test_niv1_no_coincide(self):
        assert _matches_categoria_niveles("TCG > Pokemon > Inglés", ["Sellados"]) is False

    def test_niv1_niv2_coinciden(self):
        assert _matches_categoria_niveles("TCG > Pokemon > Inglés", ["TCG", "Pokemon"]) is True

    def test_niv1_niv2_niv3_coinciden(self):
        assert _matches_categoria_niveles("TCG > Pokemon > Inglés", ["TCG", "Pokemon", "Inglés"]) is True

    def test_niv3_no_coincide(self):
        assert _matches_categoria_niveles("TCG > Pokemon > Inglés", ["TCG", "Pokemon", "Español"]) is False

    def test_multi_ruta_alguna_coincide(self):
        cats = "Sellados > Español, TCG > Pokemon > Inglés"
        assert _matches_categoria_niveles(cats, ["TCG"]) is True

    def test_multi_ruta_ninguna_coincide(self):
        cats = "Sellados > Español, TCG > Pokemon"
        assert _matches_categoria_niveles(cats, ["NoExiste"]) is False

    def test_niveles_vacios_retorna_true(self):
        assert _matches_categoria_niveles("TCG > Pokemon", []) is True

    def test_cats_vacio_con_niveles_retorna_false(self):
        assert _matches_categoria_niveles("", ["TCG"]) is False

    def test_ruta_corta_no_coincide_si_pide_nivel_inexistente(self):
        # Path de 2 niveles no satisface filtro de 3 niveles
        assert _matches_categoria_niveles("TCG > Pokemon", ["TCG", "Pokemon", "Inglés"]) is False

    def test_niv2_no_coincide_ruta_correcta_niv1(self):
        assert _matches_categoria_niveles("TCG > Magic > Inglés", ["TCG", "Pokemon"]) is False


# ===========================================================================
# InventarioEditsDB — persistencia de ediciones en SQLite
# ===========================================================================

import numpy as np
import modules.database as db_module
from modules.database import InventarioEditsDB, SnapshotDB


@pytest.fixture
def db_temporal(tmp_path, monkeypatch):
    """BD temporal aislada para tests de InventarioEditsDB y SnapshotDB."""
    tmp_db = tmp_path / "test_intercards.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()


@pytest.fixture
def df_edits():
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


@pytest.mark.usefixtures("db_temporal")
class TestInventarioEditsDB:

    def test_hay_cambios_false_inicialmente(self):
        db = InventarioEditsDB()
        assert db.hay_cambios() is False

    def test_cantidad_cambios_cero_inicialmente(self):
        db = InventarioEditsDB()
        assert db.cantidad_cambios() == 0

    def test_guardar_detecta_cambios(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        n = db.guardar(df_edits, df_edit)
        assert n == 1
        assert db.hay_cambios() is True

    def test_guardar_solo_celdas_diferentes(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        df_edit.at[1, "costo"] = 9000.0
        n = db.guardar(df_edits, df_edit)
        assert n == 2
        assert db.cantidad_cambios() == 2

    def test_guardar_sin_cambios_guarda_cero(self, df_edits):
        db = InventarioEditsDB()
        n = db.guardar(df_edits, df_edits.copy())
        assert n == 0
        assert db.hay_cambios() is False

    def test_aplicar_carga_cambios_guardados(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit)
        df_result = db.aplicar(df_edits)
        assert df_result.at[0, "precio"] == 6000.0
        assert df_result.at[1, "precio"] == 15000.0

    def test_aplicar_no_modifica_original(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit)
        original_val = df_edits.at[0, "precio"]
        db.aplicar(df_edits)
        assert df_edits.at[0, "precio"] == original_val

    def test_aplicar_valida_tamano_csv(self, df_edits):
        """Si el CSV cambió de tamaño, las ediciones se ignoran."""
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit)
        df_bigger = pd.concat([df_edits, df_edits.iloc[[0]]], ignore_index=True)
        df_result = db.aplicar(df_bigger)
        assert df_result.at[0, "precio"] == 5000.0

    def test_aplicar_recalcula_stock_total(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "stock_mirador"] = 10
        db.guardar(df_edits, df_edit)
        df_result = db.aplicar(df_edits)
        assert df_result.at[0, "stock_total"] == 12  # 10 + 2

    def test_limpiar_elimina_todo(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit)
        db.limpiar()
        assert db.hay_cambios() is False
        assert db.cantidad_cambios() == 0

    def test_round_trip_edit_save_reload(self, df_edits):
        """Edit → save → reload → verify change persists."""
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[1, "nombre"] = "Charizard V"
        df_edit.at[2, "stock_centro"] = 10
        db.guardar(df_edits, df_edit)
        db2 = InventarioEditsDB()
        df_result = db2.aplicar(df_edits)
        assert df_result.at[1, "nombre"] == "Charizard V"
        assert df_result.at[2, "stock_centro"] == 10
        assert df_result.at[2, "stock_total"] == 10  # 0 + 10

    def test_guardar_sobreescribe_anteriores(self, df_edits):
        """Guardar nuevamente reemplaza ediciones anteriores."""
        db = InventarioEditsDB()
        df_edit1 = df_edits.copy()
        df_edit1.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit1)
        df_edit2 = df_edits.copy()
        df_edit2.at[1, "costo"] = 9000.0
        db.guardar(df_edits, df_edit2)
        assert db.cantidad_cambios() == 1
        df_result = db.aplicar(df_edits)
        assert df_result.at[0, "precio"] == 5000.0  # revertido
        assert df_result.at[1, "costo"] == 9000.0   # nueva edición

    def test_columnas_no_editables_se_ignoran(self, df_edits):
        """Columns not in _COLS_EDITABLES are not saved."""
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "stock_total"] = 999
        n = db.guardar(df_edits, df_edit)
        assert n == 0

    def test_aplicar_sin_ediciones_retorna_copia(self, df_edits):
        db = InventarioEditsDB()
        df_result = db.aplicar(df_edits)
        pd.testing.assert_frame_equal(df_result, df_edits)

    def test_guardar_con_nan_iguales(self):
        """NaN == NaN should count as equal (no change detected)."""
        db = InventarioEditsDB()
        df = pd.DataFrame({"nombre": ["A"], "precio": [np.nan]})
        n = db.guardar(df, df.copy())
        assert n == 0

    def test_aplicar_ignora_edit_con_fila_fuera_de_rango(self, df_edits):
        """Ediciones con idx >= len(df) deben ignorarse silenciosamente."""
        db = InventarioEditsDB()
        db.guardar(df_edits, df_edits.copy())
        with db_module._get_conn() as conn:
            conn.execute(
                "INSERT INTO inventario_edits (snapshot_id, fila, columna, valor) "
                "VALUES (0, 999, 'precio', '99999')"
            )
        db.aplicar(df_edits)  # must not raise

    def test_ediciones_aisladas_por_snapshot(self, df_edits):
        """Ediciones de distintos snapshots no se mezclan."""
        db = InventarioEditsDB()
        df_edit1 = df_edits.copy()
        df_edit1.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit1, snapshot_id=1)
        df_edit2 = df_edits.copy()
        df_edit2.at[1, "precio"] = 99000.0
        db.guardar(df_edits, df_edit2, snapshot_id=2)
        result1 = db.aplicar(df_edits, snapshot_id=1)
        result2 = db.aplicar(df_edits, snapshot_id=2)
        assert result1.at[0, "precio"] == 6000.0
        assert result1.at[1, "precio"] == 15000.0
        assert result2.at[1, "precio"] == 99000.0
        assert result2.at[0, "precio"] == 5000.0

    def test_limpiar_solo_afecta_snapshot(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit, snapshot_id=1)
        db.guardar(df_edits, df_edit, snapshot_id=2)
        db.limpiar(snapshot_id=1)
        assert db.hay_cambios(1) is False
        assert db.hay_cambios(2) is True

    def test_cantidad_cambios_por_snapshot(self, df_edits):
        db = InventarioEditsDB()
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        db.guardar(df_edits, df_edit, snapshot_id=5)
        assert db.cantidad_cambios(5) == 1
        assert db.cantidad_cambios(0) == 0


@pytest.mark.usefixtures("db_temporal")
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

    def test_eliminar_snapshot(self, df_edits):
        snap_db = SnapshotDB()
        edit_db = InventarioEditsDB()
        sid = snap_db.crear("Para borrar", "/v.csv", "/i.csv")
        df_edit = df_edits.copy()
        df_edit.at[0, "precio"] = 6000.0
        edit_db.guardar(df_edits, df_edit, snapshot_id=sid)
        snap_db.eliminar(sid)
        assert snap_db.obtener(sid) is None
        assert edit_db.cantidad_cambios(sid) == 0

    def test_listar_orden_descendente(self):
        db = SnapshotDB()
        id1 = db.crear("Primero", "/v1.csv", "/i1.csv")
        id2 = db.crear("Segundo", "/v2.csv", "/i2.csv")
        snaps = db.listar()
        assert snaps[0]["id"] == id2
        assert snaps[1]["id"] == id1
