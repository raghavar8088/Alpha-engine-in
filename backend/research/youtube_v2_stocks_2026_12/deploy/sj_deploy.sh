#!/usr/bin/env bash
# Version 2 batch 2 (list J, source youtube_v2) into the RUNNING premium-paper container: the list-J research files and
# the five patched desk files, no restart (every desk cycle is a fresh process, so the next one loads the new files), then
# the new accounts seeded at Rs 10 lakh (ledger.update_accounts, what main.py does at start-up). Guards, in order:
#   0. no other deploy running on the box;
#   1. the container's desk files are the ones the stage was patched from (md5 of each) - backup taken;
#   2. every new id is free on the desk (the strategy registry every study shares AND the accounts: one duplicate id
#      fails every desk cycle - 6 Dec 2026, HWP-01);
#   3. batch 1's trade counts on the live code (before);
#   4. the new files on a SHADOW tree inside the container (/tmp/v2b_shadow: every other study symlinked, list J and the
#      patched desk files copied, PREMIUM_REPO_ROOT pointed there): every batch-2 book must run on the desk's own data
#      with no error and batch 1's counts must not change - nothing live is touched until this passes;
#   5. copy live: research files, then settings.py first and catalog.py last (the new names are read with getattr, so a
#      cycle that starts mid-copy sees either no batch-2 account or all of it);
#   6. the same test on the live files - on a failure the backup is restored;
#   7. seed the accounts.
#   bash sj_deploy.sh go <stage dir> <expected batch-2 count>   (stage: base/*.md5, desk/*.py, research/*.py, ids.txt,
#                                                                 sj_box_test.py; LF)
#   bash sj_deploy.sh rehearse <stage dir> <expected>   (steps 0-4 only: nothing live is touched)
#   bash sj_deploy.sh rollback <stamp>
set -euo pipefail
CT=alpha-engine-premium-paper-1
APP=/app/premium-paper-service
RR=/app/backend/research
RS=$RR/youtube_v2_stocks_2026_12
SH=/tmp/v2b_shadow
DESK="settings.py research.py segments.py cycle.py catalog.py"

counts() { grep '^COUNTS1 ' "$1" | head -1 | cut -c9-; }

case "${1:-}" in
go|rehearse)
  STAGE=$2
  EXPECT=$3
  STAMP=$(date -u +%Y%m%dT%H%M%SZ)
  BK=~/backups/premium-paper-$STAMP-v2b
  TZ=Asia/Kolkata date
  if ps -eo cmd | grep -E "deploy_|docker cp" | grep -v grep | grep -v sj_deploy.sh; then
    echo "STOP: another deploy is running"; exit 9
  fi
  echo "== 1. backup + the container's desk files"
  mkdir -p "$BK/container"
  for f in $DESK test_yc6.py; do docker cp "$CT:$APP/$f" "$BK/container/$f"; done
  for f in $DESK; do
    got=$(md5sum < "$BK/container/$f" | cut -c1-32)
    want=$(cat "$STAGE/base/$f.md5")
    if [ "$got" != "$want" ]; then echo "STOP: container $f is $got, the stage was patched from $want (someone changed it)"; exit 3; fi
  done
  echo "backup $BK (desk files verified)"
  echo "== 2. the new ids are free on the desk"
  docker exec -i -w "$APP" "$CT" python - > "$BK/box_ids.txt" <<'PY'
