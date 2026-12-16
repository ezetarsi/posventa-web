# -*- coding: utf-8 -*-
"""La fuente: la base de la Preventa, en sólo lectura, con las cuentas de la Preventa.

Igual que Compras:
  · su base se abre SIEMPRE en `mode=ro` y con `query_only` (no hay forma de escribirle desde acá);
  · su código (`app/servicio.py`) se carga con otro nombre de paquete, `preventa_app`, y se usa tal
    cual: stock, vendido y % de venta son los MISMOS números que ve Santi en la Preventa.

De acá sale también lo que hace valer la regla dura de Posventa: qué se le vendió a cada cliente
(las líneas de pedido no anuladas). No se le puede cargar feedback a un producto que no se le vendió.
"""
import importlib.util
import os
import sqlite3
import sys
import threading
import time
from urllib.parse import quote

from . import config

_servicio = None
_lock = threading.Lock()
error_carga = None

# Los campos de la planilla de la Preventa que viajan a la de Posventa.
CAMPOS = ("codigo", "nombre", "descripcion", "marca", "seccion", "categoria", "nuevo", "fotos",
          "uxb", "precio", "stock", "vendido", "vendido_odoo", "pct", "saldo", "pedidos")


def _cargar_servicio():
    global _servicio, error_carga
    if _servicio is not None:
        return _servicio
    with _lock:
        if _servicio is not None:
            return _servicio
        # La Preventa resuelve sus rutas por variables de entorno al importarse: se le dicen las
        # nuestras ANTES, para que ningún default suyo apunte a otra base.
        os.environ.setdefault("PREVENTA_BASE", str(config.PREVENTA_DB))
        os.environ.setdefault("PREVENTA_DATOS", str(config.PREVENTA_DB.parent))
        os.environ.setdefault("PREVENTA_FOTOS", str(config.PREVENTA_FOTOS))
        raiz = config.PREVENTA_APP
        try:
            spec = importlib.util.spec_from_file_location(
                "preventa_app", str(raiz / "__init__.py"), submodule_search_locations=[str(raiz)])
            paquete = importlib.util.module_from_spec(spec)
            sys.modules["preventa_app"] = paquete
            spec.loader.exec_module(paquete)
            from preventa_app import servicio   # noqa: E402
            _servicio = servicio
            error_carga = None
        except Exception as e:
            error_carga = "%s: %s" % (type(e).__name__, e)
            sys.modules.pop("preventa_app", None)
            raise
        return _servicio


