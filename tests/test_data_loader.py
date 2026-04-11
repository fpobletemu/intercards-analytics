"""
test_data_loader.py
===================
Pruebas unitarias para modules/data_loader.py

Cubre:
  - _limpiar_numero  : conversión de strings a float (formatos EU y US)
  - _normalizar_fecha: conversión de strings a datetime
  - cargar_ventas    : schema de salida, tipos y lógica de propagación
  - cargar_inventario: schema de salida, tipos y stock_total
  - FileNotFoundError cuando no existen archivos
"""

import tempfile
from pathlib import Path
from textwrap import dedent

import pandas as pd
import pytest

from modules.data_loader import (
    _limpiar_numero,
    _normalizar_fecha,
    cargar_inventario,
    cargar_ventas,
)


# ---------------------------------------------------------------------------
# _limpiar_numero
# ---------------------------------------------------------------------------

class TestLimpiarNumero:
    def test_formato_europeo_con_miles_y_decimal(self):
        s = pd.Series(["1.234,56"])
        result = _limpiar_numero(s)
        assert abs(result.iloc[0] - 1234.56) < 0.001

    def test_formato_europeo_entero_con_miles(self):
        s = pd.Series(["34.990,00"])
        result = _limpiar_numero(s)
        assert abs(result.iloc[0] - 34990.0) < 0.001

    def test_formato_americano_con_miles(self):
        s = pd.Series(["1,234.56"])
        result = _limpiar_numero(s)
        # Detecta como NO europeo (no termina en ,\d\d), elimina coma
        assert abs(result.iloc[0] - 1234.56) < 0.001

    def test_entero_simple(self):
        s = pd.Series(["1000"])
        result = _limpiar_numero(s)
        assert result.iloc[0] == 1000.0

    def test_vacio_y_nan_retornan_cero(self):
        s = pd.Series(["", "nan", None])
        result = _limpiar_numero(s)
        assert (result == 0.0).all()

    def test_string_invalido_retorna_cero(self):
        s = pd.Series(["abc"])
        result = _limpiar_numero(s)
        assert result.iloc[0] == 0.0

    def test_retorna_serie_float(self):
        s = pd.Series(["100,00"])
        result = _limpiar_numero(s)
        assert result.dtype == float

    def test_serie_mixta_europea(self):
        # Si al menos uno tiene formato europeo, todos se convierten como europeos
        s = pd.Series(["1.000,00", "2.500,99", "300,00"])
        result = _limpiar_numero(s)
        assert abs(result.iloc[0] - 1000.0) < 0.001
        assert abs(result.iloc[1] - 2500.99) < 0.001
        assert abs(result.iloc[2] - 300.0) < 0.001


# ---------------------------------------------------------------------------
# _normalizar_fecha
# ---------------------------------------------------------------------------

class TestNormalizarFecha:
    def test_formato_iso(self):
        s = pd.Series(["2024-01-15"])
        result = _normalizar_fecha(s)
        assert result.iloc[0] == pd.Timestamp("2024-01-15")

    def test_formato_ddmmyyyy(self):
        s = pd.Series(["15/01/2024"])
        result = _normalizar_fecha(s)
        assert result.iloc[0] == pd.Timestamp("2024-01-15")

    def test_vacio_retorna_nat(self):
        s = pd.Series([""])
        result = _normalizar_fecha(s)
        assert pd.isna(result.iloc[0])

    def test_invalido_retorna_nat(self):
        s = pd.Series(["no-es-fecha"])
        result = _normalizar_fecha(s)
        assert pd.isna(result.iloc[0])

    def test_retorna_datetime_dtype(self):
        s = pd.Series(["2024-06-01"])
        result = _normalizar_fecha(s)
        assert pd.api.types.is_datetime64_any_dtype(result)


# ---------------------------------------------------------------------------
# cargar_ventas – schema y tipos
# ---------------------------------------------------------------------------

