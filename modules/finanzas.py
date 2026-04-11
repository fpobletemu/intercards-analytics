"""
finanzas.py — Funciones puras de análisis financiero.

Sin dependencias de Streamlit: recibe DataFrames/listas y retorna dicts.
Usable desde app.py y desde tests.
"""
from __future__ import annotations

from typing import TypedDict


# ---------------------------------------------------------------------------
# Tipos de retorno
# ---------------------------------------------------------------------------

class EstadoResultados(TypedDict):
    ingresos_ventas: float
    ingresos_otros: float
    total_ingresos: float
    gastos_fijos: float
    gastos_variables: float
    remuneraciones: float
    recurrentes: float
    total_egresos: float
    resultado_bruto: float
    margen_pct: float          # resultado_bruto / total_ingresos * 100


class PuntoEquilibrio(TypedDict):
    ventas_necesarias: float   # ingresos necesarios para cubrir costos fijos
    pedidos_necesarios: int    # pedidos necesarios (si ticket_promedio > 0)
    costos_fijos_mes: float
    margen_contribucion_pct: float  # (1 - costos_variables / ingresos) * 100
    sueldo_dueno: float        # sueldo objetivo del dueño incluido en costos fijos


class CuotaAmortizacion(TypedDict):
    numero: int
    cuota: float       # pago total = capital + interes
    capital: float     # amortización del capital
    interes: float     # intereses del período
    saldo: float       # saldo restante después del pago


class ResumenFlujoCaja(TypedDict):
    periodo: str               # "YYYY-MM"
    ingresos: float
    egresos: float
    flujo_neto: float
    saldo_acumulado: float


# ---------------------------------------------------------------------------
# Estado de resultados (P&L)
# ---------------------------------------------------------------------------

def calcular_estado_resultados(
    ingresos_ventas: float,
    ingresos_otros: float,
    gastos_fijos: float,
    gastos_variables: float,
    remuneraciones: float,
    recurrentes: float,
) -> EstadoResultados:
    """
    Consolida ingresos y egresos en un resumen de P&L.

    Parameters
    ----------
    ingresos_ventas  : Ingresos por ventas TiendaNube (ya filtrados por período).
    ingresos_otros   : Otros ingresos puntuales + ingresos recurrentes cobrados.
    gastos_fijos     : Gastos fijos del período.
    gastos_variables : Gastos variables del período.
    remuneraciones   : Sueldos, bonos y honorarios del período.
    recurrentes      : Cuotas/subscripciones pagadas del período.
    """
    total_ingresos = ingresos_ventas + ingresos_otros
    total_egresos  = gastos_fijos + gastos_variables + remuneraciones + recurrentes
    resultado_bruto = total_ingresos - total_egresos
    margen_pct = (resultado_bruto / total_ingresos * 100) if total_ingresos > 0 else 0.0

    return EstadoResultados(
        ingresos_ventas=ingresos_ventas,
        ingresos_otros=ingresos_otros,
        total_ingresos=total_ingresos,
        gastos_fijos=gastos_fijos,
        gastos_variables=gastos_variables,
        remuneraciones=remuneraciones,
        recurrentes=recurrentes,
        total_egresos=total_egresos,
        resultado_bruto=resultado_bruto,
        margen_pct=margen_pct,
    )


# ---------------------------------------------------------------------------
# Punto de equilibrio
# ---------------------------------------------------------------------------

