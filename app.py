"""
app.py
======
Punto de entrada de Intercards Analytics — router / facade delgado.

Responsabilidades de este archivo:
  1. Configurar la página Streamlit y aplicar estilos globales.
  2. Renderizar el sidebar (via pages.sidebar) y obtener el AppContext.
  3. Declarar las tabs principales y delegar en cada página-módulo.
  4. Mantener el script JS de persistencia de tab activa.

Para ejecutar:
    streamlit run app.py

Arquitectura (Page Module Pattern + Facade):
  modules/pages/sidebar.py      → render_sidebar() → AppContext
  modules/pages/ventas.py       → render_ventas(ctx)
  modules/pages/inventario.py   → render_inventario(ctx)
  modules/pages/finanzas.py     → render_finanzas(ctx)
  modules/pages/configuracion.py→ render_configuracion(ctx)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# Permite ejecutar con `python app.py` además de `streamlit run app.py`
if __name__ == "__main__":
    # Evitar re-entrada: streamlit 1.55 también ejecuta el script con __name__=="__main__"
    _in_streamlit = False
    try:
        import streamlit.runtime as _st_rt
        _in_streamlit = _st_rt.exists()
    except Exception:
        pass
    if not _in_streamlit:
        sys.exit(
            subprocess.call(
                [sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve()),
                 "--server.port", "8501", "--server.address", "localhost"],
            )
        )

import streamlit as st

# Asegurar que el directorio raíz de la app esté en el path
sys.path.insert(0, str(Path(__file__).parent))

from modules.resumen import render_resumen
from modules.utils import aplicar_estilos, page_header
from modules.pages.sidebar import render_sidebar
from modules.pages.ventas import render_ventas
from modules.pages.inventario import render_inventario
from modules.pages.finanzas import render_finanzas
from modules.pages.configuracion import render_configuracion

# ---------------------------------------------------------------------------
# Configuración de la página
# ---------------------------------------------------------------------------
_LOGO_PATH = Path(__file__).parent / "assets" / "logo_intercards.png"
try:
    from PIL import Image as _PILImage
    _page_icon = _PILImage.open(_LOGO_PATH) if _LOGO_PATH.exists() else "🃏"
except Exception:
    _page_icon = "🃏"

st.set_page_config(
    page_title="Intercards Analytics",
    page_icon=_page_icon,
    layout="wide",
    initial_sidebar_state="expanded",
)
aplicar_estilos()

# ---------------------------------------------------------------------------
# Sidebar → AppContext
# ---------------------------------------------------------------------------
ctx = render_sidebar()

# ---------------------------------------------------------------------------
# Cabecera de página
# ---------------------------------------------------------------------------
snap_nombre = ctx.snap_activo["nombre"] if ctx.snap_activo else None
page_header("Intercards Analytics", subtitulo=snap_nombre)

# ---------------------------------------------------------------------------
# Tabs principales
# ---------------------------------------------------------------------------
tab_resumen, tab_ventas, tab_inv, tab_gastos, tab_config = st.tabs([
    "🏠 Resumen",
    "📊 Ventas",
    "📦 Inventario",
    "💸 Finanzas",
    "⚙️ Configuración",
])

# ---------------------------------------------------------------------------
# Persistencia de pestaña activa: restaura la sección después de F5
# ---------------------------------------------------------------------------
import streamlit.components.v1 as _stc
_stc.html("""
<script>
(function () {
    var KEY = 'intercards_tab';
    var INIT = '_ic_tab_ok';

    function doc() { return window.parent.document; }
    function win() { return window.parent; }

    function mainTabs() {
        return Array.from(doc().querySelectorAll('[data-baseweb="tab"]')).slice(0, 5);
    }

    function attachListeners(tabs) {
        tabs.forEach(function (tab, idx) {
            if (tab._ic_bound) return;
            tab._ic_bound = true;
            tab.addEventListener('click', function () {
                sessionStorage.setItem(KEY, String(idx));
            });
        });
    }

    function restoreTab() {
        var saved = sessionStorage.getItem(KEY);
        if (!saved || saved === '0') return;
        var idx = parseInt(saved, 10);
        if (isNaN(idx)) return;
        var tabs = mainTabs();
        if (tabs[idx]) tabs[idx].click();
    }

    function init(attempt) {
        var tabs = mainTabs();
        if (tabs.length < 5) {
            if (attempt < 30) setTimeout(function () { init(attempt + 1); }, 150);
            return;
        }
        attachListeners(tabs);
        if (!win()[INIT]) {
            win()[INIT] = true;
            restoreTab();
        }
    }

    setTimeout(function () { init(0); }, 200);
})();
</script>
""", height=0)

# ---------------------------------------------------------------------------
# Renderizado de páginas
# ---------------------------------------------------------------------------
with tab_resumen:
    render_resumen(
        ctx.df_ventas,
        ctx.df_inventario,
        fecha_inicio=ctx.fecha_inicio,
        fecha_fin=ctx.fecha_fin,
        granularidad=ctx.granularidad,
    )

with tab_ventas:
    render_ventas(ctx)

with tab_inv:
    render_inventario(ctx)

with tab_gastos:
    render_finanzas(ctx)

with tab_config:
    render_configuracion(ctx)
