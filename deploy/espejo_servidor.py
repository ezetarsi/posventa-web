#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LO ÚNICO que puede hacer la llave de Posventa en PRODUCCIÓN (comando forzado en authorized_keys).

Mientras Posventa no esté en producción, la de testing lee la Preventa de prod «en línea» (Ezequiel,
16/12/2026): cada 15 minutos baja una copia. Esto la arma y la manda por stdout como un .tar.gz con:

  preventa.db   copia consistente con la API de backup de SQLite, abriendo el original en mode=ro
                (resuelve el WAL; un cp del .db saldría viejo o roto)
  (sin claves: los hashes de `usuario` y la tabla `clave_guardada` van vacíos)
  app/          el código de la Preventa de prod (sin __pycache__): Posventa hace las MISMAS cuentas

No recibe argumentos (ignora SSH_ORIGINAL_COMMAND) y no escribe nada salvo su archivo temporal.

Se instala en prod como /usr/local/lib/posventa/espejo_servidor.py (root:root 755) y en
~admin/.ssh/authorized_keys:

  command="/usr/bin/python3 /usr/local/lib/posventa/espejo_servidor.py",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty,from="<ip de testing>" ssh-ed25519 AAAA... posventa-espejo
"""
import io
import os
import shutil
import sqlite3
import sys
import tarfile
import tempfile

BASE = os.environ.get("ESPEJO_BASE", "/mnt/datos/preventa/preventa.db")
APP = os.environ.get("ESPEJO_APP", "/opt/preventa/app")


def main():
    # Una carpeta (700) y no un archivo: si algo falla, también se van el -wal y el -shm de la copia
    carpeta = tempfile.mkdtemp(prefix="posventa-espejo-")
    tmp = os.path.join(carpeta, "preventa.db")
    try:
        origen = sqlite3.connect("file:%s?mode=ro" % BASE, uri=True, timeout=30)
        copia = sqlite3.connect(tmp)
        with copia:
            origen.backup(copia)
        # Las claves NO salen de prod (Ezequiel, 16/12/2026): ni los hashes de los usuarios ni las claves
        # guardadas cifradas. Posventa no las usa: tiene sus propios usuarios.
        tablas = {r[0] for r in copia.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        with copia:
            if "usuario" in tablas:
                cols = {r[1] for r in copia.execute("PRAGMA table_info(usuario)")}
                for col in ("clave_hash", "clave", "clave_marca"):
                    if col in cols:
                        copia.execute("UPDATE usuario SET %s = ''" % col)     # '' y no NULL: clave_hash es NOT NULL
            if "clave_guardada" in tablas:
                copia.execute("DELETE FROM clave_guardada")
        copia.execute("PRAGMA journal_mode = DELETE")
        copia.execute("VACUUM")             # que lo borrado no quede en páginas libres
        copia.close()
        origen.close()
        salida = sys.stdout.buffer
        with tarfile.open(fileobj=salida, mode="w|gz") as tar:
            tar.add(tmp, arcname="preventa.db")
            tar.add(APP, arcname="app", filter=lambda ti: None if "__pycache__" in ti.name or ti.name.endswith(".pyc") else ti)
        salida.flush()
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


if __name__ == "__main__":
    main()
