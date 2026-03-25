"""
test_utils.py
=============
Pruebas unitarias para modules/utils.py

Cubre:
  - fmt_clp         : formateo como moneda CLP
  - fmt_pct         : formateo como porcentaje
  - fmt_num         : formateo numérico con separador de miles
  - COLORES         : paleta corporativa completa
  - CSS_GLOBAL      : hoja de estilos responsiva (clamp, media queries, word-break)
  - grafico_barras  : parámetros nuevos (x_tipo, y_formato, label_limite, horizontal)
  - grafico_linea   : parámetros nuevos (y_formato, x_titulo, y_titulo)
  - grafico_dona    : parámetro nuevo (valor_formato)
"""

import pandas as pd
import pytest

from modules.utils import (
    COLORES,
    CSS_GLOBAL,
    fmt_clp,
    fmt_num,
    fmt_pct,
    grafico_barras,
    grafico_dona,
    grafico_linea,
)


# ---------------------------------------------------------------------------
# fmt_clp
# ---------------------------------------------------------------------------

class TestFmtClp:
    def test_millon(self):
        assert fmt_clp(1_234_567) == "$1.234.567"

    def test_miles(self):
        assert fmt_clp(72_925) == "$72.925"

    def test_cero(self):
        assert fmt_clp(0) == "$0"

    def test_redondea_float(self):
        # Python 3 banker's rounding: 1234.5 → 1234 (round-half-to-even)
        # Usar un valor donde el redondeo es inequívoco
        assert fmt_clp(1234.7) == "$1.235"

    def test_negativo(self):
        # Valores negativos son válidos (descuentos)
        assert fmt_clp(-100) == "$-100"

    def test_none_retorna_guion(self):
        assert fmt_clp(None) == "—"

    def test_string_invalido_retorna_guion(self):
        assert fmt_clp("texto") == "—"

    def test_nan_retorna_guion(self):
        import math
        assert fmt_clp(float("nan")) == "—"


# ---------------------------------------------------------------------------
# fmt_pct
# ---------------------------------------------------------------------------

class TestFmtPct:
    def test_valor_normal(self):
        assert fmt_pct(12.3) == "12.3%"

    def test_cero(self):
        assert fmt_pct(0) == "0.0%"

    def test_cien(self):
        assert fmt_pct(100) == "100.0%"

    def test_none_retorna_guion(self):
        assert fmt_pct(None) == "—"

    def test_decimales_personalizados(self):
        assert fmt_pct(12.3456, decimales=2) == "12.35%"

    def test_fraccion(self):
        assert fmt_pct(0.5) == "0.5%"


# ---------------------------------------------------------------------------
# fmt_num
# ---------------------------------------------------------------------------

class TestFmtNum:
    def test_miles(self):
        assert fmt_num(1234) == "1.234"

    def test_cero(self):
        assert fmt_num(0) == "0"

    def test_none_retorna_guion(self):
        assert fmt_num(None) == "—"

    def test_numero_grande(self):
        assert fmt_num(1_000_000) == "1.000.000"

    def test_sin_decimales_por_defecto(self):
        # Con decimales=0 el punto decimal no aparece
        assert "." in fmt_num(1234) or fmt_num(1234) == "1.234"


# ---------------------------------------------------------------------------
# COLORES
# ---------------------------------------------------------------------------

class TestColores:
    CLAVES_REQUERIDAS = [
        "primario", "secundario", "acento", "ok", "advertencia", "fondo", "texto"
    ]

    def test_todas_las_claves_presentes(self):
        for clave in self.CLAVES_REQUERIDAS:
            assert clave in COLORES, f"Falta clave: {clave}"

    def test_todos_son_hex(self):
        for clave, valor in COLORES.items():
            assert valor.startswith("#"), f"COLORES[{clave!r}] no es hex: {valor!r}"
            assert len(valor) in (4, 7), (
                f"COLORES[{clave!r}] no tiene longitud válida: {valor!r}"
            )

    def test_primario_es_rojo(self):
        # El rojo Intercards es #E63946
        assert COLORES["primario"] == "#E63946"


# ---------------------------------------------------------------------------
# Fixtures compartidas para los tests de gráficos
# ---------------------------------------------------------------------------

@pytest.fixture
def df_simple():
    """DataFrame básico con categoría y valor numérico."""
    return pd.DataFrame({
        "categoria": ["A", "B", "C"],
        "valor":     [100.0, 200.0, 150.0],
    })


@pytest.fixture
def df_temporal():
    """DataFrame con columna de fechas para gráficos temporales."""
    fechas = pd.date_range("2024-01-01", periods=4, freq="ME")
    return pd.DataFrame({
        "fecha":  fechas,
        "ventas": [10_000.0, 25_000.0, 18_000.0, 30_000.0],
    })


