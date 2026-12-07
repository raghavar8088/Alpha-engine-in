#!/usr/bin/env bash
# Version 2 list G (+ the list-J books coded after list J's release; catalog.YC6G_IDS, source youtube_v2) into the RUNNING
# premium-paper container: both packages' research files and the patched desk files, no restart (every desk cycle is a
# fresh process, so the next one loads the new files), then the new accounts seeded at Rs 10 lakh. Guards, in order:
#   0. no other deploy running on the box;
#   1. the container's desk files are the ones the stage was patched from (md5 of each) - backup taken;
#   2. every new id is free on the desk (the shared strategy registry AND the accounts);
#   3. batch 1 (COUNTS1) and list J's live books (COUNTS2) on the live code (before);
#   4. the new files on a SHADOW tree inside the container (/tmp/v2g_shadow; every other study symlinked, both packages and
#      the patched desk files copied, PREMIUM_REPO_ROOT pointed there): every list-G book must run on the desk's own data
#      with no error, and COUNTS1 and COUNTS2 must not change - nothing live is touched until this passes;
#   5. copy live: research files, then settings.py first and catalog.py last;
#   6. the same test on the live files - on a failure the desk files are restored;
#   7. seed the accounts.
#   bash sg_deploy.sh go|rehearse <stage dir> <expected YC6G count>      bash sg_deploy.sh rollback <stamp>
set -euo pipefail
CT=alpha-engine-premium-paper-1
APP=/app/premium-paper-service
RR=/app/backend/research
RSJ=$RR/youtube_v2_stocks_2026_12
RSG=$RR/youtube_v2_g_2026_12
SH=/tmp/v2g_shadow
DESK="settings.py research.py segments.py cycle.py catalog.py"
TESTS="test_yc6.py test_yc6b.py"

counts() { grep "^$2 " "$1" | head -1 | cut -c9-; }
# a top-up (stage keep3.txt not empty): the list-G books already deployed must not change either
same3() { [ ! -s "$STAGE/keep3.txt" ] || [ "$(counts "$BK/before.log" COUNTS3)" = "$(counts "$1" COUNTS3)" ]; }

