# -*- coding: utf-8 -*-
"""Arma una base de PREVENTA DE PRUEBA para probar Posventa sin la de producción.

    python tools/preventa_prueba.py <carpeta del app/ de la Preventa> <carpeta destino>

Usa el esquema de la propia Preventa (su `db.inicializar`), así que la base tiene exactamente las
columnas que espera su `servicio.py`. Datos inventados: DICIEMBRE 26 con JUGUETES y PELOTAS, unos
clientes y sus pedidos (uno anulado, para probar que no cuenta), y fotos de mentira.
"""
import importlib.util
import os
import sys
from pathlib import Path

app_dir, destino = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
destino.mkdir(parents=True, exist_ok=True)
base = destino / "preventa.db"
if base.exists():
    base.unlink()
os.environ["PREVENTA_BASE"] = str(base)
os.environ["PREVENTA_DATOS"] = str(destino)
os.environ["PREVENTA_FOTOS"] = str(destino / "fotos")

spec = importlib.util.spec_from_file_location("pv_app", str(app_dir / "__init__.py"), submodule_search_locations=[str(app_dir)])
paq = importlib.util.module_from_spec(spec)
sys.modules["pv_app"] = paq
spec.loader.exec_module(paq)
from pv_app import db  # noqa: E402

con = db.inicializar()
con.execute("INSERT INTO temporada (nombre, desde, hasta) VALUES ('DICIEMBRE 26', '2026-06-01', '2026-12-31')")
for clave, titulo, rubro in (("juguetes-diciembre26", "JUGUETES", "JUGUETES"), ("pelotas-diciembre26", "PELOTAS", "PELOTAS")):
    con.execute("INSERT INTO preventa (clave, titulo, rubro, temporada, sincronizado, fotos_ver) VALUES (?, ?, ?, 'DICIEMBRE 26', '2026-12-16 10:00:00', '1')",
                (clave, titulo, rubro))

PRODUCTOS = {
    "juguetes-diciembre26": [
        ("57529", "MUÑECA TINY RAINBOW", "MUÑECAS", "TINY", 6, 80),
        ("58241", "BEBOTE TINY RECIEN NACIDO", "MUÑECAS", "TINY", 6, 120),
        ("56569", "SET DE ARTE 120 PIEZAS", "ARTE", "ARTEKIDS", 12, 60),
        ("58145", "JUEGO DESAFIO MAGNETICO", "JUEGOS DE MESA", "DESAFIO", 12, 40),
        ("50532", "AUTO A FRICCION X4", "VEHICULOS", "SPEED", 24, 30),
        ("53469", "PISTA DE AUTOS LOOP", "VEHICULOS", "SPEED", 4, 25),
    ],
    "pelotas-diciembre26": [
        ("70001", "PELOTA FUTBOL N5", "FUTBOL", "AFA", 10, 200),
        ("70002", "PELOTA PLAYERA", "PLAYA", "SUMMER", 20, 100),
    ],
}
for pv, prods in PRODUCTOS.items():
    for i, (cod, desc, sec, marca, uxb, compra) in enumerate(prods):
        con.execute("""INSERT INTO producto (preventa, codigo, orden, nombre, descripcion, marca, categoria, uxb, precio,
                                             compra, stock_inicial, en_odoo, en_excel, en_lista, seccion)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1000, ?, 0, 1, 1, 1, ?)""",
                    (pv, cod, i, desc, desc, marca, sec, uxb, compra, sec))
        carpeta = destino / "fotos" / pv
        carpeta.mkdir(parents=True, exist_ok=True)
        for nombre in ("%s-1.webp" % cod, "%s-1_m.webp" % cod):
            (carpeta / nombre).write_bytes(b"RIFF\x1a\x00\x00\x00WEBPVP8 ")
        con.execute("INSERT INTO foto (preventa, codigo, archivo, orden) VALUES (?, ?, ?, 0)", (pv, cod, "%s-1.webp" % cod))

CLIENTES = [(101, "JUGUETERIA EL TREBOL", "MARTIN"), (102, "MILLAN SA", "LAURA"), (103, "KIDS WORLD SRL", "MARTIN"),
            (104, "BAZAR LA ESQUINA", "LAURA")]
for cid, nombre, vend in CLIENTES:
    con.execute("INSERT INTO cliente (id, nombre, vendedor) VALUES (?, ?, ?)", (cid, nombre, vend))

PEDIDOS = [
    # id, preventa, cliente, estado, [(codigo, bultos)]
    (9001, "juguetes-diciembre26", 101, "sale", [("57529", 10), ("58241", 5), ("56569", 4)]),
    (9002, "juguetes-diciembre26", 102, "sale", [("57529", 30), ("58145", 12), ("50532", 8)]),
    (9003, "juguetes-diciembre26", 103, "sale", [("58241", 20), ("53469", 6)]),
    (9004, "juguetes-diciembre26", 104, "cancel", [("56569", 9)]),          # anulado: no cuenta
    (9005, "juguetes-diciembre26", 101, "sale", [("57529", 2)]),            # segundo pedido del mismo cliente
    (9101, "pelotas-diciembre26", 101, "sale", [("70001", 15)]),
    (9102, "pelotas-diciembre26", 104, "sale", [("70001", 5), ("70002", 10)]),
]
nombres = {c[0]: c for c in CLIENTES}
for pid, pv, cid, estado, lineas in PEDIDOS:
    _, nombre, vend = nombres[cid]
    con.execute("""INSERT INTO pedido (id, preventa, nombre, fecha, creado, estado, cliente_id, cliente, vendedor, bultos)
                   VALUES (?, ?, ?, '2026-10-01', '2026-10-01 10:00:00', ?, ?, ?, ?, ?)""",
                (pid, pv, "S%05d" % pid, estado, cid, nombre, vend, sum(b for _, b in lineas)))
    for cod, b in lineas:
        uxb = next(p[4] for p in PRODUCTOS[pv] if p[0] == cod)
        con.execute("""INSERT INTO pedido_linea (pedido_id, preventa, codigo, bultos, unidades, precio, subtotal)
                       VALUES (?, ?, ?, ?, ?, 1000, ?)""", (pid, pv, cod, b, b * uxb, b * uxb * 1000))
con.commit()
con.close()
print("preventa de prueba en", base)
