# -*- coding: utf-8 -*-
"""El feedback de los clientes y sus cuentas.

LA REGLA DURA: no se le puede cargar feedback a un producto de un cliente al que no se le vendió.
Se valida ACÁ, en el servidor, contra las líneas de pedido de la Preventa (preventa.ventas), y no
sólo en la pantalla: una carga masiva, un pegado desde Excel o un link de encuesta manipulado pasan
por el mismo control.

Un dato de sell-out puede llegar en bultos o en % de lo comprado: se guarda el que vino y se
calcula el otro con lo que le vendimos. El puntaje se guarda siempre de 0 a 100, venga de la escala
que venga:

| escala     | valores | a 0–100          |
|------------|---------|------------------|
| estrellas  | 1 a 5   | (n − 1) × 25     |
| diez       | 1 a 10  | (n − 1) × 100/9  |
| porciento  | 0 a 100 | directo (y además es el % vendido) |
"""
import json

from . import config, preventa

ESCALAS = {"estrellas": (1, 5), "diez": (1, 10), "porciento": (0, 100)}
NOMBRE_ESCALA = {"estrellas": "1 a 5 estrellas", "diez": "Puntaje del 1 al 10", "porciento": "0 a 100%"}
ORIGENES = ("manual", "masivo", "encuesta")


class Rechazo(ValueError):
    pass


def normalizar(escala, valor):
    """El valor de una escala, llevado a 0–100."""
    if escala not in ESCALAS:
        raise Rechazo("escala desconocida: %s" % escala)
    lo, hi = ESCALAS[escala]
    v = float(valor)
    if v < lo or v > hi:
        raise Rechazo("el valor %s está fuera de la escala (%s a %s)" % (valor, lo, hi))
    if escala == "porciento":
        return round(v, 2)
    return round((v - lo) * 100.0 / (hi - lo), 2)


def _num(x):
    if x is None or x == "":
        return None
    if isinstance(x, str):
        x = x.strip().replace("%", "").replace(",", ".")
        if not x:
            return None
    return float(x)


def _fila(con, pv, cliente, codigo):
    r = con.execute("SELECT * FROM feedback WHERE preventa=? AND cliente=? AND codigo=?", (pv, cliente, codigo)).fetchone()
    return dict(r) if r else None


_VISIBLES = ("bultos", "pct", "puntaje", "escala", "valor", "comentario", "origen", "borrado")


def guardar(con, pv, items, usuario, origen, encuesta_id=None, ventas=None):
    """Guarda un lote de feedback. `items` = [{cliente, codigo, bultos?, pct?, escala?, valor?, comentario?, borrar?}].

    Devuelve {"guardados": n, "rechazados": [{cliente, codigo, motivo}]}. Lo que no cumple la regla
    no se guarda y se dice por qué; lo demás del lote se guarda igual."""
    if origen not in ORIGENES:
        raise Rechazo("origen desconocido")
    ventas = ventas if ventas is not None else preventa.ventas(pv)
    ahora = config.ahora_texto()
    guardados, rechazados = 0, []
    for it in items or ():
        if not isinstance(it, dict):
            rechazados.append({"cliente": None, "codigo": None, "motivo": "renglón con formato inválido"})
            continue
        cliente, codigo = str(it.get("cliente") or ""), str(it.get("codigo") or "").strip()
        try:
            c = ventas.get(cliente)
            if c is None:
                raise Rechazo("a ese cliente no se le vendió nada en esta preventa")
            comprado = c["productos"].get(codigo)
            if not comprado:
                raise Rechazo("al cliente no se le vendió este producto")
            antes = _fila(con, pv, cliente, codigo)
            if it.get("borrar"):
                if antes and not antes["borrado"]:
                    con.execute("UPDATE feedback SET borrado=1, usuario=?, actualizado=? WHERE preventa=? AND cliente=? AND codigo=?",
                                (usuario, ahora, pv, cliente, codigo))
                    _historial(con, pv, cliente, codigo, antes, dict(antes, borrado=1), origen, usuario, ahora)
                    guardados += 1
                continue
            nuevo = dict(antes) if antes and not antes["borrado"] else {}
            bultos, pct = _num(it.get("bultos")), _num(it.get("pct"))
            if bultos is not None and bultos < 0 or pct is not None and pct < 0:
                raise Rechazo("no puede ser negativo")
            if bultos is not None and bultos > comprado * 1.5 + 1:
                raise Rechazo("vendió más de lo que le vendimos (%g b de %g b)" % (bultos, comprado))
            if pct is not None and pct > 150:
                raise Rechazo("el % no puede pasar de 150")
            if bultos is not None:
                nuevo["bultos"], nuevo["pct"] = round(bultos, 3), round(bultos * 100.0 / comprado, 2)
            elif pct is not None:
                nuevo["pct"], nuevo["bultos"] = round(pct, 2), round(comprado * pct / 100.0, 3)
            escala, valor = it.get("escala"), _num(it.get("valor"))
            if escala and valor is not None:
                nuevo["puntaje"] = normalizar(escala, valor)
                nuevo["escala"], nuevo["valor"] = escala, valor
                if escala == "porciento" and bultos is None and pct is None:
                    # «¿qué porcentaje vendiste?»: es el sell-out mismo
                    nuevo["pct"], nuevo["bultos"] = round(valor, 2), round(comprado * valor / 100.0, 3)
            elif "puntaje" in it and it.get("puntaje") not in (None, ""):
                p = _num(it.get("puntaje"))
                if p < 0 or p > 100:
                    raise Rechazo("el puntaje va de 0 a 100")
                nuevo["puntaje"], nuevo["escala"], nuevo["valor"] = round(p, 2), None, None
            if "comentario" in it:
                nuevo["comentario"] = (str(it.get("comentario") or "").strip()[:500]) or None
            if all(nuevo.get(k) is None for k in ("bultos", "pct", "puntaje", "comentario")):
                raise Rechazo("no trae ningún dato")
            fila = {"preventa": pv, "cliente": cliente, "cliente_nombre": c["nombre"], "codigo": codigo,
                    "comprado": comprado, "bultos": nuevo.get("bultos"), "pct": nuevo.get("pct"),
                    "puntaje": nuevo.get("puntaje"), "escala": nuevo.get("escala"), "valor": nuevo.get("valor"),
                    "comentario": nuevo.get("comentario"), "origen": origen, "encuesta_id": encuesta_id,
                    "usuario": usuario, "actualizado": ahora, "borrado": 0}
            if antes and all(antes.get(k) == fila.get(k) for k in _VISIBLES):
                continue                    # no cambió nada: ni se escribe ni se anota
            con.execute("""INSERT OR REPLACE INTO feedback (%s) VALUES (%s)"""
                        % (", ".join(fila), ", ".join("?" * len(fila))), list(fila.values()))
            _historial(con, pv, cliente, codigo, antes, fila, origen, usuario, ahora)
            guardados += 1
        except (Rechazo, ValueError, TypeError) as e:
            rechazados.append({"cliente": cliente, "codigo": codigo, "motivo": str(e)})
    con.commit()
    return {"guardados": guardados, "rechazados": rechazados}


