"""The index strategies' trades, priced on the real option (27 Dec 2026, the owner: "change the 267 index strategies to
option data").

An index strategy reads the NIFTY or Bank Nifty index and says buy or sell. Its records in `premium_trades` (market NIFTY,
NIFTY_D or BANKNIFTY) stay exactly as they are, in the same place and at the same size: other parts of the app copy those
records, so this module only READS them. Beside each one it writes the option trade the same signal gives, under the market
name plus SUFFIX, and that is what the desk shows and counts:

  buy signal -> a call bought, sell signal -> a put bought; the strike nearest the index (a strategy whose own rule names
  another strike keeps it: OWN); the nearest expiry, on expiry day the next one; the option is sold when the index trade
  ends. Still held at 15:10 of its expiry day: sold there, and the next expiry's option bought.
  Bought at the recorded ask + Rs 0.05, sold at the recorded bid - Rs 0.05, on the first snapshot of the minute the index
  trade filled at the open of, or of the next minute when its level was reached inside a minute. Angel One's charges.

Money: the option desk's own rule (whole lots; 1% of the account at risk; at least one lot). One unit's risk is half the
index points to the strategy's stop, never more than the premium. The size is written as `paper_qty` and `qty` stays 0:
every real-money desk copies only trades with qty > 0, so no option record made here can ever become a real order.

A market is switched over once its option chain is recorded (CHAINS); IX_OPTIONS_ENABLED=0 shows the index records again.
Paper only.   usage: python ix_options.py backfill   (every index record since the desk's start, once)"""

from __future__ import annotations

import logging
import math
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

log = logging.getLogger("premium.ix_options")
IST = timezone(timedelta(hours=5, minutes=30))
SUFFIX = "_IXO"
ROOT = Path("/data/intraday")
CHAINS = {"NIFTY": Path(os.getenv("ZE_OPTCHAIN_DIR") or ROOT / "optchain"),
          "BANKNIFTY": Path(os.getenv("IXO_BN_CHAIN_DIR") or ROOT / "optchain_bn")}
UNDER = {"NIFTY": "NIFTY", "NIFTY_D": "NIFTY", "BANKNIFTY": "BANKNIFTY"}
LOT, STEP, SLIP = {"NIFTY": 65, "BANKNIFTY": 30}, {"NIFTY": 50, "BANKNIFTY": 100}, {"NIFTY": 1.0, "BANKNIFTY": 3.0}
OWN = {("PR-09", "NIFTY"): ("itm", 200), ("TR-01", "BANKNIFTY"): ("itm", 100), ("TE-01", "BANKNIFTY"): ("itm", 100),
       ("J08-05", "NIFTY"): ("otm", 100), ("J08-05", "BANKNIFTY"): ("otm", 200), ("UX-01", "NIFTY"): ("prem", 250),
       ("FY-02", "NIFTY"): ("spread", 200)}
TICK, ROLL, CLOSE = 0.05, 355, 375                        # Rs 0.05 a fill; minutes of the session: 15:10 and 15:30
WORD = {1: "buy", -1: "sell"}


def markets() -> list[str]:
    """The index markets shown as options now: those whose option chain is being recorded."""
    if os.getenv("IX_OPTIONS_ENABLED", "1").lower() in ("0", "false", "no"):
        return []
    have = {u for u, p in CHAINS.items() if p.exists() and any(p.glob("*.jsonl*"))}
    return [m for m, u in UNDER.items() if u in have]


def is_ixo(mkt) -> bool:
    return str(mkt or "").endswith(SUFFIX)


def base(mkt):
    return mkt[:-len(SUFFIX)] if is_ixo(mkt) else mkt


def fees(buy: float, sell: float, qty: float) -> float:
    """Angel One's charges on one option bought and sold, in rupees (rates from 1 Apr 2026)."""
    bt, sv = buy * qty, sell * qty
    brk, ex, sebi = 40.0, (bt + sv) * 0.0003503, (bt + sv) * 0.000001
    return brk + sv * 0.0015 + ex + sebi + bt * 0.00003 + 0.18 * (brk + ex + sebi)


