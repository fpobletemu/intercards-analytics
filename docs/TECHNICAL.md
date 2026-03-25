# Intercards Analytics — Documentación Técnica

## 1. Descripción general

Intercards Analytics es una aplicación web local construida con **Streamlit** para la gestión y análisis de datos de la tienda **Intercards** (TCG). Permite:

- Importar archivos CSV exportados desde **Tiendanube** (ventas e inventario).
- Calcular KPIs de ventas, inventario y finanzas.
- Registrar y gestionar gastos, ingresos, inversiones, activos e insumos.
- Editar el inventario en masa y exportarlo de vuelta en formato Tiendanube.
- Visualizar el flujo financiero del período seleccionado con desglose de envíos e ingresos externos.

---

## 2. Arquitectura general

```
┌─────────────────────────────────────────────────────────────────┐
│                          app.py (UI)                            │
│  Streamlit multi-tab: sidebar + 8 pestañas                      │
│  ┌───────────┬──────────┬──────────┬──────────┬──────────────┐  │
│  │ Resumen   │ Ventas   │Inventario│  Editor  │   Gastos     │  │
│  └─────┬─────┴────┬─────┴────┬─────┴────┬─────┴────┬─────────┘  │
│        │          │          │          │          │              │
│  ┌─────▼─────┐    │    ┌─────▼─────┐    │    ┌─────▼─────────┐  │
│  │ resumen.py│    │    │kpis_inv..│    │    │  database.py  │  │
│  └───────────┘    │    └───────────┘    │    └───────────────┘  │
│             ┌─────▼────────────────┐    │                        │
│             │   kpis_ventas.py     │    │                        │
│             └──────────────────────┘  ┌─▼──────────────────┐   │
│                                       │editor_inventario.py│   │
│  ┌────────────────────────────────────┴────────────────────┐   │
│  │              data_loader.py (carga CSV)                 │   │
│  └─────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────-┘
                           │
                  ┌────────▼────────┐
                  │  data/          │
                  │  ventas-*.csv   │
                  │  tiendanube-*.csv│
                  │  intercards.db  │
                  └─────────────────┘
```

### Flujo de datos principal

```
Tiendanube (CSV exportado)
        │
        ▼
data_loader.cargar_ventas()      data_loader.cargar_inventario()
        │                                     │
        ▼                                     ▼
 df_ventas (DataFrame)              df_inventario (DataFrame)
  • pedido_id propagado               • stock_total calculado
  • precios normalizados              • prop1/2/3 normalizados
  • fechas → datetime                 • precio_promo unificado
        │                                     │
        ├──► kpis_ventas.calcular_kpis_globales()
        ├──► kpis_ventas.ventas_por_periodo()
        ├──► kpis_ventas.ventas_por_producto()
        │
        └──► kpis_inventario.calcular_kpis_globales_inv()
             kpis_inventario.stock_por_categoria()
             kpis_inventario.rotacion_inventario()
                     │
                     ▼
            editor_inventario.exportar_tiendanube()
                     │
                     ▼
            inventario_tiendanube.csv  →  re-import a Tiendanube
```

---

## 3. Descripción de módulos

### `app.py`
Punto de entrada. Gestiona:
- Carga de datos desde sidebar (subida de archivos, selector de snapshot).
- Filtro global de fechas (8 presets + rango personalizado + granularidad).
- Renderizado de todas las pestañas llamando a los módulos.
- Estado de sesión (`st.session_state`) para período activo, snapshots seleccionados, caja, etc.

Variables clave de sesión:
| Variable | Tipo | Descripción |
|----------|------|-------------|
| `gf_inicio` | `date` | Inicio del período activo |
| `gf_fin` | `date` | Fin del período activo |
| `granularidad` | `str` | `"D"`, `"W"`, `"ME"`, `"QE"`, `"YE"` |
| `snap_sel_id` | `int` | ID del snapshot activo |

---

### `modules/data_loader.py`

Responsable de cargar y normalizar los archivos CSV de Tiendanube.

