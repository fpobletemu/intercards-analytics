"""
database.py
===========
Capa de persistencia SQLite para Intercards Analytics.

Almacena datos que deben sobrevivir reinicios de la app (gastos, caja, etc.).
El archivo de base de datos se guarda en el directorio `data/` junto a los CSVs.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from pathlib import Path

# La BD queda en intercards_app/data/intercards.db
_DB_DIR  = Path(__file__).parent.parent / "data"
_DB_PATH = _DB_DIR / "intercards.db"


def _get_conn() -> sqlite3.Connection:
    _DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _init_db() -> None:
    """Crea las tablas si no existen (idempotente)."""
    with _get_conn() as conn:
        # ── Gastos (fijos y variables) ──────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gastos (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha        TEXT    NOT NULL,
                detalle      TEXT    NOT NULL,
                tipo         TEXT    NOT NULL DEFAULT 'Variable',
                monto        REAL    NOT NULL CHECK(monto > 0),
                ref_externa  TEXT,
                es_proyeccion INTEGER NOT NULL DEFAULT 0
            )
        """)
        # Migración: agrega columna tipo si la tabla ya existía sin ella
        try:
            conn.execute("ALTER TABLE gastos ADD COLUMN tipo TEXT NOT NULL DEFAULT 'Variable'")
        except Exception:
            pass  # columna ya existe
        # Migración: agrega columna ref_externa para identificar importaciones externas
        try:
            conn.execute("ALTER TABLE gastos ADD COLUMN ref_externa TEXT")
        except Exception:
            pass  # columna ya existe
        # Migración: agrega columna es_proyeccion
        try:
            conn.execute("ALTER TABLE gastos ADD COLUMN es_proyeccion INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass  # columna ya existe

        # ── Inversiones (compras comprometidas, aún no recibidas) ───────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS inversiones (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha       TEXT    NOT NULL,
                descripcion TEXT    NOT NULL,
                monto       REAL    NOT NULL CHECK(monto > 0),
                estado      TEXT    NOT NULL DEFAULT 'Pendiente'
            )
        """)

        # ── Activos de la empresa ────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS activos (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_compra TEXT    NOT NULL,
                nombre       TEXT    NOT NULL,
                categoria    TEXT    NOT NULL DEFAULT 'Equipos',
                costo        REAL    NOT NULL CHECK(costo > 0),
                descripcion  TEXT    NOT NULL DEFAULT ''
            )
        """)

        # ── Insumos de embalaje ──────────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS insumos (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre         TEXT    NOT NULL,
                tipo           TEXT    NOT NULL DEFAULT 'Bolsa',
                tamaño         TEXT    NOT NULL DEFAULT '',
                costo_unitario REAL    NOT NULL CHECK(costo_unitario > 0),
                stock_actual   INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS insumos_movimientos (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                insumo_id  INTEGER NOT NULL,
                fecha      TEXT    NOT NULL,
                tipo       TEXT    NOT NULL,
                cantidad   INTEGER NOT NULL CHECK(cantidad > 0),
                nota       TEXT    NOT NULL DEFAULT ''
            )
        """)

        # ── Gastos recurrentes (subscripciones, licencias, cuotas, etc.) ──
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gastos_recurrentes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                detalle         TEXT    NOT NULL,
                tipo            TEXT    NOT NULL DEFAULT 'Fijo',
                periodicidad    TEXT    NOT NULL DEFAULT 'mensual',
                monto_base      REAL    NOT NULL CHECK(monto_base > 0),
                fecha_inicio    TEXT    NOT NULL,
                cuotas_totales  INTEGER NOT NULL DEFAULT 12 CHECK(cuotas_totales >= 1),
                activo          INTEGER NOT NULL DEFAULT 1,
                modalidad       TEXT    NOT NULL DEFAULT 'credito',
                monto_total     REAL    NOT NULL DEFAULT 0,
                fecha_fin       TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS gastos_recurrentes_cuotas (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                recurrente_id   INTEGER NOT NULL REFERENCES gastos_recurrentes(id) ON DELETE CASCADE,
                numero_cuota    INTEGER NOT NULL,
                fecha           TEXT    NOT NULL,
                monto           REAL    NOT NULL CHECK(monto > 0),
                estado          TEXT    NOT NULL DEFAULT 'pendiente'
            )
        """)
        # Migración: agrega columna activo si la tabla ya existía sin ella
        try:
            conn.execute(
                "ALTER TABLE gastos_recurrentes ADD COLUMN activo INTEGER NOT NULL DEFAULT 1"
            )
        except Exception:
            pass
        # Migración: agrega columna modalidad si la tabla ya existía sin ella
        try:
            conn.execute(
                "ALTER TABLE gastos_recurrentes ADD COLUMN modalidad TEXT NOT NULL DEFAULT 'credito'"
            )
        except Exception:
            pass
        # Migración: renombrar modalidad 'cuotas' -> 'credito'
        try:
            conn.execute(
                "UPDATE gastos_recurrentes SET modalidad = 'credito' WHERE modalidad = 'cuotas'"
            )
        except Exception:
            pass
        # Migración: agrega columna monto_total
        try:
            conn.execute(
                "ALTER TABLE gastos_recurrentes ADD COLUMN monto_total REAL NOT NULL DEFAULT 0"
            )
        except Exception:
            pass
        # Migración: agrega columna fecha_fin
        try:
            conn.execute(
                "ALTER TABLE gastos_recurrentes ADD COLUMN fecha_fin TEXT"
            )
        except Exception:
            pass
        # Migración: agrega columna tasa_interes (para amortización francesa)
        try:
            conn.execute(
                "ALTER TABLE gastos_recurrentes ADD COLUMN tasa_interes REAL NOT NULL DEFAULT 0"
            )
        except Exception:
            pass

        # ── Ingresos puntuales (aparte de ventas) ────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ingresos (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha         TEXT    NOT NULL,
                detalle       TEXT    NOT NULL,
                tipo          TEXT    NOT NULL DEFAULT 'Variable',
                monto         REAL    NOT NULL CHECK(monto > 0),
                es_proyeccion INTEGER NOT NULL DEFAULT 0
            )
        """)
        # Migración: agrega columna es_proyeccion a ingresos
        try:
            conn.execute("ALTER TABLE ingresos ADD COLUMN es_proyeccion INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass  # columna ya existe

        # ── Ingresos recurrentes ─────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ingresos_recurrentes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                detalle         TEXT    NOT NULL,
                tipo            TEXT    NOT NULL DEFAULT 'Fijo',
                periodicidad    TEXT    NOT NULL DEFAULT 'mensual',
                monto_base      REAL    NOT NULL CHECK(monto_base > 0),
                fecha_inicio    TEXT    NOT NULL,
                cuotas_totales  INTEGER NOT NULL DEFAULT 12 CHECK(cuotas_totales >= 1),
                activo          INTEGER NOT NULL DEFAULT 1,
                modalidad       TEXT    NOT NULL DEFAULT 'credito',
                monto_total     REAL    NOT NULL DEFAULT 0,
                fecha_fin       TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ingresos_recurrentes_cobros (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                recurrente_id   INTEGER NOT NULL REFERENCES ingresos_recurrentes(id) ON DELETE CASCADE,
                numero_cobro    INTEGER NOT NULL,
                fecha           TEXT    NOT NULL,
                monto           REAL    NOT NULL CHECK(monto > 0),
                estado          TEXT    NOT NULL DEFAULT 'pendiente'
            )
        """)

        # ── Ediciones de inventario (persistencia sin modificar CSV) ───────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS inventario_edits (
                fila    INTEGER NOT NULL,
                columna TEXT    NOT NULL,
                valor   TEXT,
                PRIMARY KEY (fila, columna)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS inventario_meta (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            )
        """)

        # ── Config (clave-valor genérico) ────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS config (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            )
        """)

        # ── Snapshots (pares ventas+inventario) ──────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                nombre          TEXT    NOT NULL,
                timestamp       TEXT    NOT NULL,
                ruta_ventas     TEXT    NOT NULL,
                ruta_inventario TEXT    NOT NULL
            )
        """)

        # ── Migración: agregar snapshot_id a inventario_edits ───────────
        _cols_edits = [
            r[1] for r in conn.execute("PRAGMA table_info(inventario_edits)").fetchall()
        ]
        if "snapshot_id" not in _cols_edits:
            conn.execute("ALTER TABLE inventario_edits RENAME TO inventario_edits_old")
            conn.execute("""
                CREATE TABLE inventario_edits (
                    snapshot_id INTEGER NOT NULL DEFAULT 0,
                    fila        INTEGER NOT NULL,
                    columna     TEXT    NOT NULL,
                    valor       TEXT,
                    PRIMARY KEY (snapshot_id, fila, columna)
                )
            """)
            conn.execute("""
                INSERT INTO inventario_edits (snapshot_id, fila, columna, valor)
                SELECT 0, fila, columna, valor FROM inventario_edits_old
            """)
            conn.execute("DROP TABLE inventario_edits_old")

        # ── Migración: agregar snapshot_id a inventario_meta ────────────
        _cols_meta = [
            r[1] for r in conn.execute("PRAGMA table_info(inventario_meta)").fetchall()
        ]
        if "snapshot_id" not in _cols_meta:
            conn.execute("ALTER TABLE inventario_meta RENAME TO inventario_meta_old")
            conn.execute("""
                CREATE TABLE inventario_meta (
                    snapshot_id INTEGER NOT NULL DEFAULT 0,
                    clave       TEXT    NOT NULL,
                    valor       TEXT    NOT NULL,
                    PRIMARY KEY (snapshot_id, clave)
                )
            """)
            conn.execute("""
                INSERT INTO inventario_meta (snapshot_id, clave, valor)
                SELECT 0, clave, valor FROM inventario_meta_old
            """)
            conn.execute("DROP TABLE inventario_meta_old")

        # ── Remuneraciones (sueldos, bonos, honorarios del equipo) ───────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS remuneraciones (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha        TEXT    NOT NULL,
                nombre       TEXT    NOT NULL,
                rol          TEXT    NOT NULL DEFAULT '',
                tipo         TEXT    NOT NULL DEFAULT 'Sueldo',
                monto        REAL    NOT NULL CHECK(monto > 0),
                pct_comision REAL    NOT NULL DEFAULT 0
            )
        """)
        # Migración: agrega pct_comision si la tabla ya existía sin ella
        try:
            conn.execute(
                "ALTER TABLE remuneraciones ADD COLUMN pct_comision REAL NOT NULL DEFAULT 0"
            )
        except Exception:
            pass  # columna ya existe

        # ── Meta de ventas por mes ────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS meta_ventas (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                anio            INTEGER NOT NULL,
                mes             INTEGER NOT NULL,
                meta_ingresos   REAL    NOT NULL DEFAULT 0,
                meta_pedidos    INTEGER NOT NULL DEFAULT 0,
                UNIQUE(anio, mes)
            )
        """)

        # ── Presupuesto por categoría y mes ──────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS presupuestos (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                anio                INTEGER NOT NULL,
                mes                 INTEGER NOT NULL,
                categoria           TEXT    NOT NULL,
                monto_presupuestado REAL    NOT NULL DEFAULT 0,
                UNIQUE(anio, mes, categoria)
            )
        """)

        # ── Caja Chica ────────────────────────────────────────────────────
        conn.execute("""
            CREATE TABLE IF NOT EXISTS caja_sesiones (
                id             INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha          TEXT    NOT NULL,
                tipo           TEXT    NOT NULL,
                fondo_esperado REAL    NOT NULL DEFAULT 0,
                fondo_contado  REAL    DEFAULT NULL,
                diferencia     REAL    DEFAULT NULL,
                nota           TEXT    NOT NULL DEFAULT '',
                estado         TEXT    NOT NULL DEFAULT 'abierta'
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS caja_movimientos (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                sesion_id  INTEGER NOT NULL REFERENCES caja_sesiones(id) ON DELETE CASCADE,
                hora       TEXT    NOT NULL,
                tipo       TEXT    NOT NULL,
                monto      REAL    NOT NULL CHECK(monto > 0),
                concepto   TEXT    NOT NULL,
                categoria  TEXT    NOT NULL DEFAULT ''
            )
        """)


