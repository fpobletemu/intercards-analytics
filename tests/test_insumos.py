"""
test_insumos.py
===============
Pruebas unitarias para la lógica pura de modules/insumos.py.

Se testea únicamente calcular_costo_empaque_por_pedido() porque es la única
función sin efectos secundarios del módulo. El render de UI de Streamlit
se verifica manualmente.
"""

import pytest

from modules.insumos import calcular_costo_empaque_por_pedido


# ---------------------------------------------------------------------------
# calcular_costo_empaque_por_pedido
# ---------------------------------------------------------------------------

class TestCalcularCostoEmpaquePorPedido:
    """Verifica el cálculo del costo de empaque por pedido."""

    def test_kit_simple(self):
        # 2 bolsas × $500 + 1 caja × $800 = $1800
        items = [
            {"costo_unitario": 500.0, "unidades_por_pedido": 2},
            {"costo_unitario": 800.0, "unidades_por_pedido": 1},
        ]
        assert calcular_costo_empaque_por_pedido(items) == 1800.0

    def test_kit_vacio_retorna_cero(self):
        assert calcular_costo_empaque_por_pedido([]) == 0.0

    def test_unidades_cero_no_suma(self):
        # Insumo incluido en la lista pero con 0 unidades
        items = [
            {"costo_unitario": 500.0, "unidades_por_pedido": 0},
            {"costo_unitario": 300.0, "unidades_por_pedido": 2},
        ]
        assert calcular_costo_empaque_por_pedido(items) == 600.0

    def test_resultado_redondeado_dos_decimales(self):
        items = [{"costo_unitario": 333.333, "unidades_por_pedido": 3}]
        result = calcular_costo_empaque_por_pedido(items)
        assert result == round(333.333 * 3, 2)

    def test_costo_unitario_cero_no_suma(self):
        items = [
            {"costo_unitario": 0.0, "unidades_por_pedido": 5},
            {"costo_unitario": 200.0, "unidades_por_pedido": 1},
        ]
        assert calcular_costo_empaque_por_pedido(items) == 200.0

    def test_varios_insumos_grandes(self):
        # Escenario real: 1 bolsa + 1 caja + 1 papel burbuja
        items = [
            {"costo_unitario": 350.0, "unidades_por_pedido": 1},
            {"costo_unitario": 1200.0, "unidades_por_pedido": 1},
            {"costo_unitario": 150.0, "unidades_por_pedido": 2},
        ]
        # 350 + 1200 + 300 = 1850
        assert calcular_costo_empaque_por_pedido(items) == 1850.0

    def test_claves_faltantes_se_tratan_como_cero(self):
        # Dicts incompletos no deben lanzar excepción
        items = [{"costo_unitario": 500.0}]  # sin unidades_por_pedido
        assert calcular_costo_empaque_por_pedido(items) == 0.0

    def test_retorna_float(self):
        items = [{"costo_unitario": 100, "unidades_por_pedido": 3}]
        result = calcular_costo_empaque_por_pedido(items)
        assert isinstance(result, float)