#### `cargar_ventas(ruta=None) → pd.DataFrame`
- Abre el CSV con `sep=";"`, `encoding="latin-1"`.
- Propaga `pedido_id` por grupo (ffill/bfill) para manejar multi-línea.
- Normaliza precios (`1.234,56` → `float`), fechas (`dayfirst=True`).
- Calcula `ingreso_linea = precio_producto × cantidad`.
- Columnas de resultado relevantes:

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `pedido_id` | int | Identificador único de pedido |
| `fecha` | datetime | Fecha de creación del pedido |
| `producto` | str | Nombre de producto + variante |
| `precio_producto` | float | Precio unitario |
| `cantidad` | int | Unidades por línea |
| `ingreso_linea` | float | `precio_producto × cantidad` |
| `descuento` | float | Descuento del pedido (deduplicado) |
| `costo_envio` | float | Costo de envío cobrado al cliente (deduplicado) |
| `total` | float | Total del pedido (deduplicado) |
| `canal` | str | Web / Móvil / nombre de sucursal física |
| `region` | str | Región geográfica del comprador |
| `metodo_pago` | str | Tarjeta / Transferencia / etc. |
| `sucursal` | str | Mirador / Centro / etc. |

#### `cargar_inventario(ruta=None) → pd.DataFrame`
- Propaga `nombre`, `url_id`, `descripcion` por grupo de URL para manejar variantes.
- Calcula `stock_total = stock_mirador + stock_centro`.
- Columnas relevantes:

| Columna | Tipo | Descripción |
|---------|------|-------------|
| `url_id` | str | Identificador único del producto (slug URL) |
| `nombre` | str | Nombre del producto |
| `idioma` | str | Prop. 1 (ej: EN / ESP) |
| `precio` | float | Precio de venta |
| `precio_promo` | float | Precio promocional (NaN si no aplica) |
| `costo` | float | Costo de adquisición |
| `stock_mirador` | int | Stock en sucursal Mirador |
| `stock_centro` | int | Stock en sucursal Centro |
| `stock_total` | int | `stock_mirador + stock_centro` |

---

### `modules/kpis_ventas.py`

Todas las funciones reciben el DataFrame de ventas normalizado.

#### `calcular_kpis_globales(df) → dict`
```python
{
    "total_ingresos":      float,  # ingreso_linea.sum() + costo_envio_total
    "total_pedidos":       int,    # pedido_id.nunique()
    "total_unidades":      int,    # cantidad.sum()
    "ticket_promedio":     float,  # total_ingresos / total_pedidos
    "descuento_total":     float,  # sum dedup por pedido
    "costo_envio_total":   float,  # sum dedup por pedido
    "productos_distintos": int,    # producto.nunique()
    "canales":             list,   # sorted unique canales
}
```

> **Nota**: `total_ingresos` incluye el costo de envío cobrado al cliente. Para obtener solo ingresos por productos, calcular `total_ingresos - costo_envio_total`.

#### `ventas_por_periodo(df, periodo="ME") → pd.DataFrame`
Columnas: `periodo`, `ingresos`, `pedidos`, `unidades`, `ticket_prom`.
- Soporta `"D"` (día), `"W"` (semana), `"ME"` (mes), `"QE"` (trimestre), `"YE"` (año).
- Internamente mapea a alias de `to_period()` para compatibilidad con Pandas 3.x.

#### `filtrar_por_fechas(df, fecha_inicio=None, fecha_fin=None) → pd.DataFrame`
Filtra incluyendo todo el día final (normaliza a `fecha_fin + 1 día`).

---

### `modules/kpis_inventario.py`

#### `calcular_kpis_globales_inv(df) → dict`
```python
{
    "total_productos":     int,   # url_id.nunique()
    "total_variantes":     int,   # len(df)
    "total_stock":         int,   # stock_total.sum()
    "stock_mirador":       int,
    "stock_centro":        int,
    "productos_sin_stock": int,   # deduplicado por url_id
    "valor_a_precio":      float, # stock_total × precio_efectivo
    "valor_a_costo":       float, # stock_total × costo
}
```

`precio_efectivo` usa `precio_promo` cuando está disponible y es > 0.

---

### `modules/editor_inventario.py`

#### `exportar_tiendanube(df, ruta_original=None) → pd.DataFrame`
- Si existe CSV original, lo usa como base (preserva campos no editables como descripciones HTML, SEO).
- Sobrescribe solo las columnas editables: precios, stock, costos, SKU, nombre, dimensiones.
- La primera variante de cada producto lleva el `url_id`; las demás lo dejan vacío (requisito Tiendanube).

#### Constantes
- `COLUMNAS_EXPORTAR`: mapeo `columna_interna → nombre_columna_Tiendanube`.
- `CONFIG_COLUMNAS`: configuración de cada columna para la UI (label, tipo, editable).

---

### `modules/resumen.py`

