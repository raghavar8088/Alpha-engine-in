"""The job itself (live20.run) on recorded sessions, as cron would have started it: a pretended clock, the indices' minutes and the recorded option quotes only up to that clock.
usage: python trial20.py <first day> <last day> <minutes between runs> <folder for the results> [first minute, last minute of the runs on every day]
R25_OUT must be a new folder; TRIAL_CHAINS: a folder with pickled sessions (<day>.pkl) in place of the recorder's files; only one run a day after the close with "601 600". Writes result_<day>_<hhmm>.json for every run and says if anything changed after it was made."""
import json
import os
import pickle
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

a, b, step, to = sys.argv[1], sys.argv[2], int(sys.argv[3]), Path(sys.argv[4])
lo, hi = (int(sys.argv[5]), int(sys.argv[6])) if len(sys.argv) > 6 else (4, 400)
os.environ["R25_START"] = a
to.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np

import live20 as J

import feeds as F
import ze_opt as O

NOW, CHAINS, SEED = [None], {}, J.E.History


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return NOW[0] if tz is None else NOW[0].astimezone(tz)


def index(_F, name, since, _live, _now, real=J.index, full={}):
    """the stored minutes up to the pretended clock; read once"""
    if name not in full:
        full[name] = real(F, name, datetime.fromisoformat(a).date() - timedelta(days=J.BACK), {}, NOW[0])
    today, m, out = NOW[0].date().isoformat(), (NOW[0].hour - 9) * 60 + NOW[0].minute - 15, {}
    for d, x in full[name].items():
        if d <= today:
            out[d] = x.copy()
    if today in out:
        out[today][max(m, 0):] = np.nan
        if os.getenv("TRIAL_NOINDEX") and os.environ["TRIAL_NOINDEX"][:4] <= f"{NOW[0]:%H%M}" < os.environ["TRIAL_NOINDEX"][5:]:          # "1000-1012": the feed does not answer
            del out[today]
    return out


def chain(path, real=O.load_day):
    d = path.name[:10]
    if d not in CHAINS:
        CHAINS.clear()
        CHAINS[d] = SimpleNamespace(**pickle.loads(path.read_bytes())) if path.suffix == ".pkl" else real(path)
    c, n = CHAINS[d], int(np.searchsorted(CHAINS[d].t, NOW[0].timestamp(), "right"))
    return SimpleNamespace(date=c.date, t=c.t[:n], spot=c.spot[:n], vix=c.vix[:n], exp=c.exp, q={k: v[:n] for k, v in c.q.items()}) if n else None


J.datetime, J.index, O.load_day, F.today_bars, J.E.History = Clock, index, chain, lambda group: {}, lambda before=None, seed=None: SEED(before or a, seed or (Path(os.environ["TRIAL_SEED"]) if os.getenv("TRIAL_SEED") else None))
if os.getenv("TRIAL_FAIL"):                                      # "R2500-14:1100-1300": this strategy breaks between these times
    who, span = os.environ["TRIAL_FAIL"].split(":")
    real_trades = J.E.trades_of

    def breaks(v, *w, **k):
        if v.id == who and span[:4] <= f"{NOW[0]:%H%M}" < span[5:]:
            raise ValueError("made to fail by the trial")
        return real_trades(v, *w, **k)

    J.E.trades_of = breaks
if os.getenv("TRIAL_CHAINS"):
    J.recorded = lambda _O: {p.name[:10]: p for p in Path(os.environ["TRIAL_CHAINS"]).glob("*.pkl")}
J.logging.basicConfig(level=J.logging.WARNING)
d, n, longest, t0, before, bad = datetime.fromisoformat(a + "T00:00:00+05:30"), 0, 0.0, time.time(), {}, 0
FILES = J.recorded(O)
while d.date().isoformat() <= b:
    if d.date().isoformat() in FILES:
        for m in [*range(lo, hi, step), 600]:
            t = d.replace(hour=9, minute=15) + timedelta(minutes=m, seconds=8)
            NOW[0], q = Clock.fromtimestamp(t.timestamp(), t.tzinfo), time.time()
            r, q = J.run(), time.time() - q
            longest, n = max(longest, q), n + 1
            res = json.loads((J.OUT / "result.json").read_text(encoding="utf-8"))
            shutil.copy(J.OUT / "result.json", to / f"result_{t.date().isoformat()}_{t:%H%M}.json")
            now = {x["_id"]: x for w in res["accounts"].values() for x in w["docs"]}
            for k, y in before.items():
                if y["date"] not in res["days"]:                 # result.json repeats only the last finished days
                    continue
                z = now.get(k)
                if z is None or any(y[g] != z[g] for g in ("entry_t", "entry", "fixed_qty") + (() if y["open"] else ("exit_t", "exit", "reason", "r_net", "open"))):
                    bad += 1
                    print("CHANGED", t, k)
            before, e = now, [(i, w["error"]) for i, w in res["accounts"].items() if w["error"]]
            if r or e:
                print("PROBLEM", t, r, e[:3], json.loads((J.OUT / "error.json").read_text()) if r else "")
    d += timedelta(days=1)
net = sum(x["net"] for x in before.values())
print(f"{n} runs, longest {longest:.1f}s, {len(before)} trades, {J.inr(net)}, changed after they were made: {bad}; result to {res['day']} {res['clock']}, finished {res['final']}, days {res['days']} [{time.time() - t0:.0f}s]")
