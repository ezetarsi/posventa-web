# -*- coding: utf-8 -*-
"""La base propia de Posventa (`data/posventa.db`): usuarios, feedback y encuestas.

Lo de la Preventa NO se copia acá: se lee de su base en cada pedido (posventa/preventa.py). Acá
vive sólo lo que se releva con los clientes. Nada se borra de verdad: el feedback se marca
`borrado` y cada cambio queda en `feedback_historial`.
"""
import sqlite3

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuario (
    email           TEXT PRIMARY KEY,
    nombre          TEXT,
    rol             TEXT NOT NULL,           -- admin | direccion | administrativo
    clave_hash      TEXT,
    clave_marca     TEXT,                    -- cambia con cada clave nueva: cierra las sesiones abiertas
    activo          INTEGER NOT NULL DEFAULT 1,
    creado          TEXT,
    ultimo_ingreso  TEXT
);

-- EL FEEDBACK: lo que un cliente dice que vendió de un producto que le vendimos en una preventa.
-- `cliente` es la clave del cliente en la Preventa: el id de Odoo («123») o, si el pedido no
-- trae id, «n:<nombre>». Una fila viva por (preventa, cliente, código).
CREATE TABLE IF NOT EXISTS feedback (
    preventa        TEXT NOT NULL,
    cliente         TEXT NOT NULL,
    cliente_nombre  TEXT,
    codigo          TEXT NOT NULL,
    comprado        REAL,                    -- bultos que le vendimos, al momento de cargar
    bultos          REAL,                    -- SELL-OUT: bultos que el cliente vendió
    pct             REAL,                    -- lo mismo en % de lo comprado (0 a 100+)
    puntaje         REAL,                    -- 0 a 100, normalizado desde la escala que se usó
    escala          TEXT,                    -- estrellas | diez | porciento | NULL (carga directa)
    valor           REAL,                    -- lo que se marcó en esa escala (3 estrellas, 7/10, 60%)
    comentario      TEXT,
    origen          TEXT NOT NULL,           -- manual | masivo | encuesta
    encuesta_id     INTEGER,
    usuario         TEXT,                    -- quién lo cargó (en una encuesta, el que la armó)
    actualizado     TEXT,
    borrado         INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (preventa, cliente, codigo)
);

CREATE TABLE IF NOT EXISTS feedback_historial (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    preventa        TEXT NOT NULL,
    cliente         TEXT NOT NULL,
    codigo          TEXT NOT NULL,
    antes           TEXT,                    -- json
    despues         TEXT,                    -- json
    origen          TEXT,
    usuario         TEXT,
    cuando          TEXT
);
CREATE INDEX IF NOT EXISTS ix_fh ON feedback_historial (preventa, cliente, codigo);

-- LAS MINI ENCUESTAS. Una encuesta es un alcance (productos o líneas) y una escala; cada
-- cliente tiene su link con los productos del alcance QUE SE LE VENDIERON.
CREATE TABLE IF NOT EXISTS encuesta (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    preventa        TEXT NOT NULL,
    titulo          TEXT NOT NULL,
    pregunta        TEXT,
    escala          TEXT NOT NULL,           -- estrellas | diez | porciento
    alcance         TEXT,                    -- json: {secciones, marcas, codigos}
    creada_por      TEXT,
    creada          TEXT,
    vence           TEXT,
    cerrada         INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS encuesta_link (
    token           TEXT PRIMARY KEY,
    encuesta_id     INTEGER NOT NULL,
    cliente         TEXT NOT NULL,
    cliente_nombre  TEXT,
    codigos         TEXT NOT NULL,           -- json: los productos que ve este cliente
    abierto         TEXT,                    -- la primera vez que lo abrió
    respondido      TEXT,                    -- la última vez que mandó
    respuestas      INTEGER NOT NULL DEFAULT 0,
    comentario      TEXT                     -- lo que el cliente escribió al pie
);
CREATE INDEX IF NOT EXISTS ix_el ON encuesta_link (encuesta_id);
"""


def conectar():
    config.BASE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(config.BASE), check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA busy_timeout = 8000")
    return con


def inicializar():
    con = conectar()
    try:
        con.executescript(ESQUEMA)
        con.commit()
    finally:
        con.close()