Renderiza el panel de salud financiera. Lee de todas las fuentes y presenta:
- **KPIs globales** (sin filtro de período): patrimonio, caja, inventario, activos.
- **KPIs del período** (filtrados por `gf_inicio`/`gf_fin`):
  - `_ventas_per` = `kpis_sel["total_ingresos"]`
  - `_envio_per` = `kpis_sel["costo_envio_total"]`
  - `_ing_extra_per` = `IngresosDB.total(fi, ff) + IngresosRecurrentesDB.total_cobrado(fi, ff)`
  - `_gastos_per` = `GastosDB.total(fi, ff)`
  - `_recur_per` = `RecurrentesDB.total_pagado(fi, ff)`
  - `_flujo_neto_per` = `(ventas + ing_extra) - (gastos + recurrentes)`

---

### `modules/database.py`

Capa de persistencia SQLite. Todas las clases son stateless (crean conexión por operación).

#### Clases principales

| Clase | Tabla(s) | Métodos clave |
|-------|----------|---------------|
| `GastosDB` | `gastos` | `agregar`, `listar(fi, ff)`, `listar_por_tipo(tipo, fi, ff)`, `actualizar`, `eliminar`, `total(fi, ff)`, `total_por_tipo` |
| `IngresosDB` | `ingresos` | `agregar`, `listar(fi, ff)`, `listar_por_tipo(tipo, fi, ff)`, `actualizar`, `eliminar`, `total(fi, ff)`, `total_por_tipo` |
| `InversionesDB` | `inversiones` | `agregar`, `listar`, `marcar_recibido`, `actualizar`, `eliminar`, `total`, `total_pendiente` |
| `ActivosDB` | `activos` | `agregar`, `listar`, `actualizar`, `eliminar`, `total` |
| `InsumosDB` | `insumos` + `insumos_movimientos` | `agregar`, `registrar_movimiento`, `listar`, `total_stock`, `valor_total` |
| `RecurrentesDB` | `gastos_recurrentes` + `gastos_recurrentes_cuotas` | `agregar`, `listar`, `listar_cuotas`, `marcar_cuota`, `total_pagado(fi, ff)`, `total_proyectado` |
| `IngresosRecurrentesDB` | `ingresos_recurrentes` + `ingresos_recurrentes_cobros` | Análogo a `RecurrentesDB` para ingresos |
| `InventarioEditsDB` | `inventario_edits` + `inventario_meta` | `guardar`, `aplicar`, `limpiar`, `hay_cambios`, `cantidad_cambios` |
| `SnapshotDB` | `snapshots` | `crear`, `listar`, `obtener`, `eliminar` |
| `config_get/config_set` | `config` | funciones libres para pares clave-valor |

#### Filtrado por fechas

Los métodos `listar()`, `listar_por_tipo()` y `total()` de `GastosDB` e `IngresosDB` aceptan parámetros opcionales:
```python
listar(fecha_inicio: str | None = None, fecha_fin: str | None = None)
```
El filtrado se hace con `WHERE fecha >= ? AND fecha <= ?` en SQL.

---

## 4. Modelo de base de datos

