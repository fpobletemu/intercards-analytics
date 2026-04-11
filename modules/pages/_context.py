"""
pages/_context.py
=================
AppContext: contrato de datos compartidos entre el router (app.py)
y los módulos de página.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


@dataclass
class AppContext:
    """Estado compartido que la fachada (app.py) construye y pasa a cada página.

    Todos los campos son opcionales porque cualquier dato puede estar ausente
    (archivo no cargado, error de parsing, etc.).  Las páginas comprueban
    ``ctx.df_ventas is None`` antes de intentar renderizar datos.
    """

    # ── Datos cargados ────────────────────────────────────────────────────
    df_ventas: pd.DataFrame | None = None
    df_inventario: pd.DataFrame | None = None

    # ── Mensajes de error de carga ────────────────────────────────────────
    error_ventas: str | None = None
    error_inventario: str | None = None

    # ── Snapshot activo ───────────────────────────────────────────────────
    snap_activo: dict | None = None
    snap_activo_id: int | None = None
    ruta_inv_original: Path | None = None

    # ── Filtro global de fechas ───────────────────────────────────────────
    fecha_inicio: pd.Timestamp = field(
        default_factory=lambda: pd.Timestamp.today().normalize() - pd.Timedelta(days=29)
    )
    fecha_fin: pd.Timestamp = field(
        default_factory=lambda: pd.Timestamp.today().normalize()
    )
    granularidad: str = "ME"
