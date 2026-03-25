# Intercards Analytics

Sistema de gestión y análisis de datos para la tienda **Intercards** (TCG). App web local construida con Streamlit que consolida ventas, inventario, gastos e indicadores financieros en un solo lugar.

---

## Características principales

| Pestaña | Descripción |
|---------|-------------|
| 🏥 **Resumen** | Dashboard de salud financiera: score, 6 KPIs, evolución semanal, composición del patrimonio |
| 📊 **Ventas** | Análisis de pedidos con filtros de período, gráficos de tendencia, ranking de productos, canales y métodos de pago |
| 📦 **Inventario** | Estado del stock, alertas de sin-stock y stock crítico, valor a precio y costo, rotación por categoría |
| ✏️ **Editor** | Edición masiva de precios, stock, costos y dimensiones; filtros prominentes; exportación al formato Tiendanube |
| 🔄 **Rotación** | Cruce de ventas recientes vs. stock para calcular velocidad de rotación y días estimados de agotamiento |
| 💸 **Gastos** | Gastos puntuales, recurrentes (créditos y subscripciones), inversiones, activos e insumos; cálculo de patrimonio neto |
| ⚙️ **Configuración** | Administración de archivos CSV, caja disponible, limpieza de caché |
| 📚 **Docs** | Documentación completa integrada en la app |

### Funcionalidades transversales

- **Filtro global de fechas** en el sidebar, con 8 presets rápidos (Hoy, Ayer, 7 días, 30 días, Este mes, Mes ant., 3 meses, Este año) y selectores de rango personalizado.
- **Selector de granularidad** (Día / Semana / Mes / Trimestre / Año) que afecta todos los gráficos temporales.
- **Snapshots automáticos** de archivos CSV con timestamp al subir, y selector de snapshot para comparar datos históricos.

---

## Stack tecnológico

- **Python** 3.14
- **Streamlit** 1.55
- **pandas** 3.0
- **Altair** (visualizaciones)
- **SQLite** (persistencia de gastos, inversiones, activos, recurrentes, insumos y configuración)

---

## Estructura del proyecto

```
intercards_app/
│
├── app.py                       ← Punto de entrada principal
├── requirements.txt             ← Dependencias Python
├── iniciar_app.bat              ← Script de arranque para Windows
│
├── data/                        ← CSVs de datos + base de datos SQLite
│   ├── ventas-*.csv             ← Exportado desde Tiendanube → Pedidos → Exportar
│   ├── tiendanube-*.csv         ← Exportado desde Tiendanube → Productos → Exportar
│   └── intercards.db            ← SQLite con gastos, inversiones, activos, recurrentes, insumos y config
│
├── assets/
│   └── logo.png                 ← Logo de Intercards para la cabecera
│
├── modules/
│   ├── data_loader.py           ← Carga y normalización de CSVs
│   ├── kpis_ventas.py           ← KPIs e indicadores de ventas
│   ├── kpis_inventario.py       ← Análisis de stock, valor y alertas
│   ├── editor_inventario.py     ← Edición masiva + exportación a Tiendanube
│   ├── database.py              ← Capa SQLite: GastosDB, InversionesDB, ActivosDB, RecurrentesDB, InsumosDB, config
│   ├── resumen.py               ← Panel de salud financiera
│   ├── docs.py                  ← Documentación integrada
│   └── utils.py                 ← Helpers: formateo, gráficos Altair, estilos CSS
│
└── tests/
    ├── conftest.py              ← Fixtures compartidas (DataFrames sintéticos)
    ├── test_data_loader.py      ← Tests de carga y normalización de datos
    ├── test_kpis_ventas.py      ← Tests de KPIs de ventas
    ├── test_kpis_inventario.py  ← Tests de KPIs de inventario
    ├── test_editor_inventario.py← Tests de editor y exportación Tiendanube
    ├── test_database.py         ← Tests de capa de persistencia SQLite
    ├── test_utils.py            ← Tests de helpers y funciones de gráficos
    └── test_integracion.py      ← Tests de integración con archivos reales
```

---

## Instalación y ejecución

### Requisitos previos

- Python 3.10 o superior
- Git (opcional, para clonar el repositorio)

### Pasos

```bash
# 1. Clonar el repositorio (o descomprimir el ZIP)
git clone <url-del-repositorio>
cd notebooks

# 2. Crear entorno virtual
python -m venv .venv

# 3. Activar el entorno
# Windows CMD / PowerShell:
.venv\Scripts\activate
# Windows Git Bash / macOS / Linux:
source .venv/Scripts/activate  # Windows
source .venv/bin/activate       # macOS / Linux

# 4. Instalar dependencias
pip install -r intercards_app/requirements.txt

# 5. Ejecutar la app
cd intercards_app
python -m streamlit run app.py
```

La app se abre automáticamente en `http://localhost:8501`.

En Windows también puedes hacer doble clic en `intercards_app/iniciar_app.bat`.

---

## Configuración de datos

