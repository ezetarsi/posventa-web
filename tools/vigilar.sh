#!/bin/bash
# Cada 3 minutos (crontab de testing): si Posventa no RESPONDE, se la vuelve a levantar.
cd "$(dirname "$0")/.." || exit 1
PUERTO=$(grep -E '^POSVENTA_PUERTO=' .env 2>/dev/null | cut -d= -f2); PUERTO=${PUERTO:-8102}
if curl -s -m 8 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PUERTO/salud" | grep -q '^200$'; then exit 0; fi
echo "$(date '+%F %T') no responde: se reinicia" >> posventa.log
pkill -u "$(id -un)" -f '[s]ervir.py --posventa-web'
sleep 2
setsid nohup ./tools/arrancar.sh >/dev/null 2>&1 < /dev/null &
