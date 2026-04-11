# Intercards Analytics — Documentación Técnica

> **Prompt maestro del proyecto** — Este documento define la fuente de verdad técnica y funcional
> de la aplicación. Debe actualizarse cada vez que se complete un sprint o se cambie la
> arquitectura. Se usa para retomar el desarrollo, hacer auditorías de calidad y orientar a
> nuevos colaboradores.

---

## 1. Descripción general

Intercards Analytics es un **ERP ligero para retail de tarjetas coleccionables (TCG)**, construido
como aplicación web local con **Streamlit**. Actúa como Director Financiero digital del negocio:
procesa datos de ventas, gastos, inventario y deudas para generar claridad financiera completa.

### Capacidades actuales (v1.3 — abril 2026)

| Módulo | Descripción |
|--------|-------------|
| **Integración Tiendanube** | Importa CSV de ventas e inventario. Soporta múltiples snapshots con historial independiente de ediciones. |
| **Inventario** | Visualización, edición en masa, exportación en formato Tiendanube, filtros en cascada por categoría. |
| **Auditoría de stock** | Generación de plantilla de conteo, carga de conteo físico (CSV o editor), reporte de diferencias con impacto económico. |
| **KPIs de ventas** | Ingresos, pedidos, ticket prom., rankings, evolución temporal, distribución por canal/región/método de pago. |
| **Clasificación de productos** | Cuadrantes Best Seller / Cazador de Margen / Volumen / Revisar con scatter plot interactivo. |
| **Margen de Contribución** | `calcular_margen_contribucion()`: descuenta COGS, comisión MP y costo de empaque. |
| **Finanzas** | P&L, flujo de caja mensual, PE (con sueldo dueño), gastos/ingresos fijos y recurrentes, créditos con amortización, remuneraciones. |
| **Caja Chica** | Apertura/cierre de sesión, registro de movimientos, saldo teórico en tiempo real, conciliación y alerta de diferencia. |
| **Insumos de embalaje** | Stock de bolsas, cajas, sobres con historial de compras y usos. |
| **Importador MercadoLibre** | Parseo de reportes ML y conversión a registros de gasto. |
| **Diseño de marca** | Paleta `#1A6DC5` / `#F07820` / `#F5BF18`, fuente Inter, sidebar navy, header banner gradiente. |

---

## 2. Arquitectura general