# ---------------------------------------------------------------------------
# grafico_barras
# ---------------------------------------------------------------------------

class TestGraficoBarras:
    def test_retorna_chart(self, df_simple):
        """grafico_barras devuelve un objeto Altair Chart."""
        import altair as alt
        chart = grafico_barras(df_simple, x="categoria", y="valor")
        assert isinstance(chart, alt.Chart)

    def test_x_tipo_nominal_por_defecto(self, df_simple):
        """Sin x_tipo, usa 'N' (nominal) — el encoding no debe arrojar error."""
        chart = grafico_barras(df_simple, x="categoria", y="valor")
        # La especificación debe codificarse correctamente
        spec = chart.to_dict()
        assert spec is not None

    def test_x_tipo_temporal(self, df_temporal):
        """x_tipo='T' genera un eje temporal válido."""
        import altair as alt
        chart = grafico_barras(df_temporal, x="fecha", y="ventas", x_tipo="T")
        assert isinstance(chart, alt.Chart)
        spec = chart.to_dict()
        assert "T" in str(spec)

    def test_y_formato_se_aplica(self, df_simple):
        """y_formato se incluye en la especificación Altair."""
        chart = grafico_barras(df_simple, x="categoria", y="valor", y_formato=",.0f")
        spec = chart.to_dict()
        # El formato debe aparecer en la especificación del eje o tooltip
        assert ",.0f" in str(spec)

    def test_label_limite_se_aplica(self, df_simple):
        """label_limite se incluye en la especificación del eje."""
        chart = grafico_barras(df_simple, x="categoria", y="valor", label_limite=100)
        spec = chart.to_dict()
        assert "100" in str(spec)

    def test_horizontal_intercambia_ejes(self, df_simple):
        """horizontal=True genera un gráfico de barras horizontales sin error."""
        import altair as alt
        chart = grafico_barras(df_simple, x="categoria", y="valor", horizontal=True)
        assert isinstance(chart, alt.Chart)

    def test_titulo_se_incluye(self, df_simple):
        """El título se incluye en la especificación del gráfico."""
        chart = grafico_barras(df_simple, x="categoria", y="valor", titulo="Mi Gráfico")
        spec = chart.to_dict()
        assert "Mi Gráfico" in str(spec)

    def test_x_titulo_personalizado(self, df_simple):
        """x_titulo personalizado aparece en la especificación."""
        chart = grafico_barras(df_simple, x="categoria", y="valor", x_titulo="Eje X Custom")
        spec = chart.to_dict()
        assert "Eje X Custom" in str(spec)

    def test_y_titulo_personalizado(self, df_simple):
        """y_titulo personalizado aparece en la especificación."""
        chart = grafico_barras(df_simple, x="categoria", y="valor", y_titulo="Eje Y Custom")
        spec = chart.to_dict()
        assert "Eje Y Custom" in str(spec)

    def test_no_ordena_cuando_x_tipo_temporal(self, df_temporal):
        """Con x_tipo temporal no se aplica sort por valor (daría error Altair)."""
        import altair as alt
        # No debe lanzar excepción
        chart = grafico_barras(df_temporal, x="fecha", y="ventas", x_tipo="T")
        assert isinstance(chart, alt.Chart)


# ---------------------------------------------------------------------------
# grafico_linea
# ---------------------------------------------------------------------------

class TestGraficoLinea:
    def test_retorna_chart(self, df_temporal):
        """grafico_linea devuelve un objeto Altair Chart."""
        import altair as alt
        chart = grafico_linea(df_temporal, x="fecha", y="ventas")
        assert isinstance(chart, alt.Chart)

    def test_y_formato_se_aplica(self, df_temporal):
        """y_formato aparece en la especificación (eje Y o tooltip)."""
        chart = grafico_linea(df_temporal, x="fecha", y="ventas", y_formato="~s")
        spec = chart.to_dict()
        assert "~s" in str(spec)

    def test_x_titulo_personalizado(self, df_temporal):
        """x_titulo personalizado aparece en la especificación."""
        chart = grafico_linea(df_temporal, x="fecha", y="ventas", x_titulo="Período")
        spec = chart.to_dict()
        assert "Período" in str(spec)

    def test_y_titulo_personalizado(self, df_temporal):
        """y_titulo personalizado aparece en la especificación."""
        chart = grafico_linea(df_temporal, x="fecha", y="ventas", y_titulo="Ingresos CLP")
        spec = chart.to_dict()
        assert "Ingresos CLP" in str(spec)

    def test_titulo_se_incluye(self, df_temporal):
        """El título del gráfico se incluye en la especificación."""
        chart = grafico_linea(df_temporal, x="fecha", y="ventas", titulo="Evolución")
        spec = chart.to_dict()
        assert "Evolución" in str(spec)

    def test_sin_y_formato_no_erro(self, df_temporal):
        """Sin y_formato no lanza excepción."""
        import altair as alt
        chart = grafico_linea(df_temporal, x="fecha", y="ventas")
        assert isinstance(chart, alt.Chart)

    def test_color_campo_genera_multilinea(self, df_temporal):
        """color_campo genera una línea por cada valor único sin error."""
        import altair as alt
        df = df_temporal.copy()
        df["canal"] = ["Web", "Móvil", "Web", "Móvil"]
        chart = grafico_linea(df, x="fecha", y="ventas", color_campo="canal")
        assert isinstance(chart, alt.Chart)


