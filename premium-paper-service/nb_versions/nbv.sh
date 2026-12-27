#!/bin/bash
# The 3,000 optimised versions of the NIFTY option buyers from new YouTube videos on paper, from 28 Dec 2026 (nbv_live.py). One run, in a small container of its
# own with limits, so the desk and the real-money desks never wait for it: it reads the recorded quotes and today's index candles, keeps its own ledger and
# gives the page a few packed texts. It cannot reach a broker. Started by cron (nbv.cron), never two at a time.   usage: nbv.sh [final | status]
exec 9>/tmp/nbv.lock
flock -n 9 || exit 0
H=$(TZ=Asia/Kolkata date +%H%M)
if [ -z "$1" ] && { [ "$H" -lt 0916 ] || [ "$H" -gt 1550 ]; }; then exit 0; fi
D=/home/ubuntu/nb_versions
E=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}')          # as the desk itself is set up
for v in FACTORY_MONGO_URL PREMIUM_BACKEND_URL APP_SHARED_SECRET; do export "$v=$(printf '%s\n' "$E" | sed -n "s/^$v=//p")"; done
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
if [ "$1" = "final" ] && [ -f $D/cron.log ]; then tail -n 3000 $D/cron.log > /tmp/nbv.log && cat /tmp/nbv.log > $D/cron.log; fi
docker rm -f nb-versions >/dev/null 2>&1
exec timeout 290 docker run --rm --name nb-versions --network alpha-engine_default --memory 900m --memory-swap 900m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_intraday_data:/data/intraday:ro -v alpha-engine_premium_data:/data/premium:ro -v $D/kit:/kit:ro -v $D/out:/out \
  -e FACTORY_MONGO_URL -e PREMIUM_BACKEND_URL -e APP_SHARED_SECRET -e NBV_OUT=/out -e NBV_APP=/kit/app/premium-paper-service -e PREMIUM_REPO_ROOT=/kit/app \
  -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 alpha-engine-premium-paper nice -n 15 python /kit/nbv_live.py $1