```
┌─────────────────────────────────────────────────────────────────┐
│                          app.py (UI)                            │
│  Streamlit multi-tab: sidebar + 8 pestañas                      │
│  ┌───────────┬──────────┬──────────┬──────────┬──────────────┐  │
│  │ Resumen   │ Ventas   │Inventario│  Editor  │   Finanzas   │  │
│  └─────┬─────┴────┬─────┴────┬─────┴────┬─────┴──┬─────┬─────┘  │
│        │          │          │          │        │     │         │
│  ┌─────▼─────┐    │    ┌─────▼─────┐    │  ┌─────▼──┐ ┌▼──────┐ │
│  │ resumen.py│    │    │kpis_inv.. │    │  │financ. │ │caja_  │ │
│  └───────────┘    │    └───────────┘    │  │.py     │ │chica  │ │
│             ┌─────▼────────────────┐    │  └────────┘ └───────┘ │
│             │   kpis_ventas.py     │    │                        │
│             └──────────────────────┘  ┌─▼──────────────────┐   │
│                                       │editor_inventario.py│   │
│  ┌────────────────────────────────────┴────────────────────┐   │
│  │              data_loader.py (carga CSV)                 │   │
│  └─────────────────────────────────────────────────────────┘   │
│  ┌──────────────────────────────────────────────────────────┐   │
│  │              utils.py (CSS · colores · helpers)          │   │
│  └──────────────────────────────────────────────────────────┘   │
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

#### `clasificar_productos(df_ventas, df_inventario, comision_mp_pct) → pd.DataFrame`
Cruza ventas × costo de inventario. Columnas de resultado:

| Columna | Descripción |
|---------|-------------|
| `producto` | Nombre del producto |
| `unidades_vendidas` | Total vendido en el período |
| `ingresos` | `ingreso_linea.sum()` |
| `cogs` | `costo × unidades_vendidas` |
| `margen_bruto` | `ingresos − cogs` |
| `margen_pct` | `margen_bruto / ingresos` |
| `rotacion` | `unidades_vendidas / stock_actual` |
| `cuadrante` | 🏆 Best Seller / ⭐ Cazador de Margen / 🔄 Volumen / ⚠️ Revisar |

Cuadrantes por percentiles: `p75(rotacion)` y `p50(margen_pct)`.

#### `calcular_margen_contribucion(ingresos, cogs, comision_mp, costo_empaque) → dict`
```python
{
    "mc_bruto":  float,   # ingresos − cogs − comision_mp − costo_empaque
    "mc_pct":    float,   # mc_bruto / ingresos × 100
    "cogs":      float,
    "comision_mp": float,
    "costo_empaque": float,
}
```

---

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
| `CajaChicaDB` | `caja_sesiones` + `caja_movimientos` | `abrir_caja`, `cerrar_caja`, `registrar_movimiento`, `sesion_activa`, `saldo_teorico`, `movimientos_sesion`, `historial_sesiones` |
| `config_get/config_set` | `config` | funciones libres para pares clave-valor |

#### Filtrado por fechas

Los métodos `listar()`, `listar_por_tipo()` y `total()` de `GastosDB` e `IngresosDB` aceptan parámetros opcionales:
```python
listar(fecha_inicio: str | None = None, fecha_fin: str | None = None)
```
El filtrado se hace con `WHERE fecha >= ? AND fecha <= ?` en SQL.

---

### `modules/finanzas.py`

#### `calcular_amortizacion(saldo_inicial, tasa_mensual_pct, plazo_meses) → list[CuotaAmortizacion]`
Genera la tabla de amortización mes a mes por el método francés (cuota fija).

```python
CuotaAmortizacion = namedtuple("CuotaAmortizacion", [
    "numero", "cuota", "interes", "capital", "saldo"
])
```
Garantía: `abs(sum(c.capital for c in tabla) - saldo_inicial) < 0.01`

#### `prorratear_por_periodo(monto, periodicidad, periodo_destino) → float`
Convierte un monto de una periodicidad a otra. Ejemplo: `prorratear_por_periodo(120_000, "anual", "mensual") == 10_000`.

#### `calcular_punto_equilibrio(costos_fijos, mc_pct, ticket_promedio, sueldo_dueno=0.0) → dict`
- `sueldo_dueno` se suma a `costos_fijos` antes del cálculo.
- Retorna `{"ventas_necesarias": float, "pedidos_necesarios": int, "cobertura_pct": float}`.

---

### `modules/caja_chica.py`

#### `render_caja_chica(db: CajaChicaDB)`
Renderiza la UI del módulo de caja chica. Gestiona tres estados:

1. **Sin sesión activa** → formulario de apertura (`_render_apertura`)
2. **Sesión abierta** → saldo teórico, formulario de movimiento, tabla de movimientos del día, expander para cerrar caja (`_render_caja_abierta`)
3. Siempre muestra historial de últimas 30 sesiones (`_render_historial`)

Constante: `_UMBRAL_DIFERENCIA = 500.0` → muestra `st.warning` al cerrar si la diferencia supera ese valor.

---

### `modules/utils.py`

Helpers de UI: formateo de números, construcción de KPI cards, generación de CSS global, paleta de colores.

#### Paleta de colores (`COLORES`)

| Clave | Valor | Uso |
|-------|-------|-----|
| `primario` | `#1A6DC5` | Azul "INTER" — botones, accents, KPI cards |
| `primario_h` | `#1559A8` | Hover sobre primario |
| `secundario` | `#F07820` | Naranja "CARDS" — sección headers, KPI card default |
| `acento` | `#F5BF18` | Dorado estrella logo |
| `ok` | `#22A080` | Métricas positivas |
| `advertencia` | `#E8A817` | Alertas leves |
| `peligro` | `#E03040` | Valores negativos, alertas críticas |
| `fondo` | `#EEF3FB` | Fondo de página |
| `texto` | `#0C1F3F` | Texto principal (navy oscuro) |
| `borde` | `#D8E3F0` | Bordes y separadores |
| `muted` | `#5A7A9F` | Texto secundario |