# Inicializar al importar el módulo
_init_db()


# ---------------------------------------------------------------------------
# API pública — Gastos
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# API pública — Snapshots
# ---------------------------------------------------------------------------

class SnapshotDB:
    """CRUD para la tabla `snapshots` (pares de archivos ventas + inventario)."""

    def crear(self, nombre: str, ruta_ventas: str, ruta_inventario: str) -> int:
        """Inserta un nuevo snapshot. Retorna el id generado."""
        import datetime as _dt
        ts = _dt.datetime.now().isoformat(timespec="seconds")
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO snapshots (nombre, timestamp, ruta_ventas, ruta_inventario) "
                "VALUES (?, ?, ?, ?)",
                (nombre.strip(), ts, str(ruta_ventas), str(ruta_inventario)),
            )
            return cur.lastrowid

    def listar(self) -> list[dict]:
        """Retorna todos los snapshots ordenados por timestamp descendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, nombre, timestamp, ruta_ventas, ruta_inventario "
                "FROM snapshots ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def obtener(self, snapshot_id: int) -> dict | None:
        """Retorna un snapshot por su id, o None si no existe."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT id, nombre, timestamp, ruta_ventas, ruta_inventario "
                "FROM snapshots WHERE id = ?",
                (snapshot_id,),
            ).fetchone()
        return dict(row) if row else None

    def eliminar(self, snapshot_id: int) -> None:
        """Elimina un snapshot y todas sus ediciones."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM inventario_edits WHERE snapshot_id = ?", (snapshot_id,))
            conn.execute("DELETE FROM inventario_meta WHERE snapshot_id = ?", (snapshot_id,))
            conn.execute("DELETE FROM snapshots WHERE id = ?", (snapshot_id,))


# ---------------------------------------------------------------------------
# API pública — Ediciones de inventario
# ---------------------------------------------------------------------------

class InventarioEditsDB:
    """Persiste ediciones del inventario en SQLite sin modificar el CSV original."""

    # Columnas que el editor permite modificar
    _COLS_EDITABLES = [
        "nombre", "prop1_valor", "prop2_valor", "prop3_valor", "categorias",
        "precio", "precio_promo", "costo",
        "stock_mirador", "stock_centro",
        "peso_kg", "alto_cm", "ancho_cm", "profundidad_cm",
        "sku",
    ]

    def guardar(self, df_original: "pd.DataFrame", df_editado: "pd.DataFrame",
                snapshot_id: int = 0) -> int:
        """Compara original vs editado y guarda solo las celdas que cambiaron.

        Returns:
            Cantidad de celdas guardadas.
        """
        import pandas as pd  # noqa: F811

        edits: list[tuple[int, int, str, str]] = []
        for col in self._COLS_EDITABLES:
            if col not in df_original.columns or col not in df_editado.columns:
                continue
            orig = df_original[col].reset_index(drop=True)
            edit = df_editado[col].reset_index(drop=True)
            for idx in range(min(len(orig), len(edit))):
                ov, ev = orig.iloc[idx], edit.iloc[idx]
                # Tratar NaN == NaN como iguales
                both_na = pd.isna(ov) and pd.isna(ev) if not isinstance(ov, str) else False
                if not both_na and ov != ev:
                    edits.append((snapshot_id, idx, col, str(ev)))

        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM inventario_edits WHERE snapshot_id = ?", (snapshot_id,)
            )
            conn.execute(
                "DELETE FROM inventario_meta WHERE snapshot_id = ? AND clave = 'n_filas'",
                (snapshot_id,),
            )
            if edits:
                conn.executemany(
                    "INSERT INTO inventario_edits (snapshot_id, fila, columna, valor) "
                    "VALUES (?, ?, ?, ?)",
                    edits,
                )
            conn.execute(
                "INSERT OR REPLACE INTO inventario_meta (snapshot_id, clave, valor) "
                "VALUES (?, 'n_filas', ?)",
                (snapshot_id, str(len(df_original))),
            )
        return len(edits)

    def aplicar(self, df_original: "pd.DataFrame", snapshot_id: int = 0) -> "pd.DataFrame":
        """Carga las ediciones guardadas y las aplica sobre una copia del original."""
        import pandas as pd  # noqa: F811

        df = df_original.copy()
        with _get_conn() as conn:
            # Verificar que el CSV no cambió de tamaño
            meta = conn.execute(
                "SELECT valor FROM inventario_meta WHERE snapshot_id = ? AND clave = 'n_filas'",
                (snapshot_id,),
            ).fetchone()
            if meta is None or int(meta[0]) != len(df):
                return df  # CSV cambió → ediciones obsoletas, ignorar

            rows = conn.execute(
                "SELECT fila, columna, valor FROM inventario_edits WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchall()

        for row in rows:
            idx, col, val = int(row[0]), row[1], row[2]
            if idx >= len(df) or col not in df.columns:
                continue
            dtype = df[col].dtype
            if pd.api.types.is_integer_dtype(dtype):
                val = int(float(val))
            elif pd.api.types.is_float_dtype(dtype):
                val = float(val)
            df.iat[idx, df.columns.get_loc(col)] = val

        if "stock_mirador" in df.columns and "stock_centro" in df.columns:
            df["stock_total"] = (
                df["stock_mirador"].fillna(0) + df["stock_centro"].fillna(0)
            ).astype(int)
        return df

    def limpiar(self, snapshot_id: int = 0) -> None:
        """Elimina todas las ediciones guardadas para un snapshot."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM inventario_edits WHERE snapshot_id = ?", (snapshot_id,)
            )
            conn.execute(
                "DELETE FROM inventario_meta WHERE snapshot_id = ? AND clave = 'n_filas'",
                (snapshot_id,),
            )

    def hay_cambios(self, snapshot_id: int = 0) -> bool:
        """Retorna True si hay ediciones guardadas para el snapshot."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM inventario_edits WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()
            return row[0] > 0

    def cantidad_cambios(self, snapshot_id: int = 0) -> int:
        """Retorna la cantidad de celdas editadas guardadas para el snapshot."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM inventario_edits WHERE snapshot_id = ?",
                (snapshot_id,),
            ).fetchone()
            return row[0]


