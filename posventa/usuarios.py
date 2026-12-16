# -*- coding: utf-8 -*-
"""Quién entra y qué puede hacer.

Los usuarios son DE POSVENTA (como en Compras: el acceso no depende de la Preventa). La clave va
con PBKDF2-SHA256 y la sesión es una cookie firmada con HMAC, las dos cosas de la biblioteca
estándar. La cookie lleva una huella de la clave: si la clave cambia, las sesiones abiertas se
cierran solas.

Roles, por lo que cada uno necesita hacer:

| rol            | ve la planilla | carga feedback y arma encuestas | administra usuarios |
|----------------|----------------|---------------------------------|---------------------|
| admin          | sí             | sí                              | sí                  |
| direccion      | sí (Santi)     | no                              | no                  |
| administrativo | sí             | sí                              | no                  |
"""
import base64
import hashlib
import hmac
import json
import logging
import secrets
import time

from . import config

log = logging.getLogger("posventa.usuarios")

ROLES = ("admin", "direccion", "administrativo")
NOMBRE_ROL = {"admin": "Administrador", "direccion": "Dirección", "administrativo": "Administrativo de ventas"}
GALLETA = "posventa_sesion"
DURACION = 30 * 24 * 3600
VUELTAS = 240000


# ------------------------------------------------------------------ claves
def hashear(clave):
    sal = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", clave.encode(), sal.encode(), VUELTAS).hex()
    return "%s$%s" % (sal, h)


def coincide(clave, guardado):
    if not guardado or "$" not in guardado:
        guardado = "0" * 32 + "$" + "0" * 64
    sal, h = guardado.split("$", 1)
    otro = hashlib.pbkdf2_hmac("sha256", (clave or "").encode(), sal.encode(), VUELTAS).hex()
    return hmac.compare_digest(otro, h)


# ------------------------------------------------------------------ cookie
def _huella(u):
    texto = (u.get("clave_hash") or "") + "|" + (u.get("clave_marca") or "")
    return hmac.new(config.SECRETO_SESION.encode(), texto.encode(), hashlib.sha256).hexdigest()[:16]


def firmar(u):
    cuerpo = base64.urlsafe_b64encode(json.dumps(
        {"e": u["email"], "h": _huella(u), "v": int(time.time()) + DURACION}).encode()).decode()
    firma = hmac.new(config.SECRETO_SESION.encode(), cuerpo.encode(), hashlib.sha256).hexdigest()[:32]
    return "%s.%s" % (cuerpo, firma)


def _abrir(galleta):
    if not galleta or "." not in galleta:
        return None, None
    cuerpo, firma = galleta.rsplit(".", 1)
    esperada = hmac.new(config.SECRETO_SESION.encode(), cuerpo.encode(), hashlib.sha256).hexdigest()[:32]
    if not hmac.compare_digest(firma, esperada):
        return None, None
    try:
        d = json.loads(base64.urlsafe_b64decode(cuerpo.encode()))
    except Exception:
        return None, None
    if int(d.get("v", 0)) < time.time():
        return None, None
    return d.get("e"), d.get("h")


# ------------------------------------------------------------------ usuarios
def uno(con, email):
    r = con.execute("SELECT * FROM usuario WHERE email=?", ((email or "").strip().lower(),)).fetchone()
    return dict(r) if r else None


def publico(u):
    rol = u["rol"]
    return {"email": u["email"], "nombre": u.get("nombre") or u["email"], "rol": rol,
            "rol_nombre": NOMBRE_ROL.get(rol, rol),
            "puede_cargar": rol in ("admin", "administrativo"),
            "puede_administrar": rol == "admin"}


def autenticar(con, email, clave):
    """(datos públicos, cookie, None) o (None, None, motivo)."""
    u = uno(con, email)
    if u is None or not u.get("activo"):
        coincide(clave, None)               # mismo tiempo que una clave mal puesta
        return None, None, "mail o clave incorrectos"
    if not coincide(clave, u.get("clave_hash")):
        return None, None, "mail o clave incorrectos"
    con.execute("UPDATE usuario SET ultimo_ingreso=? WHERE email=?", (config.ahora_texto(), u["email"]))
    con.commit()
    return publico(u), firmar(u), None


_quien = {}


def quien(con, galleta):
    email, h = _abrir(galleta)
    if not email:
        return None
    hit = _quien.get(email)
    if hit and time.time() - hit[0] < 30:
        u = hit[1]
    else:
        u = uno(con, email)
        _quien[email] = (time.time(), u)
    if not u or not u.get("activo") or not h or not hmac.compare_digest(h, _huella(u)):
        return None
    return publico(u)


def olvidar(email=None):
    if email:
        _quien.pop(email.lower(), None)
    else:
        _quien.clear()


def lista(con):
    return [{"email": r["email"], "nombre": r["nombre"], "rol": r["rol"], "rol_nombre": NOMBRE_ROL.get(r["rol"], r["rol"]),
             "activo": bool(r["activo"]), "creado": r["creado"], "ultimo_ingreso": r["ultimo_ingreso"]}
            for r in con.execute("SELECT * FROM usuario ORDER BY activo DESC, nombre, email")]


def guardar(con, email, nombre=None, rol=None, activo=None, clave=None):
    """Crea o cambia un usuario. Devuelve el usuario como queda."""
    email = (email or "").strip().lower()
    if "@" not in email or len(email) > 120:
        raise ValueError("el mail no es válido")
    if rol is not None and rol not in ROLES:
        raise ValueError("rol desconocido: %s" % rol)
    if clave is not None and len(clave) < 8:
        raise ValueError("la clave tiene que tener 8 caracteres o más")
    u = uno(con, email)
    if u is None:
        if rol is None:
            raise ValueError("falta el rol")
        con.execute("INSERT INTO usuario (email, nombre, rol, activo, creado) VALUES (?, ?, ?, 1, ?)",
                    (email, (nombre or "").strip() or None, rol, config.ahora_texto()))
    else:
        if nombre is not None:
            con.execute("UPDATE usuario SET nombre=? WHERE email=?", (nombre.strip() or None, email))
        if rol is not None:
            con.execute("UPDATE usuario SET rol=? WHERE email=?", (rol, email))
        if activo is not None:
            con.execute("UPDATE usuario SET activo=? WHERE email=?", (1 if activo else 0, email))
    if clave is not None:
        con.execute("UPDATE usuario SET clave_hash=?, clave_marca=? WHERE email=?",
                    (hashear(clave), secrets.token_hex(8), email))
    con.commit()
    olvidar(email)
    return uno(con, email)


def asegurar_admin(con):
    """Si no hay ningún usuario, crea el admin. Sin eso nadie podría entrar."""
    if con.execute("SELECT 1 FROM usuario LIMIT 1").fetchone():
        return
    clave = config.CLAVE_ADMIN or secrets.token_urlsafe(12)
    guardar(con, config.ADMIN_EMAIL, "Administrador", "admin", clave=clave)
    if config.CLAVE_ADMIN:
        log.warning("se creó el administrador %s con la clave de POSVENTA_CLAVE_ADMIN", config.ADMIN_EMAIL)
    else:
        log.warning("se creó el administrador %s con la clave: %s  (cambiala al entrar)", config.ADMIN_EMAIL, clave)