```
gastos
  id           INTEGER PK AUTOINCREMENT
  fecha        TEXT NOT NULL            -- formato ISO: "YYYY-MM-DD"
  detalle      TEXT NOT NULL
  tipo         TEXT DEFAULT 'Variable'  -- "Fijo" | "Variable"
  monto        REAL NOT NULL CHECK > 0

inversiones
  id           INTEGER PK AUTOINCREMENT
  fecha        TEXT NOT NULL
  descripcion  TEXT NOT NULL
  monto        REAL NOT NULL CHECK > 0
  estado       TEXT DEFAULT 'Pendiente' -- "Pendiente" | "Recibido"

activos
  id           INTEGER PK AUTOINCREMENT
  fecha_compra TEXT NOT NULL
  nombre       TEXT NOT NULL
  categoria    TEXT DEFAULT 'Equipos'   -- "Equipos" | "Tecnología" | "Mobiliario" | ...
  costo        REAL NOT NULL CHECK > 0
  descripcion  TEXT DEFAULT ''

insumos
  id             INTEGER PK AUTOINCREMENT
  nombre         TEXT NOT NULL
  tipo           TEXT DEFAULT 'Bolsa'
  tamaño         TEXT DEFAULT ''
  costo_unitario REAL NOT NULL CHECK > 0
  stock_actual   INTEGER DEFAULT 0

insumos_movimientos
  id         INTEGER PK AUTOINCREMENT
  insumo_id  INTEGER NOT NULL FK→insumos
  fecha      TEXT NOT NULL
  tipo       TEXT NOT NULL               -- "compra" | "uso"
  cantidad   INTEGER NOT NULL CHECK > 0
  nota       TEXT DEFAULT ''

gastos_recurrentes
  id              INTEGER PK AUTOINCREMENT
  detalle         TEXT NOT NULL
  tipo            TEXT DEFAULT 'Fijo'
  periodicidad    TEXT DEFAULT 'mensual' -- "mensual" | "anual"
  monto_base      REAL NOT NULL CHECK > 0
  fecha_inicio    TEXT NOT NULL
  cuotas_totales  INTEGER DEFAULT 12 CHECK >= 1
  activo          INTEGER DEFAULT 1      -- 1 = activo, 0 = pausado
  modalidad       TEXT DEFAULT 'credito' -- "credito" | "subscripcion"
  monto_total     REAL DEFAULT 0
  fecha_fin       TEXT                   -- NULL = sin fecha de término

gastos_recurrentes_cuotas
  id              INTEGER PK AUTOINCREMENT
  recurrente_id   INTEGER NOT NULL FK→gastos_recurrentes ON DELETE CASCADE
  numero_cuota    INTEGER NOT NULL
  fecha           TEXT NOT NULL
  monto           REAL NOT NULL CHECK > 0
  estado          TEXT DEFAULT 'pendiente' -- "pendiente" | "pagado"

ingresos
  id      INTEGER PK AUTOINCREMENT
  fecha   TEXT NOT NULL
  detalle TEXT NOT NULL
  tipo    TEXT DEFAULT 'Variable'  -- "Fijo" | "Variable"
  monto   REAL NOT NULL CHECK > 0

ingresos_recurrentes
  id              INTEGER PK AUTOINCREMENT
  detalle         TEXT NOT NULL
  tipo            TEXT DEFAULT 'Fijo'
  periodicidad    TEXT DEFAULT 'mensual'
  monto_base      REAL NOT NULL CHECK > 0
  fecha_inicio    TEXT NOT NULL
  cuotas_totales  INTEGER DEFAULT 12
  activo          INTEGER DEFAULT 1
  modalidad       TEXT DEFAULT 'credito'
  monto_total     REAL DEFAULT 0
  fecha_fin       TEXT

ingresos_recurrentes_cobros
  id              INTEGER PK AUTOINCREMENT
  recurrente_id   INTEGER NOT NULL FK→ingresos_recurrentes ON DELETE CASCADE
  numero_cobro    INTEGER NOT NULL
  fecha           TEXT NOT NULL
  monto           REAL NOT NULL CHECK > 0
  estado          TEXT DEFAULT 'pendiente'

inventario_edits
  snapshot_id INTEGER NOT NULL DEFAULT 0  -- FK→snapshots.id
  fila        INTEGER NOT NULL
  columna     TEXT NOT NULL
  valor       TEXT
  PRIMARY KEY (snapshot_id, fila, columna)

inventario_meta
  snapshot_id INTEGER NOT NULL DEFAULT 0
  clave       TEXT NOT NULL               -- ej: "n_filas"
  valor       TEXT NOT NULL
  PRIMARY KEY (snapshot_id, clave)

snapshots
  id              INTEGER PK AUTOINCREMENT
  nombre          TEXT NOT NULL
  timestamp       TEXT NOT NULL            -- ISO datetime
  ruta_ventas     TEXT NOT NULL
  ruta_inventario TEXT NOT NULL

config
  clave TEXT PRIMARY KEY
  valor TEXT NOT NULL
```

### Relaciones clave

```
snapshots ──< inventario_edits   (snapshot_id)
snapshots ──< inventario_meta    (snapshot_id)
gastos_recurrentes ──< gastos_recurrentes_cuotas  (recurrente_id, CASCADE DELETE)
ingresos_recurrentes ──< ingresos_recurrentes_cobros  (recurrente_id, CASCADE DELETE)
insumos ──< insumos_movimientos  (insumo_id)
```

---

## 5. Flujo de edición de inventario

```
1. Cargar inventario real (cargar_inventario)
           │
           ▼
2. Aplicar ediciones guardadas (InventarioEditsDB.aplicar)
   → solo si n_filas del snapshot coincide con el CSV actual
           │
           ▼
3. Mostrar tabla editable en el Editor
           │
   Usuario edita celdas
           │
           ▼
4. Guardar cambios (InventarioEditsDB.guardar)
   → compara df_original vs df_editado celda por celda
   → guarda solo las celdas que cambiaron
           │
           ▼
5. Exportar (exportar_tiendanube)
   → toma df con ediciones aplicadas
   → fusiona con CSV original si existe (preserva HTML, SEO)
   → genera CSV con encoding UTF-8 BOM para Tiendanube
```

