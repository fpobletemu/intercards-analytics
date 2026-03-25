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
        "url_id", "nombre", "categorias", "idioma",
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

    def test_idioma_mapea_a_valor_propiedad_1(self):
        assert COLUMNAS_EXPORTAR["idioma"] == "Valor de propiedad 1"


# ---------------------------------------------------------------------------
# COLUMNAS_EDITOR
# ---------------------------------------------------------------------------

class TestColumnasEditor:
    COLUMNAS_ESPERADAS = [
        "nombre", "idioma", "precio", "precio_promo", "costo",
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

    def test_es_lista(self):
        assert isinstance(COLUMNAS_EDITOR, list)

    def test_sku_al_final(self):
        """SKU aparece como última columna visible."""
        assert COLUMNAS_EDITOR[-1] == "sku"


# ---------------------------------------------------------------------------
# _GRUPOS_CAMPOS
# ---------------------------------------------------------------------------

class TestGruposCampos:
    def test_tiene_tres_grupos(self):
        assert len(_GRUPOS_CAMPOS) == 3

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
