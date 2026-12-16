# -*- coding: utf-8 -*-
"""La web de Posventa: la planilla de sell-out, la carga de feedback y las mini encuestas."""
import contextvars
import json
import logging
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config, db, encuestas, feedback, preventa, usuarios

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("posventa")

if len(config.SECRETO_SESION) < 32:
    raise SystemExit("POSVENTA_SECRETO_SESION falta o es corto (32 caracteres o más): sin eso las cookies se podrían fabricar")

ESTATICO = Path(__file__).resolve().parent / "static"
VERSION = ""
try:
    VERSION = (config.RAIZ / "version.txt").read_text(encoding="utf8").strip()
except OSError:
    pass

db.inicializar()
_c = db.conectar()
try:
    usuarios.asegurar_admin(_c)
finally:
    _c.close()

app = FastAPI(title=config.TITULO, docs_url=None, redoc_url=None, openapi_url=None)
_quien = contextvars.ContextVar("quien", default=None)
LIBRES = ("/api/sesion", "/api/salir", "/api/publica/")
ESCRIBEN = ("POST", "PUT", "PATCH", "DELETE")
TIPOS = {".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def _otro_sitio(request):
    """Una escritura que no sale de una pantalla nuestra: otro origen, o no es JSON (un <form> de
    otro sitio no puede mandar application/json sin preflight)."""
    origen = request.headers.get("origin")
    if origen and urlsplit(origen).netloc != request.headers.get("host", ""):
        return True
    tipo = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    return tipo != "application/json"


@app.middleware("http")
async def portero(request: Request, call_next):
    ruta = request.url.path
    necesita = ruta.startswith("/api/") or ruta.startswith("/fotos-pv/")
    libre = any(ruta.startswith(x) for x in LIBRES)
    if ruta.startswith("/api/") and request.method in ESCRIBEN and ruta != "/api/salir" and _otro_sitio(request):
        return JSONResponse({"detail": "pedido rechazado: no sale de una pantalla de Posventa"}, status_code=403)
    u = None
    galleta = request.cookies.get(usuarios.GALLETA)
    if galleta:
        def leer():
            con = db.conectar()
            try:
                return usuarios.quien(con, galleta)
            finally:
                con.close()
        try:
            u = await run_in_threadpool(leer)
        except Exception:
            log.exception("no se pudo leer la sesión")
            if necesita and not libre:
                return JSONResponse({"detail": "no se pudo leer tu sesión, probá de nuevo en un momento"}, status_code=503)
    if necesita and not libre and u is None:
        return JSONResponse({"detail": "hay que entrar con usuario y clave"}, status_code=401)
    t = _quien.set(u)
    try:
        r = await call_next(request)
    finally:
        _quien.reset(t)
    if ruta.startswith("/fotos-pv/") or "/foto/" in ruta:
        r.headers["Cache-Control"] = "private, max-age=604800"
    elif ruta.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
        if VERSION:
            r.headers["X-Posventa-Version"] = VERSION
    else:
        r.headers["Cache-Control"] = "no-cache"
    if ruta.startswith("/e/"):
        r.headers["X-Robots-Tag"] = "noindex, nofollow"
        r.headers["Referrer-Policy"] = "no-referrer"
    return r


async def _cuerpo(request):
    """El JSON del pedido, que tiene que ser un objeto: si no, 400 (y no un 500 más adelante)."""
    d = await request.json()
    if not isinstance(d, dict):
        raise HTTPException(400, "formato inválido")
    return d


def quien():
    return _quien.get()


def _exigir(permiso):
    u = quien()
    if not u or not u.get(permiso):
        raise HTTPException(403, "tu usuario no tiene permiso para esto")
    return u


def _json(datos):
    return Response(json.dumps(datos, ensure_ascii=False, default=str, allow_nan=False, separators=(",", ":")),
                    media_type="application/json")


class _Con:
    def __enter__(self):
        self.con = db.conectar()
        return self.con

    def __exit__(self, *a):
        self.con.close()


def _preventa_o_404(pv):
    if not preventa.cabecera(pv):
        raise HTTPException(404, "no existe la preventa %s" % pv)


@app.exception_handler(feedback.Rechazo)
async def _rechazo(request, e):
    return JSONResponse({"detail": str(e)}, status_code=400)


@app.exception_handler(json.JSONDecodeError)
async def _no_json(request, e):
    return JSONResponse({"detail": "el pedido no trae un JSON válido"}, status_code=400)


@app.exception_handler(sqlite3.OperationalError)
async def _base(request, e):
    log.exception("error de base en %s", request.url.path)
    return JSONResponse({"detail": "no se pudo leer la base (%s): probá de nuevo en un momento" % e}, status_code=503)


# ------------------------------------------------------------------ sesión
@app.get("/api/sesion")
def ver_sesion():
    u = quien()
    if not u:
        raise HTTPException(401, "hay que entrar con usuario y clave")
    return dict(u, ambiente=config.AMBIENTE, version=VERSION)


@app.post("/api/sesion")
async def entrar(request: Request):
    d = await _cuerpo(request)
    with _Con() as con:
        u, galleta, motivo = usuarios.autenticar(con, d.get("email"), d.get("clave") or "")
    if not u:
        raise HTTPException(401, motivo)
    r = _json(dict(u, ambiente=config.AMBIENTE, version=VERSION))
    r.set_cookie(usuarios.GALLETA, galleta, max_age=usuarios.DURACION, httponly=True, samesite="lax",
                 secure=config.AMBIENTE == "prod")
    return r


@app.post("/api/salir")
def salir():
    r = _json({"ok": True})
    r.delete_cookie(usuarios.GALLETA)
    return r


@app.post("/api/clave")
async def cambiar_mi_clave(request: Request):
    u = quien()
    d = await _cuerpo(request)
    with _Con() as con:
        guardado = usuarios.uno(con, u["email"])
        if not usuarios.coincide(d.get("actual") or "", guardado.get("clave_hash")):
            raise HTTPException(400, "la clave actual no es esa")
        try:
            nuevo = usuarios.guardar(con, u["email"], clave=d.get("nueva") or "")
        except ValueError as e:
            raise HTTPException(400, str(e))
    r = _json({"ok": True})
    r.set_cookie(usuarios.GALLETA, usuarios.firmar(nuevo), max_age=usuarios.DURACION, httponly=True, samesite="lax",
                 secure=config.AMBIENTE == "prod")
    return r


# ------------------------------------------------------------------ usuarios (admin)
@app.get("/api/usuarios")
def ver_usuarios():
    _exigir("puede_administrar")
    with _Con() as con:
        return {"usuarios": usuarios.lista(con), "roles": [{"rol": r, "nombre": usuarios.NOMBRE_ROL[r]} for r in usuarios.ROLES]}


@app.post("/api/usuarios")
async def guardar_usuario(request: Request):
    yo = _exigir("puede_administrar")
    d = await _cuerpo(request)
    email = (d.get("email") or "").strip().lower()
    if email == yo["email"] and (d.get("rol") not in (None, "admin") or d.get("activo") is False):
        raise HTTPException(400, "no te podés sacar el acceso de administrador a vos mismo")
    with _Con() as con:
        try:
            usuarios.guardar(con, email, d.get("nombre"), d.get("rol"), d.get("activo"), d.get("clave") or None)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return {"usuarios": usuarios.lista(con)}


# ------------------------------------------------------------------ datos de la preventa
@app.get("/api/temporadas")
def ver_temporadas():
    return preventa.temporadas()


@app.get("/api/planilla/{pv}")
def ver_planilla(pv: str):
    _preventa_o_404(pv)
    with _Con() as con:
        return _json(feedback.planilla(con, pv))


@app.get("/api/opciones/{pv}")
def opciones(pv: str):
    """Secciones, marcas y clientes de una preventa, para armar encuestas y filtros."""
    _preventa_o_404(pv)
    prods = preventa.productos(pv)
    vts = preventa.ventas(pv)
    secciones = sorted({p["seccion"] for p in prods if p.get("seccion")})
    marcas = sorted({p["marca"] for p in prods if p.get("marca")})
    clientes = sorted(({"clave": k, "nombre": c["nombre"], "vendedor": c["vendedor"], "productos": len(c["productos"]),
                        "bultos": round(c["bultos"], 2)} for k, c in vts.items()), key=lambda c: c["nombre"])
    return _json({"secciones": secciones, "marcas": marcas, "clientes": clientes,
                  "productos": [{"codigo": p["codigo"], "descripcion": p.get("descripcion") or p.get("nombre"),
                                 "seccion": p.get("seccion"), "marca": p.get("marca")} for p in prods]})


@app.get("/api/cliente")
def ver_cliente(pv: str, cliente: str):
    _preventa_o_404(pv)
    with _Con() as con:
        return _json(feedback.de_cliente(con, pv, cliente))


@app.post("/api/feedback")
async def guardar_feedback(request: Request):
    u = _exigir("puede_cargar")
    d = await _cuerpo(request)
    pv = d.get("preventa") or ""
    _preventa_o_404(pv)
    origen = d.get("origen") if d.get("origen") in ("manual", "masivo") else "manual"
    items = d.get("items") or []
    if not isinstance(items, list) or len(items) > 5000:
        raise HTTPException(400, "el lote tiene que ser una lista de hasta 5000 renglones")
    with _Con() as con:
        return feedback.guardar(con, pv, items, u["email"], origen)


@app.get("/api/historial")
def ver_historial(pv: str, cliente: str = None, codigo: str = None):
    with _Con() as con:
        return _json(feedback.historial(con, pv, cliente, codigo))


# ------------------------------------------------------------------ encuestas
@app.get("/api/encuestas")
def ver_encuestas(pv: str = None):
    with _Con() as con:
        return _json(encuestas.lista(con, pv))


@app.post("/api/encuestas")
async def crear_encuesta(request: Request):
    u = _exigir("puede_cargar")
    d = await _cuerpo(request)
    pv = d.get("preventa") or ""
    _preventa_o_404(pv)
    with _Con() as con:
        return encuestas.crear(con, pv, d.get("titulo"), d.get("escala"), d.get("clientes") or [], d.get("alcance") or {},
                               u["email"], d.get("pregunta"), d.get("dias"))


@app.get("/api/encuestas/{eid}")
def ver_encuesta(eid: int):
    with _Con() as con:
        e = encuestas.detalle(con, eid)
    if not e:
        raise HTTPException(404, "no existe esa encuesta")
    return _json(e)


@app.post("/api/encuestas/{eid}/estado")
async def estado_encuesta(eid: int, request: Request):
    _exigir("puede_cargar")
    d = await _cuerpo(request)
    with _Con() as con:
        encuestas.cerrar(con, eid, bool(d.get("cerrada")), d.get("dias"))
        return encuestas.detalle(con, eid)


# ------------------------------------------------------------------ lo que ve el cliente (sin sesión)
@app.get("/e/{token}")
def pagina_encuesta(token: str):
    return FileResponse(ESTATICO / "encuesta.html", media_type="text/html")


@app.get("/e/{token}/foto/{codigo}")
def foto_encuesta(token: str, codigo: str):
    with _Con() as con:
        ruta = encuestas.foto(con, token, codigo)
    if not ruta:
        raise HTTPException(404)
    if isinstance(ruta, str):
        return RedirectResponse(ruta, status_code=302)
    return FileResponse(ruta, media_type=TIPOS.get(ruta.suffix.lower()))


@app.get("/api/publica/{token}")
def ver_publica(token: str):
    with _Con() as con:
        return _json(encuestas.publica(con, token))


@app.post("/api/publica/{token}")
async def responder_publica(token: str, request: Request):
    d = await _cuerpo(request)
    if not isinstance(d, dict):
        raise HTTPException(400, "formato inválido")
    with _Con() as con:
        r = encuestas.responder(con, token, d.get("respuestas") or {}, d.get("comentario"))
    return {"ok": True, "guardados": r["guardados"], "rechazados": len(r["rechazados"])}


# ------------------------------------------------------------------ fotos y salud
@app.get("/fotos-pv/{clave}/{archivo}")
def foto_preventa(clave: str, archivo: str):
    """Una foto de la Preventa: las mismas que ve Santi allá."""
    base = config.PREVENTA_FOTOS.resolve()
    ruta = (config.PREVENTA_FOTOS / clave / archivo).resolve()
    if ruta.parent.parent != base or not ruta.is_file():
        raise HTTPException(404)
    return FileResponse(ruta, media_type=TIPOS.get(ruta.suffix.lower()))


@app.get("/salud")
def salud():
    pv = preventa.estado()
    try:
        with _Con() as con:
            n = con.execute("SELECT COUNT(*) FROM feedback WHERE borrado=0").fetchone()[0]
        base = {"ok": True, "feedback": n}
    except Exception as e:
        base = {"ok": False, "error": str(e)}
    return {"ok": bool(pv.get("ok") and base.get("ok")), "version": VERSION, "ambiente": config.AMBIENTE,
            "preventa": pv, "base": base}


app.mount("/", StaticFiles(directory=ESTATICO, html=True), name="estatico")
