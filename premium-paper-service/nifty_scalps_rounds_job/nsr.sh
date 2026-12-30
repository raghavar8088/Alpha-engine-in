#!/bin/bash
# NIFTY Scalps, rounds after 270, on paper (NS290-01 .. NS290-20 from 31 Dec 2026; later rounds join them; live.py): one run, in a small container of its own with limits, so the desk and the real-money desks never wait for it.
# It reads the app's recorded NIFTY option quotes and today's NIFTY candles and writes only its own folder, from which the desk takes the trades over. It has no database address and no broker key.
# Started by cron (nsr.cron), never two at a time.   usage: nsr.sh [final]
exec 9>/tmp/nsr.lock
flock -n 9 || exit 0
H=$(TZ=Asia/Kolkata date +%H%M)
if [ -z "$1" ] && { [ "$H" -lt 0916 ] || [ "$H" -gt 1605 ]; }; then exit 0; fi
D=/home/ubuntu/nifty_scalps_rounds
E=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}')          # as the desk itself is set up
for v in PREMIUM_BACKEND_URL APP_SHARED_SECRET; do export "$v=$(printf '%s\n' "$E" | sed -n "s/^$v=//p")"; done
if [ "$1" = "final" ] && [ -f $D/cron.log ]; then tail -n 3000 $D/cron.log > /tmp/nsr.log && cat /tmp/nsr.log > $D/cron.log; fi
docker rm -f nifty-scalps-rounds >/dev/null 2>&1
exec timeout 280 docker run --rm --name nifty-scalps-rounds --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_intraday_data:/data/intraday:ro -v $D/kit:/kit:ro -v $D/cache:/cache \
  --mount type=volume,src=alpha-engine_premium_data,dst=/out,volume-subpath=nifty_scalps_rounds \
  -e PREMIUM_BACKEND_URL -e APP_SHARED_SECRET -e NSR_OUT=/out -e NSR_APP=/kit/app/premium-paper-service -e PREMIUM_REPO_ROOT=/kit/app \
  -e PYTHONPATH=/kit/lib -e NUMBA_CACHE_DIR=/cache -e NUMBA_NUM_THREADS=1 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /kit/job/live.py
