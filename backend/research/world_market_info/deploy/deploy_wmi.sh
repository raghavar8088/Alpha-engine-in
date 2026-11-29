#!/usr/bin/env bash
# World Market Info on the Lightsail box (28-29 Nov 2026). Run as ubuntu from anywhere; it uses sudo for docker.
#
#   bash deploy_wmi.sh check          what is deployed, and whether the backend's main.py still has its anchor
#   bash deploy_wmi.sh worker         (re)start the research worker container - no backend restart
#   bash deploy_wmi.sh backend        copy the API into the RUNNING backend + ONE restart, now (refuses outside the
#                                     window: weekdays 00:10-08:30 IST, never NSE or MCX hours)
#   bash deploy_wmi.sh backend-wait   wait for that window (at most 40 h), then do `backend`
#   bash deploy_wmi.sh backend-now    the same, now, when the owner asks - refused unless NSE and MCX are both closed
#                                     (weekends, or the weekday 00:10-08:30 IST window)
#   bash deploy_wmi.sh rollback DIR   put the backend's main.py back from a backup DIR and restart
#
# The worker is a separate container: the backend image, the module's code mounted READ-ONLY from the box tree, user
# nobody, a read-only root filesystem, no capabilities, 256 MB, a low CPU weight, and ONLY the database URL in its
# environment (no trading key, no broker or AI credential). It imports nothing but app.services.world_market and the
# public Delta client (app.services.crypto_trading.delta: GET requests, no key).
# The backend part is docker cp + an anchored insertion of a guarded router include into the container's OWN main.py
# (another session's changes in that file are kept), an import check BEFORE the restart, /health and /api/wmi checks
# after it, an automatic rollback when the backend does not come back, and a read of the real-money desks 10 minutes
# later. It never switches a desk on or off. Logs: ~/wmi_deploy/.
set -euo pipefail

TREE=/home/ubuntu/alpha-engine
PKG=backend/app/services/world_market
ROUTE=backend/app/api/routes/world_market.py
RES=backend/research/world_market_info
BACK=alpha-engine-backend-1
WORKER=alpha-engine-wmi-worker
NET=alpha-engine_default
IMG=alpha-engine-backend
LOGDIR=/home/ubuntu/wmi_deploy
mkdir -p "$LOGDIR"
TS=$(date -u +%Y%m%dT%H%M%SZ)
LOG="$LOGDIR/${1:-check}_$TS.log"
log() { echo "$(TZ=Asia/Kolkata date '+%F %T IST') $*" | tee -a "$LOG"; }

patch_main() {   # $1 in, $2 out: insert the guarded include after the selection router (idempotent; exit 2 if no anchor)
  python3 - "$1" "$2" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
text = open(src, "rb").read().decode("utf-8")
anchor = "app.include_router(selection.router)\n"
block = ("# World Market Info (BTC research and knowledge, 28 Nov 2026; /api/wmi, a child of Delta Exchange Live Trading):\n"
         "# research only - it reads its own database (FACTORY_MONGO_URL), fetches nothing inside a request (its worker runs in\n"
         "# its own container) and imports no trading code. A failure here must not stop the app.\n"
         "try:\n"
         "    from app.api.routes.world_market import router as world_market_router\n"
         "    app.include_router(world_market_router)\n"
         "except Exception:  # noqa: BLE001\n"
         "    logger.exception(\"could not load the World Market Info router\")\n")
if "world_market_router" not in text:
    if text.count(anchor) != 1:
        sys.exit(2)
    text = text.replace(anchor, anchor + block, 1)
open(dst, "wb").write(text.encode("utf-8"))
PY
}

in_window() {    # weekdays 00:10-08:30 IST: NSE closed, MCX closed (it closes 23:55 IST in US winter time)
  local dow hm
  dow=$(TZ=Asia/Kolkata date +%u)
  hm=$(TZ=Asia/Kolkata date +%H%M)
  [ "$dow" -le 5 ] && [ "$((10#$hm))" -ge 10 ] && [ "$((10#$hm))" -le 830 ]
}

markets_closed() {   # NSE and MCX both closed: Saturday or Sunday, or the weekday window
  [ "$(TZ=Asia/Kolkata date +%u)" -ge 6 ] || in_window
}

