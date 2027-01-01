"""The 84 accounts of the study "Bitcoin scalps, 45 winning days" on paper: one pass (1 Jan 2027).      python -m btc_scalps.desk

Started every five minutes by scalps.sh in a small container of its own, so that neither the paper desk nor a real-money desk ever waits for these
accounts. It only reads what the desk has stored (Delta's bitcoin minutes and funding) and writes to the desk's own paper database, where the page finds
everything. Nothing here can reach an exchange.

Every account has its own Rs 10,00,000: the whole of it behind each trade, no leverage, results reinvested. Its recorded trades are its only memory: a pass
reads them, goes on from them (engine.Pass.run) and writes what is new. A trade is sealed once there are 20 minutes of prices after its exit; a sealed trade
is never changed or taken back. A trade the job comes to more than 20 minutes late is not taken. The trades are written first and the accounts after them, so
a pass that breaks off in between is put right by the next one."""

from __future__ import annotations

import logging
import math
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from btc_scalps import engine as E
from btc_scalps.rows import LABEL, MARKET, ROWS, SOURCE
from btc_scalps.start import START_T

log = logging.getLogger("btc_scalps")
IST = timezone(timedelta(hours=5, minutes=30))
CAPITAL, STEP = 1_000_000.0, 1e-6                                     # rupees; the smallest part of a bitcoin
LATE_S, SEAL_S, NEAR_S = 1200, 1200, 3 * 86400                        # NEAR_S: as far back as a day's sum can need an account's trades
MINE = {"$gte": "B45-", "$lt": "B45."}                                # every account of the set, by its id
ROW = {a: (chart, name, source) for a, chart, name, source in ROWS}
SEALED = {k: 1 for k in ("acct", "entry_t", "exit_t", "exit_date", "side", "reason", "net", "pnl", "skip", "sealed", "open")}


def rupees(rates: dict, day: str) -> float:
    """The dollar's price on a day, or the last one before it, as the desk's ledger takes it."""
    if day in rates:
        return rates[day]
    before = [k for k in rates if k <= day]
    return rates[max(before)] if before else rates[max(rates)] if rates else 94.0


def priced(d: dict, cash: float, rates: dict) -> dict:
    """The size and the result in rupees of a trade that begins with `cash`, written into its record (the numbers of the desk's ledger)."""
    rate = rupees(rates, d["date"])
    entry, unit = d["entry"] * rate, d["unit"] * rate
    q = math.floor(min(d.get("size_x") or 1.0, 1.0) * cash / entry / STEP + 1e-9) * STEP if cash > 0 else 0.0
    d.update(qty=q, paper_qty=None, over_limit=None, skip=None if q > 0 else "account empty", rate=rate, pnl=round(q * d["r_net"] * unit, 2))
    return d


def summary(docs: list[dict], today: str) -> dict:
    """The account as the desk's ledger shows it after a walk over all of its trades. docs: the oldest first; only the last one can be open."""
    cash, won, lost, wins, closed, by_day, positions, running, used, skipped = CAPITAL, 0.0, 0.0, 0, 0, {}, [], 0.0, 0.0, {}
    for d in docs:
        if d["skip"]:
            skipped[d["skip"]] = skipped.get(d["skip"], 0) + 1
        elif d["open"]:
            value = d["qty"] * d["entry"] * d["rate"]
            running, used = running + d["pnl"], used + value
            positions.append({"sym": d["sym"], "mkt": LABEL, **{k: d[k] for k in ("side", "qty", "entry", "stop", "target", "last", "pnl", "entry_t", "setup")},
                              "ccy": "USD", "value": round(value, 2), "margin": round(value, 2)})
        else:
            cash, closed, wins = cash + d["pnl"], closed + 1, wins + (d["pnl"] > 0)
            won, lost = won + max(d["pnl"], 0.0), lost + max(-d["pnl"], 0.0)
            by_day[d["exit_date"]] = by_day.get(d["exit_date"], 0.0) + d["pnl"]
    line, top, deep, money = [], CAPITAL, 0.0, CAPITAL
    for day in sorted(by_day):
        money += by_day[day]
        top = max(top, money)
        deep = max(deep, (top - money) / top if top > 0 else 0.0)
        line.append([day, round(money, 2)])
    money, n = cash + running, closed + len(positions)
    return {"capital": CAPITAL, "equity": round(money, 2), "realised": round(cash - CAPITAL, 2), "unrealised": round(running, 2),
            "return_pct": round(100 * (money / CAPITAL - 1), 3), "closed": closed, "open": len(positions), "wins": wins,
            "win_rate": round(100 * wins / closed, 1) if closed else None, "profit_factor": round(won / lost, 2) if lost > 0 else None,
            "max_dd_pct": round(100 * deep, 2), "today_pnl": round(by_day.get(today, 0.0) + running, 2), "skipped": skipped, "over_limit": {},
            "by_market": [{"market": LABEL, "trades": n, "pnl": round(money - CAPITAL, 2)}] if n else [],
            "last_trade_t": docs[-1]["entry_t"] if docs else None, "margin_used": round(used, 2), "exposure": round(used, 2),
            "available_margin": round(cash - used, 2), "positions": positions, "curve": line}


