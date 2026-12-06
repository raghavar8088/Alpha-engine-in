"""Shared pieces of Version 2 batch 2 (list J, the owner's 100-channel Indian stock-intraday list, 4 Dec 2026): daily
levels of a stock from its own 5-minute rows, CPR / floor pivots / Camarilla, opening ranges, open-high / open-low, gaps,
relative volume, session-anchored bars, and the pool contexts the stock books read (the morning cross-section of every
stock in the pool, NIFTY's minutes).

Conventions are the earlier channel studies' (yc_common, v2_india): fn(m, B, p, cache) -> list of Signal from completed
bars only; a signal carries its bar's last row, so orders start on the next row; nothing reads a bar after the one it
signals on. NSE stock markets (NSE5 / NSE15) have one row per 5-minute candle, 09:15 to 15:25 IST, with real volume.
B[5] is those candles; B[15] is aligned to 09:15; use sbars(m, 30|60, cache) for 30- and 60-minute candles on the NSE
grid (B[30] / B[60] sit on the UTC grid, which does not start at 09:15). Daily values here come from the stock's own
rows (the desk keeps 56 sessions of them), so a look-back longer than about 40 sessions has no value yet.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = HERE.parent
for _p in (HERE, R / "youtube_v2_2026_11", R / "youtube_shortlist_2026_11", R / "youtube_intraday4_2026_11",
           R / "youtube_channels20_2026_11", R / "youtube_channels11_2026_11", R / "youtube_top20_2026_11",
           R / "booming_bulls_2026_11", R / "crypto_playlist_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ze_common  # noqa: E402,F401  (sets the shared import paths first)

import numpy as np  # noqa: E402

import yc_ind as I  # noqa: E402,F401
import yt_ind as YI  # noqa: E402,F401
import zd_common as Z  # noqa: E402
from yc_common import bars_of_day, body, ctx, green, red, rng, sig  # noqa: E402,F401
from yc_engine import XExits  # noqa: E402,F401
from yt_engine import Limits  # noqa: E402,F401
from yt_markets import ema, rsi, sma  # noqa: E402,F401
from ze_common import T, sorted_out  # noqa: E402,F401

NSE_OPEN = T(9, 15)
LAST_ENTRY = T(14, 45)          # no new intraday entry from here unless the video says otherwise (out at 15:10)


# ── one stock's sessions ────────────────────────────────────────────────────────────────────────────────────────

def days(b, d) -> list:
    """Bar indices of session d."""
    return list(bars_of_day(b, d))


def daily(m, cache):
    """(open, high, low, close, volume, value) per session of the stock's rows (arrays over m's days; NaN when empty).
    Index d is session d: use index d - 1 and earlier for anything known at session d's open."""
    key = ("sj_daily",)
    if key not in cache:
        n = m.n_days
        o, h, l, c, v, val = (np.full(n, np.nan) for _ in range(6))
        vol = np.asarray(m.vol, float)
        for d in range(n):
            a, z = int(m.d0[d]), int(m.d1[d])
            if z > a:
                o[d], h[d], l[d], c[d] = m.o[a], np.max(m.h[a:z]), np.min(m.l[a:z]), m.c[z - 1]
                v[d] = float(np.nansum(vol[a:z]))
                val[d] = float(np.nansum(vol[a:z] * np.asarray(m.c[a:z], float)))
        cache[key] = (o, h, l, c, v, val)
    return cache[key]


def full_day(m, d) -> bool:
    """Session d starts at 09:15 (a stock that opened late or was halted is skipped by most rules)."""
    return int(m.ist[int(m.d0[d])]) == NSE_OPEN if m.d1[d] > m.d0[d] else False


def prev_hlc(m, d):
    """(high, low, close) of the previous session, or None (also when the previous session is not the calendar's)."""
    return Z.prev_day_hl(m, d)


def gap(m, d) -> float:
    """Session d's open over the previous close, less one (NaN when unknown)."""
    pc = Z.prev_close(m, d)
    return float(m.o[int(m.d0[d])]) / pc - 1 if pc > 0 else float("nan")


def cpr(H, L, C):
    """(pivot, bottom central, top central, width as a share of the pivot)."""
    P = (H + L + C) / 3
    BC = (H + L) / 2
    TC = 2 * P - BC
    lo, hi = min(BC, TC), max(BC, TC)
    return P, lo, hi, (hi - lo) / P if P else float("nan")


def floor_pivots(H, L, C) -> dict:
    """Classic floor pivots: P, R1-R3, S1-S3."""
    P = (H + L + C) / 3
    return {"P": P, "R1": 2 * P - L, "S1": 2 * P - H, "R2": P + (H - L), "S2": P - (H - L),
            "R3": H + 2 * (P - L), "S3": L - 2 * (H - P)}


