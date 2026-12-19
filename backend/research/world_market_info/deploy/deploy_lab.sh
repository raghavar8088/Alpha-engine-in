#!/usr/bin/env bash
# BTC Strategy Lab & Paper Trading (World Market Info, 6 Dec 2026) on the Lightsail box. Run as ubuntu; uses sudo.
#
#   bash deploy_lab.sh check         what runs: the engine container, its heartbeat, the backend's /api/wmi/lab
#   bash deploy_lab.sh verify        import probe + the full strategy and paper-broker self-test of the STAGED lab, in
#                                    throwaway containers (no network, nothing written, no restart)
#   bash deploy_lab.sh engine        verify, then (re)start the lab engine container - no backend restart
#   bash deploy_lab.sh engine-stop   stop and remove the engine container (its paper records stay in the database)
#   bash deploy_lab.sh backend       the lab's API into the RUNNING backend + ONE restart. Refused unless the owner said
#                                    "deploy now" (OWNER_SAID_DEPLOY_NOW=1) and refused in NSE hours (weekdays 09:00-15:45 IST)
#   bash deploy_lab.sh rollback DIR  put the backend's world_market.py back from DIR and restart (the lab's files stay,
#                                    unused: nothing imports them without the include)
#
# PAPER ONLY. The engine is its own container: the backend image, the module's code mounted READ-ONLY from the box tree,
# user nobody, a read-only root filesystem, no capabilities, 512 MB, and ONLY the World Market database URL in its
# environment - no exchange key, no broker or AI credential, no order code. It reads Delta Exchange India's PUBLIC
# websocket and REST data and writes only its own wmi_lab_* collections. The backend part is docker cp + an anchored
# insertion of a guarded include into the container's OWN routes/world_market.py (another session's edits there are
# kept), an import check in a throwaway container BEFORE the restart, /health and /api/wmi checks after it, an
# automatic rollback when the backend does not come back, and a read of the real-money desks 10 minutes later. It never
# switches a desk on or off. Logs: ~/wmi_deploy/.
set -euo pipefail

TREE=/home/ubuntu/alpha-engine
PKG=backend/app/services/world_market
LAB=$PKG/lab
ROUTE=backend/app/api/routes/world_market.py
LROUTE=backend/app/api/routes/world_market_lab.py
DEP=backend/research/world_market_info/deploy
BACK=alpha-engine-backend-1
WORKER=alpha-engine-wmi-worker
ENGINE=alpha-engine-wmi-lab
MONGO=alpha-engine-mongodb-1
NET=alpha-engine_default
IMG=alpha-engine-backend
LOGDIR=/home/ubuntu/wmi_deploy
mkdir -p "$LOGDIR"
TS=$(date -u +%Y%m%dT%H%M%SZ)
LOG="$LOGDIR/lab_${1:-check}_$TS.log"
log() { echo "$(TZ=Asia/Kolkata date '+%F %T IST') $*" | tee -a "$LOG"; }

# the same restrictions as the research worker; no network unless asked
SANDBOX=(--user 65534:65534 --read-only --tmpfs /tmp:size=16m --cap-drop ALL --security-opt no-new-privileges
         -e PYTHONDONTWRITEBYTECODE=1 -e OPENBLAS_NUM_THREADS=1 -w /app/backend --entrypoint python)

nse_hours() {    # weekdays 09:00-15:45 IST
  local dow hm
  dow=$(TZ=Asia/Kolkata date +%u)
  hm=$(TZ=Asia/Kolkata date +%H%M)
  [ "$dow" -le 5 ] && [ "$((10#$hm))" -ge 900 ] && [ "$((10#$hm))" -le 1545 ]
}

heartbeat() {    # the engine's own heartbeat document, read from the database container
  sudo docker exec $MONGO mongosh --quiet --eval '
    const e = db.getSiblingDB("alpha_engine_world_market").wmi_lab_engine.findOne({_id: "engine"});
    if (!e) { print("no heartbeat yet"); quit(); }
    const age = Math.round(Date.now() / 1000 - e.t);
    print(`heartbeat ${age} s ago; live_from ${e.live_from ? new Date(e.live_from * 1000).toISOString() : "not yet"}; ` +
          `data live ${e.health && e.health.live} ${e.health ? JSON.stringify(e.health.why) : ""}; price ${e.feed && e.feed.price}; ` +
          `strategies ${JSON.stringify(e.strategies && {total: e.strategies.total, verified: e.strategies.verified, active: e.strategies.active})}; ` +
          `desk equity ${e.desk && e.desk.equity}; paper_only ${e.paper_only}`);' 2>&1 | tee -a "$LOG"
}

