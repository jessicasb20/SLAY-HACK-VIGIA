"""Base de datos local de VIGÍA (SQLite): suscriptores, reportes de vecinos y avisos enviados.

El archivo es vigia.db, en la raíz del repo. NO se sube a GitHub (.gitignore tiene *.db): cada PC tiene
la suya. Se crea sola la primera vez.

Qué se guarda de una persona: solo el número de su chat de Telegram (hace falta para poder escribirle).
No se guardan nombres, teléfonos ni fotos; de una foto queda la clasificación de Gemini y el punto que
la persona compartió.

    from app import db
    db.suscribir(chat_id, "S030", "Pedregal Alto")
    db.suscriptores_de(["S030", "S018"])      # -> [{"chat_id": ..., "sector_id": ..., "sector": ...}]

Todas las funciones aceptan "ahora" (datetime) para poder probarlas con una hora fija.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")
LIMA = timezone(timedelta(hours=-5))
# VIGIA_DB (opcional, en .env) sirve para usar otra base: por ejemplo, una aparte para ensayar la demo
RUTA = Path(os.getenv("VIGIA_DB") or RAIZ / "vigia.db")

TABLAS = """
CREATE TABLE IF NOT EXISTS suscriptores (
    chat_id    INTEGER NOT NULL,
    sector_id  TEXT NOT NULL,
    sector     TEXT NOT NULL,
    creado     TEXT NOT NULL,
    PRIMARY KEY (chat_id, sector_id)
);
-- Modo Repetición de cada chat: fecha simulada ("2023-03-13") o NULL = hoy
CREATE TABLE IF NOT EXISTS chats (
    chat_id         INTEGER PRIMARY KEY,
    fecha_simulada  TEXT
);
CREATE TABLE IF NOT EXISTS reportes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              REAL NOT NULL,      -- segundos (para comparar horas)
    creado          TEXT NOT NULL,      -- la misma hora, legible (hora de Lima)
    chat_id         INTEGER NOT NULL,
    lat             REAL,
    lon             REAL,
    sector_id       TEXT,
    sector          TEXT,
    quebrada_id     TEXT,
    quebrada        TEXT,
    sectores_abajo  TEXT NOT NULL DEFAULT '[]',   -- ids de los sectores aguas abajo (JSON)
    tipo            TEXT,               -- huaico | inundación | nada
    gravedad        TEXT,               -- ninguna | baja | media | alta
    confianza       REAL,
    descripcion     TEXT,
    modelo          TEXT,
    estado          TEXT NOT NULL,      -- aceptado | rechazado | error (no se pudo revisar la foto)
    motivo          TEXT,               -- por qué se rechazó o por qué no se avisó
    nivel           TEXT NOT NULL,      -- sin aviso | aviso de vecino | alerta comunitaria
    fecha_simulada  TEXT                -- NULL = reporte de verdad; fecha = hecho en modo Repetición
);
CREATE TABLE IF NOT EXISTS alertas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ts              REAL NOT NULL,
    creado          TEXT NOT NULL,
    origen          TEXT NOT NULL,      -- reporte (la quebrada avisa) | nivel (subió el nivel de alerta del sector)
    nivel           TEXT NOT NULL,
    reporte_id      INTEGER,
    quebrada_id     TEXT,
    quebrada        TEXT,
    sectores        TEXT NOT NULL,      -- nombres de los sectores avisados (JSON)
    destinatarios   INTEGER NOT NULL,   -- a cuántos chats había que avisar
    enviados        INTEGER,            -- a cuántos llegó de verdad (lo anota el bot)
    motivo          TEXT,
    fecha_simulada  TEXT
);
-- Último nivel de alerta que se avisó en cada sector (para avisar solo cuando sube)
CREATE TABLE IF NOT EXISTS niveles (
    sector_id  TEXT PRIMARY KEY,
    nivel      TEXT NOT NULL,
    creado     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reportes_ts ON reportes (ts);
CREATE INDEX IF NOT EXISTS alertas_ts ON alertas (ts);
"""


@contextmanager
def conexion():
    """Abre la base (la crea si no existe), guarda los cambios al salir y la cierra."""
    RUTA.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(RUTA, timeout=10)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(TABLAS)
        yield con
        con.commit()
    finally:
        con.close()


def _ahora(ahora=None) -> datetime:
    return (ahora or datetime.now(LIMA)).astimezone(LIMA)


def _hora(ahora=None) -> tuple:
    """(segundos, texto) de una misma hora."""
    a = _ahora(ahora)
    return a.timestamp(), a.isoformat(timespec="seconds")


def _filas(cursor) -> list:
    return [dict(f) for f in cursor.fetchall()]


# ------------------------------ suscriptores ------------------------------

def suscribir(chat_id: int, sector_id: str, sector: str, ahora=None) -> bool:
    """Suscribe un chat a un sector. Devuelve False si ya lo estaba."""
    with conexion() as con:
        c = con.execute("INSERT OR IGNORE INTO suscriptores VALUES (?, ?, ?, ?)",
                        (chat_id, sector_id, sector, _hora(ahora)[1]))
        return c.rowcount == 1


def dar_de_baja(chat_id: int) -> int:
    """Borra todas las suscripciones de un chat y su modo Repetición. Devuelve cuántas suscripciones tenía."""
    with conexion() as con:
        con.execute("DELETE FROM chats WHERE chat_id = ?", (chat_id,))
        return con.execute("DELETE FROM suscriptores WHERE chat_id = ?", (chat_id,)).rowcount


def suscripciones(chat_id: int) -> list:
    """Los sectores a los que está suscrito un chat."""
    with conexion() as con:
        return _filas(con.execute("SELECT sector_id, sector FROM suscriptores WHERE chat_id = ? ORDER BY sector",
                                  (chat_id,)))


def suscriptores_de(sector_ids, fecha: str = "") -> list:
    """Chats suscritos a alguno de esos sectores y que están en el mismo modo que 'fecha' ("" = hoy).

    Un aviso de una simulación solo llega a quien también está en esa simulación: así un ejercicio
    nunca le llega como si fuera real a un vecino que no lo pidió.
    """
    ids = list(sector_ids)
    if not ids:
        return []
    with conexion() as con:
        marcas = ",".join("?" * len(ids))
        return _filas(con.execute(
            f"""SELECT s.chat_id, s.sector_id, s.sector FROM suscriptores s
                LEFT JOIN chats c ON c.chat_id = s.chat_id
                WHERE s.sector_id IN ({marcas}) AND COALESCE(c.fecha_simulada, '') = ?
                ORDER BY s.chat_id, s.sector""", (*ids, fecha or "")))


def sectores_con_suscriptores() -> list:
    """[{sector_id, sector, suscriptores}] de los sectores que tienen al menos un suscriptor."""
    with conexion() as con:
        return _filas(con.execute("""SELECT sector_id, sector, COUNT(*) AS suscriptores FROM suscriptores
                                     GROUP BY sector_id, sector ORDER BY sector"""))


# ------------------------------ modo Repetición por chat ------------------------------

def fecha_simulada(chat_id: int) -> str:
    """"" = hoy; "2023-03-13" = el chat está en modo Repetición de ese día."""
    with conexion() as con:
        f = con.execute("SELECT fecha_simulada FROM chats WHERE chat_id = ?", (chat_id,)).fetchone()
        return (f["fecha_simulada"] if f else "") or ""


def poner_fecha_simulada(chat_id: int, fecha: str = "") -> None:
    with conexion() as con:
        con.execute("INSERT INTO chats VALUES (?, ?) ON CONFLICT(chat_id) DO UPDATE SET fecha_simulada = excluded.fecha_simulada",
                    (chat_id, fecha or None))


# ------------------------------ reportes ------------------------------

def guardar_reporte(chat_id: int, estado: str, nivel: str, lat=None, lon=None, sector_id=None, sector=None,
                    quebrada_id=None, quebrada=None, sectores_abajo=(), tipo=None, gravedad=None, confianza=None,
                    descripcion=None, modelo=None, motivo=None, fecha: str = "", ahora=None) -> int:
    ts, creado = _hora(ahora)
    with conexion() as con:
        c = con.execute(
            """INSERT INTO reportes (ts, creado, chat_id, lat, lon, sector_id, sector, quebrada_id, quebrada,
                                     sectores_abajo, tipo, gravedad, confianza, descripcion, modelo, estado, motivo,
                                     nivel, fecha_simulada)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, creado, chat_id, lat, lon, sector_id, sector, quebrada_id, quebrada,
             json.dumps(list(sectores_abajo)), tipo, gravedad, confianza, descripcion, modelo, estado, motivo,
             nivel, fecha or None))
        return c.lastrowid


