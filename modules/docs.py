"""
docs.py
=======
Documentación completa de Intercards Analytics para mostrar dentro de la app.
Renderiza guías de uso, glosario y referencia técnica en la pestaña 📚 Docs.
"""

from __future__ import annotations

import streamlit as st


# ---------------------------------------------------------------------------
# Secciones de documentación
# ---------------------------------------------------------------------------

_SECCIONES = [
    "🏠 Introducción",
    "🚀 Inicio rápido",
    "🔎 Filtro global de fechas",
    "🏥 Resumen financiero",
    "📊 Ventas",
    "📦 Inventario",
    "✏️ Editor de Inventario",
    "🔄 Rotación",
    "💸 Gastos e Inversiones",
    "🔁 Gastos Recurrentes",
    "📦 Insumos de embalaje",
    "⚙️ Configuración",
    "📤 Exportaciones",
    "📖 Glosario",
]


def render_docs() -> None:
    """Renderiza la pestaña completa de documentación."""
    st.subheader("📚 Documentación — Intercards Analytics")

    seccion = st.selectbox(
        "Sección",
        _SECCIONES,
        label_visibility="collapsed",
    )
    st.divider()

    if seccion == "🏠 Introducción":
        _seccion_introduccion()
    elif seccion == "🚀 Inicio rápido":
        _seccion_inicio_rapido()
    elif seccion == "🔎 Filtro global de fechas":
        _seccion_filtro_global()
    elif seccion == "🏥 Resumen financiero":
        _seccion_resumen()
    elif seccion == "📊 Ventas":
        _seccion_ventas()
    elif seccion == "📦 Inventario":
        _seccion_inventario()
    elif seccion == "✏️ Editor de Inventario":
        _seccion_editor()
    elif seccion == "🔄 Rotación":
        _seccion_rotacion()
    elif seccion == "💸 Gastos e Inversiones":
        _seccion_gastos()
    elif seccion == "🔁 Gastos Recurrentes":
        _seccion_recurrentes()
    elif seccion == "📦 Insumos de embalaje":
        _seccion_insumos()
    elif seccion == "⚙️ Configuración":
        _seccion_configuracion()
    elif seccion == "📤 Exportaciones":
        _seccion_exportaciones()
    elif seccion == "📖 Glosario":
        _seccion_glosario()


# ---------------------------------------------------------------------------
# Introducción
# ---------------------------------------------------------------------------

def _seccion_introduccion() -> None:
    st.markdown(
        """
        ## ¿Qué es Intercards Analytics?

        **Intercards Analytics** es el sistema de gestión y análisis de datos de la tienda
        Intercards. Consolida en un solo lugar el seguimiento de ventas, el control de
        inventario, el registro de gastos y el análisis de rotación de productos.

        ---

        ### ¿Qué puedo hacer con esta app?

        | Pestaña | ¿Para qué sirve? |
        |---------|-------------------|
        | 🏥 **Resumen** | Panel de salud financiera con score, KPIs y composición del patrimonio |
        | 📊 **Ventas** | Ver ingresos, pedidos, clientes y tendencias en cualquier período |
        | 📦 **Inventario** | Conocer el valor del stock, alertas de productos sin stock o con poco stock |
        | ✏️ **Editor** | Editar precios, stock, costos y dimensiones en masa; exportar para Tiendanube |
        | 🔄 **Rotación** | Cruzar ventas recientes con stock actual para ver qué tan rápido rota cada producto |
        | 💸 **Gastos** | Registrar gastos puntuales, recurrentes (créditos y subscripciones), inversiones, activos e insumos; calcular patrimonio neto |
        | ⚙️ **Configuración** | Administrar archivos cargados, caja y limpiar la caché de datos |

        ---

        ### Arquitectura de datos

        La app trabaja con dos archivos CSV que se exportan desde Tiendanube:

        - **CSV de Ventas** — exportado desde *Tiendanube → Pedidos → Exportar*
        - **CSV de Inventario** — exportado desde *Tiendanube → Productos → Exportar*

        Ambos archivos se suben una vez y quedan guardados en la carpeta `data/`
        dentro de la aplicación. No es necesario subirlos en cada sesión.
        """
    )


# ---------------------------------------------------------------------------
# Inicio rápido
# ---------------------------------------------------------------------------

def _seccion_inicio_rapido() -> None:
    st.markdown("## 🚀 Inicio rápido")

    st.markdown(
        """
        ### Paso 1 — Exportar archivos desde Tiendanube

        **Ventas:**
        1. En Tiendanube, ir a **Pedidos**.
        2. Clic en **Exportar** (esquina superior derecha).
        3. Seleccionar rango de fechas deseado → **Exportar CSV**.
        4. El archivo se descargará con nombre similar a `ventas-XXXX.csv`.

        **Inventario:**
        1. En Tiendanube, ir a **Productos**.
        2. Clic en **Importar/Exportar → Exportar productos**.
        3. El archivo se descargará con nombre similar a `tiendanube-XXXX.csv`.

        ---

        ### Paso 2 — Subir los archivos a la app

        En el **panel lateral izquierdo** de la app:

        - Haz clic en **"Subir CSV de Ventas"** y selecciona el archivo `ventas-*.csv`.
        - Haz clic en **"Subir CSV de Inventario"** y selecciona el archivo `tiendanube-*.csv`.

        Una vez cargados, los archivos quedan guardados en `data/` y la app los
        detecta automáticamente en futuras sesiones. **No es necesario subirlos de nuevo
        a menos que quieras actualizar los datos.**

        ---

        ### Paso 3 — Navegar las pestañas

        Con los datos cargados, todas las pestañas se activan. Empieza por:

        1. **📊 Ventas** → revisa el resumen de ingresos del último mes.
        2. **📦 Inventario** → completa los costos faltantes usando las *Misiones*.
        3. **✏️ Editor** → ajusta precios o stock si es necesario.
        4. **💸 Gastos** → ingresa el dinero en caja y registra los gastos del período.

        ---

        ### Formatos de archivo esperados

        | Campo | Separador | Codificación |
        |-------|-----------|--------------|
        | Ventas CSV | `;` (punto y coma) | `latin-1` |
        | Inventario CSV | `;` (punto y coma) | `latin-1` |

        > ⚠️ **Importante:** estos son los formatos que genera Tiendanube por defecto.
        > No modifiques los archivos antes de subirlos.
        """
    )

    st.info(
        "💡 **Tip:** Si después de subir un archivo los datos no se actualizan, "
        "ve a **⚙️ Configuración → Limpiar caché de datos** y recarga la página.",
        icon="💡",
    )