class IngresosDB:
    """Interfaz CRUD para la tabla `ingresos` (puntuales, aparte de ventas)."""

    TIPOS = ["Fijo", "Variable"]

    def listar(
        self,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna ingresos ordenados por fecha descendente, opcionalmente filtrados por rango."""
        sql = "SELECT id, fecha, detalle, tipo, monto, es_proyeccion FROM ingresos"
        params: list = []
        conds: list[str] = []
        if fecha_inicio:
            conds.append("fecha >= ?")
            params.append(str(fecha_inicio))
        if fecha_fin:
            conds.append("fecha <= ?")
            params.append(str(fecha_fin))
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY fecha DESC, id DESC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def listar_por_tipo(
        self,
        tipo: str,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna ingresos de un tipo, opcionalmente filtrados por rango de fechas."""
        sql = "SELECT id, fecha, detalle, tipo, monto, es_proyeccion FROM ingresos WHERE tipo = ?"
        params: list = [tipo]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        sql += " ORDER BY fecha DESC, id DESC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def listar_proyectados(
        self,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna solo los ingresos marcados como proyección, opcionalmente filtrados por rango."""
        sql = "SELECT id, fecha, detalle, tipo, monto, es_proyeccion FROM ingresos WHERE es_proyeccion = 1"
        params: list = []
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        sql += " ORDER BY fecha ASC, id ASC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def agregar(
        self,
        fecha: date | str,
        detalle: str,
        monto: float,
        tipo: str = "Variable",
        es_proyeccion: bool = False,
    ) -> int:
        """Inserta un nuevo ingreso. Retorna el id generado.

        Si la fecha es futura y ``es_proyeccion`` es False lanza ValueError.
        Pasa ``es_proyeccion=True`` para permitir fechas futuras como flujo proyectado.
        """
        if isinstance(fecha, str):
            fecha_obj = date.fromisoformat(fecha)
        else:
            fecha_obj = fecha
        if fecha_obj > date.today() and not es_proyeccion:
            raise ValueError("fecha_futura")
        fecha_str = fecha_obj.isoformat()
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO ingresos (fecha, detalle, tipo, monto, es_proyeccion) VALUES (?, ?, ?, ?, ?)",
                (fecha_str, detalle.strip(), tipo, float(monto), int(es_proyeccion)),
            )
            return cur.lastrowid

    def actualizar(self, ingreso_id: int, fecha: date | str, detalle: str,
                   monto: float, tipo: str = "Variable") -> None:
        """Actualiza los campos de un ingreso existente."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE ingresos SET fecha = ?, detalle = ?, tipo = ?, monto = ? WHERE id = ?",
                (fecha_str, detalle.strip(), tipo, float(monto), ingreso_id),
            )

    def eliminar(self, ingreso_id: int) -> None:
        """Elimina un ingreso por su id."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM ingresos WHERE id = ?", (ingreso_id,))

    def total(self, fecha_inicio: str | None = None, fecha_fin: str | None = None,
              incluir_proyeccion: bool = False) -> float:
        """Suma total de ingresos. Por defecto excluye proyecciones (es_proyeccion=0)."""
        sql = "SELECT COALESCE(SUM(monto), 0) FROM ingresos WHERE es_proyeccion = ?"
        params: list = [int(incluir_proyeccion)]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])

    def total_por_tipo(self, tipo: str, fecha_inicio: str | None = None, fecha_fin: str | None = None,
                      incluir_proyeccion: bool = False) -> float:
        """Suma de ingresos de un tipo específico, excluyendo proyecciones por defecto."""
        sql = "SELECT COALESCE(SUM(monto), 0) FROM ingresos WHERE tipo = ? AND es_proyeccion = ?"
        params: list = [tipo, int(incluir_proyeccion)]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])


class IngresosRecurrentesDB:
    """
    Gestiona ingresos que se repiten periódicamente (arriendos, pensiones,
    cuotas de cobro, etc.).

    Mismo flujo que RecurrentesDB pero para ingresos.
    """

    PERIODICIDADES = ["mensual", "anual"]
    MODALIDADES    = ["credito", "subscripcion"]

    @staticmethod
    def _fecha_cobro(fecha_ini: date, n: int, periodicidad: str) -> date:
        """Calcula la fecha del cobro n-ésimo (0-indexed)."""
        import calendar
        if periodicidad == "anual":
            anio = fecha_ini.year + n
            mes  = fecha_ini.month
        else:
            total_meses = fecha_ini.month - 1 + n
            anio = fecha_ini.year + total_meses // 12
            mes  = total_meses % 12 + 1
        dia = min(fecha_ini.day, calendar.monthrange(anio, mes)[1])
        return date(anio, mes, dia)

    def agregar(
        self,
        detalle: str,
        tipo: str,
        periodicidad: str,
        monto_base: float,
        fecha_inicio: date | str,
        cuotas_totales: int,
        modalidad: str = "credito",
        monto_total: float = 0.0,
        fecha_fin: date | str | None = None,
    ) -> int:
        """Crea la definición de recurrencia y pre-genera los cobros."""
        fecha_ini = (
            fecha_inicio
            if isinstance(fecha_inicio, date)
            else date.fromisoformat(str(fecha_inicio))
        )
        hoy = date.today()
        fecha_fin_parsed: date | None = None
        if fecha_fin:
            fecha_fin_parsed = (
                fecha_fin if isinstance(fecha_fin, date)
                else date.fromisoformat(str(fecha_fin))
            )

        if modalidad == "subscripcion":
            tope = min(hoy, fecha_fin_parsed) if fecha_fin_parsed else hoy
            n = 0
            while self._fecha_cobro(fecha_ini, n, periodicidad) <= tope:
                n += 1
            cuotas_totales = max(n, 1)

        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO ingresos_recurrentes "
                "(detalle, tipo, periodicidad, monto_base, fecha_inicio, "
                " cuotas_totales, modalidad, monto_total, fecha_fin) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    detalle.strip(), tipo, periodicidad,
                    float(monto_base), fecha_ini.isoformat(),
                    int(cuotas_totales), modalidad, float(monto_total),
                    fecha_fin_parsed.isoformat() if fecha_fin_parsed else None,
                ),
            )
            rec_id = cur.lastrowid
            for i in range(int(cuotas_totales)):
                fecha_c = self._fecha_cobro(fecha_ini, i, periodicidad)
                estado = (
                    "cobrado" if modalidad == "subscripcion" and fecha_c < hoy
                    else "pendiente"
                )
                conn.execute(
                    "INSERT INTO ingresos_recurrentes_cobros "
                    "(recurrente_id, numero_cobro, fecha, monto, estado) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (rec_id, i + 1, fecha_c.isoformat(), float(monto_base), estado),
                )
        return rec_id

    def listar(self) -> list[dict]:
        """Retorna todas las recurrencias con número de cobros cobrados."""
        with _get_conn() as conn:
            rows = conn.execute(
                """
                SELECT r.id, r.detalle, r.tipo, r.periodicidad, r.monto_base,
                       r.fecha_inicio, r.cuotas_totales, r.activo, r.modalidad,
                       r.monto_total, r.fecha_fin,
                       COUNT(CASE WHEN c.estado = 'cobrado' THEN 1 END) AS cobros_cobrados
                FROM ingresos_recurrentes r
                LEFT JOIN ingresos_recurrentes_cobros c ON c.recurrente_id = r.id
                GROUP BY r.id
                ORDER BY r.fecha_inicio DESC, r.id DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def actualizar(
        self, rec_id: int, detalle: str, tipo: str, periodicidad: str,
        monto_base: float, fecha_inicio: date | str, cuotas_totales: int,
        modalidad: str = "credito", monto_total: float = 0.0,
        fecha_fin: date | str | None = None,
    ) -> None:
        """Actualiza la cabecera de la recurrencia (no regenera cobros)."""
        fecha_str = (
            fecha_inicio.isoformat()
            if isinstance(fecha_inicio, date) else str(fecha_inicio)
        )
        fecha_fin_str: str | None = None
        if fecha_fin:
            fecha_fin_str = (
                fecha_fin.isoformat() if isinstance(fecha_fin, date) else str(fecha_fin)
            )
        with _get_conn() as conn:
            conn.execute(
                "UPDATE ingresos_recurrentes "
                "SET detalle = ?, tipo = ?, periodicidad = ?, monto_base = ?, "
                "    fecha_inicio = ?, cuotas_totales = ?, modalidad = ?, "
                "    monto_total = ?, fecha_fin = ? "
                "WHERE id = ?",
                (
                    detalle.strip(), tipo, periodicidad,
                    float(monto_base), fecha_str, int(cuotas_totales),
                    modalidad, float(monto_total), fecha_fin_str, rec_id,
                ),
            )

    def eliminar(self, rec_id: int) -> None:
        """Elimina la recurrencia y todos sus cobros."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM ingresos_recurrentes_cobros WHERE recurrente_id = ?",
                (rec_id,),
            )
            conn.execute(
                "DELETE FROM ingresos_recurrentes WHERE id = ?", (rec_id,)
            )

    def set_activo(self, rec_id: int, activo: bool) -> None:
        """Activa o pausa una recurrencia de ingreso."""
        with _get_conn() as conn:
            conn.execute(
                "UPDATE ingresos_recurrentes SET activo = ? WHERE id = ?",
                (1 if activo else 0, rec_id),
            )

    def sincronizar_subscripciones(self) -> None:
        """Genera cobros faltantes hasta hoy para subscripciones activas."""
        hoy = date.today()
        with _get_conn() as conn:
            subs = conn.execute(
                "SELECT id, fecha_inicio, periodicidad, monto_base, "
                "       cuotas_totales, fecha_fin "
                "FROM ingresos_recurrentes "
                "WHERE activo = 1 AND modalidad = 'subscripcion'"
            ).fetchall()
            for sub in subs:
                rid          = sub["id"]
                fecha_ini    = date.fromisoformat(sub["fecha_inicio"])
                periodicidad = sub["periodicidad"]
                monto_base   = float(sub["monto_base"])
                cuotas_act   = int(sub["cuotas_totales"])
                fecha_fin_s  = sub["fecha_fin"]
                tope = hoy
                if fecha_fin_s:
                    tope = min(hoy, date.fromisoformat(fecha_fin_s))
                n = 0
                while self._fecha_cobro(fecha_ini, n, periodicidad) <= tope:
                    n += 1
                cuotas_necesarias = max(n, 1)
                if cuotas_necesarias > cuotas_act:
                    for i in range(cuotas_act, cuotas_necesarias):
                        fecha_c = self._fecha_cobro(fecha_ini, i, periodicidad)
                        estado = "cobrado" if fecha_c < hoy else "pendiente"
                        conn.execute(
                            "INSERT INTO ingresos_recurrentes_cobros "
                            "(recurrente_id, numero_cobro, fecha, monto, estado) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (rid, i + 1, fecha_c.isoformat(), monto_base, estado),
                        )
                    conn.execute(
                        "UPDATE ingresos_recurrentes SET cuotas_totales = ? WHERE id = ?",
                        (cuotas_necesarias, rid),
                    )

    def listar_cobros(self, rec_id: int) -> list[dict]:
        """Retorna todos los cobros de una recurrencia, orden ascendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, recurrente_id, numero_cobro, fecha, monto, estado "
                "FROM ingresos_recurrentes_cobros "
                "WHERE recurrente_id = ? ORDER BY numero_cobro ASC",
                (rec_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def actualizar_cobro(
        self, cobro_id: int, fecha: date | str, monto: float, estado: str
    ) -> None:
        """Actualiza fecha, monto y estado de un cobro individual."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE ingresos_recurrentes_cobros "
                "SET fecha = ?, monto = ?, estado = ? WHERE id = ?",
                (fecha_str, float(monto), estado, cobro_id),
            )

    def marcar_cobro(self, cobro_id: int, estado: str) -> None:
        """Cambia el estado de un cobro ('pendiente' o 'cobrado')."""
        with _get_conn() as conn:
            conn.execute(
                "UPDATE ingresos_recurrentes_cobros SET estado = ? WHERE id = ?",
                (estado, cobro_id),
            )

    def cobros_como_lista(self) -> list[dict]:
        """Retorna todos los cobros de recurrencias activas como lista unificada."""
        with _get_conn() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.fecha, r.detalle, r.tipo, c.monto, c.estado,
                       r.periodicidad, c.numero_cobro, r.cuotas_totales, r.id AS recurrente_id
                FROM ingresos_recurrentes_cobros c
                JOIN ingresos_recurrentes r ON r.id = c.recurrente_id
                WHERE r.activo = 1
                ORDER BY c.fecha ASC, c.id ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def total_cobrado(self, fecha_inicio: str | None = None, fecha_fin: str | None = None) -> float:
        """Suma de cobros con estado 'cobrado' en recurrencias activas."""
        sql = (
            "SELECT COALESCE(SUM(c.monto), 0) "
            "FROM ingresos_recurrentes_cobros c "
            "JOIN ingresos_recurrentes r ON r.id = c.recurrente_id "
            "WHERE r.activo = 1 AND c.estado = 'cobrado'"
        )
        params: list = []
        if fecha_inicio:
            sql += " AND c.fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND c.fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])

    def total_proyectado(self) -> float:
        """Suma de todos los cobros (cobrados + pendientes) en recurrencias activas."""
        with _get_conn() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(c.monto), 0)
                FROM ingresos_recurrentes_cobros c
                JOIN ingresos_recurrentes r ON r.id = c.recurrente_id
                WHERE r.activo = 1
                """
            ).fetchone()
        return float(row[0])