def reportes_de_chat(chat_id: int, minutos: int, ahora=None) -> int:
    """Cuántos reportes mandó ese chat en los últimos 'minutos'.

    Cuentan los aceptados y los rechazados; no los que quedaron en "error" porque Gemini no respondió.
    """
    desde = _hora(ahora)[0] - minutos * 60
    with conexion() as con:
        return con.execute("SELECT COUNT(*) FROM reportes WHERE chat_id = ? AND ts > ? AND estado != 'error'",
                           (chat_id, desde)).fetchone()[0]


def reportes_recientes(horas: float = 24, fecha: str = "", solo_con_algo: bool = True, ahora=None) -> list:
    """Reportes aceptados de las últimas 'horas', del más nuevo al más viejo.

    solo_con_algo: deja fuera los que Gemini clasificó como "nada". fecha: "" = los de verdad;
    "2023-03-13" = los hechos en esa simulación.
    """
    desde = _hora(ahora)[0] - horas * 3600
    with conexion() as con:
        filas = _filas(con.execute(
            f"""SELECT * FROM reportes WHERE estado = 'aceptado' AND ts > ? AND COALESCE(fecha_simulada, '') = ?
                {"AND tipo IN ('huaico', 'inundación')" if solo_con_algo else ""} ORDER BY ts DESC""",
            (desde, fecha or "")))
    for f in filas:
        f["sectores_abajo"] = json.loads(f["sectores_abajo"] or "[]")
    return filas


