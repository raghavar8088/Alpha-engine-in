#!/bin/bash
# 20 strongest shares (paper): the evening job, in a small container of its own so it can never starve a desk. It reads NSE's public end-of-day files and writes
# /data/premium/top20 on the paper desk's volume; the desk takes the result over (premium-paper-service/strongest_shares.py). One run at a time: docker refuses a
# second container of this name. Nothing here can reach a broker. Added 2026-12-27.
exec docker run --rm --name premium-top20 --memory 900m --memory-swap 900m --cpus 1 --cpu-shares 128 -v alpha-engine_premium_data:/data/premium \
  alpha-engine-premium-paper nice -n 19 python -B /data/premium/top20/top20.py "$@"
