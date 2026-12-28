#!/bin/bash
# Top 50 BTC Options, 50 Rounds, on paper: one pass of btc_top50/desk.py, every five minutes (t50.cron), in a small container of its own with limits, so that
# neither the paper desk nor a real-money desk ever waits for these accounts. It may only read what the desk has stored; it writes to the desk's own (paper)
# database and to its own folder. Never two at a time.
exec 9>/tmp/t50-btc.lock
flock -n 9 || exit 0
H=/home/ubuntu/btc_top50
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
[ "$(stat -c %s $H/job.log 2>/dev/null || echo 0)" -gt 3000000 ] && { tail -n 5000 $H/job.log > /tmp/t50.log; cat /tmp/t50.log > $H/job.log; }
docker rm -f t50-btc >/dev/null 2>&1
exec timeout 280 docker run --rm --name t50-btc --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium:ro -v ${T50_DIR:-/var/lib/docker/volumes/alpha-engine_premium_data/_data/btc_top50}:/out -v ${T50_KIT:-$H/kit}:/kit:ro -w /kit \
  -e FACTORY_MONGO_URL -e PREMIUM_MONGO_DB="${T50_DB:-alpha_engine_premium}" -e T50_SHADOW_START -e T50_OUT=/out -e BTCOPT_CACHE_MB=150 -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python -m btc_top50.desk
