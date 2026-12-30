"""Top 20 BTC Options, Round 123: the rules and the accounts (31 Dec 2026).

The owner's ask (31 Dec 2026): "add these top 20 strategies of round 123 to paper trading in the premium strategies module". They are the 20 highest scores
among the 100 versions kept after round 123 of a search on Delta's 1-minute option prices of 29 December 2024 - 21 June 2026 (6,155,000 versions tried). Its
last rounds look for bigger winning days and smaller losing days. Most are developments of the accounts of round 117
(btc_r117). Nothing is proven; only the trades from start.START_T on count. Never re-tune them.

  rule      one signal with its option, stops and exits (rows.json, "rules"). It runs on its own, one trade after another, whether an account takes
            its trades or not: a call on an up signal, a put on a down signal (two rules buy both, a strangle).
  account   24 rules that share one sum of money (rows.json, "accounts"). When a rule buys, the account puts its share of the money into that option,
            premium paid in full, whole contracts, never more than Delta's book usually shows (that limit is shared by its rules on the same contract)
            and never more than the account's own limit for open options.
  day rules every fifth minute the account is worth what its options could be sold for. Once an Indian calendar day stands at the account's own profit
            stop (+7.5% to +20%; two accounts have none) or, for four of them, at its loss stop, everything is sold on the next minute and nothing is
            bought until midnight.

Bought at the ask of the minute after the signal's candle closes, sold at the bid of the minute after the exit is decided, Delta's fees with GST; what is
held to expiry is paid out on the average of the index's last 30 minutes, as Delta does. sig.py and ind.py are the search's own code, engine.py is the
desk's option engine. Paper only: nothing here can reach a broker."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from btc_r123 import engine as E
from btc_r123 import sig as G

ROWS = json.loads((Path(__file__).parent / "rows.json").read_text(encoding="utf-8"))
RULES = [(sid, card) for sid, card in ROWS["rules"]]
ACCOUNTS = {a["id"]: a for a in ROWS["accounts"]}
MKT, CV, IST = "BTC_OPT", E.CV["BTC"], 19800
WAIT_S = 180                     # a signal with no quotes on its own minute is used on the next snapshot within this time
LISTED_S = 1800                  # a contract must have been quoted this long before it may be bought
CAP, CAP_CHEAP, CHEAP = 7500, 2000, 10.0      # contracts Delta's book usually shows; fewer of an option under $10
STEP = 300                       # the account is valued every fifth minute
NAMES = {"bollinger": "Bollinger", "orb": "Opening range", "ema_cross": "EMA cross", "ichimoku": "Ichimoku cloud", "prev_day_break": "Yesterday's high/low",
         "rsi": "RSI turn", "range_expansion": "Big candle", "time": "Clock", "cci": "CCI", "mfi": "MFI turn", "macd": "MACD", "stochastic": "Stochastic",
         "donchian": "Donchian", "pivot": "Pivot break", "vol_breakout": "Volatility breakout", "consecutive": "Candles in a row", "keltner": "Keltner",
         "candle": "Candle pattern", "sweep_reclaim": "Sweep and reclaim", "vwap": "VWAP", "volume_spike": "Volume spike", "adx_di": "ADX direction",
         "heikin_ashi": "Heikin Ashi", "awesome": "Awesome oscillator"}


def _utc(t: int) -> datetime:
    return datetime.fromtimestamp(t, timezone.utc)


def day_of(t: int) -> str:
    """The Indian calendar day of a time."""
    return _utc(int(t) + IST).date().isoformat()


def _iso(n: int) -> str:
    return _utc(n * 86400).date().isoformat()


# -- the index as the search's signal code reads it --------------------------------------------------------------------------------------------

class Index:
    """Delta's BTC index: consecutive minutes of the last weeks, and every hour since March 2024. Bars under an hour come from the first, the others from
    the second. `m`, `h`: rows (start, open, high, low, close, volume)."""

    def __init__(self, m: np.ndarray, h: np.ndarray):
        if not len(m) or np.any(np.diff(m[:, 0]) != 60):
            raise RuntimeError("the stored index minutes have a hole")
        self.t0, self.n = int(m[0, 0]), len(m)
        self.o, self.h, self.l, self.c, self.v = (np.asarray(m[:, i], np.float32).astype(np.float64) for i in range(1, 6))      # the search's precision
        self.t = self.t0 + 60 * np.arange(self.n, dtype=np.int64)
        self.upto = self.t0 + 60 * self.n                                   # the close of the last finished minute
        a = max(int(h[-1, 0]) + 3600 if len(h) else 0, -(-self.t0 // 3600) * 3600)
        i, k = (a - self.t0) // 60, max((self.upto - a) // 3600, 0)
        if k:                                                               # hours the desk has not stored yet
            o, hi, lo, c, v = (x[i:i + k * 60].reshape(k, 60) for x in (self.o, self.h, self.l, self.c, self.v))
            h = np.concatenate([h, np.column_stack([a + 3600 * np.arange(k), o[:, 0], hi.max(1), lo.min(1), c[:, -1], v.sum(1)])])
        if not len(h) or np.any(np.diff(h[:, 0]) != 3600):
            raise RuntimeError("the stored index hours have a hole")
        self.ht = h[:, 0].astype(np.int64)
        self.hc = [np.asarray(h[:, i], np.float32).astype(np.float64) for i in range(1, 6)]
        self._bars: dict = {}

    def i(self, t):
        return (np.asarray(t, np.int64) - self.t0) // 60

    def close_at(self, t: int) -> float:
        """Close of the minute that starts at t."""
        i = (int(t) - self.t0) // 60
        if not 0 <= i < self.n:
            raise RuntimeError(f"no index minute {_utc(int(t)):%d %b %H:%M}")
        return float(self.c[i])

    def bars(self, tf: int) -> dict:
        if tf not in self._bars:
            unit, t, cols = (60, self.t, (self.o, self.h, self.l, self.c, self.v)) if tf < 60 else (3600, self.ht, self.hc)
            q, step = tf * 60 // unit, tf * 60
            i = int(-t[0] % step // unit)
            m = max((len(t) - i) // q, 0)
            o, h, l, c, v = (x[i:i + m * q].reshape(m, q) for x in cols)
            self._bars[tf] = {"t_close": t[i:i + m * q:q] + step, "o": o[:, 0].copy(), "h": h.max(1), "l": l.min(1), "c": c[:, -1].copy(), "v": v.sum(1)}
        return self._bars[tf]


# -- which contract ----------------------------------------------------------------------------------------------------------------------------

def _ncdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs(call: bool, s: float, k: float, y: float, v: float) -> float:
    q = v * math.sqrt(y)
    a = (math.log(s / k) + 0.5 * v * v * y) / q
    return s * _ncdf(a) - k * _ncdf(a - q) if call else k * _ncdf(q - a) - s * _ncdf(-a)


def implied(call: bool, s: float, k: float, y: float, price: float) -> float:
    lo, hi = 0.01, 5.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if _bs(call, s, k, y, mid) > price else (mid, hi)
    return 0.5 * (lo + hi)


def hour_iv(ch: E.Chain, spot: float) -> float | None:
    """Implied volatility of the at-the-money call of the nearest expiry with two hours left or more."""
    side: dict = {}
    for sym in ch.rows:
        typ, _, x, exp = E.parse(sym)
        m = ch.mark(sym)
        if typ == "C" and exp >= ch.t + 7200 and m is not None and m > 0:
            side.setdefault(exp, []).append((abs(x - spot), x, m))
    if not side:
        return None
    exp = min(side)
    _, x, m = min(side[exp])
    return implied(True, spot, x, max((exp - ch.t) / (365.0 * 86400), 1e-5), m)


class Board:
    """The contracts of one snapshot that were quoted half an hour before (`old`; None: not known), by settlement time and type, each side by strike."""

    def __init__(self, ch: E.Chain, old: frozenset | None):
        self.ch, self.by = ch, {}
        for sym in ch.rows:
            if old is None or sym in old:
                typ, _, k, exp = E.parse(sym)
                self.by.setdefault(exp, {"C": [], "P": []})[typ].append((k, sym))
        for x in self.by.values():
            x["C"].sort()
            x["P"].sort()
        self.expiries = sorted(self.by)

    def expiry(self, x: dict, t: int) -> int | None:
        """The settlement time to trade."""
        mode, have = x.get("mode", "daily"), self.expiries
        if mode in ("daily", "next_daily"):
            e = [q for q in have if q >= t + float(x.get("min_hours", 6) or 0) * 3600]
            n = 1 if mode == "next_daily" else 0
            return e[n] if len(e) > n else None
        if mode in ("weekly", "monthly"):
            for q in have:
                d = _utc(q)
                if q >= t + float(x.get("min_days", 2) or 0) * 86400 and d.weekday() == 4 and (mode == "weekly" or (d + timedelta(days=7)).month != d.month):
                    return q
            return None
        e = [q for q in have if q >= t + 3600]
        want = t + float(x.get("value", 7)) * 86400
        return min(e, key=lambda q: (abs(q - want), q)) if e else None

    def strike(self, exp: int, call: bool, st: dict, t: int, s: float) -> str | None:
        side = self.by[exp]["C" if call else "P"]
        if not side:
            return None
        ks, ch = [k for k, _ in side], self.ch
        near = lambda x: min(range(len(ks)), key=lambda j: (abs(ks[j] - x), j))                            # noqa: E731
        i, mode, v = near(s), st.get("mode", "atm"), float(st.get("value", 0) or 0)
        if mode in ("otm_steps", "itm_steps"):
            n = int(round(v)) * (1 if mode == "otm_steps" else -1) * (1 if call else -1)
            i = min(max(i + n, 0), len(ks) - 1)
        elif mode == "otm_pct":
            i = near(s * (1 + v / 100 if call else 1 - v / 100))
        elif mode == "premium":                                             # the one whose price is nearest to so many dollars
            q = [(abs(m - v), j) for j, (_, sym) in enumerate(side) if (m := ch.mark(sym)) is not None]
            if not q:
                return None
            i = min(q)[1]
        elif mode == "delta":
            m, y = ch.mark(side[i][1]), max((exp - t) / (365.0 * 86400), 1e-5)
            if m is not None and m > 0:
                vol = implied(call, s, ks[i], y, m)
                d = [_ncdf((math.log(s / k) + 0.5 * vol * vol * y) / (vol * math.sqrt(y))) - (0.0 if call else 1.0) for k in ks]
                i = min(range(len(ks)), key=lambda j: (abs(abs(d[j]) - abs(v)), j))
        return side[i][1]

    def buys(self, t: int, d: int, opt: dict, spot: float) -> list | None:
        """The options a signal of bar close t buys."""
        exp = self.expiry(opt.get("expiry") or {}, t)
        if exp is None:
            return None
        st, kind = opt.get("strike") or {"mode": "atm"}, opt.get("structure", "single")
        if kind == "straddle":                                              # the nearest strike that has both
            c, p = dict(self.by[exp]["C"]), dict(self.by[exp]["P"])
            both = sorted(set(c) & set(p), key=lambda x: (abs(x - spot), x))
            got = [c[both[0]], p[both[0]]] if both else [None]
        elif kind == "strangle":
            st = st if st.get("mode", "atm") != "atm" else {"mode": "otm_steps", "value": 2}
            got = [self.strike(exp, call, st, t, spot) for call in (True, False)]
        elif d == 0:                                                        # no direction: the call and the put at the money
            got = [self.strike(exp, call, {"mode": "atm"}, t, spot) for call in (True, False)]
        else:
            got = [self.strike(exp, d > 0, st, t, spot)]
        return None if any(q is None for q in got) or (len(got) == 2 and got[0] == got[1]) else got


def _clock(hhmm: str, t: int) -> int:
    """The next time after t that this UTC clock time comes."""
    h, m = map(int, hhmm.split(":"))
    q = t - t % 86400 + (h * 60 + m) * 60
    return q if q > t else q + 86400


def span(minutes: float) -> str:
    n = int(minutes)
    if n >= 2880:
        return f"{n / 1440:.3g} days"
    return f"{n} minutes" if n < 60 else f"{n // 60} h" + (f" {n % 60} min" if n % 60 else "")


# -- one rule on the option engine ---------------------------------------------------------------------------------------------------------------

class Rule(E.Strategy):
    """Its memory (ctx.s): `seen`, the last snapshot it has looked at; `day` and `n`, the UTC day of its last trade and how many it opened that day; `paid`,
    when its last option was paid out at expiry."""

    def __init__(self, sid: str, card: dict, sig: dict, k: Index, start_t: int, desk: dict):
        self.sid, self.card, self.ex, self.sig, self.k, self.start_t, self.desk = sid, card, card["exit"], sig, k, start_t, desk
        g = card["signal"]
        self.what = f"{NAMES.get(g['type'], g['type'])} {g['tf']}"

    def on_snap(self, ctx: E.Ctx) -> None:
        t, s = ctx.t, ctx.s
        seen = s.get("seen", self.start_t - 1)
        s["seen"] = t
        if ctx.pos is not None:
            if not ctx.busy and t > ctx.pos.opened_t:
                why = self.exit_reason(ctx)
                if why:
                    ctx.close(why)
            return
        if ctx.busy:
            return
        i = int(np.searchsorted(self.sig["T"], t, side="right")) - 1
        T = int(self.sig["T"][i]) if i >= 0 else -1
        most = self.card.get("max_trades_per_day")
        if T <= seen or T < self.start_t or T < s.get("paid", 0) + 60 or (most and s.get("day") == T // 86400 and s.get("n", 0) >= most):
            return
        if t - T > WAIT_S:
            ctx.eng.note("signal dropped: no quotes within 3 minutes of it")
            return
        d = int(self.sig["d"][i])
        syms = self.desk["board"](ctx.ch, T).buys(T, d, self.card["option"], self.k.close_at(T - 60))
        if syms is None:
            ctx.eng.note("signal dropped: no contract with enough time left")
            return
        if E.parse(syms[0])[3] - self.before() * 60 <= T:
            ctx.eng.note("signal dropped: the option would have to be sold at once")
            return
        q = {x: float(self.sig[x][i]) for x in ("atr", "lo", "hi")}
        ctx.open([(x, 1, 1) for x in syms], f"{self.what}: {'up' if d > 0 else 'down' if d < 0 else 'both sides'} ({self.sid})",
                 {"T": T, "d": d, **{x: v if math.isfinite(v) else None for x, v in q.items()}})

    def before(self) -> int:
        """Minutes before expiry at which it sells (0: held to expiry)."""
        x = self.ex.get("exit_before_expiry_min")
        return 30 if x is None else int(x)

    def on_open(self, p: E.Position, ch: E.Chain) -> None:
        ex, q, s = self.ex, p.info, self.desk["now"].s
        paid, btc, d = sum(x.entry_px for x in p.legs), self.k.close_at(ch.t - 60), q["d"]
        day = q["T"] // 86400
        s["n"], s["day"] = (s.get("n", 0) + 1 if s.get("day") == day else 1), day
        q["btc"], q["paid"], q["top"] = btc, paid, 0.0
        us, ut, text = ex.get("underlying_stop"), ex.get("underlying_target"), p.setup
        if d and (us or ut):                                                # bitcoin's own stop and target, from the index at the fill
            a, away = q["atr"] or btc * 0.005, 0.0
            if us:
                away = {"pct": btc * us["value"] / 100, "atr": a * us["value"]}.get(us["mode"])
                if away is None:                                            # the other end of the signal bar
                    away = max(btc - q["lo"] if d > 0 else q["hi"] - btc, btc * 0.0005)
                q["btc_stop"] = btc - d * away
                text += f" · bitcoin stop {q['btc_stop']:,.0f}"
            if ut:
                q["btc_target"] = btc + d * {"pct": btc * ut["value"] / 100, "atr": a * ut["value"]}.get(ut["mode"], ut["value"] * (away or a))
                text += f" · bitcoin target {q['btc_target']:,.0f}"
        p.setup = f"{text} · BTC {btc:,.0f}"
        sl, tp = ex.get("premium_stop_pct"), ex.get("premium_target_pct")
        p.stop = round(paid * (1 - sl / 100), 4) if sl else None
        p.target = round(paid * (1 + tp / 100), 4) if tp else None

    def on_close(self, p: E.Position, ch: E.Chain) -> None:
        if any(x.why == "expiry" for x in p.legs):
            self.desk["now"].s["paid"] = E.parse(p.legs[0].sym)[3]

    def exit_reason(self, ctx: E.Ctx) -> str | None:
        ex, p, t = self.ex, ctx.pos, ctx.t
        q = p.info
        T, d, paid, btc = q["T"], q["d"], q["paid"], self.k.close_at(t - 60)
        if "btc_stop" in q and d * (btc - q["btc_stop"]) <= 0:
            return "bitcoin stop"
        if "btc_target" in q and d * (btc - q["btc_target"]) >= 0:
            return "bitcoin target"
        m = [ctx.ch.mark(x.sym) for x in p.legs]
        if all(x is not None for x in m):
            v, sl, tp, tr = sum(m), ex.get("premium_stop_pct"), ex.get("premium_target_pct"), ex.get("trail_pct")
            if sl and v <= paid * (1 - sl / 100):
                return "stop"
            if tp and v >= paid * (1 + tp / 100):
                return "target"
            if tr:
                q["top"] = max(q["top"], v)
                if q["top"] >= paid * (1 + float(ex.get("trail_after_pct") or 0) / 100) and v <= q["top"] * (1 - tr / 100):
                    return f"trailing stop, {tr:g}% under its best price"
        if ex.get("opposite_signal") and d:
            raw = self.sig["rawS" if d > 0 else "rawL"]
            j = int(np.searchsorted(raw, T, side="right"))
            if j < len(raw) and raw[j] <= t:
                return "opposite signal"
        if ex.get("max_hold_min") and t >= T + ex["max_hold_min"] * 60:
            return f"held {span(ex['max_hold_min'])}"
        if ex.get("exit_time") and t >= _clock(ex["exit_time"], T):
            return f"out at {ex['exit_time']} UTC"
        if self.before() and t >= E.parse(p.legs[0].sym)[3] - self.before() * 60:
            return f"{self.before()} minutes before expiry"
        return None


class RuleEngine(E.Engine):
    """What is held to expiry settles on the average of the index's last 30 minutes before it, as Delta settles."""

    def _settle(self, ch, prev):
        if self.pos is not None and any(x.open and E.parse(x.sym)[3] <= ch.t for x in self.pos.legs):
            k, exp = self.strat.k, E.parse(self.pos.legs[0].sym)[3]
            i = (exp - k.t0) // 60
            mean = float(k.c[i - 30:i].mean())
            ch = E.Chain({"t": ch.t, "s": mean, "q": []})
            super()._settle(ch, E.Chain({"t": exp, "s": mean, "q": []}))
            return
        super()._settle(ch, prev)