class GastosDB:
    """Interfaz CRUD para la tabla `gastos` (fijos y variables)."""

    TIPOS = ["Fijo", "Variable"]

    def listar(
        self,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna gastos ordenados por fecha descendente, opcionalmente filtrados por rango."""
        sql = "SELECT id, fecha, detalle, tipo, monto, ref_externa, es_proyeccion FROM gastos"
        params: list = []
        conds: list[str] = []
        if fecha_inicio:
            conds.append("fecha >= ?")
            params.append(str(fecha_inicio))
        if fecha_fin:
            conds.append("fecha <= ?")
            params.append(str(fecha_fin))
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY fecha DESC, id DESC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def listar_por_tipo(
        self,
        tipo: str,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna gastos de un tipo, opcionalmente filtrados por rango de fechas."""
        sql = "SELECT id, fecha, detalle, tipo, monto, ref_externa, es_proyeccion FROM gastos WHERE tipo = ?"
        params: list = [tipo]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        sql += " ORDER BY fecha DESC, id DESC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def listar_proyectados(
        self,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna solo los gastos marcados como proyección, opcionalmente filtrados por rango."""
        sql = "SELECT id, fecha, detalle, tipo, monto, ref_externa, es_proyeccion FROM gastos WHERE es_proyeccion = 1"
        params: list = []
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        sql += " ORDER BY fecha ASC, id ASC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def agregar(
        self,
        fecha: date | str,
        detalle: str,
        monto: float,
        tipo: str = "Variable",
        ref_externa: str | None = None,
        es_proyeccion: bool = False,
    ) -> int:
        """Inserta un nuevo gasto. Retorna el id generado.

        Si la fecha es futura y ``es_proyeccion`` es False lanza ValueError.
        Pasa ``es_proyeccion=True`` para permitir fechas futuras como flujo proyectado.
        """
        if isinstance(fecha, str):
            fecha_obj = date.fromisoformat(fecha)
        else:
            fecha_obj = fecha
        if fecha_obj > date.today() and not es_proyeccion:
            raise ValueError("fecha_futura")
        fecha_str = fecha_obj.isoformat()
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO gastos (fecha, detalle, tipo, monto, ref_externa, es_proyeccion) VALUES (?, ?, ?, ?, ?, ?)",
                (fecha_str, detalle.strip(), tipo, float(monto), ref_externa, int(es_proyeccion)),
            )
            return cur.lastrowid

    def refs_externas_existentes(self) -> set[str]:
        """Retorna el conjunto de ref_externa ya almacenados (excluye NULL)."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT ref_externa FROM gastos WHERE ref_externa IS NOT NULL"
            ).fetchall()
        return {r[0] for r in rows}

    def agregar_muchos(self, registros: list[dict]) -> int:
        """Inserta múltiples gastos en lote. Cada dict debe tener:
        fecha, detalle, monto, tipo, ref_externa. Retorna cantidad insertada."""
        if not registros:
            return 0
        data = []
        for r in registros:
            f = r["fecha"]
            fecha_str = f.isoformat() if isinstance(f, date) else str(f)
            data.append((
                fecha_str,
                str(r["detalle"]).strip(),
                str(r.get("tipo", "Variable")),
                float(r["monto"]),
                r.get("ref_externa"),
            ))
        with _get_conn() as conn:
            conn.executemany(
                "INSERT INTO gastos (fecha, detalle, tipo, monto, ref_externa) "
                "VALUES (?, ?, ?, ?, ?)",
                data,
            )
        return len(data)

    def actualizar(self, gasto_id: int, fecha: date | str, detalle: str,
                   monto: float, tipo: str = "Variable") -> None:
        """Actualiza los campos de un gasto existente."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE gastos SET fecha = ?, detalle = ?, tipo = ?, monto = ? WHERE id = ?",
                (fecha_str, detalle.strip(), tipo, float(monto), gasto_id),
            )

    def eliminar(self, gasto_id: int) -> None:
        """Elimina un gasto por su id."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM gastos WHERE id = ?", (gasto_id,))

    def total(self, fecha_inicio: str | None = None, fecha_fin: str | None = None,
              incluir_proyeccion: bool = False) -> float:
        """Suma total de gastos. Por defecto excluye proyecciones (es_proyeccion=0)."""
        sql = "SELECT COALESCE(SUM(monto), 0) FROM gastos WHERE es_proyeccion = ?"
        params: list = [int(incluir_proyeccion)]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])

    def total_por_tipo(self, tipo: str, fecha_inicio: str | None = None, fecha_fin: str | None = None,
                      incluir_proyeccion: bool = False) -> float:
        """Suma de gastos de un tipo específico, excluyendo proyecciones por defecto."""
        sql = "SELECT COALESCE(SUM(monto), 0) FROM gastos WHERE tipo = ? AND es_proyeccion = ?"
        params: list = [tipo, int(incluir_proyeccion)]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])


