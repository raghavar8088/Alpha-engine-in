"""Paper trading of the optimised versions of the NIFTY option-buying strategies from new YouTube videos: ten of each of the 300 accounts NB-001 .. NB-300,
3,000 accounts of Rs 10 lakh, from Monday 28 Dec 2026, 09:15 IST (the owner's order of 27 Dec: "for each original create 10 optimised versions, then push all
of them to the paper trading"). Paper only: it reads recorded prices and writes its own records; nothing here can reach a broker.

A version plays its original's rule with other settings (versions.json, fixed on 27 Dec 2026 and never changed since). Everything else is the desk's own
engine, the package yt200 that plays the originals: the same signals, the same recorded quotes, bought at the ask and sold at the bid, Angel One's charges,
an order the job came more than 20 minutes too late for is not taken. A minute is never looked at twice.

It runs beside the desk, in a small container of its own with limits, so neither the desk nor the real-money desks ever wait for it. Its trades are in
OUT/trades.sqlite, where each version stands is in OUT/nb/state.json. The page gets them through what the backend already serves:
  premium_trades "NBV|now"          today's trades and the newest figures, one packed text (some tens of KB), after every run
  premium_trades "NBV|hist"         every finished day of every version, written once a day
  premium_trades "NBV|NB-001" ...   the finished trades of an original's ten versions, written once a day
These documents are not trades: size 0, "not taken", an account and a market nobody has, so no total, board or real-money desk can count or copy them.

usage: python nbv_live.py            one run (ends at once when there is nothing new)
       python nbv_live.py final      the evening run: also writes the finished day's files
       python nbv_live.py status     what is recorded now"""
from __future__ import annotations

import collections
import json
import logging
import os
import resource
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
OUT = Path(os.getenv("NBV_OUT", "/out"))
APP = os.getenv("NBV_APP", "/kit/app/premium-paper-service")
sys.path[:0] = [str(HERE), APP, str(Path(APP).parent / "shared")]                # this folder's yt200 first: the job's own copy of the engine

import feeds as F  # noqa: E402
import settings as ST  # noqa: E402
import ze_opt as O  # noqa: E402
from nbv_pack import columns, pack, trades  # noqa: E402
from research import II  # noqa: E402
from yt200 import book as B, kit, run as RUN  # noqa: E402

log = logging.getLogger("nbv")
MARKET, IST, BUDGET_S = "NIFTY_OPT", ST.IST, float(os.getenv("NBV_BUDGET", "200"))
DOC = json.loads((HERE / "versions.json").read_text(encoding="utf-8"))
ROWS = DOC["rows"]                                       # [account, the original's account, its strategy, {what is changed}]
IDS = [r[0] for r in ROWS]
AT = {a: i for i, a in enumerate(IDS)}


# ------------------------------------------------------------------------------------------------------ the versions as strategies of the engine
class Signals:
    """a strategy's signals, worked out once a run for all its versions that leave its own numbers alone (or change them the same way)"""

    def __init__(self): self.got = {}

    def of(self, S):
        def signals(D, Q):
            k = (S.ID, D.d, D.cut, json.dumps(Q, sort_keys=True, default=str))
            if k not in self.got: self.got[k] = S.signals(D, Q)
            return self.got[k]
        return signals


def _value(v): return tuple(v) if isinstance(v, list) else v


def with_versions(load, shared):
    """run.strategies() with the versions added"""
    def strategies():
        reg, bad = load(); out = {}
        for acct, _of, sid, over in ROWS:
            S = reg.get(sid)
            if S is None: continue
            out[acct] = kit.Strat(acct, S.NAME, S.KIND, {**S.P, **{k: _value(v) for k, v in over.items()}}, shared.of(S), S.NOTES, S.SRC, S.manage, S.FILLED)
        return out, bad
    return strategies


