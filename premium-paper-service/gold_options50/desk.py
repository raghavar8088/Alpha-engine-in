"""One pass of the fifty gold option buyers on paper (29 Dec 2026).                       python -m gold_options50.desk

Started every five minutes by go50.sh in a small container of its own, so that neither the paper desk nor a real-money desk ever waits for them. It reads
the gold minutes and the option quotes the desk has stored and writes to the desk's own (paper) database, where the page finds the accounts.

The owner's ask of 29 Dec 2026: "add the top 50 strategies for the paper trading and deploy the code now only". They are the first fifty of the study
"every day in profit" with gold options on Delta: 25 lakh versions searched on 2023 and 2024. None is proven. The ten best all lost money on 2025 and on
Delta's own prices of July to December 2026, which the search had not seen. Only the trades from start.START on test them. Never re-tune them.

The ten of round 70 (gold_options70) run with this same program, as a Set of their own in a job of their own.

A pass works out every day of gold that is not finished in the records from its first minute on, always from the same stored prices, so it does not matter
when it runs or how often. A finished day is sealed: its trades are never written again, and state.json keeps how long each part still has to wait after
its last trade."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

import numpy as np

import catalog as C
import dx_chain as X
import gold_futures as GF
import high_grade_gold as HG
import ledger as L
from gold_options50 import engine as E
from gold_options50 import signals as S
from gold_options50.rows import ACCOUNTS
from gold_options50.start import START_T

log = logging.getLogger("gold_options50")
SOURCE, MARKET, GROUP, UND = "gold_option_top50", "XAUT_OPT", "gold_options50", "XAUT"
IDS = tuple(f"GOB-{i:02d}" for i in range(1, len(ACCOUNTS) + 1))
STALE_S = 1200                                                        # older prices than this are said on the page
HOME = {"SB-06": "Liquidity sweep (SB-06)", "YI-22": "EMA 5/8/13 cross (YI-22)", "TS-04~1h": "Wick zones, 1 hour (TS-04)", "TS-04~30m": "Wick zones, 30 minutes (TS-04)",
        "XP-01": "Structure scalp (XP-01)", "TL-02": "Bollinger and RSI (TL-02)", "BB-10": "11:30 range sweep (BB-10)", "FS07": "15-day breakout",
        "FS08": "4-day breakout", "G30": "Break of the day's first range", "G03": "Pullback to the average"}


class Set(NamedTuple):
    """The accounts of one job."""
    source: str                                                       # in the desk's catalog
    group: str                                                        # the job's name in the desk's notes
    ids: tuple
    accounts: tuple                                                   # their rules, as in rows.ACCOUNTS
    start: int                                                        # unix time; nothing before it is back-filled

    @property
    def parts(self) -> tuple:
        """Every part once, also when two accounts have it."""
        return tuple(dict.fromkeys(P for _, _, parts in self.accounts for P in parts))


FIFTY = Set(SOURCE, GROUP, IDS, ACCOUNTS, START_T)


def iso(day: int) -> str:
    return (date(1970, 1, 1) + timedelta(days=int(day))).isoformat()


def rate_before(rates: dict, day: str) -> float:
    """Rupees a dollar as last known when gold's day began."""
    before = [k for k in rates if k < day]
    return float(rates[max(before)] if before else rates[min(rates)] if rates else 94.0)