# -- the records of trades (the desk's own fields, dx_desk.to_doc), days and money in India's calendar and rupees --------------------------------------

def _n(x):
    return None if x is None else round(float(x), 6)


def _name(sym: str) -> tuple[str, str]:
    typ, _, k, d = sym.split("-")
    return datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2])).strftime("%d %b"), f"bought {k} {typ}"


def to_doc(acct: str, j: int, qty: int, rate: float, tr: dict, last_t: int) -> dict:
    risk, legs = max(float(tr["risk"] or 0.0), 1e-6), [_name(x["sym"]) for x in tr["legs"]]
    d = {
        "_id": f"{acct}|{MKT}|{tr['entry_t']}|s{j + 1}", "acct": acct, "book": f"{acct}|{MKT}", "mkt": MKT,
        "sym": f"BTC {legs[0][0]}: " + " + ".join(x for _, x in legs), "variant": ACCOUNTS[acct]["version"], "setup": tr["setup"], "side": 1,
        "date": day_of(tr["entry_t"]), "entry_t": int(tr["entry_t"]), "exit_t": None if tr["open"] else int(tr["exit_t"]),
        "exit_date": day_of(last_t if tr["open"] else tr["exit_t"]), "entry": round(abs(float(tr["credit"])), 6), "stop": _n(tr.get("stop")), "target": _n(tr.get("target")),
        "exit": None if tr["open"] else _n(sum(x["exit"] or 0.0 for x in tr["legs"])), "reason": tr["reason"], "unit": round(risk, 6),
        "r_net": round(tr["net"] / risk, 6), "r_gross": round(tr["gross"] / risk, 6), "cost_r": round(tr["fees"] / risk, 6), "open": bool(tr["open"]),
        "last": _n(abs(tr["last"])) if tr["open"] and tr["last"] is not None else None, "rank": j, "margin_unit": round(float(tr["margin"] or 0.0), 6) or None,
        "legs": tr["legs"], "und": "BTC", "net_usd_unit": round(tr["net"], 6), "info": {k: v for k, v in (tr.get("info") or {}).items()}, "fixed_qty": qty,
        "qty": qty, "paper_qty": None, "over_limit": None, "skip": None, "rate": rate, "sealed": not tr["open"]}
    d["pnl"] = round(qty * d["r_net"] * d["unit"] * rate, 2)                 # as the desk's ledger works it out
    return d