# ---------------------------------------------------------------------------
# Filtro global de fechas
# ---------------------------------------------------------------------------

def _seccion_filtro_global() -> None:
    st.markdown("## 🔎 Filtro global de fechas")

    st.markdown(
        """
        ### ¿Qué es?

        El **filtro global** es un panel en la barra lateral (sidebar) que permite
        configurar el rango de fechas y la granularidad temporal de **toda la app**.
        Afecta los gráficos de ventas, gastos, KPIs filtrados por fecha y cualquier
        análisis temporal.

        ---

        ### Presets rápidos

        Ocho botones organizados en una grilla 2 × 4 permiten cambiar el período
        de un clic:

        | Botón | Rango que selecciona |
        |-------|---------------------|
        | **Hoy** | Solo el día actual |
        | **Ayer** | Solo el día anterior |
        | **7 días** | Últimos 7 días corridos |
        | **30 días** | Últimos 30 días *(predeterminado)* |
        | **Este mes** | Desde el día 1 del mes actual hasta hoy |
        | **Mes ant.** | Mes calendario anterior completo |
        | **3 meses** | Últimos 90 días corridos |
        | **Este año** | Desde el 1 de enero del año actual |

        El preset activo se muestra resaltado. Al cambiar de preset, las fechas
        "Desde" y "Hasta" se actualizan automáticamente.

        ---

        ### Rango personalizado

        Si ningún preset cubre tus necesidades, utiliza los selectores de fecha
        **"Desde"** y **"Hasta"** para definir un rango específico. Al seleccionar
        fechas manuales, el preset activo se limpia.

        ---

        ### Granularidad temporal

        El selector **"Granularidad"** controla cómo se agrupan los datos en
        los gráficos temporales de toda la app:

        | Opción | Agrupación | Código interno |
        |--------|------------|----------------|
        | **Día** | Una barra/punto por día | D |
        | **Semana** | Por semana calendario | W |
        | **Mes** | Por mes *(predeterminado)* | ME |
        | **Trimestre** | Por trimestre (ene-mar, abr-jun, etc.) | QE |
        | **Año** | Por año completo | YE |

        La granularidad afecta: el gráfico de evolución de ventas, el gráfico
        de gastos en el tiempo, y cualquier otro gráfico temporal.

        ---

        ### Snapshots de archivos CSV

        Cada vez que subes un archivo CSV nuevo por el sidebar, la app guarda
        automáticamente una copia con timestamp (ej: `ventas_20240501-110530.csv`).

        Debajo de los uploaders aparecen selectores para elegir qué snapshot
        usar como fuente de datos. Esto permite comparar datos de diferentes
        fechas de exportación sin perder archivos previos.

        El selector de inventario se sincroniza automáticamente con el snapshot
        de ventas seleccionado, eligiendo el archivo con fecha más cercana.
        """
    )


# ---------------------------------------------------------------------------
# Resumen financiero
# ---------------------------------------------------------------------------

def _seccion_resumen() -> None:
    st.markdown("## 🏥 Pestaña Resumen financiero")

    st.markdown(
        """
        ### ¿Para qué sirve?

        El Resumen Financiero es el panel ejecutivo del negocio. Muestra de un
        vistazo la salud financiera general mediante un score, 6 KPIs clave y
        gráficos de evolución y composición del patrimonio.

        ---

        ### Score de salud financiera

        Un banner en la parte superior muestra el **score de salud** del negocio,
        calculado en base a varios indicadores combinados. El color indica el
        nivel de alerta:

        | Color | Significado |
        |-------|-------------|
        | 🟢 Verde | Salud financiera buena |
        | 🟡 Amarillo | Atención — algunos indicadores en zona de riesgo |
        | 🔴 Rojo | Alerta — patrimonio negativo o múltiples indicadores críticos |

        ---

        ### 6 KPIs del panorama financiero

        | KPI | Fuente | Descripción |
        |-----|--------|-------------|
        | **🏦 Patrimonio neto** | Caja + Inventario + Activos − Gastos | Valor neto estimado del negocio |
        | **💵 Caja disponible** | Config → caja | Efectivo en mano |
        | **📦 Inventario (costo)** | Σ (stock × costo) | Valor del inventario al costo de adquisición |
        | **🏢 Activos** | Σ costos de activos registrados | Valor de bienes de la empresa |
        | **💸 Total gastos** | Σ gastos registrados | Egresos operativos acumulados |
        | **🔄 Inv. pendientes** | Σ inversiones en estado Pendiente | Capital comprometido aún no recibido |

        ---

        ### Gráficos incluidos

        **Evolución semanal de ventas** — Ingresos de las últimas semanas para
        ver la tendencia reciente.

        **Composición del patrimonio** — Barras normalizadas que muestran qué
        proporción del patrimonio corresponde a cada componente: Caja,
        Inventario, Activos, Gastos e Inversiones pendientes.

        **Top 10 productos por valor** — Los productos más valiosos del
        inventario calculados a costo.

        **Gastos por tipo** — Distribución de gastos entre Fijos y Variables.

        ---

        ### Cómo mejorar el score

        - Registra todos los **gastos** correctamente (pestaña 💸 Gastos).
        - Mantén el valor de **caja** actualizado (⚙️ Configuración).
        - Completa los **costos** de los productos (permite calcular el valor
          del inventario a costo).
        - Registra los **activos** de la empresa para reflejar el patrimonio real.
        """
    )


# ---------------------------------------------------------------------------
# Ventas
# ---------------------------------------------------------------------------

