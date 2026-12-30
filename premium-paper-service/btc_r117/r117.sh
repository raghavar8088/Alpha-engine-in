#!/bin/bash
# Top 20 BTC Options, Round 117, on paper: one pass of btc_r117/desk.py, every five minutes (r117.cron), in a small container of its own with limits, so that
# neither the paper desk nor a real-money desk ever waits for these accounts. It may only read what the desk has stored; it writes to the desk's own (paper)
# database and to its own folder. Never two at a time.
exec 9>/tmp/r117-btc.lock
flock -n 9 || exit 0
H=/home/ubuntu/btc_r117
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
[ "$(stat -c %s $H/job.log 2>/dev/null || echo 0)" -gt 3000000 ] && { tail -n 5000 $H/job.log > /tmp/r117.log; cat /tmp/r117.log > $H/job.log; }
docker rm -f r117-btc >/dev/null 2>&1
exec timeout 280 docker run --rm --name r117-btc --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium:ro -v ${R117_DIR:-/var/lib/docker/volumes/alpha-engine_premium_data/_data/btc_r117}:/out -v ${R117_KIT:-$H/kit}:/kit:ro -w /kit \
  -e FACTORY_MONGO_URL -e PREMIUM_MONGO_DB="${R117_DB:-alpha_engine_premium}" -e R117_SHADOW_START -e R117_OUT=/out -e BTCOPT_CACHE_MB=150 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python -m btc_r117.desk
