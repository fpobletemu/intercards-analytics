"""
test_conteo_stock.py
====================
Tests para el módulo de conteo físico de stock.
"""

import pandas as pd
import pytest

from modules.conteo_stock import (
    _build_key,
    _detectar_variantes,
    comparar_conteo,
    generar_plantilla,
    parsear_conteo,
    sugerir_nombre,
    validar_matching,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def df_inventario():
    """DataFrame de inventario sintético con 4 variantes."""
    return pd.DataFrame({
        "nombre":         ["Pokemon A", "Pokemon A", "Pokemon B", "Pokemon C"],
        "prop1_valor":     ["EN",        "ESP",       "EN",        "ESP"],
        "stock_mirador":  [5,           2,           0,           1],
        "stock_centro":   [3,           1,           0,           2],
        "stock_total":    [8,           3,           0,           3],
        "precio":         [10000.0,     10000.0,     15000.0,     20000.0],
        "costo":          [5000.0,      5000.0,      8000.0,      10000.0],
        "url_id":         ["pa",        "pa",        "pb",        "pc"],
        "sku":            ["PA-EN",     "PA-ESP",    "PB-EN",     "PC-ESP"],
    })


@pytest.fixture
def df_conteo_base():
    """DataFrame de conteo con diferencias conocidas."""
    return pd.DataFrame({
        "nombre":          ["Pokemon A", "Pokemon A", "Pokemon B"],
        "prop1_valor":      ["EN",        "ESP",       "EN"],
        "conteo_mirador":  [4,           2,           1],
        "conteo_centro":   [3,           0,           0],
    })


# ---------------------------------------------------------------------------
# Tests: generar_plantilla
# ---------------------------------------------------------------------------

class TestGenerarPlantilla:
    def test_columnas_correctas(self, df_inventario):
        p = generar_plantilla(df_inventario)
        assert list(p.columns) == ["nombre", "prop1_valor", "conteo_mirador", "conteo_centro"]

    def test_filas_coinciden_con_inventario(self, df_inventario):
        p = generar_plantilla(df_inventario)
        assert len(p) == len(df_inventario)

    def test_conteos_vacios(self, df_inventario):
        p = generar_plantilla(df_inventario)
        assert (p["conteo_mirador"] == "").all()
        assert (p["conteo_centro"] == "").all()

    def test_nombres_preservados(self, df_inventario):
        p = generar_plantilla(df_inventario)
        assert list(p["nombre"]) == list(df_inventario["nombre"])
        assert list(p["prop1_valor"]) == list(df_inventario["prop1_valor"])


# ---------------------------------------------------------------------------
# Tests: parsear_conteo
# ---------------------------------------------------------------------------

class TestParsearConteo:
    def test_csv_punto_y_coma(self):
        csv = b"nombre;prop1_valor;conteo_mirador;conteo_centro\nProd A;EN;5;3\n"
        df = parsear_conteo(csv)
        assert len(df) == 1
        assert df.iloc[0]["nombre"] == "Prod A"
        assert df.iloc[0]["conteo_mirador"] == 5

    def test_csv_coma(self):
        csv = b"nombre,prop1_valor,conteo_mirador,conteo_centro\nProd A,EN,5,3\n"
        df = parsear_conteo(csv)
        assert len(df) == 1
        assert df.iloc[0]["conteo_mirador"] == 5

    def test_columna_faltante_nombre(self):
        csv = b"producto;idioma;conteo_mirador;conteo_centro\nA;EN;1;2\n"
        with pytest.raises(ValueError, match="nombre"):
            parsear_conteo(csv)

    def test_columna_faltante_prop1_no_falla(self):
        csv = b"nombre;lang;conteo_mirador;conteo_centro\nA;EN;1;2\n"
        df = parsear_conteo(csv)
        assert len(df) == 1
        assert "prop1_valor" not in df.columns

    def test_conteo_sin_columnas_opcionales(self):
        csv = b"nombre;prop1_valor\nProd A;EN\n"
        df = parsear_conteo(csv)
        assert pd.isna(df.iloc[0]["conteo_mirador"])
        assert pd.isna(df.iloc[0]["conteo_centro"])

    def test_encoding_latin1(self):
        csv = "nombre;prop1_valor;conteo_mirador;conteo_centro\nPokémon A;EN;5;3\n".encode("latin-1")
        df = parsear_conteo(csv)
        assert df.iloc[0]["nombre"] == "Pokémon A"

    def test_encoding_utf8_bom(self):
        csv = b"\xef\xbb\xbfnombre;prop1_valor;conteo_mirador;conteo_centro\nProd A;EN;5;3\n"
        df = parsear_conteo(csv)
        assert "nombre" in df.columns

    def test_conteo_vacio_es_nan(self):
        csv = b"nombre;prop1_valor;conteo_mirador;conteo_centro\nProd A;EN;;3\n"
        df = parsear_conteo(csv)
        assert pd.isna(df.iloc[0]["conteo_mirador"])
        assert df.iloc[0]["conteo_centro"] == 3

    def test_espacios_en_nombres_normalizados(self):
        csv = b"nombre;prop1_valor;conteo_mirador;conteo_centro\n  Prod A  ; EN ;5;3\n"
        df = parsear_conteo(csv)
        assert df.iloc[0]["nombre"] == "Prod A"
        assert df.iloc[0]["prop1_valor"] == "EN"


# ---------------------------------------------------------------------------
# Tests: comparar_conteo
# ---------------------------------------------------------------------------

class TestCompararConteo:
    def test_filas_matched(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        assert len(comp) == 3  # 3 productos del conteo matchean

    def test_diferencias_calculadas(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        # Pokemon A EN: mirador 5->4 = -1, centro 3->3 = 0
        pa_en = comp[comp["prop1_valor"] == "EN"].iloc[0]
        assert pa_en["dif_mirador"] == -1
        assert pa_en["dif_centro"] == 0
        assert pa_en["dif_total"] == -1

    def test_stock_faltante(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        # Pokemon A ESP: mirador 2->2 = 0, centro 1->0 = -1
        pa_esp = comp[(comp["nombre"] == "Pokemon A") & (comp["prop1_valor"] == "ESP")].iloc[0]
        assert pa_esp["dif_centro"] == -1

    def test_stock_sobrante(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        # Pokemon B EN: mirador 0->1 = +1, centro 0->0 = 0
        pb = comp[comp["nombre"] == "Pokemon B"].iloc[0]
        assert pb["dif_mirador"] == 1
        assert pb["dif_total"] == 1

    def test_sin_match_devuelve_vacio(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Producto Inexistente"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [5],
            "conteo_centro": [3],
        })
        comp = comparar_conteo(df_inventario, conteo)
        assert comp.empty

    def test_match_case_insensitive(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["pokemon a"],
            "prop1_valor": ["en"],
            "conteo_mirador": [10],
            "conteo_centro": [5],
        })
        comp = comparar_conteo(df_inventario, conteo)
        assert len(comp) == 1
        assert comp.iloc[0]["conteo_mirador"] == 10

    def test_columnas_resultado(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        esperadas = [
            "nombre", "prop1_valor", "stock_mirador", "stock_centro", "stock_total",
            "conteo_mirador", "conteo_centro", "conteo_total",
            "dif_mirador", "dif_centro", "dif_total", "idx_inv",
        ]
        assert list(comp.columns) == esperadas

    def test_idx_inv_apunta_al_df_original(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        for _, row in comp.iterrows():
            idx = row["idx_inv"]
            assert df_inventario.at[idx, "nombre"] == row["nombre"]

    def test_conteo_total_es_suma(self, df_inventario, df_conteo_base):
        comp = comparar_conteo(df_inventario, df_conteo_base)
        for _, row in comp.iterrows():
            esperado = (0 if pd.isna(row["conteo_mirador"]) else row["conteo_mirador"]) + \
                       (0 if pd.isna(row["conteo_centro"]) else row["conteo_centro"])
            assert row["conteo_total"] == esperado

    def test_conteo_parcial_solo_mirador(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [10],
            "conteo_centro": [float("nan")],
        })
        comp = comparar_conteo(df_inventario, conteo)
        assert len(comp) == 1
        assert comp.iloc[0]["conteo_mirador"] == 10
        assert pd.isna(comp.iloc[0]["conteo_centro"])

    def test_sin_diferencia_dif_es_cero(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [5],
            "conteo_centro": [3],
        })
        comp = comparar_conteo(df_inventario, conteo)
        assert comp.iloc[0]["dif_mirador"] == 0
        assert comp.iloc[0]["dif_centro"] == 0
        assert comp.iloc[0]["dif_total"] == 0

    def test_prop1_vacio_matchea(self):
        inv = pd.DataFrame({
            "nombre": ["Producto X"],
            "prop1_valor": [""],
            "stock_mirador": [5],
            "stock_centro": [3],
            "stock_total": [8],
        })
        conteo = pd.DataFrame({
            "nombre": ["Producto X"],
            "prop1_valor": [""],
            "conteo_mirador": [10],
            "conteo_centro": [5],
        })
        comp = comparar_conteo(inv, conteo)
        assert len(comp) == 1


# ---------------------------------------------------------------------------
# Tests: validar_matching
# ---------------------------------------------------------------------------

class TestValidarMatching:
    def test_todos_matchean(self, df_inventario, df_conteo_base):
        v = validar_matching(df_inventario, df_conteo_base)
        assert v["total_conteo"] == 3
        assert v["total_matched"] == 3
        assert v["total_unmatched"] == 0
        assert v["unmatched"].empty

    def test_ninguno_matchea(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Producto X", "Producto Y"],
            "prop1_valor": ["EN", "ESP"],
            "conteo_mirador": [1, 2],
            "conteo_centro": [3, 4],
        })
        v = validar_matching(df_inventario, conteo)
        assert v["total_matched"] == 0
        assert v["total_unmatched"] == 2
        assert len(v["unmatched"]) == 2

    def test_match_parcial(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A", "Producto X"],
            "prop1_valor": ["EN", "EN"],
            "conteo_mirador": [5, 1],
            "conteo_centro": [3, 2],
        })
        v = validar_matching(df_inventario, conteo)
        assert v["total_conteo"] == 2
        assert v["total_matched"] == 1
        assert v["total_unmatched"] == 1
        assert v["unmatched"].iloc[0]["nombre"] == "Producto X"

    def test_match_case_insensitive(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["pokemon a"],
            "prop1_valor": ["en"],
            "conteo_mirador": [5],
            "conteo_centro": [3],
        })
        v = validar_matching(df_inventario, conteo)
        assert v["total_matched"] == 1
        assert v["total_unmatched"] == 0

    def test_matched_tiene_idx_inv(self, df_inventario, df_conteo_base):
        v = validar_matching(df_inventario, df_conteo_base)
        assert "idx_inv" in v["matched"].columns
        for _, row in v["matched"].iterrows():
            idx = row["idx_inv"]
            assert df_inventario.at[idx, "nombre"] == row["nombre"]

    def test_unmatched_no_tiene_idx_inv(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Producto X"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [1],
            "conteo_centro": [2],
        })
        v = validar_matching(df_inventario, conteo)
        assert "idx_inv" not in v["unmatched"].columns

    def test_prop1_vacio_matchea(self):
        inv = pd.DataFrame({
            "nombre": ["Producto X"],
            "prop1_valor": [""],
            "stock_mirador": [5],
            "stock_centro": [3],
            "stock_total": [8],
        })
        conteo = pd.DataFrame({
            "nombre": ["Producto X"],
            "prop1_valor": [""],
            "conteo_mirador": [10],
            "conteo_centro": [5],
        })
        v = validar_matching(inv, conteo)
        assert v["total_matched"] == 1
        assert v["total_unmatched"] == 0