def calcular_punto_equilibrio(
    costos_fijos_mes: float,
    ingresos_variables_mes: float,
    costos_variables_mes: float,
    ticket_promedio: float = 0.0,
    sueldo_dueno: float = 0.0,
) -> PuntoEquilibrio:
    """
    Calcula el punto de equilibrio mensual.

    El margen de contribución se define como:
        MC% = (ingresos_variables - costos_variables) / ingresos_variables * 100

    Si MC% <= 0 retorna ventas_necesarias = inf (negocio no viable en ese período).

    Parameters
    ----------
    costos_fijos_mes         : Suma de gastos fijos + remuneraciones + recurrentes.
    ingresos_variables_mes   : Ingresos por ventas del período.
    costos_variables_mes     : Gastos variables + insumos del período.
    ticket_promedio          : Precio promedio por pedido (para calcular pedidos).
    sueldo_dueno             : Sueldo objetivo del dueño a incluir en costos fijos.
                               Permite saber cuánto hay que vender para cubrir también
                               la retribución del dueño.
    """
    costos_fijos_totales = costos_fijos_mes + sueldo_dueno

    if ingresos_variables_mes > 0:
        mc_pct = max(
            (ingresos_variables_mes - costos_variables_mes) / ingresos_variables_mes * 100,
            0.0,
        )
    else:
        mc_pct = 0.0

    if mc_pct > 0:
        ventas_necesarias = costos_fijos_totales / (mc_pct / 100)
    else:
        ventas_necesarias = float("inf")

    pedidos_necesarios = (
        int(ventas_necesarias / ticket_promedio) + 1
        if ticket_promedio > 0 and ventas_necesarias != float("inf")
        else 0
    )

    return PuntoEquilibrio(
        ventas_necesarias=ventas_necesarias,
        pedidos_necesarios=pedidos_necesarios,
        costos_fijos_mes=costos_fijos_totales,
        margen_contribucion_pct=mc_pct,
        sueldo_dueno=sueldo_dueno,
    )


# ---------------------------------------------------------------------------
# Flujo de caja mensual
# ---------------------------------------------------------------------------

def calcular_flujo_caja(
    periodos: list[str],
    ingresos_por_periodo: list[float],
    egresos_por_periodo: list[float],
    saldo_inicial: float = 0.0,
) -> list[ResumenFlujoCaja]:
    """
    Construye el flujo de caja acumulado por período.

    Parameters
    ----------
    periodos               : Lista de strings "YYYY-MM" en orden cronológico.
    ingresos_por_periodo   : Ingresos de cada período (mismo largo que 'periodos').
    egresos_por_periodo    : Egresos de cada período (mismo largo que 'periodos').
    saldo_inicial          : Saldo de caja al inicio del primer período.

    Returns
    -------
    Lista de ResumenFlujoCaja con saldo acumulado (waterfall).
    """
    if len(periodos) != len(ingresos_por_periodo) or len(periodos) != len(egresos_por_periodo):
        raise ValueError(
            "periodos, ingresos_por_periodo y egresos_por_periodo deben tener el mismo largo."
        )

    resultado: list[ResumenFlujoCaja] = []
    saldo_acum = saldo_inicial

    for periodo, ing, egr in zip(periodos, ingresos_por_periodo, egresos_por_periodo):
        flujo_neto = ing - egr
        saldo_acum += flujo_neto
        resultado.append(
            ResumenFlujoCaja(
                periodo=periodo,
                ingresos=ing,
                egresos=egr,
                flujo_neto=flujo_neto,
                saldo_acumulado=saldo_acum,
            )
        )

    return resultado


# ---------------------------------------------------------------------------
# Comisión sobre ventas
# ---------------------------------------------------------------------------

def calcular_comision_ventas(ventas_periodo: float, pct_comision: float) -> float:
    """
    Calcula el monto de comisión a pagar sobre las ventas del período.

    Parameters
    ----------
    ventas_periodo : Ingresos totales del período (base de cálculo).
    pct_comision   : Porcentaje de comisión (ej: 5 = 5 %).

    Returns
    -------
    Monto de comisión redondeado a 2 decimales.
    Retorna 0.0 si algún parámetro es <= 0.
    """
    if pct_comision <= 0 or ventas_periodo <= 0:
        return 0.0
    return round(ventas_periodo * pct_comision / 100, 2)


# ---------------------------------------------------------------------------
# Comparación presupuesto vs real
# ---------------------------------------------------------------------------

def comparar_presupuesto_vs_real(
    presupuestos: list[dict],
    gastos_reales: float,
    remuneraciones_reales: float,
    otros_reales: dict[str, float] | None = None,
) -> list[dict]:
    """
    Compara el presupuesto planificado vs los gastos reales por categoría.

    Parameters
    ----------
    presupuestos         : Lista de dicts con claves 'categoria', 'monto_presupuestado'.
    gastos_reales        : Total de gastos (fijos + variables) del período.
    remuneraciones_reales: Total de remuneraciones del período.
    otros_reales         : Dict categoría → monto para otras categorías opcionales.

    Returns
    -------
    Lista de dicts con: categoria, presupuestado, real, diferencia, desviacion_pct.
    """
    reales: dict[str, float] = {
        "Remuneraciones": remuneraciones_reales,
        "Gastos operacionales": gastos_reales,
    }
    if otros_reales:
        reales.update(otros_reales)

    resultado = []
    for p in presupuestos:
        cat = p["categoria"]
        presupuestado = float(p.get("monto_presupuestado", 0))
        real = reales.get(cat, 0.0)
        diferencia = real - presupuestado
        desviacion_pct = (
            (diferencia / presupuestado * 100) if presupuestado > 0 else 0.0
        )
        resultado.append(
            {
                "categoria": cat,
                "presupuestado": presupuestado,
                "real": real,
                "diferencia": diferencia,
                "desviacion_pct": desviacion_pct,
            }
        )

    return resultado


