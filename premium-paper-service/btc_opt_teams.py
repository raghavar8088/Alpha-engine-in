"""Top Performers BTC Options Backtesting: ten Bitcoin option-buying accounts, each trading a team of 20 to 24 rules with one sum of money,
paper traded forward on Delta Exchange India's real option quotes. Rs 10 lakh each, results reinvested (catalog.TPO).

The owner's ask (27 Dec 2026): "take latest round top 10 strategies, add it to the paper trading in the Premium Strategies module". They are the ten
best accounts of round 63, the last one run, of a search on 20 December 2024 - 22 June 2026 (650,000 versions tried). Chosen on those months, and the
months after them had not been tested when they were put here: nothing is proven, and only the trades from settings.TPO_START_T on test them. Never
re-tune them.

How an account works (as in the search):
  rule      one signal with its option, stops and exits (btc_opt_teams_rows.RULES). It runs on its own, one trade after another, whether an account
            takes them or not: a call on an up signal, a put on a down signal (three rules buy both, a strangle).
  account   its rules share one sum of money. When a rule buys, the account puts its share (0.5% to a few percent of its money) into that option,
            premium paid in full, in whole contracts, never more than Delta's book usually shows (that cap is shared by its rules on the same
            contract) and never more than 97% of its money in open options.
Signals come from finished candles of Delta's BTC index (btc_opt_teams_sig.py is the search's own code); bought at the ask of the minute after the
signal bar closes, sold at the bid of the minute after the exit is decided, Delta's fees with GST; what is held to expiry settles on the average of the
index's last 30 minutes, as Delta does.

`run` is called by dx_cycle.py after the other option books, as its own step. All rules and accounts go on from ONE kept state (dxo_state/
btc_opt_teams.json): the trades are written first and the state last, so a pass that breaks off is simply done again. Paper only: nothing here can
reach a broker."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import time
from datetime import datetime, timedelta, timezone

import numpy as np

import btc_opt_teams_sig as G
import btc_opt_versions as B
import btc_opt_web as W
import catalog as C
import dx_chain as X
import dx_desk as D
import ledger as L
import settings as S
from btc_opt_teams_rows import ACCOUNTS, RULES

import dx_engine as E            # noqa: E402  (found through dx_desk)

log = logging.getLogger("premium.tpo")
MKT, CV = B.MKT, E.CV["BTC"]
STATE = "btc_opt_teams.json"
ROWS = hashlib.md5(repr((RULES, ACCOUNTS)).encode()).hexdigest()        # a state belongs to these rows
IDS = tuple(f"TPO-{n:02d}" for n in range(1, len(ACCOUNTS) + 1))
USE = 0.97                       # the share of the money that may be in open options: the rest stays free for fees
NAMES = {"bollinger": "Bollinger", "orb": "Opening range", "ema_cross": "EMA cross", "ichimoku": "Ichimoku cloud", "prev_day_break": "Yesterday's high/low",
         "rsi": "RSI turn", "range_expansion": "Big candle", "time": "Clock", "cci": "CCI", "mfi": "MFI turn", "macd": "MACD", "stochastic": "Stochastic",
         "donchian": "Donchian", "pivot": "Pivot break", "vol_breakout": "Volatility breakout", "consecutive": "Candles in a row", "keltner": "Keltner"}


def _utc(t: int) -> datetime:
    return datetime.fromtimestamp(t, timezone.utc)


# ── the index as the search's signal code reads it ───────────────────────────────────

class Under:
    """Minutes (btc_opt_versions' store) and the hours since March 2024 (btc_opt_web's): bars under an hour from the first, the others from the second."""

    def __init__(self, k: B.Candles, h: np.ndarray):
        self.k = k
        self.t, self.t0, self.n = k.t, k.t0, k.n
        self.o, self.h, self.l, self.c, self.v = k.o, k.h, k.l, k.c, k.v
        self.ht = h[:, 0].astype(np.int64)
        self.hc = [np.asarray(h[:, i], np.float32).astype(np.float64) for i in range(1, 6)]
        self._bars: dict = {}

    def i(self, t):
        return (np.asarray(t, np.int64) - self.t0) // 60

    def bars(self, tf: int) -> dict:
        if tf not in self._bars:
            unit, t, cols = (60, self.t, (self.o, self.h, self.l, self.c, self.v)) if tf < 60 else (3600, self.ht, self.hc)
            q, step = tf * 60 // unit, tf * 60
            i = int(-t[0] % step // unit)
            m = max((len(t) - i) // q, 0)
            o, h, l, c, v = (x[i:i + m * q].reshape(m, q) for x in cols)
            self._bars[tf] = {"t_close": t[i:i + m * q:q] + step, "o": o[:, 0].copy(), "h": h.max(1), "l": l.min(1), "c": c[:, -1].copy(), "v": v.sum(1)}
        return self._bars[tf]


IV = ("iv_max", "iv_min")


def signals(card: dict, ctx) -> dict:
    """The search's signals, without its implied-volatility filters: those are asked for on the live quotes (Rule._iv_ok)."""
    k = ctx.U
    return G.signals({**card, "filters": [f for f in card.get("filters") or [] if f["type"] not in IV]}, ctx, k.t0, k.t0 + 60 * k.n + 60)


