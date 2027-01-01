#!/bin/bash
# The Premium Strategies page's ready-made files (board.py), one run, in a small container of its own with limits, so the desk and the real-money desks never
# wait for it. It may only read the desk's records and write the folder the studies' files are served from. Started by cron (board.cron); never two at a time.
# usage: board.sh [full]
exec 9>/tmp/fast-board.lock
if [ "$1" = "full" ]; then flock -w 100 9 || exit 0; else flock -n 9 || exit 0; fi
export FACTORY_MONGO_URL=$(docker inspect alpha-engine-premium-paper-1 --format '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^FACTORY_MONGO_URL=//p')
[ -n "$FACTORY_MONGO_URL" ] || { echo "$(date) no database address"; exit 1; }
if [ "$1" = "full" ] && [ -f /home/ubuntu/fast_board/cron.log ]; then tail -n 2000 /home/ubuntu/fast_board/cron.log > /tmp/fast-board.log && cat /tmp/fast-board.log > /home/ubuntu/fast_board/cron.log; fi
docker rm -f fast-board >/dev/null 2>&1
exec timeout 100 docker run --rm --name fast-board --network alpha-engine_default --memory 700m --memory-swap 700m --cpus 1 --cpu-shares 128 \
  -v "${FB_DIR:-/var/lib/docker/volumes/alpha-engine_intraday_data/_data/fno_versions}":/out -v /home/ubuntu/fast_board:/kit:ro \
  -e FACTORY_MONGO_URL -e FB_OUT=/out -e PYTHONDONTWRITEBYTECODE=1 \
  alpha-engine-premium-paper nice -n 15 python /kit/board.py $1