class TestSugerirNombre:
    """Tests para la función sugerir_nombre."""

    def test_nombre_similar(self):
        nombres_inv = ["Pokemon A", "Pokemon B", "Charizard"]
        resultado = sugerir_nombre("Pokemn A", "EN", nombres_inv)
        assert resultado is not None
        assert resultado[0] == "Pokemon A"
        assert resultado[1] > 0.5

    def test_nombre_exacto_devuelve_score_1(self):
        nombres_inv = ["Pokemon A", "Pokemon B"]
        resultado = sugerir_nombre("Pokemon A", "EN", nombres_inv)
        assert resultado is not None
        assert resultado[0] == "Pokemon A"
        assert resultado[1] == 1.0

    def test_nombre_muy_diferente_sin_sugerencia(self):
        nombres_inv = ["Pokemon A", "Pokemon B"]
        resultado = sugerir_nombre("XXXXXXX", "EN", nombres_inv, umbral=0.5)
        assert resultado is None

    def test_umbral_alto_filtra(self):
        nombres_inv = ["Pokemon A"]
        resultado = sugerir_nombre("Pokemn", "EN", nombres_inv, umbral=0.95)
        assert resultado is None

    def test_lista_vacia_devuelve_none(self):
        resultado = sugerir_nombre("Pokemon A", "EN", [])
        assert resultado is None

    def test_case_insensitive(self):
        nombres_inv = ["Pokemon A"]
        resultado = sugerir_nombre("pokemon a", "EN", nombres_inv)
        assert resultado is not None
        assert resultado[0] == "Pokemon A"
        assert resultado[1] == 1.0