# -- one account: its rules share the money -----------------------------------------------------------------------------------------------------

def new_account(capital: float, start_t: int) -> dict:
    """C: the money after every finished trade. V0: what the account was worth when the day began. days: [day, result as a share, worth in rupees at its end, how it ended, minute of that]."""
    return {"C": capital, "pos": {}, "n": 0, "skipped": 0, "sig": {}, "closed": 0, "wins": 0, "won": 0.0, "lost": 0.0, "by_day": {}, "last_entry": None,
            "n_day": [None, 0], "mark": (start_t - 60) // STEP, "day": (start_t - 60 + IST) // 86400, "V0": capital, "end": None, "act": False, "days": []}


def worth(a: dict, team: list, engs: list, ch: E.Chain) -> tuple[float, bool]:
    """(the account's money if everything were sold at this snapshot's bids, after fees; False if a contract is not among the recorded quotes)."""
    v, sure = a["C"], True
    for j, q in a["pos"].items():
        p, x = engs[team[int(j)][0]].pos, 0.0
        if p is None or p.opened_t != q["t"]:
            raise RuntimeError("an account holds a trade its rule does not have")
        for leg in p.legs:
            if leg.open and leg.sym not in ch.rows:
                x = None
                break
            px = leg.exit_px if not leg.open else ch.bid(leg.sym) or 0.0
            x += (px - leg.entry_px) * CV - leg.fees - (E.fee(px, ch.spot, CV) if leg.open else 0.0)
        if x is None:
            sure = False                                                     # its last known value; no day rule acts on that
        else:
            q["v"] = x * q["qty"] * q["rate"]
        v += q.get("v", 0.0)
    return v, sure


def mark(a: dict, team: list, k: list, engs: list, ch: E.Chain) -> None:
    """The account at every fifth minute: a new day begins at 18:30 UTC, else its day rules are looked at."""
    m = (ch.t - 60) // STEP
    if m <= a["mark"]:
        return
    a["mark"] = m
    v, sure = worth(a, team, engs, ch)
    day = (m * STEP + IST) // 86400
    if day > a["day"]:
        if a["act"]:
            a["days"].append([_iso(a["day"]), round(v / a["V0"] - 1, 8), round(v, 2), *(a["end"] or [None, None])])
        a.update(day=day, V0=v, end=None, act=bool(a["pos"]))
        return
    if a["end"] is not None or not sure:
        return
    lock, lim, flat = k[0] / 100, k[1] / 100, k[3] > 0
    why = (f"the day stood at +{k[0]:g}%" if lock > 0 and v >= a["V0"] * (1 + lock) else f"the day stood at -{k[1]:g}%" if lim > 0 and v <= a["V0"] * (1 - lim)
           else "sold before midnight" if flat and a["pos"] and (m * STEP + IST) % 86400 >= 86400 - STEP else None)
    if why:
        a["end"] = [why, ch.t]
        for q in a["pos"].values():
            q["out"] = why


def _book(a: dict, d: dict) -> None:
    """A finished trade goes into the account."""
    a["C"] = round(a["C"] + d["pnl"], 2)
    a["closed"] += 1
    a["wins"] += int(d["pnl"] > 0)
    a["won"], a["lost"] = round(a["won"] + max(d["pnl"], 0.0), 2), round(a["lost"] + max(-d["pnl"], 0.0), 2)
    a["by_day"][d["exit_date"]] = round(a["by_day"].get(d["exit_date"], 0.0) + d["pnl"], 2)
    a["act"] = True


def sell_out(acct: str, a: dict, team: list, engs: list, ch: E.Chain) -> list:
    """What a day rule wants sold, at this snapshot's bids. A contract without a bid waits for the next snapshot that has one."""
    docs = []
    for j in [j for j, q in a["pos"].items() if q.get("out")]:
        q, p = a["pos"][j], engs[team[int(j)][0]].pos
        if any(x.open and ch.bid(x.sym) is None for x in p.legs):
            continue
        legs = [replace(x, exit_px=ch.bid(x.sym), exit_t=ch.t, why=q["out"], fees=x.fees + E.fee(ch.bid(x.sym), ch.spot, CV)) if x.open else x for x in p.legs]
        d = to_doc(acct, int(j), q["qty"], q["rate"], E.trade_of(replace(p, legs=legs), "BTC", open_=False), ch.t)
        del a["pos"][j]
        _book(a, d)
        docs.append(d)
    return docs


def closed(acct: str, a: dict, j: int, tr: dict, t: int) -> dict | None:
    """The rule at place j has finished its trade: the account's record of it (None: the account was not in it)."""
    q = a["pos"].get(str(j))
    if q is None or q["t"] != tr["entry_t"]:
        return None
    del a["pos"][str(j)]
    d = to_doc(acct, j, q["qty"], q["rate"], tr, t)
    _book(a, d)
    return d


def opened(a: dict, team: list, k: list, j: int, eng: E.Engine, rate: float) -> None:
    """The rule at place j has just bought: the account puts its share behind it. Rupees; `one` = one contract of every leg."""
    p = eng.pos
    one = sum(x.entry_px for x in p.legs) * CV * rate
    want = team[j][1] * a["C"]
    x = min(want, k[4] * a["C"] - sum(q["cost"] for q in a["pos"].values()))
    cap = (CAP_CHEAP if min(q.entry_px for q in p.legs) < CHEAP else CAP) - sum(q["qty"] for q in a["pos"].values() if q["sym"] == p.legs[0].sym)
    side = p.info["d"]
    if a["end"] is not None:
        n, why = 0, f"done for today: {a['end'][0]}"
    elif (k[2] > 0 and side != 1) or (k[2] < 0 and side != -1):
        n, why = 0, "this account buys only the other side"
    elif x < 0.2 * want or want <= 0:
        n, why = 0, "the account's money was already in other trades"
    else:
        n = int(min(x / one + 1e-9, cap))
        why = None if n > 0 else "the contracts Delta's book shows were already bought" if cap < 1 else "its share does not pay for one contract"
    a["sig"] = {"last_t": p.opened_t, "taken": why is None, "why": why}
    if why:
        a["skipped"] += int(a["end"] is None)
        return
    a["pos"][str(j)] = {"t": p.opened_t, "qty": n, "cost": n * one, "sym": p.legs[0].sym, "rate": rate, "v": 0.0}
    a["n"] += 1
    a["act"], a["last_entry"], today = True, p.opened_t, day_of(p.opened_t)
    a["n_day"] = [today, a["n_day"][1] + 1 if a["n_day"][0] == today else 1]


def account(a: dict, held: list, capital: float, today: str, label: str) -> dict:
    """The account as the desk's ledger would show it after a walk over all of its trades (`held`: the records of its open ones), and its days."""
    positions, running, used = [], 0.0, 0.0
    for d in sorted(held, key=lambda x: (x["entry_t"], x["rank"])):
        cost = round(d["qty"] * d["entry"] * CV * d["rate"], 2)
        running, used = running + d["pnl"], used + cost
        positions.append({"mkt": label, **{q: d[q] for q in ("sym", "side", "qty", "entry", "stop", "target", "last", "pnl", "entry_t", "setup")}, "ccy": "USD",
                          "value": cost, "margin": cost})
    cash, line, top, deep, eq = a["C"], [], capital, 0.0, capital
    for day in sorted(a["by_day"]):
        eq += a["by_day"][day]
        top = max(top, eq)
        deep = max(deep, (top - eq) / top if top > 0 else 0.0)
        line.append([day, round(eq, 2)])
    money, n, days = cash + running, a["closed"] + len(positions), a["days"]
    won, lost = sum(x[1] > 5e-5 for x in days), sum(x[1] < -5e-5 for x in days)
    return {"capital": capital, "equity": round(money, 2), "realised": round(cash - capital, 2), "unrealised": round(running, 2),
            "return_pct": round(100 * (money / capital - 1), 3), "closed": a["closed"], "open": len(positions), "wins": a["wins"],
            "win_rate": round(100 * a["wins"] / a["closed"], 1) if a["closed"] else None, "profit_factor": round(a["won"] / a["lost"], 2) if a["lost"] > 0 else None,
            "max_dd_pct": round(100 * deep, 2), "today_pnl": round(a["by_day"].get(today, 0.0) + running, 2), "skipped": {}, "over_limit": {},
            "by_market": [{"market": label, "trades": n, "pnl": round(money - capital, 2)}] if n else [], "last_trade_t": a["last_entry"],
            "margin_used": round(used, 2), "exposure": round(used, 2), "available_margin": round(cash - used, 2), "positions": positions, "curve": line,
            "own_days": {"won": won, "lost": lost, "flat": len(days) - won - lost, "last": [[x[0], round(100 * x[1], 3), x[2], x[3]] for x in days[-60:]],
                         "today": a["end"][0] if a["end"] else None}}
