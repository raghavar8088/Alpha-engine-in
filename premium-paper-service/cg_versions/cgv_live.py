"""Crypto, Gold and Equity intraday, paper trading from Monday 28 Dec 2026 (the owner's order of 27 Dec): two sets of accounts per tab, beside the desk's own.

  set "o"  the strategies of the tab's Backtested Results, each on a fresh account from 28 Dec: the original's own trades, as the desk records them
  set "v"  the 10 optimized versions of each: the original's signals, with the version's own filter, entry and way out (cgv_core.py - the code that made
           the two-year test). The settings were fixed on 27 Dec 2026 (book.json) and are never changed.

Every few minutes one short run reads the originals' trades (premium_trades; read only) and the prices the app records (Delta's one-minute candles, the option
quotes, NSE's five-minute candles), works out every trade of the days that are not finished yet, and writes small files the page reads. Nothing here writes to
the desk's records, talks to an exchange or a broker, or can place an order: the accounts exist only in these files.

A run is a plain recalculation: stopped, late or run twice, it gives the same trades. A day becomes final for an account the first time a `final` run finds
all its trades of that day closed.

usage: python cgv_live.py crypto gold equity [final]        python cgv_live.py status"""
from __future__ import annotations

import gzip
import json
import math
import os
import pickle
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

import cgv_core as K

IST = timezone(timedelta(hours=5, minutes=30))
HERE = Path(__file__).resolve().parent
START = os.getenv("CGV_START", "2026-12-28")
OUT = Path(os.getenv("CGV_OUT", "/data/intraday/fno_versions"))           # the folder the page's route serves; this job's own names in it
KEEP = Path(os.getenv("CGV_STATE", "/data/intraday/cg_versions"))         # what this job remembers
DATA = Path(os.getenv("PREMIUM_DATA_DIR", "/data/premium"))
FEED = os.getenv("PREMIUM_BACKEND_URL", "http://backend:8080").rstrip("/") + "/api/premium-paper/today-bars?group=stocks&fresh=1"
TABS = {"equity": 100, "crypto": 200, "gold": 300}                        # each tab's hundred of file numbers (btKits.ts)
COINS = (("BTCUSD", "DELTA_BTCUSD"), ("ETHUSD", "DELTA_ETHUSD"), ("XAUTUSD", "DELTA_XAUTUSD"))
NV, DAY, NONE, CV = 10, 86400, K.NONE, .001
SPLIT = (.05, .5, 1., 2., 20.)
FIELDS = ("a", "sym", "side", "qty", "en", "ex", "t", "xt", "pnl", "why", "over", "skip")
SHARDS = {"o": 24, "v": 90}
SAY = {"open": "open", "max_hold": "longest hold"}


def day_no(t) -> np.ndarray:
    return (np.asarray(t, "i8") + 19800) // DAY


def start_of(day: int) -> int:
    return int(day) * DAY - 19800


def iso(day: int) -> str:
    return (date(1970, 1, 1) + timedelta(days=int(day))).isoformat()


def number(day: str) -> int:
    return (date.fromisoformat(day) - date(1970, 1, 1)).days


# -- prices: one long row of candles, a stretch for each market, as the two-year test has them -------------------------------------------------------------

class Prices:
    def __init__(self):
        self.at, self.name, self.part, self.over = [0], {}, [], []

    def add(self, name, t, o, h, l, c, fu=None, ended=False) -> int:
        n = len(self.over)
        self.name[name] = n
        self.part.append((np.asarray(t, "i8"), *(np.asarray(x, "f4") for x in (o, h, l, c)), np.zeros(len(t), "f4") if fu is None else np.asarray(fu, "f4")))
        self.at.append(self.at[-1] + len(t))
        self.over.append(ended)                                    # this row of prices ended for good (an option that has settled)
        return n

    def close(self):
        z = [np.concatenate([p[k] for p in self.part]) if self.part else np.zeros(0, "f8") for k in range(6)]
        self.T, self.O, self.H, self.L, self.C, self.FU = z
        self.at = np.array(self.at)


def funding(name: str):
    p = DATA / "funding" / f"FUNDING_{name}.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    return np.asarray(d.get("t") or [], "i8"), np.asarray(d.get("o") or [], "f8")


def coins(px: Prices, since: int, until: int):
    """Delta's finished one-minute candles, with what a buyer has paid in funding so far (a share of the price)."""
    for name, folder in COINS:
        ym = datetime.fromtimestamp(since, timezone.utc).strftime("%Y-%m")
        z = [dict(np.load(f)) for f in sorted((DATA / "min1" / folder).glob("????-??.npz")) if f.stem >= ym]
        t, o, h, l, c = (np.concatenate([q[k] for q in z]) if z else np.zeros(0) for k in "tohlc")
        t = t.astype("i8")
        k = (t >= since) & (t + 60 <= until)
        t, o, h, l, c = (q[k] for q in (t, o, h, l, c))
        ft, fo = funding(name)
        fu = np.zeros(len(t))
        i = np.searchsorted(t, ft)
        g = (i < len(t)) & (ft >= since) & (ft % 28800 == 0)
        np.add.at(fu, i[g], fo[g] / 100)
        px.add(name, t, o, h, l, c, np.cumsum(fu))