class TestValidarMatchingSugerencias:
    """Tests para las sugerencias en validar_matching."""

    def test_unmatched_tiene_columna_sugerencia(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Pokemn A"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [5],
            "conteo_centro": [3],
        })
        v = validar_matching(df_inventario, conteo)
        assert "sugerencia" in v["unmatched"].columns
        assert "similitud_%" in v["unmatched"].columns

    def test_sugerencia_correcta(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["Pokemn A"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [5],
            "conteo_centro": [3],
        })
        v = validar_matching(df_inventario, conteo)
        assert v["unmatched"].iloc[0]["sugerencia"] == "Pokemon A"
        assert v["unmatched"].iloc[0]["similitud_%"] > 50

    def test_sin_sugerencia_queda_vacio(self, df_inventario):
        conteo = pd.DataFrame({
            "nombre": ["ZZZZZZZZZZZ"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [1],
            "conteo_centro": [1],
        })
        v = validar_matching(df_inventario, conteo)
        assert v["unmatched"].iloc[0]["sugerencia"] == ""
        assert v["unmatched"].iloc[0]["similitud_%"] == 0

    def test_matched_no_tiene_sugerencia(self, df_inventario, df_conteo_base):
        v = validar_matching(df_inventario, df_conteo_base)
        assert "sugerencia" not in v["matched"].columns


# ---------------------------------------------------------------------------
# Tests: _detectar_variantes y _build_key
# ---------------------------------------------------------------------------

class TestDetectarVariantes:
    def test_solo_prop1(self):
        df = pd.DataFrame({"nombre": ["A"], "prop1_valor": ["EN"], "stock_mirador": [1]})
        assert _detectar_variantes(df) == ["prop1_valor"]

    def test_prop1_y_prop2(self):
        df = pd.DataFrame({
            "nombre": ["A"],
            "prop1_valor": ["EN"],
            "prop2_valor": ["Charizard"],
        })
        assert _detectar_variantes(df) == ["prop1_valor", "prop2_valor"]

    def test_tres_variantes(self):
        df = pd.DataFrame({
            "nombre": ["A"],
            "prop1_valor": ["EN"],
            "prop2_valor": ["Charizard"],
            "prop3_valor": ["Holo"],
        })
        assert _detectar_variantes(df) == ["prop1_valor", "prop2_valor", "prop3_valor"]

    def test_columna_vacia_excluida(self):
        df = pd.DataFrame({
            "nombre": ["A"],
            "prop1_valor": ["EN"],
            "prop2_valor": [""],
        })
        assert _detectar_variantes(df) == ["prop1_valor"]

    def test_sin_variantes(self):
        df = pd.DataFrame({"nombre": ["A"], "stock_mirador": [1]})
        assert _detectar_variantes(df) == []


class TestBuildKey:
    def test_solo_nombre(self):
        df = pd.DataFrame({"nombre": ["Pokemon A"]})
        keys = _build_key(df, [])
        assert keys.iloc[0] == "pokemon a"

    def test_nombre_e_prop1(self):
        df = pd.DataFrame({"nombre": ["Pokemon A"], "prop1_valor": ["EN"]})
        keys = _build_key(df, ["prop1_valor"])
        assert keys.iloc[0] == "pokemon a|en"

    def test_multiples_variantes(self):
        df = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "prop2_valor": ["Charizard"],
        })
        keys = _build_key(df, ["prop1_valor", "prop2_valor"])
        assert keys.iloc[0] == "pokemon a|en|charizard"


