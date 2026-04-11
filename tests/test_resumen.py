"""
test_resumen.py
===============
Pruebas unitarias para las funciones helper de modules/resumen.py.

Cubre:
  - _delta_pct        : cálculo de porcentaje de cambio
  - _delta_label      : formato de etiqueta con signo y dirección
  - _calcular_salud   : score de salud (0-5) con 5 indicadores
  - _estado_salud     : emoji + texto + color según score
  - _kpis_rango       : KPIs de un rango y su período anterior
"""

from __future__ import annotations

import pandas as pd
import pytest

from modules.resumen import _delta_pct, _delta_label, _calcular_salud, _estado_salud, _kpis_rango
from modules.utils import COLORES


# ===========================================================================
# TestDeltaPct
# ===========================================================================

class TestDeltaPct:

    def test_crecimiento_positivo(self):
        assert _delta_pct(120, 100) == pytest.approx(20.0)

    def test_decrecimiento(self):
        assert _delta_pct(80, 100) == pytest.approx(-20.0)

    def test_sin_cambio(self):
        assert _delta_pct(100, 100) == pytest.approx(0.0)

    def test_anterior_cero_retorna_none(self):
        assert _delta_pct(100, 0) is None

    def test_duplicar(self):
        assert _delta_pct(200, 100) == pytest.approx(100.0)

    def test_ambos_cero(self):
        assert _delta_pct(0, 0) is None


# ===========================================================================
# TestDeltaLabel
# ===========================================================================

class TestDeltaLabel:

    def test_positivo(self):
        label, is_pos = _delta_label(25.0)
        assert "25.0%" in label
        assert "▲" in label
        assert is_pos is True

    def test_negativo(self):
        label, is_pos = _delta_label(-15.3)
        assert "15.3%" in label
        assert "▼" in label
        assert is_pos is False

    def test_cero(self):
        label, is_pos = _delta_label(0.0)
        assert "0.0%" in label
        assert is_pos is True  # 0 is >= 0

    def test_none(self):
        label, is_pos = _delta_label(None)
        assert "sin datos" in label
        assert is_pos is None


# ===========================================================================
# TestCalcularSalud
# ===========================================================================

class TestCalcularSalud:

    @pytest.fixture
    def kpis_inv_ok(self):
        return {
            "total_productos": 50,
            "total_variantes": 100,
            "total_stock": 200,
            "productos_sin_stock": 5,
            "valor_a_precio": 1_000_000.0,
            "valor_a_costo": 600_000.0,
        }

    @pytest.fixture
    def df_inv_ok(self):
        """DataFrame de inventario con todos los costos completos."""
        return pd.DataFrame({
            "nombre": ["A", "B"],
            "costo": [100.0, 200.0],
            "stock_total": [5, 3],
        })

    def test_score_maximo_con_todo_ok(self, kpis_inv_ok, df_inv_ok):
        puntos, max_pts, items = _calcular_salud(
            kpis_inv_ok, patrimonio=500_000, df_inv=df_inv_ok, ingresos_30d=100_000
        )
        assert max_pts == 5
        assert puntos == 5
        assert all(item[0] == "ok" for item in items)

    def test_patrimonio_negativo_reduce_score(self, kpis_inv_ok, df_inv_ok):
        puntos, _, items = _calcular_salud(
            kpis_inv_ok, patrimonio=-100_000, df_inv=df_inv_ok, ingresos_30d=100_000
        )
        assert puntos == 4
        danger_items = [i for i in items if i[0] == "danger"]
        assert len(danger_items) >= 1

    def test_sin_ventas_reduce_score(self, kpis_inv_ok, df_inv_ok):
        puntos, _, items = _calcular_salud(
            kpis_inv_ok, patrimonio=500_000, df_inv=df_inv_ok, ingresos_30d=0
        )
        assert puntos == 4
        danger_items = [i for i in items if i[0] == "danger"]
        assert len(danger_items) >= 1

    def test_margen_bajo_reduce_score(self, df_inv_ok):
        kpis_margen_bajo = {
            "total_productos": 50,
            "productos_sin_stock": 5,
            "valor_a_precio": 1_000_000.0,
            "valor_a_costo": 900_000.0,  # margen=10% < 25%
        }
        puntos, _, items = _calcular_salud(
            kpis_margen_bajo, patrimonio=500_000, df_inv=df_inv_ok, ingresos_30d=100_000
        )
        assert puntos == 4
        warn_items = [i for i in items if i[0] == "warn"]
        assert len(warn_items) >= 1

    def test_mucho_sin_stock_reduce_score(self, df_inv_ok):
        kpis = {
            "total_productos": 10,
            "productos_sin_stock": 5,  # 50% > 35%
            "valor_a_precio": 1_000_000.0,
            "valor_a_costo": 600_000.0,
        }
        puntos, _, items = _calcular_salud(
            kpis, patrimonio=500_000, df_inv=df_inv_ok, ingresos_30d=100_000
        )
        assert puntos == 4

    def test_sin_inventario_df(self):
        """df_inv=None → no resta por costos incompletos (n_sin_costo=0)."""
        kpis = {
            "total_productos": 10,
            "productos_sin_stock": 2,
            "valor_a_precio": 500_000.0,
            "valor_a_costo": 300_000.0,
        }
        puntos, _, _ = _calcular_salud(
            kpis, patrimonio=100_000, df_inv=None, ingresos_30d=50_000
        )
        assert puntos == 5

    def test_score_cero_todo_mal(self):
        """Todos los indicadores negativos → score = 0."""
        kpis = {
            "total_productos": 10,
            "productos_sin_stock": 8,  # 80% sin stock
            "valor_a_precio": 1_000.0,
            "valor_a_costo": 900.0,  # margen 10%
        }
        # df_inv con productos sin costo
        df_inv = pd.DataFrame({
            "url_id": [1],
            "nombre": ["X"],
            "costo": [0.0],
            "stock_total": [0],
        })
        puntos, _, _ = _calcular_salud(
            kpis, patrimonio=-50_000, df_inv=df_inv, ingresos_30d=0
        )
        assert puntos == 0


