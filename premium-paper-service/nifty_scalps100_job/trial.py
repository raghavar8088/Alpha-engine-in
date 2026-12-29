"""The job itself (live.run) on recorded sessions, as cron would have started it: a pretended clock, the session's NIFTY minutes only up to that clock, the recorded chain cut by the job as on a live day.
usage: python trial.py <first day> <last day> <minutes between runs> <folder for the results> [hhmm hhmm: only these hours on the first day]     NS100_OUT must be a new folder. Writes result_<day>_<hhmm>.json."""
import json, os, shutil, sys, time
from datetime import datetime, timedelta
from pathlib import Path
a, b, step, to = sys.argv[1], sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]); os.environ["NS100_START"] = a; to.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import live as L
sys.path[:0] = []
import feeds as F
from nscalp import run as RUN
NOW = [None]
class Clock(datetime):
    @classmethod
    def now(cls, tz=None): return NOW[0] if tz is None else NOW[0].astimezone(tz)
L.datetime = Clock; F.today_bars = lambda group: {}; real = RUN.live_row
def cut_row(mins, day):
    row = real(mins, day); n = NOW[0]
    if day == n.date().isoformat(): row[max((n.hour - 9) * 60 + n.minute - 15, 0):] = np.nan
    return row
RUN.live_row = cut_row; F_index = F.index_market; F.index_market = lambda name, since, rows, now: F_index(name, since, None, now); L.logging.basicConfig(level=L.logging.WARNING)
d = datetime.fromisoformat(a + "T00:00:00+05:30"); n = 0; longest = 0; t0 = time.time(); before = {}; bad = 0
while d.date().isoformat() <= b:
    if d.weekday() < 5:
        for m in list(range(3, 400, step)) + [600]:
            t = d.replace(hour=9, minute=15) + timedelta(minutes=m, seconds=5); NOW[0] = Clock.fromtimestamp(t.timestamp(), t.tzinfo); q = time.time(); r = L.run(); q = time.time() - q; longest = max(longest, q); n += 1
            res = json.loads((L.OUT / "result.json").read_text(encoding="utf-8")); shutil.copy(L.OUT / "result.json", to / f"result_{t.date().isoformat()}_{t:%H%M}.json"); docs = {x["_id"]: x for w in res["accounts"].values() for x in w["docs"]}
            for k, y in before.items():
                z = docs.get(k)
                if z is None or any(y[g] != z[g] for g in ("entry_t", "entry") + (() if y["open"] else ("exit_t", "exit", "reason", "r_net", "open"))): bad += 1; print("CHANGED", t, k) if bad < 9 else None
            before = docs; e = [i for i, w in res["accounts"].items() if w["error"]]
            if r or e: print("PROBLEM", t, r, e[:3])
    d += timedelta(days=1)
print(f"{n} runs, longest {longest:.1f}s, {len(before)} lines at the end, changed after they were made: {bad}; result to {res['day']} {res['clock']}, finished {res['final']}, days {res['days']} [{time.time() - t0:.0f}s]")
