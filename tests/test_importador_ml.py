"""
test_importador_ml.py
=====================
Pruebas para la funcionalidad de importación de compras de Mercado Libre.

Cubre:
  GastosDB (nuevas funcionalidades):
    - agregar() con ref_externa
    - listar() incluye campo ref_externa
    - refs_externas_existentes() vacío y con datos
    - agregar_muchos() inserción en lote, conteo, deduplicación externa

  importador_ml.parsear_reporte_ml():
    - Parseo válido desde DataFrame
    - Parseo válido desde bytes CSV
    - Error si faltan columnas obligatorias
    - Descarta filas con fecha inválida
    - Descarta filas con monto <= 0
    - Suma precio + envío correctamente
    - Prefijos _ref y _detalle correctos

  importador_ml.filtrar_nuevos_ml():
    - Sin duplicados → todas nuevas
    - Todos duplicados → df_nuevas vacío
    - Mezcla de nuevas y duplicadas

  importador_ml.df_a_registros_gasto():
    - Estructura correcta de cada registro
    - tipo siempre Variable
    - monto es float

  Integración end-to-end:
    - CSV → parse → filtrar → insertar → verificar en BD
    - Segunda carga del mismo CSV → 0 nuevas
    - Carga parcial (algunas ya importadas)
    - Los gastos importados participan en total()
    - Los gastos importados aparecen en listar_por_tipo("Variable")
"""

from __future__ import annotations

import io
from datetime import date

import pandas as pd
import pytest