#### Funciones clave
- `kpi_card(label, value, delta=None, color=COLORES["secundario"])`: tarjeta KPI con borde superior coloreado.
- `page_header(titulo, subtitulo)`: banner de gradiente azul con logo e Inter font.
- `get_css() → str`: genera el bloque `<style>` completo inyectado al inicio de cada página.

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
  tasa_interes    REAL DEFAULT 0         -- % mensual para créditos (Sprint 2)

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

caja_sesiones
  id             INTEGER PK AUTOINCREMENT
  fecha          TEXT NOT NULL            -- ISO date "YYYY-MM-DD"
  tipo           TEXT DEFAULT 'apertura'  -- "apertura" (siempre apertura)
  fondo_esperado REAL NOT NULL            -- fondo inicial
  fondo_contado  REAL                     -- conteo físico al cerrar (NULL si aún abierta)
  diferencia     REAL                     -- fondo_contado − saldo_teorico
  nota           TEXT DEFAULT ''
  estado         TEXT DEFAULT 'abierta'   -- "abierta" | "cerrada"

caja_movimientos
  id         INTEGER PK AUTOINCREMENT
  sesion_id  INTEGER NOT NULL FK→caja_sesiones
  hora       TEXT NOT NULL                -- ISO datetime
  tipo       TEXT NOT NULL                -- "ingreso" | "egreso"
  monto      REAL NOT NULL CHECK > 0
  concepto   TEXT NOT NULL
  categoria  TEXT DEFAULT ''              -- "Ventas efectivo" | "Cambio" | "Gastos operacionales" | "Retiro" | "Depósito" | "Otro"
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
  test_kpis_ventas.py      # KPIs de ventas + clasificar_productos + calcular_margen_contribucion
  test_kpis_inventario.py  # cálculos de KPIs de inventario (fixtures sintéticas)
  test_editor_inventario.py# exportación a Tiendanube (fixtures sintéticas)
  test_database.py         # CRUD SQLite + filtros por fecha (BD temporal en tmp_path)
  test_conteo_stock.py     # módulo de conteo de stock
  test_ingresos.py         # IngresosDB y IngresosRecurrentesDB
  test_inventario_edits.py # InventarioEditsDB guardar/aplicar
  test_resumen.py          # cálculos del panel de resumen
  test_utils.py            # helpers de formateo, gráficos y paleta de colores
  test_finanzas.py         # calcular_amortizacion, prorratear_por_periodo, calcular_punto_equilibrio
  test_importador_ml.py    # parseo de reportes MercadoLibre
  test_caja_chica.py       # CajaChicaDB (ciclo completo) + TestValidacionFechaFutura
  test_integracion.py      # carga archivos CSV reales + verifica valores conocidos
  test_integracion_finanzas.py  # integración P&L con BD completa