# Nombres de columnas del CSV de ventas (exactamente como los exporta Tiendanube)
_CABECERA_VENTAS = (
    "Número de pedido;Correo electrónico;Fecha;Estado del pedido;Estado del pago;"
    "Estado del envío;Moneda;Subtotal de productos;Descuento;Costo de envío;Total;"
    "Nombre del comprador;INE / CUIT;Teléfono;Nombre para envío;Teléfono para envío;"
    "Dirección;Ciudad;Código postal;Estado;País;Forma de envío;Método de pago;"
    "Cupón de descuento;Notas del comprador;Notas del vendedor;Fecha de pago;"
    "Fecha de envío;Nombre del producto;Precio del producto;Cantidad del producto;"
    "SKU;Canal;Código de seguimiento del envío;"
    "Identificador de la transacción en el método de pago;"
    "Identificador del pedido;Producto Físico;Persona que registró la venta;"
    "Sucursal de venta;Vendedor;Fecha y hora de cancelación;Motivo de cancelación"
)

_FILA_VENTAS_1 = (
    "1001;;15/01/2024;Archivado;Pago;Enviado;CLP;20000;0;1990;21990;"
    "Juan Pérez;;;;;;;Santiago;;RM;Chile;;Tarjeta;;;;"
    "15/01/2024;16/01/2024;Pokemon A EN;10.000,00;2;"
    "PA-EN-001;Web;;;;Sí;;Mirador;;"
)

_FILA_VENTAS_2 = (
    ";;;;;;;;;;;"
    ";;;;;;;;;;;;;"
    ";;Pokemon B ESP;5.000,00;1;"
    "PB-ESP-001;Web;;;;"
)


@pytest.fixture
def csv_ventas_temp(tmp_path):
    """Crea un CSV de ventas temporal con 1 pedido y 2 productos."""
    # Contar columnas del encabezado
    cols = _CABECERA_VENTAS.split(";")
    num_cols = len(cols)

    def _pad(row: str) -> str:
        parts = row.split(";")
        while len(parts) < num_cols:
            parts.append("")
        return ";".join(parts[:num_cols])

    contenido = (
        _CABECERA_VENTAS + "\n"
        + _pad(_FILA_VENTAS_1) + "\n"
        + _pad(_FILA_VENTAS_2) + "\n"
    )
    ruta = tmp_path / "ventas-test.csv"
    ruta.write_text(contenido, encoding="latin-1")
    return ruta