class Pass:
    """The days that are not sealed yet: docs, signals, the new state."""

    def __init__(self, feeds, folder: Path, now: float, rates: dict, of: Set = FIFTY, fetch=HG.yahoo_days, root: Path | None = None):
        self.now, self.of, self.parts, self.errors, self.docs, self.signals = now, of, of.parts, {}, {a: [] for a in of.ids}, {}
        path = folder / "state.json"
        self.state = json.loads(path.read_text()) if path.exists() else {"day": None, "carry": [0] * len(self.parts)}
        self.path, self.sealed, self.took = path, iso(self.state["day"]) if self.state["day"] else "", 0
        seed = HG.load_seed()
        store = feeds.DELTA_STORES["XAUTUSD"]
        M = HG.Market(*feeds._read_cols(store, str(seed["join_ym"]), ("t", "o", "h", "l", "c")), seed, self.macro(folder, seed, fetch))
        self.gold_t = M.last_t
        days = self.open_days(M)
        self.G = G = S.Gold(M, days)
        if not days:
            return
        given, bad = S.earlier(feeds, folder, C.MONEY["XAUUSD"].risk_pct)
        self.errors.update({f"{of.group} {k}": v for k, v in bad.items()})
        z = GF.seed()
        t, *ohlc = feeds._read_cols(store, str(z["since"]), ("t", "o", "h", "l", "c"))
        given.update(S.breakouts((np.asarray(t, np.int64), *(np.asarray(x, float) for x in ohlc)), int(M.D[days[0]]) - 3))
        self.Q = Q = E.Quotes(G, X.read_snaps(UND, G.t0[0], root=root))
        self.known = min(G.known, Q.known)
        R, first = S.Rules(G, given), G.begun(of.start - 1)
        self.rate = [rate_before(rates, iso(M.D[d])) for d in days]
        money = [E.MONEY / r for r in self.rate]
        self.made, self.free = {}, []
        for P, carry in zip(self.parts, self.state["carry"]):
            begin = max(first, carry)
            x = E.trades(G, Q, P, R.of(P), begin, money)
            self.made[P] = x
            self.free.append(begin)
        for a, (_, rule, parts) in zip(of.ids, of.accounts):
            try:
                took, left = E.account(rule, [self.made[P] for P in parts], self.rate)
                self.docs[a] = [self.doc(a, p, x, parts[p]) for p, x in took]
                self.signals[a] = self.signal(took, left)
                self.took += len(took)
            except Exception as exc:  # noqa: BLE001 - one account's fault stops no other; the day is not sealed then
                log.exception(a)
                self.errors[f"{a}|{MARKET}"] = str(exc)[:200]
        self.seal()

    def macro(self, folder: Path, seed: dict, fetch) -> dict:
        """The dollar index, the 10-year yield and silver, day by day (HG.macro, in this set's own folder)."""
        try:
            return HG.macro(folder, seed, fetch, self.now)
        except Exception as exc:  # noqa: BLE001 - the last known numbers stand in until Yahoo answers
            log.warning("outside markets: %s", exc)
            self.errors[f"{self.of.group} macro"] = str(exc)[:200]
            kept = {int(k): tuple(v) for k, v in zip(seed["mac_D"], seed["mac_V"])}
            if (folder / "macro.json").exists():
                kept.update({int(k): tuple(v) for k, v in json.loads((folder / "macro.json").read_text()).items()})
            return kept

    def open_days(self, M) -> list[int]:
        """Places in M.D of the days after the last sealed one, from the start on."""
        after = self.state["day"] or 0
        return [i for i in range(len(M.D)) if M.D[i] > after and S.day_start(int(M.D[i])) + S.MINUTES * 60 > self.of.start]

    def seal(self) -> None:
        """The first days that are over, with every trade closed, become final."""
        if any(k.split("|")[0] in self.of.ids for k in self.errors) or f"{self.of.group} macro" in self.errors:
            return
        for i, d in enumerate(self.G.days):
            end = (i + 1) * S.MINUTES
            if self.known < end or any(x["b"] is None or x["b"] >= end for y in self.made.values() for x in y if x["a"] < end):
                break
            for k, P in enumerate(self.parts):
                done = [x["free"] for x in self.made[P] if x["a"] < end]
                self.free[k] = done[-1] if done else self.free[k]
            self.state = {"day": int(self.G.M.D[d]), "carry": [max(f - end, 0) for f in self.free]}
            self.sealed = iso(self.state["day"])

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state))
        tmp.replace(self.path)

    def day(self, g: int) -> str:
        return iso(self.G.M.D[self.G.days[g // S.MINUTES]])

    def doc(self, a: str, p: int, x: dict, P) -> dict:
        """A trade for the ledger. One unit is an ounce and risks what it cost; the size is the study's own (fixed_qty, ounces)."""
        o, is_open, t0 = x["o"], x["b"] is None, self.G.unix(x["a"])
        j = x["now"] if is_open else x["b"]
        t1, buy = None if is_open else self.G.unix(j), round(x["buy"], 6)
        what = f"{o.strike:g} {'C' if o.side > 0 else 'P'}"
        return {"_id": f"{a}|{MARKET}|{t0}|p{p + 1}", "acct": a, "book": f"{a}|{MARKET}", "mkt": MARKET, "und": UND, "variant": "V0", "side": 1, "rank": p,
                "sym": f"{UND} {datetime.fromtimestamp(o.expiry, timezone.utc):%d %b}: bought {what}",
                "setup": f"{HOME[P.rule]}{', turned round' if P.side == 3 else ''}: {'call' if o.side > 0 else 'put'}, sold if gold "
                         f"{'falls' if o.side > 0 else 'rises'} to {x['stop']:,.0f}",
                "date": self.day(x["a"]), "entry_t": t0, "exit_t": t1, "exit_date": self.day(j), "entry": buy, "stop": round(x["low"], 2) or None,
                "target": x["limit"] or None, "exit": None if is_open else round(x["sell"], 6), "reason": "open" if is_open else E.WHY[x["why"]], "open": is_open,
                "last": round(x["sell"], 6) if is_open else None, "unit": buy, "r_net": x["net"] / (x["oz"] * buy), "r_gross": (x["sell"] - x["buy"]) / buy,
                "cost_r": x["fees"] / buy, "margin_unit": None, "fixed_qty": round(x["oz"], 3),
                "legs": [{"sym": o.sym, "side": 1, "ratio": 1, "entry": buy, "entry_t": t0, "exit": None if is_open else round(x["sell"], 6), "exit_t": t1,
                          "why": None if is_open else E.WHY[x["why"]]}],
                "info": {"gold": round(x["ref"], 2), "gold_out": None if is_open else round(x["out"], 2), "contracts": x["n"], "part": p + 1}}

    def signal(self, took: list, left: list) -> dict:
        """The account's last setup and how many trades it has made in the gold day that runs now."""
        i = len(self.G.days) - 1
        all_ = sorted([(x["a"], 1, None) for _, x in took] + [(x["a"], 0, E.LEFT[why]) for _, x, why in left], key=lambda q: q[:2])
        last = all_[-1] if all_ else None
        return {"n_today": sum(x["a"] // S.MINUTES == i for _, x in took), "last_t": self.G.unix(last[0]) if last else None,
                "today": bool(last) and last[0] // S.MINUTES == i, "taken": bool(last[1]) if last else None, "why": last[2] if last else None}


def one_pass(db, feeds, folder: Path, now: float, of: Set = FIFTY, fetch=HG.yahoo_days, root: Path | None = None) -> dict:
    """The accounts as the stored prices have them now. Returns what the pass did."""
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    p = Pass(feeds, folder, now, rates, of, fetch, root)
    info = {"accounts": len(of.ids), "parts": len(p.parts), "trades": 0, "sealed": p.sealed, "gold_to": p.gold_t, "errors": p.errors}
    if p.G.days:
        info["quotes_to"] = p.Q.last_t
        old = min(p.gold_t, p.Q.last_t or 0)
        if now - old > STALE_S:
            what = "gold minute" if p.gold_t == old else "option quote"
            p.errors.update({f"{a}|{MARKET}": f"the last stored {what} is {(now - old) / 60:.0f} minutes old" for a in of.ids})
        for a in of.ids:
            if a in p.signals:
                info["trades"] += L.persist(db, a, MARKET, p.docs[a], "", p.sealed, True)
                db.premium_books.update_one({"_id": f"{a}|{MARKET}"}, {"$set": {"signal": p.signals[a], "signal_at": datetime.now(timezone.utc)}}, upsert=True)
        p.save()                                                      # after the trades: a pass that breaks off in between is simply done again
    L.update_accounts(db, list(of.ids))
    return info


def main(of: Set = FIFTY) -> int:
    import feeds
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stdout)
    t0, info, error = time.time(), {}, None
    db, folder = L.database(), Path(os.getenv("GOB_OUT", "/out"))
    try:
        info = one_pass(db, feeds, folder, t0, of)
    except Exception as exc:  # noqa: BLE001 - the page shows it
        log.exception("the pass broke off")
        error = str(exc)[:300]
        info = {"errors": {f"{a}|{MARKET}": error for a in of.ids}}
    L.note_cycle(db, of.group, error is None, time.time() - t0, info, error)
    log.info("%s in %.1f s (%.1f s processor)", error or {**info, "errors": info["errors"]}, time.time() - t0, time.process_time())
    return 1 if error else 0


if __name__ == "__main__":
    sys.exit(main())
