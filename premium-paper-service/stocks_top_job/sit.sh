#!/bin/bash
# Stocks Intraday Top 10 (paper): one run. 1. today's candles from the app's backend (read inside the paper desk's container), 2. the accounts, in a small
# container of their own with a memory limit, so the desk and the real-money desks never wait for it. Started by cron (sit.cron); never two at a time.
exec 9>/tmp/stocks-top.lock
flock -n 9 || exit 0
C=alpha-engine-premium-paper-1
H=$(TZ=Asia/Kolkata date +%H%M)
if [ "$H" -ge 0915 ] && [ "$H" -le 1545 ]; then
  timeout 100 docker exec "$C" python -B /data/premium/stocks_top/svc/fetch.py
fi
docker rm -f premium-stocks-top >/dev/null 2>&1
exec timeout 280 docker run --rm --name premium-stocks-top --network none --memory 1000m --memory-swap 1000m --cpus 1 --cpu-shares 128 \
  -v alpha-engine_premium_data:/data/premium -v alpha-engine_intraday_data:/data/intraday:ro \
  -e OMP_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1 -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /data/premium/stocks_top/svc/job.py
