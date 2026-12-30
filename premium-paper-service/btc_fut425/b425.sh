#!/bin/bash
# BTC Futures 4,250 rounds, accounts #1 to #20 on paper: one pass of btc_fut425/desk.py, every five minutes (b425.cron), in a small container of its own with limits,
# so that neither the paper desk nor a real-money desk ever waits for these accounts. It may only read what the desk has stored; it writes to the desk's own
# (paper) database and to its own folder. Never two at a time. kit/lib holds numba, which the desk's image does not have; cache keeps what numba compiled.
exec 9>/tmp/b425-btc.lock
flock -n 9 || exit 0
H=/home/ubuntu/btc_fut425
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
[ "$(stat -c %s $H/job.log 2>/dev/null || echo 0)" -gt 3000000 ] && { tail -n 5000 $H/job.log > /tmp/b425.log; cat /tmp/b425.log > $H/job.log; }
docker rm -f b425-btc >/dev/null 2>&1
exec timeout 280 docker run --rm --name b425-btc --network alpha-engine_default --memory 800m --memory-swap 800m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium:ro -v ${B425_DIR:-/var/lib/docker/volumes/alpha-engine_premium_data/_data/btc_fut425}:/out -v ${B425_KIT:-$H/kit}:/kit:ro -v ${B425_LIB:-$H/kit/lib}:/numba:ro \
  -v ${B425_CACHE:-$H/cache}:/cache -w /kit -e FACTORY_MONGO_URL -e PREMIUM_MONGO_DB="${B425_DB:-alpha_engine_premium}" -e B425_SHADOW_START -e B425_SHADOW_LATE -e B425_OUT=/out \
  -e PYTHONPATH=/numba -e NUMBA_CACHE_DIR=/cache -e NUMBA_NUM_THREADS=1 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python -W ignore -m btc_fut425.desk