api_live() { curl -s -o /dev/null -w '%{http_code}' --max-time 20 http://127.0.0.1:8000/api/wmi/BTC/overview | grep -q '^200$'; }

check() {
  log "box clock: $(TZ=Asia/Kolkata date)"
  log "disk: $(df -h / | tail -1)"
  log "memory: $(free -m | sed -n 2p)"
  log "backend: $(sudo docker inspect -f '{{.State.Status}} started {{.State.StartedAt}}' $BACK)"
  log "worker: $(sudo docker inspect -f '{{.State.Status}} started {{.State.StartedAt}} restarts {{.RestartCount}}' $WORKER 2>/dev/null || echo 'not created')"
  log "backend main.py: $(sudo docker exec $BACK md5sum /app/backend/app/main.py | cut -c1-12), anchor x$(sudo docker exec $BACK grep -c 'app.include_router(selection.router)' /app/backend/app/main.py || true), wmi include x$(sudo docker exec $BACK grep -c 'world_market_router' /app/backend/app/main.py || true)"
  log "tree files: $(ls $TREE/$PKG/*.py | wc -l) module files, route $(test -f $TREE/$ROUTE && echo yes || echo no), kb $(ls $TREE/$RES/kb/*.json 2>/dev/null | wc -l) files"
  log "/api/wmi on the backend: $(curl -s -o /dev/null -w '%{http_code}' --max-time 20 http://127.0.0.1:8000/api/wmi/BTC/overview)"
}

worker() {
  for f in "$TREE/$PKG/worker.py" "$TREE/$RES/kb/MANIFEST.json"; do
    [ -f "$f" ] || { log "missing $f: stage the module's files first"; exit 1; }
  done
  log "probe: the image imports the module and the public Delta client, as nobody, with no other environment"
  sudo docker run --rm --network $NET --user 65534:65534 --read-only --tmpfs /tmp:size=16m --cap-drop ALL \
    --security-opt no-new-privileges -e WMI_MONGO_URL=mongodb://mongodb:27017 -e PYTHONDONTWRITEBYTECODE=1 \
    -v $TREE/$PKG:/app/backend/app/services/world_market:ro -v $TREE/$RES:/app/backend/research/world_market_info:ro \
    -w /app/backend --entrypoint python $IMG -c "
import sys
from app.services.world_market import worker, seed, collectors, analyses, ingest
bad = [m for m in sys.modules if m.startswith('app.') and not (m.startswith('app.services.world_market') or m in (
       'app.services', 'app.services.crypto_trading', 'app.services.crypto_trading.delta', 'app.services.crypto_trading.config'))]
assert not bad, bad
s = seed.load_seed(); print('seed items', sum(len(v) for v in s.values()), 'problems', len(seed.check_seed(s)))
" 2>&1 | tee -a "$LOG"
  sudo docker rm -f $WORKER >/dev/null 2>&1 || true
  sudo docker run -d --name $WORKER --restart unless-stopped --network $NET \
    --user 65534:65534 --read-only --tmpfs /tmp:size=16m --cap-drop ALL --security-opt no-new-privileges \
    --memory 256m --memory-swap 256m --cpu-shares 128 --pids-limit 64 \
    --log-opt max-size=5m --log-opt max-file=2 \
    -e WMI_MONGO_URL=mongodb://mongodb:27017 -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 \
    -v $TREE/$PKG:/app/backend/app/services/world_market:ro \
    -v $TREE/$RES:/app/backend/research/world_market_info:ro \
    -w /app/backend --entrypoint python $IMG -m app.services.world_market.worker | tee -a "$LOG"
  sleep 20
  sudo docker logs --tail 20 $WORKER 2>&1 | tee -a "$LOG"
  sudo docker stats --no-stream $WORKER $BACK 2>&1 | tee -a "$LOG"
}

backend() {
  if [ "${1:-window}" = "now" ]; then
    if ! markets_closed; then log "NSE or MCX may be open (weekday outside 00:10-08:30 IST): not restarting"; exit 3; fi
  elif ! in_window; then log "outside the window (weekdays 00:10-08:30 IST): not restarting"; exit 3; fi
  if api_live; then log "/api/wmi already answers 200: nothing to do"; exit 0; fi
  check
  local B="/home/ubuntu/backups/wmi_backend_$TS"
  mkdir -p "$B"
  sudo docker cp $BACK:/app/backend/app/main.py "$B/main.py.container"
  cp $TREE/backend/app/main.py "$B/main.py.tree"
  md5sum "$B"/main.py.* | tee -a "$LOG"
  if ! patch_main "$B/main.py.container" "$B/main.py.new"; then log "ANCHOR NOT FOUND in the container's main.py: aborting, nothing changed"; exit 4; fi
  python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$B/main.py.new"
  # the import check runs in a THROWAWAY container (no network; the app's auth module stubbed, so no database client
  # is created): a new process inside the backend container could push it past its memory cap
  log "import check of the router in a throwaway container"
  if ! sudo docker run --rm --network none --memory 256m \
      -v $TREE/$PKG:/app/backend/app/services/world_market:ro -v $TREE/$ROUTE:/app/backend/app/api/routes/world_market.py:ro \
      -w /app/backend --entrypoint python $IMG -c "
import sys, types
m = types.ModuleType('app.api.deps')
async def get_current_user():
    return {}
m.get_current_user = get_current_user
sys.modules['app.api.deps'] = m
import app.api.routes.world_market as r
print('router routes:', len(r.router.routes))
" 2>&1 | tee -a "$LOG"; then log "the router does not import: aborting, nothing changed"; exit 6; fi
  log "copying the module into the running backend"
  sudo docker exec $BACK mkdir -p /app/backend/app/services/world_market
  sudo docker cp $TREE/$PKG/. $BACK:/app/backend/app/services/world_market/
  sudo docker cp $TREE/$ROUTE $BACK:/app/backend/app/api/routes/world_market.py
  sudo docker cp "$B/main.py.new" $BACK:/app/backend/app/main.py
  # the tree too, so a later rebuild keeps the module (another session's edits in the file are kept: anchored insert)
  if patch_main "$TREE/backend/app/main.py" "$B/main.py.tree.new"; then cp "$B/main.py.tree.new" $TREE/backend/app/main.py; fi
  md5sum $TREE/backend/app/main.py | tee -a "$LOG"
  # the worker steps aside during the restart (memory headroom for the backend's warm-up); its jobs are durable and
  # resume from their checkpoints when it starts again
  local wk=0
  if [ "$(sudo docker inspect -f '{{.State.Running}}' $WORKER 2>/dev/null || true)" = "true" ]; then
    sudo docker stop -t 20 $WORKER >/dev/null && wk=1 && log "worker stopped for the restart"
  fi
  log "restarting the backend (ONE restart)"
  sudo docker restart $BACK >/dev/null
  local ok=0
  for i in $(seq 1 30); do
    sleep 10
    if curl -sf --max-time 10 http://127.0.0.1:8000/health >/dev/null; then ok=1; break; fi
  done
  if [ $ok -ne 1 ]; then
    log "BACKEND DID NOT COME BACK in 300 s: rolling back main.py and restarting"
    sudo docker cp "$B/main.py.container" $BACK:/app/backend/app/main.py
    cp "$B/main.py.tree" $TREE/backend/app/main.py
    sudo docker restart $BACK >/dev/null
    [ $wk -eq 1 ] && sudo docker start $WORKER >/dev/null
    exit 5
  fi
  [ $wk -eq 1 ] && sleep 60 && sudo docker start $WORKER >/dev/null && log "worker started again"
  log "backend healthy after ~$((i * 10)) s; /api/wmi/BTC/overview: $(curl -s -o /dev/null -w '%{http_code}' --max-time 30 http://127.0.0.1:8000/api/wmi/BTC/overview)"
  sudo dmesg 2>/dev/null | grep -i "killed process" | tail -3 | tee -a "$LOG" || true
  sudo docker stats --no-stream $BACK $WORKER 2>&1 | tee -a "$LOG"
  log "waiting 10 minutes, then reading the real-money desks (never switching them)"
  sleep 600
  for d in crypto gold; do
    log "desk $d: $(curl -s --max-time 30 http://127.0.0.1:8000/api/premium-paper/live/desk/$d | python3 -c 'import sys,json; d=json.load(sys.stdin); print({k: d.get(k) for k in ("mode","errors_in_row","switched_off","switched_off_why")})' 2>&1)"
  done
  sudo dmesg 2>/dev/null | grep -i "killed process" | tail -3 | tee -a "$LOG" || true
  log "done; backup in $B (rollback: bash deploy_wmi.sh rollback $B)"
}

backend_wait() {
  local n=0
  until in_window; do
    n=$((n + 1))
    if [ $n -gt 2400 ]; then log "no window within 40 h: giving up"; exit 3; fi
    sleep 60
  done
  log "window open"
  backend
}

rollback() {
  local B="${1:?backup dir}"
  [ -f "$B/main.py.container" ] || { log "no backup in $B"; exit 1; }
  sudo docker cp "$B/main.py.container" $BACK:/app/backend/app/main.py
  [ -f "$B/main.py.tree" ] && cp "$B/main.py.tree" $TREE/backend/app/main.py
  sudo docker restart $BACK >/dev/null
  log "rolled back main.py from $B and restarted the backend"
}

case "${1:-check}" in
  check) check ;;
  worker) worker ;;
  backend) backend ;;
  backend-now) backend now ;;
  backend-wait) backend_wait ;;
  rollback) rollback "${2:-}" ;;
  *) echo "usage: $0 check|worker|backend|backend-now|backend-wait|rollback DIR"; exit 1 ;;
esac