check() {
  log "box clock: $(TZ=Asia/Kolkata date)"
  log "disk: $(df -h / | tail -1)"
  log "memory: $(free -m | sed -n 2p)"
  log "backend: $(sudo docker inspect -f '{{.State.Status}} started {{.State.StartedAt}}' $BACK)"
  log "engine: $(sudo docker inspect -f '{{.State.Status}} started {{.State.StartedAt}} restarts {{.RestartCount}}' $ENGINE 2>/dev/null || echo 'not created')"
  heartbeat
  log "staged: lab $(ls $TREE/$LAB/*.py 2>/dev/null | wc -l) files, route $(test -f $TREE/$LROUTE && echo yes || echo no)"
  log "backend include: x$(sudo docker exec $BACK grep -c world_market_lab /app/backend/app/api/routes/world_market.py || true)"
  log "/api/wmi/lab/overview on the backend: $(curl -s -o /dev/null -w '%{http_code}' --max-time 20 http://127.0.0.1:8000/api/wmi/lab/overview)"
}

verify() {
  for f in "$TREE/$LAB/engine.py" "$TREE/$LAB/strategies.py" "$TREE/$LROUTE" "$TREE/$DEP/lab_patch_route.py"; do
    [ -f "$f" ] || { log "missing $f: stage the lab's files first"; exit 1; }
  done
  log "probe: the image imports the lab as nobody, with no network and no environment but the database URL"
  sudo docker run --rm --network none --memory 512m "${SANDBOX[@]}" -e WMI_MONGO_URL=mongodb://mongodb:27017 \
    -v $TREE/$PKG:/app/backend/app/services/world_market:ro $IMG -c "
import sys
from app.services.world_market.lab import engine, strategies, broker, research, selftest, feed
bad = [m for m in sys.modules if m.startswith('app.') and not (m.startswith('app.services.world_market') or m in (
       'app', 'app.services'))]
assert not bad, bad
print('lab imports only its module:', len(strategies.CATALOG), 'strategies,', len(strategies.CATEGORIES), 'categories')
" 2>&1 | tee -a "$LOG"
  log "self-test: every strategy on synthetic markets (signals, look-ahead, exits) and the paper broker's arithmetic"
  if ! sudo docker run --rm --network none --memory 768m "${SANDBOX[@]}" \
      -v $TREE/$PKG:/app/backend/app/services/world_market:ro $IMG -m app.services.world_market.lab.engine --selftest \
      > "$LOGDIR/lab_selftest_$TS.json" 2>&1; then
    tail -40 "$LOGDIR/lab_selftest_$TS.json" | tee -a "$LOG"
    log "SELF-TEST FAILED: nothing started"
    exit 6
  fi
  python3 - "$LOGDIR/lab_selftest_$TS.json" <<'PY' | tee -a "$LOG"
import json, sys
txt = open(sys.argv[1]).read()
d = json.loads(txt[txt.index("{"):])
b = d["broker"]
print(f"self-test: {d['strategies']} strategies, {len(d['failed'])} failed; paper broker {sum(c['ok'] for c in b['checks'])}"
      f"/{len(b['checks'])} checks pass")
PY
}