# ===========================================================================
# TestEstadoSalud
# ===========================================================================

class TestEstadoSalud:

    def test_saludable(self):
        emoji, texto, color = _estado_salud(4, 5)
        assert emoji == "✅"
        assert texto == "Saludable"
        assert color == COLORES["ok"]

    def test_saludable_maximo(self):
        emoji, texto, color = _estado_salud(5, 5)
        assert texto == "Saludable"

    def test_atencion(self):
        emoji, texto, color = _estado_salud(3, 5)
        assert emoji == "⚠️"
        assert texto == "Atención"
        assert color == COLORES["advertencia"]

    def test_critico(self):
        emoji, texto, color = _estado_salud(1, 5)
        assert emoji == "🔴"
        assert texto == "Crítico"
        assert color == COLORES["primario"]

    def test_critico_cero(self):
        emoji, texto, color = _estado_salud(0, 5)
        assert texto == "Crítico"


# ===========================================================================
# TestKpisRango
# ===========================================================================

class TestKpisRango:
    """Verifica _kpis_rango: filtra el rango y el período anterior de igual duración."""

    @pytest.fixture
    def df_ventas_historico(self):
        return pd.DataFrame({
            "pedido_id":       [1, 2, 3, 4],
            "fecha":           pd.to_datetime(["2024-01-15", "2024-01-20",
                                               "2024-02-10", "2024-02-20"]),
            "producto":        ["A", "B", "A", "C"],
            "cantidad":        [1, 2, 1, 3],
            "precio_producto": [10_000.0, 5_000.0, 10_000.0, 8_000.0],
            "ingreso_linea":   [10_000.0, 10_000.0, 10_000.0, 24_000.0],
            "descuento":       [0.0, 0.0, 0.0, 0.0],
            "costo_envio":     [0.0, 0.0, 0.0, 0.0],
            "canal":           ["Web", "Web", "Web", "Mobile"],
            "metodo_pago":     ["MP", "MP", "MP", "MP"],
            "estado":          ["Pagado"] * 4,
            "sucursal":        ["Online"] * 4,
            "total":           [10_000.0, 10_000.0, 10_000.0, 24_000.0],
        })

    def test_retorna_dos_dicts(self, df_ventas_historico):
        ini = pd.Timestamp("2024-02-01")
        fin = pd.Timestamp("2024-02-28")
        kpis_act, kpis_ant = _kpis_rango(df_ventas_historico, ini, fin)
        assert isinstance(kpis_act, dict)
        assert isinstance(kpis_ant, dict)

    def test_kpis_actuales_solo_incluyen_rango(self, df_ventas_historico):
        ini = pd.Timestamp("2024-02-01")
        fin = pd.Timestamp("2024-02-28")
        kpis_act, _ = _kpis_rango(df_ventas_historico, ini, fin)
        # Febrero tiene 2 pedidos (ids 3 y 4)
        assert kpis_act["total_pedidos"] == 2

    def test_periodo_anterior_es_el_mes_previo(self, df_ventas_historico):
        ini = pd.Timestamp("2024-02-01")
        fin = pd.Timestamp("2024-02-29")  # 2024 bisiesto
        _, kpis_ant = _kpis_rango(df_ventas_historico, ini, fin)
        # Enero tiene 2 pedidos (ids 1 y 2)
        assert kpis_ant["total_pedidos"] == 2