def camarilla(H, L, C) -> dict:
    """Camarilla levels: H1-H4 / L1-L4 (1.1 x range / 12, 6, 4, 2 from the close) and the extended H5 = H / L * C,
    L5 = 2C - H5 (the common TradingView form)."""
    r = 1.1 * (H - L)
    out = {"H1": C + r / 12, "H2": C + r / 6, "H3": C + r / 4, "H4": C + r / 2,
           "L1": C - r / 12, "L2": C - r / 6, "L3": C - r / 4, "L4": C - r / 2}
    if L > 0:
        out["H5"] = H / L * C
        out["L5"] = 2 * C - out["H5"]
    return out


def opening_range(b, d, minutes: int):
    """(high, low, last bar index) of session d's first `minutes` (bars of b that start before 09:15 + minutes), or None
    when the session did not start at 09:15 or the range is not complete."""
    js = days(b, d)
    if not js or int(b.ist0[js[0]]) != NSE_OPEN:
        return None
    first = [j for j in js if int(b.ist0[j]) < NSE_OPEN + minutes]
    if not first or int(b.ist0[first[-1]]) + int(b.tf) != NSE_OPEN + minutes:
        return None
    return float(np.max(b.h[first])), float(np.min(b.l[first])), first[-1]


def open_high_low(b, d, minutes: int, tol: float = 0.0):
    """+1 when session d's open is (within `tol` of the open) its low over the first `minutes` (open = low: buyers),
    -1 when it is the high (open = high: sellers), 0 otherwise; None when the range is not complete."""
    r = opening_range(b, d, minutes)
    if r is None:
        return None
    hi, lo, _ = r
    op = float(b.o[days(b, d)[0]])
    if lo >= op * (1 - tol) and hi > op:
        return 1
    if hi <= op * (1 + tol) and lo < op:
        return -1
    return 0


def vwap(m, b, cache):
    """Session VWAP at each bar of b (real stock volume)."""
    return Z.vwap_of(m, b, cache, ("sj", int(b.tf)))


def sbars(m, tf: int, cache):
    """tf-minute candles on the NSE grid (09:15, 09:45, 10:15 ... for 30; 09:15, 10:15 ... for 60)."""
    return Z.session_bars(m, tf, cache, NSE_OPEN)


def bar_vol(m, b, cache):
    """Volume of each candle of b."""
    key = ("sj_bvol", int(b.tf), id(b))
    if key not in cache:
        v = np.asarray(m.vol, float)
        cache[key] = np.add.reduceat(v, b.i0) if len(b.i0) else np.zeros(0)
    return cache[key]


def first_bar_rvol(m, b, cache, n: int = 10):
    """Per session d: the volume of its first candle of b over the mean first-candle volume of the n sessions before
    (NaN when fewer than n sessions are known)."""
    key = ("sj_rvol1", int(b.tf), n)
    if key not in cache:
        vol = bar_vol(m, b, cache)
        firsts = np.full(m.n_days, np.nan)
        for d in range(m.n_days):
            js = days(b, d)
            if js and int(b.ist0[js[0]]) == NSE_OPEN:
                firsts[d] = vol[js[0]]
        out = np.full(m.n_days, np.nan)
        for d in range(n, m.n_days):
            prior = firsts[d - n:d]
            if np.all(np.isfinite(prior)) and np.mean(prior) > 0 and np.isfinite(firsts[d]):
                out[d] = firsts[d] / np.mean(prior)
        cache[key] = out
    return cache[key]


def avg_daily_vol(m, cache, n: int = 10):
    """Per session d: the mean volume of the n sessions before d (NaN until n are known)."""
    key = ("sj_adv", n)
    if key not in cache:
        v = daily(m, cache)[4]
        out = np.full(m.n_days, np.nan)
        for d in range(n, m.n_days):
            w = v[d - n:d]
            if np.all(np.isfinite(w)):
                out[d] = float(np.mean(w))
        cache[key] = out
    return cache[key]


def cum_vol(m, b, cache):
    """Volume of session so far at each candle of b (its own candle included)."""
    key = ("sj_cumvol", int(b.tf), id(b))
    if key not in cache:
        v = bar_vol(m, b, cache)
        out = np.zeros(len(v))
        for d in range(m.n_days):
            js = days(b, d)
            if js:
                out[js[0]:js[-1] + 1] = np.cumsum(v[js[0]:js[-1] + 1])
        cache[key] = out
    return cache[key]


def expire(b, j, n: int, js) -> int:
    """The last row a stop-entry placed after candle j may fill: n candles later, within the same session."""
    return int(b.i1[min(j + n, js[-1])])


