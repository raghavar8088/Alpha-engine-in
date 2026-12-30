#!/bin/bash
# The twenty gold option buyers of round 246 on paper: one pass of gold_options246/desk.py, every five minutes (go246.cron), in a small container of its own with
# limits, so that neither the paper desk nor a real-money desk ever waits for these accounts. It may only read the desk's stored prices; it writes to the
# desk's own (paper) database and to its own folder. Never two at a time.
N=${GR246_NAME:-gold-options246}
exec 9>/tmp/$N.lock
flock -n 9 || exit 0
H=${GR246_HOME:-/home/ubuntu/gold_opt246}
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
[ "$(stat -c %s $H/job.log 2>/dev/null || echo 0)" -gt 3000000 ] && { tail -n 5000 $H/job.log > /tmp/$N.log; cat /tmp/$N.log > $H/job.log; }
docker rm -f $N >/dev/null 2>&1
exec timeout 280 docker run --rm --name $N --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium:ro -v "${GR246_FOLDER:-/var/lib/docker/volumes/alpha-engine_premium_data/_data/gold_options246}":/out -v $H/kit:/kit:ro \
  -w /kit/premium-paper-service -e FACTORY_MONGO_URL -e PREMIUM_MONGO_DB="${GR246_DB:-alpha_engine_premium}" -e PREMIUM_REPO_ROOT=/kit -e PREMIUM_DATA_DIR=/data/premium \
  -e PREMIUM_GR246_START -e GOB_OUT=/out -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python -m gold_options246.desk