class Day:
    """One recorded session: the first snapshot of each minute (0 = 09:15 ... 375 = 15:30). `chain` is ze_opt.ChainDay."""

    def __init__(self, chain):
        self.date, self.q, self.exp, self.spot = chain.date, chain.q, list(chain.exp), chain.spot
        d = date.fromisoformat(chain.date)
        self.open_t = int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp())
        self.at = np.full(CLOSE + 1, -1)
        for i, u in enumerate((np.asarray(chain.t) - self.open_t) // 60):
            if 0 <= u <= CLOSE and self.at[u] < 0:
                self.at[u] = i
        have = np.flatnonzero(self.at >= 0)
        self.upto = int(have[-1]) if len(have) else -1

    def snap(self, k: int) -> int:
        """Minute k when it has a snapshot, else the first within three minutes after it; -1 when there is none (yet)."""
        for u in range(max(k, 0), min(k + 4, CLOSE + 1)):
            if self.at[u] >= 0:
                return u
        return -1

    def after(self, k: int) -> int:
        """The first snapshot from minute k on, however late; the day's last one when nothing came after it."""
        u = np.flatnonzero(self.at[max(k, 0):] >= 0)
        return max(k, 0) + int(u[0]) if len(u) else self.upto

    def index(self, u: int) -> float:
        return float(self.spot[self.at[u]])

    def raw(self, key, u: int, wide: int = 3):
        """(bid, ask) of the contract on minute u's snapshot, else on the nearest one within three minutes."""
        a = self.q.get(key)
        if a is None:
            return None
        for j in [0] + [s * n for n in range(1, wide + 1) for s in (1, -1)]:
            if 0 <= u + j <= CLOSE and self.at[u + j] >= 0:
                b, s = a[self.at[u + j], 1], a[self.at[u + j], 2]
                if np.isfinite(b) and np.isfinite(s) and 0 < b <= s:
                    return float(b), float(s)
        return None

    def quote(self, key, u: int):
        """((bid, ask), estimated?). A strike the recorder no longer follows (the index has moved past its ten strikes) is read
        from the nearest strike it does: moved by the points between them when both are in the money, by half when not."""
        x = self.raw(key, u)
        if x is not None:
            return x, False
        e, K, cp = key
        sg = 1 if cp == "C" else -1
        S = self.index(u) if self.at[u] >= 0 else math.nan
        for k in sorted((k for k in self.q if k[0] == e and k[2] == cp), key=lambda k: abs(k[1] - K))[:6]:
            x = self.raw(k, u)
            if x is None:
                continue
            deeper = sg * (k[1] - K)                      # > 0: our strike is deeper in the money than the recorded one
            if deeper > 0:
                add = deeper * (1.0 if np.isfinite(S) and sg * (S - k[1]) >= 0 else 0.5)
                return (x[0] + add, x[1] + add), True
            return (max(x[0] / 2, TICK), max(x[1] / 2, TICK)), True
        return None, False

    def contracts(self, sid: str, u: str, side: int, m: int, after: str | None = None):
        """[(contract, +1 bought | -1 sold)] for a new position at minute m; `after`: the expiry it follows."""
        S = self.index(m)
        ex = [e for e in self.exp if e > (after or self.date)] if after or (self.exp and self.exp[0] <= self.date) else self.exp
        if not ex or not np.isfinite(S):
            return None
        e, st, sg = ex[0], STEP[u], 1 if side > 0 else -1
        atm, cp = int(math.floor(S / st + 0.5) * st), "C" if side > 0 else "P"
        kind, v = OWN.get((sid, u), ("atm", 0))
        K = atm - sg * v if kind == "itm" else atm + sg * v if kind == "otm" else atm
        if kind == "prem":                                # the option whose price is nearest v, at the money or deeper
            c = [(abs(x[1] - v), k[1]) for k in self.q if k[0] == e and k[2] == cp and (atm - k[1]) * sg >= 0
                 for x in [self.raw(k, m)] if x]
            K = min(c)[1] if c else atm
        out = [((e, float(K), cp), 1)]
        if kind == "spread":
            out.append(((e, float(atm + sg * v), cp), -1))
        return out


def name_of(u: str, legs) -> str:
    n = [f"{datetime.strptime(k[0], '%Y-%m-%d').strftime('%d%b%y').upper()} {int(k[1])} {k[2]}E" for k, _ in legs]
    return f"{u} {n[0]}" + (f" / {n[1].split(' ', 1)[1]} sold" if len(n) > 1 else "")


def fill_minute(u: str, t: int, price: float, reason: str | None, opens: dict) -> int:
    """The minute whose first snapshot prices an index fill in the minute starting at t: that minute when the index trade
    filled at its open, the next one when a level was reached inside it or the trade ended with the bar."""
    k = max(int((t + 19800) // 60 % 1440) - 555, 0)
    if reason == "time":
        return min(k + 1, CLOSE)
    o, s = opens.get(int(t)), SLIP[u]
    if o is not None and min(abs(price - o), abs(price - o - s), abs(price - o + s)) < 0.006:
        return min(k, CLOSE)
    return min(k + 1, CLOSE)


def daily_exit_minute(u: str, doc: dict, day: Day, opens: dict) -> int:
    """A daily-bar trade leaves at the open, or in the first minute the index reached its level that day."""
    if doc["reason"] == "time":
        return CLOSE
    o = opens.get(day.open_t)
    if doc["reason"] not in ("stop", "be_stop", "target", "trail_stop") or (o is not None and abs(doc["exit"] - o) <= SLIP[u] + 0.01):
        return 0
    up = (doc["reason"] == "target") == (doc["side"] > 0)
    for k in range(CLOSE + 1):
        if day.at[k] >= 0:
            s = day.index(k)
            if (s >= doc["exit"] - SLIP[u]) if up else (s <= doc["exit"] + SLIP[u]):
                return k
    return CLOSE


def price_doc(doc: dict, days: dict, opens: dict, live: str | None) -> tuple[list[dict], str | None]:
    """The option trade(s) of one index record: one, and one more for every expiry it was held past. Returns (records, why it
    or its end could not be priced). `days`: the recorded sessions from its entry on; `live`: the session still being
    recorded, where a minute that is not there yet may still come."""
    mkt, u, d0 = doc["mkt"], UNDER[doc["mkt"]], doc["date"]
    if d0 not in days:
        return [], None if d0 == live else "no option quotes recorded that day"
    first, ended = days[d0], not doc["open"]
    if mkt == "NIFTY_D":
        m0 = 0
    elif doc["acct"].startswith("LS-"):                   # these fill at the open of their minute by rule
        m0 = min(max(int((doc["entry_t"] + 19800) // 60 % 1440) - 555, 0), CLOSE)
    else:
        m0 = fill_minute(u, doc["entry_t"], doc["entry"], None, opens)
    if m0 >= CLOSE:
        return [], "the signal came at the close: no option could be bought"
    s0 = first.snap(m0)
    if s0 < 0:
        return [], None if d0 == live and first.upto < m0 else "no option quotes in those minutes"
    out: list[dict] = []

    def buy(day: Day, m: int, after: str | None = None):
        """(legs, what each cost, estimated?) or None."""
        legs, px, est = day.contracts(doc["acct"], u, doc["side"], m, after), [], False
        for k, q in legs or ():
            x, e = day.quote(k, m)
            if x is None:
                return None
            px.append(x[1] + TICK if q > 0 else max(x[0] - TICK, TICK))
            est |= e
        return (legs, px, est) if px and sum(q * p for (_, q), p in zip(legs, px)) > 0 else None

    def sell(day: Day, legs, m: int, slip: float = TICK):
        px, est = [], False
        for k, q in legs:
            x, e = day.quote(k, m)
            if x is None:
                return None
            px.append(max(x[0] - slip, 0.0) if q > 0 else x[1] + slip)
            est |= e
        return px, est

    def write(pos, t_in: int, d_in: str, t_out: int | None, d_out: str, sold, why: str) -> None:
        (legs, bought, est0), (got, est1), lot = pos, sold, LOT[u]
        en = round(sum(q * p for (_, q), p in zip(legs, bought)), 2)
        ex = round(sum(q * p for (_, q), p in zip(legs, got)), 2)
        cost = sum(fees(b, s, lot) if q > 0 else fees(s, b, lot) for (_, q), b, s in zip(legs, bought, got)) / lot
        unit = round(min(max(0.5 * abs(doc["entry"] - doc["stop"]) if doc.get("stop") is not None else en, TICK), max(en, TICK)), 4)
        say = f"{doc.get('setup') or ''} · index {WORD[doc['side']]} {doc['entry']:,.0f}"
        say += f", stop {doc['stop']:,.0f}" if doc.get("stop") is not None else ""
        say += f", target {doc['target']:,.0f}" if doc.get("target") is not None else ""
        say += (" · next expiry" if out else "") + (" · estimated price" if est0 or est1 else "")
        out.append({"_id": f"{doc['_id']}{SUFFIX}" + (f"#{len(out) + 1}" if out else ""), "of": doc["_id"], "acct": doc["acct"],
                    "book": doc["book"] + SUFFIX, "mkt": mkt + SUFFIX, "sym": name_of(u, legs), "variant": doc.get("variant"),
                    "setup": say, "side": 1, "date": d_in, "entry_t": t_in, "exit_t": t_out, "exit_date": d_out, "entry": en,
                    "stop": None, "target": None, "exit": ex, "last": ex, "reason": why, "unit": unit, "r_net": (ex - en - cost) / unit,
                    "r_gross": (ex - en) / unit, "cost_r": cost / unit, "open": t_out is None, "rank": doc.get("rank")})

    pos = buy(first, s0)
    if pos is None:
        return [], "no two-sided option quote at the entry"
    t_in, d_in = first.open_t + 60 * s0, d0
    held = [d for d in sorted(days) if d0 <= d and (not ended or d <= doc["exit_date"])]
    for d in held:
        day, m1 = days[d], None
        if ended and d == doc["exit_date"]:
            m1 = daily_exit_minute(u, doc, day, opens) if mkt == "NIFTY_D" else fill_minute(u, doc["exit_t"], doc["exit"], doc["reason"], opens)
            m1 = max(m1, s0 + 1) if d == d0 else m1
        exp = pos[0][0][0][0]
        if exp <= d and (m1 is None or m1 > ROLL) and (day.upto >= ROLL or d != live):      # still held at 15:10 of its expiry day
            m = day.after(ROLL)
            sold, new = sell(day, pos[0], m), buy(day, m, exp)
            if sold is None or new is None:
                return out, "no option quote at the change of expiry"
            write(pos, t_in, d_in, day.open_t + 60 * m, d, sold, "expiry")
            pos, t_in, d_in = new, day.open_t + 60 * m, d
        if m1 is not None:
            m = day.snap(m1)
            if m < 0 and d == live and day.upto < m1:
                m1 = None                                 # that minute's quote is not recorded yet: still held, for now
            else:
                m = m if m >= 0 else day.after(m1)
                sold = sell(day, pos[0], m)
                if sold is None:
                    return out, "no option quote at the exit"
                write(pos, t_in, d_in, day.open_t + 60 * m, d, sold, doc["reason"])
                return out, None
        if d == held[-1] and m1 is None:
            now = sell(day, pos[0], day.upto, 0.0)        # marked at the last bid
            if now is None:
                return out, "no option quote now"
            if ended and doc["exit_date"] != live:        # its last day was not recorded: closed at the last quote there is
                write(pos, t_in, d_in, day.open_t + 60 * day.upto, d, (now[0], True), doc["reason"])
            else:
                write(pos, t_in, d_in, None, d, now, "open")
    return out, None


def _files(u: str) -> dict:
    out: dict = {}
    for p in CHAINS[u].glob("*.jsonl*"):
        if p.suffix == ".gz" or p.name[:10] not in out:
            out[p.name[:10]] = p
    return out


def _dead(d: dict, why: str) -> dict:
    """An index record whose option can never be priced: kept as a trade not taken, so it is not tried again every minute."""
    return {"_id": d["_id"] + SUFFIX, "of": d["_id"], "acct": d["acct"], "book": d["book"] + SUFFIX, "mkt": d["mkt"] + SUFFIX,
            "sym": UNDER[d["mkt"]], "variant": d.get("variant"), "setup": d.get("setup"), "side": 1, "date": d["date"],
            "entry_t": d["entry_t"], "exit_t": d["exit_t"], "exit_date": d["exit_date"], "entry": 0.0, "stop": None, "target": None,
            "exit": 0.0, "last": 0.0, "reason": d["reason"], "unit": 0.0, "r_net": 0.0, "r_gross": 0.0, "cost_r": 0.0, "open": False,
            "rank": None, "no_quote": why}


def run(db, bars: dict, now: datetime | None = None) -> dict:
    """Bring every option record up to its index record. `bars`: {"NIFTY": Minutes, "BANKNIFTY": Minutes}, the cycle's own.
    Option records whose index record is sealed are final; the rest are written anew each time, as the desk's own books are."""
    import ze_opt as O
    now = now or datetime.now(IST)
    today, T, on = now.date().isoformat(), db.premium_trades, markets()
    info: dict = {"written": 0, "older": 0, "why": {}, "touched": set()}
    for u in sorted({UNDER[m] for m in on}):
        mine = [m for m in on if UNDER[m] == u]
        ixo, files, b = [m + SUFFIX for m in mine], _files(u), bars[u]
        live = today if now.strftime("%H:%M") < "15:32" else None
        since = max(min(files), datetime.fromtimestamp(int(b.t[0]), IST).date().isoformat())
        done = {d["of"] for d in T.find({"mkt": {"$in": ixo}, "end": True}, {"of": 1})}
        docs = [d for d in T.find({"mkt": {"$in": mine}, "date": {"$gte": min(files)}}) if d["_id"] not in done]
        info["older"] += sum(d["date"] < since for d in docs)      # before this cycle's index bars: the backfill's work
        docs = [d for d in docs if d["date"] >= since]
        loose = {d["_id"]: d["acct"] for d in T.find({"mkt": {"$in": ixo}, "sealed": False}, {"acct": 1})}
        if not docs and not loose:
            continue
        need = {x for d in docs for x in files if d["date"] <= x and (d["open"] or x <= d["exit_date"])}
        days = {}
        for x in sorted(need):
            c = O.load_day(files[x])
            if c is not None:
                days[x] = Day(c)
        ts = {int(t) for d in docs for t in (d["entry_t"], d.get("exit_t")) if t} | {x.open_t for x in days.values()}
        opens = {t: float(b.o[i]) for t, i in zip(sorted(ts), np.searchsorted(b.t, sorted(ts))) if i < len(b.t) and int(b.t[i]) == t}
        new = []
        for d in docs:
            again = False
            try:
                rows, why = price_doc(d, days, opens, live)
            except Exception as exc:  # noqa: BLE001 - one record must not stop the others; it is tried again
                log.exception("%s", d["_id"])
                rows, why, again = [], str(exc)[:120], True
            if why:
                info["why"][why] = info["why"].get(why, 0) + 1
            end = bool(d.get("sealed")) and not again and (why is not None or bool(rows) and not rows[-1]["open"])
            if end and not rows:
                rows = [_dead(d, why or "not priced")]
            new += [{**r, "sealed": end, "end": end and r is rows[-1], "qty": 0, "pnl": 0.0, "skip": None, "rate": 1.0} for r in rows]
            info["touched"].add(d["acct"])
        info["touched"] |= set(loose.values())
        if loose:
            T.delete_many({"_id": {"$in": list(loose)}})
        if new:
            T.insert_many(new, ordered=False)
        info["written"] += len(new)
    return info


def backfill() -> None:
    """Every index record since the desk's start, priced once (run by hand when a market is switched over)."""
    import feeds as F
    import ledger as L
    from settings import PAPER_START
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    now, db = datetime.now(IST), L.database()
    out = run(db, {u: F.index_market(u, PAPER_START - timedelta(days=5), None, now)[0] for u in LOT}, now)
    L.update_accounts(db, sorted(out["touched"]))
    print(f"markets {markets()}: {out['written']} option records for {len(out['touched'])} accounts; not priced: {out['why']}")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["backfill"]:
        backfill()
    else:
        sys.exit(__doc__)
