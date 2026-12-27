#!/bin/bash
# Options & F&O paper trading since 28 Dec 2026: the strategies of Backtested Results and their 10 optimized versions (fnv_live.py). One run, in a small
# container of its own with limits, so the desk and the real-money desks never wait for it: it may only read the desk's records and the recorded quotes, and
# write its own folder. Started by cron (fnv.cron); never two at a time.   usage: fnv.sh [final]
exec 9>/tmp/fno-versions.lock
flock -n 9 || exit 0
H=$(TZ=Asia/Kolkata date +%H%M)
if [ "$1" != "final" ] && { [ "$H" -lt 0915 ] || [ "$H" -gt 1550 ]; }; then exit 0; fi
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
if [ "$1" = "final" ] && [ -f /home/ubuntu/fno_versions/cron.log ]; then tail -n 4000 /home/ubuntu/fno_versions/cron.log > /tmp/fnv.log && cat /tmp/fnv.log > /home/ubuntu/fno_versions/cron.log; fi
docker rm -f fno-versions >/dev/null 2>&1
exec timeout 280 docker run --rm --name fno-versions --network alpha-engine_default --memory 1200m --memory-swap 1200m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_intraday_data:/data/intraday:ro -v /var/lib/docker/volumes/alpha-engine_intraday_data/_data/fno_versions:/out -v /home/ubuntu/fno_versions:/kit:ro \
  -e FACTORY_MONGO_URL -e FNV_OUT=/out -e FNV_START="${FNV_START:-2026-12-28}" -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /kit/fnv_live.py $1
