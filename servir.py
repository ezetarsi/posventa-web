# -*- coding: utf-8 -*-
"""Arranca el servidor.

Se arranca por acá y no con `uvicorn posventa.main:app` por la misma razón que la Preventa y
Compras: en el server de testing el catálogo se reinicia con `pkill -f 'uvicorn app.main'`, y un
proceso que se llame distinto no lo alcanza. `--posventa-web` es la marca de este proceso.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(
        "posventa.main:app",
        host=os.environ.get("POSVENTA_HOST", "127.0.0.1"),
        port=int(os.environ.get("POSVENTA_PUERTO", "8102")),
        workers=1,                      # el caché de la Preventa vive en memoria
        log_level=os.environ.get("POSVENTA_LOG", "warning"),
        proxy_headers=True,
        forwarded_allow_ips="127.0.0.1",
    )