# ---------------------------------------------------------------------------
# API pública — Inversiones (compras comprometidas, aún no recibidas)
# ---------------------------------------------------------------------------

class InversionesDB:
    """Interfaz CRUD para la tabla `inversiones`."""

    ESTADOS = ["Pendiente", "Recibido"]

    def listar(self) -> list[dict]:
        """Retorna todas las inversiones ordenadas por fecha descendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, fecha, descripcion, monto, estado "
                "FROM inversiones ORDER BY fecha DESC, id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def agregar(self, fecha: date | str, descripcion: str, monto: float) -> int:
        """Inserta una nueva inversión pendiente. Retorna el id generado."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO inversiones (fecha, descripcion, monto) VALUES (?, ?, ?)",
                (fecha_str, descripcion.strip(), float(monto)),
            )
            return cur.lastrowid

    def actualizar(self, inv_id: int, fecha: date | str, descripcion: str,
                   monto: float, estado: str = "Pendiente") -> None:
        """Actualiza los campos de una inversión."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE inversiones SET fecha = ?, descripcion = ?, monto = ?, estado = ? "
                "WHERE id = ?",
                (fecha_str, descripcion.strip(), float(monto), estado, inv_id),
            )

    def marcar_recibido(self, inv_id: int) -> None:
        """Cambia el estado de una inversión a 'Recibido'."""
        with _get_conn() as conn:
            conn.execute(
                "UPDATE inversiones SET estado = 'Recibido' WHERE id = ?", (inv_id,)
            )

    def eliminar(self, inv_id: int) -> None:
        """Elimina una inversión por su id."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM inversiones WHERE id = ?", (inv_id,))

    def total_pendiente(self) -> float:
        """Suma de inversiones en estado 'Pendiente'."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(monto), 0) FROM inversiones WHERE estado = 'Pendiente'"
            ).fetchone()
        return float(row[0])

    def total(self) -> float:
        """Suma total de todas las inversiones."""
        with _get_conn() as conn:
            row = conn.execute("SELECT COALESCE(SUM(monto), 0) FROM inversiones").fetchone()
        return float(row[0])


# ---------------------------------------------------------------------------
# API pública — Activos de la empresa
# ---------------------------------------------------------------------------

class ActivosDB:
    """Interfaz CRUD para la tabla `activos`."""

    CATEGORIAS = ["Equipos", "Tecnología", "Mobiliario", "Vehículos", "Inmuebles", "Otro"]

    def listar(self) -> list[dict]:
        """Retorna todos los activos ordenados por fecha de compra descendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, fecha_compra, nombre, categoria, costo, descripcion "
                "FROM activos ORDER BY fecha_compra DESC, id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def agregar(self, fecha_compra: date | str, nombre: str, categoria: str,
                costo: float, descripcion: str = "") -> int:
        """Inserta un nuevo activo. Retorna el id generado."""
        fecha_str = fecha_compra.isoformat() if isinstance(fecha_compra, date) else str(fecha_compra)
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO activos (fecha_compra, nombre, categoria, costo, descripcion) "
                "VALUES (?, ?, ?, ?, ?)",
                (fecha_str, nombre.strip(), categoria, float(costo), descripcion.strip()),
            )
            return cur.lastrowid

    def actualizar(self, activo_id: int, fecha_compra: date | str, nombre: str,
                   categoria: str, costo: float, descripcion: str = "") -> None:
        """Actualiza los campos de un activo."""
        fecha_str = fecha_compra.isoformat() if isinstance(fecha_compra, date) else str(fecha_compra)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE activos SET fecha_compra = ?, nombre = ?, categoria = ?, "
                "costo = ?, descripcion = ? WHERE id = ?",
                (fecha_str, nombre.strip(), categoria, float(costo), descripcion.strip(), activo_id),
            )

    def eliminar(self, activo_id: int) -> None:
        """Elimina un activo por su id."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM activos WHERE id = ?", (activo_id,))

    def total(self) -> float:
        """Suma del costo de todos los activos registrados."""
        with _get_conn() as conn:
            row = conn.execute("SELECT COALESCE(SUM(costo), 0) FROM activos").fetchone()
        return float(row[0])


# ---------------------------------------------------------------------------
# API pública — Insumos de embalaje
# ---------------------------------------------------------------------------

class InsumosDB:
    """Interfaz CRUD para insumos de embalaje (bolsas, cajas, sobres, etc.)."""

    TIPOS = ["Bolsa", "Caja", "Sobre", "Otro"]

    def listar(self) -> list[dict]:
        """Retorna todos los insumos ordenados por nombre."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, nombre, tipo, tamaño, costo_unitario, stock_actual "
                "FROM insumos ORDER BY nombre ASC, id ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def agregar(self, nombre: str, tipo: str, tamaño: str,
                costo_unitario: float) -> int:
        """Inserta un nuevo insumo con stock inicial 0. Retorna el id generado."""
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO insumos (nombre, tipo, tamaño, costo_unitario) "
                "VALUES (?, ?, ?, ?)",
                (nombre.strip(), tipo, tamaño.strip(), float(costo_unitario)),
            )
            return cur.lastrowid

    def actualizar(self, insumo_id: int, nombre: str, tipo: str, tamaño: str,
                   costo_unitario: float) -> None:
        """Actualiza los campos de un insumo (no modifica el stock)."""
        with _get_conn() as conn:
            conn.execute(
                "UPDATE insumos SET nombre = ?, tipo = ?, tamaño = ?, costo_unitario = ? "
                "WHERE id = ?",
                (nombre.strip(), tipo, tamaño.strip(), float(costo_unitario), insumo_id),
            )

    def eliminar(self, insumo_id: int) -> None:
        """Elimina un insumo y todos sus movimientos asociados."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM insumos_movimientos WHERE insumo_id = ?", (insumo_id,)
            )
            conn.execute("DELETE FROM insumos WHERE id = ?", (insumo_id,))

    def registrar_compra(self, insumo_id: int, fecha: date | str,
                         cantidad: int, nota: str = "") -> None:
        """Registra una compra: suma al stock e inserta un movimiento."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO insumos_movimientos (insumo_id, fecha, tipo, cantidad, nota) "
                "VALUES (?, ?, 'compra', ?, ?)",
                (insumo_id, fecha_str, int(cantidad), nota.strip()),
            )
            conn.execute(
                "UPDATE insumos SET stock_actual = stock_actual + ? WHERE id = ?",
                (int(cantidad), insumo_id),
            )

    def registrar_uso(self, insumo_id: int, fecha: date | str,
                      cantidad: int, nota: str = "") -> None:
        """Registra un uso de stock. Lanza ValueError si el stock es insuficiente."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT stock_actual FROM insumos WHERE id = ?", (insumo_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"Insumo con id {insumo_id} no existe.")
            if row["stock_actual"] < int(cantidad):
                raise ValueError(
                    f"Stock insuficiente: se piden {cantidad} pero hay {row['stock_actual']}."
                )
            conn.execute(
                "INSERT INTO insumos_movimientos (insumo_id, fecha, tipo, cantidad, nota) "
                "VALUES (?, ?, 'uso', ?, ?)",
                (insumo_id, fecha_str, int(cantidad), nota.strip()),
            )
            conn.execute(
                "UPDATE insumos SET stock_actual = stock_actual - ? WHERE id = ?",
                (int(cantidad), insumo_id),
            )

    def listar_movimientos(self, insumo_id: int) -> list[dict]:
        """Retorna los movimientos de un insumo específico, orden descendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, insumo_id, fecha, tipo, cantidad, nota "
                "FROM insumos_movimientos WHERE insumo_id = ? "
                "ORDER BY fecha DESC, id DESC",
                (insumo_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def listar_movimientos_todos(self) -> list[dict]:
        """Retorna todos los movimientos con el nombre del insumo, orden descendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT m.id, m.insumo_id, i.nombre, m.fecha, m.tipo, m.cantidad, m.nota "
                "FROM insumos_movimientos m "
                "JOIN insumos i ON i.id = m.insumo_id "
                "ORDER BY m.fecha DESC, m.id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def total_valor_stock(self) -> float:
        """Valor total del stock: SUMA(costo_unitario × stock_actual)."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(costo_unitario * stock_actual), 0) FROM insumos"
            ).fetchone()
        return float(row[0])


