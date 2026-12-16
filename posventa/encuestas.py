# -*- coding: utf-8 -*-
"""Las mini encuestas: un link por cliente, sin usuario ni clave, para votar rápido desde el celular.

Una encuesta es un ALCANCE (secciones, marcas o códigos sueltos de una preventa) y una ESCALA
(⭐ 1 a 5, 1 a 10 o 0 a 100%). A cada cliente elegido le toca un link con los productos del alcance
QUE SE LE VENDIERON: un cliente que no compró nada del alcance no recibe link.

El link es un token al azar de 22 caracteres: no dice de qué cliente es ni se puede adivinar. Lo que
el cliente manda entra como feedback con origen «encuesta», por el mismo `feedback.guardar` que la
carga manual, así que la regla de «sólo lo que se le vendió» vale igual. La app no manda nada sola:
el link lo comparte el administrativo (copiar o WhatsApp).
"""
import datetime
import json
import secrets

from . import config, feedback, preventa


def _alcance_ok(p, alc):
    if alc.get("codigos") and p["codigo"] in alc["codigos"]:
        return True
    if alc.get("secciones") and (p.get("seccion") or "") in alc["secciones"]:
        return True
    if alc.get("marcas") and (p.get("marca") or "") in alc["marcas"]:
        return True
    return not (alc.get("codigos") or alc.get("secciones") or alc.get("marcas"))