def _seccion_ventas() -> None:
    st.markdown("## 📊 Pestaña Ventas")

    st.markdown(
        """
        ### ¿Qué muestra?

        La pestaña de Ventas es el panel principal de rendimiento comercial.
        Muestra métricas agregadas y gráficos de tendencia para el período
        seleccionado.

        ---

        ### Filtros de período

        El período de análisis se configura con **botones de acceso rápido** o con
        **selectores de fecha manuales**:

        | Botón | Qué incluye |
        |-------|-------------|
        | Hoy | Solo el día actual |
        | Ayer | Solo el día anterior |
        | 7 días | Últimos 7 días corridos |
        | 30 días | Últimos 30 días corridos *(predeterminado)* |
        | Este mes | Desde el día 1 del mes actual |
        | Mes ant. | El mes calendario anterior completo |
        | 3 meses | Últimos 90 días corridos |
        | Este año | Desde el 1 de enero del año actual |

        También puedes ingresar fechas específicas con los campos
        **"Desde"** y **"Hasta"**.

        ---

        ### Métricas principales (KPI cards)

        | Métrica | Fórmula | Descripción |
        |---------|---------|-------------|
        | **💰 Ingresos** | Σ (precio_producto × cantidad) | Suma de todos los ingresos del período filtrado |
        | **🛒 Pedidos** | Count pedidos únicos | Número de órdenes de compra únicas |
        | **📦 Unidades** | Σ cantidad | Total de artículos despachados |
        | **🎯 Ticket prom.** | Ingresos / Pedidos | Valor promedio por pedido |
        | **🏷️ Descuentos** | Σ descuento por pedido | Total de descuentos aplicados |

        > **Nota:** El costo de envío se calcula internamente pero no se muestra como KPI card.

        ---

        ### Gráficos disponibles

        **Evolución temporal** — Ingresos, unidades y pedidos por día / semana / mes.
        Se cambia la agrupación con el selector **Día / Semana / Mes**.

        **Top productos** — Ranking de productos por ingresos en el período.
        El slider **"Mostrar top N"** controla cuántos productos aparecen (5 a 30).

        **Distribución por canal** — Cómo se reparten las ventas entre Web, Móvil,
        sucursales físicas, etc.

        **Distribución por región** — Mapa de ventas por región del país.

        **Métodos de pago** — Participación de cada medio de pago en los ingresos.

        **Estado de pedidos** — Proporción de pedidos Archivados, Cancelados,
        Pendientes, etc.

        ---

        ### Exportar

        El botón **"⬇️ Descargar ventas filtradas"** descarga un CSV con todas las
        filas del período seleccionado (incluye todas las columnas internas).
        """
    )


# ---------------------------------------------------------------------------
# Inventario
# ---------------------------------------------------------------------------

def _seccion_inventario() -> None:
    st.markdown("## 📦 Pestaña Inventario")

    st.markdown(
        """
        ### ¿Qué muestra?

        Vista consolidada del stock actual: cuánto hay, dónde está y cuánto vale.
        También muestra alertas de productos sin stock o con stock crítico.

        ---

        ### KPIs de inventario

        | Métrica | Fórmula | Descripción |
        |---------|---------|-------------|
        | **Total productos** | Unique url_id | Cantidad de productos distintos en catálogo |
        | **Total variantes** | Filas en CSV | Cada combinación producto+idioma es una variante |
        | **Stock total** | Σ (stock_mirador + stock_centro) | Unidades totales entre ambas sucursales |
        | **Stock Mirador** | Σ stock_mirador | Unidades en la sucursal Mirador |
        | **Stock Centro** | Σ stock_centro | Unidades en la sucursal INTERCARDS Centro |
        | **Productos sin stock** | Count donde stock_total = 0 | Variantes agotadas |
        | **Valor a precio** | Σ (stock × precio_efectivo) | Valor del inventario al precio de venta vigente |
        | **Valor a costo** | Σ (stock × costo) | Valor del inventario al costo de adquisición |

        > **Precio efectivo:** si un producto tiene precio promocional activo
        > (precio_promo > 0), se usa ese precio; de lo contrario se usa el precio regular.

        ---

        ### Stock crítico

        El umbral de stock crítico se configura en el sidebar con el control
        **"Umbral stock crítico"** (rango: 1 a 20 unidades, predeterminado: 3).

        Los productos con `0 < stock ≤ umbral` aparecen en la sección
        **"⚠️ Stock crítico"** como alerta para reposición.

        ---

        ### Misiones de costo (🎯)

        Las **Misiones** aparecen automáticamente cuando hay productos sin costo
        registrado (costo = 0 o vacío). Muestran una lista de esos productos para
        que el usuario complete los valores en el **Editor de Inventario**.

        Completar los costos es necesario para que los cálculos de:
        - Valor a costo del inventario
        - Margen por producto
        - Patrimonio neto (pestaña Gastos)
        …sean precisos.

        ---

        ### Valor en bodega por producto

        Tabla detallada con valor a precio, valor a costo, margen unitario y
        margen total para cada producto con stock.
        """
    )


# ---------------------------------------------------------------------------
# Editor de inventario
# ---------------------------------------------------------------------------