```

### Conteo actual: **865 tests — 865 pasando**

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

## 9. Finanzas — Lógica de negocio

### Estado de resultados (P&L)

```
Ingresos ventas TiendaNube
+ Otros ingresos (puntuales + recurrentes cobrados)
= TOTAL INGRESOS
─────────────────────────────────────────────────────
- Gastos fijos
- Gastos variables
- Remuneraciones
- Recurrentes pagados (cuotas / subscripciones)
= RESULTADO NETO (resultado_bruto en código)
= MARGEN % = resultado_neto / total_ingresos × 100
```

### Punto de equilibrio

```
MC% = (ingresos_variables - costos_variables) / ingresos_variables × 100
ventas_necesarias = costos_fijos / (MC% / 100)
pedidos_necesarios = ceil(ventas_necesarias / ticket_promedio)
```

El gráfico de cobertura en la UI limita al 200% para no sobrepasar el componente `st.progress`.

### Flujo de caja mensual

Se construye iterando mes a mes desde `fecha_inicio` hasta `fecha_fin` del filtro global. En cada mes:
- **Ingresos** = ventas TiendaNube del mes + ingresos puntuales del mes + cobros recurrentes cobrados del mes
- **Egresos** = gastos del mes + cuotas pagadas del mes + remuneraciones del mes

---

## 10. Dependencias

```
streamlit>=1.32
pandas>=2.0
altair>=5.0
watchdog>=4.0
```

Todas las dependencias están en `requirements.txt`. Versiones mínimas garantizan compatibilidad con los nuevos aliases de resample de Pandas 3.x (`"ME"`, `"YE"`, `"QE"`).

---

## 11. Consideraciones de rendimiento

- `cargar_ventas()` y `cargar_inventario()` están decoradas con `@st.cache_data` para evitar re-lectura en cada rerender de Streamlit. La caché se invalida al cambiar el snapshot activo.
- La BD SQLite crea una nueva conexión por operación (no pool de conexiones). Apropiado para el acceso single-user local.
- Los KPIs de resumen filtrados por período realizan consultas SQL con `WHERE fecha >= ? AND fecha <= ?`, aprovechando el índice implícito de SQLite en columnas texto con formato ISO.
- `InventarioEditsDB.aplicar()` verifica que `n_filas del CSV == n_filas guardadas` antes de aplicar ediciones, evitando migraciones rotas cuando cambia el CSV de origen.

---

## 12. Reglas de validación y QA

| Regla | Implementación actual | Estado |
|-------|-----------------------|--------|
| Gastos no pueden tener fecha futura (salvo proyecciones) | ✅ `GastosDB.agregar()` lanza `ValueError("fecha_futura")` si `fecha > today` y `es_proyeccion=False` | ✅ Sprint 3 |
| `Σ(capital amortizado) == saldo_inicial del crédito` | ✅ `calcular_amortizacion()` garantizado por fórmula cuota fija | ✅ Sprint 2 |
| Cada venta descuenta del inventario lógico | ❌ No implementado (snapshot manual) | Por diseño |
| CSV con caracteres especiales se carga correctamente | ✅ `parsear_conteo()` soporta UTF-8, UTF-8 BOM, Latin-1 | Ok |
| Impacto económico de merma = diferencia × costo | ✅ `comparar_conteo()` devuelve `impacto_economico` | Ok |
| Prorrateo anual en vista mensual | ✅ `prorratear_por_periodo()` en `finanzas.py` | ✅ Sprint 2 |
| Validación fecha futura en ingresos | ✅ `IngresosDB.agregar()` mismo patrón que gastos | ✅ Sprint 3 |

---

## 13. Separación Frontend / Backend — Arquitectura futura

### Contexto

La aplicación actualmente es monolítica en Streamlit. Para escalar y permitir colaboración, se planea separar en dos repositorios independientes:

### Repositorio `intercards-backend`

**Stack propuesto**: Python + FastAPI + SQLite → PostgreSQL (futuro)

```
intercards-backend/
  app/
    main.py            # FastAPI app, CORS configurado para el frontend
    routers/
      ventas.py        # GET /ventas, GET /ventas/kpis, GET /ventas/productos
      inventario.py    # GET /inventario, PATCH /inventario/{sku}
      finanzas.py      # GET /finanzas/pnl, GET /finanzas/flujo_caja
      gastos.py        # CRUD gastos, recurrentes
      ingresos.py      # CRUD ingresos, recurrentes
      insumos.py       # CRUD insumos
      snapshots.py     # CRUD snapshots
      caja.py          # apertura/cierre de caja chica
    services/
      data_loader.py   # lógica de carga CSV (de modules/data_loader.py)
      kpis_ventas.py   # de modules/kpis_ventas.py
      kpis_inventario.py
      finanzas.py      # de modules/finanzas.py
    db/
      models.py        # SQLAlchemy models
      crud.py          # operaciones DB
    schemas/
      ventas.py        # Pydantic models para request/response
      finanzas.py
  tests/               # mismos tests actuales, ahora via HTTP
  requirements.txt