### Archivos CSV necesarios

Coloca los archivos en la carpeta `data/`:

| Archivo | Cómo obtenerlo |
|---------|----------------|
| `ventas-YYYYMMDD.csv` | Tiendanube → Pedidos → Exportar pedidos |
| `tiendanube-ID-*.csv` | Tiendanube → Productos → Importar y exportar → Exportar |

La app detecta automáticamente el archivo más reciente de cada tipo. Si hay varios, usa el más nuevo.

### Snapshots de archivos

Cada vez que subes un archivo CSV nuevo por el sidebar, la app guarda una copia con timestamp (ej: `ventas_20240301-143022.csv`). Puedes seleccionar cualquier snapshot anterior desde el selector del sidebar para comparar datos históricos sin perder los archivos previos.

### Base de datos SQLite

Al arrancar, la app crea `data/intercards.db` con las siguientes tablas:

| Tabla | Contenido |
|-------|----------|
| `gastos` | Gastos operativos con tipo (Fijo / Variable) |
| `inversiones` | Compras comprometidas con estado (Pendiente / Recibido) |
| `activos` | Bienes de la empresa con categoría y costo |
| `gastos_recurrentes` | Créditos en cuotas y subscripciones periódicas |
| `gastos_recurrentes_cuotas` | Cobros individuales generados por cada recurrencia de gasto |
| `ingresos` | Ingresos puntuales (aparte de ventas de Tiendanube) |
| `ingresos_recurrentes` | Ingresos que se repiten periódicamente |
| `ingresos_recurrentes_cobros` | Cobros individuales generados por cada recurrencia de ingreso |
| `insumos` | Materiales de embalaje (bolsas, cajas, sobres) |
| `insumos_movimientos` | Historial de compras y usos de insumos |
| `inventario_edits` | Ediciones de celdas del inventario (por snapshot) |
| `inventario_meta` | Metadatos de edición por snapshot (n_filas) |
| `snapshots` | Pares de archivos ventas + inventario con timestamp |
| `config` | Pares clave-valor (ej: caja disponible) |

Los datos persisten entre reinicios de la app. Las migraciones de esquema se aplican automáticamente al iniciar.

---

## Guía de pestañas

### 🏥 Resumen financiero

Panel ejecutivo con:
- **Score de salud**: semáforo verde/amarillo/rojo calculado automáticamente.
- **6 KPIs globales**: Patrimonio neto, Caja, Inventario (costo), Activos, Total gastos, Inversiones pendientes.
- **Fila “Flujo del período”** (filtrada por el rango de fechas global): Ventas, Envíos cobrados, Ingresos extra, Gastos del período, Flujo neto.
- **Gasto más recientes**: table filtrada por el período seleccionado.
- **Gráfico de evolución**: ventas de las últimas semanas.
- **Composición del patrimonio**: barras normalizadas por componente.
- **Top 10 productos** por valor en stock.
- **Gastos por tipo**: distribución Fijos vs Variables.
- **Fórmula de patrimonio**: `Caja + Inventario (costo) + Activos − Total gastos`.

---

### 📊 Ventas

Análisis del período seleccionado con:
- **Filtros rápidos**: Hoy, Ayer, 7/30 días, Este mes, Mes ant., 3 meses, Este año.
- **KPIs**: Ingresos productos (sin envío), Pedidos, Unidades, Ticket promedio, Descuentos.
- **Envíos cobrados**: separados de los ingresos por productos para facilitar la conciliación con la plataforma de despacho.
- **Gráficos**: Evolución temporal (agrupada por la granularidad global), Top productos, Por canal, Por región, Métodos de pago, Estados de pedido.

---

### 📦 Inventario

Vista consolidada del stock con:
- **KPIs**: Total productos/variantes, stock por sucursal, valor a precio y costo.
- **Alertas**: Sin stock y Stock crítico (umbral configurable).
- **Por categoría**: distribución de unidades (categoría principal y secundaria).
- **Valor en bodega**: tabla con margen unitario por producto.
- **Misiones de costo**: lista de productos sin costo registrado.

---

### ✏️ Editor de Inventario

Edición masiva con:
- **Filtros siempre visibles**: nombre, categoría (3 niveles cascading), idioma, sin stock.
- **Tabla editable**: precio, precio promocional, costo, stock por sucursal, peso y dimensiones físicas, SKU.
- **Cambio masivo en 3 grupos**:
  - 💰 Precios: Establecer / Aumentar % / Reducir %.
  - 📦 Stock: Establecer / Aumentar cantidad / Reducir cantidad.
  - 📐 Dimensiones: Establecer valor.
- **Exportación**: CSV listo para Tiendanube (sep `;`, UTF-8 BOM, descripciones HTML preservadas).

---

### 🔄 Rotación

- **Ventana de ventas**: configurable 7–365 días.
- **Métricas**: rotación = unidades_vendidas / stock_total; días estimados para agotarse.
- **Top 15**: productos con mayor rotación.

---

### 💸 Gastos e Inversiones

