#!/bin/bash
# Crypto, Gold and Equity intraday paper trading since 28 Dec 2026: the strategies of Backtested Results and their 10 optimized versions (cgv_live.py). One run,
# in a small container of its own with limits, so the desk and the real-money desks never wait for it: it may only read the desk's records and the recorded
# prices, and write its own files. Started by cron (cgv.cron); never two at a time.   usage: cgv.sh [final]
exec 9>/tmp/cg-versions.lock
if [ "$1" = "final" ]; then flock -w 240 9 || exit 0; else flock -n 9 || exit 0; fi
H=$(TZ=Asia/Kolkata date +%H%M)
TABS="crypto gold"
if [ "$1" = "final" ]; then { [ "$H" -ge 1630 ] || [ "$H" -lt 0900 ]; } && TABS="$TABS equity"
elif [ "$H" -ge 0920 ] && [ "$H" -le 1545 ]; then TABS="$TABS equity"; fi
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
L=/home/ubuntu/cg_versions/cron.log
if [ "$1" = "final" ] && [ -f $L ]; then tail -n 4000 $L > /tmp/cgv.log && cat /tmp/cgv.log > $L; fi
docker rm -f cg-versions >/dev/null 2>&1
V=/var/lib/docker/volumes/alpha-engine_intraday_data/_data
exec timeout 280 docker run --rm --name cg-versions --network alpha-engine_default --memory 1200m --memory-swap 1200m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium:ro -v $V/${CGV_DIR:-fno_versions}:/out -v $V/${CGV_KEEP:-cg_versions}:/state -v /home/ubuntu/cg_versions:/kit:ro \
  -e FACTORY_MONGO_URL -e CGV_OUT=/out -e CGV_STATE=/state -e CGV_START="${CGV_START:-2026-12-28}" -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /kit/cgv_live.py $TABS $1