def _seccion_editor() -> None:
    st.markdown("## ✏️ Pestaña Editor de Inventario")

    st.markdown(
        """
        ### ¿Para qué sirve?

        El Editor permite modificar precios, stock, costos, SKU, categorías y
        dimensiones físicas directamente en la app, sin tener que editar el CSV
        manualmente. Una vez hechos los cambios, se exporta un CSV listo para
        reimportar a Tiendanube.

        ---

        ### Cómo filtrar el inventario

        Los filtros están siempre visibles en la parte superior del editor
        (ya no están ocultos en un panel expandible):

        **Fila 1 — Búsqueda rápida:**

        | Filtro | Descripción |
        |--------|-------------|
        | 🔍 Buscar por nombre | Texto libre: filtra todas las variantes cuyo nombre contenga lo escrito |
        | 🌐 Idioma | Filtra por idioma de la variante: EN (inglés), ESP (español) u otros |
        | Sin stock | Muestra únicamente las variantes con stock = 0 |

        **Fila 2 — Árbol de categorías (cascading):**

        | Filtro | Descripción |
        |--------|-------------|
        | 🗂️ Nivel 1 | Primer nivel del árbol (ej: *Sellado*, *TCG*) |
        | 🗂️ Nivel 2 | Segundo nivel — se habilita al elegir Nivel 1 (ej: *Pokemon*, *Magic*) |
        | 🗂️ Nivel 3 | Tercer nivel — se habilita al elegir Nivel 2 (ej: *Booster Box*, *Blister*) |

        Los selectboxes de Nivel 2 y Nivel 3 están **deshabilitados** mientras no se haya
        seleccionado el nivel anterior. Al cambiar un nivel superior, los niveles inferiores
        se **resetean automáticamente** a "Todas".

        El contador debajo de los filtros muestra cuántas variantes están visibles
        y qué filtros están activos.

        Los filtros se combinan: si seleccionas Nivel 1 = "TCG", Nivel 2 = "Pokemon"
        e Idioma = "EN", solo verás variantes de Pokemon en inglés.

        ---

        ### Editar en la tabla

        La tabla es completamente editable. Haz clic en cualquier celda para
        modificar su valor. Las columnas editables son:

        | Columna | Descripción |
        |---------|-------------|
        | Nombre | Nombre del producto en Tiendanube |
        | Idioma | Idioma de la variante (EN / ESP / etc.) |
        | Categorías | Árbol de categorías Tiendanube (ej: `Sellado > Pokemon > Booster`) |
        | Precio | Precio de venta regular |
        | Precio Promo | Precio promocional (0 o vacío = sin promoción activa) |
        | Costo | Costo de adquisición del producto |
        | Stock Mirador | Unidades disponibles en sucursal Mirador |
        | Stock Centro | Unidades disponibles en INTERCARDS Centro |
        | Stock Total | **Solo lectura** — se calcula automáticamente |
        | Peso (kg) | Peso del producto para calcular envío |
        | Alto (cm) | Dimensión de alto del empaque |
        | Ancho (cm) | Dimensión de ancho del empaque |
        | Profundidad (cm) | Dimensión de profundidad del empaque |
        | SKU | Código interno del producto |

        ---

        ### Cambio masivo ⚡

        El panel **"⚡ Cambio Masivo"** aplica una operación a todos los productos
        que estén visibles con el filtro actual. Está organizado en **3 pestañas**
        según el tipo de campo:

        **💰 Precios** (precio, precio_promo, costo):
        | Operación | Efecto |
        |-----------|--------|
        | Establecer valor | Reemplaza el valor con el número ingresado |
        | Aumentar % | Multiplica el valor actual por `(1 + X/100)` |
        | Reducir % | Multiplica el valor actual por `(1 - X/100)` |

        **📦 Stock** (stock_mirador, stock_centro):
        | Operación | Efecto |
        |-----------|--------|
        | Establecer valor | Fija el stock al número ingresado |
        | Aumentar cantidad | Suma X unidades al stock actual |
        | Reducir cantidad | Resta X unidades (mínimo 0) |

        **📐 Dimensiones / Peso** (peso_kg, alto_cm, ancho_cm, profundidad_cm):
        | Operación | Efecto |
        |-----------|--------|
        | Establecer valor | Reemplaza la dimensión con el valor ingresado |

        En cada pestaña puedes seleccionar con checkboxes **qué campos** se
        modifican y cuáles se dejan intactos.

        > **Ejemplo:** Para aplicar un 10% de descuento a todos los productos de la
        > categoría "Sellado", filtra por esa categoría y usa
        > *Pestaña 💰 Precios → Reducir % → 10* con el checkbox de *precio_promo* activo.

        ---

        ### Exportar para Tiendanube

        El botón **"⬇️ Descargar CSV Tiendanube"** genera el archivo listo para
        importar. Detalles importantes:

        - El archivo usa separador `;` y codificación `UTF-8 con BOM`, compatible
          con el importador de Tiendanube y con Excel en Windows.
        - **Las descripciones HTML, datos SEO y metadatos se preservan exactamente**
          del archivo original — solo se actualizan los campos que se editaron en
          la app (precio, stock, costo, SKU, nombre, categorías, dimensiones).
        - Si existe el archivo original en `data/`, se usa como base (estrategia
          de fusión). Si no existe, se reconstruye el CSV desde cero.

        **Cómo reimportar en Tiendanube:**
        1. Ir a *Tiendanube → Productos → Importar/Exportar → Importar productos*.
        2. Subir el archivo `inventario_tiendanube.csv`.
        3. Confirmar la importación.
        """
    )

    st.warning(
        "⚠️ **Importante:** La importación en Tiendanube sobreescribe los campos "
        "que incluye el CSV. Revisa el archivo antes de importar para asegurarte "
        "de que los cambios son correctos.",
        icon="⚠️",
    )


# ---------------------------------------------------------------------------
# Rotación
# ---------------------------------------------------------------------------

def _seccion_rotacion() -> None:
    st.markdown("## 🔄 Pestaña Rotación")

    st.markdown(
        """
        ### ¿Qué mide la rotación?

        La rotación de inventario indica qué tan rápido se vende cada producto.
        Un producto con rotación alta vende mucho en relación a su stock;
        uno con rotación baja ocupa espacio pero vende poco.

        ---

        ### Parámetros

        **Ventana de ventas** — controla cuántos días hacia atrás se miran las ventas
        para calcular la velocidad de venta (rango: 7 a 365 días, predeterminado: 30).

        > Usar 7 días da una foto de la semana más reciente.
        > Usar 90 días suaviza picos y da un promedio más estable.

        ---

        ### Métricas calculadas

        | Métrica | Fórmula | Interpretación |
        |---------|---------|----------------|
        | **Stock total** | stock_mirador + stock_centro | Unidades disponibles hoy |
        | **Unidades vendidas** | Σ cantidad en la ventana de días | Cuántas se vendieron en el período |
        | **Rotación** | unidades_vendidas / stock_total | Veces que el stock "se vendería" por completo |
        | **Días para agotarse** | stock_total / (unidades_vendidas / días) | Estimación de cuándo se acaba el stock al ritmo actual |

        > **Días para agotarse = ∞** cuando no hubo ventas en el período o el stock es 0.

        ---

        ### Cómo leer los resultados

        - **Rotación > 1:** el producto se vendió más de lo que tiene en stock.
          Considerar reponer pronto.
        - **Rotación ≈ 0:** producto sin ventas recientes. Evaluar liquidar o relocalizar.
        - **Días < 30:** stock en riesgo de agotarse en el corto plazo.
        - **Días > 180:** stock muy alto frente a la demanda actual.

        ---

        ### Exportar

        El botón **"⬇️ Descargar rotación"** descarga la tabla completa con
        todos los campos calculados en CSV.
        """
    )


# ---------------------------------------------------------------------------
# Gastos e Inversiones
# ---------------------------------------------------------------------------

