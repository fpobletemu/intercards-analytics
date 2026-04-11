"""
test_singles.py
===============
Pruebas unitarias para modules/singles.py

Cubre:
  - _parse_plantilla_upload : parsing de CSV con columnas extra, precios con $,
                               separadores de miles, encodings, columnas faltantes.
  - Formato real del usuario : plantilla con costo_usd, precio usd, columna vacía.
"""

from __future__ import annotations

import io

import pandas as pd
import pytest

from modules.singles import (
    _CARD_ALTO_CM,
    _CARD_ANCHO_CM,
    _CARD_PESO_KG,
    _CARD_PROF_CM,
    _DEFAULTS_NUEVO,
    _PLANTILLA_COLS_ORDEN,
    _sanitize_url_id,
    _detectar_similares,
    _parse_plantilla_upload,
    _df_to_tiendanube,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_upload(content: str | bytes, encoding: str = "utf-8-sig") -> io.BytesIO:
    """Simula un objeto uploaded_file con .read()."""
    if isinstance(content, str):
        content = content.encode(encoding)
    buf = io.BytesIO(content)
    buf.name = "plantilla.csv"
    return buf


def _csv_comma(rows: list[dict], extra_cols: dict | None = None) -> io.BytesIO:
    """
    Construye un CSV separado por coma a partir de una lista de dicts.
    extra_cols: columnas adicionales a agregar (key: nombre columna, value: valor constante).
    """
    df = pd.DataFrame(rows)
    if extra_cols:
        for k, v in extra_cols.items():
            df[k] = v
    return _make_upload(df.to_csv(index=False, sep=","))


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def fila_minima():
    """Fila válida con solo los campos obligatorios."""
    return {
        "nombre": "Pikachu EX",
        "prop1_nombre": "Idioma",
        "prop1_valor": "EN",
        "precio": 3000,
        "precio_promo": "",
        "costo": 500,
        "stock_mirador": 2,
        "stock_centro": 0,
    }


@pytest.fixture
def upload_usuario():
    """
    Reproduce la plantilla real enviada por el usuario:
    - Contiene costo_usd, precio usd (columnas extra a ignorar)
    - Contiene una columna vacía (sin nombre)
    - Precios con formato "$3,000"
    - Costo con formato "$755"
    - Filas con stock_centro vacío (NaN)
    - Prop2/Prop3 ausentes
    """
    csv_content = (
        "nombre,prop1_nombre,prop1_valor,precio,precio_promo,costo_usd,costo,"
        "stock_mirador,stock_centro,,precio usd\n"
        'Mega kangashkan ex MEG 104/132,Idioma,EN,"$3,000",,$0.83,$755,1,0,,909.090909\n'
        'Mega Diancie ex PFL 041/094,Idioma,EN,"$3,000",,$0.64,$582,2,,,\n'
        'Mega Diancie ex PFL 041/095,Idioma,ESP,"$3,000",,$0.64,$582,2,,,\n'
        'Mega Heracross ex PFL 004/094,Idioma,EN,"$3,000",,$0.58,$527,1,,,\n'
        'Mega Heracross ex PFL 004/095,Idioma,ESP,"$3,000",,$0.58,$527,2,,,\n'
        'Mega Sharpedo ex PFL 061/094,Idioma,EN,"$3,000",,$0.69,$627,2,,,\n'
        'Mega Sharpedo ex PFL 061/095,Idioma,ESP,"$3,000",,$0.69,$627,1,,,\n'
        'Mismagius ex PFL 036/094,Idioma,EN,"$3,000",,$0.33,$300,3,,,\n'
        'Mismagius ex PFL 036/095,Idioma,ESP,"$3,000",,$0.33,$300,2,,,\n'
    )
    return _make_upload(csv_content)


# ===========================================================================
# Formato real del usuario
# ===========================================================================

class TestDetectarSimilares:
    """Tests para _detectar_similares — detección de posibles duplicados por nombre similar."""

    def _df(self, nombres):
        return pd.DataFrame([{"nombre": n, "prop1_valor": "EN", "precio": 1000.0} for n in nombres])

    def test_detecta_similar_obvio(self):
        """'Mega Kangashkan EX' ≈ 'Mega Kangaskhan EX' (typo) → detectado."""
        subido = self._df(["Mega Kangashkan EX"])
        existentes = ["Mega Kangaskhan EX"]
        result = _detectar_similares(subido, existentes)
        assert len(result) == 1
        assert result[0]["nombre_sugerido"] == "Mega Kangaskhan EX"
        assert result[0]["similitud"] >= 90

    def test_no_detecta_exacto(self):
        """Nombre idéntico (case-insensitive) → no es candidato."""
        subido = self._df(["Mega Kangaskhan EX"])
        existentes = ["Mega Kangaskhan EX", "mega kangaskhan ex"]
        result = _detectar_similares(subido, existentes)
        assert result == []

    def test_no_detecta_sin_similares(self):
        """Nombre completamente distinto → no genera candidatos."""
        subido = self._df(["Pikachu EX"])
        existentes = ["Charizard EX", "Mewtwo EX"]
        result = _detectar_similares(subido, existentes)
        assert result == []

    def test_varios_candidatos(self):
        """Múltiples nombres similares en el CSV → detecta todos."""
        subido = self._df(["Mega Kangashkan EX", "Mismagius ex PFL 036"])
        existentes = ["Mega Kangaskhan EX", "Mismagius EX PFL 036/094"]
        result = _detectar_similares(subido, existentes)
        assert len(result) == 2

    def test_no_duplica_mismo_nombre(self):
        """Si el mismo nombre aparece dos veces en el CSV, solo se evalúa una vez."""
        subido = self._df(["Mega Kangashkan EX", "Mega Kangashkan EX"])
        existentes = ["Mega Kangaskhan EX"]
        result = _detectar_similares(subido, existentes)
        assert len(result) == 1

    def test_umbral_personalizable(self):
        """Con umbral muy alto (0.99) no detecta similares con diferencia mayor."""
        subido = self._df(["Mega Kangashkan EX"])
        existentes = ["Mega Kangaskhan EX"]
        result = _detectar_similares(subido, existentes, umbral=0.99)
        assert result == []


class TestSanitizeUrlId:
    """Tests para _sanitize_url_id — validación de identificadores de URL para Tiendanube."""

    def test_slashes_reemplazados_por_guion(self):
        assert _sanitize_url_id("pfl-041/094") == "pfl-041-094"

    def test_espacios_reemplazados_por_guion(self):
        assert _sanitize_url_id("Mega Kangaskhan EX") == "mega-kangaskhan-ex"

    def test_caracteres_especiales_eliminados(self):
        assert _sanitize_url_id("carta (holo!)") == "carta-holo"

    def test_guiones_multiples_colapsados(self):
        assert _sanitize_url_id("a//b  c") == "a-b-c"

    def test_tildes_y_enie_eliminados(self):
        # ñ, á etc no son ASCII → se eliminan
        result = _sanitize_url_id("Pikachú EX")
        assert " " not in result
        assert "/" not in result

    def test_ya_valido_sin_cambios(self):
        assert _sanitize_url_id("dawn-pfl-087") == "dawn-pfl-087"

    def test_export_url_id_no_tiene_slash(self):
        """url_ids con '/' almacenados en BD deben sanitizarse al exportar."""
        df = pd.DataFrame([{
            "url_id": "mega-kangashkan-ex-meg-104/132",
            "nombre": "Mega Kangashkan EX",
            "prop1_valor": "EN",
            "precio": 3000.0,
        }])
        df_exp = _df_to_tiendanube(df)
        url = df_exp.iloc[0]["Identificador de URL"]
        assert "/" not in url
        assert url == "mega-kangashkan-ex-meg-104-132"


class TestUploadUsuarioReal:
    """Tests specifically for the uploaded CSV format provided by the user."""

    def test_parsea_sin_errores(self, upload_usuario):
        df, errores = _parse_plantilla_upload(upload_usuario)
        assert errores == [], f"Errores inesperados: {errores}"

    def test_numero_de_filas(self, upload_usuario):
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert len(df) == 9

    def test_columnas_extra_ignoradas(self, upload_usuario):
        """costo_usd, precio usd y columna vacía no deben aparecer en el resultado."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert "costo_usd" not in df.columns
        assert "precio usd" not in df.columns
        # La columna vacía se normaliza a "" o "Unnamed: X" — ninguna debe estar
        for col in df.columns:
            assert col.strip() != "", f"Columna vacía encontrada: {col!r}"

    def test_precio_con_dolar_y_miles_se_parsea(self, upload_usuario):
        """$3,000 debe parsearse como 3000.0 (no 3.0 ni error)."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert (df["precio"] == 3000.0).all(), f"Precios: {df['precio'].tolist()}"

    def test_costo_con_dolar_se_parsea(self, upload_usuario):
        """$755 → 755.0, $582 → 582.0, etc."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        expected_costos = [755, 582, 582, 527, 527, 627, 627, 300, 300]
        for i, exp in enumerate(expected_costos):
            assert df.iloc[i]["costo"] == pytest.approx(exp), (
                f"Fila {i}: costo={df.iloc[i]['costo']!r}, esperado={exp}"
            )

    def test_precio_promo_vacio_es_cero(self, upload_usuario):
        """Celda de precio_promo vacía → 0.0."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert (df["precio_promo"] == 0.0).all()

    def test_stock_centro_vacio_es_cero(self, upload_usuario):
        """Filas con stock_centro vacío → 0."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        # La primera fila tiene 0 explícito; el resto tiene vacío → deben ser 0
        assert (df["stock_centro"] == 0).all()

    def test_prop2_prop3_ausentes_rellenados(self, upload_usuario):
        """prop2/prop3 no están en el CSV → se rellenan con string vacío."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        for col in ["prop2_nombre", "prop2_valor", "prop3_nombre", "prop3_valor"]:
            assert col in df.columns, f"Columna {col!r} no presente"
            assert (df[col].fillna("").astype(str).str.strip() == "").all(), (
                f"Columna {col!r} no está vacía: {df[col].tolist()}"
            )

    def test_nombres_preservados(self, upload_usuario):
        """Los nombres de carta se preservan exactamente."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert df.iloc[0]["nombre"] == "Mega kangashkan ex MEG 104/132"
        assert df.iloc[1]["nombre"] == "Mega Diancie ex PFL 041/094"

    def test_url_id_generado(self, upload_usuario):
        """url_id se genera automáticamente (no viene en el CSV)."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert "url_id" in df.columns
        assert (df["url_id"].str.len() > 0).all()

    def test_dimensiones_card_estandar(self, upload_usuario):
        """Sin columnas de dimensión en CSV → se aplican medidas estándar de carta."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert (df["peso_kg"] == _CARD_PESO_KG).all()
        assert (df["alto_cm"] == _CARD_ALTO_CM).all()
        assert (df["ancho_cm"] == _CARD_ANCHO_CM).all()
        assert (df["profundidad_cm"] == _CARD_PROF_CM).all()

    def test_mostrar_tienda_default_no(self, upload_usuario):
        """Nuevos singles deben tener mostrar_tienda='No' por defecto."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert (df["mostrar_tienda"] == "No").all()

    def test_categorias_default_singles_pokemon(self, upload_usuario):
        """Categoría por defecto: 'Singles > Pokémon'."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert (df["categorias"] == _DEFAULTS_NUEVO["categorias"]).all()

    def test_idioma_incluido(self, upload_usuario):
        """prop1_valor (idioma) se preserva: EN o ESP."""
        df, _ = _parse_plantilla_upload(upload_usuario)
        for val in df["prop1_valor"]:
            assert val in ("EN", "ESP"), f"prop1_valor inesperado: {val!r}"

    def test_sin_stock_total_duplicado(self, upload_usuario):
        """
        Regresión: _COLS_TABLA ya contiene stock_total.
        El DF parseado NO debe tener stock_total duplicado.
        """
        df, _ = _parse_plantilla_upload(upload_usuario)
        assert df.columns.duplicated().sum() == 0, (
            f"Columnas duplicadas: {df.columns[df.columns.duplicated()].tolist()}"
        )


# ===========================================================================
# Parsing de formatos numéricos
# ===========================================================================

class TestParseNumericos:

    def test_precio_entero_simple(self, fila_minima):
        buf = _csv_comma([fila_minima])
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert df.iloc[0]["precio"] == 3000.0

    def test_precio_con_signo_dolar(self, fila_minima):
        row = {**fila_minima, "precio": "$5000"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["precio"] == 5000.0

    def test_precio_formato_clp_miles_punto(self, fila_minima):
        """$3.000 (formato CLP con punto de miles) → 3000.0"""
        row = {**fila_minima, "precio": "$3.000"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["precio"] == 3000.0

    def test_precio_formato_comma_miles(self, fila_minima):
        """$3,000 (miles con coma, estilo planilla) → 3000.0"""
        row = {**fila_minima, "precio": "$3,000"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["precio"] == 3000.0

    def test_precio_decimal_punto(self, fila_minima):
        row = {**fila_minima, "precio": "1500.50"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["precio"] == pytest.approx(1500.50)

    def test_precio_vacio_es_cero(self, fila_minima):
        row = {**fila_minima, "precio": ""}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["precio"] == 0.0

    def test_precio_invalido_es_cero(self, fila_minima):
        row = {**fila_minima, "precio": "N/A"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["precio"] == 0.0

    def test_costo_con_dolar_entero(self, fila_minima):
        row = {**fila_minima, "costo": "$755"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["costo"] == 755.0

    def test_costo_con_dolar_decimal(self, fila_minima):
        row = {**fila_minima, "costo": "$1.234,56"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["costo"] == pytest.approx(1234.56)

    def test_stock_nan_es_cero(self, fila_minima):
        row = {**fila_minima, "stock_centro": ""}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["stock_centro"] == 0

    def test_stock_float_string_se_trunca(self, fila_minima):
        """'2.0' como string debe convertirse a int 2."""
        row = {**fila_minima, "stock_mirador": "2.0"}
        df, _ = _parse_plantilla_upload(_csv_comma([row]))
        assert df.iloc[0]["stock_mirador"] == 2


# ===========================================================================
# Columnas extra e ignoradas
# ===========================================================================

class TestColumnasExtra:

    def test_columna_costo_usd_ignorada(self, fila_minima):
        """costo_usd no debe aparecer en el resultado."""
        buf = _csv_comma([fila_minima], extra_cols={"costo_usd": "$0.83"})
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert "costo_usd" not in df.columns

    def test_columna_precio_usd_ignorada(self, fila_minima):
        """precio usd (con espacio) no debe aparecer en el resultado."""
        buf = _csv_comma([fila_minima], extra_cols={"precio usd": 909.09})
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert "precio usd" not in df.columns

    def test_columna_unnamed_ignorada(self, fila_minima):
        """Columna sin nombre (vacía) es ignorada."""
        csv_str = "nombre,prop1_nombre,prop1_valor,precio,costo,stock_mirador,stock_centro,\n"
        csv_str += "Pikachu,Idioma,EN,3000,500,1,0,\n"
        buf = _make_upload(csv_str)
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        for col in df.columns:
            assert col.strip() != ""

    def test_multiples_columnas_extra_todas_ignoradas(self, fila_minima):
        """costo_usd + precio usd + otra_col todas ignoradas."""
        buf = _csv_comma(
            [fila_minima],
            extra_cols={"costo_usd": "1", "precio usd": "2", "custom_col": "3"},
        )
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        for col in ["costo_usd", "precio usd", "custom_col"]:
            assert col not in df.columns

    def test_columnas_extras_no_afectan_valores_correctos(self, fila_minima):
        """La presencia de columnas extra no corrompe los valores de las columnas válidas."""
        buf = _csv_comma(
            [{**fila_minima, "precio": "$3,000", "costo": "$755"}],
            extra_cols={"costo_usd": "$0.83", "precio usd": "909"},
        )
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert df.iloc[0]["precio"] == 3000.0
        assert df.iloc[0]["costo"] == 755.0


# ===========================================================================
# Columnas faltantes (plantilla incompleta)
# ===========================================================================

class TestColumnasFaltantes:

    def test_sin_prop2_prop3_no_falla(self, fila_minima):
        """prop2 y prop3 son opcionales."""
        df, errores = _parse_plantilla_upload(_csv_comma([fila_minima]))
        assert errores == []
        for col in ["prop2_nombre", "prop2_valor", "prop3_nombre", "prop3_valor"]:
            assert col in df.columns

    def test_sin_columna_nombre_retorna_error(self):
        buf = _make_upload("prop1_valor,precio\nEN,3000\n")
        df, errores = _parse_plantilla_upload(buf)
        assert df.empty
        assert any("nombre" in e.lower() for e in errores)

    def test_fila_con_nombre_vacio_omitida(self, fila_minima):
        rows = [fila_minima, {**fila_minima, "nombre": ""}]
        buf = _csv_comma(rows)
        df, errores = _parse_plantilla_upload(buf)
        assert len(df) == 1
        assert len(errores) == 1

    def test_todas_filas_invalidas_retorna_vacio_con_errores(self):
        csv_str = "nombre,prop1_valor,precio,costo,stock_mirador,stock_centro\n"
        csv_str += ",EN,3000,500,1,0\n"
        csv_str += ",EN,3000,500,1,0\n"
        buf = _make_upload(csv_str)
        df, errores = _parse_plantilla_upload(buf)
        assert df.empty
        assert len(errores) >= 2

    def test_archivo_vacio_retorna_error(self):
        buf = _make_upload("")
        df, errores = _parse_plantilla_upload(buf)
        assert df.empty
        assert errores


# ===========================================================================
# Encodings y separadores
# ===========================================================================

class TestEncodings:

    def test_csv_separador_punto_coma(self, fila_minima):
        """Plantilla oficial usa ';' como separador."""
        df_src = pd.DataFrame([fila_minima])
        buf = _make_upload(df_src.to_csv(index=False, sep=";"))
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert len(df) == 1

    def test_csv_utf8_bom(self, fila_minima):
        """UTF-8 con BOM (exportado por Excel) se procesa correctamente."""
        df_src = pd.DataFrame([fila_minima])
        buf = _make_upload(df_src.to_csv(index=False, sep=","), encoding="utf-8-sig")
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert df.iloc[0]["nombre"] == fila_minima["nombre"]

    def test_nombres_con_tildes_y_caracteres_especiales(self):
        """Nombres con tildes o caracteres especiales se preservan."""
        row = {
            "nombre": "Mega Kángashkan é PFL",
            "prop1_nombre": "Idioma",
            "prop1_valor": "ESP",
            "precio": "3000",
            "precio_promo": "",
            "costo": "500",
            "stock_mirador": "1",
            "stock_centro": "0",
        }
        buf = _csv_comma([row])
        df, errores = _parse_plantilla_upload(buf)
        assert errores == []
        assert df.iloc[0]["nombre"] == "Mega Kángashkan é PFL"


# ===========================================================================
# Exportación a Tiendanube
# ===========================================================================

class TestExportTiendanube:

    @pytest.fixture
    def df_singles_basico(self):
        return pd.DataFrame([{
            "nombre":       "Pikachu EX",
            "prop1_valor":  "EN",
            "prop2_valor":  "",
            "categorias":   "Singles > Pokémon",
            "precio":       3000.0,
            "precio_promo": 0.0,
            "costo":        500.0,
            "stock_mirador": 2,
            "stock_centro":  0,
            "stock_total":   2,
            "sku":           "",
            "es_fisico":     "Sí",
        }])

    @pytest.fixture
    def df_singles_sin_es_fisico(self):
        """Single sin columna es_fisico (viene de CSV sin ese campo)."""
        return pd.DataFrame([{
            "nombre":       "Charizard EX",
            "prop1_valor":  "EN",
            "precio":       5000.0,
            "precio_promo": 0.0,
            "costo":        1000.0,
            "stock_mirador": 1,
            "stock_centro":  0,
        }])

    @pytest.fixture
    def df_singles_es_fisico_vacio(self):
        """Single con es_fisico = '' (vacío tras parse)."""
        return pd.DataFrame([{
            "nombre":    "Mewtwo EX",
            "prop1_valor": "ESP",
            "precio":    4000.0,
            "es_fisico": "",
        }])

    def test_producto_fisico_si_cuando_es_fisico_presente(self, df_singles_basico):
        """es_fisico='Sí' → Producto Físico='SÍ' en el export (Tiendanube exige mayúsculas)."""
        df_exp = _df_to_tiendanube(df_singles_basico)
        assert "Producto Físico" in df_exp.columns
        assert df_exp.iloc[0]["Producto Físico"] == "SÍ"

    def test_producto_fisico_si_cuando_columna_ausente(self, df_singles_sin_es_fisico):
        """Sin columna es_fisico → Producto Físico='SÍ' por defecto."""
        df_exp = _df_to_tiendanube(df_singles_sin_es_fisico)
        assert "Producto Físico" in df_exp.columns
        assert df_exp.iloc[0]["Producto Físico"] == "SÍ"

    def test_producto_fisico_si_cuando_es_fisico_vacio(self, df_singles_es_fisico_vacio):
        """es_fisico='' → Producto Físico='SÍ' por defecto."""
        df_exp = _df_to_tiendanube(df_singles_es_fisico_vacio)
        assert df_exp.iloc[0]["Producto Físico"] == "SÍ"

    def test_producto_fisico_multiples_filas(self):
        """Todas las filas del export deben tener Producto Físico='SÍ'."""
        df = pd.DataFrame([
            {"nombre": "A", "prop1_valor": "EN", "precio": 1000.0, "es_fisico": "Sí"},
            {"nombre": "B", "prop1_valor": "ESP", "precio": 2000.0, "es_fisico": ""},
            {"nombre": "C", "prop1_valor": "EN", "precio": 3000.0},
        ])
        df_exp = _df_to_tiendanube(df)
        assert (df_exp["Producto Físico"] == "SÍ").all()

    def test_export_desde_upload_usuario_tiene_producto_fisico(self, upload_usuario):
        """Flujo completo: CSV del usuario → parse → export → Producto Físico='SÍ'."""
        df_parsed, errores = _parse_plantilla_upload(upload_usuario)
        assert errores == []
        df_exp = _df_to_tiendanube(df_parsed)
        assert "Producto Físico" in df_exp.columns
        assert (df_exp["Producto Físico"] == "SÍ").all()

    # --- Mostrar en tienda ---

    def test_mostrar_tienda_si_normaliza_a_mayusculas(self):
        """'Sí' o 'si' → 'SÍ'."""
        df = pd.DataFrame([
            {"nombre": "A", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "Sí"},
            {"nombre": "B", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "si"},
            {"nombre": "C", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "SÍ"},
            {"nombre": "D", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "SI"},
        ])
        df_exp = _df_to_tiendanube(df)
        col = "Mostrar en mi tienda en línea"
        assert (df_exp[col] == "SÍ").all()

    def test_mostrar_tienda_no_normaliza_a_mayusculas(self):
        """'No', 'no', 'NO' → 'NO'."""
        df = pd.DataFrame([
            {"nombre": "A", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "No"},
            {"nombre": "B", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "no"},
            {"nombre": "C", "prop1_valor": "EN", "precio": 1000.0, "mostrar_tienda": "NO"},
        ])
        df_exp = _df_to_tiendanube(df)
        col = "Mostrar en mi tienda en línea"
        assert (df_exp[col] == "NO").all()

    def test_mostrar_tienda_default_es_no(self):
        """Sin columna mostrar_tienda → 'NO' por defecto."""
        df = pd.DataFrame([{"nombre": "A", "prop1_valor": "EN", "precio": 1000.0}])
        df_exp = _df_to_tiendanube(df)
        col = "Mostrar en mi tienda en línea"
        assert df_exp.iloc[0][col] == "NO"

    # --- Categorías ---

    def test_categorias_default_cuando_vacia(self):
        """Sin categorias → 'Singles > Pokémon' por defecto."""
        df = pd.DataFrame([{"nombre": "A", "prop1_valor": "EN", "precio": 1000.0}])
        df_exp = _df_to_tiendanube(df)
        assert df_exp.iloc[0]["Categorías"] == "Singles > Pokémon"

    def test_categorias_respeta_valor_existente(self):
        """Si categorias ya tiene valor, no lo pisa."""
        df = pd.DataFrame([{
            "nombre": "A", "prop1_valor": "EN", "precio": 1000.0,
            "categorias": "Singles > Magic",
        }])
        df_exp = _df_to_tiendanube(df)
        assert df_exp.iloc[0]["Categorías"] == "Singles > Magic"

    # --- Dimensiones y peso estándar ---

    def test_dimensiones_default_cuando_ausentes(self):
        """Sin columnas de dimensiones → valores estándar de carta."""
        df = pd.DataFrame([{"nombre": "A", "prop1_valor": "EN", "precio": 1000.0}])
        df_exp = _df_to_tiendanube(df)
        assert df_exp.iloc[0]["Peso (kg)"] == _CARD_PESO_KG
        assert df_exp.iloc[0]["Alto (cm)"] == _CARD_ALTO_CM
        assert df_exp.iloc[0]["Ancho (cm)"] == _CARD_ANCHO_CM
        assert df_exp.iloc[0]["Profundidad (cm)"] == _CARD_PROF_CM

    def test_dimensiones_default_cuando_en_cero(self):
        """Dimensiones en 0 → reemplazadas por valores estándar."""
        df = pd.DataFrame([{
            "nombre": "A", "prop1_valor": "EN", "precio": 1000.0,
            "peso_kg": 0.0, "alto_cm": 0.0, "ancho_cm": 0.0, "profundidad_cm": 0.0,
        }])
        df_exp = _df_to_tiendanube(df)
        assert df_exp.iloc[0]["Peso (kg)"] == _CARD_PESO_KG
        assert df_exp.iloc[0]["Alto (cm)"] == _CARD_ALTO_CM

    def test_dimensiones_respeta_valores_existentes(self):
        """Si ya tienen valores no-cero, no se pisan."""
        df = pd.DataFrame([{
            "nombre": "A", "prop1_valor": "EN", "precio": 1000.0,
            "peso_kg": 0.05, "alto_cm": 10.0, "ancho_cm": 7.0, "profundidad_cm": 0.5,
        }])
        df_exp = _df_to_tiendanube(df)
        assert df_exp.iloc[0]["Peso (kg)"] == 0.05
        assert df_exp.iloc[0]["Alto (cm)"] == 10.0