# ------------------------------------------------------------------------------------------------------ the ledger
class Ledger:
    """the versions' trades: a finished one is sealed and never written again (what ledger.persist does on the desk)"""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True); self.c = sqlite3.connect(path, timeout=30, isolation_level=None)
        self.c.executescript("pragma journal_mode=wal; pragma synchronous=normal; create table if not exists t(id text primary key, acct text, day text, sealed int, doc text); "
                             "create index if not exists a on t(acct, sealed); create index if not exists d on t(day);")

    def begin(self): self.c.execute("begin immediate")

    def commit(self):
        if self.c.in_transaction: self.c.execute("commit")

    def persist(self, _db, acct, _market, docs, _from, final_day, _overnight) -> int:
        if not self.c.in_transaction: self.begin()
        done = {r[0] for r in self.c.execute("select id from t where acct=? and sealed=1", (acct,))}; self.c.execute("delete from t where acct=? and sealed=0", (acct,)); n = 0
        for d in docs:
            if d["_id"] in done: continue
            d["sealed"] = (not d["open"]) and d["exit_date"] <= final_day; n += 1
            self.c.execute("insert into t values(?,?,?,?,?)", (d["_id"], acct, d["date"], int(d["sealed"]), json.dumps(d, default=float)))
        return n

    def count(self): return self.c.execute("select count(*) from t").fetchone()[0]

    def docs(self, where="", args=()): return [json.loads(r[0]) for r in self.c.execute(f"select doc from t {where} order by day, id", args)]

    def days(self): return [r[0] for r in self.c.execute("select distinct day from t order by day")]

    def mark(self, upto) -> str:
        """changes when anything of the days up to `upto` has changed"""
        n, size = self.c.execute("select count(*), coalesce(sum(length(doc)), 0) from t where day<=?", (upto,)).fetchone(); return f"{upto}|{n}|{size}"


# ------------------------------------------------------------------------------------------------------ what the page reads
def history(led: Ledger, upto: str) -> dict:
    """every finished day up to `upto` -> per version: trades, wins, rupees, won, lost; and its days"""
    n = len(IDS); h = {k: [0] * n for k in ("trades", "wins", "pnl", "won", "lost")}; days = [d for d in led.days() if d <= upto]; at = {d: i for i, d in enumerate(days)}; dy = {}
    for t in trades(led.docs("where day<=?", (upto,))):
        i, p = AT.get(t["acct"]), t["net"]
        if i is None or t["open"]: continue
        h["trades"][i] += 1; h["wins"][i] += p > 0; h["pnl"][i] += p; h["won"][i] += max(p, 0); h["lost"][i] += max(-p, 0); x = dy.setdefault((i, at[t["date"]]), [0.0, 0, 0]); x[0] += p; x[1] += 1; x[2] += p > 0
    ks = sorted(dy); return {"days": days, **{k: [round(v) for v in x] for k, x in h.items()}, "dy": {"a": [k[0] for k in ks], "d": [k[1] for k in ks], "p": [round(dy[k][0]) for k in ks], "n": [dy[k][1] for k in ks], "w": [dy[k][2] for k in ks]}}


def capsule(name: str, x, t: int) -> dict:
    """a packed text where the page can ask for it by name. Not a trade: no size, marked as not taken, an account and a market that no list has."""
    k = f"NBV|{name}"
    return {"_id": k, "acct": k, "book": k, "mkt": "NBV", "sym": "", "side": 0, "date": "", "entry_t": t, "exit_t": t, "entry": 0, "exit": 0, "stop": None, "target": None, "reason": "", "open": False, "sealed": True,
            "qty": 0, "paper_qty": None, "pnl": 0.0, "skip": "the versions' own records", "setup": pack(x)}


def put(db, name: str, x, t: int) -> int:
    d = capsule(name, x, t); db.premium_trades.replace_one({"_id": d["_id"]}, d, upsert=True); return len(d["setup"])


