# -*- coding: utf-8 -*-
"""Para probar en la notebook: carga `.env.local` y arranca en localhost."""
import os
import runpy
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
local = RAIZ / ".env.local"
if local.exists():
    for linea in local.read_text(encoding="utf8").splitlines():
        if linea.strip() and not linea.startswith("#") and "=" in linea:
            k, v = linea.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
os.chdir(RAIZ)
runpy.run_path(str(RAIZ / "servir.py"), run_name="__main__")
