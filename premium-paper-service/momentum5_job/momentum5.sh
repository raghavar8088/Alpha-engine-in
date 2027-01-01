#!/bin/bash
# Momentum in the NIFTY 500 (paper, five accounts): the evening job, in a small container of its own so it can never starve a desk. It reads the NSE files that the job of
# the 20 strongest shares keeps, asks NSE for one more file (the official list of the NIFTY 500) and writes /data/premium/momentum5 on the paper desk's volume; the desk
# takes the result over (premium-paper-service/momentum_nifty500.py). One run at a time: docker refuses a second container of this name. Nothing here can reach a broker.
# Added 2027-01-01.
exec docker run --rm --name premium-momentum5 --memory 900m --memory-swap 900m --cpus 1 --cpu-shares 128 -v alpha-engine_premium_data:/data/premium \
  alpha-engine-premium-paper nice -n 19 python -B /data/premium/momentum5/momentum5.py "$@"