def _seccion_gastos() -> None:
    st.markdown("## 💸 Pestaña Gastos e Inversiones")

    st.markdown(
        """
        ### ¿Para qué sirve?

        Esta pestaña centraliza el control financiero básico del negocio:
        - Registrar gastos operativos (fijos y variables).
        - Registrar gastos recurrentes (créditos en cuotas y subscripciones).
        - Registrar inversiones comprometidas (compras pendientes de recibir).
        - Registrar activos de la empresa (bienes adquiridos).
        - Gestionar insumos de embalaje con control de stock.
        - Ver el **patrimonio neto estimado** en tiempo real.

        Está organizada en **5 sub-pestañas**:

        ---

        ### 💸 Sub-pestaña: Gastos

        Registra los gastos operativos del negocio con clasificación por tipo:

        | Campo | Descripción |
        |-------|-------------|
        | **Fecha** | Día del gasto (predeterminado: hoy) |
        | **Tipo** | `Fijo` (arriendo, salarios) o `Variable` (compras, servicios) |
        | **Detalle** | Descripción del gasto |
        | **Monto ($)** | Importe en pesos chilenos (debe ser > 0) |

        Haz clic en **"➕ Agregar"** para guardar.

        La tabla muestra todos los gastos con columna **tipo** (Fijo / Variable)
        y permite editar ✏️ o eliminar 🗑 cada registro.

        **KPIs de gastos** — Se muestran los totales por tipo (Fijo / Variable)
        filtrados por el rango de fechas del filtro global del sidebar.

        **📈 Gastos en el tiempo** — Gráfico de barras que combina gastos puntuales
        y cuotas recurrentes pagadas, agrupados por la granularidad seleccionada
        en el filtro global (Día / Semana / Mes / Trimestre / Año). Solo se
        muestran los datos dentro del rango de fechas global.

        En la sección de resumen patrimonial:

        | Componente | Fuente |
        |------------|--------|
        | 💵 Caja | Valor guardado en ⚙️ Configuración |
        | 📦 Inventario (costo) | Σ (stock × costo) del inventario actual |
        | 🏢 Activos | Σ costos de activos registrados |
        | 💸 Total gastos | Σ de todos los gastos registrados |
        | **🏦 Patrimonio neto** | **Caja + Inventario + Activos − Gastos** |

        ---

        ### � Sub-pestaña: Recurrentes

        Gestiona gastos que se repiten periódicamente, con dos modalidades:
        **crédito** (cuotas fijas) y **subscripción** (cobro periódico indefinido
        o con fecha de término). Ver documentación completa en la sección
        **🔁 Gastos Recurrentes**.

        ---

        ### �🔄 Sub-pestaña: Inversiones pendientes

        Registra compras comprometidas que aún no han sido recibidas
        (pedidos internacionales, reservas, etc.).

        | Campo | Descripción |
        |-------|-------------|
        | **Fecha** | Fecha del compromiso |
        | **Descripción** | Qué se compró o reservó |
        | **Monto ($)** | Costo comprometido |

        Estados posibles:
        - **Pendiente** — capital comprometido, aún no en bodega.
        - **Recibido** — mercadería ya en poder de la empresa.

        El botón **"✅ Recibido"** cambia el estado de una inversión a
        *Recibido* sin eliminarla del historial.

        ---

        ### 🏢 Sub-pestaña: Activos

        Registra los bienes de la empresa (equipos, mobiliario, tecnología, etc.).

        | Campo | Descripción |
        |-------|-------------|
        | **Fecha de compra** | Cuándo se adquirió |
        | **Nombre** | Descripción corta del activo |
        | **Categoría** | Equipos / Tecnología / Mobiliario / Vehículos / Inmuebles / Otro |
        | **Costo ($)** | Precio de adquisición |
        | **Descripción** | Detalle adicional opcional |

        El **total de activos** se incluye en el cálculo del patrimonio neto.

        ---

        ### Persistencia de datos

        Gastos, inversiones y activos se guardan en `data/intercards.db`.
        Los datos **no se pierden** al cerrar o recargar la app.

        ---

        ### Exportar

        El botón **"⬇️ Descargar gastos"** descarga todos los gastos registrados
        en CSV con columnas: `id`, `fecha`, `tipo`, `detalle`, `monto`.

        ---

        ### 📦 Sub-pestaña: Insumos

        Gestiona los materiales de embalaje con control de stock.
        Ver documentación completa en la sección **📦 Insumos de embalaje**.
        """
    )


# ---------------------------------------------------------------------------
# Gastos Recurrentes
# ---------------------------------------------------------------------------

