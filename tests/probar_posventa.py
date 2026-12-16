# -*- coding: utf-8 -*-
"""Prueba de punta a punta contra una Preventa de prueba (tools/preventa_prueba.py).

    python tests/probar_posventa.py <carpeta del app/ de la Preventa>

Arma la Preventa de prueba en una carpeta temporal, levanta la app con TestClient y prueba:
login, planilla, la regla de «sólo lo que se le vendió», carga individual y masiva, las cuentas
de sell-out, el historial, las tres escalas de encuesta y el link público.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
app_pv = Path(sys.argv[1]).resolve()
tmp = Path(tempfile.mkdtemp(prefix="posventa-"))
subprocess.run([sys.executable, str(RAIZ / "tools" / "preventa_prueba.py"), str(app_pv), str(tmp / "pv")], check=True)

os.environ.update({
    "POSVENTA_PREVENTA_APP": str(app_pv), "POSVENTA_PREVENTA_DB": str(tmp / "pv" / "preventa.db"),
    "POSVENTA_PREVENTA_FOTOS": str(tmp / "pv" / "fotos"), "POSVENTA_DATOS": str(tmp / "datos"),
    "POSVENTA_SECRETO_SESION": "x" * 40, "POSVENTA_CLAVE_ADMIN": "clave-de-prueba", "POSVENTA_ADMIN_EMAIL": "admin@prueba.com",
})
sys.path.insert(0, str(RAIZ))
from fastapi.testclient import TestClient  # noqa: E402

from posventa.main import app  # noqa: E402

c = TestClient(app)
JUG = "juguetes-diciembre26"
fallas = []


def ok(cond, que):
    print(("  ok  " if cond else "  MAL ") + que)
    if not cond:
        fallas.append(que)


def post(ruta, cuerpo, cli=None):
    return (cli or c).post(ruta, json=cuerpo)


print("· sesión")
ok(c.get("/api/planilla/" + JUG).status_code == 401, "sin sesión la planilla da 401")
ok(post("/api/sesion", {"email": "admin@prueba.com", "clave": "mal"}).status_code == 401, "clave mal: 401")
ok(post("/api/sesion", {"email": "admin@prueba.com", "clave": "clave-de-prueba"}).status_code == 200, "entra el admin")
ok(c.post("/api/feedback", content="{}", headers={"Content-Type": "text/plain"}).status_code == 403, "escritura que no es JSON: 403")
s = c.get("/salud").json()
ok(s["ok"] and s["preventa"]["ok"], "salud ok y lee la preventa")

print("· temporadas y planilla vacía")
t = c.get("/api/temporadas").json()
ok(t[0]["temporada"] == "DICIEMBRE 26" and len(t[0]["rubros"]) == 2, "DICIEMBRE 26 con dos rubros")
p = c.get("/api/planilla/" + JUG).json()
ok(len(p["filas"]) == 6, "6 productos de juguetes")
ok(p["resumen"]["clientes"] == 3, "3 clientes (el del pedido anulado no cuenta)")
f57 = next(f for f in p["filas"] if f["codigo"] == "57529")
ok(f57["vendido_cli"] == 42 and f57["clientes"] == 2, "57529: 42 b a 2 clientes (dos pedidos del mismo cliente se suman)")
ok(f57["fotos"] and f57["fotos"][0]["mini"].startswith("/fotos-pv/"), "la foto sale de la preventa")
ok(c.get(f57["fotos"][0]["mini"]).status_code == 200, "la foto se sirve")

print("· la regla dura")
r = post("/api/feedback", {"preventa": JUG, "items": [
    {"cliente": "101", "codigo": "58145", "bultos": 3},      # a 101 no se le vendió 58145
    {"cliente": "104", "codigo": "56569", "bultos": 3},      # el pedido de 104 está anulado
    {"cliente": "999", "codigo": "57529", "bultos": 3},      # no existe
]}).json()
ok(r["guardados"] == 0 and len(r["rechazados"]) == 3, "rechaza producto no vendido, pedido anulado y cliente inexistente")
r = post("/api/feedback", {"preventa": JUG, "items": [{"cliente": "101", "codigo": "57529", "bultos": 50}]}).json()
ok(r["guardados"] == 0, "rechaza vender mucho más de lo que se le vendió")

print("· carga individual y masiva")
r = post("/api/feedback", {"preventa": JUG, "origen": "manual", "items": [
    {"cliente": "101", "codigo": "57529", "bultos": 6, "comentario": "se vendió bien"}]}).json()
ok(r["guardados"] == 1, "carga individual en bultos")
r = post("/api/feedback", {"preventa": JUG, "origen": "masivo", "items": [
    {"cliente": "102", "codigo": "57529", "pct": 10, "escala": "estrellas", "valor": 2},
    {"cliente": "102", "codigo": "58145", "pct": 100, "escala": "estrellas", "valor": 5},
    {"cliente": "102", "codigo": "50532", "escala": "diez", "valor": 7}]}).json()
ok(r["guardados"] == 3 and not r["rechazados"], "carga masiva con % y escalas")
r = post("/api/feedback", {"preventa": JUG, "items": [{"cliente": "101", "codigo": "57529", "bultos": 6, "comentario": "se vendió bien"}]}).json()
ok(r["guardados"] == 0, "repetir lo mismo no escribe nada")
p = c.get("/api/planilla/" + JUG).json()
f57 = next(f for f in p["filas"] if f["codigo"] == "57529")
# 101: le vendimos 12, vendió 6; 102: le vendimos 30, vendió 10% = 3 → 9 de 42 = 21,4%
ok(f57["sellout"] == 9 and f57["relevados"] == 2 and abs(f57["pct_sellout"] - 21.4) < 0.05, "57529: sell-out 9 b de 42 = 21,4%")
ok(f57["senal"]["color"] == "rojo", "57529 en rojo")
ok(abs(f57["puntaje"] - 25.0) < 0.01, "57529: puntaje 2★ = 25")
f50 = next(f for f in p["filas"] if f["codigo"] == "50532")
ok(f50["sellout"] is None and abs(f50["puntaje"] - 66.7) < 0.05, "50532: sin sell-out, puntaje 7/10 = 66,7")
ok(p["resumen"]["clientes_relevados"] == 2, "2 clientes relevados")
ok(p["celdas"]["101"]["57529"]["b"] == 6, "la celda cliente × producto trae el dato")

print("· hoja de un cliente e historial")
h = c.get("/api/cliente", params={"pv": JUG, "cliente": "101"}).json()
ok([f["codigo"] for f in h["filas"]] == ["57529", "58241", "56569"], "101 ve sólo lo que se le vendió, en el orden de la preventa")
ok(c.get("/api/cliente", params={"pv": JUG, "cliente": "104"}).status_code == 400, "104 (sólo pedido anulado) no tiene hoja")
r = post("/api/feedback", {"preventa": JUG, "items": [{"cliente": "101", "codigo": "57529", "borrar": True}]}).json()
ok(r["guardados"] == 1, "borrar un dato")
hist = c.get("/api/historial", params={"pv": JUG, "cliente": "101", "codigo": "57529"}).json()
ok(len(hist) == 2 and hist[0]["despues"]["borrado"] == 1, "el historial guarda la carga y el borrado")
post("/api/feedback", {"preventa": JUG, "items": [{"cliente": "101", "codigo": "57529", "bultos": 6}]})

print("· usuarios y permisos")
r = post("/api/usuarios", {"email": "santi@prueba.com", "nombre": "Santi", "rol": "direccion", "clave": "santi-1234"})
ok(r.status_code == 200, "el admin crea a Santi (dirección)")
c2 = TestClient(app)
ok(post("/api/sesion", {"email": "santi@prueba.com", "clave": "santi-1234"}, c2).status_code == 200, "entra Santi")
ok(c2.get("/api/planilla/" + JUG).status_code == 200, "Santi ve la planilla")
ok(post("/api/feedback", {"preventa": JUG, "items": []}, c2).status_code == 403, "Santi no carga")
ok(c2.get("/api/usuarios").status_code == 403, "Santi no ve usuarios")

print("· encuestas")
r = post("/api/encuestas", {"preventa": JUG, "titulo": "Muñecas", "escala": "estrellas", "clientes": ["101", "102", "103"],
                            "alcance": {"secciones": ["MUÑECAS"]}})
ok(r.status_code == 200, "crea una encuesta de estrellas")
e = r.json()
nombres = sorted(l["nombre"] for l in e["links"])
ok(nombres == ["JUGUETERIA EL TREBOL", "KIDS WORLD SRL", "MILLAN SA"], "los tres compraron muñecas: tres links")
tok101 = next(l["token"] for l in e["links"] if l["cliente"] == "101")
anon = TestClient(app)
pub = anon.get("/api/publica/" + tok101)
ok(pub.status_code == 200 and [i["codigo"] for i in pub.json()["items"]] == ["57529", "58241"], "el link de 101 muestra sólo sus muñecas")
ok(anon.get("/e/%s/foto/57529" % tok101).status_code == 200, "la foto del link se ve sin sesión")
ok(anon.get("/e/%s/foto/58145" % tok101).status_code == 404, "una foto fuera del link no")
ok(anon.get("/api/planilla/" + JUG).status_code == 401, "el link no abre la planilla")
r = anon.post("/api/publica/" + tok101, json={"respuestas": {"57529": 4, "58241": 5, "58145": 5}, "comentario": "todo bien"})
ok(r.status_code == 200 and r.json()["guardados"] == 2, "responde 2 (el 58145 coló y se ignora)")
r = anon.post("/api/publica/" + tok101, json={"respuestas": {"57529": 9}})
ok(r.status_code == 200 and r.json()["rechazados"] == 1, "valor fuera de escala: rechazado")
d = c.get("/api/encuestas/%d" % e["id"]).json()
l101 = next(l for l in d["links"] if l["cliente"] == "101")
ok(l101["respondido"] and l101["comentario"] == "todo bien", "el link queda respondido con su comentario")
p = c.get("/api/planilla/" + JUG).json()
f57 = next(f for f in p["filas"] if f["codigo"] == "57529")
ok(p["celdas"]["101"]["57529"]["b"] == 6 and p["celdas"]["101"]["57529"]["p"] == 75.0, "la encuesta suma el puntaje sin pisar el sell-out")
r = post("/api/encuestas", {"preventa": JUG, "titulo": "Cuánto vendiste", "escala": "porciento", "clientes": ["103"],
                            "alcance": {"codigos": ["53469"]}}).json()
tok = r["links"][0]["token"]
anon.post("/api/publica/" + tok, json={"respuestas": {"53469": 50}})
p = c.get("/api/planilla/" + JUG).json()
ok(p["celdas"]["103"]["53469"]["b"] == 3.0, "la de % carga el sell-out: 50% de 6 b = 3 b")
r = post("/api/encuestas", {"preventa": JUG, "titulo": "Pelotas", "escala": "diez", "clientes": ["103"],
                            "alcance": {"codigos": ["50532"]}})
ok(r.status_code == 400, "si nadie compró lo que pregunta, no se crea")
post("/api/encuestas/%d/estado" % e["id"], {"cerrada": True})
ok(anon.get("/api/publica/" + tok101).status_code == 400, "una encuesta cerrada no se abre")
ok(anon.get("/e/" + tok101).status_code == 200, "la página de la encuesta se sirve sin sesión")
ok(anon.post("/api/publica/" + tok101, content="no es json", headers={"Content-Type": "application/json"}).status_code == 400, "un cuerpo que no es JSON: 400")
ok(anon.post("/api/publica/" + tok101, json=[]).status_code == 400, "un cuerpo que no es objeto: 400")
ok(anon.post("/api/sesion", json=[]).status_code == 400, "login con un cuerpo que no es objeto: 400")

print()
if fallas:
    print("FALLARON %d:" % len(fallas))
    for f in fallas:
        print("  -", f)
    sys.exit(1)
print("todo ok")
