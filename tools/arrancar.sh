#!/bin/bash
# Levanta Posventa en el server de TESTING (sin systemd: ahí no hay sudo sin clave, como la
# Preventa y Compras). La marca `--posventa-web` es lo que buscan vigilar.sh y el despliegue.
cd "$(dirname "$0")/.." || exit 1
set -a; [ -f .env ] && . ./.env; set +a
exec ./venv/bin/python servir.py --posventa-web >> posventa.log 2>&1