def _seccion_recurrentes() -> None:
    st.markdown("## 🔁 Gastos Recurrentes")

    st.markdown(
        """
        ### ¿Para qué sirve?

        Los gastos recurrentes permiten gestionar cobros que se repiten
        periódicamente: cuotas de créditos y subscripciones mensuales o anuales.
        Se acceden desde la sub-pestaña **🔁 Recurrentes** dentro de
        **💸 Gastos**.

        ---

        ### Dos modalidades

        Al crear un gasto recurrente, primero eliges la modalidad con un
        selector de radio:

        #### 💳 Crédito

        Un crédito es una deuda con un **monto total** que se divide en
        **cuotas periódicas** de monto fijo.

        | Campo | Descripción |
        |-------|-------------|
        | **Detalle** | Descripción del crédito (ej: "Crédito computador") |
        | **Tipo** | Fijo / Variable |
        | **Fecha primera cuota** | Cuándo se cobra la primera cuota |
        | **Periodicidad** | Mensual o Anual |
        | **Monto total ($)** | Deuda total del crédito |
        | **Cuotas** | Número de cuotas (si lo defines, el monto/cuota se calcula solo) |
        | **Monto cuota ($)** | Valor de cada cuota (si lo defines, el número de cuotas se calcula solo) |

        > **Cálculo bidireccional:** puedes definir las cuotas y se calcula el
        > monto por cuota, o definir el monto por cuota y se calcula cuántas
        > cuotas necesitas para cubrir el total. Define **uno de los dos** y
        > deja el otro en 0.

        #### 🔄 Subscripción

        Una subscripción es un cobro periódico recurrente, como Netflix o
        un arriendo mensual.

        | Campo | Descripción |
        |-------|-------------|
        | **Detalle** | Descripción (ej: "Netflix", "Arriendo bodega") |
        | **Tipo** | Fijo / Variable |
        | **Fecha primer cobro** | Cuándo empezó la subscripción |
        | **Periodicidad** | Mensual o Anual |
        | **Monto cobro ($)** | Cuánto se paga en cada período |
        | **Fecha de término** | Opcional. Si no se define, la subscripción es indefinida |

        > **Cobros automáticos:** al crear una subscripción con fecha de inicio
        > en el pasado, se generan automáticamente todos los cobros desde esa
        > fecha hasta hoy. Los cobros de fechas pasadas se marcan como pagados.

        ---

        ### KPIs del panel

        | KPI | Descripción |
        |-----|-------------|
        | ✅ Total pagado | Suma de todas las cuotas/cobros ya pagados |
        | 📅 Proyectado | Total de todas las cuotas/cobros (pagadas + pendientes) |
        | ⏳ Pendiente | Lo que falta por pagar (Proyectado − Pagado) |

        ---

        ### Fila de resumen por recurrencia

        Cada recurrencia se muestra en una fila con:

        - **Icono de estado**: 🟢 activa o ⏸️ pausada.
        - **Icono de modalidad**: 💳 crédito o 🔄 subscripción.
        - **Detalle**, tipo, periodicidad, monto por cuota/cobro.
        - Para créditos: progreso de cuotas (ej: "3/12 (25%)") y monto total.
        - Para subscripciones: cantidad de cobros y fecha fin o "indefinida".

        **Acciones por fila:**

        | Botón | Acción |
        |-------|--------|
        | ✏️ | Editar la cabecera (detalle, montos, fechas) |
        | ⏸️ / ▶️ | Pausar o reactivar la recurrencia |
        | 👁 Cuotas | Expandir/colapsar el detalle de cuotas |
        | 🗑 | Eliminar la recurrencia y todas sus cuotas |

        ---

        ### Editar cabecera

        Al presionar ✏️ se abre un formulario contextual que muestra campos
        diferentes según la modalidad:

        **Crédito**: Detalle, Tipo, Primera cuota, Periodicidad, Monto total,
        Cuotas totales. Se muestra el monto/cuota calculado.

        **Subscripción**: Detalle, Tipo, Primer cobro, Periodicidad, Monto cobro,
        y un checkbox de fecha de término con date input condicional.

        ---

        ### Detalle de cuotas/cobros

        Al presionar 👁 se expande una vista detallada con cada cuota/cobro:

        | Columna | Descripción |
        |---------|-------------|
        | **#** | Número de cuota (1, 2, 3, ...) |
        | **Fecha** | Fecha del cobro |
        | **Monto ($)** | Valor del cobro |
        | **Estado** | ✅ pagado / ⏳ pendiente |
        | **✏️** | Editar la cuota individual |

        Al editar una cuota puedes cambiar su **fecha**, **monto** y **estado**
        (pagado / pendiente) de forma individual.

        ---

        ### Pausar / Reactivar

        Pausar una recurrencia (⏸️) la excluye de los cálculos de KPIs
        (total pagado, proyectado, pendiente) sin eliminarla. Puedes
        reactivarla con ▶️ en cualquier momento.

        ---

        ### Sincronización automática

        Para las subscripciones, la app ejecuta una sincronización automática
        al cargar: genera los cobros faltantes desde la última cuota hasta hoy
        (o hasta la fecha de término si existe). Los cobros de fechas pasadas
        se marcan como **pagados** automáticamente; el cobro del día actual
        queda como **pendiente**.
        """
    )

    st.info(
        "💡 **Tip:** Los gastos recurrentes pagados se incluyen automáticamente "
        "en el gráfico «Gastos en el tiempo» de la sub-pestaña 💸 Gastos.",
        icon="💡",
    )


# ---------------------------------------------------------------------------
# Insumos de embalaje
# ---------------------------------------------------------------------------

def _seccion_insumos() -> None:
    st.markdown("## 📦 Insumos de embalaje")

    st.markdown(
        """
        ### ¿Para qué sirve?

        La sub-pestaña **📦 Insumos** (dentro de 💸 Gastos) permite llevar el control
        de los materiales de embalaje que se consumen al despachar pedidos:
        bolsas, cajas, sobres, burbujas, etc.

        A diferencia de un gasto simple, los insumos tienen **stock**: se registran
        las compras que suman unidades y los usos que las restan.

        ---

        ### Campos de un insumo

        | Campo | Descripción |
        |-------|-------------|
        | **Nombre** | Descripción del insumo (Ej: Bolsa burbuja chica) |
        | **Tipo** | `Bolsa` / `Caja` / `Sobre` / `Otro` |
        | **Tamaño** | Dimensión o talla (Ej: 30x40, S, Grande) — opcional |
        | **Costo unitario ($)** | Costo de una unidad del insumo |

        El campo **Stock actual** se calcula automáticamente a partir de los movimientos.

        ---

        ### KPIs del panel

        | KPI | Descripción |
        |-----|-------------|
        | 📦 Tipos de insumos | Cantidad de insumos distintos registrados |
        | 🔢 Unidades en stock | Suma total de unidades disponibles |
        | 💰 Valor en stock | `Σ (costo_unitario × stock_actual)` |
        | ⚠️ Stock bajo | Insumos con menos de 10 unidades en stock |

        ---

        ### Registrar una compra

        Haz clic en **"➕ Compra"** en la fila del insumo que recibiste.
        Completa:
        - **Fecha** — cuándo llegó el material
        - **Cantidad** — cuántas unidades compraste
        - **Nota** — proveedor, número de pedido, etc. (opcional)

        El stock sube automáticamente al confirmar.

        ---

        ### Registrar un uso

        Haz clic en **"➖ Uso"** para descontar unidades consumidas.
        El botón está deshabilitado si el stock es 0.

        Si intentas registrar más unidades de las disponibles, la app mostrará
        un error sin modificar el stock.

        ---

        ### Historial de movimientos

        El panel **"📜 Ver historial de movimientos"** (expandible) lista todos
        los movimientos en orden descendente con:

        | Columna | Descripción |
        |---------|-------------|
        | Fecha | Día del movimiento |
        | Nombre | Insumo involucrado |
        | Tipo | 🟢 Compra o 🔴 Uso |
        | Cantidad | Unidades del movimiento |
        | Nota | Comentario opcional |

        Disponible para descargar en CSV.

        ---

        ### Datos persistentes

        Los insumos y sus movimientos se guardan en `data/intercards.db`
        (tablas `insumos` e `insumos_movimientos`). No se pierden al reiniciar la app.
        """
    )


# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------

