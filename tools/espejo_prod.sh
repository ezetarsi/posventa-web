#!/bin/bash
# TESTING: trae la Preventa de PRODUCCIÓN (base + código) para que Posventa la lea «en línea» hasta que
# Posventa esté en prod (Ezequiel, 16/12/2026). Corre por crontab cada 15 minutos.
#
# Usa una llave PROPIA (~/.ssh/id_ed25519_posventa) que en prod sólo puede correr
# deploy/espejo_servidor.py: no da shell ni puede escribir nada allá.
#
# El reemplazo es atómico (mv de carpeta): Posventa nunca ve una base a medio copiar. Si el código de
# la Preventa cambió, se reinicia Posventa para que lo cargue.
set -euo pipefail
cd "$(dirname "$0")/.."
D=$PWD/data/espejo
NUEVO=$PWD/data/espejo.nuevo
LLAVE=${POSVENTA_ESPEJO_LLAVE:-$HOME/.ssh/id_ed25519_posventa}
exec 9> data/espejo.lock
flock -n 9 || exit 0                      # ya hay uno corriendo
rm -rf "$NUEVO"; mkdir -p "$NUEVO"
ssh -i "$LLAVE" -o BatchMode=yes -o ConnectTimeout=20 -o IdentitiesOnly=yes admin@191.239.245.105 \
  | tar xz -C "$NUEVO"
python3 - "$NUEVO/preventa.db" <<'PY'
import sqlite3, sys
c = sqlite3.connect("file:%s?mode=ro" % sys.argv[1], uri=True)
assert c.execute("PRAGMA quick_check").fetchone()[0] == "ok", "la copia no pasó quick_check"
n = c.execute("SELECT COUNT(*) FROM pedido").fetchone()[0]
assert n > 0, "la copia no tiene pedidos"
PY
date '+%F %T' > "$NUEVO/traido.txt"
CAMBIO_APP=1
if [ -d "$D/app" ] && diff -rq -x __pycache__ "$D/app" "$NUEVO/app" >/dev/null 2>&1; then CAMBIO_APP=0; fi
rm -rf "$D.viejo"
[ -d "$D" ] && mv "$D" "$D.viejo"
mv "$NUEVO" "$D"
rm -rf "$D.viejo"
echo "$(date '+%F %T') espejo de prod al día ($(du -h "$D/preventa.db" | cut -f1))" >> posventa.log
if [ "$CAMBIO_APP" = 1 ]; then
  echo "$(date '+%F %T') cambió el código de la Preventa de prod: se reinicia Posventa" >> posventa.log
  pkill -u "$(id -un)" -f '[s]ervir.py --posventa-web' || true
  sleep 2
  # 9>&-: si Posventa hereda el candado, ninguna copia posterior vuelve a correr
  setsid nohup ./tools/arrancar.sh >/dev/null 2>&1 < /dev/null 9>&- &
fi
