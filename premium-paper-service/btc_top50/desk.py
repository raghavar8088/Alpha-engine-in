"""Top 50 BTC Options, 50 Rounds: one pass of the 50 paper accounts over the option quotes recorded since the last one (29 Dec 2026).      python -m btc_top50.desk

Started every five minutes by t50.sh in a small container of its own, so that neither the paper desk nor a real-money desk ever waits for these accounts.
It only reads what the desk has stored: Delta's option quotes of every minute (dx_chain.py), the BTC index minutes (btc_opt_versions.py) and hours
(btc_opt_web.py). It asks Delta for nothing. It writes to the desk's own database, where the page finds everything, and keeps its state in its own folder.

All rules and accounts go on from ONE state file. The trades are written first and the state last: a pass that breaks off is simply done again, and what
it had already written is taken back or written over. Without the state file nothing is touched once trades are recorded."""

from __future__ import annotations

import gzip
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from btc_top50 import book as B
from btc_top50 import engine as E
from btc_top50 import sig as G
from btc_top50.names import CHANNEL, LABEL, NAMES, SOURCE
from btc_top50.start import START_T

log = logging.getLogger("btc_top50")
CAPITAL = 1_000_000.0
LATE_S = 1200                    # an entry decided on a snapshot older than this opens nothing (quotes that arrive late feed exits only)
STALE_S = 900
MOST = 720                       # snapshots of one pass; what is left waits for the next pass of the same run
HOURS = 1500                     # hours of volatility kept (the rank filter looks back 720)
IDS = tuple(B.ACCOUNTS)
BOOKS = [f"{b}|{B.MKT}" for b in IDS]


# -- what the desk has stored ------------------------------------------------------------------------------------------------------------------

def index(data: Path) -> B.Index:
    m = [np.load(f)["m"] for f in sorted((data / "btc_index_1m").glob("*.npz")) if not f.name.endswith(".tmp.npz")]
    h = np.load(data / "btc_index_1h.npz")["m"]
    return B.Index(np.concatenate(m) if m else np.zeros((0, 6)), h)


def quotes(data: Path, a: int, b: int):
    """(minute, line) of every recorded snapshot from a to b, the oldest first; of a minute written twice the first."""
    files, day, seen = {}, lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), a - 1
    for p in (data / "optchain_delta" / "BTC").iterdir():
        if p.name.endswith(".jsonl.gz"):
            files.setdefault(p.name[:-9], p)
        elif p.name.endswith(".jsonl"):
            files[p.name[:-6]] = p                                           # today's, or not packed yet
    for d in sorted(files):
        if not day(a) <= d <= day(b):
            continue
        with (gzip.open if files[d].name.endswith(".gz") else open)(files[d], "rb") as fh:
            for line in fh:
                if not line.endswith(b"\n"):
                    break                                                    # still being written
                try:
                    t = int(line[5:line.index(b",")])
                except ValueError:
                    continue
                if seen < t <= b:
                    seen = t
                    yield t, line


# -- the state -----------------------------------------------------------------------------------------------------------------------------------