class TestCargarVentas:
    COLUMNAS_OBLIGATORIAS = [
        "pedido_id", "fecha", "estado_pedido", "producto",
        "precio_producto", "cantidad", "ingreso_linea",
        "canal", "region", "metodo_pago", "descuento",
        "costo_envio", "total",
    ]

    def test_columnas_presentes(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        for col in self.COLUMNAS_OBLIGATORIAS:
            assert col in df.columns, f"Falta columna: {col}"

    def test_ingreso_linea_calculado(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        # ingreso_linea = precio_producto * cantidad
        for _, row in df.iterrows():
            esperado = row["precio_producto"] * row["cantidad"]
            assert abs(row["ingreso_linea"] - esperado) < 0.01

    def test_pedido_id_propagado(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        # Ambas líneas deben tener pedido_id = 1001
        assert (df["pedido_id"] == 1001).all()

    def test_fecha_es_datetime(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        assert pd.api.types.is_datetime64_any_dtype(df["fecha"])

    def test_precio_producto_es_float(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        assert df["precio_producto"].dtype == float

    def test_cantidad_es_int(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        assert pd.api.types.is_integer_dtype(df["cantidad"])

    def test_sin_filas_vacias_de_producto(self, csv_ventas_temp):
        df = cargar_ventas(csv_ventas_temp)
        assert df["producto"].notna().all()
        assert (df["producto"].str.strip() != "").all()

    def test_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            cargar_ventas(tmp_path / "archivo_inexistente.csv")


# ---------------------------------------------------------------------------
# cargar_inventario – schema y tipos
# ---------------------------------------------------------------------------

_CABECERA_INV = (
    "Identificador de URL;Nombre;Categorías;Nombre de propiedad 1;"
    "Valor de propiedad 1;Nombre de propiedad 2;Valor de propiedad 2;"
    "Nombre de propiedad 3;Valor de propiedad 3;Precio;Precio promocional;"
    "Peso (kg);Alto (cm);Ancho (cm);Profundidad (cm);Stock (Mirador);"
    "Stock (INTERCARDS Centro);SKU;Código de barras;"
    "Mostrar en mi tienda en línea;Envío sin cargo;Descripción;Tags;"
    "Título para SEO;Descripción para SEO;Marca;Producto Físico;"
    "MPN (Número de pieza del fabricante);Sexo;Rango de edad;Costo"
)

_FILA_INV_1 = (
    "pa;Pokemon A;TCG > Pokemon > Inglés;Idioma;EN;;;;10.000,00;9.000,00;"
    "0,1;0,5;6,3;8,8;5;3;PA-EN-001;;Sí;No;Desc A;pokemon;"
    "SEO A;SEO desc A;TCG A;Sí;;;5.000,00"
)

_FILA_INV_2 = (
    ";Pokemon A;;Idioma;ESP;;;;8.000,00;7.000,00;"
    "0,1;0,5;6,3;8,8;2;1;PA-ESP-001;;Sí;No;;;"
    ";;TCG A;Sí;;;4.000,00"
)

_FILA_INV_3 = (
    "pb;Pokemon B;TCG > Pokemon > Inglés;Idioma;EN;;;;15.000,00;;"
    "0,1;0,5;6,3;8,8;0;0;PB-EN-001;;Sí;No;Desc B;pokemon;"
    "SEO B;SEO desc B;TCG B;Sí;;;8.000,00"
)


@pytest.fixture
def csv_inventario_temp(tmp_path):
    """Crea un CSV de inventario temporal con 1 producto multilingüe + 1 simple."""
    cols = _CABECERA_INV.split(";")
    num_cols = len(cols)

    def _pad(row: str) -> str:
        parts = row.split(";")
        while len(parts) < num_cols:
            parts.append("")
        return ";".join(parts[:num_cols])

    contenido = (
        _CABECERA_INV + "\n"
        + _pad(_FILA_INV_1) + "\n"
        + _pad(_FILA_INV_2) + "\n"
        + _pad(_FILA_INV_3) + "\n"
    )
    ruta = tmp_path / "tiendanube-test.csv"
    ruta.write_text(contenido, encoding="latin-1")
    return ruta


class TestCargarInventario:
    COLUMNAS_OBLIGATORIAS = [
        "url_id", "nombre", "prop1_valor", "categorias",
        "precio", "costo", "stock_mirador", "stock_centro", "stock_total",
    ]

    def test_columnas_presentes(self, csv_inventario_temp):
        df = cargar_inventario(csv_inventario_temp)
        for col in self.COLUMNAS_OBLIGATORIAS:
            assert col in df.columns, f"Falta columna: {col}"

    def test_stock_total_es_suma(self, csv_inventario_temp):
        df = cargar_inventario(csv_inventario_temp)
        assert (df["stock_total"] == df["stock_mirador"] + df["stock_centro"]).all()

    def test_url_id_propagado(self, csv_inventario_temp):
        df = cargar_inventario(csv_inventario_temp)
        # La segunda fila (variante ESP de Pokemon A) debe tener url_id="pa"
        assert df.loc[1, "url_id"] == "pa"

    def test_nombre_propagado(self, csv_inventario_temp):
        df = cargar_inventario(csv_inventario_temp)
        assert df.loc[1, "nombre"] == "Pokemon A"

    def test_precio_es_float(self, csv_inventario_temp):
        df = cargar_inventario(csv_inventario_temp)
        assert df["precio"].dtype == float

    def test_stock_es_int(self, csv_inventario_temp):
        df = cargar_inventario(csv_inventario_temp)
        assert pd.api.types.is_integer_dtype(df["stock_total"])

    def test_file_not_found(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            cargar_inventario(tmp_path / "archivo_inexistente.csv")