# ---------------------------------------------------------------------------
# Tests: multi-variante (prop2_valor, prop3_valor)
# ---------------------------------------------------------------------------

@pytest.fixture
def df_inv_multivariante():
    """Inventario con nombre + prop1_valor + prop2_valor."""
    return pd.DataFrame({
        "nombre":        ["Pokemon A", "Pokemon A", "Pokemon A"],
        "prop1_valor":   ["EN",        "EN",        "ESP"],
        "prop2_valor":   ["Charizard", "Pikachu",   "Charizard"],
        "stock_mirador": [5,           2,            3],
        "stock_centro":  [3,           1,            2],
        "stock_total":   [8,           3,            5],
    })


class TestMultiVariante:
    def test_plantilla_incluye_prop2(self, df_inv_multivariante):
        p = generar_plantilla(df_inv_multivariante)
        assert "prop2_valor" in p.columns
        assert list(p.columns) == ["nombre", "prop1_valor", "prop2_valor", "conteo_mirador", "conteo_centro"]

    def test_matching_usa_prop2(self, df_inv_multivariante):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A", "Pokemon A"],
            "prop1_valor": ["EN", "EN"],
            "prop2_valor": ["Charizard", "Pikachu"],
            "conteo_mirador": [4, 3],
            "conteo_centro": [3, 1],
        })
        v = validar_matching(df_inv_multivariante, conteo)
        assert v["total_matched"] == 2
        assert v["total_unmatched"] == 0
        assert "prop2_valor" in v["cols_variantes"]

    def test_matching_sin_prop2_en_conteo(self, df_inv_multivariante):
        """Si el conteo no tiene prop2_valor, matchea solo por nombre+prop1_valor."""
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "conteo_mirador": [4],
            "conteo_centro": [3],
        })
        v = validar_matching(df_inv_multivariante, conteo)
        # Sin prop2_valor en conteo, key es nombre|prop1_valor → Pokemon A EN
        # matchea con las 2 filas Pokemon A EN del inventario
        assert v["total_matched"] == 2
        assert v["total_unmatched"] == 0

    def test_matching_prop2_incorrecto_no_matchea(self, df_inv_multivariante):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "prop2_valor": ["Bulbasaur"],
            "conteo_mirador": [4],
            "conteo_centro": [3],
        })
        v = validar_matching(df_inv_multivariante, conteo)
        assert v["total_matched"] == 0
        assert v["total_unmatched"] == 1

    def test_comparar_con_prop2(self, df_inv_multivariante):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A", "Pokemon A"],
            "prop1_valor": ["EN", "EN"],
            "prop2_valor": ["Charizard", "Pikachu"],
            "conteo_mirador": [4, 3],
            "conteo_centro": [3, 1],
        })
        comp = comparar_conteo(df_inv_multivariante, conteo)
        assert len(comp) == 2
        assert "prop2_valor" in comp.columns
        charizard = comp[comp["prop2_valor"] == "Charizard"].iloc[0]
        assert charizard["dif_mirador"] == -1

    def test_comparar_columnas_con_prop2(self, df_inv_multivariante):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "prop2_valor": ["Charizard"],
            "conteo_mirador": [4],
            "conteo_centro": [3],
        })
        comp = comparar_conteo(df_inv_multivariante, conteo)
        esperadas = [
            "nombre", "prop1_valor", "prop2_valor",
            "stock_mirador", "stock_centro", "stock_total",
            "conteo_mirador", "conteo_centro", "conteo_total",
            "dif_mirador", "dif_centro", "dif_total", "idx_inv",
        ]
        assert list(comp.columns) == esperadas

    def test_cols_variantes_en_resultado(self, df_inv_multivariante):
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "prop1_valor": ["EN"],
            "prop2_valor": ["Charizard"],
            "conteo_mirador": [4],
            "conteo_centro": [3],
        })
        v = validar_matching(df_inv_multivariante, conteo)
        assert v["cols_variantes"] == ["prop1_valor", "prop2_valor"]

    def test_parsear_conteo_con_prop2(self):
        csv = b"nombre;prop1_valor;prop2_valor;conteo_mirador;conteo_centro\nProd A;EN;Charizard;5;3\n"
        df = parsear_conteo(csv)
        assert "prop2_valor" in df.columns
        assert df.iloc[0]["prop2_valor"] == "Charizard"

    def test_conteo_sin_variantes(self):
        """Conteo con solo nombre funciona correctamente."""
        inv = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "stock_mirador": [5],
            "stock_centro": [3],
            "stock_total": [8],
        })
        conteo = pd.DataFrame({
            "nombre": ["Pokemon A"],
            "conteo_mirador": [4],
            "conteo_centro": [3],
        })
        v = validar_matching(inv, conteo)
        assert v["total_matched"] == 1
        assert v["cols_variantes"] == []