```

**Endpoints prioritarios para primera versión:**

| Método | Ruta | Descripción |
|--------|------|-------------|
| `POST` | `/snapshots` | Subir par de CSVs → crear snapshot |
| `GET` | `/snapshots/{id}/ventas/kpis` | KPIs del snapshot en rango de fechas |
| `GET` | `/snapshots/{id}/ventas` | Listado de ventas con filtros |
| `GET` | `/snapshots/{id}/inventario` | Inventario con ediciones aplicadas |
| `PATCH` | `/snapshots/{id}/inventario/{fila}` | Editar celda de inventario |
| `GET` | `/finanzas/pnl` | Estado de resultados en rango |
| `GET` | `/finanzas/flujo_caja` | Flujo de caja mensual |
| `CRUD` | `/gastos`, `/ingresos`, `/recurrentes` | Gestión financiera |

### Repositorio `intercards-frontend`

**Stack propuesto**: React (o Next.js) + TypeScript + TanStack Query + Recharts / Tremor

```
intercards-frontend/
  src/
    api/               # cliente HTTP (Axios / fetch wrappers)
    components/
      charts/          # LineChart, BarChart, Donut, KpiCard
      tables/          # DataTable con filtros, OrdersTable
      forms/           # GastoForm, IngresoForm, CajaForm
      layout/          # Sidebar, GlobalDateFilter, Header
    pages/
      Resumen.tsx
      Ventas.tsx
      Inventario.tsx
      Finanzas.tsx
      CajaChica.tsx
      Configuracion.tsx
    hooks/             # useKpisVentas, useInventario, useFinanzas
    stores/            # Zustand/Jotai para período activo, snapshot
  public/
    logo_intercards.png
```

### Estrategia de migración

La migración se hace **sin romper la app actual** siguiendo este orden:

1. **Fase 1** (paralela): extraer la lógica de negocio de `modules/` a funciones puras con contratos bien definidos. Ya está hecho en gran parte — los módulos no dependen de Streamlit.
2. **Fase 2**: wrap de esas funciones puras en endpoints FastAPI. Los tests actuales se reutilizan directamente (no dependen de Streamlit).
3. **Fase 3**: construir el frontend React consumiendo el backend. La app Streamlit sigue funcionando en paralelo.
4. **Fase 4**: deprecar la app Streamlit cuando el frontend alcance paridad funcional.

### Principios de separación

- **Backend sin estado de UI**: nada de `st.session_state` en el backend
- **Cálculos puros en `services/`**: sin acceso a BD ni a HTTP
- **`db/crud.py`**: solo operaciones de DB, sin lógica de negocio
- **`routers/`**: solo validación de input (Pydantic) + orquestación
- La columna `metodo_pago` del CSV permite identificar ventas MercadoPago; el % de comisión se gestiona como config en BD

---

## 14. Roadmap de desarrollo

### Estado actual (abril 2026): v1.3

- ✅ Sistema de Snapshots (múltiples pares ventas/inventario con historial)
- ✅ Conteo físico de stock con plantilla exportable y reporte de diferencias
- ✅ KPIs de ventas, inventario y finanzas
- ✅ Estado de resultados, punto de equilibrio y flujo de caja
- ✅ Gastos, ingresos, recurrentes, remuneraciones, insumos
- ✅ Editor de inventario con persistencia sin modificar CSV original
- ✅ Exportación formato Tiendanube
- ✅ Clasificación de productos por cuadrante (Best Seller / Cazador de Margen / Volumen / Revisar)
- ✅ Comisión MercadoPago configurable (tabla `config`, clave `mp_comision_pct`)
- ✅ Scatter plot rotación vs margen en pestaña Ventas
- ✅ Amortización de créditos (`calcular_amortizacion`) con tabla expandible en UI
- ✅ Prorrateo anual/mensual (`prorratear_por_periodo`)
- ✅ Punto de equilibrio con sueldo objetivo del dueño
- ✅ Caja Chica: apertura/cierre/movimientos/conciliación (`CajaChicaDB` + `caja_chica.py`)
- ✅ Validación fecha futura en gastos e ingresos (con flag `es_proyeccion`)
- ✅ Rediseño visual: paleta de marca (azul `#1A6DC5` / naranja `#F07820` / dorado `#F5BF18`), fuente Inter, sidebar navy, header banner de gradiente
- ✅ **912 tests pasando**