def conectar():
    uri = "file:%s?mode=ro" % config.PREVENTA_DB.as_posix()
    con = sqlite3.connect(uri, uri=True, check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout = 8000")
    con.execute("PRAGMA query_only = ON")
    return con


def temporadas():
    """[{temporada, rubros: [{clave, titulo, rubro}]}], la más nueva primero (sin las ocultas)."""
    srv = _cargar_servicio()
    con = conectar()
    try:
        filas = con.execute("""SELECT clave, titulo, rubro, temporada FROM preventa
                                WHERE COALESCE(oculta, 0) = 0 ORDER BY titulo""").fetchall()
    finally:
        con.close()
    grupos = {}
    for f in filas:
        grupos.setdefault(f["temporada"], []).append({"clave": f["clave"], "titulo": f["titulo"], "rubro": f["rubro"]})
    orden = getattr(srv, "_orden_temporada", None)
    nombres = sorted(grupos, key=orden, reverse=True) if orden else sorted(grupos, reverse=True)
    return [{"temporada": t, "rubros": grupos[t]} for t in nombres]


def cabecera(clave):
    con = conectar()
    try:
        r = con.execute("SELECT * FROM preventa WHERE clave=?", (clave,)).fetchone()
        return dict(r) if r else None
    finally:
        con.close()


def _marca(con, clave):
    """Lo que cambia cuando cambia algo de una preventa: su sync y sus pedidos."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(preventa)")}
    campos = [c for c in ("sincronizado", "fotos_ver") if c in cols] or ["clave"]
    r = con.execute("SELECT %s FROM preventa WHERE clave=?" % ", ".join(campos), (clave,)).fetchone()
    if not r:
        return None
    p = con.execute("""SELECT COUNT(*), ROUND(TOTAL(bultos), 4), COALESCE(MAX(creado), ''),
                              SUM(estado = 'cancel') FROM pedido WHERE preventa=?""", (clave,)).fetchone()
    return tuple(r) + tuple(p)


_cache = {}             # (qué, clave) -> (marca, cuándo, datos)
_cache_lock = threading.Lock()


def _cacheado(que, clave, calcular):
    con = conectar()
    try:
        m = _marca(con, clave)
        hit = _cache.get((que, clave))
        if hit and hit[0] == m and time.time() - hit[1] < 600:
            return hit[2]
        datos = calcular(con) if m is not None else ([] if que == "productos" else {})
    finally:
        con.close()
    with _cache_lock:
        _cache[(que, clave)] = (m, time.time(), datos)
    return datos


def productos(clave):
    """Las filas de la planilla de la Preventa, recortadas a lo que usa Posventa, en su orden."""
    srv = _cargar_servicio()
    return _cacheado("productos", clave,
                     lambda con: [{k: p.get(k) for k in CAMPOS} for p in srv.productos(con, clave)])


def clave_cliente(cliente_id, nombre):
    return str(cliente_id) if cliente_id is not None else "n:" + (nombre or "").strip()


def ventas(clave):
    """Qué se le vendió a cada cliente en la preventa, en bultos (sin pedidos anulados):
    {cliente: {"nombre", "vendedor", "productos": {codigo: bultos}, "bultos"}}."""
    def calcular(con):
        salida = {}
        for r in con.execute(
                """SELECT p.cliente_id, p.cliente, p.vendedor, l.codigo, SUM(l.bultos) AS b
                     FROM pedido_linea l JOIN pedido p ON p.id = l.pedido_id AND p.preventa = l.preventa
                    WHERE l.preventa = ? AND COALESCE(p.estado, '') <> 'cancel'
                      AND p.cliente IS NOT NULL AND TRIM(p.cliente) <> ''
                    GROUP BY p.cliente_id, p.cliente, l.codigo
                   HAVING SUM(l.bultos) > 0""", (clave,)):
            k = clave_cliente(r["cliente_id"], r["cliente"])
            c = salida.setdefault(k, {"nombre": r["cliente"].strip(), "vendedor": r["vendedor"], "productos": {}, "bultos": 0.0})
            c["productos"][r["codigo"]] = round((c["productos"].get(r["codigo"]) or 0.0) + (r["b"] or 0.0), 4)
            c["bultos"] += r["b"] or 0.0
        return salida
    return _cacheado("ventas", clave, calcular)


def fotos_url(clave, archivos, fotos_ver=None):
    """Las URLs (miniatura y grande) de las fotos de la Preventa: las MISMAS fotos, servidas por /fotos-pv."""
    v = "?v=%s" % fotos_ver if fotos_ver else ""
    base = (config.FOTOS_URL or "/fotos-pv") + "/" + quote(clave)
    salida = []
    for a in archivos or ():
        salida.append({"mini": "%s/%s%s" % (base, quote(a.replace(".webp", "_m.webp", 1)), v),
                       "grande": "%s/%s%s" % (base, quote(a), v)})
    return salida


def estado():
    """Para /salud: si la Preventa se lee y su código se carga."""
    try:
        _cargar_servicio()
        con = conectar()
        try:
            n = con.execute("SELECT COUNT(*) FROM preventa").fetchone()[0]
        finally:
            con.close()
        return {"ok": True, "preventas": n, "base": str(config.PREVENTA_DB)}
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "base": str(config.PREVENTA_DB)}