def _seccion_configuracion() -> None:
    st.markdown("## ⚙️ Pestaña Configuración")

    st.markdown(
        """
        ### Rutas de archivos

        Muestra la ruta absoluta de la carpeta `data/` donde la app busca
        y guarda los CSVs. También lista todos los archivos de ventas e inventario
        detectados, ordenados del más reciente al más antiguo.

        Si la app no carga datos, verifica aquí que los archivos estén presentes
        con los nombres correctos:
        - Ventas: `ventas-*.csv`
        - Inventario: `tiendanube-*.csv`

        ---

        ### Limpiar caché

        Streamlit guarda en caché los DataFrames para no releer los CSV en cada
        interacción. Si subes un archivo nuevo y los datos no se actualizan,
        usa el botón **"🗑️ Limpiar caché de datos"** y recarga la página.

        > Esto también reinicia el estado del Editor de Inventario, por lo que
        > cualquier edición no exportada se perderá.

        ---

        ### Acerca del sistema

        Información sobre la versión de la app y los módulos disponibles.
        """
    )


# ---------------------------------------------------------------------------
# Exportaciones
# ---------------------------------------------------------------------------

def _seccion_exportaciones() -> None:
    st.markdown("## 📤 Guía de Exportaciones")

    st.markdown(
        """
        La app ofrece varios archivos descargables según la pestaña activa.

        ---

        ### Resumen de exportaciones

        | Botón | Pestaña | Archivo | Uso |
        |-------|---------|---------|-----|
        | ⬇️ Descargar ventas filtradas | 📊 Ventas | `ventas_filtradas.csv` | Análisis externo del período seleccionado |
        | ⬇️ Descargar rotación | 🔄 Rotación | `rotacion_inventario.csv` | Análisis de rotación y días de stock |
        | ⬇️ Descargar gastos | 💸 Gastos | `gastos_inversiones.csv` | Respaldo de gastos |
        | ⬇️ Descargar CSV Tiendanube | ✏️ Editor | `inventario_tiendanube.csv` | **Importar** a Tiendanube |
        | ⬇️ Descargar inventario completo | ✏️ Editor | `inventario_completo.csv` | Análisis con todos los campos internos |

        ---

        ### CSV Tiendanube — Detalles técnicos

        Este es el archivo más crítico. Debe cumplir la plantilla exacta de Tiendanube:

        | Parámetro | Valor |
        |-----------|-------|
        | Separador | `;` (punto y coma) |
        | Codificación | `UTF-8 con BOM (utf-8-sig)` |
        | Decimales | Punto (ej: `10990.00`) |
        | Columnas | 31 columnas en el orden exacto de la plantilla |

        **Columnas de la plantilla Tiendanube (en orden):**

        ```
        Identificador de URL · Nombre · Categorías ·
        Nombre de propiedad 1 · Valor de propiedad 1 ·
        Nombre de propiedad 2 · Valor de propiedad 2 ·
        Nombre de propiedad 3 · Valor de propiedad 3 ·
        Precio · Precio promocional ·
        Peso (kg) · Alto (cm) · Ancho (cm) · Profundidad (cm) ·
        Stock (Mirador) · Stock (INTERCARDS Centro) ·
        SKU · Código de barras ·
        Mostrar en mi tienda en línea · Envío sin cargo ·
        Descripción · Tags ·
        Título para SEO · Descripción para SEO ·
        Marca · Producto Físico · MPN (Número de pieza del fabricante) ·
        Sexo · Rango de edad · Costo
        ```

        ---

        ### Cómo importar a Tiendanube

        1. Descargar `inventario_tiendanube.csv` desde el **Editor de Inventario**.
        2. En Tiendanube: *Productos → Importar/Exportar → Importar productos*.
        3. Subir el archivo descargado.
        4. Revisar la vista previa y confirmar la importación.

        > ⚠️ La importación en Tiendanube es destructiva para los campos incluidos
        > en el CSV. Siempre descarga y revisa el archivo antes de importar.
        """
    )


# ---------------------------------------------------------------------------
# Glosario
# ---------------------------------------------------------------------------

