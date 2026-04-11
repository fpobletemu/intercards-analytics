"""
config.py
=========
Configuración central de la aplicación Intercards Analytics.

Todos los valores pueden sobreescribirse mediante variables de entorno
con el prefijo ``IC_``, lo que permite ajustar el comportamiento sin
modificar el código fuente.

Uso::

    from modules.config import settings
    print(settings.db_path)
"""

from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Directorios base  (resueltos respecto a este archivo → siempre portables)
# ---------------------------------------------------------------------------
_APP_DIR = Path(__file__).parent.parent  # intercards_app/
_DATA_DIR = _APP_DIR / "data"
_ASSETS_DIR = _APP_DIR / "assets"


class _Settings:
    """Configuración lazy: lee env vars en el momento de acceder a cada propiedad."""

    # ── Directorios ──────────────────────────────────────────────────────────
    @property
    def app_dir(self) -> Path:
        return _APP_DIR

    @property
    def data_dir(self) -> Path:
        p = Path(os.environ.get("IC_DATA_DIR", str(_DATA_DIR)))
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def assets_dir(self) -> Path:
        return Path(os.environ.get("IC_ASSETS_DIR", str(_ASSETS_DIR)))

    # ── Base de datos ────────────────────────────────────────────────────────
    @property
    def db_path(self) -> Path:
        return Path(os.environ.get("IC_DB_PATH", str(self.data_dir / "intercards.db")))

    # ── Servidor ─────────────────────────────────────────────────────────────
    @property
    def server_port(self) -> int:
        return int(os.environ.get("IC_PORT", "8501"))

    @property
    def server_address(self) -> str:
        return os.environ.get("IC_ADDRESS", "localhost")

    # ── Feature flags ────────────────────────────────────────────────────────
    @property
    def debug(self) -> bool:
        return os.environ.get("IC_DEBUG", "0") == "1"

    # ── Valores por defecto de negocio ───────────────────────────────────────
    @property
    def default_comision_mp_pct(self) -> float:
        return float(os.environ.get("IC_COMISION_MP_PCT", "3.49"))

    @property
    def default_stock_critico_umbral(self) -> int:
        return int(os.environ.get("IC_STOCK_CRITICO", "3"))


# Instancia singleton — importar siempre desde aquí
settings = _Settings()