def _historial(con, pv, cliente, codigo, antes, despues, origen, usuario, cuando):
    corto = lambda d: json.dumps({k: d.get(k) for k in _VISIBLES}, ensure_ascii=False) if d else None  # noqa: E731
    con.execute("""INSERT INTO feedback_historial (preventa, cliente, codigo, antes, despues, origen, usuario, cuando)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (pv, cliente, codigo, corto(antes), corto(despues), origen, usuario, cuando))


def historial(con, pv, cliente=None, codigo=None, tope=200):
    sql, args = "SELECT * FROM feedback_historial WHERE preventa=?", [pv]
    if cliente:
        sql, args = sql + " AND cliente=?", args + [cliente]
    if codigo:
        sql, args = sql + " AND codigo=?", args + [codigo]
    filas = []
    for r in con.execute(sql + " ORDER BY id DESC LIMIT ?", args + [tope]):
        d = dict(r)
        d["antes"] = json.loads(d["antes"]) if d["antes"] else None
        d["despues"] = json.loads(d["despues"]) if d["despues"] else None
        filas.append(d)
    return filas


def vivos(con, pv):
    """{(cliente, codigo): fila} del feedback no borrado de una preventa."""
    return {(r["cliente"], r["codigo"]): dict(r)
            for r in con.execute("SELECT * FROM feedback WHERE preventa=? AND borrado=0", (pv,))}


def senal(pct, cobertura):
    if pct is None:
        return None
    color = "verde" if pct >= config.VERDE else "amarillo" if pct >= config.AMARILLO else "rojo"
    return {"color": color, "debil": cobertura is not None and cobertura < 0.3}


def planilla(con, pv):
    """Lo que ve Santi: una fila por producto de la Preventa con las columnas de Posventa, y la
    matriz producto × cliente. Las cuentas:

    VENDIDO A CLIENTES = Σ lo que les vendimos (todos los clientes).
    SELL-OUT          = Σ bultos que declararon vender los clientes RELEVADOS.
    % SELL-OUT        = SELL-OUT / lo que les vendimos a ESOS clientes. No se inventa nada para los
                        que no respondieron: por eso va al lado la cobertura.
    RELEVADO          = clientes con dato / clientes que lo compraron, y en bultos (cobertura).
    PUNTAJE           = promedio 0–100 ponderado por lo que se le vendió a cada uno."""
    prods = preventa.productos(pv)
    vts = preventa.ventas(pv)
    fb = vivos(con, pv)
    por_codigo = {}
    for ck, c in vts.items():
        for cod, b in c["productos"].items():
            x = por_codigo.setdefault(cod, {"clientes": 0, "vendido": 0.0, "rel": 0, "rel_b": 0.0, "so": 0.0,
                                            "p_sum": 0.0, "p_w": 0.0, "coment": 0})
            x["clientes"] += 1
            x["vendido"] += b
            f = fb.get((ck, cod))
            if f:
                if f["bultos"] is not None:
                    x["rel"] += 1
                    x["rel_b"] += b
                    x["so"] += f["bultos"]
                if f["puntaje"] is not None:
                    x["p_sum"] += f["puntaje"] * b
                    x["p_w"] += b
                if f["comentario"]:
                    x["coment"] += 1
    filas, tot = [], {"vendido": 0.0, "rel_b": 0.0, "so": 0.0, "con_dato": 0}
    cab = preventa.cabecera(pv) or {}
    for p in prods:
        x = por_codigo.get(p["codigo"]) or {}
        vendido = x.get("vendido") or 0.0
        pct = (x["so"] * 100.0 / x["rel_b"]) if x.get("rel_b") else None
        cob = (x["rel_b"] / vendido) if vendido else None
        fila = dict(p)
        fila["fotos"] = preventa.fotos_url(pv, (p.get("fotos") or [])[:1], cab.get("fotos_ver"))
        fila.update({"clientes": x.get("clientes", 0), "vendido_cli": round(vendido, 3),
                     "relevados": x.get("rel", 0), "relevado_b": round(x.get("rel_b", 0.0), 3),
                     "sellout": round(x["so"], 3) if x.get("rel") else None,
                     "pct_sellout": round(pct, 1) if pct is not None else None,
                     "cobertura": round(cob, 3) if cob is not None else None,
                     "puntaje": round(x["p_sum"] / x["p_w"], 1) if x.get("p_w") else None,
                     "comentarios": x.get("coment", 0), "senal": senal(pct, cob)})
        filas.append(fila)
        tot["vendido"] += vendido
        if x.get("rel"):
            tot["rel_b"] += x["rel_b"]
            tot["so"] += x["so"]
            tot["con_dato"] += 1
    clientes = []
    con_fb = {ck for (ck, _c) in fb}
    for ck, c in sorted(vts.items(), key=lambda kv: (-kv[1]["bultos"], kv[1]["nombre"])):
        n = sum(1 for cod in c["productos"] if (ck, cod) in fb)
        clientes.append({"clave": ck, "nombre": c["nombre"], "vendedor": c["vendedor"], "bultos": round(c["bultos"], 2),
                         "productos": len(c["productos"]), "con_feedback": n, "relevado": ck in con_fb})
    celdas = {}
    for (ck, cod), f in fb.items():
        celdas.setdefault(ck, {})[cod] = {"b": f["bultos"], "pct": f["pct"], "p": f["puntaje"], "c": f["comentario"],
                                          "o": f["origen"]}
    vendidos = {ck: c["productos"] for ck, c in vts.items()}
    resumen = {"vendido": round(tot["vendido"], 2), "relevado_b": round(tot["rel_b"], 2), "sellout": round(tot["so"], 2),
               "pct_sellout": round(tot["so"] * 100.0 / tot["rel_b"], 1) if tot["rel_b"] else None,
               "cobertura": round(tot["rel_b"] / tot["vendido"], 3) if tot["vendido"] else None,
               "productos": len(filas), "productos_con_dato": tot["con_dato"],
               "clientes": len(vts), "clientes_relevados": len(con_fb),
               "verde": config.VERDE, "amarillo": config.AMARILLO}
    return {"preventa": pv, "titulo": cab.get("titulo"), "temporada": cab.get("temporada"), "resumen": resumen,
            "filas": filas, "clientes": clientes, "celdas": celdas, "vendidos": vendidos}


def de_cliente(con, pv, cliente):
    """La hoja de carga de un cliente: SÓLO los productos que se le vendieron, con lo cargado."""
    vts = preventa.ventas(pv)
    c = vts.get(cliente)
    if c is None:
        raise Rechazo("a ese cliente no se le vendió nada en esta preventa")
    cab = preventa.cabecera(pv) or {}
    prods = {p["codigo"]: p for p in preventa.productos(pv)}
    fb = {r["codigo"]: dict(r) for r in con.execute(
        "SELECT * FROM feedback WHERE preventa=? AND cliente=? AND borrado=0", (pv, cliente))}
    filas = []
    orden = {cod: i for i, cod in enumerate(prods)}
    for cod in sorted(c["productos"], key=lambda k: (orden.get(k, 10 ** 9), k)):
        p = prods.get(cod) or {"codigo": cod}
        f = fb.get(cod) or {}
        filas.append({"codigo": cod, "descripcion": p.get("descripcion") or p.get("nombre"), "marca": p.get("marca"),
                      "seccion": p.get("seccion"), "uxb": p.get("uxb"),
                      "fotos": preventa.fotos_url(pv, (p.get("fotos") or [])[:1], cab.get("fotos_ver")),
                      "comprado": c["productos"][cod], "bultos": f.get("bultos"), "pct": f.get("pct"),
                      "puntaje": f.get("puntaje"), "escala": f.get("escala"), "valor": f.get("valor"),
                      "comentario": f.get("comentario"), "origen": f.get("origen"), "usuario": f.get("usuario"),
                      "actualizado": f.get("actualizado")})
    return {"cliente": cliente, "nombre": c["nombre"], "vendedor": c["vendedor"], "filas": filas}