def _seccion_glosario() -> None:
    st.markdown("## 📖 Glosario")

    terminos = {
        "Activo": (
            "Bien de valor propiedad de la empresa (equipos, mobiliario, tecnología, etc.). "
            "Se registra con fecha de compra, nombre, categoría y costo en la sub-pestaña "
            "🏢 Activos de la pestaña Gastos. El total de activos incrementa el patrimonio neto."
        ),
        "Canal": (
            "Origen de la venta: *Web* (tienda online), *Móvil* (app móvil), "
            "o nombres de sucursales físicas (ej: *INTERCARDS La Florida*, *INTERCARDS Centro*)."
        ),
        "Cobro": (
            "Cada pago individual dentro de una subscripción recurrente. "
            "Equivalente a una cuota pero en el contexto de subscripciones. "
            "Se genera automáticamente según la periodicidad."
        ),
        "Costo": (
            "Precio de adquisición del producto, en pesos chilenos. "
            "Se usa para calcular margen y valor a costo del inventario."
        ),
        "Crédito (recurrente)": (
            "Modalidad de gasto recurrente donde un monto total se divide en cuotas "
            "periódicas de valor fijo. Ej: crédito de computador por $600.000 en 12 cuotas "
            "de $50.000. Se registra en la sub-pestaña 🔁 Recurrentes."
        ),
        "Cuota": (
            "Cada pago individual dentro de un crédito recurrente. Tiene fecha, monto "
            "y estado (pagado o pendiente). Se puede editar individualmente."
        ),
        "Días para agotarse": (
            "Estimación de cuántos días queda el stock al ritmo de ventas actual. "
            "Fórmula: `stock_total / (unidades_vendidas / días_ventana)`."
        ),
        "Filtro global": (
            "Panel en el sidebar que controla el rango de fechas y granularidad temporal "
            "de toda la app. Incluye 8 presets rápidos, selectores de fecha personalizados "
            "y un selector de granularidad (Día / Semana / Mes / Trimestre / Año)."
        ),
        "Gasto / Inversión": (
            "Egreso de dinero del negocio. Se registra con fecha, tipo, detalle y monto "
            "en la pestaña Gastos. Reduce el patrimonio neto."
        ),
        "Gasto Fijo": (
            "Gasto que ocurre regularmente independiente del nivel de ventas "
            "(ej: arriendo, salarios). Se clasifica como tipo *Fijo* en la pestaña Gastos."
        ),
        "Gasto Recurrente": (
            "Gasto que se repite periódicamente con dos modalidades: 💳 Crédito "
            "(monto total dividido en cuotas) y 🔄 Subscripción (cobro periódico "
            "indefinido o con fecha de término). Se gestiona en 🔁 Recurrentes."
        ),
        "Gasto Variable": (
            "Gasto que varía según la actividad del negocio "
            "(ej: compra de mercadería, comisiones). Se clasifica como tipo *Variable*."
        ),
        "Granularidad": (
            "Nivel de agrupación temporal de los gráficos. Se configura en el filtro global "
            "del sidebar con las opciones: Día (D), Semana (W), Mes (ME), Trimestre (QE) o "
            "Año (YE). Afecta gráficos de ventas, gastos en el tiempo, etc."
        ),
        "Identificador de URL": (
            "Clave única de cada producto en Tiendanube, basada en el slug de la URL "
            "(ej: `booster-box-scarlet-violet-base`). Es el identificador que usa Tiendanube "
            "para asociar las filas del CSV con productos existentes."
        ),
        "Idioma / Propiedad 1": (
            "Primera propiedad de variante del producto. En Intercards generalmente indica "
            "el idioma de la carta: *EN* (inglés) o *ESP* (español)."
        ),
        "Ingreso linea": (
            "Ingresos de una línea de pedido específica. "
            "Fórmula: `precio_producto × cantidad`."
        ),
        "Insumo": (
            "Material de embalaje (bolsa, caja, sobre, etc.) que se consume al despachar "
            "pedidos. Se gestiona con control de stock en la sub-pestaña 📦 Insumos. "
            "Las compras suman unidades y los usos las restan."
        ),
        "Inversión pendiente": (
            "Compra comprometida que aún no ha sido recibida (pedido en tránsito, reserva, etc.). "
            "Se registra en la sub-pestaña 🔄 Inversiones. El estado puede ser *Pendiente* "
            "(capital comprometido) o *Recibido* (mercadería ya en bodega). "
            "El total pendiente se descuenta del patrimonio como capital inmovilizado."
        ),
        "Margen unitario": (
            "Ganancia bruta por unidad vendida. "
            "Fórmula: `precio_efectivo − costo`."
        ),
        "Margen total": (
            "Ganancia bruta total del stock disponible. "
            "Fórmula: `margen_unitario × stock_total`."
        ),
        "Misiones de costo": (
            "Lista de productos que no tienen precio de costo registrado. "
            "Aparece en la pestaña Inventario como una tarea pendiente para completar "
            "los costos y así activar todos los KPIs financieros."
        ),
        "ND (No Data)": (
            "Valor especial de stock que Tiendanube usa cuando el stock de una sucursal "
            "no está configurado (ni activado ni con valor). En la app se trata como 0 "
            "para cálculos, y se preserva como *ND* al exportar si el usuario no lo modificó."
        ),
        "Patrimonio neto": (
            "Estimación del valor neto del negocio. "
            "Fórmula: `Caja + Valor inventario a costo + Activos − Total gastos`."
        ),
        "Pedido": (
            "Orden de compra completa realizada por un cliente. Un pedido puede contener "
            "múltiples productos (líneas). En los CSV de ventas, todas las líneas del mismo "
            "pedido comparten el mismo `pedido_id`."
        ),
        "Precio efectivo": (
            "Precio de venta que se usa en los cálculos de KPIs. "
            "Regla: si `precio_promo > 0`, se usa `precio_promo`; de lo contrario se usa `precio`."
        ),
        "Precio promocional": (
            "Precio rebajado activo en Tiendanube. Si es mayor a 0, el cliente ve este precio "
            "en la tienda. Si es 0 o vacío, no hay promoción activa."
        ),
        "Rotación": (
            "Índice que mide cuántas veces el stock 'se vendería' en el período. "
            "Fórmula: `unidades_vendidas / stock_total`. "
            "Mayor rotación = mayor demanda relativa al stock."
        ),
        "Sincronización de subscripciones": (
            "Proceso automático que se ejecuta al cargar la app. Genera los cobros "
            "faltantes de cada subscripción activa desde la última cuota registrada "
            "hasta hoy (o hasta la fecha de término). Los cobros pasados se marcan "
            "como pagados y el del día actual queda pendiente."
        ),
        "Snapshot": (
            "Copia de un archivo CSV con timestamp que se guarda automáticamente al subirlo. "
            "Permite volver a datos anteriores sin perder el archivo original. "
            "Se seleccionan desde el panel lateral."
        ),
        "Subscripción (recurrente)": (
            "Modalidad de gasto recurrente donde se paga un monto fijo periódicamente "
            "(mensual o anual) de forma indefinida o hasta una fecha de término. "
            "Ej: Netflix $6.990/mes. Los cobros se generan automáticamente."
        ),
        "SKU": (
            "Stock Keeping Unit — código interno único que identifica cada variante de producto. "
            "Puede ser asignado manualmente en Tiendanube o generado automáticamente."
        ),
        "Stock crítico": (
            "Productos con stock mayor a 0 pero igual o menor al umbral configurado "
            "(predeterminado: 3 unidades). Son candidatos a reposición urgente."
        ),
        "Stock Mirador / Stock Centro": (
            "Cantidad de unidades disponibles en cada sucursal física. "
            "La app rastrea por separado *Mirador* e *INTERCARDS Centro*."
        ),
        "Stock total": (
            "Suma de stock en todas las sucursales. "
            "Fórmula: `stock_mirador + stock_centro`."
        ),
        "Ticket promedio": (
            "Valor promedio de cada pedido. "
            "Fórmula: `ingresos_totales / número_de_pedidos`."
        ),
        "Umbral stock crítico": (
            "Número de unidades a partir del cual un producto se considera en stock crítico. "
            "Configurable en la pestaña Inventario (1–20 unidades, predeterminado: 3)."
        ),
        "Variante": (
            "Cada combinación única de producto + propiedad (ej: *Pokemon A EN*, *Pokemon A ESP*). "
            "Un producto puede tener múltiples variantes según sus propiedades (idioma, talle, etc.)."
        ),
        "Valor a costo": (
            "Valor del inventario calculado con el precio de adquisición. "
            "Fórmula: `Σ (stock_total × costo)`."
        ),
        "Valor a precio": (
            "Valor del inventario calculado con el precio de venta vigente. "
            "Fórmula: `Σ (stock_total × precio_efectivo)`."
        ),
        "Ventana de ventas": (
            "Número de días hacia atrás que se consideran para el análisis de rotación. "
            "Configurable en la pestaña Rotación (7–365 días)."
        ),
    }

    for termino, definicion in sorted(terminos.items()):
        with st.expander(f"**{termino}**"):
            st.markdown(definicion)