def one_pass(db, P: E.Pass, now: float, accounts=E.ACCOUNTS, dry: bool = False) -> dict:
    """Every account goes on from its recorded trades. Returns what the pass did; `dry`: what it would do, nothing is written."""
    from pymongo import DeleteOne, ReplaceOne, UpdateOne
    t = datetime.fromtimestamp(now, timezone.utc)
    today, settled = t.astimezone(IST).date().isoformat(), P.now * 60 - SEAL_S
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    old, live = defaultdict(list), defaultdict(list)
    for d in db.premium_trades.find({"book": MINE, "sealed": True}, SEALED):
        old[d["acct"]].append(d)
    for d in db.premium_trades.find({"book": MINE, "sealed": False}):
        live[d["acct"]].append(d)
    trades, shown, signals, errors, n_open, n_new = [], [], [], {}, 0, 0
    for v in accounts:
        try:
            done, rest = (sorted(x[v.id], key=lambda d: d["entry_t"]) for x in (old, live))
            near = [d for d in done if d["entry_t"] >= now - NEAR_S]
            docs, cash, seal = P.run(v, near + rest, now - LATE_S), CAPITAL + sum(d["pnl"] for d in done), True
            for d in docs:
                seal = d["sealed"] = seal and not d["open"] and d["exit_t"] <= settled
                cash += priced(d, cash, rates)["pnl"]
            have, keep = {d["_id"] for d in rest}, {d["_id"] for d in docs}
            x, (chart, name, source) = summary(done + docs, today), ROW[v.id]
            f = P.fate([(d["entry_t"] // 60, d["open"]) for d in near + docs])
            # only now, with everything worked out: an account with a fault keeps what it had
            trades += [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs] + [DeleteOne({"_id": k}) for k in sorted(have - keep)]
            shown.append(UpdateOne({"_id": v.id}, {"$set": {"source": SOURCE, "name": name, "channel": source, "markets": [LABEL], "variants": [chart], **x,
                                                            "updated_at": t}}, upsert=True))
            signals.append(UpdateOne({"_id": f"{v.id}|{MARKET}"}, {"$set": {"signal_at": t, "signal": {
                "n_today": int(f.get("n_today") or 0), "last_t": f.get("last_t"), "today": bool(f.get("today")), "taken": f.get("taken"), "why": f.get("why")}}},
                upsert=True))
            n_open, n_new = n_open + x["open"], n_new + len(keep - have)
        except Exception as exc:  # noqa: BLE001 - one account's fault stops no other
            log.exception("%s", v.id)
            errors[f"{v.id}|{MARKET}"] = str(exc)[:200]
    for name, ops in (("premium_trades", trades), ("premium_accounts", shown), ("premium_books", signals)):
        if ops and not dry:
            db[name].bulk_write(ops, ordered=False)
    flow = P.now - int(P.flow[0][-1]) - 5 if P.flow and len(P.flow[0]) else None      # minutes without order flow: B037-1 waits for it
    return {"accounts": len(shown), "open": n_open, "new": n_new, "written": len(trades), "last_t": P.now * 60, "flow_behind_min": flow, "errors": errors}


def main() -> int:
    from pymongo import MongoClient
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    t0, info, error, start = time.time(), {}, None, START_T
    data, name = Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium")), os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")
    dry = bool(os.getenv("B45_DRY"))                                  # a pass that writes nothing
    if os.getenv("B45_TRIAL_START"):                                  # a trial from an earlier minute on: dry, or in a database of its own
        if not dry and not name.endswith("_b45_trial"):
            raise SystemExit("another start is only for a dry pass or a trial database")
        start = int(os.environ["B45_TRIAL_START"])
    db = MongoClient(os.environ["FACTORY_MONGO_URL"], serverSelectionTimeoutMS=8000, maxPoolSize=2)[name]
    try:
        P = E.open_market(data, start)
        if t0 - P.now * 60 > LATE_S:
            raise RuntimeError(f"the last stored bitcoin minute is {(t0 - P.now * 60) / 60:.0f} minutes old")
        info = one_pass(db, P, t0, dry=dry)
    except Exception as exc:  # noqa: BLE001 - the page shows it, the next pass does it again
        log.exception("the pass broke off")
        error = str(exc)[:300]
    took = time.time() - t0
    if not dry:
        db.premium_meta.update_one({"_id": "status"}, {"$set": {"groups.btc_scalps": {
            "at": datetime.now(timezone.utc), "ok": error is None, "seconds": round(took, 1), "info": info, "error": error}}}, upsert=True)
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:
        peak = 0
    log.info("%s%s in %.1f s (%.1f s processor, %d MB)", "DRY, nothing written: " if dry else "", {**info, "errors": len(info["errors"])} if info else error, took, time.process_time(), peak)
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