---

### Sprint 1 ✅ — Rankings enriquecidos + Comisión MercadoPago

**Objetivo**: identificar los productos más rentables y descontar el costo real de la pasarela de pago.

**Completado:**

1. **`clasificar_productos(df_ventas, df_inventario, comision_mp_pct) → pd.DataFrame`** en `kpis_ventas.py`
   - Cruza ventas × costo: `margen_bruto = ingreso_linea.sum() - (costo × unidades_vendidas)`
   - `margen_pct`, `rotacion`, cuadrante automático por percentiles
   - Cuadrantes: 🏆 Best Seller / ⭐ Cazador de Margen / 🔄 Volumen / ⚠️ Revisar

2. **Config comisión MercadoPago** en tabla `config` (`mp_comision_pct`, default `3.49`)
   - Solo aplica a `metodo_pago` que contenga "Mercado"

3. **UI**: scatter rotación vs margen en pestaña Ventas + tabla enriquecida + config % en Configuración

4. **`calcular_margen_contribucion(ingresos, cogs, comision_mp, costo_empaque) → dict`** en `kpis_ventas.py`

---

### Sprint 2 ✅ — Créditos con amortización + Prorrateo + PE del dueño

**Objetivo**: separar intereses de capital, distribuir gastos anuales y calcular el sueldo sostenible del dueño.

**Completado:**

1. **`calcular_amortizacion(saldo_inicial, tasa_mensual_pct, plazo_meses) → list[CuotaAmortizacion]`** en `finanzas.py`
   - Garantía: `Σ(capital) == saldo_inicial`

2. **Migración `gastos_recurrentes`**: columna `tasa_interes REAL DEFAULT 0` agregada a la BD

3. **`prorratear_por_periodo(monto, periodicidad, periodo_destino) → float`** en `finanzas.py`

4. **Sueldo objetivo del dueño**: parámetro `sueldo_dueno: float = 0.0` en `calcular_punto_equilibrio()`

5. **UI créditos**: tabla de amortización expandible, KPIs "Saldo pendiente" y "Total intereses"

---

### Sprint 3 ✅ — Módulo Caja Chica + Validación fecha futura

**Objetivo**: gestionar el efectivo físico del día a día con apertura/cierre y conciliación.

**Completado:**

1. **Tablas en BD**: `caja_sesiones` + `caja_movimientos` en `_init_db()`

2. **`CajaChicaDB`** en `database.py`:
   - `abrir_caja`, `cerrar_caja`, `registrar_movimiento`, `sesion_activa`, `saldo_teorico`, `historial_sesiones`, `movimientos_sesion`

3. **`modules/caja_chica.py`** → `render_caja_chica(db)`:
   - Estados: sin caja → apertura; caja abierta → movimientos + saldo live; historial
   - Alerta si `|diferencia| > _UMBRAL_DIFERENCIA` (500 ARS)

4. **Validación fecha futura**:
   - `GastosDB.agregar(es_proyeccion=False)` y `IngresosDB.agregar(es_proyeccion=False)`: lanza `ValueError("fecha_futura")` si `fecha > date.today()`
   - UI: checkbox "Fecha futura — registrar como proyección" fuera del form

5. **app.py**: sub-pestaña `"💵 Caja Chica"` en tab Finanzas

---

### Sprint 4 ✅ — Margen de Contribución explícito + Alertas de rotación + Prorrateo de insumos

**Objetivo**: completar los KPIs financieros CFO y hacerlos visibles en el dashboard.

**Tareas:**

1. **KPI Margen de Contribución en Resumen y P&L**:
   ```
   MC = Ingresos totales − COGS − Costo empaque prorrateado − Comisión MercadoPago
   COGS = Σ(unidades_vendidas × costo_unitario) [cruzado de inventario]
   ```
   - Llamar `calcular_margen_contribucion()` desde el output de `clasificar_productos()`
   - Mostrar como KPI card en tab Resumen