import research, catalog as C
from research import YCS
print("\n".join(sorted(set(YCS.STRATEGIES) | {a.id for a in C.ACCOUNTS})))
PY
  taken=$(grep -Fxf "$STAGE/ids.txt" "$BK/box_ids.txt" || true)
  if [ -n "$taken" ]; then echo "STOP: ids already on the desk: $taken"; exit 4; fi
  echo "$(wc -l < "$STAGE/ids.txt") new ids, all free ($(wc -l < "$BK/box_ids.txt") ids on the desk)"
  echo "== 3. batch 1 on the live code (before)"
  docker cp "$STAGE/sj_box_test.py" "$CT:/tmp/sj_box_test.py"
  docker exec -w "$APP" "$CT" timeout 1800 python /tmp/sj_box_test.py > "$BK/before.log" 2>&1 || { tail -5 "$BK/before.log"; echo "STOP: the before test failed - nothing changed"; exit 5; }
  grep -E '^batch' "$BK/before.log" || true
  echo "== 4. shadow tree (nothing live touched)"
  docker exec "$CT" sh -c "set -e; rm -rf $SH; mkdir -p $SH/backend/research $SH/svc
    for d in $RR/*; do ln -s \$d $SH/backend/research/; done
    rm -f $SH/backend/research/youtube_v2_stocks_2026_12; mkdir $SH/backend/research/youtube_v2_stocks_2026_12
    ln -s /app/backend/app $SH/backend/app
    for f in $APP/*; do [ \"\$(basename \$f)\" = __pycache__ ] || ln -s \$f $SH/svc/; done"
  for f in "$STAGE"/research/*.py; do docker cp "$f" "$CT:$SH/backend/research/youtube_v2_stocks_2026_12/$(basename "$f")"; done
  for f in $DESK test_yc6.py test_yc6b.py; do
    if [ -f "$STAGE/desk/$f" ]; then docker exec "$CT" rm -f "$SH/svc/$f"; docker cp "$STAGE/desk/$f" "$CT:$SH/svc/$f"; fi
  done
  docker exec -w "$SH/svc" -e PREMIUM_REPO_ROOT="$SH" -e SVC="$SH/svc" -e PYTHONDONTWRITEBYTECODE=1 "$CT" timeout 1800 python /tmp/sj_box_test.py "$EXPECT" > "$BK/shadow.log" 2>&1 || true
  grep -E '^batch|ERROR' "$BK/shadow.log" | head -20 || true
  if ! grep -q "B2_BOX_TEST OK" "$BK/shadow.log" || [ "$(counts "$BK/before.log")" != "$(counts "$BK/shadow.log")" ]; then
    docker exec "$CT" rm -rf "$SH"; echo "STOP: the shadow test failed (or batch 1 changed) - nothing live changed"; exit 6
  fi
  docker exec "$CT" rm -rf "$SH"
  echo "shadow ok: batch 2 runs, batch 1 unchanged"
  if [ "$1" = rehearse ]; then docker exec "$CT" rm -f /tmp/sj_box_test.py; echo "REHEARSAL DONE: nothing live was changed (backup $BK is only a copy)"; exit 0; fi
  echo "== 5. into the container"
  docker exec "$CT" mkdir -p "$RS"
  for f in "$STAGE"/research/*.py; do docker cp "$f" "$CT:$RS/$(basename "$f")"; done
  for f in $DESK; do docker cp "$STAGE/desk/$f" "$CT:$APP/$f"; done
  for f in test_yc6.py test_yc6b.py; do [ -f "$STAGE/desk/$f" ] && docker cp "$STAGE/desk/$f" "$CT:$APP/$f"; done
  echo "== 6. the live files"
  docker exec -w "$APP" "$CT" timeout 1800 python /tmp/sj_box_test.py "$EXPECT" > "$BK/after.log" 2>&1 || true
  grep -E '^batch|ERROR' "$BK/after.log" | head -20 || true
  if ! grep -q "B2_BOX_TEST OK" "$BK/after.log" || [ "$(counts "$BK/before.log")" != "$(counts "$BK/after.log")" ]; then
    echo "AFTER TEST FAILED: restoring the backup"
    for f in $DESK test_yc6.py; do docker cp "$BK/container/$f" "$CT:$APP/$f"; done
    exit 7
  fi
  echo "== 7. seed the accounts"
  docker exec -i -w "$APP" "$CT" python - <<'PY'
import research, ledger as L, catalog as C
db = L.database()
ids = sorted(C.YC6B_IDS)
L.update_accounts(db, ids)
print("seeded", db.premium_accounts.count_documents({"_id": {"$in": ids}}), "of", len(ids))
db.client.close()
PY
  echo "$STAMP" > ~/V2B_LAST_STAMP
  cat > ~/V2B_IN_PREMIUM_PAPER.txt <<EOF
Version 2 batch 2 (list J, the owner's 100-channel Indian stock-intraday list): $EXPECT books under source youtube_v2,
catalog.YC6B_IDS, settings.YC6B_START_T, research files in $RS. Put into the RUNNING container by docker cp at $STAMP
(no restart; shadow-tested; accounts seeded). The box tree (~/alpha-engine) was not changed: a rebuild of the
premium-paper image from origin/main (which carries the same desk files, research package and Dockerfile.premium COPY
line) brings them in; a rebuild from an older tree drops them. Rollback: bash sj_deploy.sh rollback $STAMP
EOF
  docker exec "$CT" rm -f /tmp/sj_box_test.py
  TZ=Asia/Kolkata date
  echo "done; rollback: bash $0 rollback $STAMP"
  ;;
rollback)
  BK=~/backups/premium-paper-$2-v2b
  for f in $DESK test_yc6.py; do docker cp "$BK/container/$f" "$CT:$APP/$f"; done
  echo "rolled back the desk files to $BK (the list-J research files stay in the container, unused; their accounts stay"
  echo "in the database with no new trades)"
  ;;
*) echo "usage: $0 go|rehearse <stage> <expected> | rollback <stamp>"; exit 2 ;;
esac