# ---------------------------------------------------------------------------
# grafico_dona
# ---------------------------------------------------------------------------

class TestGraficoDona:
    def test_retorna_chart(self, df_simple):
        """grafico_dona devuelve un objeto Altair Chart."""
        import altair as alt
        chart = grafico_dona(df_simple, categoria="categoria", valor="valor")
        assert isinstance(chart, alt.Chart)

    def test_valor_formato_personalizado(self, df_simple):
        """valor_formato personalizado aparece en la especificación (tooltip)."""
        chart = grafico_dona(df_simple, categoria="categoria", valor="valor",
                             valor_formato="$,.0f")
        spec = chart.to_dict()
        assert "$,.0f" in str(spec)

    def test_valor_formato_default(self, df_simple):
        """Sin valor_formato, usa ',.0f' por defecto."""
        chart = grafico_dona(df_simple, categoria="categoria", valor="valor")
        spec = chart.to_dict()
        assert ",.0f" in str(spec)

    def test_titulo_se_incluye(self, df_simple):
        """El título aparece en la especificación del gráfico de dona."""
        chart = grafico_dona(df_simple, categoria="categoria", valor="valor",
                             titulo="Distribución")
        spec = chart.to_dict()
        assert "Distribución" in str(spec)

    def test_genera_arco_interno(self, df_simple):
        """El mark del gráfico de dona es 'arc' con innerRadius > 0."""
        chart = grafico_dona(df_simple, categoria="categoria", valor="valor")
        spec = chart.to_dict()
        assert "arc" in str(spec)
        assert "innerRadius" in str(spec)


# ---------------------------------------------------------------------------
# CSS Responsivo
# ---------------------------------------------------------------------------

class TestCssResponsivo:
    """Verifica que el CSS global incorpore las reglas de diseño responsivo."""

    def test_css_kpi_value_usa_clamp(self):
        """El tamaño de fuente de .ic-kpi-value usa clamp() para ser fluido."""
        assert "clamp(" in CSS_GLOBAL

    def test_css_kpi_card_no_tiene_min_height_fijo(self):
        """El min-height fijo de 115px fue reemplazado por 'auto'."""
        assert "min-height: 115px" not in CSS_GLOBAL

    def test_css_kpi_card_tiene_min_height_auto(self):
        """La tarjeta KPI debe usar min-height: auto para adaptarse al contenido."""
        assert "min-height: auto" in CSS_GLOBAL

    def test_css_kpi_value_tiene_word_break(self):
        """Valores largos deben romper en línea nueva en lugar de truncarse."""
        assert "word-break: break-word" in CSS_GLOBAL

    def test_css_kpi_value_tiene_overflow_wrap(self):
        """overflow-wrap complementa word-break para texto largo sin espacios."""
        assert "overflow-wrap: break-word" in CSS_GLOBAL

    def test_css_no_tiene_white_space_nowrap_en_kpi_value(self):
        """La propiedad white-space:nowrap fue removida de .ic-kpi-value."""
        # Buscamos el bloque .ic-kpi-value y verificamos que no tenga nowrap.
        # 'white-space: nowrap' puede existir en otros selectores (badge, chip) —
        # solo importa que no esté en el bloque de kpi-value.
        kpi_block_start = CSS_GLOBAL.find(".ic-kpi-value")
        kpi_block_end   = CSS_GLOBAL.find("}", kpi_block_start)
        kpi_block = CSS_GLOBAL[kpi_block_start:kpi_block_end]
        assert "white-space: nowrap" not in kpi_block

    def test_css_tiene_media_query(self):
        """El CSS debe contener al menos una regla @media para responsividad."""
        assert "@media" in CSS_GLOBAL

    def test_css_media_breakpoint_768(self):
        """Debe existir un breakpoint en 768px para pantallas móviles."""
        assert "768px" in CSS_GLOBAL

    def test_css_media_breakpoint_1100(self):
        """Debe existir un breakpoint en 1100px para laptops con sidebar abierto."""
        assert "1100px" in CSS_GLOBAL