def shares(px: Prices, names, since: int, until: int) -> list:
    """NSE five-minute candles of these shares: the desk's own panel of finished days, and today's from the app. Returns the sessions."""
    z = np.load(DATA / "stocks" / "panel.npz", allow_pickle=False)
    row = {str(n): i for i, n in enumerate(z["names"])}
    keys = z["days"].astype("i8")
    k0 = int(np.searchsorted(keys, day_no(since)))
    a = {k: z[k][:, k0:] for k in "ohlc"}
    keys = keys[k0:]
    today, live = int(day_no(until)), {}
    if not len(keys) or keys[-1] < today:
        try:
            with urllib.request.urlopen(FEED, timeout=30) as fh:
                live = json.load(fh).get("stocks") or {}
        except Exception as exc:  # noqa: BLE001 - today's trades then wait for the next run
            print("today's share candles:", str(exc)[:120])
    base = keys[:, None] * DAY - 19800 + 33300 + 300 * np.arange(75)[None, :]
    days = [int(d) for d in keys if start_of(d) <= until]
    for n in names:
        t, v = np.zeros(0, "i8"), [np.zeros(0)] * 4
        if n in row:
            v = [a[k][row[n]] for k in "ohlc"]
            ok = np.isfinite(v[0]) & np.isfinite(v[1]) & np.isfinite(v[2]) & np.isfinite(v[3]) & (base + 300 <= until)
            t, v = base[ok], [x[ok] for x in v]
        r = [q for q in live.get(n) or [] if q[2] >= q[3] and q[4] > 0 and day_no(q[0]) == today and 555 <= (q[0] + 19800) % DAY // 60 < 930 and q[0] + 300 <= until]
        if r:
            t = np.r_[t, [int(q[0]) for q in r]]
            v = [np.r_[x, [float(q[j]) for q in r]] for j, x in enumerate(v, 1)]
        px.add(n, t, *v)
    if live and (not days or days[-1] < today):
        days.append(today)
    return days


class Quotes:
    """The option quotes the app records every minute, of the contracts these accounts hold: read once, kept between runs."""

    def __init__(self, und: str, until: int):
        self.und, self.until, self.path = und, until, KEEP / f"quotes_{und}.pkl"
        self.s = pickle.loads(self.path.read_bytes()) if self.path.exists() else {"at": {}, "q": {}, "from": {}}

    def files(self):
        by = {}
        for p in sorted((DATA / "optchain_delta" / self.und).glob("*.jsonl*")):
            if p.name[:10] not in by or p.name.endswith(".jsonl"):
                by[p.name[:10]] = p
        return by

    def read(self, need: dict):
        """need: {contract: the first moment it is wanted}"""
        need = {k: v for k, v in need.items()}
        for k in [k for k in self.s["q"] if k not in need]:
            del self.s["q"][k], self.s["from"][k]
        fresh = {k: v for k, v in need.items() if self.s["from"].get(k, 1 << 60) > v}
        last = self.s.get("last", 0)
        low = min([last + 60] + list(fresh.values())) if fresh else last + 60
        for k in fresh:
            self.s["q"][k], self.s["from"][k] = {}, need[k]
        if not need:
            self.s["last"] = 0
            return
        first = datetime.fromtimestamp(low if last else min(need.values()), timezone.utc).strftime("%Y-%m-%d")
        low = low if last else min(need.values())
        q, new = self.s["q"], last
        for d, p in self.files().items():
            if d < first:
                continue
            marks = self.s["at"].setdefault(d, [])                  # [moment, place in the file], one for every ten minutes
            place = max([o for t, o in marks if t <= low], default=0)
            with (gzip.open if p.name.endswith(".gz") else open)(p, "rb") as fh:
                fh.seek(place)
                while True:
                    here, line = fh.tell(), fh.readline()
                    if not line.endswith(b"\n"):
                        break
                    try:
                        t = int(line[5:line.index(b",")])
                    except ValueError:
                        continue
                    if t % 600 == 0 and (not marks or marks[-1][0] < t):
                        marks.append([t, here])
                    if t < low or t > self.until:
                        continue
                    for r in json.loads(line)["q"]:
                        w = q.get(r[0])
                        if w is not None and t >= need[r[0]]:
                            w[t] = (r[1], r[2], r[5])
                    new = max(new, t)
        self.s["last"] = new
        self.s["at"] = {d: m for d, m in self.s["at"].items() if d >= first}

    def save(self):
        p = self.path.with_suffix(".tmp")
        p.write_bytes(pickle.dumps(self.s, protocol=4))
        os.replace(p, self.path)

    def of(self, sym: str, t0: int, n: int):
        """(bid, ask, mark) at the n minutes from t0 on"""
        a, w = np.full((3, n), np.nan), self.s["q"].get(sym) or {}
        for t, v in w.items():
            k = (t - t0) // 60
            if 0 <= k < n:
                for j in range(3):
                    if v[j] and (v[j] > 0):
                        a[j, k] = v[j]
        return a


def settles(sym: str) -> int:
    d = sym.rsplit("-", 1)[1]
    return int(datetime(2000 + int(d[4:6]), int(d[2:4]), int(d[0:2]), 12, tzinfo=timezone.utc).timestamp())


def option_path(d: dict, book: Quotes, hold: float, end: int):
    """What closing the whole position brings, minute by minute, with what was paid (or is at stake) at the start counted in. -> None without quotes."""
    legs = [x for x in d.get("legs") or [] if x.get("entry") is not None]
    if not legs:
        return None
    t0 = int(d["entry_t"])
    t1 = end if d.get("open") or not d.get("exit_t") else int(d["exit_t"])
    settle = max(settles(x["sym"]) for x in legs)
    far = min(max(t1, min(settle, t0 + int(3 * max(hold, 600)))), end, settle)
    n = max((far - t0) // 60, 1)
    t = t0 // 60 * 60 + 60 * np.arange(1, n + 1)
    w, tot, net = np.zeros(n), 0., 0.
    for x in legs:
        b, a, m = book.of(x["sym"], int(t[0]), n)
        s, r = x["side"], x["ratio"]
        p = b if s > 0 else a
        p = np.where(np.isfinite(p), p, m)
        k = np.where(np.isfinite(p), np.arange(n), 0)
        np.maximum.accumulate(k, out=k)
        p = np.where(np.isfinite(p[k]), p[k], x["entry"])
        if x.get("exit") is not None:
            p = np.where(t >= x["exit_t"], x["exit"], p)
        e0 = x.get("entry_t") or t0
        w += np.where(t > e0, s * r * (p - x["entry"]), 0.)
        if e0 == t0:
            tot += r * x["entry"]
            net += s * r * x["entry"]
    b = max(abs(net), .25 * tot, .5 if d["mkt"] == "BTC_OPT" else .05)
    return dict(t=t, v=b + w, b=b, R=(.35 if net > 0 else .5) * b, ru=max(d["unit"] / CV / b, .02), fee=(d["r_gross"] - d["r_net"]) * d["unit"] / CV / b,
                lev=CV * b / max(d.get("margin_unit") or CV * b, 1e-9), g=d["r_gross"] * d["unit"] / CV / b, n=d["r_net"] * d["unit"] / CV / b, ended=far >= settle)


# -- the originals' signals as arrays: the same figures the two-year test was made of --------------------------------------------------------------------

def sold_at(d: dict) -> float:
    """What the whole quantity of a share trade was closed at, slippage in it, as in the two-year test. The desk's own `exit` is only the last part's when a trade was
    sold in two parts; its net result has every part, after 0.03% a side. The VWAP accounts keep their slippage beside their prices: here both sides' is in the exit."""
    e, x, s = float(d["entry"]), float(d["exit"]), int(d["side"])
    if d.get("vwap_costs"):
        return x * (1 - 2 * s * (d.get("slip") or 0.))
    if d["mkt"] == "NSE5S" or d.get("r_net") is None or not d.get("unit"):
        return x
    net = d["r_net"] * d["unit"]
    return x if abs(s * (x - e) - net - 3e-4 * (e + x)) < 3e-5 * e else e + s * (net + 6e-4 * e)


def signals(docs: list, conf: dict, px: Prices, until: int, btc=None):
    """docs of one tab, their prices already in px (an option's under its own _id). -> dict of arrays, one row a signal, sorted by account and time"""
    ix = {(r["a"], r["m"]): n for n, r in enumerate(conf["rows"])}
    share = conf["tab"] == "equity"
    bad = defaultdict(int)
    rows = []
    for d in docs:
        b = ix.get((d["acct"], d["mkt"]))
        if b is None:
            continue
        opt = d["mkt"].endswith("_OPT")
        if opt and d.get("_p") is None or not d.get("entry") or d["entry"] <= 0:
            bad["no price"] += 1
            continue
        s = px.name.get(d["_id"] if opt else d["sym"] if share else "BTCUSD" if d["mkt"].startswith("BTC") else "ETHUSD" if d["mkt"] == "ETHUSD" else "XAUTUSD")
        if s is None or px.at[s + 1] == px.at[s]:
            bad["no price"] += 1
            continue
        rows.append((b, int(d["entry_t"]), d.get("rank") if d.get("rank") is not None else 10 ** 6, str(d["_id"]), s, d))
    rows.sort(key=lambda r: r[:4])
    n = len(rows)
    S = {k: np.zeros(n, ty) for k, ty in dict(b="i8", ser="i8", side="i8", real="i8", t0="i8", t1="i8", e="f8", unit="f8", xp="f8", net="f8", w="f8", risk="f8", lev="f8", slp="f8", fee="f8", ru="f8", R="f8", h="f8", last="i8",
                                                a="i8", own="i8", hi="i8", lo="i8", start="i8", fixed="f8", qpx="f8", e0="f8", sg="f8").items()}
    S["id"], S["sym"], S["why"] = [r[3] for r in rows], [], []
    F = lambda d, k: float(d[k]) if d.get(k) is not None else math.nan
    for i, (b, t0, _, _, s, d) in enumerate(rows):
        c, lo, hi = conf["rows"][b], int(px.at[s]), int(px.at[s + 1])
        opt, shut = d["mkt"].endswith("_OPT"), not d.get("open") and d.get("exit_t") is not None
        t1 = int(d["exit_t"]) if shut else -1
        a = lo + int(np.searchsorted(px.T[lo:hi], t0))
        own = lo + int(np.searchsorted(px.T[lo:hi], t1)) if shut else hi
        side, e, unit = int(d["side"]), float(d["entry"]), float(d.get("unit") or 0)
        xp = F(d, "exit") if shut else math.nan
        net = (d.get("r_net") or 0.) * unit
        if share:
            xp = sold_at(d) if shut else xp
            if hi > lo and a > lo:
                r = float(px.C[min(a, hi - 1)]) / e
                q = min(SPLIT, key=lambda x: abs(math.log(r / x)))
                if q != 1. or not .85 < r / q < 1.18:              # a false split in one of the two price files: such a signal is not used
                    bad["price does not fit"] += 1
                    S["w"][i] = math.nan
        if opt:
            p = d["_p"]
            e, unit, side = p["b"], p["R"], 1
            xp, net = p["b"] * (1 + p["g"]) if shut else math.nan, p["n"] * p["b"]
        m = K.kind(d["mkt"])
        R = unit if unit > 0 else .01 * e
        R = min(max(R, .0002 * e), .12 * e)
        hold = c["H"]
        at = a < hi and abs(float(px.O[a]) - e) <= max(.0004 * e, .15 * R)
        q = 2e5 / e
        S["b"][i], S["ser"][i], S["side"][i], S["real"][i], S["t0"][i], S["t1"][i], S["e"][i], S["unit"][i], S["xp"][i], S["net"][i] = b, s, side, int(d["side"]), t0, t1, e, unit, xp, net
        S["R"][i], S["h"][i], S["a"][i], S["own"][i], S["hi"][i], S["lo"][i], S["start"][i] = R, hold, a, min(own, hi), hi, lo, a if at or a >= hi else a + 1
        S["last"][i] = start_of(day_no(t0)) + 15 * 3600 + 600 if share else int(t0 + min(max(3 * hold, 1800), 30 * DAY))
        S["slp"][i] = 2 * d["slip"] if d.get("vwap_costs") and d.get("slip") else K.SLIP[m] + K.SLIP_USD[m] / e
        S["fee"][i] = float(K.order_fee(q * e, False) + K.order_fee(q * e, True)) / 2e5 if share else 2 * K.FEE[m]
        S["ru"][i], S["risk"][i], S["lev"][i] = unit / e, c["r"], min(1 / max(c["mg"], 1e-3), c["c"] if c["c"] > 0 else 1e9)
        w = c["p"] * (d.get("size_x") or 1.) if c["p"] > 0 else c["v"]
        if opt:
            S["ru"][i], S["fee"][i], S["lev"][i] = p["ru"], p["fee"], p["lev"]
            w = c["cont"] * p["b"] / ((d.get("info") or {}).get("btc") or btc(t0)) if c["cont"] else 0.
        S["w"][i] = w if S["w"][i] == S["w"][i] else math.nan
        S["fixed"][i] = F(d, "fixed_qty")
        S["e0"][i], S["sg"][i] = (float(d["entry"]), int(d["side"])) if opt else (e, 1)      # a sold position is worth more when its price falls: shown as the desk writes it
        S["sym"].append(d["sym"])
        S["why"].append("open" if not shut else SAY.get(d.get("reason") or "", d.get("reason") or "") or "exit rule")
    if share:                                                       # a share's own result after Angel One's charges on a trade of Rs 2 lakh, as in the test
        q = 2e5 / S["e"]
        f = (K.order_fee(q * S["e"], S["side"] < 0) + K.order_fee(q * np.nan_to_num(S["xp"]), S["side"] > 0)) / q
        S["net"] = np.where(S["t1"] >= 0, S["side"] * (S["xp"] - S["e"]) - f, 0.)
    return S, dict(bad)


def own_share(S: dict, past: dict, conf: dict, share: bool, fx: float):
    """Accounts that choose every trade's size themselves: what share of their money it was (their own record since their first trade)."""
    for b in np.unique(S["b"][np.isfinite(S["fixed"])]).tolist():
        c = conf["rows"][b]
        eq, live, w = c["cap"] / (1. if share else fx * (CV if c["m"].endswith("_OPT") else 1.)), [], {}
        for t0, t1, q, e, net, i in sorted(past.get(b) or []):
            eq += sum(x[1] for x in live if x[0] <= t0)
            live = [x for x in live if x[0] > t0]
            w[i] = q * e / max(eq, 1e-9)
            live.append((t1 if t1 >= 0 else 1 << 60, q * net))
        for k in np.flatnonzero((S["b"] == b) & np.isfinite(S["fixed"])).tolist():
            S["w"][k] = w.get(S["id"][k], S["w"][k])


# -- the accounts ------------------------------------------------------------------------------------------------------------------------------------------

class Set:
    """One set's accounts: what is final, and what they stood at then (money, trades that were still running over the day's end)."""

    def __init__(self, path: Path, caps: np.ndarray, start: int):
        self.path, self.caps, self.n = path, caps, len(caps)
        if path.exists():
            s = pickle.loads(path.read_bytes())
            self.day, self.cash, self.busy, self.live, self.T = s["day"], s["cash"], s["busy"], s["live"], s["T"]
        else:
            self.day, self.cash, self.busy, self.live = np.full(self.n, start - 1, "i8"), caps.astype("f8"), np.zeros(self.n, "i8"), {}
            self.T = {k: [] for k in FIELDS}

    def save(self):
        p = self.path.with_suffix(".tmp")
        p.write_bytes(pickle.dumps(dict(day=self.day, cash=self.cash, busy=self.busy, live=self.live, T=self.T), protocol=4))
        os.replace(p, self.path)


def account(st: Set, n: int, c: dict, share: bool, out, w, risk, dist, lev, side, fx):
    """This account's open days through the desk's money rules (cgv_core.walk), from where the finished days left it."""
    m = len(out)
    q, p, ov, sk = np.zeros(m), np.zeros(m), np.zeros(m, "i1"), np.zeros(m, "i1")
    live = np.array(st.live.get(n) or np.zeros((0, 3)), "f8").reshape(-1, 3)
    opt = c["m"].endswith("_OPT")
    cash, left, k = K.walk(m, out, side, w, risk, np.maximum(dist, 1e-5), lev, 1. if share or opt else c["step"], float(st.cash[n]), np.full(m, 1. if share else fx), CV if opt else 1., int(share), 1 / max(c["mg"], 1e-3), q, p, ov, sk, live)
    return q, p, ov, sk, cash, left[:k]


def desk_final(db, docs: list, today: int) -> int:
    """The last session whose share trades are final at the desk: after 17:30 it works the day out once more, with the exchange's candles in place of the live
    ones, and marks what it keeps as sealed (28 Dec 2026: 1,484 trades became 1,038)."""
    wait = min((int(day_no(x["entry_t"])) for x in docs if not x.get("open") and x.get("sealed") is False and day_no(x["entry_t"]) > today - 4), default=1 << 40)
    d = str((db.premium_meta.find_one({"_id": "sig_stocks"}) or {}).get("sig") or "").rsplit("|", 1)[-1]
    try:
        return min(number(d), wait - 1)
    except ValueError:
        return 0


def run_tab(tab: str, conf: dict, S: dict, px: Prices, feats: np.ndarray, until: int, fx: float, final: bool, desk: int = 1 << 40):
    share, start = tab == "equity", number(START)
    N = len(conf["rows"])
    caps = np.array([r["cap"] for r in conf["rows"]], "f8")
    sets = {"o": Set(KEEP / f"{tab}_o.pkl", caps, start), "v": Set(KEEP / f"{tab}_v.pkl", np.repeat(caps, NV), start)}
    made = {s: {k: [] for k in FIELDS} for s in sets}
    today = int(day_no(until))
    day = day_no(S["t0"])
    F, E = K.FILTERS[int(share)], K.EXITS
    at = np.searchsorted(S["b"], np.arange(N + 1))
    ended = np.array(px.over)[S["ser"]] if len(S["ser"]) else np.zeros(0, bool)
    good = np.isfinite(S["w"])
    # the last day whose candles are all here: only such a day is ever closed
    if share:
        end = int(px.T.max()) if len(px.T) else 0
        whole = int(day_no(end)) if end >= start_of(day_no(end)) + 55200 and until >= start_of(day_no(end)) + 59400 else int(day_no(end)) - 1       # its 15:20 candle, and 16:30
        whole = min(whole, desk)                                    # and the desk's own trades of it are final
        whole = max(whole, today - 1) if not len(S["t0"]) or int(day.max()) <= whole else whole                                                   # days without a session
    else:
        whole = min(int(day_no(until - 3600)) - 1, min((int(day_no(px.T[px.at[k + 1] - 1] + 60)) - 1 for k in range(3) if px.at[k + 1] > px.at[k]), default=today - 1))

    def book(s, n, b, out, who, why, days_of, waits):
        """money, the finished part into the account's state, the rest into `made`"""
        st, c = sets[s], conf["rows"][b]
        o = np.argsort(out[:, 0], kind="stable")
        out, who, why, days_of = out[o], who[o], [why[i] for i in o], days_of[o]
        dist = S["ru"][who] if s == "o" else np.where(E[conf["picks"][b][n % NV][2], 0] < NONE, E[conf["picks"][b][n % NV][2], 0] * S["R"][who] / S["e"][who], S["ru"][who])
        args = lambda m: (out[m], S["w"][who[m]], S["risk"][who[m]], dist[m], S["lev"][who[m]], S["side"][who[m]].astype("i8"), fx)
        q, p, ov, sk, *_ = account(st, n, c, share, *args(np.arange(len(out))))
        upto = int(st.day[n])
        if final:
            upto = whole
            for d in [days_of[i] for i in np.flatnonzero(out[:, 1] < 0)] + waits:
                upto = min(upto, int(d) - 1)
            while upto > st.day[n] and (out[days_of <= upto, 0] >= start_of(upto + 1)).any():
                upto -= 1                                           # an order that was filled after midnight: that day waits for the next one
        done = days_of <= upto
        if upto > st.day[n]:
            B = start_of(upto + 1)
            m = np.flatnonzero(done)
            _, _, _, _, cash, left = account(st, n, c, share, *args(m))
            st.cash[n] = cash + sum(x[1] for x in left if x[0] <= B)
            st.live[n] = [tuple(float(y) for y in x) for x in left if x[0] > B]
            if not st.live[n]:
                del st.live[n]
            if len(m):
                st.busy[n] = max(int(st.busy[n]), int(out[m, 1].max()))
            st.day[n] = upto
        for i in range(len(out)):
            sig = who[i]
            en, ex = (round(float(S["e0"][sig] + S["sg"][sig] * (x - S["e"][sig])), 4) for x in out[i, 2:4])
            row = (n, S["sym"][sig], int(S["real"][sig]), round(float(q[i]), 6), en, ex, int(out[i, 0]), int(out[i, 1]), int(p[i]), why[i], int(ov[i]), int(sk[i]))
            to = st.T if done[i] else made[s]
            for k, v in zip(FIELDS, row):
                to[k].append(v)

    for b in range(N):
        ids = np.arange(at[b], at[b + 1])
        ids = ids[good[ids]]
        z = ids[day[ids] > sets["o"].day[b]]
        t1 = S["t1"][z]
        now = px.C[np.maximum(S["hi"][z] - 1, 0)].astype("f8") * (1 - S["side"][z] * S["slp"][z])
        fund = S["side"][z] * (px.FU[np.maximum(S["hi"][z] - 1, 0)] - px.FU[np.maximum(S["start"][z] - 1, 0)])
        ex = np.where(t1 >= 0, S["xp"][z], now)
        r = np.where(t1 >= 0, S["net"][z] / S["e"][z], S["side"][z] * (now - S["e"][z]) / S["e"][z] - S["fee"][z] - fund)
        if len(z) or final:
            book("o", b, b, np.column_stack([S["t0"][z], t1, S["e"][z], ex, r]).astype("f8"), z, [S["why"][i] for i in z], day[z], [])
        for v, (f, j, e) in enumerate(conf["picks"][b]):
            n = b * NV + v
            z = ids[day[ids] > sets["v"].day[n]]
            if not len(z):
                if final:
                    book("v", n, b, np.zeros((0, 5)), z, [], day[z], [])
                continue
            z = z[K.fits(feats[z], F[f])]
            out, why, who, w8 = np.zeros((len(z), 5)), np.zeros(len(z), "i1"), np.zeros(len(z), "i8"), np.zeros(len(z), "i1")
            c = K.version(z, px.T, px.O, px.H, px.L, px.C, px.FU, S["a"], S["own"], S["hi"], S["R"], S["h"], S["last"], S["start"], S["side"], S["e"], S["xp"], S["net"], S["t0"], S["t1"], S["slp"], S["fee"], 900. if share else 300., j, E[e],
                          e < len(E) // 2, not share, int(F[f, 7]), day, ended, out, why, who, w8, int(sets["v"].busy[n]))
            word = [S["why"][who[i]] if why[i] == K.OWN else K.WHY[why[i]] for i in range(c)]
            book("v", n, b, out[:c], who[:c], word, day[who[:c]], [int(d) for d in day[z[w8 > 0]]])
    return sets, made


# -- the page's files --------------------------------------------------------------------------------------------------------------------------------------

def put(name: str, obj):
    p = OUT / (name + ".tmp")
    p.write_bytes(gzip.compress(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode(), 6))
    os.replace(p, OUT / name)


def columns(T: dict, m) -> dict:
    A, W, t0 = {}, {}, min((T["t"][i] for i in m), default=0)
    g = lambda k: [T[k][i] for i in m]
    s, w = [A.setdefault(x, len(A)) for x in g("sym")], [W.setdefault(x, len(W)) for x in g("why")]
    return dict(sym=list(A), why=list(W), t0=t0, a=g("a"), s=s, sd=g("side"), q=g("qty"), en=[round(100 * x) for x in g("en")], ex=[round(100 * x) for x in g("ex")], t=[x - t0 for x in g("t")],
                h=[x - t if x >= 0 else -1 for x, t in zip(g("xt"), g("t"))], p=g("pnl"), w=w, over=g("over"), skip=g("skip"))


def history(T: dict, n: int) -> dict:
    a, p, sk, ov = (np.array(T[k], "i8") for k in ("a", "pnl", "skip", "over"))
    ok = sk == 0
    add = lambda w: np.rint(np.bincount(a[ok], w[ok].astype("f8"), n)).astype("i8").tolist()
    day = day_no(np.array(T["t"], "i8"))
    days = np.unique(day)
    u, inv = np.unique(a[ok] * (len(days) + 1) + np.searchsorted(days, day)[ok], return_inverse=True)
    f = lambda w: np.rint(np.bincount(inv, w, len(u))).astype("i8").tolist()
    return dict(days=[iso(d) for d in days], trades=add(np.ones(len(a))), wins=add(p > 0), pnl=add(p), won=add(np.maximum(p, 0)), lost=add(np.maximum(-p, 0)), over=add(ov), skipped=np.bincount(a[~ok], minlength=n).tolist(),
                dy=dict(a=(u // (len(days) + 1)).tolist(), d=(u % (len(days) + 1)).tolist(), p=f(p[ok].astype("f8")), n=f(np.ones(ok.sum())), w=f((p[ok] > 0).astype("f8"))))


def publish(tab: str, sets: dict, made: dict, days: list, until: int, bad: dict, t_run: float, final: bool):
    B = TABS[tab]
    seal, shards = {}, {}
    for s, st in sets.items():
        shards[s] = min(SHARDS[s], st.n)
        put(f"{s}_t{B + 98}.bin", dict(asof=until, trades=columns(made[s], range(len(made[s]["a"])))))
        seal[s] = f"{len(st.T['a'])}-{int(st.day.max())}-{int(st.day.sum())}"
        if final or not (OUT / f"{s}_t{B + 97}.bin").exists():
            newest = sorted((i for i in range(len(st.T["a"])) if not st.T["skip"][i]), key=lambda i: -st.T["xt"][i])[:300]
            by = defaultdict(list)
            for i, a in enumerate(st.T["a"]):
                by[a * shards[s] // st.n].append(i)
            for k in range(shards[s]):
                put(f"{s}_t{B + k}.bin", columns(st.T, by[k]))
            put(f"{s}_t{B + 97}.bin", dict(seal=seal[s], recent=columns(st.T, newest), **history(st.T, st.n)))
            st.save()
    put(f"o_t{B + 99}.bin", dict(asof=until, start=START, days=days, seal=seal, not_priced=bad, seconds=round(t_run, 1), shards=shards,
                                 sets={s: dict(accounts=st.n, final=len(st.T["a"]), now=len(made[s]["a"]), open=sum(x < 0 for x in made[s]["xt"])) for s, st in sets.items()}))


# -- one run ----------------------------------------------------------------------------------------------------------------------------------------------

WANT = {k: 1 for k in ("acct", "mkt", "sym", "side", "entry_t", "exit_t", "entry", "exit", "open", "unit", "r_net", "r_gross", "fixed_qty", "size_x", "reason", "rank", "legs", "margin_unit", "info", "no_quote", "sealed", "slip", "vwap_costs")}


def read_desk(db, ids, since: int) -> list:
    """Their records from `since` on, read twice: the desk replaces an account's open records in one stroke, and a read could fall into that moment."""
    docs = {}
    for n in (0, 1):
        time.sleep(1.5 * n)
        docs.update((d["_id"], d) for d in db.premium_trades.find({"acct": {"$in": ids}, "entry_t": {"$gte": since}}, WANT))
    return list(docs.values())


def rupees(db) -> float:
    """What a dollar is worth: the rate the desk's own newest trades were converted at."""
    p, v = KEEP / "usdinr.json", []
    for d in db.premium_trades.find({"mkt": {"$in": ["BTCUSD", "XAUTUSD"]}, "open": False, "qty": {"$gt": 0}}, {"pnl": 1, "qty": 1, "r_net": 1, "unit": 1}).sort("entry_t", -1).limit(400):
        x = d["qty"] * (d.get("r_net") or 0) * (d.get("unit") or 0)
        if abs(x) > 20 and d.get("pnl"):
            v.append(d["pnl"] / x)
    fx = float(np.median(v)) if len(v) > 20 else 0.
    if 60 < fx < 150:
        p.write_text(json.dumps(round(fx, 3)))
        return round(fx, 3)
    return json.loads(p.read_text()) if p.exists() else 90.


def lines(tab: str, conf: dict, docs: list, until: int, quotes=None):
    """The prices these signals need."""
    px = Prices()
    old = min([int(d["entry_t"]) for d in docs] + [until])
    if tab == "equity":
        days = shares(px, sorted({d["sym"] for d in docs}), old - 9 * DAY, until)
    else:
        coins(px, old - 6 * DAY, until)
        days = list(range(number(START), int(day_no(until)) + 1))
        opt = [d for d in docs if d["mkt"].endswith("_OPT")]
        H = {(r["a"], r["m"]): r["H0"] for r in conf["rows"]}
        for mkt, und in (("BTC_OPT", "BTC"), ("XAUT_OPT", "XAUT")):
            mine = [d for d in opt if d["mkt"] == mkt]
            if not mine:
                continue
            q = (quotes or Quotes)(und, until)
            need = {}
            for d in mine:
                for x in d.get("legs") or []:
                    need[x["sym"]] = min(need.get(x["sym"], 1 << 60), int(d["entry_t"]))
            q.read(need)
            q.save()
            end = min(until // 60 * 60, q.s.get("last") or until)
            for d in mine:
                p = option_path(d, q, H.get((d["acct"], mkt), DAY), end)
                if p:
                    d["_p"] = p
                    px.add(d["_id"], p["t"], p["v"], p["v"], p["v"], p["v"], ended=p["ended"])
    px.close()
    return px, [iso(d) for d in days if d >= number(START)]


def known(tab: str, S: dict, px: Prices) -> np.ndarray:
    """What the filters read of each signal, worked out once and remembered."""
    p = KEEP / f"{tab}_features.pkl"
    have = pickle.loads(p.read_bytes()) if p.exists() else {}
    out, now = np.zeros((len(S["t0"]), 6)), {}
    base = {m: px.name.get(m) for m in ("BTCUSD", "XAUTUSD")}
    for i, k in enumerate(S["id"]):
        k = f"{k}|{S['t0'][i]}"
        if k not in have:
            s, a = int(S["ser"][i]), min(int(S["a"][i]), int(S["hi"][i]))
            if tab != "equity" and s > 2:                           # an option: its coin's candles
                s = base["XAUTUSD" if tab == "gold" else "BTCUSD"]
                a = int(px.at[s] + np.searchsorted(px.T[px.at[s]:px.at[s + 1]], S["t0"][i]))
            K.features(px.T, px.O, px.H, px.L, px.C, int(px.at[s]), a, int(S["t0"][i]), int(S["real"][i]), out[i], tab == "equity")
            if a < px.at[s + 1] or S["t0"][i] < px.T[-1]:
                now[k] = out[i].tolist()
        else:
            out[i] = now[k] = have[k]
    p.with_suffix(".tmp").write_bytes(pickle.dumps(now, protocol=4))
    os.replace(p.with_suffix(".tmp"), p)
    return out


def one(tab: str, conf: dict, db, until: int, final: bool, fx: float):
    t0 = time.time()
    low = min([int(pickle.loads(p.read_bytes())["day"].min()) for p in (KEEP / f"{tab}_o.pkl", KEEP / f"{tab}_v.pkl") if p.exists()] or [number(START) - 1])
    ids = sorted({r["a"] for r in conf["rows"]})
    docs = [d for d in read_desk(db, ids, start_of(max(low + 1, number(START)))) if not d.get("no_quote")]
    px, days = lines(tab, conf, docs, until)
    btc = lambda t: float(px.C[max(int(np.searchsorted(px.T[:px.at[1]], t)) - 1, 0)])
    S, bad = signals(docs, conf, px, until, btc)
    if np.isfinite(S["fixed"]).any():
        ix = {(r["a"], r["m"]): n for n, r in enumerate(conf["rows"])}
        past = defaultdict(list)
        size = {S["id"][k]: k for k in range(len(S["id"]))}
        team = sorted({conf["rows"][b]["a"] for b in np.unique(S["b"][np.isfinite(S["fixed"])]).tolist()})
        for d in read_desk(db, team, 0):
            b = ix.get((d["acct"], d["mkt"]))
            if b is None or not d.get("fixed_qty"):
                continue
            k, u = size.get(str(d["_id"])), float(d.get("unit") or 0)
            net = (d.get("r_net") or 0.) * u / (CV if d["mkt"].endswith("_OPT") else 1.)
            past[b].append((int(d["entry_t"]), int(d["exit_t"]) if d.get("exit_t") and not d.get("open") else -1, float(d["fixed_qty"]), float(S["e"][k]) if k is not None else 0., net, str(d["_id"])))
        own_share(S, past, conf, tab == "equity", fx)
    feats = known(tab, S, px)
    sets, made = run_tab(tab, conf, S, px, feats, until, fx, final, desk_final(db, docs, int(day_no(until))) if tab == "equity" else 1 << 40)
    publish(tab, sets, made, days, until, bad, time.time() - t0, final)
    print(datetime.now(IST).strftime("%d %b %H:%M:%S"), tab, "final" if final else "run", "signals", len(docs), {s: (len(m["a"]), len(sets[s].T["a"])) for s, m in made.items()}, bad or "", f"{time.time() - t0:.1f} s", flush=True)


def main():
    what = sys.argv[1:]
    if what == ["status"]:
        for tab, B in TABS.items():
            p = OUT / f"o_t{B + 99}.bin"
            print(tab, gzip.decompress(p.read_bytes()).decode() if p.exists() else "no run yet")
        return
    until, final = int(time.time()), "final" in what
    if day_no(until) < number(START):
        print("starts on", START)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    KEEP.mkdir(parents=True, exist_ok=True)
    from pymongo import MongoClient
    db = MongoClient(os.environ["FACTORY_MONGO_URL"].strip(), tz_aware=True)[os.getenv("PREMIUM_MONGO_DB", "alpha_engine_premium")]
    conf, fx = json.loads((HERE / "book.json").read_text(encoding="utf-8")), rupees(db)
    for tab in [t for t in TABS if t in what]:
        try:
            one(tab, conf[tab], db, until, final, fx)
        except Exception as exc:  # noqa: BLE001 - one tab's trouble must not stop the others; its files stay as they were
            import traceback
            traceback.print_exc()
            print(tab, "FAILED", str(exc)[:200], flush=True)


if __name__ == "__main__":
    main()