engine() {
  verify
  sudo docker rm -f $ENGINE >/dev/null 2>&1 || true
  log "starting $ENGINE"
  sudo docker run -d --name $ENGINE --restart unless-stopped --network $NET "${SANDBOX[@]}" \
    --memory 512m --memory-swap 512m --cpus 1.0 --cpu-shares 256 --pids-limit 96 \
    --log-opt max-size=10m --log-opt max-file=3 \
    -e WMI_MONGO_URL=mongodb://mongodb:27017 -e PYTHONUNBUFFERED=1 \
    -v $TREE/$PKG:/app/backend/app/services/world_market:ro \
    $IMG -m app.services.world_market.lab.engine | tee -a "$LOG"
  log "waiting for the engine's heartbeat (it verifies the strategies, warms up on Delta India's candles, then trades)"
  local i
  for i in $(seq 1 40); do
    sleep 15
    if sudo docker exec $MONGO mongosh --quiet --eval 'const e = db.getSiblingDB("alpha_engine_world_market").wmi_lab_engine.findOne({_id: "engine"});
        quit(e && e.live_from && Date.now() / 1000 - e.t < 30 ? 0 : 1)' >/dev/null 2>&1; then break; fi
    [ "$(sudo docker inspect -f '{{.State.Running}}' $ENGINE)" = "true" ] || { log "ENGINE EXITED"; break; }
  done
  heartbeat
  sudo docker logs --tail 25 $ENGINE 2>&1 | tee -a "$LOG"
  sudo docker stats --no-stream $ENGINE $BACK 2>&1 | tee -a "$LOG"
}

engine_stop() {
  sudo docker rm -f $ENGINE 2>&1 | tee -a "$LOG"
  log "engine stopped; its records stay in alpha_engine_world_market.wmi_lab_*"
}

