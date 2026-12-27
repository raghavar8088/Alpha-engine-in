"""The paper accounts of the two hundred bitcoin strategies and of their optimized versions: one pass (27 Dec 2026).      python -m btc200.desk

Started every five minutes by yv.sh in a small container of its own, so that neither the paper desk nor a real-money desk ever waits for these two
thousand accounts. It reads the desk's stored bitcoin minutes and writes to the desk's own database, where the page finds everything.

Every account, a strategy or a version, has its own Rs 10,00,000: the whole of it behind each trade, no leverage, results reinvested. The strategies are
accounts of the desk's catalog like all others. The versions are not. Their trades are in premium_trades too, but with their size as `paper_qty` and
`qty` 0, so that no desk that trades real money can copy one, and with `hide`, which keeps them out of the boards' lists of positions and latest
trades. Their results stand in their strategy's account (premium_accounts, field `versions`), one short row each.

What an account has made up to its last sealed trade is kept in premium_btc200, so that old trades need not be read again. When the number of sealed
trades there is not the ledger's, the account is worked out anew from its first trade."""

from __future__ import annotations

import hashlib
import logging
import math
import os
import pickle
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import btc_youtube as B
from btc200 import run as R
from btc200.rows import ROWS
from btc200.start import START_T

log = logging.getLogger("btc200")
IST = timezone(timedelta(hours=5, minutes=30))
CAPITAL, STEP = 1_000_000.0, 1e-6                                     # rupees; the smallest part of a bitcoin
SOURCE, MARKET, LABEL = "btc_youtube_200", "BTCUSD", "Bitcoin"
STATE = "premium_btc200"
MINE = {"$gte": "YV-", "$lt": "YV."}                                   # every account of the set, by its id
LATE_S = 1200                                                         # a trade the desk comes to later than this is not taken
TAIL = 12                                                             # sealed trades an account remembers (when it is free again, its trades of a day)
RECENT = 10                                                           # days a version keeps one by one; the older ones are in `past`
ROW_DAYS = 7                                                          # days with a result in a version's row


# -- the money -------------------------------------------------------------------------------------------------------------------------------

def rupees(rates: dict, day: str) -> float:
    """The dollar's price on a day, or the last one before it, as ledger.py takes it."""
    if day in rates:
        return rates[day]
    before = [k for k in rates if k <= day]
    return rates[max(before)] if before else rates[max(rates)] if rates else 94.0


def priced(d: dict, cash: float, rates: dict, version: bool) -> dict:
    """The size and the result in rupees of a trade that begins with `cash`, written into its record (ledger.py's numbers for 1x)."""
    rate = rupees(rates, d["date"])
    entry, unit = d["entry"] * rate, (d["unit"] or 0.0) * rate
    q = math.floor(cash / entry / STEP + 1e-9) * STEP if cash > 0 and entry > 0 else 0.0
    skip = "account empty" if cash <= 0 else "no risk unit" if entry <= 0 or unit <= 0 else "below minimum size" if q <= 0 else None
    q = 0.0 if skip else q
    d.update(qty=0 if version or skip else q, paper_qty=q if version and not skip else None, skip=skip, over_limit=None, rate=rate,
             pnl=0.0 if skip else round(q * (d["r_net"] or 0.0) * (d["unit"] or 0.0) * rate, 2))
    if version:
        d["hide"] = True
    return d


def fresh(acct: str) -> dict:
    """An account before its first trade. past: [money, highest money, deepest fall] at the end of the days that are no longer in `days`."""
    return {"_id": acct, "n": 0, "cash": CAPITAL, "closed": 0, "wins": 0, "won": 0.0, "lost": 0.0, "days": {}, "past": [CAPITAL, CAPITAL, 0.0], "tail": []}


def fall(past: list, days: dict) -> tuple[list, list]:
    """([money, highest money, deepest fall], the money after each day)."""
    money, top, deep = past
    line = []
    for day in sorted(days):
        money += days[day]
        top = max(top, money)
        deep = max(deep, (top - money) / top if top > 0 else 0.0)
        line.append([day, round(money, 2)])
    return [money, top, deep], line