# ---------------------------------------------------------------------------
# Tabla de amortización francesa
# ---------------------------------------------------------------------------

def calcular_amortizacion(
    saldo_inicial: float,
    tasa_mensual_pct: float,
    plazo_meses: int,
) -> list[CuotaAmortizacion]:
    """
    Genera la tabla de amortización con el método francés (cuota fija).

    La cuota periódica fija es:
        C = P × r / (1 − (1+r)^−n)
    donde P = saldo_inicial, r = tasa_mensual_pct/100, n = plazo_meses.

    Si tasa_mensual_pct == 0 se divide el saldo en cuotas iguales sin interés.

    Parameters
    ----------
    saldo_inicial     : Capital del crédito.
    tasa_mensual_pct  : Tasa de interés mensual en % (ej: 1.5 para 1.5%).
    plazo_meses       : Número de cuotas mensuales.

    Returns
    -------
    Lista de CuotaAmortizacion con una entrada por período.
    """
    if saldo_inicial <= 0:
        raise ValueError("saldo_inicial debe ser positivo.")
    if plazo_meses <= 0:
        raise ValueError("plazo_meses debe ser >= 1.")

    r = tasa_mensual_pct / 100.0
    P = saldo_inicial
    n = plazo_meses

    if r > 0:
        cuota_fija = P * r / (1 - (1 + r) ** (-n))
    else:
        cuota_fija = P / n

    tabla: list[CuotaAmortizacion] = []
    saldo = P

    for i in range(1, n + 1):
        interes  = round(saldo * r, 2)
        capital  = round(cuota_fija - interes, 2)
        # En la última cuota ajustar para no dejar saldo residual por redondeo
        if i == n:
            capital = round(saldo, 2)
        cuota    = round(capital + interes, 2)
        saldo    = round(saldo - capital, 2)
        tabla.append(
            CuotaAmortizacion(
                numero=i,
                cuota=cuota,
                capital=capital,
                interes=interes,
                saldo=max(saldo, 0.0),
            )
        )

    return tabla


# ---------------------------------------------------------------------------
# Prorrateo de gastos anuales por período
# ---------------------------------------------------------------------------

_MESES_POR_PERIODICIDAD: dict[str, float] = {
    "mensual":     1.0,
    "bimestral":   2.0,
    "trimestral":  3.0,
    "cuatrimestral": 4.0,
    "semestral":   6.0,
    "anual":      12.0,
}


def prorratear_por_periodo(
    monto: float,
    periodicidad: str,
    periodo_destino: str = "mensual",
) -> float:
    """
    Convierte un monto pagado con cierta periodicidad a su equivalente en
    otro período (por defecto mensual).

    Útil para comparar gastos anuales (seguros, impuestos) contra ingresos mensuales.

    Parameters
    ----------
    monto           : Monto per pago en la periodicidad origen.
    periodicidad    : Frecuencia del gasto origen ('mensual', 'trimestral',
                      'semestral', 'anual', etc.).
    periodo_destino : Período al que convertir (default 'mensual').

    Returns
    -------
    float — equivalente proporcional.

    Examples
    --------
    >>> prorratear_por_periodo(1_200_000, "anual")       # → 100_000.0 / mes
    >>> prorratear_por_periodo(300_000,  "trimestral")   # → 100_000.0 / mes
    """
    origen_meses  = _MESES_POR_PERIODICIDAD.get(periodicidad.lower(), 1.0)
    destino_meses = _MESES_POR_PERIODICIDAD.get(periodo_destino.lower(), 1.0)
    # Normalizar ambos a base anual, luego escalar al destino
    monto_anual   = monto * (12.0 / origen_meses)
    return round(monto_anual / (12.0 / destino_meses), 2)