2. **Alertas de baja rotación** en tab Inventario:
   - Lista de productos con `dias_para_agotarse > N` (configurable, default 90) o `unidades_vendidas == 0` en el período
   - Badge acción sugerida: "Liquidar"

3. **Kit de empaque por pedido** en sección Insumos:
   - Widget para definir unidades de cada insumo por pedido
   - `costo_empaque_total = Σ(unidades_kit × costo_unitario) × n_pedidos`
   - Este valor alimenta `calcular_margen_contribucion()`

**Tests a agregar:**

| Test | Criterio de aceptación |
|------|----------------------|
| `TestMC_con_clasificar_productos` | MC calculado = ingresos − COGS − comisión MP |
| `TestAlertaRotacion_threshold` | productos con días > 90 aparecen en lista de alertas |
| `TestAlertaRotacion_sin_ventas` | productos con 0 ventas en período aparecen en lista |
| `TestKitEmpaque_costo_total` | `Σ(unidades_kit × costo) × n_pedidos` es correcto |
| `TestKitEmpaque_alimenta_MC` | costo empaque reduce MC correctamente |

---

### Sprint 5 ✅ — Comisiones automáticas en remuneraciones

**Objetivo**: permitir registrar comisiones sobre ventas del período con cálculo automático desde el porcentaje configurado.

**Completado:**

1. **Migración BD**: columna `pct_comision REAL DEFAULT 0` en tabla `remuneraciones`

2. **`calcular_comision_ventas(ventas_periodo, pct_comision) → float`** en `finanzas.py`
   - Retorna `ventas_periodo × pct_comision / 100` redondeado a 2 decimales
   - Retorna 0.0 si alguno de los parámetros ≤ 0

3. **`RemuneracionesDB`** actualizado:
   - `agregar(..., pct_comision=0.0)` y `actualizar(..., pct_comision=0.0)`
   - `listar()` y `listar_por_nombre()` incluyen la columna `pct_comision`

4. **UI en Remuneraciones** (app.py):
   - Campo "% ventas" en el formulario de alta/edición
   - Auto-cálculo de monto: si tipo=Comisión, % > 0 y monto = 0 → calcula desde ventas del período activo
   - Lista muestra `($X) (5.0%)` para filas con porcentaje registrado

**Tests agregados** (+12, total **900**):

| Test | Criterio de aceptación |
|------|----------------------|
| `TestCalcularComisionVentas.test_calculo_basico` | 100 000 × 5% = 5 000 |
| `TestCalcularComisionVentas.test_pct_cero_retorna_cero` | pct=0 → 0.0 |
| `TestCalcularComisionVentas.test_ventas_cero_retorna_cero` | ventas=0 → 0.0 |
| `TestCalcularComisionVentas.test_pct_negativo_retorna_cero` | pct<0 → 0.0 |
| `TestCalcularComisionVentas.test_ventas_negativas_retorna_cero` | ventas<0 → 0.0 |
| `TestCalcularComisionVentas.test_redondeo` | fracción redondeada a 2 dec |
| `TestCalcularComisionVentas.test_retorna_float` | tipo float |
| `TestCalcularComisionVentas.test_pct_100` | 100% = monto completo |
| `TestRemuneracionesDB.test_agregar_con_pct_comision` | pct almacenado y recuperado |
| `TestRemuneracionesDB.test_pct_comision_default_cero` | default = 0.0 |
| `TestRemuneracionesDB.test_actualizar_pct_comision` | update persiste pct |
| `TestRemuneracionesDB.test_listar_por_nombre_incluye_pct` | listar_por_nombre expone pct |

---

### Sprint 6 ✅ — Proyecciones persistentes + Meta de ventas + Flujo proyectado

**Objetivo**: almacenar entradas/salidas futuras en BD, visualizar avance versus meta mensual y mostrar flujo proyectado neto.

**Completado:**