def nr_days(m, cache, n: int = 7):
    """Per session d: True when session d - 1 had the narrowest high-low range of the n sessions ending with it
    (NR7 for n = 7), known at session d's open."""
    key = ("sj_nr", n)
    if key not in cache:
        _, h, l, _, _, _ = daily(m, cache)
        r = h - l
        out = np.zeros(m.n_days, bool)
        for d in range(n, m.n_days):
            w = r[d - n:d]
            out[d] = bool(np.all(np.isfinite(w)) and w[-1] <= np.min(w))
        cache[key] = out
    return cache[key]


# ── pool contexts ───────────────────────────────────────────────────────────────────────────────────────────────

# minutes at which the morning snapshot records each stock's close (the close of the 5-minute candle ENDING then)
SNAP = (T(9, 20), T(9, 25), T(9, 30), T(9, 35), T(9, 45), T(10, 0), T(10, 15), T(10, 30))


def _close_by(m, d, minute):
    """Close of the last row of day d that ENDS at or before `minute` (5-minute rows: start <= minute - 5)."""
    r = Z.last_row_before(m, d, minute - 4)
    return (float(m.c[r]), r) if r is not None else (float("nan"), None)


# The NIFTY 50 constituents (NSE's list of 8 Nov 2026: backend/research/sel15_nifty50_2026_11/
# nifty50_constituents_2026-11-08.csv; every one is in the desk's stock pool) - for methods whose video trades only
# NIFTY 50 stocks.
NIFTY50 = frozenset((
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK", "BAJAJ-AUTO", "BAJAJFINSV", "BAJFINANCE", "BEL",
    "BHARTIARTL", "BSE", "CIPLA", "COALINDIA", "DRREDDY", "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK",
    "HDFCLIFE", "HINDALCO", "HINDUNILVR", "ICICIBANK", "INDIGO", "INFY", "ITC", "JIOFIN", "JSWSTEEL", "KOTAKBANK", "LT",
    "M&M", "MARUTI", "MAXHEALTH", "NESTLEIND", "NTPC", "ONGC", "POWERGRID", "RELIANCE", "SBILIFE", "SBIN", "SHRIRAMFIN",
    "SUNPHARMA", "TATACONSUM", "TATASTEEL", "TCS", "TECHM", "TITAN", "TMPV", "TRENT", "ULTRACEMCO",
))


def morning(pool) -> dict:
    """{date: {name: row}} - every stock of the pool on every session from its second, with the values a stock
    selection reads in the morning. Each field is known at the time its name gives (prev_*: the previous session;
    open / gap: 09:15; c0920 / v0920 / h0920 / l0920: the close / volume / high / low of the 09:15 candle, known at 09:20;
    c0930, h0930, l0930, v0930: the 09:15-09:30 window, known at 09:30; c0945 ... c1030 likewise; adv10 / v1avg10: the
    mean daily volume / mean first-candle volume of the 10 sessions before; value_prev: the previous session's traded
    value; rng10: the mean daily high-low range over close of the 10 sessions before; vmax3: the largest 5-minute
    candle volume of the 3 sessions before, known at 09:15; vr0920: v0920 / vmax3, known at 09:20).
    A rule may read a field only at or after its time; the look-ahead check cuts the pool and recomputes this."""
    out: dict = {}
    for m in pool:
        vol = np.asarray(m.vol, float)
        o, h, l, c, v, val = (np.full(m.n_days, np.nan) for _ in range(6))
        first_v = np.full(m.n_days, np.nan)
        bar_max = np.full(m.n_days, np.nan)
        for d in range(m.n_days):
            a, z = int(m.d0[d]), int(m.d1[d])
            if z > a:
                o[d], h[d], l[d], c[d] = m.o[a], np.max(m.h[a:z]), np.min(m.l[a:z]), m.c[z - 1]
                v[d] = float(np.nansum(vol[a:z]))
                val[d] = float(np.nansum(vol[a:z] * np.asarray(m.c[a:z], float)))
                bar_max[d] = float(np.nanmax(vol[a:z])) if np.any(np.isfinite(vol[a:z])) else np.nan
                if int(m.ist[a]) == NSE_OPEN:
                    first_v[d] = vol[a]
        for d in range(1, m.n_days):
            a, z = int(m.d0[d]), int(m.d1[d])
            if z <= a or int(m.ist[a]) != NSE_OPEN or not m.prev_ok[d] or not c[d - 1] > 0:
                continue
            row = {"prev_open": o[d - 1], "prev_high": h[d - 1], "prev_low": l[d - 1], "prev_close": c[d - 1],
                   "prev_vol": v[d - 1], "value_prev": val[d - 1], "open": float(m.o[a]),
                   "gap": float(m.o[a]) / c[d - 1] - 1}
            row["agap"] = abs(row["gap"])                  # known at 09:15, for rankings by the gap's size
            lo10 = max(0, d - 10)
            if d >= 10:
                row["adv10"] = float(np.nanmean(v[lo10:d]))
                row["v1avg10"] = float(np.nanmean(first_v[lo10:d]))
                row["rng10"] = float(np.nanmean((h[lo10:d] - l[lo10:d]) / c[lo10:d]))
            for mi in SNAP:
                cl, r = _close_by(m, d, mi)
                if r is None or int(m.ist[r]) + 5 != mi:
                    continue                               # that candle has not closed yet (or is missing)
                tag = f"{mi // 60:02d}{mi % 60:02d}"
                row["c" + tag] = cl
                row["h" + tag] = float(np.max(m.h[a:r + 1]))
                row["l" + tag] = float(np.min(m.l[a:r + 1]))
                row["v" + tag] = float(np.nansum(vol[a:r + 1]))
                row["chg" + tag] = cl / c[d - 1] - 1
            if d >= 3:
                w3 = bar_max[d - 3:d]                      # the 3 sessions before only
                if np.all(np.isfinite(w3)) and np.all(w3 > 0):
                    row["vmax3"] = float(np.max(w3))
                    if "v0920" in row:
                        row["vr0920"] = row["v0920"] / row["vmax3"]
            out.setdefault(str(m.date[d]), {})[m.name] = row
    return out