---

## 6. Gestión de recurrentes

Los gastos/ingresos recurrentes siguen el siguiente flujo:

```
Definición (gastos_recurrentes)
  │
  ├── modalidad = "credito"
  │     → Genera N cuotas fijas al agregar
  │     → Cuotas con fecha calculada (periodicidad)
  │
  └── modalidad = "subscripcion"
        → Genera cobros hasta hoy al agregar
        → _sincronizar_cuotas(): genera nuevos cobros mes a mes
        → Cobros pasados se marcan "pagado" automáticamente
        → Si tiene fecha_fin: no genera cobros después de ella
```

La sincronización se ejecuta automáticamente al listar los recurrentes.

---

## 7. Cálculo del KPI `total_ingresos`

```python
# En kpis_ventas.calcular_kpis_globales()

df_pedidos = df.drop_duplicates(subset="pedido_id")
costo_envio_total = df_pedidos["costo_envio"].sum()   # no duplicar por línea
ingresos_productos = df["ingreso_linea"].sum()         # suma de precio × cantidad
total_ingresos = ingresos_productos + costo_envio_total
```

En la pestaña **Ventas** se muestra:
- **Ingresos productos** = `total_ingresos − costo_envio_total`
- **Envíos cobrados** = `costo_envio_total` (para conciliar con plataforma de despacho)

---

## 8. Tests

### Estructura

```
tests/
  conftest.py              # fixtures sintéticas (df_ventas, df_inventario)
  test_data_loader.py      # normalización CSV (no necesita archivos reales)
  test_kpis_ventas.py      # cálculos de KPIs de ventas (fixtures sintéticas)
  test_kpis_inventario.py  # cálculos de KPIs de inventario (fixtures sintéticas)
  test_editor_inventario.py# exportación a Tiendanube (fixtures sintéticas)
  test_database.py         # CRUD SQLite + filtros por fecha (BD temporal en tmp_path)
  test_conteo_stock.py     # módulo de conteo de stock
  test_ingresos.py         # IngresosDB y IngresosRecurrentesDB
  test_inventario_edits.py # InventarioEditsDB guardar/aplicar
  test_resumen.py          # cálculos del panel de resumen
  test_utils.py            # helpers de formateo y gráficos
  test_integracion.py      # carga archivos CSV reales + verifica valores conocidos
```

### Aislamiento de BD en tests

Cada test de base de datos usa `monkeypatch` para redirigir `_DB_PATH` a un archivo temporal:

```python
@pytest.fixture(autouse=True)
def db_temporal(tmp_path, monkeypatch):
    tmp_db = tmp_path / "test_intercards.db"
    monkeypatch.setattr(db_module, "_DB_PATH", tmp_db)
    monkeypatch.setattr(db_module, "_DB_DIR", tmp_path)
    db_module._init_db()
    yield tmp_db
```

### Fixtures sintéticas

`conftest.py` define dos fixtures:
- `df_ventas`: 3 pedidos, 4 líneas de detalle. Valores numéricos exactos y conocidos.
- `df_inventario`: 3 productos, 4 variantes. Stock y precios exactos y conocidos.

Los tests de integración (`test_integracion.py`) usan los archivos CSV reales de `data/` y verifican valores hardcodeados que deben actualizarse cuando cambia el dataset real.

---

## 9. Dependencias

```
streamlit>=1.32
pandas>=2.0
altair>=5.0
watchdog>=4.0
```

Todas las dependencias están en `requirements.txt`. Versiones mínimas garantizan compatibilidad con los nuevos aliases de resample de Pandas 3.x (`"ME"`, `"YE"`, `"QE"`).

---

## 10. Consideraciones de rendimiento

- `cargar_ventas()` y `cargar_inventario()` están decoradas con `@lru_cache` para evitar re-lectura en cada rerender de Streamlit. Se invalida manualmente desde ⚙️ Configuración → "Limpiar caché".
- La BD SQLite crea una nueva conexión por operación (no pool de conexiones). Apropiado para el acceso single-user local.
- Los KPIs de resumen filtrados por período realizan consultas SQL con `WHERE fecha >= ? AND fecha <= ?`, aprovechando el índice implícito de SQLite en columnas texto con formato ISO.