# ---------------------------------------------------------------------------
# API pública — Gastos recurrentes (mensual / anual)
# ---------------------------------------------------------------------------

class RecurrentesDB:
    """
    Gestiona gastos que se repiten periódicamente (subscripciones, licencias,
    cuotas con interés, etc.).

    Flujo:
      1. ``agregar`` crea la definición de recurrencia y genera todas sus cuotas.
      2. Cada cuota tiene estado ``'pendiente'`` | ``'pagado'``.
      3. Las cuotas se pueden editar individualmente (monto puede variar por interés).
      4. Para estadísticas se exponen mediante ``cuotas_como_lista``.
    """

    PERIODICIDADES = ["mensual", "anual"]
    MODALIDADES    = ["credito", "subscripcion"]

    @staticmethod
    def _fecha_cuota(fecha_ini: date, n: int, periodicidad: str) -> date:
        """Calcula la fecha de la cuota/cobro n-ésimo (0-indexed) a partir de fecha_ini."""
        import calendar
        if periodicidad == "anual":
            anio = fecha_ini.year + n
            mes  = fecha_ini.month
        else:  # mensual
            total_meses = fecha_ini.month - 1 + n
            anio = fecha_ini.year + total_meses // 12
            mes  = total_meses % 12 + 1
        dia = min(fecha_ini.day, calendar.monthrange(anio, mes)[1])
        return date(anio, mes, dia)

    # ------------------------------------------------------------------ CRUD
    def agregar(
        self,
        detalle: str,
        tipo: str,
        periodicidad: str,
        monto_base: float,
        fecha_inicio: date | str,
        cuotas_totales: int,
        modalidad: str = "credito",
        monto_total: float = 0.0,
        fecha_fin: date | str | None = None,
        tasa_interes: float = 0.0,
    ) -> int:
        """
        Crea la definición de recurrencia y pre-genera los cobros/cuotas.

        Modalidades:
        - ``'credito'``: monto_total se divide en cuotas_totales pagos.
          Si ``tasa_interes > 0`` las cuotas se calculan con amortización
          francesa (cuota fija con capital/interés variable).
          ``monto_base`` = monto por cuota sin interés (o cuota francesa si tasa>0).
        - ``'subscripcion'``: cobro periódico de ``monto_base``.
          Se generan cobros desde ``fecha_inicio`` hasta hoy (o ``fecha_fin``
          si se indicó). Los cobros con fecha anterior a hoy se marcan 'pagado'.
        """
        from modules.finanzas import calcular_amortizacion

        fecha_ini = (
            fecha_inicio
            if isinstance(fecha_inicio, date)
            else date.fromisoformat(str(fecha_inicio))
        )
        hoy = date.today()
        fecha_fin_parsed: date | None = None
        if fecha_fin:
            fecha_fin_parsed = (
                fecha_fin if isinstance(fecha_fin, date)
                else date.fromisoformat(str(fecha_fin))
            )

        if modalidad == "subscripcion":
            # Calcular cuántos cobros desde fecha_inicio hasta hoy (o fecha_fin)
            tope = min(hoy, fecha_fin_parsed) if fecha_fin_parsed else hoy
            n = 0
            while self._fecha_cuota(fecha_ini, n, periodicidad) <= tope:
                n += 1
            cuotas_totales = max(n, 1)

        # Calcular tabla de amortización si aplica
        tabla_amort: list[dict] | None = None
        if modalidad == "credito" and tasa_interes > 0 and monto_total > 0:
            tabla_amort = calcular_amortizacion(monto_total, tasa_interes, cuotas_totales)
            monto_base = tabla_amort[0]["cuota"]  # cuota fija del período 1

        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO gastos_recurrentes "
                "(detalle, tipo, periodicidad, monto_base, fecha_inicio, "
                " cuotas_totales, modalidad, monto_total, fecha_fin, tasa_interes) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    detalle.strip(),
                    tipo,
                    periodicidad,
                    float(monto_base),
                    fecha_ini.isoformat(),
                    int(cuotas_totales),
                    modalidad,
                    float(monto_total),
                    fecha_fin_parsed.isoformat() if fecha_fin_parsed else None,
                    float(tasa_interes),
                ),
            )
            rec_id = cur.lastrowid
            for i in range(int(cuotas_totales)):
                fecha_c = self._fecha_cuota(fecha_ini, i, periodicidad)
                estado = (
                    "pagado" if modalidad == "subscripcion" and fecha_c < hoy
                    else "pendiente"
                )
                # Monto de la cuota: usar tabla de amortización si existe
                if tabla_amort is not None:
                    monto_cuota_i = float(tabla_amort[i]["cuota"])
                else:
                    monto_cuota_i = float(monto_base)
                conn.execute(
                    "INSERT INTO gastos_recurrentes_cuotas "
                    "(recurrente_id, numero_cuota, fecha, monto, estado) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (rec_id, i + 1, fecha_c.isoformat(), monto_cuota_i, estado),
                )
        return rec_id

    def listar(self) -> list[dict]:
        """Retorna todas las recurrencias con número de cuotas pagadas."""
        with _get_conn() as conn:
            rows = conn.execute(
                """
                SELECT r.id, r.detalle, r.tipo, r.periodicidad, r.monto_base,
                       r.fecha_inicio, r.cuotas_totales, r.activo, r.modalidad,
                       r.monto_total, r.fecha_fin, r.tasa_interes,
                       COUNT(CASE WHEN c.estado = 'pagado' THEN 1 END) AS cuotas_pagadas
                FROM gastos_recurrentes r
                LEFT JOIN gastos_recurrentes_cuotas c ON c.recurrente_id = r.id
                GROUP BY r.id
                ORDER BY r.fecha_inicio DESC, r.id DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def actualizar(
        self,
        rec_id: int,
        detalle: str,
        tipo: str,
        periodicidad: str,
        monto_base: float,
        fecha_inicio: date | str,
        cuotas_totales: int,
        modalidad: str = "credito",
        monto_total: float = 0.0,
        fecha_fin: date | str | None = None,
        tasa_interes: float = 0.0,
    ) -> None:
        """Actualiza la cabecera de la recurrencia (no regenera cuotas)."""
        fecha_str = (
            fecha_inicio.isoformat()
            if isinstance(fecha_inicio, date)
            else str(fecha_inicio)
        )
        fecha_fin_str: str | None = None
        if fecha_fin:
            fecha_fin_str = (
                fecha_fin.isoformat() if isinstance(fecha_fin, date)
                else str(fecha_fin)
            )
        with _get_conn() as conn:
            conn.execute(
                "UPDATE gastos_recurrentes "
                "SET detalle = ?, tipo = ?, periodicidad = ?, monto_base = ?, "
                "    fecha_inicio = ?, cuotas_totales = ?, modalidad = ?, "
                "    monto_total = ?, fecha_fin = ?, tasa_interes = ? "
                "WHERE id = ?",
                (
                    detalle.strip(),
                    tipo,
                    periodicidad,
                    float(monto_base),
                    fecha_str,
                    int(cuotas_totales),
                    modalidad,
                    float(monto_total),
                    fecha_fin_str,
                    float(tasa_interes),
                    rec_id,
                ),
            )

    def eliminar(self, rec_id: int) -> None:
        """Elimina la recurrencia y todas sus cuotas en cascada."""
        with _get_conn() as conn:
            # SQLite no activa ON DELETE CASCADE si los PRAGMAs están apagados;
            # borramos cuotas primero para garantizar integridad.
            conn.execute(
                "DELETE FROM gastos_recurrentes_cuotas WHERE recurrente_id = ?",
                (rec_id,),
            )
            conn.execute(
                "DELETE FROM gastos_recurrentes WHERE id = ?", (rec_id,)
            )

    def set_activo(self, rec_id: int, activo: bool) -> None:
        """Activa o pausa una recurrencia."""
        with _get_conn() as conn:
            conn.execute(
                "UPDATE gastos_recurrentes SET activo = ? WHERE id = ?",
                (1 if activo else 0, rec_id),
            )

    def sincronizar_subscripciones(self) -> None:
        """
        Para cada subscripción activa sin fecha_fin (o con fecha_fin futura),
        genera cobros faltantes hasta hoy.

        Los cobros con fecha anterior a hoy se marcan como ``'pagado'``;
        el del período actual queda como ``'pendiente'``.
        """
        hoy = date.today()
        with _get_conn() as conn:
            subs = conn.execute(
                "SELECT id, fecha_inicio, periodicidad, monto_base, "
                "       cuotas_totales, fecha_fin "
                "FROM gastos_recurrentes "
                "WHERE activo = 1 AND modalidad = 'subscripcion'"
            ).fetchall()
            for sub in subs:
                rid          = sub["id"]
                fecha_ini    = date.fromisoformat(sub["fecha_inicio"])
                periodicidad = sub["periodicidad"]
                monto_base   = float(sub["monto_base"])
                cuotas_act   = int(sub["cuotas_totales"])
                fecha_fin_s  = sub["fecha_fin"]
                tope = hoy
                if fecha_fin_s:
                    fecha_fin_d = date.fromisoformat(fecha_fin_s)
                    tope = min(hoy, fecha_fin_d)

                n = 0
                while self._fecha_cuota(fecha_ini, n, periodicidad) <= tope:
                    n += 1
                cuotas_necesarias = max(n, 1)

                if cuotas_necesarias > cuotas_act:
                    for i in range(cuotas_act, cuotas_necesarias):
                        fecha_c = self._fecha_cuota(fecha_ini, i, periodicidad)
                        estado = "pagado" if fecha_c < hoy else "pendiente"
                        conn.execute(
                            "INSERT INTO gastos_recurrentes_cuotas "
                            "(recurrente_id, numero_cuota, fecha, monto, estado) "
                            "VALUES (?, ?, ?, ?, ?)",
                            (rid, i + 1, fecha_c.isoformat(), monto_base, estado),
                        )
                    conn.execute(
                        "UPDATE gastos_recurrentes SET cuotas_totales = ? WHERE id = ?",
                        (cuotas_necesarias, rid),
                    )

    # ------------------------------------------------------------------ Cuotas
    def listar_cuotas(self, rec_id: int) -> list[dict]:
        """Retorna todas las cuotas de una recurrencia, orden ascendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, recurrente_id, numero_cuota, fecha, monto, estado "
                "FROM gastos_recurrentes_cuotas "
                "WHERE recurrente_id = ? ORDER BY numero_cuota ASC",
                (rec_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def actualizar_cuota(
        self, cuota_id: int, fecha: date | str, monto: float, estado: str
    ) -> None:
        """Actualiza fecha, monto y estado de una cuota individual."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE gastos_recurrentes_cuotas "
                "SET fecha = ?, monto = ?, estado = ? WHERE id = ?",
                (fecha_str, float(monto), estado, cuota_id),
            )

    def marcar_cuota(self, cuota_id: int, estado: str) -> None:
        """Cambia el estado de una cuota ('pendiente' o 'pagado')."""
        with _get_conn() as conn:
            conn.execute(
                "UPDATE gastos_recurrentes_cuotas SET estado = ? WHERE id = ?",
                (estado, cuota_id),
            )

    def cuotas_como_lista(self) -> list[dict]:
        """
        Retorna todas las cuotas de recurrencias activas como lista de dicts
        con campos: fecha, detalle, tipo, monto, estado, periodicidad.
        Útil para unificar con gastos puntuales en estadísticas.
        """
        with _get_conn() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.fecha, r.detalle, r.tipo, c.monto, c.estado,
                       r.periodicidad, c.numero_cuota, r.cuotas_totales, r.id AS recurrente_id
                FROM gastos_recurrentes_cuotas c
                JOIN gastos_recurrentes r ON r.id = c.recurrente_id
                WHERE r.activo = 1
                ORDER BY c.fecha ASC, c.id ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def total_pagado(self, fecha_inicio: str | None = None, fecha_fin: str | None = None) -> float:
        """Suma de cuotas con estado 'pagado' en recurrencias activas, opcionalmente filtrada por rango."""
        sql = (
            "SELECT COALESCE(SUM(c.monto), 0) "
            "FROM gastos_recurrentes_cuotas c "
            "JOIN gastos_recurrentes r ON r.id = c.recurrente_id "
            "WHERE r.activo = 1 AND c.estado = 'pagado'"
        )
        params: list = []
        if fecha_inicio:
            sql += " AND c.fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND c.fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])

    def total_proyectado(self) -> float:
        """Suma de todas las cuotas (pagadas + pendientes) en recurrencias activas."""
        with _get_conn() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(c.monto), 0)
                FROM gastos_recurrentes_cuotas c
                JOIN gastos_recurrentes r ON r.id = c.recurrente_id
                WHERE r.activo = 1
                """
            ).fetchone()
        return float(row[0])


# ---------------------------------------------------------------------------
# API pública — Config (clave-valor genérico)
# ---------------------------------------------------------------------------

def config_get(clave: str, default: float = 0.0) -> float:
    """Lee un valor numérico de la tabla config. Retorna `default` si no existe."""
    with _get_conn() as conn:
        row = conn.execute("SELECT valor FROM config WHERE clave = ?", (clave,)).fetchone()
    return float(row["valor"]) if row else default


def config_set(clave: str, valor: float) -> None:
    """Guarda o actualiza un valor numérico en la tabla config."""
    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO config (clave, valor) VALUES (?, ?)"
            " ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor",
            (clave, str(float(valor))),
        )


