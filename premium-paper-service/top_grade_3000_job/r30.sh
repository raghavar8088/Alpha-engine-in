#!/bin/bash
# Top Grade 20 Strategies of 3,000 Rounds, NIFTY 50 Option Buying, on paper (R3000-01 .. R3000-20), from 30 Dec 2026 (live20.py): one run, in a small container of its own with limits, so the desk and the
# real-money desks never wait for it. It reads the app's recorded NIFTY option quotes and today's NIFTY and Bank Nifty candles and writes only its own folder, from which the desk takes
# the trades over. It has no database address and no broker key. Started by cron (r30.cron), never two at a time.   usage: r30.sh [final]
exec 9>/tmp/r30.lock
flock -n 9 || exit 0
H=$(TZ=Asia/Kolkata date +%H%M)
if [ -z "$1" ] && { [ "$H" -lt 0916 ] || [ "$H" -gt 1605 ]; }; then exit 0; fi
D=/home/ubuntu/top_grade_3000
E=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}')          # as the desk itself is set up
for v in PREMIUM_BACKEND_URL APP_SHARED_SECRET; do export "$v=$(printf '%s\n' "$E" | sed -n "s/^$v=//p")"; done
if [ "$1" = "final" ] && [ -f $D/cron.log ]; then tail -n 3000 $D/cron.log > /tmp/r30.log && cat /tmp/r30.log > $D/cron.log; fi
docker rm -f top-grade-3000 >/dev/null 2>&1
exec timeout 280 docker run --rm --name top-grade-3000 --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_intraday_data:/data/intraday:ro -v $D/kit:/kit:ro \
  --mount type=volume,src=alpha-engine_premium_data,dst=/out,volume-subpath=top_grade_3000 \
  -e PREMIUM_BACKEND_URL -e APP_SHARED_SECRET -e R30_OUT=/out -e R30_APP=/kit/app/premium-paper-service -e R30_START=2026-12-30 -e R30_LATE_S=1200 -e PREMIUM_REPO_ROOT=/kit/app \
  -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /kit/job/live20.py
