#!/bin/bash
# High Grade Strategies (paper): the evening job, in a small container of its own so it can never starve a desk. It reads NSE's public day files and writes
# /data/premium/high_grade on the paper desk's volume; the desk takes the result over (premium-paper-service/high_grade.py). One run at a time: the job
# holds a lock, and docker refuses a second container of this name. Nothing here can reach a broker. Added 2026-12-27.
exec docker run --rm --name premium-high-grade --memory 1500m --memory-swap 1500m --cpus 1 --cpu-shares 128 -v alpha-engine_premium_data:/data/premium \
  alpha-engine-premium-paper nice -n 19 python /data/premium/high_grade/svc/job.py