def book(s: dict, d: dict, version: bool) -> None:
    """A sealed trade goes into its account's state."""
    s["n"] += 1
    s["tail"] = [*s["tail"], {k: d[k] for k in ("entry_t", "exit_t", "side", "reason", "r_net")}][-TAIL:]
    if d["skip"]:
        return
    s["cash"] = round(s["cash"] + d["pnl"], 2)
    s["closed"] += 1
    s["wins"] += int(d["pnl"] > 0)
    s["won"], s["lost"] = round(s["won"] + max(d["pnl"], 0.0), 2), round(s["lost"] + max(-d["pnl"], 0.0), 2)
    s["days"][d["exit_date"]] = round(s["days"].get(d["exit_date"], 0.0) + d["pnl"], 2)
    if version and len(s["days"]) > RECENT:
        old = min(s["days"])
        s["past"], _ = fall(s["past"], {old: s["days"].pop(old)})


def account(s: dict, rest: list, today: str) -> dict:
    """The account as the ledger's walk over all of its trades would show it. rest: its trades that are not sealed, the oldest first."""
    days, cash, won, lost, closed, wins = dict(s["days"]), s["cash"], s["won"], s["lost"], s["closed"], s["wins"]
    skipped, last, positions = {}, s["tail"][-1]["entry_t"] if s["tail"] else None, []
    for d in rest:
        last, q = d["entry_t"], d["qty"] or d["paper_qty"]
        if d["skip"]:
            skipped[d["skip"]] = skipped.get(d["skip"], 0) + 1
        elif d["open"]:
            value = round(q * d["entry"] * d["rate"], 2)
            positions.append({"sym": d["sym"], "mkt": LABEL, **{k: d[k] for k in ("side", "entry", "stop", "target", "last", "pnl", "entry_t", "setup")},
                              "qty": q, "ccy": "USD", "value": value, "margin": value})
        else:
            cash, closed, wins = cash + d["pnl"], closed + 1, wins + (d["pnl"] > 0)
            won, lost = won + max(d["pnl"], 0.0), lost + max(-d["pnl"], 0.0)
            days[d["exit_date"]] = days.get(d["exit_date"], 0.0) + d["pnl"]
    (_, _, deep), line = fall(s["past"], days)
    running, used = sum(p["pnl"] for p in positions), sum(p["margin"] for p in positions)
    money, n = cash + running, closed + len(positions)
    return {"capital": CAPITAL, "equity": round(money, 2), "realised": round(cash - CAPITAL, 2), "unrealised": round(running, 2),
            "return_pct": round(100 * (money / CAPITAL - 1), 3), "closed": closed, "open": len(positions), "wins": wins,
            "win_rate": round(100 * wins / closed, 1) if closed else None, "profit_factor": round(won / lost, 2) if lost > 0 else None,
            "max_dd_pct": round(100 * deep, 2), "today_pnl": round(days.get(today, 0.0) + running, 2), "skipped": skipped, "over_limit": {},
            "by_market": [{"market": LABEL, "trades": n, "pnl": round(money - CAPITAL, 2)}] if n else [], "last_trade_t": last,
            "margin_used": round(used, 2), "exposure": round(used, 2), "available_margin": round(cash - used, 2), "positions": positions, "curve": line,
            "days": days}


def row(v: R.Strategy, x: dict) -> list:
    """A version in its strategy's account: [version, money, return %, closed, won, open side (1, -1, 0), open result, today's result, deepest fall %,
    last entry, [[day, result] of its last days]]."""
    return [v.vid, round(x["equity"]), x["return_pct"], x["closed"], x["wins"], x["positions"][0]["side"] if x["positions"] else 0, round(x["unrealised"]),
            round(x["today_pnl"]), x["max_dd_pct"], x["last_trade_t"], [[d, round(x["days"][d])] for d in sorted(x["days"])[-ROW_DAYS:]]]


# -- the signals, kept until the chart has a new candle ----------------------------------------------------------------------------------------

def stamp() -> str:
    """Another code, other signals."""
    m = hashlib.md5()
    for f in [*sorted(Path(__file__).parent.glob("*.py")), Path(B.__file__)]:
        m.update(f.read_bytes())
    return m.hexdigest()