# ── which contract ───────────────────────────────────────────────────────────────────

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


def _expiry(x: dict, t: int, have: list) -> int | None:
    """The settlement time to trade, among those that are quoted."""
    mode = x.get("mode", "daily")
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


def _strike(ch: E.Chain, side: list, call: bool, st: dict, t: int, exp: int, s: float) -> str | None:
    """side: (strike, symbol) of one expiry and type, by strike."""
    if not side:
        return None
    ks = [k for k, _ in side]
    near = lambda x: min(range(len(ks)), key=lambda j: (abs(ks[j] - x), j))                            # noqa: E731
    i, mode, v = near(s), st.get("mode", "atm"), float(st.get("value", 0) or 0)
    if mode in ("otm_steps", "itm_steps"):
        n = int(round(v)) * (1 if mode == "otm_steps" else -1) * (1 if call else -1)
        i = min(max(i + n, 0), len(ks) - 1)
    elif mode == "otm_pct":
        i = near(s * (1 + v / 100 if call else 1 - v / 100))
    elif mode == "delta":
        m, y = ch.mark(side[i][1]), max((exp - t) / (365.0 * 86400), 1e-5)
        if m is not None and m > 0:
            vol = implied(call, s, ks[i], y, m)
            d = [_ncdf((math.log(s / k) + 0.5 * vol * vol * y) / (vol * math.sqrt(y))) - (0.0 if call else 1.0) for k in ks]
            i = min(range(len(ks)), key=lambda j: (abs(abs(d[j]) - abs(v)), j))
    return side[i][1]


def contracts(ch: E.Chain, t: int, d: int, opt: dict, spot: float, old: frozenset | None) -> list | None:
    """The options a signal of bar close t buys."""
    by: dict = {}
    for sym in ch.rows:
        if old is None or sym in old:
            typ, _, k, exp = E.parse(sym)
            by.setdefault(exp, {}).setdefault(typ, []).append((k, sym))
    exp = _expiry(opt.get("expiry") or {}, t, sorted(by))
    if exp is None:
        return None
    st, side = opt.get("strike") or {"mode": "atm"}, {q: sorted(by[exp].get(q) or []) for q in "CP"}
    if opt.get("structure", "single") == "strangle":
        st = st if st.get("mode", "atm") != "atm" else {"mode": "otm_steps", "value": 2}
        got = [_strike(ch, side[q], q == "C", st, t, exp, spot) for q in "CP"]
    else:
        got = [_strike(ch, side["C" if d > 0 else "P"], d > 0, st, t, exp, spot)]
    return None if any(q is None for q in got) else got


def _clock(hhmm: str, t: int) -> int:
    """The next time after t that this UTC clock time comes."""
    h, m = map(int, hhmm.split(":"))
    q = t - t % 86400 + (h * 60 + m) * 60
    return q if q > t else q + 86400


# ── one rule on the option engine ────────────────────────────────────────────────────

