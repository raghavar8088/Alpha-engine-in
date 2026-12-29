"""BTC Futures Top 20, accounts #11 to #20 on paper: one pass (29 Dec 2026).      python -m btc_fut20.desk

Started every five minutes by btf.sh in a small container of its own, so that neither the paper desk nor a real-money desk ever waits for these accounts. It
only reads what the desk has stored (Delta's bitcoin minutes and funding, Binance's 5-minute order flow) and writes to the desk's own paper database, where
the page finds everything. Its own folder keeps the settled minutes (market.Tape), the last orders and how far it has come (state.json).

Every pass replays the accounts from their start (book.py). A trade that began while the job was not running for more than 20 minutes is not taken: the
state remembers those gaps. The trades are written first and the state last, so a pass that breaks off is simply done again. A trade that is sealed (its day
is over) can never disappear: if a replay no longer had it, nothing at all would be written."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from btc_fut20 import book as B
from btc_fut20 import market as M
from btc_fut20.names import CHANNEL, IDS, LABEL, MARKET, NAMES, SOURCE, VARIANT
from btc_fut20.start import START_T

log = logging.getLogger("btc_fut20")
IST = timezone(timedelta(hours=5, minutes=30))
CAPITAL = 1_000_000.0
STALE_S = 1200
BOOKS = [f"{b}|{MARKET}" for b in IDS]


def final_day(now: float) -> str:
    """A UTC day is final half an hour after it ends (feeds.btc_final_day)."""
    t = datetime.fromtimestamp(now, timezone.utc)
    return (t.date() - timedelta(days=1 if t.hour * 60 + t.minute >= 30 else 2)).isoformat()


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


def one_pass(db, data: Path, out: Path, now: float, start: int = START_T) -> dict:
    from pymongo import DeleteOne, ReplaceOne, UpdateOne
    st, begin = load(out), start // 60
    if st is None:
        if db.premium_trades.find_one({"book": {"$in": BOOKS}}, {"_id": 1}):
            raise RuntimeError("trades are recorded but the kept state is gone: nothing is changed")
        st = {"rows": B.ROWS["sha"], "start": start, "upto": begin, "kept": None, "gaps": []}
    if st["rows"] != B.ROWS["sha"] or st["start"] != start:
        raise RuntimeError("the kept state belongs to other accounts or another start")
    D, flow, keep, settled = M.open_market(data, out, st["kept"], now)
    end = D.T0 + D.n                                                   # the first minute that is not stored yet
    if now - end * 60 > STALE_S:
        raise RuntimeError(f"the last stored bitcoin minute is {(now - end * 60) / 60:.0f} minutes old")
    late = min(int(now) // 60 - M.LATE, end)
    if st["upto"] < late:                                              # the job (or the desk's data) was away: what began then is not taken
        st["gaps"].append([st["upto"], late])
    a = min(begin - D.T0, D.n)
    orders, run = B.Orders(out / "orders.pkl"), D.n > a
    gaps = [(x - D.T0, y - D.T0) for x, y in st["gaps"]]
    with np.errstate(all="ignore"):
        T = B.all_trades(D, a, orders, flow, D.T0) if run else [np.zeros((0, B.lib.TC))] * len(B.VERSIONS)
    HL, HR = B.hours(D)
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    today, final, stamp = datetime.fromtimestamp(now, IST).date().isoformat(), final_day(now), datetime.now(timezone.utc)
    have = {d["_id"]: d for d in db.premium_trades.find({"book": {"$in": BOOKS}}, {"sealed": 1, "pnl": 1, "qty": 1, "open": 1})}
    trades, accounts, signals, ids, n_open, n_all, changed = [], [], [], set(), 0, 0, 0
    for b in IDS:
        r = B.play(D, T, B.ACCOUNTS[b]["team"], a, gaps, HL, HR) if run else {"L": np.zeros((0, B.lib.TC)), "rows": [], "late": []}
        docs = B.documents(b, r, D, D.T0, CAPITAL, rates, final)
        x = B.summary(docs, CAPITAL, today)
        if run and abs(x["equity"] - r["end"] * CAPITAL) > 1.0:
            raise RuntimeError(f"{b}: the records add up to {x['equity']:.2f}, the replay to {r['end'] * CAPITAL:.2f}")
        for d in docs:
            ids.add(d["_id"])
            old = have.get(d["_id"])
            if old and old.get("sealed") and d["sealed"] and abs(old["pnl"] - d["pnl"]) < 0.02 and abs(old["qty"] - d["qty"]) < 1e-7:
                continue
            changed += bool(old and old.get("sealed"))
            trades.append(ReplaceOne({"_id": d["_id"]}, d, upsert=True))
        n_open, n_all = n_open + x["open"], n_all + len(docs)
        accounts.append(ReplaceOne({"_id": b}, {"source": SOURCE, "name": NAMES[b], "channel": CHANNEL[b], "markets": [LABEL], "variants": [VARIANT], **x,
                                                "updated_at": stamp}, upsert=True))
        signals.append(UpdateOne({"_id": f"{b}|{MARKET}"}, {"$set": {"signal": B.signal(b, r, D.T0, end), "signal_at": stamp}}, upsert=True))
    gone = [k for k in have if k not in ids]
    if any(have[k].get("sealed") for k in gone):
        raise RuntimeError(f"{sum(bool(have[k].get('sealed')) for k in gone)} sealed trades are not in the replay: nothing is changed")
    if trades or gone:
        db.premium_trades.bulk_write([DeleteOne({"_id": k}) for k in gone] + trades, ordered=False)
    db.premium_accounts.bulk_write(accounts, ordered=False)
    db.premium_books.bulk_write(signals, ordered=False)
    keep()
    orders.save()
    st.update(upto=max(end, st["upto"]), kept=settled)
    save(out, st)
    return {"accounts": len(IDS), "versions": len(B.VERSIONS), "trades": n_all, "open": n_open, "written": len(trades), "taken_back": len(gone),
            "sealed_changed": changed, "new_orders": orders.made, "gaps": len(st["gaps"]), "last_t": end * 60, "flow_behind_min": max(end - flow[0], 0), "errors": {}}


def main() -> int:
    from pymongo import MongoClient
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    t0, info, error, start = time.time(), {}, None, START_T
    data, out, name = Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium")), Path(os.getenv("BTF_OUT", "/out")), os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")
    if os.getenv("BTF_SHADOW_START"):                                  # a trial from an earlier minute on, in a database of its own
        if not name.endswith("_btf_shadow"):
            raise SystemExit("another start is only for a trial database")
        start = int(os.environ["BTF_SHADOW_START"])
        M.LATE = int(os.getenv("BTF_SHADOW_LATE", "20"))
    db = MongoClient(os.environ["FACTORY_MONGO_URL"], serverSelectionTimeoutMS=8000, maxPoolSize=2)[name]
    try:
        info = one_pass(db, data, out, time.time(), start)
    except Exception as exc:  # noqa: BLE001 - the page shows it; nothing was kept, the next pass does it again
        log.exception("the pass broke off")
        error = str(exc)[:300]
    took = time.time() - t0
    db.premium_meta.update_one({"_id": "status"}, {"$set": {"groups.btc_fut20": {"at": datetime.now(timezone.utc), "ok": error is None, "seconds": round(took, 1),
                                                                                 "info": info, "error": error}}}, upsert=True)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:
        peak = 0
    log.info("%s in %.1f s (%.1f s processor, %d MB)", info if not error else error, took, time.process_time(), peak)
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
