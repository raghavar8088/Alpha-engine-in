#!/bin/bash
# The 84 accounts of the study "Bitcoin scalps, 45 winning days" on paper: one pass of btc_scalps/desk.py, every five minutes (scalps.cron), in a small
# container of its own with limits, so that neither the paper desk nor a real-money desk ever waits for these accounts. It may only read the desk's stored
# prices; it writes to the desk's own (paper) database. Never two at a time.
exec 9>/tmp/b45-scalps.lock
flock -n 9 || exit 0
H=/home/ubuntu/btc_scalps
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
export PREMIUM_B45_START=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^PREMIUM_B45_START=//p')      # usually empty: start.py states it
[ "$(stat -c %s $H/job.log 2>/dev/null || echo 0)" -gt 3000000 ] && { tail -n 5000 $H/job.log > /tmp/b45.log; cat /tmp/b45.log > $H/job.log; }
docker rm -f b45-scalps >/dev/null 2>&1
exec timeout 280 docker run --rm --name b45-scalps --network alpha-engine_default --memory 600m --memory-swap 600m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium:ro -v ${B45_KIT:-$H/kit}:/kit:ro -w /kit -e FACTORY_MONGO_URL -e PREMIUM_MONGO_DB="${B45_DB:-alpha_engine_premium}" \
  -e B45_TRIAL_START -e B45_DRY -e PREMIUM_B45_START -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python -W ignore -m btc_scalps.desk
