"""Writes the ready-made files of the Premium Strategies page (pack.py), one a market tab, into the folder the app already serves the
studies' own files from: o_t990.bin Indian Market, o_t991 Crypto, o_t992 Gold, o_t993 Forex & US (30 Dec 2026). Two parts of the desk's
status that pages of their own show go into files of their own: o_t994 the stock trade calls, o_t995 the all-time-high shares (1 Jan 2027).
o_t996 and o_t997 are the Crypto tab's trades again at one lot and 10x, o_t998 and o_t999 the Gold tab's, o_t988 and o_t989 the Indian Market's options at one lot without leverage (one_lot.py, 1 Jan 2027).
o_t970 to o_t979: what the leaderboards' T-stat and "Profit without top 5 trades" need of the versions' accounts (factors.py, 2 Jan 2027).

It only reads the desk's records. A run reads the trades of the accounts that closed one since the last run, or whose newest days are
still provisional; `full` (once a night, or with no memory of the last run) reads them all. Every book's trades add up to the profit the
desk shows for it. One that does not was read while the desk was writing: a pass writes its trades first and its figures at its end, up to
four minutes later. Until then the account keeps the days that belong to the figures it still shows (from the last run). With no such days
it is read again every PAUSE seconds, TRIES times at most. What then still does not add up is really so: the page says it under Data
accuracy, as before, and the next runs do not wait for it again.
"""
import gzip
import json
import os
import sys
import time

import factors
import one_lot
import one_lot_india
import pack

NAME = {"indian": "o_t990", "crypto": "o_t991", "gold": "o_t992", "global": "o_t993"}
PART = {"stock_calls": "o_t994", "ath_stocks": "o_t995"}          # pack.OTHER_MODULES: the pages read only this (boardPack.ts deskPart)
MEMORY = "fast_board_memory.json.gz"                 # not a name the app hands out
LOT_FILES = {"crypto": ("o_t996", "o_t997", "one_lot_memory.json.gz"), "gold": ("o_t998", "o_t999", "one_lot_gold_memory.json.gz"),
             "in_options": ("o_t988", "o_t989", "one_lot_india_memory.json.gz")}      # figures, trades, memory
TRIES, PAUSE = 9, 5
FIELDS = {"_id": 0, "acct": 1, "mkt": 1, "date": 1, "pnl": 1, "open": 1, "skip": 1, "sealed": 1}


def text(x):
    """A value the way the app's own answer writes it (a time as ISO text)."""
    return x.isoformat() if hasattr(x, "isoformat") else str(x)


def stamp(a):
    return [a.get("closed"), round(a.get("realised") or 0, 4)]


def off_books(status, days, ids=None):
    """The accounts (of `ids`) with a book whose closed trades do not add up to the profit shown for it."""
    out = set()
    for i, bs in (status.get("books") or {}).items():
        for b in bs if ids is None or i in ids else ():
            got = sum(d[0] for d in days.get(i, {}).get(b["mkt"], {}).values())
            if abs(got - ((b.get("pnl") or 0) - (b.get("unrealised") or 0))) > 1:
                out.add(i)
    return out


def read_desk(db):
    accounts = list(db.premium_accounts.find({}, {"positions": 0, "curve": 0, "by_market": 0, "variants": 0}))
    for a in accounts:
        a["id"] = a.pop("_id")
    status = db.premium_meta.find_one({"_id": "status"}) or {}
    status.pop("_id", None)
    return accounts, status


def read_days(db, ids, as_option, everything):
    by = {i: [] for i in ids}
    for t in db.premium_trades.find({} if everything else {"acct": {"$in": sorted(ids)}}, FIELDS).batch_size(10000):
        if t["acct"] in by:
            by[t["acct"]].append(t)
    return {i: pack.days_of(ts, as_option) for i, ts in by.items()}


def short(books):
    """Days kept by a run from before a value was added to them: of no use now."""
    return any(len(d) < pack.DAY for m in books.values() for d in m.values())


def keep_days(status, days, old, seen, off):
    """Gives the accounts of `off` whose figures are still those of the last run their days of then. Returns the others."""
    back = {i: old[i][1] for i in off if i in old and old[i][0] == seen.get(i) and not short(old[i][1])}
    bad = off_books(status, back, back)
    days.update({i: d for i, d in back.items() if i not in bad})
    return {i for i in off if i not in back or i in bad}


