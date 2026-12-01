#!/usr/bin/env bash
# Version 2 (source youtube_v2) into the RUNNING premium-paper container: the four strategy files and the six patched
# desk files, after proving the container's desk files are the ones the patch was made from. Backup + rollback.
#   bash deploy_v2.sh go <stage dir>          (the stage holds desk/*.py and research/*.py, LF, from the commit)
#   bash deploy_v2.sh rollback <stamp>
set -euo pipefail
CT=alpha-engine-premium-paper-1
APP=/app/premium-paper-service
RS=/app/backend/research/youtube_v2_2026_11
DESK="catalog.py cycle.py settings.py segments.py runner.py research.py"
# md5 of each desk file as origin had it before the Version 2 patch (origin 2a8ab092 = the container on 1 Dec 2026)
declare -A WANT=([catalog.py]=27c4d581cd1e9d28b34d749f7497af34 [cycle.py]=57e7b1c9aa411d0648a4949d2942146d
  [settings.py]=8c4933f2ad7b3dc9bfc945c566f80b8b [segments.py]=8d24ab47c755b640b32dcb63bf045a39
  [runner.py]=1474720d4d0d76ab0a05b57555390b5e [research.py]=01b291d598e87f2c1d7992d84fdfeb24)

case "${1:-}" in
go)
  STAGE=$2
  STAMP=$(date -u +%Y%m%dT%H%M%SZ)
  BK=~/backups/premium-paper-$STAMP-v2
  mkdir -p "$BK/container"
  for f in $DESK; do
    docker cp "$CT:$APP/$f" "$BK/container/$f"
    got=$(md5sum < "$BK/container/$f" | cut -c1-32)
    if [ "$got" != "${WANT[$f]}" ]; then echo "STOP: container $f is $got, expected ${WANT[$f]} (someone changed it)"; exit 3; fi
  done
  echo "backup $BK (desk files verified)"
  docker exec "$CT" mkdir -p "$RS"
  for f in "$STAGE"/research/*.py; do docker cp "$f" "$CT:$RS/$(basename "$f")"; done
  for f in $DESK; do docker cp "$STAGE/desk/$f" "$CT:$APP/$f"; done
  if ! docker exec -w "$APP" "$CT" python -c "import research, catalog, cycle, segments, runner; n=sum(a.source=='youtube_v2' for a in catalog.ACCOUNTS); print('youtube_v2 accounts', n); assert n == 36"; then
    echo "IMPORT CHECK FAILED: restoring the backup"
    for f in $DESK; do docker cp "$BK/container/$f" "$CT:$APP/$f"; done
    exit 4
  fi
  docker restart "$CT" >/dev/null
  echo "$STAMP" > ~/V2_LAST_STAMP
  echo "restarted $CT at $(date -u +%H:%M:%SZ); rollback: bash $0 rollback $STAMP"
  ;;
rollback)
  BK=~/backups/premium-paper-$2-v2
  for f in $DESK; do docker cp "$BK/container/$f" "$CT:$APP/$f"; done
  docker restart "$CT" >/dev/null
  echo "rolled back to $BK (the youtube_v2 research files stay in the container, unused)"
  ;;
*) echo "usage: $0 go <stage> | rollback <stamp>"; exit 2 ;;
esac