case "${1:-}" in
go|rehearse)
  STAGE=$2
  EXPECT=$3
  STAMP=$(date -u +%Y%m%dT%H%M%SZ)
  BK=~/backups/premium-paper-$STAMP-v2g
  TZ=Asia/Kolkata date
  if ps -eo cmd | grep -E "deploy_|docker cp|sj_deploy" | grep -v grep | grep -v sg_deploy.sh; then
    echo "STOP: another deploy is running"; exit 9
  fi
  echo "== 1. backup + the container's desk files"
  mkdir -p "$BK/container"
  for f in $DESK $TESTS; do docker cp "$CT:$APP/$f" "$BK/container/$f"; done
  for f in $DESK $TESTS; do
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
  if [ -n "$taken" ]; then echo "STOP: ids already on the desk (registry or accounts): $taken"; exit 4; fi
  echo "$(wc -l < "$STAGE/ids.txt") new ids, all free ($(wc -l < "$BK/box_ids.txt") ids on the desk)"
  echo "== 3. batch 1 and list J on the live code (before)"
  docker cp "$STAGE/sg_box_test.py" "$CT:/tmp/sg_box_test.py"
  docker cp "$STAGE/keep3.txt" "$CT:/tmp/keep3.txt"
  docker exec -w "$APP" -e KEEP3=/tmp/keep3.txt "$CT" timeout 2400 python /tmp/sg_box_test.py > "$BK/before.log" 2>&1 || { tail -5 "$BK/before.log"; echo "STOP: the before test failed - nothing changed"; exit 5; }
  grep -E '^batch' "$BK/before.log" || true
  echo "== 4. shadow tree (nothing live touched)"
  docker exec "$CT" sh -c "set -e; rm -rf $SH; mkdir -p $SH/backend/research $SH/svc
    for d in $RR/*; do ln -s \$d $SH/backend/research/; done
    for p in youtube_v2_stocks_2026_12 youtube_v2_g_2026_12; do rm -f $SH/backend/research/\$p; mkdir $SH/backend/research/\$p; done
    ln -s /app/backend/app $SH/backend/app
    for f in $APP/*; do [ \"\$(basename \$f)\" = __pycache__ ] || ln -s \$f $SH/svc/; done"
  for f in "$STAGE"/research_j/*.py; do docker cp "$f" "$CT:$SH/backend/research/youtube_v2_stocks_2026_12/$(basename "$f")"; done
  for f in "$STAGE"/research_g/*.py; do docker cp "$f" "$CT:$SH/backend/research/youtube_v2_g_2026_12/$(basename "$f")"; done
  for f in $DESK $TESTS; do docker exec "$CT" rm -f "$SH/svc/$f"; docker cp "$STAGE/desk/$f" "$CT:$SH/svc/$f"; done
  docker exec -w "$SH/svc" -e PREMIUM_REPO_ROOT="$SH" -e SVC="$SH/svc" -e PYTHONDONTWRITEBYTECODE=1 -e KEEP3=/tmp/keep3.txt "$CT" timeout 2400 python /tmp/sg_box_test.py "$EXPECT" > "$BK/shadow.log" 2>&1 || true
  grep -E '^batch|ERROR' "$BK/shadow.log" | head -30 || true
  if ! grep -q "B3_BOX_TEST OK" "$BK/shadow.log" || [ "$(counts "$BK/before.log" COUNTS1)" != "$(counts "$BK/shadow.log" COUNTS1)" ] \
     || [ "$(counts "$BK/before.log" COUNTS2)" != "$(counts "$BK/shadow.log" COUNTS2)" ] || ! same3 "$BK/shadow.log"; then
    docker exec "$CT" rm -rf "$SH"; echo "STOP: the shadow test failed (or batch 1 / list J / a deployed list-G book changed) - nothing live changed"; exit 6
  fi
  docker exec "$CT" rm -rf "$SH"
  echo "shadow ok: list G runs, batch 1 and list J unchanged"
  if [ "$1" = rehearse ]; then docker exec "$CT" rm -f /tmp/sg_box_test.py /tmp/keep3.txt; echo "REHEARSAL DONE: nothing live was changed (backup $BK is only a copy)"; exit 0; fi
  echo "== 5. into the container"
  docker exec "$CT" mkdir -p "$RSG"
  for f in "$STAGE"/research_j/*.py; do docker cp "$f" "$CT:$RSJ/$(basename "$f")"; done
  for f in "$STAGE"/research_g/*.py; do docker cp "$f" "$CT:$RSG/$(basename "$f")"; done
  for f in $DESK $TESTS; do docker cp "$STAGE/desk/$f" "$CT:$APP/$f"; done
  echo "== 6. the live files"
  docker exec -w "$APP" -e KEEP3=/tmp/keep3.txt "$CT" timeout 2400 python /tmp/sg_box_test.py "$EXPECT" > "$BK/after.log" 2>&1 || true
  grep -E '^batch|ERROR' "$BK/after.log" | head -30 || true
  if ! grep -q "B3_BOX_TEST OK" "$BK/after.log" || [ "$(counts "$BK/before.log" COUNTS1)" != "$(counts "$BK/after.log" COUNTS1)" ] \
     || [ "$(counts "$BK/before.log" COUNTS2)" != "$(counts "$BK/after.log" COUNTS2)" ] || ! same3 "$BK/after.log"; then
    echo "AFTER TEST FAILED: restoring the desk files"
    for f in $DESK $TESTS; do docker cp "$BK/container/$f" "$CT:$APP/$f"; done
    exit 7
  fi
  echo "== 7. seed the accounts"
  docker exec -i -w "$APP" "$CT" python - <<'PY'
import research, ledger as L, catalog as C
db = L.database()
ids = sorted(C.YC6G_IDS)
L.update_accounts(db, ids)
print("seeded", db.premium_accounts.count_documents({"_id": {"$in": ids}}), "of", len(ids))
db.client.close()
PY
  echo "$STAMP" > ~/V2G_LAST_STAMP
  cat > ~/V2G_IN_PREMIUM_PAPER.txt <<EOF
Version 2 list G (+ the list-J books coded after list J's release): $EXPECT books under source youtube_v2, catalog.YC6G_IDS,
settings.YC6G_START_T, research files in $RSG (and list J's in $RSJ). Put into the RUNNING container by docker cp at $STAMP
(no restart; shadow-tested; batch 1 and list J's live books unchanged; accounts seeded). The box tree (~/alpha-engine) was
not changed: a rebuild of the premium-paper image from origin/main brings them in. Rollback: bash sg_deploy.sh rollback $STAMP
EOF
  docker exec "$CT" rm -f /tmp/sg_box_test.py /tmp/keep3.txt
  TZ=Asia/Kolkata date
  echo "done; rollback: bash $0 rollback $STAMP"
  ;;
rollback)
  BK=~/backups/premium-paper-$2-v2g
  for f in $DESK $TESTS; do docker cp "$BK/container/$f" "$CT:$APP/$f"; done
  echo "rolled back the desk files to $BK (the research files stay in the container, unused; the list-G accounts stay in"
  echo "the database with no new trades)"
  ;;
*) echo "usage: $0 go|rehearse <stage> <expected> | rollback <stamp>"; exit 2 ;;
esac