# ---------------------------------------------------------------------------
# API pública — Remuneraciones
# ---------------------------------------------------------------------------

class RemuneracionesDB:
    """CRUD para la tabla `remuneraciones` (sueldos, bonos, honorarios, comisiones)."""

    TIPOS = ["Sueldo", "Bono", "Honorario", "Comisión"]

    def agregar(
        self,
        fecha: "date | str",
        nombre: str,
        rol: str,
        tipo: str,
        monto: float,
        pct_comision: float = 0.0,
    ) -> int:
        """Inserta una nueva remuneración. Retorna el id generado."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO remuneraciones (fecha, nombre, rol, tipo, monto, pct_comision) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (fecha_str, nombre.strip(), rol.strip(), tipo, float(monto), float(pct_comision)),
            )
            return cur.lastrowid

    def listar(
        self,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna remuneraciones en orden descendente, filtradas opcionalmente por rango."""
        sql = "SELECT id, fecha, nombre, rol, tipo, monto, pct_comision FROM remuneraciones"
        params: list = []
        conds: list[str] = []
        if fecha_inicio:
            conds.append("fecha >= ?")
            params.append(str(fecha_inicio))
        if fecha_fin:
            conds.append("fecha <= ?")
            params.append(str(fecha_fin))
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY fecha DESC, id DESC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def actualizar(
        self,
        rem_id: int,
        fecha: "date | str",
        nombre: str,
        rol: str,
        tipo: str,
        monto: float,
        pct_comision: float = 0.0,
    ) -> None:
        """Actualiza una remuneración existente."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            conn.execute(
                "UPDATE remuneraciones "
                "SET fecha = ?, nombre = ?, rol = ?, tipo = ?, monto = ?, pct_comision = ? "
                "WHERE id = ?",
                (fecha_str, nombre.strip(), rol.strip(), tipo, float(monto), float(pct_comision), rem_id),
            )

    def eliminar(self, rem_id: int) -> None:
        """Elimina una remuneración por su id."""
        with _get_conn() as conn:
            conn.execute("DELETE FROM remuneraciones WHERE id = ?", (rem_id,))

    def total(
        self,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> float:
        """Suma total de remuneraciones, opcionalmente filtrada por rango de fechas."""
        sql = "SELECT COALESCE(SUM(monto), 0) FROM remuneraciones"
        params: list = []
        conds: list[str] = []
        if fecha_inicio:
            conds.append("fecha >= ?")
            params.append(str(fecha_inicio))
        if fecha_fin:
            conds.append("fecha <= ?")
            params.append(str(fecha_fin))
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])

    def total_por_tipo(
        self,
        tipo: str,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> float:
        """Suma de remuneraciones de un tipo específico."""
        sql = "SELECT COALESCE(SUM(monto), 0) FROM remuneraciones WHERE tipo = ?"
        params: list = [tipo]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        with _get_conn() as conn:
            row = conn.execute(sql, params).fetchone()
        return float(row[0])

    def listar_por_nombre(
        self,
        nombre: str,
        fecha_inicio: str | None = None,
        fecha_fin: str | None = None,
    ) -> list[dict]:
        """Retorna remuneraciones de un nombre/persona específica."""
        sql = "SELECT id, fecha, nombre, rol, tipo, monto, pct_comision FROM remuneraciones WHERE nombre = ?"
        params: list = [nombre]
        if fecha_inicio:
            sql += " AND fecha >= ?"
            params.append(str(fecha_inicio))
        if fecha_fin:
            sql += " AND fecha <= ?"
            params.append(str(fecha_fin))
        sql += " ORDER BY fecha DESC, id DESC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# API pública — Meta de ventas
# ---------------------------------------------------------------------------

class MetaVentasDB:
    """CRUD para `meta_ventas` (objetivo mensual de ingresos y pedidos)."""

    def upsert(self, anio: int, mes: int, meta_ingresos: float, meta_pedidos: int) -> None:
        """Crea o actualiza la meta de ventas para un mes dado."""
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO meta_ventas (anio, mes, meta_ingresos, meta_pedidos) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(anio, mes) DO UPDATE SET "
                "meta_ingresos = excluded.meta_ingresos, "
                "meta_pedidos  = excluded.meta_pedidos",
                (int(anio), int(mes), float(meta_ingresos), int(meta_pedidos)),
            )

    def obtener(self, anio: int, mes: int) -> dict | None:
        """Retorna la meta para el mes indicado, o None si no existe."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT id, anio, mes, meta_ingresos, meta_pedidos "
                "FROM meta_ventas WHERE anio = ? AND mes = ?",
                (int(anio), int(mes)),
            ).fetchone()
        return dict(row) if row else None

    def listar(self) -> list[dict]:
        """Retorna todas las metas ordenadas cronológicamente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, anio, mes, meta_ingresos, meta_pedidos "
                "FROM meta_ventas ORDER BY anio DESC, mes DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def eliminar(self, anio: int, mes: int) -> None:
        """Elimina la meta del mes indicado."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM meta_ventas WHERE anio = ? AND mes = ?",
                (int(anio), int(mes)),
            )