Cinco sub-pestañas:

**💸 Gastos** — Gastos puntuales (Fijos y Variables) con CRUD completo. KPIs de total por tipo filtrados por el rango de fechas global. Gráfico temporal de gastos (puntuales + recurrentes pagados) agrupado por la granularidad seleccionada. Resumen patrimonial al pie.

**🔁 Recurrentes** — Gastos que se repiten periódicamente. Soporta dos modalidades:

- **💳 Crédito**: Una deuda con monto total que se divide en cuotas periódicas.
  - Se define el monto total y se calcula automáticamente el monto por cuota (o viceversa).
  - Genera un número fijo de cuotas con fecha y monto predefinidos.
  - Cada cuota se puede marcar como pagada individualmente.

- **🔄 Subscripción**: Un cobro recurrente periódico (mensual/anual).
  - Se define el monto por cobro y la periodicidad.
  - Opcionalmente se define una fecha de término; si no, continúa indefinidamente.
  - Los cobros se generan automáticamente hasta la fecha actual (sincronización automática).
  - Los cobros pasados se marcan como pagados automáticamente.

Ambas modalidades permiten: pausar/reactivar, editar cabecera, ver detalle de cuotas/cobros, editar cuotas individuales, eliminar.

KPIs: Total pagado, Proyectado, Pendiente por pagar.

**🔄 Inversiones pendientes** — Compras en tránsito. Botón "✅ Recibido" para pasar estado. Total pendiente visible en el Resumen.

**🏢 Activos** — Bienes de la empresa con categoría (Equipos, Tecnología, Mobiliario, Vehículos, Inmuebles, Otro). Total incluido en el patrimonio.

**📦 Insumos** — Materiales de embalaje con control de stock. Registro de compras (suman) y usos (restan). KPIs de tipos, unidades, valor en stock y alertas de stock bajo.

---

### ⚙️ Configuración

- **Rutas de archivos**: Lista de todos los CSVs detectados con fecha de modificación.
- **Caja disponible**: Valor de efectivo en mano (se usa en el cálculo de patrimonio).
- **Limpiar caché**: Fuerza recargar los datos desde los archivos CSV.

---

### 📚 Docs

Documentación completa integrada en la app con secciones navegables: Introducción, Inicio rápido, guía detallada de cada pestaña, referencia de exportaciones y glosario de términos.

---

## Filtro global de fechas

El sidebar incluye un **filtro global** que afecta a todas las pestañas:

| Control | Descripción |
|---------|-------------|
| **Presets rápidos** | 8 botones en grid 2×4: Hoy, Ayer, 7 días, 30 días, Este mes, Mes ant., 3 meses, Este año |
| **Desde / Hasta** | Selectores de fecha para rango personalizado |
| **Granularidad** | Día / Semana / Mes / Trimestre / Año — controla la agrupación de todos los gráficos temporales |

Los KPIs de gastos, gráficos de ventas y gráficos de gastos en el tiempo respetan este filtro.

---

## Ejecutar los tests

```bash
# Desde intercards_app/ con el venv activo:
python -m pytest tests/ -v

# Con cobertura (requiere pytest-cov):
python -m pytest tests/ --cov=modules --cov-report=term-missing
```

Los tests usan **Fixtures sintéticas** (en `conftest.py`) — no necesitan los archivos CSV reales.
Los tests de base de datos usan BD temporal aislada por test (`tmp_path` + `monkeypatch`).

### Cobertura actual

| Archivo | Tests |
|---------|-------|
| test_data_loader.py | 28 |
| test_kpis_ventas.py | 50 |
| test_kpis_inventario.py | 46 |
| test_editor_inventario.py | 55 |
| test_database.py | 160 |
| test_utils.py | 53 |
| test_conteo_stock.py | — |
| test_ingresos.py | — |
| test_inventario_edits.py | — |
| test_resumen.py | — |
| test_integracion.py | 46 |
| **Total** | **641+** |

---

## Exportación a Tiendanube

El Editor genera un CSV compatible con la importación de Tiendanube:

- **Separador**: `;`
- **Encoding**: `UTF-8 con BOM` (compatible con Excel en Windows)
- **Estrategia de fusión**: si existe el CSV original en `data/`, se usa como base y solo se actualizan los campos editados (precio, stock, costo, SKU, nombre, categorías, dimensiones). Las **descripciones HTML** y datos SEO se preservan intactos.
- **Estrategia de respaldo**: si no hay CSV original, se reconstruye desde el DataFrame interno.

Cómo importar:
1. Descarga `inventario_tiendanube.csv` desde la app.
2. En Tiendanube: **Productos → Importar y exportar → Importar productos**.
3. Sube el archivo y confirma.

---

## Variables de entorno / Configuración

No se requieren variables de entorno. La única configuración persistente es el valor de caja, guardado en la BD SQLite vía la pestaña ⚙️ Configuración.

---

## Licencia

Uso interno — Intercards. No distribuir sin autorización.