def reporte(reporte_id: int):
    """Un reporte por su número, o None si no existe."""
    with conexion() as con:
        f = con.execute("SELECT * FROM reportes WHERE id = ?", (reporte_id,)).fetchone()
    if not f:
        return None
    return {**dict(f), "sectores_abajo": json.loads(f["sectores_abajo"] or "[]")}


def reportes_en_quebrada(quebrada_id: str, minutos: int, fecha: str = "", ahora=None) -> list:
    """Reportes aceptados de huaico o inundación, con gravedad media o alta, en esa quebrada y en ese tiempo."""
    desde = _hora(ahora)[0] - minutos * 60
    with conexion() as con:
        return _filas(con.execute(
            """SELECT id, chat_id, ts, tipo, gravedad FROM reportes
               WHERE estado = 'aceptado' AND quebrada_id = ? AND ts > ? AND COALESCE(fecha_simulada, '') = ?
                 AND tipo IN ('huaico', 'inundación') AND gravedad IN ('media', 'alta') ORDER BY ts""",
            (quebrada_id, desde, fecha or "")))


# ------------------------------ alertas enviadas ------------------------------

def guardar_alerta(origen: str, nivel: str, sectores, destinatarios: int, reporte_id=None, quebrada_id=None,
                   quebrada=None, motivo=None, fecha: str = "", ahora=None) -> int:
    ts, creado = _hora(ahora)
    with conexion() as con:
        c = con.execute(
            """INSERT INTO alertas (ts, creado, origen, nivel, reporte_id, quebrada_id, quebrada, sectores,
                                    destinatarios, motivo, fecha_simulada) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, creado, origen, nivel, reporte_id, quebrada_id, quebrada, json.dumps(list(sectores), ensure_ascii=False),
             destinatarios, motivo, fecha or None))
        return c.lastrowid


def anotar_enviados(alerta_id: int, enviados: int) -> None:
    """El bot anota a cuántos chats llegó de verdad el aviso."""
    with conexion() as con:
        con.execute("UPDATE alertas SET enviados = ? WHERE id = ?", (enviados, alerta_id))


def ultima_alerta(quebrada_id: str, nivel: str, minutos: int, fecha: str = "", ahora=None):
    """La última alerta de ese nivel en esa quebrada dentro de 'minutos', o None."""
    desde = _hora(ahora)[0] - minutos * 60
    with conexion() as con:
        f = con.execute(
            """SELECT * FROM alertas WHERE origen = 'reporte' AND quebrada_id = ? AND nivel = ? AND ts > ?
               AND COALESCE(fecha_simulada, '') = ? ORDER BY ts DESC LIMIT 1""",
            (quebrada_id, nivel, desde, fecha or "")).fetchone()
        return dict(f) if f else None


def alertas_recientes(horas: float = 48, fecha: str = "", ahora=None) -> list:
    """Avisos enviados en las últimas 'horas' (línea de tiempo), con el punto del reporte que los originó."""
    desde = _hora(ahora)[0] - horas * 3600
    with conexion() as con:
        filas = _filas(con.execute(
            """SELECT a.*, r.lat, r.lon, r.tipo, r.gravedad, r.descripcion FROM alertas a
               LEFT JOIN reportes r ON r.id = a.reporte_id
               WHERE a.ts > ? AND COALESCE(a.fecha_simulada, '') = ? ORDER BY a.ts DESC""", (desde, fecha or "")))
    for f in filas:
        f["sectores"] = json.loads(f["sectores"] or "[]")
    return filas


# ------------------------------ nivel de alerta avisado por sector ------------------------------

def nivel_avisado(sector_id: str):
    with conexion() as con:
        f = con.execute("SELECT nivel FROM niveles WHERE sector_id = ?", (sector_id,)).fetchone()
        return f["nivel"] if f else None


def anotar_nivel(sector_id: str, nivel: str, ahora=None) -> None:
    with conexion() as con:
        con.execute("INSERT INTO niveles VALUES (?, ?, ?) ON CONFLICT(sector_id) DO UPDATE SET nivel = excluded.nivel, "
                    "creado = excluded.creado", (sector_id, nivel, _hora(ahora)[1]))