backend() {
  if [ "${OWNER_SAID_DEPLOY_NOW:-}" != "1" ]; then log "a backend restart needs the owner's 'deploy now': not restarting"; exit 3; fi
  if nse_hours; then log "NSE hours (weekdays 09:00-15:45 IST): not restarting"; exit 3; fi
  check
  if curl -s -o /dev/null -w '%{http_code}' --max-time 20 http://127.0.0.1:8000/api/wmi/lab/overview | grep -q '^200$'; then
    log "/api/wmi/lab already answers 200: nothing to do"; exit 0
  fi
  log "backend started: $(sudo docker inspect -f '{{.State.StartedAt}}' $BACK) (UTC)"
  local B="/home/ubuntu/backups/wmi_lab_backend_$TS"
  mkdir -p "$B"
  sudo docker cp $BACK:/app/backend/app/api/routes/world_market.py "$B/world_market.py.container"
  cp $TREE/$ROUTE "$B/world_market.py.tree"
  md5sum "$B"/world_market.py.* | tee -a "$LOG"
  if ! python3 $TREE/$DEP/lab_patch_route.py "$B/world_market.py.container" "$B/world_market.py.new"; then
    log "ANCHOR NOT FOUND in the container's world_market.py: aborting, nothing changed"; exit 4
  fi
  python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$B/world_market.py.new"
  diff "$B/world_market.py.container" "$B/world_market.py.new" | tee -a "$LOG" || true
  log "import check of the patched router in a throwaway container (auth stubbed, no network)"
  if ! sudo docker run --rm --network none --memory 384m "${SANDBOX[@]}" \
      -v $TREE/$PKG:/app/backend/app/services/world_market:ro \
      -v "$B/world_market.py.new":/app/backend/app/api/routes/world_market.py:ro \
      -v $TREE/$LROUTE:/app/backend/app/api/routes/world_market_lab.py:ro $IMG -c "
import sys, types
m = types.ModuleType('app.api.deps')
async def get_current_user():
    return {}
m.get_current_user = get_current_user
sys.modules['app.api.deps'] = m
import app.api.routes.world_market as r
paths = [getattr(x, 'path', '') for x in r.router.routes]
lab = [i for i, p in enumerate(paths) if p.startswith('/api/wmi/lab/')]
gen = [i for i, p in enumerate(paths) if p.startswith('/api/wmi/{asset}')]
assert len(lab) >= 15, ('lab routes', len(lab))
assert not gen or max(lab) < min(gen), 'a generic /api/wmi/{asset} route comes before the lab'
print('router routes:', len(paths), '- lab routes:', len(lab), '(before the generic ones)')
" 2>&1 | tee -a "$LOG"; then log "the router does not import: aborting, nothing changed"; exit 6; fi
  log "copying the lab into the running backend"
  sudo docker exec -u 0 $BACK mkdir -p /app/backend/app/services/world_market/lab
  sudo docker cp $TREE/$LAB/. $BACK:/app/backend/app/services/world_market/lab/
  sudo docker cp $TREE/$LROUTE $BACK:/app/backend/app/api/routes/world_market_lab.py
  sudo docker cp "$B/world_market.py.new" $BACK:/app/backend/app/api/routes/world_market.py
  # the tree too, so a later rebuild keeps the lab (anchored insert: another session's edits in the file stay)
  if python3 $TREE/$DEP/lab_patch_route.py $TREE/$ROUTE "$B/world_market.py.tree.new"; then cp "$B/world_market.py.tree.new" $TREE/$ROUTE; fi
  # the research worker steps aside during the restart (memory headroom); its jobs resume from their checkpoints.
  # The lab engine is its own container and keeps paper trading through the restart.
  local wk=0
  if [ "$(sudo docker inspect -f '{{.State.Running}}' $WORKER 2>/dev/null || true)" = "true" ]; then
    sudo docker stop -t 20 $WORKER >/dev/null && wk=1 && log "worker stopped for the restart"
  fi
  log "restarting the backend (ONE restart)"
  sudo docker restart $BACK >/dev/null
  local ok=0 i
  for i in $(seq 1 30); do
    sleep 10
    if curl -sf --max-time 10 http://127.0.0.1:8000/health >/dev/null; then ok=1; break; fi
  done
  if [ $ok -ne 1 ]; then
    log "BACKEND DID NOT COME BACK in 300 s: rolling back world_market.py and restarting"
    sudo docker cp "$B/world_market.py.container" $BACK:/app/backend/app/api/routes/world_market.py
    cp "$B/world_market.py.tree" $TREE/$ROUTE
    sudo docker restart $BACK >/dev/null
    [ $wk -eq 1 ] && sudo docker start $WORKER >/dev/null
    exit 5
  fi
  log "backend healthy after ~$((i * 10)) s; /api/wmi/lab/overview: $(curl -s -o /dev/null -w '%{http_code}' --max-time 30 http://127.0.0.1:8000/api/wmi/lab/overview); /api/wmi/BTC/overview: $(curl -s -o /dev/null -w '%{http_code}' --max-time 30 http://127.0.0.1:8000/api/wmi/BTC/overview)"
  [ $wk -eq 1 ] && sleep 60 && sudo docker start $WORKER >/dev/null && log "worker started again"
  sudo dmesg 2>/dev/null | grep -i "killed process" | tail -3 | tee -a "$LOG" || true
  sudo docker stats --no-stream $BACK $ENGINE 2>&1 | tee -a "$LOG"
  log "waiting 10 minutes, then reading the real-money desks (never switching them)"
  sleep 600
  for d in crypto gold; do
    log "desk $d: $(curl -s --max-time 30 http://127.0.0.1:8000/api/premium-paper/live/desk/$d | python3 -c 'import sys,json; d=json.load(sys.stdin); print({k: d.get(k) for k in ("mode","errors_in_row","switched_off","switched_off_why")})' 2>&1)"
  done
  log "tracebacks since the restart: $(sudo docker logs --since 12m $BACK 2>&1 | grep -c Traceback || true)"
  sudo dmesg 2>/dev/null | grep -i "killed process" | tail -3 | tee -a "$LOG" || true
  log "done; backup in $B (rollback: bash deploy_lab.sh rollback $B)"
}

rollback() {
  local B="${1:?backup dir}"
  [ -f "$B/world_market.py.container" ] || { log "no backup in $B"; exit 1; }
  sudo docker cp "$B/world_market.py.container" $BACK:/app/backend/app/api/routes/world_market.py
  [ -f "$B/world_market.py.tree" ] && cp "$B/world_market.py.tree" $TREE/$ROUTE
  sudo docker restart $BACK >/dev/null
  log "rolled back world_market.py from $B and restarted the backend"
}

case "${1:-check}" in
  check) check ;;
  verify) verify ;;
  engine) engine ;;
  engine-stop) engine_stop ;;
  backend) backend ;;
  rollback) rollback "${2:-}" ;;
  *) echo "usage: $0 check|verify|engine|engine-stop|backend|rollback DIR"; exit 1 ;;
esac