def slim(r: dict, tf: int, since: int) -> dict:
    """The orders that may still fill after minute `since` and the exits from there on."""
    od, k = r["od"], max((since - r["base"]) // tf - 1, 0)
    cut = {q: r[q][k:] if isinstance(r.get(q), np.ndarray) else r.get(q) for q in ("xl", "xs", "tl", "ts")}
    return {**{q: x.copy() if isinstance(x, np.ndarray) else x for q, x in cut.items()}, "od": od[np.where(od[:, 2] == 0, od[:, 0], od[:, 4]) >= since].copy(),
            "tf": r.get("tf"), "base": r["base"] + k * tf}


class Kept:
    """The signals of the last pass, in a file."""

    def __init__(self, path: Path | None):
        self.path, self.stamp, self.all = path, stamp(), {}
        try:
            code, have = pickle.loads(path.read_bytes()) if path and path.exists() else ("", {})
            self.all = have if code == self.stamp else {}
        except Exception:  # noqa: BLE001 - only a saving: everything is worked out anew
            log.warning("the kept signals cannot be read")

    def get(self, desk: R.Pass, v: R.Strategy, since: int) -> dict:
        """since: the oldest minute the account asks about."""
        end, have = desk.candle(v), self.all.get(v.id)
        if have and have[0] == end and have[1] <= since:
            return have[2]
        r = slim(desk.orders(v), v.p["tf"], since)
        self.all[v.id] = end, since, r, desk.waiting                  # waiting: an order can still fill
        return r

    def quiet(self, desk: R.Pass, v: R.Strategy) -> bool:
        """No new candle since the last pass and no order waiting: nothing can have happened to an account without a trade."""
        have = self.all.get(v.id)
        return bool(have) and have[0] == desk.candle(v) and not have[3]

    def save(self) -> None:
        if self.path:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_bytes(pickle.dumps((self.stamp, self.all), protocol=5))
            tmp.replace(self.path)


# -- one pass --------------------------------------------------------------------------------------------------------------------------------

def final_day(now: datetime) -> str:
    """A UTC day is final half an hour after it ends (feeds.btc_final_day)."""
    return (now.date() - timedelta(days=1 if now.hour * 60 + now.minute >= 30 else 2)).isoformat()


def again(db, v: R.Strategy) -> dict:
    """An account's state from its sealed trades, one after the other."""
    s = fresh(v.id)
    for d in db.premium_trades.find({"book": f"{v.id}|{MARKET}", "sealed": True}).sort([("entry_t", 1), ("_id", 1)]):
        book(s, d, bool(v.of))
    return s


def one_pass(db, desk: R.Pass, kept: Kept, now: float, strategies=R.STRATEGIES) -> dict:
    """Every account goes on from its recorded trades. Returns what the pass did."""
    from pymongo import DeleteOne, ReplaceOne
    t = datetime.fromtimestamp(now, timezone.utc)
    today, final, late = t.astimezone(IST).date().isoformat(), final_day(t), now - LATE_S
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    state = {d["_id"]: d for d in db[STATE].find({"_id": MINE})}
    sealed = {d["_id"].split("|")[0]: d["n"] for d in db.premium_trades.aggregate(
        [{"$match": {"book": MINE, "sealed": True}}, {"$group": {"_id": "$book", "n": {"$sum": 1}}}])}
    unsealed = defaultdict(list)
    for d in db.premium_trades.find({"book": MINE, "sealed": False}):
        unsealed[d["acct"]].append(d)
    # an account without `versions` is new, or the desk has just written it anew after a restart: it is written again
    shown = {d["_id"]: {r[0]: r for r in d["versions"]} for d in db.premium_accounts.find({"_id": MINE, "versions": {"$exists": True}}, {"versions": 1})}
    note = db[STATE].find_one({"_id": "pass"}) or {}
    begin, new_day = max(desk.start, desk.settled()), note.get("today") != today
    for x in unsealed.values():
        x.sort(key=lambda d: (d["entry_t"], d["_id"]))
    if unsealed:                                                      # one tape for all, from the oldest trade that is still followed
        desk.tape(min(x[0]["entry_t"] for x in unsealed.values()) // 60)
    trades, states, rows, whole, signals, errors, written, asked = [], [], defaultdict(dict), {}, {}, {}, 0, 0
    for v in strategies:
        try:
            before, s, version = unsealed.get(v.id, []), state.get(v.id), bool(v.of)
            moved = False
            if s is None or s["n"] != sealed.get(v.id, 0):
                if s is not None or sealed.get(v.id, 0):
                    log.warning("%s: %s sealed trades in its state, %s in the ledger", v.id, s and s["n"], sealed.get(v.id, 0))
                s, moved = again(db, v), True
            rest = before
            if before or not kept.quiet(desk, v):
                asked += 1
                free = max(begin, s["tail"][-1]["exit_t"] // 60 if s["tail"] else 0)
                desk.given = kept.get(desk, v, min(free, before[0]["entry_t"] // 60) if before else free)
                docs, _ = desk.run(v, [{**d, "sealed": True, "open": False} for d in s["tail"]] + before, late)
                rest = []
                for d in docs:
                    d["sealed"] = not rest and not d["open"] and d["exit_date"] <= final
                    if d["sealed"]:
                        book(s, priced(d, s["cash"], rates, version), version)
                        moved = True
                    else:
                        cash = s["cash"] + sum(q["pnl"] for q in rest)
                        rest.append(priced(d, cash, rates, version))
                keep = {d["_id"] for d in docs}
                trades += [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs] + [DeleteOne({"_id": d["_id"]}) for d in before if d["_id"] not in keep]
                written += len(docs)
            if moved:
                states.append(ReplaceOne({"_id": v.id}, s, upsert=True))
            top = v.of or v.id
            if moved or before or rest or new_day or top not in shown or (version and v.vid not in shown[top]):
                x = account(s, rest, today)
                if version:
                    rows[top][v.vid] = row(v, x)
                else:
                    del x["days"]
                    whole[v.id] = x
            if not version:
                f = desk.fate([(d["entry_t"] // 60, False) for d in s["tail"]] + [(d["entry_t"] // 60, d["open"]) for d in rest])
                signals[v.id] = {"n_today": int(f.get("n_today") or 0), "last_t": f.get("last_t"), "today": bool(f.get("today")), "taken": f.get("taken"),
                                 "why": f.get("why")}
        except Exception as exc:  # noqa: BLE001 - one account's fault stops no other
            log.exception("%s", v.id)
            errors[f"{v.id}|{MARKET}"] = str(exc)[:200]
    # the trades first, what they add up to after them: a pass that breaks off in between is put right by the count of sealed trades
    if trades:
        db.premium_trades.bulk_write(trades, ordered=False)
    if states:
        db[STATE].bulk_write(states, ordered=False)
    accounts = write_accounts(db, rows, whole, shown, t)
    show(db, signals, t)
    db[STATE].replace_one({"_id": "pass"}, {"_id": "pass", "today": today, "at": t}, upsert=True)
    kept.save()
    return {"accounts": len(strategies), "asked": asked, "trades": written, "states": len(states), "shown": accounts, "errors": errors}


def write_accounts(db, rows: dict, whole: dict, shown: dict, t: datetime) -> int:
    """The strategies' accounts, each with the rows of its versions."""
    from pymongo import UpdateOne
    ops = []
    for acct, _sid, tf, name, chan, _video in ROWS:
        if acct not in rows and acct not in whole:
            continue
        new = {"source": SOURCE, "name": name, "channel": f"YouTube, {chan}", "markets": [LABEL], "variants": [tf], "updated_at": t, **whole.get(acct, {})}
        if acct in rows or acct not in shown:
            have = {**shown.get(acct, {}), **rows.get(acct, {})}
            new["versions"] = [have[k] for k in sorted(have)]
        ops.append(UpdateOne({"_id": acct}, {"$set": new}, upsert=True))
    if ops:
        db.premium_accounts.bulk_write(ops, ordered=False)
    return len(ops)


def show(db, signals: dict, t: datetime) -> None:
    """The strategies' latest signals, for the state the boards show beside each."""
    from pymongo import UpdateOne
    have = {d["_id"]: d.get("signal") for d in db.premium_books.find({"_id": MINE}, {"signal": 1})}
    ops = [UpdateOne({"_id": k}, {"$set": {"signal": s, "signal_at": t}}, upsert=True) for a, s in signals.items() if have.get(k := f"{a}|{MARKET}") != s]
    if ops:
        db.premium_books.bulk_write(ops, ordered=False)


def main() -> int:
    from pymongo import MongoClient
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    t0 = time.time()
    url, data, out = os.environ["FACTORY_MONGO_URL"], Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium")), Path(os.getenv("YV_OUT", "/out"))
    db = MongoClient(url, serverSelectionTimeoutMS=8000, maxPoolSize=2)[os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")]
    result, error = {}, None
    try:
        desk = R.open_pass(data, START_T)
        age = t0 - desk.now * 60
        if age > LATE_S:
            raise RuntimeError(f"the last stored bitcoin minute is {age / 60:.0f} minutes old")
        result = one_pass(db, desk, Kept(out / "signals.pkl"), t0)
    except Exception as exc:  # noqa: BLE001 - the page shows it
        log.exception("the pass broke off")
        error = str(exc)[:300]
    took = time.time() - t0
    db.premium_meta.update_one({"_id": "status"}, {"$set": {"groups.btc200": {"at": datetime.now(timezone.utc), "ok": error is None, "seconds": round(took, 1),
                                                                              "info": result, "error": error}}}, upsert=True)
    log.info("%s in %.1f s (%.1f s processor)", {**result, "errors": len(result.get("errors") or {})} if result else error, took, time.process_time())
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