# ---------------------------------------------------------------------------
# API pública — Presupuesto por categoría
# ---------------------------------------------------------------------------

class PresupuestoDB:
    """CRUD para `presupuestos` (gasto planificado por categoría y mes)."""

    CATEGORIAS = [
        "Remuneraciones", "Insumos", "Marketing", "Arriendo",
        "Software", "Transporte", "Otro",
    ]

    def upsert(self, anio: int, mes: int, categoria: str, monto: float) -> None:
        """Crea o actualiza el presupuesto de una categoría en un mes."""
        with _get_conn() as conn:
            conn.execute(
                "INSERT INTO presupuestos (anio, mes, categoria, monto_presupuestado) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(anio, mes, categoria) DO UPDATE SET "
                "monto_presupuestado = excluded.monto_presupuestado",
                (int(anio), int(mes), categoria.strip(), float(monto)),
            )

    def listar(self, anio: int | None = None, mes: int | None = None) -> list[dict]:
        """Retorna presupuestos, opcionalmente filtrados por año y/o mes."""
        sql = "SELECT id, anio, mes, categoria, monto_presupuestado FROM presupuestos"
        params: list = []
        conds: list[str] = []
        if anio is not None:
            conds.append("anio = ?")
            params.append(int(anio))
        if mes is not None:
            conds.append("mes = ?")
            params.append(int(mes))
        if conds:
            sql += " WHERE " + " AND ".join(conds)
        sql += " ORDER BY anio DESC, mes DESC, categoria ASC"
        with _get_conn() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def eliminar(self, anio: int, mes: int, categoria: str) -> None:
        """Elimina la entrada de presupuesto para el mes y categoría dados."""
        with _get_conn() as conn:
            conn.execute(
                "DELETE FROM presupuestos WHERE anio = ? AND mes = ? AND categoria = ?",
                (int(anio), int(mes), categoria.strip()),
            )

    def total_presupuestado(self, anio: int, mes: int) -> float:
        """Suma del presupuesto total para un mes dado."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(monto_presupuestado), 0) "
                "FROM presupuestos WHERE anio = ? AND mes = ?",
                (int(anio), int(mes)),
            ).fetchone()
        return float(row[0])


# ---------------------------------------------------------------------------
# API pública — Caja Chica
# ---------------------------------------------------------------------------

class CajaChicaDB:
    """Gestión de sesiones y movimientos de caja chica."""

    TIPOS_MOV = ["ingreso", "egreso"]
    CATEGORIAS = [
        "Ventas efectivo", "Cambio", "Gastos operacionales",
        "Retiro", "Depósito", "Otro",
    ]

    # ── Sesiones ──────────────────────────────────────────────────────────

    def abrir_caja(self, fecha: date | str, fondo_inicial: float, nota: str = "") -> int:
        """Abre una nueva sesión de caja. Retorna el sesion_id generado."""
        fecha_str = fecha.isoformat() if isinstance(fecha, date) else str(fecha)
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO caja_sesiones (fecha, tipo, fondo_esperado, nota, estado) "
                "VALUES (?, 'apertura', ?, ?, 'abierta')",
                (fecha_str, float(fondo_inicial), nota.strip()),
            )
            return cur.lastrowid

    def sesion_activa(self) -> dict | None:
        """Retorna la sesión con estado='abierta', o None si no existe ninguna."""
        with _get_conn() as conn:
            row = conn.execute(
                "SELECT id, fecha, tipo, fondo_esperado, nota, estado "
                "FROM caja_sesiones WHERE estado = 'abierta' ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def cerrar_caja(self, sesion_id: int, fondo_contado: float, nota: str = "") -> dict:
        """Cierra la sesión, calcula diferencia y retorna info del cierre."""
        saldo = self.saldo_teorico(sesion_id)
        diferencia = fondo_contado - saldo
        with _get_conn() as conn:
            conn.execute(
                "UPDATE caja_sesiones "
                "SET estado='cerrada', fondo_contado=?, diferencia=?, nota=? "
                "WHERE id=?",
                (float(fondo_contado), float(diferencia), nota.strip(), int(sesion_id)),
            )
        return {
            "sesion_id": sesion_id,
            "saldo_teorico": saldo,
            "fondo_contado": fondo_contado,
            "diferencia": diferencia,
        }

    def historial_sesiones(self, n: int = 30) -> list[dict]:
        """Retorna las últimas n sesiones ordenadas por id descendente."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, fecha, tipo, fondo_esperado, fondo_contado, diferencia, nota, estado "
                "FROM caja_sesiones ORDER BY id DESC LIMIT ?",
                (int(n),),
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Movimientos ───────────────────────────────────────────────────────

    def registrar_movimiento(
        self,
        sesion_id: int,
        tipo: str,
        monto: float,
        concepto: str,
        categoria: str = "",
    ) -> int:
        """Registra un movimiento en la sesión indicada. Retorna el id generado."""
        if tipo not in self.TIPOS_MOV:
            raise ValueError(f"tipo debe ser uno de {self.TIPOS_MOV}")
        hora = datetime.now().strftime("%H:%M:%S")
        with _get_conn() as conn:
            cur = conn.execute(
                "INSERT INTO caja_movimientos (sesion_id, hora, tipo, monto, concepto, categoria) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (int(sesion_id), hora, tipo, float(monto), concepto.strip(), categoria.strip()),
            )
            return cur.lastrowid

    def movimientos_sesion(self, sesion_id: int) -> list[dict]:
        """Retorna todos los movimientos de una sesión, ordenados por id."""
        with _get_conn() as conn:
            rows = conn.execute(
                "SELECT id, sesion_id, hora, tipo, monto, concepto, categoria "
                "FROM caja_movimientos WHERE sesion_id = ? ORDER BY id ASC",
                (int(sesion_id),),
            ).fetchall()
        return [dict(r) for r in rows]

    def saldo_teorico(self, sesion_id: int) -> float:
        """Calcula: fondo_esperado + Σingresos − Σegresos para la sesión."""
        with _get_conn() as conn:
            row_fondo = conn.execute(
                "SELECT fondo_esperado FROM caja_sesiones WHERE id = ?",
                (int(sesion_id),),
            ).fetchone()
            if row_fondo is None:
                raise ValueError(f"Sesión {sesion_id} no existe")
            fondo = float(row_fondo[0])
            row_mov = conn.execute(
                "SELECT "
                "  COALESCE(SUM(CASE WHEN tipo='ingreso' THEN monto ELSE 0 END), 0) AS ing, "
                "  COALESCE(SUM(CASE WHEN tipo='egreso'  THEN monto ELSE 0 END), 0) AS egr "
                "FROM caja_movimientos WHERE sesion_id = ?",
                (int(sesion_id),),
            ).fetchone()
        return fondo + float(row_mov[0]) - float(row_mov[1])