class Rule(E.Strategy):
    """Its memory (ctx.s): `seen`, the last snapshot it has looked at; `day` and `n`, the UTC day of its last trade and how many it opened that day."""

    def __init__(self, sid: str, card: dict, ctx, start_t: int, desk: dict):
        self.sid, self.card, self.ex, self.k, self.start_t, self.desk = sid, card, card["exit"], ctx.U.k, start_t, desk
        self.sig = signals(card, ctx)
        self.iv = [f for f in card.get("filters") or [] if f["type"] in IV]
        g = card["signal"]
        self.what = f"{NAMES.get(g['type'], g['type'])} {g['tf']}"

    def _iv_ok(self) -> bool:
        """The at-the-money implied volatility of the last full hour, as the desk noted it."""
        v = self.desk["iv"]
        return all(v is not None and (v <= f["params"]["value"] if f["type"] == "iv_max" else v >= f["params"]["value"]) for f in self.iv)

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
        if T <= seen or T < self.start_t or (most and s.get("day") == T // 86400 and s.get("n", 0) >= most) or not self._iv_ok():
            return
        if t - T > B.SIGNAL_WAIT_S:
            ctx.eng.note("signal dropped: no quotes within 3 minutes of it")
            return
        d = int(self.sig["d"][i])
        syms = contracts(ctx.ch, T, d, self.card["option"], self.k.close_at(T - 60), self.desk["old"](T))
        if syms is None:
            ctx.eng.note("signal dropped: no contract with enough time left")
            return
        q = {x: float(self.sig[x][i]) for x in ("atr", "lo", "hi")}
        ctx.open([(x, 1, 1) for x in syms], f"{self.what}: {'up' if d > 0 else 'down' if d < 0 else 'both sides'} ({self.sid})",
                 {"T": T, "d": d, **{x: v if math.isfinite(v) else None for x, v in q.items()}})

    def on_open(self, p: E.Position, ch: E.Chain) -> None:
        ex, q, s = self.ex, p.info, self.desk["now"].s
        paid, btc, d = sum(x.entry_px for x in p.legs), self.k.close_at(ch.t - 60), q["d"]
        day = q["T"] // 86400
        s["n"], s["day"] = (s.get("n", 0) + 1 if s.get("day") == day else 1), day
        q["btc"], q["paid"], q["top"] = btc, paid, 0.0
        us, ut, text = ex.get("underlying_stop"), ex.get("underlying_target"), p.setup
        if d and (us or ut):                                             # bitcoin's own stop and target, from the index at the fill
            a, away = q["atr"] or btc * 0.005, 0.0
            if us:
                away = {"pct": btc * us["value"] / 100, "atr": a * us["value"]}.get(us["mode"])
                if away is None:                                         # the other end of the signal bar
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
            return f"held {W._span(ex['max_hold_min'])}"
        if ex.get("exit_time") and t >= _clock(ex["exit_time"], T):
            return f"out at {ex['exit_time']} UTC"
        before = ex.get("exit_before_expiry_min")
        before = 30 if before is None else before
        if before and t >= E.parse(p.legs[0].sym)[3] - before * 60:
            return f"{before} minutes before expiry"
        return None


class RuleEngine(B.BookEngine):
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


# ── one account: its rules share the money ───────────────────────────────────────────

def new_account(capital: float) -> dict:
    return {"C": capital, "pos": {}, "n": 0, "skipped": 0, "sig": {}}


def opened(a: dict, team: tuple, k: int, eng: E.Engine, rate: float) -> None:
    """Rule k of the team has just bought: the account puts its share behind it. Rupees; `one` = one contract of every leg."""
    p = eng.pos
    paid = sum(x.entry_px for x in p.legs)
    one = paid * CV * rate
    want = team[k][1] * a["C"]
    x = min(want, USE * a["C"] - sum(q["cost"] for q in a["pos"].values()))
    cap = B.CAP_CHEAP if min(x_.entry_px for x_ in p.legs) < B.CHEAP else B.CAP
    cap -= sum(q["qty"] for q in a["pos"].values() if q["sym"] == p.legs[0].sym)
    n = 0 if x < 0.2 * want else int(min(x / one + 1e-9, cap))
    why = None if n > 0 else "the account's money was already in other trades" if x < 0.2 * want else (
        "the contracts Delta's book shows were already bought" if cap < 1 else "its share does not pay for one contract")
    a["sig"] = {"last_t": p.opened_t, "taken": why is None, "why": why}
    if why:
        a["skipped"] += 1
        return
    a["pos"][str(k)] = {"t": p.opened_t, "qty": n, "cost": n * one, "sym": p.legs[0].sym, "rate": rate}
    a["n"] += 1


def closed(a: dict, k: int, tr: dict) -> int:
    """Rule k's trade is over: the contracts the account had in it (0: it was not in this trade)."""
    q = a["pos"].get(str(k))
    if q is None or q["t"] != tr["entry_t"]:
        return 0
    del a["pos"][str(k)]
    a["C"] += round(q["qty"] * tr["net"] * q["rate"], 2)
    return q["qty"]


def to_doc(acct: str, k: int, qty: int, tr: dict, last_t: int) -> dict:
    return {**D.to_doc(acct, MKT, tr, last_t, k + 1), "rank": k, "fixed_qty": qty, "variant": f"Round 63, #{int(acct[4:])}"}


# ── the desk's cycle ─────────────────────────────────────────────────────────────────

def _load() -> dict | None:
    try:
        return json.loads((D.STATE / STATE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def _save(st: dict) -> None:
    f = D.STATE / STATE
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, f)


def hour_iv(ch: E.Chain, k: B.Candles) -> float | None:
    """Implied volatility of the at-the-money call of the nearest expiry with two hours left or more."""
    s, side = k.close_at(ch.t - 60), {}
    for sym in ch.rows:
        typ, _, x, exp = E.parse(sym)
        m = ch.mark(sym)
        if typ == "C" and exp >= ch.t + 7200 and m is not None and m > 0:
            side.setdefault(exp, []).append((abs(x - s), x, m))
    if not side:
        return None
    exp = min(side)
    _, x, m = min(side[exp])
    return implied(True, s, x, max((exp - ch.t) / (365.0 * 86400), 1e-5), m)


def run(db, now: float | None = None, fetch=B._fetch, fetch_hours=W._fetch_hours) -> dict:
    """One cycle of the ten accounts over the snapshots recorded since their last one."""
    books = [a.id for a in C.ACCOUNTS if a.source == C.TPO]
    now, start, t0 = time.time() if now is None else now, S.TPO_START_T, time.time()
    info: dict = {"books": len(books), "trades": 0, "errors": {}}
    if now < start:                                                      # flat until then; the accounts already show
        info["waiting"] = len(books)
        return info
    try:
        return _run(db, books, now, start, info, fetch, fetch_hours, t0)
    except Exception as exc:  # noqa: BLE001 - nothing was saved: the next cycle does it again
        log.exception("btc_opt_teams")
        info["errors"] = {f"{b}|{MKT}": str(exc)[:200] for b in books}
        return info


def _run(db, books, now, start, info, fetch, fetch_hours, t0) -> dict:
    k = B.candles(now, fetch=fetch)
    if now - k.upto > B.STALE_S:
        info["errors"] = {f"{b}|{MKT}": f"Delta's BTC index candles stop {int(now - k.upto) // 60} minutes ago" for b in books}
    st = _load()
    if st is None:
        if db.premium_trades.find_one({"acct": {"$in": books}}, {"_id": 1}):
            raise RuntimeError("trades are recorded but the kept state is gone: nothing is changed")
        st = {"rows": ROWS, "last_t": start - 120, "iv": None, "e": [None] * len(RULES), "a": {b: new_account(C.ACCOUNT_CAPITAL.get(b, S.CAPITAL)) for b in IDS}}
    if st["rows"] != ROWS:
        raise RuntimeError("the kept state belongs to other rows")
    snaps = X.read_snaps("BTC", st["last_t"] + 1 - B.LISTED_S - 660, k.upto)      # the older ones only say what was quoted by then
    ctx = G.Ctx(Under(k, W.hours(k, fetch_hours)))
    quoted: list = []

    def old(T: int):
        """The contracts quoted half an hour before T (the last snapshot recorded by then, within ten minutes), or None."""
        return next((q for t, q in reversed(quoted) if T - B.LISTED_S - 600 <= t <= T - B.LISTED_S), None)
    desk = {"iv": st["iv"], "old": old, "now": None}
    engs = []
    for (sid, card), d in zip(RULES, st["e"]):
        e = RuleEngine(Rule(sid, card, ctx, start, desk), "BTC", start)
        if d:
            e.load(d)
        e.upto, e.live_cut = k.upto, int(now - D.LATE_S)
        engs.append(e)
    info["signals_s"] = round(time.time() - t0, 1)
    rates = (db.premium_meta.find_one({"_id": "fx"}) or {}).get("rates") or {}
    fallback = rates[max(rates)] if rates else 94.0                       # as the ledger's own
    users: dict = {}                                                      # rule -> the accounts that use it, with its place in each
    for b, team in zip(IDS, ACCOUNTS):
        for j, (r, _) in enumerate(team):
            users.setdefault(r, []).append((b, j))
    docs: dict = {b: [] for b in IDS}
    last = mark_ch = None
    for snap in snaps:
        if snap.get("q"):
            quoted.append((int(snap["t"]), frozenset(q[0] for q in snap["q"])))
            del quoted[:-60]
        if int(snap["t"]) <= st["last_t"]:
            continue
        ch = E.Chain(snap)
        last = ch.t
        if ch.spot is None or not ch.rows:
            continue
        mark_ch = ch
        if ch.t % 3600 == 0:
            desk["iv"] = hour_iv(ch, k)
        new, done = [], []
        for r, e in enumerate(engs):
            if e.pos is None and not e.orders:                            # nothing to fill or to watch: only a new signal matters
                T = e.strat.sig["T"]
                i = int(np.searchsorted(T, ch.t, side="right")) - 1
                if i < 0 or T[i] <= e.s.get("seen", start - 1):
                    e.s["seen"] = max(ch.t, e.s.get("seen", start - 1)) if ch.t >= start else e.s.get("seen", start - 1)
                    e.last_t = ch.t
                    continue
            was = e.pos
            desk["now"] = e
            e.step(snap, ch)
            if e.trades:
                done += [(r, tr) for tr in e.trades]
                e.trades = []
            if e.pos is not None and e.pos is not was:
                new.append(r)
        for r, tr in done:                                                # what ends frees its money first
            for b, j in users[r]:
                n = closed(st["a"][b], j, tr)
                if n:
                    docs[b].append(to_doc(b, j, n, tr, ch.t))
        rate = L._rate(rates, D._day(ch.t), fallback)
        for b, team in zip(IDS, ACCOUNTS):                                # then the new ones, in the order of each account
            for j, (r, _) in enumerate(team):
                if r in new:
                    opened(st["a"][b], team, j, engs[r], rate)
    if last is None:
        return info
    info["last_t"] = last
    day0 = D._day(start)
    for b, team in zip(IDS, ACCOUNTS):
        a = st["a"][b]
        for j, q in a["pos"].items():
            docs[b].append(to_doc(b, int(j), q["qty"], engs[team[int(j)][0]].open_trade(mark_ch or E.Chain({"t": last, "s": None, "q": []})), last))
        info["trades"] += L.persist(db, b, MKT, docs[b], day0, D.SEALED_ALL, True)
    L.update_accounts(db, books)
    for b in IDS:
        s, today = st["a"][b]["sig"], D._day(last)
        n = db.premium_trades.count_documents({"acct": b, "date": today})
        db.premium_books.update_one({"_id": f"{b}|{MKT}"}, {"$set": {"signal": {
            "last_t": s.get("last_t"), "today": bool(s) and D._day(s["last_t"]) == today, "taken": s.get("taken"), "why": s.get("why"), "n_today": n,
            "notes": {"trades not taken": st["a"][b]["skipped"]}}, "signal_at": datetime.now(timezone.utc)}}, upsert=True)
    st.update(last_t=last, iv=desk["iv"], e=[e.dump() for e in engs])
    _save(st)
    info["took_s"] = round(time.time() - t0, 1)
    return info
