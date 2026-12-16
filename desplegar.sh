#!/bin/bash
# Despliega Posventa (el molde de Compras).
#
#   ./desplegar.sh testing     sin preguntar, cuantas veces haga falta
#   ./desplegar.sh prod        todavía no: falta el dominio posventa.sebigus.com.ar y preparar el server
#
# Viaja el COMMIT (git archive), no el árbol de trabajo: lo que no está commiteado no sale.
# La carpeta data/ (la base de Posventa) no viaja nunca: vive en el server.
set -euo pipefail
cd "$(dirname "$0")"
DESTINO=${1:-}
HASH=$(git rev-parse --short HEAD)
if [ -n "$(git status --porcelain -- posventa servir.py requirements.txt tools desplegar.sh)" ]; then
  echo "Hay cambios sin commitear en el código o en el despliegue: no viajan. Commitealos primero." >&2
  exit 1
fi
PAQ=$(mktemp -d)/posventa-$HASH.tgz
git archive --format=tar.gz -o "$PAQ" HEAD posventa servir.py requirements.txt tools README.md

case "$DESTINO" in
  testing)
    SRV=sebigus-sv@192.168.30.85
    scp -q "$PAQ" "$SRV:/tmp/posventa.tgz"
    ssh "$SRV" bash -s "$HASH" <<'REMOTO'
set -euo pipefail
HASH=$1
D=/home/sebigus-sv/posventa
mkdir -p "$D/data"
cd "$D"
tar xzf /tmp/posventa.tgz
rm -f /tmp/posventa.tgz
echo "$HASH" > version.txt
chmod +x tools/*.sh
# La primera vez: el .env (con un secreto generado ACÁ, en el server) y el vigilante del crontab
if [ ! -f .env ]; then
  umask 077
  cat > .env <<ENV
POSVENTA_PUERTO=8102
POSVENTA_HOST=0.0.0.0
POSVENTA_AMBIENTE=testing
POSVENTA_SECRETO_SESION=$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')
POSVENTA_PREVENTA_APP=/home/sebigus-sv/preventa/app
POSVENTA_PREVENTA_DB=/home/sebigus-sv/preventa/data/preventa.db
POSVENTA_PREVENTA_FOTOS=/home/sebigus-sv/preventa/data/fotos
ENV
  echo "· .env creado"
fi
if ! crontab -l 2>/dev/null | grep -q 'posventa/tools/vigilar.sh'; then
  ( crontab -l 2>/dev/null; echo "*/3 * * * * $D/tools/vigilar.sh"; echo "@reboot sleep 15 && $D/tools/arrancar.sh" ) | crontab -
  echo "· vigilante agregado al crontab"
fi
# El espejo de la Preventa de prod (README «Testing lee la Preventa de producción»): sólo si ya está su llave
if [ -f "$HOME/.ssh/id_ed25519_posventa" ] && ! crontab -l 2>/dev/null | grep -q 'posventa/tools/espejo_prod.sh'; then
  ( crontab -l 2>/dev/null; echo "*/15 * * * * $D/tools/espejo_prod.sh >> $D/espejo.log 2>&1" ) | crontab -
  echo "· espejo de prod agregado al crontab"
fi
[ -x venv/bin/python ] || python3 -m venv venv
./venv/bin/pip install -q --disable-pip-version-check -r requirements.txt
pkill -u "$USER" -f '[s]ervir.py --posventa-web' || true
sleep 2
setsid nohup ./tools/arrancar.sh >/dev/null 2>&1 < /dev/null &
PUERTO=$(grep -E '^POSVENTA_PUERTO=' .env | cut -d= -f2)
V=""
for i in $(seq 1 25); do
  sleep 1
  V=$(curl -s -m 5 "http://127.0.0.1:$PUERTO/salud" | python3 -c "import sys,json;print(json.load(sys.stdin).get('version',''))" 2>/dev/null || true)
  [ "$V" = "$HASH" ] && break
done
curl -s -m 5 "http://127.0.0.1:$PUERTO/salud"; echo
[ "$V" = "$HASH" ] || { echo "testing NO levantó con $HASH (mirá posventa.log)"; tail -30 posventa.log; exit 1; }
grep -q 'se creó el administrador' posventa.log && grep 'se creó el administrador' posventa.log | tail -1
echo "testing con $HASH en http://192.168.30.85:$PUERTO"
REMOTO
    ;;
  prod)
    echo "Producción todavía no está preparada (falta el dominio posventa.sebigus.com.ar, nginx y el servicio)." >&2
    echo "Se arma con el OK de Ezequiel, con el molde de Compras (deploy/preparar_prod.sh)." >&2
    exit 1
    ;;
  *)
    echo "uso: ./desplegar.sh testing|prod" >&2
    exit 1
    ;;
esac