def nifty_minutes(nifty) -> dict:
    """{date: (IST minute of each row, open, high, low, close, previous session's close)} of NIFTY's index minutes."""
    out = {}
    if nifty is None:
        return out
    for d in range(1, nifty.n_days):
        a, z = int(nifty.d0[d]), int(nifty.d1[d])
        if z <= a:
            continue
        pc = Z.prev_close(nifty, d)
        out[str(nifty.date[d])] = (np.asarray(nifty.ist[a:z], np.int32), np.asarray(nifty.o[a:z], float),
                                   np.asarray(nifty.h[a:z], float), np.asarray(nifty.l[a:z], float),
                                   np.asarray(nifty.c[a:z], float), float(pc))
    return out


def nifty_at(cx_nifty, date: str, minute: int):
    """NIFTY at `minute` IST on `date` from the sj_nifty context: (last close of a minute row ENDING by then, the day's
    open, the previous close), or None. Index rows are one minute long, so the row that ends at `minute` starts at
    minute - 1."""
    v = (cx_nifty or {}).get(date)
    if v is None:
        return None
    ist, o, h, l, c, pc = v
    k = int(np.searchsorted(ist, minute - 1, "right")) - 1
    if k < 0:
        return None
    return float(c[k]), float(o[0]), pc


def contexts(needs: set, pool=None, nifty=None) -> dict:
    """The p['ctx'] entries the list-J stock books need (computed once per pool, from data known at each time)."""
    cx = {}
    if "sj_morning" in needs and pool is not None:
        cx["sj_morning"] = morning(list(pool))
    if "sj_nifty" in needs:
        cx["sj_nifty"] = nifty_minutes(nifty)
    return cx


_RANKED: dict = {}


def _cond_key(cond):
    """A key for a condition function: its code plus the values it closes over (None when they cannot be hashed)."""
    if cond is None:
        return ()
    try:
        cells = tuple(c.cell_contents for c in (cond.__closure__ or ()))
        hash(cells)
        return (cond.__code__, cells, cond.__defaults__)
    except Exception:  # noqa: BLE001
        return None


def ranked(cx_day: dict, field: str, n: int, top: bool = True, cond=None) -> list:
    """The names of the n stocks with the largest (top=True) or smallest `field` in one session's morning snapshot,
    among those that have it and pass cond(row); ties by name. Computed once per session snapshot, field, n, side and
    condition, and reused by every stock of the pool (a book calls it once per stock and session)."""
    ck = _cond_key(cond)
    key = None if ck is None or cx_day is None else (id(cx_day), field, n, top, ck)
    if key is not None:
        hit = _RANKED.get(key)
        if hit is not None and hit[0] is cx_day:        # the snapshot is held by the entry, so its id cannot be reused
            return hit[1]
    rows = [(r[field], nm) for nm, r in (cx_day or {}).items() if field in r and np.isfinite(r[field]) and (cond is None or cond(r))]
    rows.sort(key=lambda x: ((-x[0]) if top else x[0], x[1]))
    out = [nm for _, nm in rows[:n]]
    if key is not None:
        if len(_RANKED) > 200_000:
            _RANKED.clear()
        _RANKED[key] = (cx_day, out)
    return out
