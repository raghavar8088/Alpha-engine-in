"""What the page will say about the two accounts, without running a whole cycle: segments.refresh on an empty in-memory desk, then their states at chosen moments.
    python -I check_status_gold_originals.py <wired service folder> [start]        needs mongomock; a few seconds; nothing here touches the real desk"""
import os, sys, tempfile, types
from datetime import datetime, timezone
from pathlib import Path
S = Path(sys.argv[1]).resolve(); os.environ.update(PREMIUM_DATA_DIR=tempfile.mkdtemp(prefix='premium_gor_')); os.environ.setdefault('PREMIUM_REPO_ROOT', str(S.parent))
if len(sys.argv) > 2: os.environ['PREMIUM_G56C_START'] = sys.argv[2]
sys.path.insert(0, str(S)); sys.modules.setdefault('resource', types.SimpleNamespace(RUSAGE_SELF=0, getrusage=lambda _w: types.SimpleNamespace(ru_maxrss=0)))
import mongomock
import catalog as C, segments as SG, settings as ST
ok = True
def check(n, c, d=''):
    global ok; ok = ok and bool(c); print('ok  ' if c else 'FAIL', n, d)
db = mongomock.MongoClient().db; db.premium_meta.insert_one({'_id': 'status', 'groups': {}})
SG._refresh(db, 'global', {'errors': {}}); st = db.premium_meta.find_one({'_id': 'status'}); books = st['books']; mine = sorted(C.G56C_IDS)
check('every account of the desk has its rows', set(books) == {a.id for a in C.ACCOUNTS} and all(len(books[a.id]) == len(a.books) for a in C.ACCOUNTS), len(books))
check('every book is counted once', sum(v['books'] for v in st['segments'].values()) == sum(len(a.books) for a in C.ACCOUNTS))
check('gold counts the new ones', st['segments']['gold']['books'] == sum(1 for a in C.ACCOUNTS for mk, _ in a.books if SG.SEGMENT.get(mk) == 'gold') and all(books[i][0]['segment'] == 'gold' for i in mine), st['segments']['gold']['books'])
at = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)          # noqa: E731
def state(i, now, feed):
    return SG._book_state(C.BY_ID[i], 'XAUTUSD', f'{i}|XAUTUSD', {'open': 0, 'open_since': None}, {'state': feed, 'reason': 'r', 'short': 's', 'last_t': now.timestamp() - 90}, {}, {}, {}, now)
t0 = ST.G56C_START_T
for i in mine:
    a, b, c = state(i, datetime.fromtimestamp(t0 - 600, timezone.utc), 'live'), state(i, datetime.fromtimestamp(t0 + 600, timezone.utc), 'live'), state(i, at('2027-01-02T12:00'), 'closed')
    check(f'{i}: waits before its start, lives after it, and on a Saturday', a[0] == 'waiting' and b[0] in ('live', 'armed') and c[0] in ('live', 'armed'), (a, b, c))
old = [a for a in C.ACCOUNTS if a.source == C.G56 and a.id not in C.G56C_IDS]
check('no older account of the gold studies waits', all(books[a.id][0]['state'] != 'waiting' for a in old), len(old))
print('ALL OK' if ok else 'SOMETHING FAILED'); sys.exit(0 if ok else 1)