def load(out: Path) -> dict | None:
    try:
        return json.loads((out / "state.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def save(out: Path, st: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "state.json.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(st, fh, separators=(",", ":"))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, out / "state.json")


def first_state(start: int) -> dict:
    seed = json.loads((Path(__file__).parent / "iv_seed.json").read_text(encoding="utf-8"))
    return {"rows": B.ROWS["sha"], "last_t": start - 120, "iv": [seed["t"], seed["iv"]], "e": [None] * len(B.RULES),
            "a": {b: B.new_account(CAPITAL, start) for b in IDS}}


def hourly(st: dict, data: Path, k: B.Index, upto: int) -> int:
    """The volatility of every hour since the last one kept, from the first snapshot of the hour that shows it, noted at that snapshot's minute."""
    t_, v_ = st["iv"]
    n, last = len(t_), t_[-1] // 3600
    for t, line in quotes(data, max((last + 1) * 3600, k.t0 + 3600), upto):
        if t // 3600 > last:
            ch = E.Chain(json.loads(line))
            v = B.hour_iv(ch, k.close_at(t - 60)) if ch.rows else None
            if v is not None:
                t_.append(t)
                v_.append(round(v, 6))
                last = t // 3600
    st["iv"] = [t_[-HOURS:], v_[-HOURS:]]
    return len(t_) - n


def rupees(rates: dict, day: str) -> float:
    """The dollar's price on a day, or the last one before it, as the desk's ledger takes it."""
    if day in rates:
        return rates[day]
    before = [x for x in rates if x <= day]
    return rates[max(before)] if before else rates[max(rates)] if rates else 94.0


# -- one pass ------------------------------------------------------------------------------------------------------------------------------------

def one_pass(db, data: Path, out: Path, now: float, start: int = START_T, most: int = MOST) -> dict:
    from pymongo import ReplaceOne, UpdateOne
    t0, info = time.time(), {"accounts": len(IDS), "rules": len(B.RULES), "trades": 0, "more": False, "errors": {}}
    k, st = index(data), load(out)
    if now - k.upto > STALE_S:
        info["errors"] = {x: f"Delta's BTC index candles stop {int(now - k.upto) // 60} minutes ago" for x in BOOKS}
    if st is None:
        if db.premium_trades.find_one({"book": {"$in": BOOKS}}, {"_id": 1}):
            raise RuntimeError("trades are recorded but the kept state is gone: nothing is changed")
        st = first_state(start)
    if st["rows"] != B.ROWS["sha"]:
        raise RuntimeError("the kept state belongs to other rules")
    db.premium_trades.delete_many({"book": {"$in": BOOKS}, "sealed": True, "exit_t": {"$gt": st["last_t"]}})      # of a pass that broke off before its state was kept
    info["hours"] = hourly(st, data, k, k.upto)
    ctx = G.Ctx(k, (np.array(st["iv"][0], np.int64), np.array(st["iv"][1], float)))
    quoted: list = []
    boards: dict = {}

    def board(ch: E.Chain, T: int) -> B.Board:
        """This snapshot's contracts that were quoted half an hour before T (the last snapshot recorded by then, within ten minutes)."""
        if (ch.t, T) not in boards:
            boards.clear()
            boards[ch.t, T] = B.Board(ch, next((q for t, q in reversed(quoted) if T - B.LISTED_S - 600 <= t <= T - B.LISTED_S), None))
        return boards[ch.t, T]
    desk = {"now": None, "board": board}
    engs = []
    with np.errstate(all="ignore"):
        for (sid, card), d in zip(B.RULES, st["e"]):
            e = B.RuleEngine(B.Rule(sid, card, G.signals(card, ctx, st["last_t"] - 3600, k.upto + 60), k, start, desk), "BTC", start)
            if d:
                e.load(d)
            e.live_cut = int(now - LATE_S)
            engs.append(e)
    info["signals_s"] = round(time.time() - t0, 1)
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    acc = [(b, st["a"][b], B.ACCOUNTS[b]["team"], B.ACCOUNTS[b]["k"]) for b in IDS]
    users: dict = {}                                                          # rule -> the accounts that use it, with its place in each
    for b, a, team, _ in acc:
        for j, (r, _w) in enumerate(team):
            users.setdefault(r, []).append((b, a, j))
    docs: list = []
    last, seen_ch, n = st["last_t"], None, 0
    for t, line in quotes(data, last + 1 - B.LISTED_S - 660, k.upto):
        if n >= most:
            info["more"] = True
            break
        snap = json.loads(line)
        if snap.get("q"):
            quoted.append((t, frozenset(q[0] for q in snap["q"])))
            del quoted[:-60]
        if t <= st["last_t"]:                                                 # only what was quoted by then
            continue
        ch = E.Chain(snap)
        last, n = t, n + 1
        if ch.spot is None or not ch.rows:
            continue
        seen_ch = ch
        for b, a, team, rules in acc:                                         # 1. what a day rule wants sold  2. the account's value, every fifth minute
            docs += B.sell_out(b, a, team, engs, ch)
            B.mark(a, team, rules, engs, ch)
        new, done = set(), []
        for r, e in enumerate(engs):                                          # 3. every rule on its own
            if e.pos is None and not e.orders:                                # nothing to fill or to watch: only a new signal matters
                T, seen = e.strat.sig["T"], e.s.get("seen", start - 1)
                i = int(np.searchsorted(T, t, side="right")) - 1
                if i < 0 or T[i] <= seen:
                    if t >= start:
                        e.s["seen"] = max(t, seen)
                    e.last_t = t
                    continue
            was, desk["now"] = e.pos, e
            e.step(snap, ch)
            if e.trades:
                done += [(r, tr) for tr in e.trades]
                e.trades = []
            if e.pos is not None and e.pos is not was:
                new.add(r)
        for r, tr in done:                                                    # 4. what ends frees its money first
            for b, a, j in users[r]:
                d = B.closed(b, a, j, tr, t)
                if d:
                    docs.append(d)
        if new:                                                               # 5. then the new ones, in the order of each account
            rate = rupees(rates, B.day_of(t))
            for b, a, team, rules in acc:
                for j, (r, _w) in enumerate(team):
                    if r in new:
                        B.opened(a, team, rules, j, engs[r], rate)
    today, held, stamp = B.day_of(now), {}, datetime.now(timezone.utc)
    here = seen_ch or E.Chain({"t": last, "s": None, "q": []})
    for b, a, team, _ in acc:
        held[b] = [B.to_doc(b, int(j), q["qty"], q["rate"], engs[team[int(j)][0]].open_trade(here), last) for j, q in a["pos"].items()] if seen_ch else None
    if seen_ch is not None:                                                   # the trades first, the state last
        every = docs + [d for x in held.values() for d in x]
        if every:
            db.premium_trades.bulk_write([ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in every], ordered=False)
        db.premium_trades.delete_many({"book": {"$in": BOOKS}, "sealed": False, "_id": {"$nin": [d["_id"] for x in held.values() for d in x]}})
        info["trades"] = len(docs)
    if seen_ch is not None or db.premium_accounts.count_documents({"_id": {"$in": list(IDS)}, "own_days": {"$exists": True}}) < len(IDS):
        ops, sig = [], []
        for b, a, _, _ in acc:
            x = held[b] if held[b] is not None else list(db.premium_trades.find({"book": f"{b}|{B.MKT}", "sealed": False}))
            ops.append(ReplaceOne({"_id": b}, {"source": SOURCE, "name": NAMES[b], "channel": CHANNEL, "markets": [LABEL], "variants": [B.ACCOUNTS[b]["version"]],
                                               **B.account(a, x, CAPITAL, today, LABEL), "updated_at": stamp}, upsert=True))
            s = a["sig"]
            sig.append(UpdateOne({"_id": f"{b}|{B.MKT}"}, {"$set": {"signal": {
                "last_t": s.get("last_t"), "today": bool(s) and B.day_of(s["last_t"]) == today, "taken": s.get("taken"), "why": s.get("why"),
                "n_today": a["n_day"][1] if a["n_day"][0] == today else 0, "notes": {"trades not taken": a["skipped"]}}, "signal_at": stamp}}, upsert=True))
        db.premium_accounts.bulk_write(ops, ordered=False)
        db.premium_books.bulk_write(sig, ordered=False)
    st.update(last_t=last, e=[e.dump() for e in engs])
    save(out, st)
    info.update(last_t=last, snapshots=n, open=sum(len(a["pos"]) for _, a, _, _ in acc), done_for_today=sum(a["end"] is not None for _, a, _, _ in acc), took_s=round(time.time() - t0, 1))
    return info


def main() -> int:
    global LATE_S
    from pymongo import MongoClient
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    t0, info, error = time.time(), {}, None
    data, out = Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium")), Path(os.getenv("T50_OUT", "/out"))
    name, start = os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium"), START_T
    if os.getenv("T50_SHADOW_START"):                                         # a trial on past quotes, in a database of its own
        if not name.endswith("_t50_shadow"):
            raise SystemExit("another start is only for a trial database")
        start, LATE_S = int(os.environ["T50_SHADOW_START"]), 10 ** 9
    db = MongoClient(os.environ["FACTORY_MONGO_URL"], serverSelectionTimeoutMS=8000, maxPoolSize=2)[name]
    try:
        while True:
            one = one_pass(db, data, out, time.time(), start)
            info = {**one, "trades": info.get("trades", 0) + one["trades"], "snapshots": info.get("snapshots", 0) + one["snapshots"]}
            if not one["more"] or time.time() - t0 > 150:
                break
        if info["last_t"] < t0 - STALE_S:
            info["errors"] = info["errors"] or {x: "no option quotes recorded lately" for x in BOOKS}
    except Exception as exc:  # noqa: BLE001 - the page shows it; nothing was kept, the next pass does it again
        log.exception("the pass broke off")
        error = str(exc)[:300]
    took = time.time() - t0
    db.premium_meta.update_one({"_id": "status"}, {"$set": {"groups.btc_top50": {"at": datetime.now(timezone.utc), "ok": error is None, "seconds": round(took, 1),
                                                                                 "info": info, "error": error}}}, upsert=True)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:
        peak = 0
    log.info("%s in %.1f s (%.1f s processor, %d MB)", {**info, "errors": len(info.get("errors") or {})} if not error else error, took, time.process_time(), peak)
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