import modules.database as db_module
from modules.database import GastosDB
from modules.importador_ml import (
    COLUMNAS_REQUERIDAS,
    ErrorFormatoML,
    df_a_registros_gasto,
    filtrar_nuevos_ml,
    parsear_reporte_ml,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    """BD SQLite temporal aislada — se ejecuta en cada test."""
    tmp_db = tmp_path / "test_intercards.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()
    yield tmp_db


def _make_df_ml(filas: list[dict] | None = None) -> pd.DataFrame:
    """
    Genera un DataFrame con el esquema mínimo de un reporte de ML.
    Si 'filas' no se da, usa datos de ejemplo reales.
    """
    if filas is None:
        filas = [
            {
                "N° de compra": "2000012297575293",
                "N° de orden": "2000015778834956",
                "Fecha de compra": "31/03/2026",
                "Producto": "Silla Plegable De Plastico",
                "Precio total": "17122",
                "Costo de envío": "0",
            },
            {
                "N° de compra": "2000015773828472",
                "N° de orden": "2000015773828472",
                "Fecha de compra": "31/03/2026",
                "Producto": "Carpa Paredes Toldo Jardimex",
                "Precio total": "54990",
                "Costo de envío": "0",
            },
            {
                "N° de compra": "2000014219592748",
                "N° de orden": "2000014219592748",
                "Fecha de compra": "09/12/2025",
                "Producto": "Guillotina Metálica A4",
                "Precio total": "7444",
                "Costo de envío": "2990",
            },
        ]
    return pd.DataFrame(filas)


def _df_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serializa un DataFrame con separador ';' como bytes UTF-8."""
    buf = io.BytesIO()
    df.to_csv(buf, sep=";", index=False, encoding="utf-8-sig")
    return buf.getvalue()


# ===========================================================================
# GastosDB — nuevas funcionalidades
# ===========================================================================

class TestGastosDBRefExterna:

    def test_agregar_con_ref_externa(self):
        gdb = GastosDB()
        gid = gdb.agregar("2026-03-31", "Silla ML", 17122.0, "Variable", "ML-123")
        assert gid > 0

    def test_listar_incluye_ref_externa(self):
        gdb = GastosDB()
        gdb.agregar("2026-03-31", "Silla ML", 17122.0, "Variable", "ML-123")
        g = gdb.listar()[0]
        assert "ref_externa" in g
        assert g["ref_externa"] == "ML-123"

    def test_agregar_sin_ref_externa_es_none(self):
        gdb = GastosDB()
        gdb.agregar("2026-03-31", "Manual", 5000.0)
        g = gdb.listar()[0]
        assert g["ref_externa"] is None

    def test_listar_por_tipo_incluye_ref_externa(self):
        gdb = GastosDB()
        gdb.agregar("2026-03-31", "Silla ML", 17122.0, "Variable", "ML-999")
        g = gdb.listar_por_tipo("Variable")[0]
        assert g["ref_externa"] == "ML-999"

    def test_refs_externas_existentes_vacio(self):
        gdb = GastosDB()
        assert gdb.refs_externas_existentes() == set()

    def test_refs_externas_existentes_con_datos(self):
        gdb = GastosDB()
        gdb.agregar("2026-03-31", "A", 100.0, ref_externa="ML-001")
        gdb.agregar("2026-03-31", "B", 200.0, ref_externa="ML-002")
        refs = gdb.refs_externas_existentes()
        assert refs == {"ML-001", "ML-002"}

    def test_refs_externas_no_incluye_null(self):
        gdb = GastosDB()
        gdb.agregar("2026-03-31", "Manual sin ref", 100.0)
        gdb.agregar("2026-03-31", "Con ref", 200.0, ref_externa="ML-001")
        refs = gdb.refs_externas_existentes()
        assert None not in refs
        assert "" not in refs
        assert len(refs) == 1

    def test_agregar_muchos_retorna_conteo(self):
        gdb = GastosDB()
        registros = [
            {"fecha": "2026-03-31", "detalle": "[ML] A", "monto": 100.0,
             "tipo": "Variable", "ref_externa": "ML-001"},
            {"fecha": "2026-03-31", "detalle": "[ML] B", "monto": 200.0,
             "tipo": "Variable", "ref_externa": "ML-002"},
        ]
        n = gdb.agregar_muchos(registros)
        assert n == 2

    def test_agregar_muchos_inserta_correctamente(self):
        gdb = GastosDB()
        registros = [
            {"fecha": "2026-03-31", "detalle": "[ML] Silla", "monto": 17122.0,
             "tipo": "Variable", "ref_externa": "ML-AAA"},
        ]
        gdb.agregar_muchos(registros)
        gastos = gdb.listar()
        assert len(gastos) == 1
        g = gastos[0]
        assert g["detalle"] == "[ML] Silla"
        assert g["monto"] == 17122.0
        assert g["ref_externa"] == "ML-AAA"
        assert g["tipo"] == "Variable"

    def test_agregar_muchos_lista_vacia_retorna_cero(self):
        gdb = GastosDB()
        assert gdb.agregar_muchos([]) == 0

    def test_agregar_muchos_con_date_object(self):
        gdb = GastosDB()
        registros = [
            {"fecha": date(2026, 3, 31), "detalle": "[ML] Item",
             "monto": 5000.0, "tipo": "Variable", "ref_externa": "ML-X"},
        ]
        gdb.agregar_muchos(registros)
        g = gdb.listar()[0]
        assert g["fecha"] == "2026-03-31"

    def test_agregar_muchos_tipo_variable_por_defecto(self):
        gdb = GastosDB()
        # tipo no especificado en el dict → default "Variable"
        registros = [
            {"fecha": "2026-03-31", "detalle": "[ML] X",
             "monto": 1000.0, "ref_externa": "ML-DEF"},
        ]
        gdb.agregar_muchos(registros)
        g = gdb.listar()[0]
        assert g["tipo"] == "Variable"

    def test_agregar_muchos_persiste_multiples(self):
        gdb = GastosDB()
        n = 5
        registros = [
            {"fecha": "2026-03-31", "detalle": f"[ML] Item {i}",
             "monto": float(i * 1000), "tipo": "Variable", "ref_externa": f"ML-{i:03d}"}
            for i in range(1, n + 1)
        ]
        gdb.agregar_muchos(registros)
        assert len(gdb.listar()) == n


# ===========================================================================
# parsear_reporte_ml()
# ===========================================================================

class TestParsearReporteML:

    def test_parsea_dataframe_valido(self):
        df_raw = _make_df_ml()
        df = parsear_reporte_ml(df_raw)
        assert len(df) == 3

    def test_columnas_normalizadas_presentes(self):
        df_raw = _make_df_ml()
        df = parsear_reporte_ml(df_raw)
        for col in ["_ref", "_detalle", "_precio_total", "_envio", "_monto", "_fecha"]:
            assert col in df.columns, f"Falta columna {col}"

    def test_monto_suma_precio_mas_envio(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "09/12/2025",
            "Producto": "Guillotina",
            "Precio total": "7444",
            "Costo de envío": "2990",
        }])
        df = parsear_reporte_ml(df_raw)
        assert df.iloc[0]["_monto"] == pytest.approx(7444 + 2990)
        assert df.iloc[0]["_precio_total"] == pytest.approx(7444)
        assert df.iloc[0]["_envio"] == pytest.approx(2990)

    def test_monto_sin_envio(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "31/03/2026",
            "Producto": "Silla",
            "Precio total": "17122",
            "Costo de envío": "0",
        }])
        df = parsear_reporte_ml(df_raw)
        assert df.iloc[0]["_monto"] == pytest.approx(17122)

    def test_ref_prefijo_ml(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "  ORD999  ",
            "Fecha de compra": "31/03/2026",
            "Producto": "X",
            "Precio total": "1000",
            "Costo de envío": "0",
        }])
        df = parsear_reporte_ml(df_raw)
        assert df.iloc[0]["_ref"] == "ML-ORD999"

    def test_detalle_prefijo_ml(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "31/03/2026",
            "Producto": "Silla Roja",
            "Precio total": "1000",
            "Costo de envío": "0",
        }])
        df = parsear_reporte_ml(df_raw)
        assert df.iloc[0]["_detalle"] == "[ML] Silla Roja"

    def test_fecha_parseada_como_date(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "09/12/2025",
            "Producto": "X",
            "Precio total": "1000",
            "Costo de envío": "0",
        }])
        df = parsear_reporte_ml(df_raw)
        assert df.iloc[0]["_fecha"] == date(2025, 12, 9)

    def test_descarta_fila_con_fecha_invalida(self):
        df_raw = _make_df_ml([
            {
                "N° de compra": "C1",
                "N° de orden": "O1",
                "Fecha de compra": "NO-ES-FECHA",
                "Producto": "X",
                "Precio total": "1000",
                "Costo de envío": "0",
            },
            {
                "N° de compra": "C2",
                "N° de orden": "O2",
                "Fecha de compra": "31/03/2026",
                "Producto": "Y",
                "Precio total": "2000",
                "Costo de envío": "0",
            },
        ])
        df = parsear_reporte_ml(df_raw)
        assert len(df) == 1
        assert df.iloc[0]["_ref"] == "ML-O2"

    def test_descarta_fila_con_monto_cero(self):
        df_raw = _make_df_ml([
            {
                "N° de compra": "C1",
                "N° de orden": "O1",
                "Fecha de compra": "31/03/2026",
                "Producto": "Gratis",
                "Precio total": "0",
                "Costo de envío": "0",
            },
            {
                "N° de compra": "C2",
                "N° de orden": "O2",
                "Fecha de compra": "31/03/2026",
                "Producto": "De pago",
                "Precio total": "5000",
                "Costo de envío": "0",
            },
        ])
        df = parsear_reporte_ml(df_raw)
        assert len(df) == 1
        assert df.iloc[0]["_ref"] == "ML-O2"

    def test_descarta_fila_con_monto_negativo(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "31/03/2026",
            "Producto": "Negativo",
            "Precio total": "-100",
            "Costo de envío": "0",
        }])
        df = parsear_reporte_ml(df_raw)
        assert len(df) == 0

    def test_error_si_faltan_columnas(self):
        df_incompleto = pd.DataFrame({"Producto": ["X"], "Precio total": ["1000"]})
        with pytest.raises(ErrorFormatoML):
            parsear_reporte_ml(df_incompleto)

    def test_error_indica_columnas_faltantes(self):
        df_incompleto = pd.DataFrame({
            "N° de orden": ["O1"],
            "Fecha de compra": ["31/03/2026"],
        })
        with pytest.raises(ErrorFormatoML) as exc_info:
            parsear_reporte_ml(df_incompleto)
        msg = str(exc_info.value)
        # Al menos una columna faltante debe mencionarse en el mensaje
        assert any(col in msg for col in COLUMNAS_REQUERIDAS)

    def test_parsea_desde_bytes_csv(self):
        df_raw = _make_df_ml()
        csv_bytes = _df_to_csv_bytes(df_raw)
        buf = io.BytesIO(csv_bytes)
        df = parsear_reporte_ml(buf)
        assert len(df) == 3

    def test_columnas_extra_no_causan_error(self):
        df_raw = _make_df_ml()
        df_raw["Columna extra"] = "datos extra"
        df = parsear_reporte_ml(df_raw)
        assert len(df) == 3

    def test_precio_no_numerico_se_trata_como_cero(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "31/03/2026",
            "Producto": "X",
            "Precio total": "N/A",
            "Costo de envío": "1000",
        }])
        df = parsear_reporte_ml(df_raw)
        # Precio=0, Envío=1000 → monto=1000 > 0 → debe incluirse
        assert len(df) == 1
        assert df.iloc[0]["_precio_total"] == pytest.approx(0.0)
        assert df.iloc[0]["_monto"] == pytest.approx(1000.0)

    def test_retorna_dataframe_vacio_si_todo_invalido(self):
        df_raw = _make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "INVALIDA",
            "Producto": "X",
            "Precio total": "0",
            "Costo de envío": "0",
        }])
        df = parsear_reporte_ml(df_raw)
        assert df.empty


# ===========================================================================
# filtrar_nuevos_ml()
# ===========================================================================

class TestFiltrarNuevosML:

    def _df_con_refs(self, refs: list[str]) -> pd.DataFrame:
        filas = []
        for r in refs:
            filas.append({
                "N° de compra": "C1",
                "N° de orden": r.replace("ML-", ""),
                "Fecha de compra": "31/03/2026",
                "Producto": f"Producto {r}",
                "Precio total": "1000",
                "Costo de envío": "0",
            })
        return parsear_reporte_ml(pd.DataFrame(filas))

    def test_sin_refs_existentes_todas_nuevas(self):
        df = self._df_con_refs(["ML-001", "ML-002", "ML-003"])
        df_nuevas, df_dup = filtrar_nuevos_ml(df, set())
        assert len(df_nuevas) == 3
        assert df_dup.empty

    def test_todos_ya_existentes(self):
        df = self._df_con_refs(["ML-001", "ML-002"])
        df_nuevas, df_dup = filtrar_nuevos_ml(df, {"ML-001", "ML-002"})
        assert df_nuevas.empty
        assert len(df_dup) == 2

    def test_mezcla_nuevas_y_duplicadas(self):
        df = self._df_con_refs(["ML-001", "ML-002", "ML-003"])
        df_nuevas, df_dup = filtrar_nuevos_ml(df, {"ML-002"})
        assert len(df_nuevas) == 2
        assert len(df_dup) == 1
        assert "ML-002" not in df_nuevas["_ref"].values
        assert "ML-002" in df_dup["_ref"].values

    def test_df_vacio_retorna_ambos_vacios(self):
        df_vacio = pd.DataFrame(columns=["_ref", "_monto", "_fecha"])
        df_nuevas, df_dup = filtrar_nuevos_ml(df_vacio, {"ML-001"})
        assert df_nuevas.empty
        assert df_dup.empty

    def test_las_nuevas_no_estan_en_dup(self):
        df = self._df_con_refs(["ML-001", "ML-002", "ML-003"])
        df_nuevas, df_dup = filtrar_nuevos_ml(df, {"ML-001"})
        refs_nuevas = set(df_nuevas["_ref"])
        refs_dup = set(df_dup["_ref"])
        assert refs_nuevas.isdisjoint(refs_dup)


# ===========================================================================
# df_a_registros_gasto()
# ===========================================================================

class TestDfARegistrosGasto:

    def _df_simple(self) -> pd.DataFrame:
        return parsear_reporte_ml(_make_df_ml())

    def test_retorna_lista(self):
        registros = df_a_registros_gasto(self._df_simple())
        assert isinstance(registros, list)

    def test_conteo_igual_al_df(self):
        df = self._df_simple()
        registros = df_a_registros_gasto(df)
        assert len(registros) == len(df)

    def test_estructura_de_cada_registro(self):
        registros = df_a_registros_gasto(self._df_simple())
        claves_req = {"fecha", "detalle", "monto", "tipo", "ref_externa"}
        for r in registros:
            assert claves_req.issubset(r.keys()), f"Faltan claves en {r}"

    def test_tipo_siempre_variable(self):
        registros = df_a_registros_gasto(self._df_simple())
        for r in registros:
            assert r["tipo"] == "Variable"

    def test_monto_es_float(self):
        registros = df_a_registros_gasto(self._df_simple())
        for r in registros:
            assert isinstance(r["monto"], float)

    def test_detalle_tiene_prefijo_ml(self):
        registros = df_a_registros_gasto(self._df_simple())
        for r in registros:
            assert r["detalle"].startswith("[ML] ")

    def test_ref_tiene_prefijo_ML(self):
        registros = df_a_registros_gasto(self._df_simple())
        for r in registros:
            assert r["ref_externa"].startswith("ML-")

    def test_fecha_es_date(self):
        registros = df_a_registros_gasto(self._df_simple())
        for r in registros:
            assert isinstance(r["fecha"], date)

    def test_lista_vacia_si_df_vacio(self):
        df_vacio = parsear_reporte_ml(_make_df_ml([{
            "N° de compra": "C1",
            "N° de orden": "O1",
            "Fecha de compra": "INVALIDA",
            "Producto": "X",
            "Precio total": "0",
            "Costo de envío": "0",
        }]))
        assert df_a_registros_gasto(df_vacio) == []


# ===========================================================================
# Integración end-to-end
# ===========================================================================

class TestIntegracionImportadorML:

    def _csv_buf(self, df: pd.DataFrame | None = None) -> io.BytesIO:
        return io.BytesIO(_df_to_csv_bytes(df or _make_df_ml()))

    def test_flujo_completo_inserta_en_bd(self):
        gdb = GastosDB()
        df = parsear_reporte_ml(_make_df_ml())
        df_nuevas, _ = filtrar_nuevos_ml(df, gdb.refs_externas_existentes())
        n = gdb.agregar_muchos(df_a_registros_gasto(df_nuevas))
        assert n == 3
        assert len(gdb.listar()) == 3

    def test_segunda_carga_mismo_csv_no_duplica(self):
        gdb = GastosDB()
        # Primera importación
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        assert len(gdb.listar()) == 3
        # Segunda importación del mismo archivo
        df2 = parsear_reporte_ml(_make_df_ml())
        df_nuevas, df_dup = filtrar_nuevos_ml(df2, gdb.refs_externas_existentes())
        n = gdb.agregar_muchos(df_a_registros_gasto(df_nuevas))
        assert n == 0
        assert len(df_dup) == 3
        assert len(gdb.listar()) == 3  # sigue siendo 3, sin duplicados

    def test_carga_parcial_solo_inserta_nuevas(self):
        gdb = GastosDB()
        # Importar solo las primeras 2 filas
        df_parcial = parsear_reporte_ml(_make_df_ml().iloc[:2])
        gdb.agregar_muchos(df_a_registros_gasto(df_parcial))
        assert len(gdb.listar()) == 2
        # Segunda carga con todas las filas: solo debe insertar la 3ra
        df_full = parsear_reporte_ml(_make_df_ml())
        df_nuevas, df_dup = filtrar_nuevos_ml(df_full, gdb.refs_externas_existentes())
        n = gdb.agregar_muchos(df_a_registros_gasto(df_nuevas))
        assert n == 1
        assert len(df_dup) == 2
        assert len(gdb.listar()) == 3

    def test_gastos_ml_participan_en_total(self):
        gdb = GastosDB()
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        total_esperado = df["_monto"].sum()
        assert gdb.total() == pytest.approx(total_esperado)

    def test_gastos_ml_aparecen_como_variable(self):
        gdb = GastosDB()
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        variables = gdb.listar_por_tipo("Variable")
        assert len(variables) == 3

    def test_gastos_ml_no_aparecen_como_fijo(self):
        gdb = GastosDB()
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        fijos = gdb.listar_por_tipo("Fijo")
        assert fijos == []

    def test_gastos_ml_tienen_ref_externa(self):
        gdb = GastosDB()
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        for g in gdb.listar():
            assert g["ref_externa"] is not None
            assert g["ref_externa"].startswith("ML-")

    def test_gastos_ml_coexisten_con_gastos_manuales(self):
        gdb = GastosDB()
        gdb.agregar("2026-01-01", "Gasto manual", 50000.0, "Fijo")
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        all_gastos = gdb.listar()
        assert len(all_gastos) == 4
        manual = [g for g in all_gastos if g["ref_externa"] is None]
        importados = [g for g in all_gastos if g["ref_externa"] is not None]
        assert len(manual) == 1
        assert len(importados) == 3

    def test_total_incluye_gastos_manuales_y_ml(self):
        gdb = GastosDB()
        gdb.agregar("2026-01-01", "Manual", 10000.0, "Variable")
        df = parsear_reporte_ml(_make_df_ml())
        gdb.agregar_muchos(df_a_registros_gasto(df))
        total_ml = df["_monto"].sum()
        assert gdb.total() == pytest.approx(10000.0 + total_ml)

    def test_parseo_desde_bytes(self):
        df_raw = _make_df_ml()
        csv_bytes = _df_to_csv_bytes(df_raw)
        buf = io.BytesIO(csv_bytes)
        df = parsear_reporte_ml(buf)
        assert len(df) == 3
        gdb = GastosDB()
        gdb.agregar_muchos(df_a_registros_gasto(df))
        assert len(gdb.listar()) == 3

    def test_csv_con_columna_faltante_lanza_error_formato(self):
        df_malo = pd.DataFrame({
            "N° de orden": ["O1"],
            "Producto": ["X"],
            "Precio total": ["1000"],
        })
        csv_bytes = _df_to_csv_bytes(df_malo)
        buf = io.BytesIO(csv_bytes)
        with pytest.raises(ErrorFormatoML):
            parsear_reporte_ml(buf)

    def test_reporte_real_13_filas(self):
        """Replica exactamente el CSV de ejemplo con 13 filas del reporte real."""
        filas = [
            ("2000015778834956", "31/03/2026", "Silla Plegable De Plastico Metal Camping", "17122", "0"),
            ("2000015778834978", "31/03/2026", "Silla Plegable De Plastico Metal Camping", "17122", "0"),
            ("2000015778833408", "31/03/2026", "Silla Plegable De Plastico Metal Camping", "17122", "0"),
            ("2000015778835016", "31/03/2026", "Silla Plegable De Plastico Metal Camping", "17122", "0"),
            ("2000015773828472", "31/03/2026", "Carpa Paredes Toldo Jardimex Mkz 3x3", "54990", "0"),
            ("2000014219592748", "09/12/2025", "Guillotina Metálica A4 30cm", "7444", "2990"),
            ("2000015778842848", "31/03/2026", "Mesa Rectangular Plegable 180x74 Cm", "22990", "0"),
            ("2000015010749462", "04/02/2026", "Rollo Etiquetas Sato Mx-6600", "4193", "2990"),
            ("2000015771482458", "30/03/2026", "Toldo Jardin Plegable Impermeable 3x3", "47990", "0"),
            ("2000015405827058", "05/03/2026", "Carpeta Con Cierre Para Tcg Playguard", "25990", "0"),
            ("2000015778868854", "31/03/2026", "Mantel Forro En Spandex Para Mesa", "20133", "0"),
            ("2000014209801226", "09/12/2025", "Etiquetas Térmicas Autoadhesivas Rollo", "40000", "0"),
            ("2000015771511966", "30/03/2026", "Mesa Rectangular Plegable 180x74 Cm", "22990", "0"),
        ]
        data = [{
            "N° de compra": "C1",
            "N° de orden": f[0],
            "Fecha de compra": f[1],
            "Producto": f[2],
            "Precio total": f[3],
            "Costo de envío": f[4],
        } for f in filas]
        df_raw = pd.DataFrame(data)
        df = parsear_reporte_ml(df_raw)
        assert len(df) == 13
        # Todos deben tener fecha válida
        assert df["_fecha"].notna().all()
        # Todos deben tener monto > 0
        assert (df["_monto"] > 0).all()
        # Verificar suma total: 17122*4 + 54990 + (7444+2990) + 22990 + (4193+2990) + 47990 + 25990 + 20133 + 40000 + 22990
        total_esperado = (
            17122 * 4 + 54990 + (7444 + 2990) + 22990 + (4193 + 2990)
            + 47990 + 25990 + 20133 + 40000 + 22990
        )
        assert df["_monto"].sum() == pytest.approx(total_esperado)
        # Insertar en BD y verificar
        gdb = GastosDB()
        gdb.agregar_muchos(df_a_registros_gasto(df))
        assert len(gdb.listar()) == 13
        assert gdb.total() == pytest.approx(total_esperado)
