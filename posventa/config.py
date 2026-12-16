# -*- coding: utf-8 -*-
"""Configuración por variables de entorno. Nada de secretos en el repo.

Posventa mide el SELL-OUT: cuánto vendieron nuestros clientes de lo que les vendimos. Todo el dato
de partida (productos, fotos, clientes y qué se le vendió a cada uno) sale de la Preventa, en sólo
lectura y con sus propias cuentas, como hace Compras. Acá se guarda sólo lo que se releva encima:
el feedback de cada cliente, las encuestas y los usuarios.
"""
import datetime
import os
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
except Exception:                                   # pragma: no cover
    ZONA = datetime.timezone(datetime.timedelta(hours=-3))


def ahora():
    return datetime.datetime.now(ZONA).replace(tzinfo=None)


def ahora_texto():
    return ahora().strftime("%Y-%m-%d %H:%M:%S")


RAIZ = Path(__file__).resolve().parent.parent
DATOS = Path(os.environ.get("POSVENTA_DATOS", RAIZ / "data"))
BASE = Path(os.environ.get("POSVENTA_BASE", DATOS / "posventa.db"))

# LA PREVENTA, que es de otra app: su base se abre SIEMPRE en `mode=ro` y su código se carga
# con otro nombre de paquete para hacer las MISMAS cuentas que ve Santi.
PREVENTA_APP = Path(os.environ.get("POSVENTA_PREVENTA_APP", "/opt/preventa/app"))
PREVENTA_DB = Path(os.environ.get("POSVENTA_PREVENTA_DB", "/mnt/datos/preventa/preventa.db"))
PREVENTA_FOTOS = Path(os.environ.get("POSVENTA_PREVENTA_FOTOS", "/mnt/datos/preventa/fotos"))

# LAS FOTOS POR URL: si está, las fotos no se sirven del disco sino desde la Preventa que ya las publica
# (en testing, mientras se lee la de prod: https://preventa.sebigus.com.ar/fotos; Ezequiel 16/12/2026: «Las
# fotos no le hagas copia [...] usá las que ya existen»). Vacía: /fotos-pv desde POSVENTA_PREVENTA_FOTOS.
FOTOS_URL = os.environ.get("POSVENTA_FOTOS_URL", "").strip().rstrip("/")

# Con qué se firman las cookies de sesión. Si cambia, se cierran todas las sesiones.
SECRETO_SESION = os.environ.get("POSVENTA_SECRETO_SESION", "")

# Producción se declara, no se hereda: sin la variable se ve la franja de PRUEBAS.
AMBIENTE = os.environ.get("POSVENTA_AMBIENTE", "testing")
TITULO = os.environ.get("POSVENTA_TITULO", "Posventa Sebigus")

# El primer administrador, el que se crea solo si la base no tiene usuarios. Su clave, si no
# viene en POSVENTA_CLAVE_ADMIN, se sortea y se escribe UNA vez en posventa.log.
ADMIN_EMAIL = os.environ.get("POSVENTA_ADMIN_EMAIL", "ezequiel.tarsitano@sebigus.com.ar").strip().lower()
CLAVE_ADMIN = os.environ.get("POSVENTA_CLAVE_ADMIN", "")

# La URL pública con la que se arman los links de las encuestas (lo que ve el cliente). Vacía:
# la del pedido que arma la encuesta (sirve en testing, detrás del túnel o en la LAN).
URL_PUBLICA = os.environ.get("POSVENTA_URL_PUBLICA", "").rstrip("/")

# Cuántos días vive un link de encuesta si no se dice otra cosa.
DIAS_ENCUESTA = int(os.environ.get("POSVENTA_DIAS_ENCUESTA", "15") or 15)

# Los cortes del semáforo de la columna SEÑAL (% de sell-out sobre lo vendido a los relevados).
VERDE = float(os.environ.get("POSVENTA_VERDE", "70") or 70)
AMARILLO = float(os.environ.get("POSVENTA_AMARILLO", "40") or 40)