1. **Migraciones BD**:
   - Columna `es_proyeccion INTEGER NOT NULL DEFAULT 0` en tablas `gastos` e `ingresos`
   - Migración automática en `_init_db()` via `ALTER TABLE … ADD COLUMN` (idempotente)

2. **`GastosDB` actualizado**:
   - `listar()` y `listar_por_tipo()`: incluyen `es_proyeccion` en SELECT
   - NEW `listar_proyectados(fecha_inicio, fecha_fin)`: `WHERE es_proyeccion = 1`
   - `agregar(…, es_proyeccion=False)`: persiste el flag
   - `total(incluir_proyeccion=False)` y `total_por_tipo(…)`: excluyen proyecciones por defecto

3. **`IngresosDB` actualizado** (mismo patrón que GastosDB)

4. **UI — Meta de ventas** (tab Ventas):
   - Usa `MetaVentasDB()` — primera vez instanciada en `app.py`
   - 4 KPI cards: ingresos reales, meta ingresos (con delta % cumplido), pedidos reales, meta pedidos
   - 2 progress bars (pct ingresos, pct pedidos)
   - `st.form("form_meta_ventas")` para establecer o actualizar la meta
   - Color: `ok` ≥ 100 %, `advertencia` ≥ 70 %, `peligro` < 70 %

5. **UI — Flujo proyectado** (Finanzas → Resumen):
   - `GastosDB().listar_proyectados()` + `IngresosDB().listar_proyectados()`
   - Layout 2 columnas: egresos proyectados | ingresos proyectados (dataframes)
   - KPI card "Flujo proyectado neto"
   - `st.info()` si no hay proyecciones

**Tests agregados** (+12, total **912**):

| Test | Criterio de aceptación |
|------|----------------------|
| `TestGastosDB.test_agregar_proyeccion_guarda_flag` | `es_proyeccion=1` almacenado |
| `TestGastosDB.test_es_proyeccion_default_cero` | default = 0 |
| `TestGastosDB.test_total_excluye_proyeccion_por_defecto` | total() omite proyecciones |
| `TestGastosDB.test_total_incluye_proyeccion_cuando_se_pide` | total(incluir_proyeccion=True) las incluye |
| `TestGastosDB.test_listar_proyectados` | solo devuelve filas con flag=1 |
| `TestGastosDB.test_listar_proyectados_vacio` | lista vacía si no hay proyecciones |
| `TestIngresosDB.test_agregar_proyeccion_guarda_flag` | ídem para ingresos |
| `TestIngresosDB.test_es_proyeccion_default_cero` | ídem |
| `TestIngresosDB.test_total_excluye_proyeccion_por_defecto` | ídem |
| `TestIngresosDB.test_total_incluye_proyeccion_cuando_se_pide` | ídem |
| `TestIngresosDB.test_listar_proyectados` | ídem |
| `TestIngresosDB.test_listar_proyectados_vacio` | ídem |

---

### Cómo actualizar los tests de integración

Cuando se sube un nuevo snapshot con CSVs actualizados, ejecutar:

```bash
python -c "
from intercards_app.modules.data_loader import cargar_ventas, cargar_inventario
from intercards_app.modules.kpis_ventas import calcular_kpis_globales
from intercards_app.modules.kpis_inventario import calcular_kpis_globales_inv, productos_sin_stock

dv = cargar_ventas(); di = cargar_inventario()
kv = calcular_kpis_globales(dv); ki = calcular_kpis_globales_inv(di)
print(f'ventas filas={len(dv)}, pedidos={dv[\"pedido_id\"].nunique()}, ingresos={kv[\"total_ingresos\"]:.0f}, ticket={kv[\"ticket_promedio\"]:.0f}')
print(f'inv filas={len(di)}, prods={di[\"url_id\"].nunique()}, stock={ki[\"total_stock\"]}, precio={ki[\"valor_a_precio\"]:.0f}, sin_stock={ki[\"productos_sin_stock\"]}, variantes_0={sum(di[\"stock_total\"]==0)}')
"
```

Luego actualizar las constantes `_EXP_*` en `test_integracion.py` con los valores obtenidos.