def crear(con, pv, titulo, escala, clientes, alcance, usuario, pregunta=None, dias=None):
    if escala not in feedback.ESCALAS:
        raise feedback.Rechazo("escala desconocida")
    titulo = (titulo or "").strip()[:120]
    if not titulo:
        raise feedback.Rechazo("falta el título")
    alc = {k: sorted({str(x).strip() for x in (alcance or {}).get(k) or () if str(x).strip()})
           for k in ("secciones", "marcas", "codigos")}
    vts = preventa.ventas(pv)
    en_alcance = {p["codigo"] for p in preventa.productos(pv) if _alcance_ok(p, alc)}
    dias = int(dias or config.DIAS_ENCUESTA)
    vence = (config.ahora() + datetime.timedelta(days=max(1, min(dias, 120)))).strftime("%Y-%m-%d %H:%M:%S")
    cur = con.execute("""INSERT INTO encuesta (preventa, titulo, pregunta, escala, alcance, creada_por, creada, vence)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                      (pv, titulo, (pregunta or "").strip()[:300] or None, escala, json.dumps(alc, ensure_ascii=False),
                       usuario, config.ahora_texto(), vence))
    eid = cur.lastrowid
    links, sin = [], []
    for ck in clientes or ():
        c = vts.get(str(ck))
        if c is None:
            sin.append({"cliente": ck, "motivo": "no compró en esta preventa"})
            continue
        cods = [cod for cod in c["productos"] if cod in en_alcance]
        if not cods:
            sin.append({"cliente": ck, "nombre": c["nombre"], "motivo": "no compró nada de lo que pregunta la encuesta"})
            continue
        token = secrets.token_urlsafe(16)
        con.execute("""INSERT INTO encuesta_link (token, encuesta_id, cliente, cliente_nombre, codigos)
                       VALUES (?, ?, ?, ?, ?)""", (token, eid, str(ck), c["nombre"], json.dumps(cods)))
        links.append({"token": token, "cliente": ck, "nombre": c["nombre"], "productos": len(cods)})
    if not links:
        con.rollback()
        raise feedback.Rechazo("ningún cliente elegido compró productos de esa encuesta")
    con.commit()
    return {"id": eid, "links": links, "sin_link": sin}


def lista(con, pv=None):
    sql = """SELECT e.*, COUNT(l.token) AS links, SUM(l.respondido IS NOT NULL) AS respondidos,
                    SUM(l.abierto IS NOT NULL) AS abiertos
               FROM encuesta e LEFT JOIN encuesta_link l ON l.encuesta_id = e.id"""
    args = []
    if pv:
        sql, args = sql + " WHERE e.preventa = ?", [pv]
    salida = []
    for r in con.execute(sql + " GROUP BY e.id ORDER BY e.id DESC", args):
        d = dict(r)
        d["alcance"] = json.loads(d["alcance"] or "{}")
        d["escala_nombre"] = feedback.NOMBRE_ESCALA.get(d["escala"], d["escala"])
        d["vencida"] = bool(d["vence"] and d["vence"] < config.ahora_texto())
        salida.append(d)
    return salida


def detalle(con, eid):
    e = con.execute("SELECT * FROM encuesta WHERE id=?", (eid,)).fetchone()
    if not e:
        return None
    d = dict(e)
    d["alcance"] = json.loads(d["alcance"] or "{}")
    d["escala_nombre"] = feedback.NOMBRE_ESCALA.get(d["escala"], d["escala"])
    d["links"] = [{"token": r["token"], "cliente": r["cliente"], "nombre": r["cliente_nombre"],
                   "productos": len(json.loads(r["codigos"])), "abierto": r["abierto"], "respondido": r["respondido"],
                   "respuestas": r["respuestas"], "comentario": r["comentario"]}
                  for r in con.execute("SELECT * FROM encuesta_link WHERE encuesta_id=? ORDER BY cliente_nombre", (eid,))]
    return d


def cerrar(con, eid, cerrada=True, dias=None):
    if dias:
        vence = (config.ahora() + datetime.timedelta(days=max(1, min(int(dias), 120)))).strftime("%Y-%m-%d %H:%M:%S")
        con.execute("UPDATE encuesta SET vence=? WHERE id=?", (vence, eid))
    con.execute("UPDATE encuesta SET cerrada=? WHERE id=?", (1 if cerrada else 0, eid))
    con.commit()


def _link(con, token):
    r = con.execute("""SELECT l.*, e.preventa, e.titulo, e.pregunta, e.escala, e.vence, e.cerrada, e.creada_por
                         FROM encuesta_link l JOIN encuesta e ON e.id = l.encuesta_id WHERE l.token=?""",
                    (token or "",)).fetchone()
    return dict(r) if r else None


def _vigente(lk):
    if lk is None:
        return "el link no existe"
    if lk["cerrada"]:
        return "esta encuesta ya se cerró"
    if lk["vence"] and lk["vence"] < config.ahora_texto():
        return "esta encuesta venció"
    return None


def publica(con, token):
    """Lo que ve el cliente al abrir su link."""
    lk = _link(con, token)
    motivo = _vigente(lk)
    if motivo:
        raise feedback.Rechazo(motivo)
    if not lk["abierto"]:
        con.execute("UPDATE encuesta_link SET abierto=? WHERE token=?", (config.ahora_texto(), token))
        con.commit()
    cods = json.loads(lk["codigos"])
    prods = {p["codigo"]: p for p in preventa.productos(lk["preventa"])}
    previas = {r["codigo"]: r["valor"] for r in con.execute(
        "SELECT codigo, valor FROM feedback WHERE preventa=? AND cliente=? AND escala=? AND borrado=0 AND origen='encuesta'",
        (lk["preventa"], lk["cliente"], lk["escala"]))}
    lo, hi = feedback.ESCALAS[lk["escala"]]
    items = []
    for cod in cods:
        p = prods.get(cod) or {}
        items.append({"codigo": cod, "descripcion": p.get("descripcion") or p.get("nombre") or cod,
                      "foto": ("/e/%s/foto/%s" % (token, cod)) if p.get("fotos") else None,
                      "valor": previas.get(cod)})
    return {"titulo": lk["titulo"], "pregunta": lk["pregunta"] or _pregunta(lk["escala"]), "escala": lk["escala"],
            "min": lo, "max": hi, "cliente": lk["cliente_nombre"], "items": items, "respondido": lk["respondido"]}


def _pregunta(escala):
    if escala == "porciento":
        return "¿Qué porcentaje vendiste de cada producto?"
    return "¿Qué tan bien se vendió cada producto en tu negocio?"


def foto(con, token, codigo):
    """El archivo de la foto principal de un producto, sólo si está en ese link."""
    lk = _link(con, token)
    if _vigente(lk) or codigo not in json.loads(lk["codigos"]):
        return None
    p = next((x for x in preventa.productos(lk["preventa"]) if x["codigo"] == codigo), None)
    fotos = (p or {}).get("fotos") or []
    if not fotos:
        return None
    if config.FOTOS_URL:
        return preventa.fotos_url(lk["preventa"], fotos[:1])[0]["mini"]      # una URL: main redirige
    ruta = (config.PREVENTA_FOTOS / lk["preventa"] / fotos[0].replace(".webp", "_m.webp", 1))
    if not ruta.is_file():
        ruta = config.PREVENTA_FOTOS / lk["preventa"] / fotos[0]
    return ruta if ruta.is_file() else None


def responder(con, token, respuestas, comentario=None):
    """Guarda lo que mandó el cliente. `respuestas` = {codigo: valor}."""
    lk = _link(con, token)
    motivo = _vigente(lk)
    if motivo:
        raise feedback.Rechazo(motivo)
    if not isinstance(respuestas, dict):
        raise feedback.Rechazo("las respuestas no vienen en el formato esperado")
    permitidos = set(json.loads(lk["codigos"]))
    items = []
    for cod, valor in (respuestas or {}).items():
        if cod not in permitidos or valor in (None, ""):
            continue
        items.append({"cliente": lk["cliente"], "codigo": cod, "escala": lk["escala"], "valor": valor})
    if not items:
        raise feedback.Rechazo("no marcaste ningún producto")
    r = feedback.guardar(con, lk["preventa"], items, "encuesta:%s" % (lk["creada_por"] or ""), "encuesta",
                         encuesta_id=lk["encuesta_id"])
    con.execute("UPDATE encuesta_link SET respondido=?, respuestas=?, comentario=COALESCE(?, comentario) WHERE token=?",
                (config.ahora_texto(), len(items) - len(r["rechazados"]), (comentario or "").strip()[:1000] or None, token))
    con.commit()
    return r
