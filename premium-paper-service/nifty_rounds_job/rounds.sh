#!/bin/bash
# Rounds 1,000 and 1,900 of the NIFTY option search, on paper (R1000-01 .. R1000-20 and R1900-01 .. R1900-20; live.py): one run, in a small container of its own with
# limits, so the desk and the real-money desks never wait for it. It reads the app's recorded NIFTY option quotes and today's NIFTY candles and writes only its
# own folder, from which the desk takes the trades over. It has no database address and no broker key. Started by cron (rounds.cron), never two at a time.
# NR_START: the first session, the day of settings.NR_START_T.   usage: rounds.sh [final]
exec 9>/tmp/nifty_rounds.lock
flock -n 9 || exit 0
H=$(TZ=Asia/Kolkata date +%H%M)
if [ -z "$1" ] && { [ "$H" -lt 0916 ] || [ "$H" -gt 1605 ]; }; then exit 0; fi
D=/home/ubuntu/nifty_rounds
E=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}')          # as the desk itself is set up
for v in PREMIUM_BACKEND_URL APP_SHARED_SECRET; do export "$v=$(printf '%s\n' "$E" | sed -n "s/^$v=//p")"; done
if [ "$1" = "final" ] && [ -f $D/cron.log ]; then tail -n 3000 $D/cron.log > /tmp/nifty_rounds.log && cat /tmp/nifty_rounds.log > $D/cron.log; fi
docker rm -f nifty-rounds >/dev/null 2>&1
exec timeout 240 docker run --rm --name nifty-rounds --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_intraday_data:/data/intraday:ro -v $D/kit:/kit:ro \
  --mount type=volume,src=alpha-engine_premium_data,dst=/out,volume-subpath=nifty_rounds \
  -e PREMIUM_BACKEND_URL -e APP_SHARED_SECRET -e NR_OUT=/out -e NR_START=2026-12-31 -e NR_APP=/kit/app/premium-paper-service -e PREMIUM_REPO_ROOT=/kit/app \
  -e IDX1M_DIR=/data/intraday/idx1m -e ZE_OPTCHAIN_DIR=/data/intraday/optchain \
  -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /kit/job/live.py