def publish(db, led: Ledger, now: datetime, last_t, seconds: float, closed: bool) -> dict:
    """the page's texts: today's after every run, the finished days' once when a day has been finished"""
    t = int(now.timestamp()); mark = OUT / "nb" / "sealed.txt"; old = mark.read_text().strip() if mark.exists() else ""; today = now.date().isoformat(); fin = [d for d in led.days() if d < today or closed]; seal = fin[-1] if fin else ""
    if seal and (sig := led.mark(seal)) != old:
        h = history(led, seal); by = collections.defaultdict(list)
        for d in led.docs("where day<=?", (seal,)): by[ROWS[AT[d["acct"]]][1]].append(d)
        for of, ds in by.items(): put(db, of, {"seal": seal, **columns(trades(ds), lambda a: int(a[-2:]) - 1)}, t)
        put(db, "hist", {"seal": seal, **h}, t); mark.write_text(sig); log.info("finished days up to %s written: %d trades", seal, sum(h["trades"]))
    p = trades(led.docs("where day>?", (seal,)))
    doc = {"asof": int(last_t or t), "ran": t, "seconds": round(seconds, 1), "seal": seal, "start": ST_.NB_START_DATE.isoformat(), "fixed": DOC["fixed"], "versions": len(IDS), "trades": len(p), "open": sum(x["open"] for x in p), "pnl": round(sum(x["net"] for x in p))}
    doc["size"] = put(db, "now", {**doc, "day": today, "t": columns(p, AT.get)}, t); return doc


# ------------------------------------------------------------------------------------------------------ one run
class Stub:
    """what run.run asks its database: whether there are trades although its state file is gone"""
    def __init__(self, led): self.premium_trades = SimpleNamespace(count_documents=lambda *_a, **_k: led.count())


START = datetime.fromisoformat(os.getenv("NBV_START", "2026-12-28T09:15:00+05:30"))
ST_ = SimpleNamespace(NB_START_T=int(START.timestamp()), NB_START_DATE=START.date(), NB_LATE_S=int(os.getenv("NBV_LATE_S", "1200")), DATA=OUT)


def work(led: Ledger, now: datetime, nifty, bank, holidays, late=None):
    """one pass of the engine over all versions -> (documents written, the last snapshot's time, errors)"""
    shared, errors, touched = Signals(), {}, set(); load, save = RUN.strategies, RUN.save_state; RUN.SID = {a: a for a in IDS}; RUN.SAVE_EVERY = 500; RUN.strategies = with_versions(load, shared)
    def save_after(folder, st): led.commit(); save(folder, st)                    # the trades first, then where each version stands
    RUN.save_state = save_after; books = [(SimpleNamespace(id=a), MARKET) for a in IDS]
    try: n, last = RUN.run(Stub(led), books, nifty, bank, now, errors, touched, F=F, II=II, O=O, L=led, R=SimpleNamespace(LAST_SIGNALS={}), S=ST_, holidays=holidays, budget=BUDGET_S)
    finally: RUN.strategies, RUN.save_state = load, save; led.commit()
    return n, last, errors


def markets(now: datetime):
    live = F.today_bars("index"); since = ST_.NB_START_DATE - timedelta(days=30); return [F.index_market(n, since, live.get(n), now)[0] for n in ("NIFTY", "BANKNIFTY")]


def main(mode: str) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", stream=sys.stdout); t0 = time.time(); now = datetime.now(IST); led = Ledger(OUT / "trades.sqlite")
    if mode == "status":
        for d in led.days(): p = trades(led.docs("where day=?", (d,))); print(d, len(p), "trades,", sum(x["open"] for x in p), "open,", f"{sum(x['net'] for x in p):,.0f} rupees,", len({x["acct"] for x in p}), "versions")
        return 0
    if now.date() < ST_.NB_START_DATE: log.info("starts %s", START); return 0
    try: from tradingai_shared.nse_calendar import NSE_HOLIDAYS
    except Exception: NSE_HOLIDAYS = {}                                          # noqa: E722 - the fixed holidays are in yt200
    import ledger as L
    db = L.database(); nifty, bank = markets(now); n, last, errors = work(led, now, nifty, bank, NSE_HOLIDAYS); closed = now.strftime("%H:%M") >= RUN.CLOSED_AT; doc = publish(db, led, now, last, time.time() - t0, closed)
    log.info("%d documents, %d errors, %s: %d trades (%d open), %s rupees, %.1fs, %d MB, packed %d KB%s", n, len(errors), now.date(), doc["trades"], doc["open"], f"{doc['pnl']:,}", time.time() - t0,
             resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, doc["size"] // 1024, "" if not errors else ": " + str(list(errors.items())[:3])[:400])
    return 0


if __name__ == "__main__": sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