def collect(db, memory, wait=time.sleep, full=False):
    """(accounts, status, {account: days}, how many accounts were read, {the accounts that do not add up: their stamp})"""
    accounts, status = read_desk(db)
    opt = set(status.get("as_option") or [])
    old, known = (memory.get("acct", {}), memory.get("off", {})) if memory.get("opt") == sorted(opt) else ({}, {})
    days, todo = {}, set()
    for a in accounts:
        was = old.get(a["id"])
        if not full and was and was[0] == stamp(a) and a["id"] not in known and not short(was[1]) and not any(d[6] for m in was[1].values() for d in m.values()):
            days[a["id"]] = was[1]
        else:
            todo.add(a["id"])
    read = len(todo)
    if todo:
        days.update(read_days(db, todo, opt, len(todo) > len(accounts) / 2))
    seen = {a["id"]: stamp(a) for a in accounts}
    off = keep_days(status, days, old, seen, off_books(status, days))
    for _ in range(TRIES):
        if all(known.get(i) == seen.get(i) for i in off):
            break
        wait(PAUSE)                                   # the desk was writing: its figures and its trades of the same moment
        accounts, status = read_desk(db)
        again = off | {a["id"] for a in accounts if a["id"] not in days or seen.get(a["id"]) != stamp(a)}
        days.update(read_days(db, again, opt, False))
        seen = {a["id"]: stamp(a) for a in accounts}
        off = keep_days(status, days, old, seen, off_books(status, days))
    return accounts, status, days, read, {i: seen.get(i) for i in sorted(off)}


def write(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)                             # a reader gets the old file or the new one, never half of one


def recall(path):
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, EOFError):
        return {}


def write_one_lot(db, out, status, full, at, seg="crypto"):
    """Last, and on its own: whatever goes wrong here, the tabs' files are written already."""
    figs, its_trades, mem = LOT_FILES[seg]
    try:
        india = seg == "in_options"                  # an account's option and index records under many names: one_lot_india.py picks the shown ones
        only, more = ({}, one_lot_india.FIELDS) if india else ({"mkt": {"$in": list(one_lot.LOTS[seg])}}, {})
        read = lambda ids: db.premium_trades.find({"acct": {"$in": ids}, **only}, {"_id": 0, **one_lot.FIELDS, **more}).batch_size(5000)      # noqa: E731
        data, trades, keep = one_lot.one_lot(status, read, {} if full else recall(os.path.join(out, mem)), at, seg)
        for name, x, level in ((f"{its_trades}.bin", trades, 4), (f"{figs}.bin", data, 6), (mem, keep, 1)):
            write(os.path.join(out, name), gzip.compress(json.dumps(x, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=text).encode("utf-8"), level))
        return f"one lot {seg} {len(data['rows'])} books, not matching yet {len(data['off'])}"
    except Exception as e:      # noqa: BLE001
        return f"one lot {seg} NOT written: {type(e).__name__}: {e}"


def run(db, out, full=False, now=time.time, wait=time.sleep):
    t0 = now()
    memory = recall(os.path.join(out, MEMORY))
    accounts, status, days, read, off = collect(db, memory, wait, full)
    if not accounts or not status.get("books"):
        raise SystemExit("the desk's records are empty: the last files stay as they are")
    size = {}

    def put(what, name, x):
        raw = json.dumps(x, separators=(",", ":"), ensure_ascii=False, allow_nan=False, default=text)
        z = gzip.compress(raw.encode("utf-8"), 6)
        write(os.path.join(out, f"{name}.bin"), z)
        size[what] = len(z) // 1000

    for tab, name in NAME.items():
        put(tab, name, pack.pack(tab, accounts, status, days, now()))
    for key, name in PART.items():
        put(key, name, {"v": 1, "at": int(now()), "part": status.get(key)})
    keep = {"opt": sorted(status.get("as_option") or []), "off": off, "acct": {a["id"]: [stamp(a), days[a["id"]]] for a in accounts if a["id"] in days}}
    write(os.path.join(out, MEMORY), gzip.compress(json.dumps(keep, separators=(",", ":"), default=text).encode("utf-8"), 1))
    lots = ", ".join(write_one_lot(db, out, status, full, now(), seg) for seg in LOT_FILES)
    lots += f", {factors.write_all(db, out, write, now())}"
    return f"{len(accounts)} accounts, trades read of {read}, books that do not add up {len(off)}, KB {size}, {lots}, {now() - t0:.1f} s"


if __name__ == "__main__":
    from pymongo import MongoClient

    desk = MongoClient(os.environ["FACTORY_MONGO_URL"], serverSelectionTimeoutMS=5000)[os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")]
    print(time.strftime("%d %b %H:%M:%S"), run(desk, os.environ["FB_OUT"], "full" in sys.argv[1:]), flush=True)
