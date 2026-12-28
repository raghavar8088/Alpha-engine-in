"""Strategy card -> candidate entries. A signal on a bar is known when the bar CLOSES (time T = bar close).

signals(card, ctx) returns dict:
  T   int64  signal bar close times (sorted), after filters and session
  d   int8   +1 buy a call, -1 buy a put, 0 non-directional (straddle / strangle)
  lo, hi     the signal candle's low and high (for 'signal_candle' underlying stops)
  atr        ATR(14) of the signal timeframe at the signal bar
  rawL, rawS all long / short signal times before filters (for opposite-signal exits)
"""
from __future__ import annotations

import math

import numpy as np

from btc_top50 import ind as I

TFM = {"1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "2h": 120, "3h": 180, "4h": 240, "6h": 360, "12h": 720, "1d": 1440, "1w": 10080}
DAYS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}


def hhmm(s) -> int:
    h, m = str(s).split(":")
    return int(h) * 60 + int(m)


def _nbytes(v):
    if isinstance(v, np.ndarray):
        return v.nbytes
    if isinstance(v, (tuple, list)):
        return sum(_nbytes(x) for x in v if not isinstance(x, dict))
    return 64


class Ctx:
    """caches indicator arrays across the versions of one card; bounded by bytes (RAM on this PC is tight)."""
    LIMIT = int(float(__import__("os").getenv("BTCOPT_CACHE_MB", "450")) * 2**20)

    def __init__(self, under, iv=None):
        self.U = under
        self.iv = iv              # (t, iv) hourly ATM implied volatility of the nearest daily, or None
        self.cache = {}
        self.size = 0

    def bars(self, tf):
        return self.U.bars(TFM[tf])

    def put(self, key, v):
        nb = _nbytes(v)
        if self.size + nb > self.LIMIT:
            self.cache.clear()
            self.size = 0
        self.cache[key] = v
        self.size += nb

    def get(self, key, fn):
        v = self.cache.get(key)
        if v is None:
            v = fn()
            self.put(key, v)
        return v


def _f(p, k, default):
    v = p.get(k, default)
    try:
        return float(v)
    except (TypeError, ValueError):
        return float(default)


def _i(p, k, default):
    return max(int(round(_f(p, k, default))), 1)


def _first_per_session(cond, sid):
    """keep only the first True of each session."""
    out = np.zeros(len(cond), bool)
    idx = np.where(cond)[0]
    if len(idx):
        s = sid[idx]
        keep = np.r_[True, s[1:] != s[:-1]]
        out[idx[keep]] = True
    return out


def _session_levels_1m(U, anchor_min, period_s=86400):
    """per-minute: session number, and the PREVIOUS session's high and low (sessions start at anchor_min after 00:00 UTC)."""
    sid = (U.t - anchor_min * 60) // period_s
    starts = np.r_[0, np.where(np.diff(sid) != 0)[0] + 1]
    hi = np.maximum.reduceat(U.h, starts)
    lo = np.minimum.reduceat(U.l, starts)
    grp = np.cumsum(np.r_[True, np.diff(sid) != 0]) - 1
    ph = np.r_[np.nan, hi[:-1]][grp]
    pl = np.r_[np.nan, lo[:-1]][grp]
    return sid, ph, pl


def _sessions_1m(U, ds):
    """per-minute session index; per session: open, high, low, close (sessions start ds minutes after 00:00 UTC)."""
    sid = (U.t - ds * 60) // 86400
    chg = np.r_[True, np.diff(sid) != 0]
    starts = np.where(chg)[0]
    grp = np.cumsum(chg) - 1
    O_ = U.o[starts].astype(np.float64)
    H_ = np.maximum.reduceat(U.h, starts).astype(np.float64)
    L_ = np.minimum.reduceat(U.l, starts).astype(np.float64)
    ends = np.r_[starts[1:], len(U.t)] - 1
    C_ = U.c[ends].astype(np.float64)
    return sid, grp, O_, H_, L_, C_


def _at_bars(U, b, arr_1m):
    """value of a per-minute array at each bar's last minute (the minute that closes the bar)."""
    i = U.i(b["t_close"] - 60)
    i = np.clip(i, 0, U.n - 1)
    return arr_1m[i]


def raw_signals(card, ctx):
    g = card["signal"]
    tf, typ, p = g["tf"], g["type"], g.get("params") or {}
    U = ctx.U
    b = ctx.bars(tf)
    o, h, l, c, v, T = b["o"], b["h"], b["l"], b["c"], b["v"], b["t_close"]
    n = len(c)
    L = np.zeros(n, bool)
    S = np.zeros(n, bool)
    A = None                                     # non-directional signal, if the type is one
    key = (tf, typ, tuple(sorted((k, str(x)) for k, x in p.items())))
    cached = ctx.cache.get(("raw",) + key)
    if cached is not None:
        return cached

    def m(x, ln, kind):
        return ctx.get((tf, "ma", kind, int(ln), id(x) if x is not c else "c"), lambda: I.ma(x, int(ln), kind))

    if typ == "ema_cross":
        f, s_ = m(c, _i(p, "fast", 9), p.get("ma", "ema")), m(c, _i(p, "slow", 21), p.get("ma", "ema"))
        L, S = I.cross_up(f, s_), I.cross_dn(f, s_)
    elif typ == "price_ma_cross":
        mm = m(c, _i(p, "length", 20), p.get("ma", "ema"))
        L, S = I.cross_up(c, mm), I.cross_dn(c, mm)
    elif typ == "triple_ma":
        kind = p.get("ma", "ema")
        f, mi, s_ = m(c, _i(p, "fast", 5), kind), m(c, _i(p, "mid", 13), kind), m(c, _i(p, "slow", 34), kind)
        with np.errstate(invalid="ignore"):
            up, dn = (f > mi) & (mi > s_), (f < mi) & (mi < s_)
        L, S = up & ~np.r_[False, up[:-1]], dn & ~np.r_[False, dn[:-1]]
    elif typ in ("rsi", "mfi", "williams_r"):
        ln = _i(p, "length", 14)
        if typ == "rsi":
            x = ctx.get((tf, "rsi", ln), lambda: I.rsi(c, ln))
            lo_, up_ = _f(p, "lower", 30), _f(p, "upper", 70)
        elif typ == "mfi":
            x = ctx.get((tf, "mfi", ln), lambda: I.mfi(h, l, c, v, ln))
            lo_, up_ = _f(p, "lower", 20), _f(p, "upper", 80)
        else:
            x = ctx.get((tf, "wr", ln), lambda: I.williams_r(h, l, c, ln))
            lo_, up_ = _f(p, "lower", -80), _f(p, "upper", -20)
        mode = p.get("mode", "revert")
        if mode == "revert":
            L, S = I.cross_up(x, lo_), I.cross_dn(x, up_)
        elif mode == "breakout":
            L, S = I.cross_up(x, up_), I.cross_dn(x, lo_)
        else:
            mid = 50.0 if typ != "williams_r" else -50.0
            L, S = I.cross_up(x, mid), I.cross_dn(x, mid)
    elif typ == "macd":
        mm, sg, hs = ctx.get((tf, "macd", _i(p, "fast", 12), _i(p, "slow", 26), _i(p, "signal", 9)),
                             lambda: I.macd(c, _i(p, "fast", 12), _i(p, "slow", 26), _i(p, "signal", 9)))
        mode = p.get("mode", "signal")
        if mode == "signal":
            L, S = I.cross_up(mm, sg), I.cross_dn(mm, sg)
        elif mode == "zero":
            L, S = I.cross_up(mm, 0.0), I.cross_dn(mm, 0.0)
        else:
            L, S = I.cross_up(hs, 0.0), I.cross_dn(hs, 0.0)
    elif typ in ("bollinger", "bb_squeeze", "keltner"):
        if typ == "keltner":
            mid = m(c, _i(p, "ema_length", 20), "ema")
            w = _f(p, "mult", 2.0) * ctx.get((tf, "atr", _i(p, "atr_length", 10)), lambda: I.atr(h, l, c, _i(p, "atr_length", 10)))
        else:
            ln = _i(p, "length", 20)
            mid = m(c, ln, "sma")
            w = _f(p, "mult", 2.0) * ctx.get((tf, "std", ln), lambda: I.rstd(c, ln))
        upb, lob = mid + w, mid - w
        mode = p.get("mode", "breakout")
        if typ == "bb_squeeze":
            with np.errstate(invalid="ignore", divide="ignore"):
                bw = (upb - lob) / mid
            rk = I.pct_rank(bw, _i(p, "lookback", 120))
            sq = I.shift(rk, 1) <= _f(p, "squeeze_pct", 20)
            L, S = sq & I.cross_up(c, upb), sq & I.cross_dn(c, lob)
        elif mode == "breakout":
            L, S = I.cross_up(c, upb), I.cross_dn(c, lob)
        else:
            L, S = I.cross_up(c, lob), I.cross_dn(c, upb)
    elif typ == "supertrend":
        d = ctx.get((tf, "st", _i(p, "atr_length", 10), _f(p, "mult", 3)), lambda: I.supertrend(h, l, c, _i(p, "atr_length", 10), _f(p, "mult", 3)))
        pd_ = I.shift(d, 1)
        L, S = (d == 1) & (pd_ == -1), (d == -1) & (pd_ == 1)
    elif typ == "donchian":
        ln = _i(p, "length", 20)
        hh, ll = I.shift(I.rmax(h, ln), 1), I.shift(I.rmin(l, ln), 1)
        with np.errstate(invalid="ignore"):
            up, dn = c > hh, c < ll
        L, S = up & ~np.r_[False, up[:-1]], dn & ~np.r_[False, dn[:-1]]
    elif typ == "orb":
        st, mins, valid = hhmm(p.get("start", "00:00")), _i(p, "minutes", 15), _f(p, "valid_min", 240)
        buf = _f(p, "buffer_pct", 0.0) / 100.0
        sid = (T - 1 - st * 60) // 86400
        day0 = sid * 86400 + st * 60                     # session anchor (unix)
        r_end = day0 + mins * 60
        # range from 1-minute data
        def rng():
            s1 = (U.t - st * 60) // 86400
            inr = (U.t - (s1 * 86400 + st * 60)) < mins * 60
            idx = np.where(inr)[0]
            ss = s1[idx]
            starts = np.r_[0, np.where(np.diff(ss) != 0)[0] + 1]
            return ss[starts], np.maximum.reduceat(U.h[idx], starts), np.minimum.reduceat(U.l[idx], starts)
        rs, rh, rl = ctx.get(("orb_rng", st, mins), rng)
        j = np.searchsorted(rs, sid)
        j = np.clip(j, 0, len(rs) - 1)
        okj = rs[j] == sid
        hi_, lo_ = np.where(okj, rh[j], np.nan), np.where(okj, rl[j], np.nan)
        win = (T > r_end) & (T <= r_end + valid * 60)
        with np.errstate(invalid="ignore"):
            L = _first_per_session(win & (c > hi_ * (1 + buf)), sid)
            S = _first_per_session(win & (c < lo_ * (1 - buf)), sid)
    elif typ == "prev_day_break":
        ds = hhmm(p.get("day_start", "00:00"))
        buf = _f(p, "buffer_pct", 0.0) / 100.0
        sid1, ph, pl = ctx.get(("pdl", ds), lambda: _session_levels_1m(U, ds))
        PH, PL = _at_bars(U, b, ph), _at_bars(U, b, pl)
        sid = (T - 1 - ds * 60) // 86400
        with np.errstate(invalid="ignore"):
            L = _first_per_session(c > PH * (1 + buf), sid)
            S = _first_per_session(c < PL * (1 - buf), sid)
    elif typ == "vwap":
        ds = hhmm(p.get("day_start", "00:00"))
        sid = I.session_id(T, ds)
        vw, sd = ctx.get((tf, "vwap", ds), lambda: I.vwap_session(h, l, c, v, sid))
        mode, bm = p.get("mode", "cross"), _f(p, "band_mult", 2.0)
        if mode == "cross":
            L, S = I.cross_up(c, vw), I.cross_dn(c, vw)
        elif mode == "band_revert":
            L, S = I.cross_up(c, vw - bm * sd), I.cross_dn(c, vw + bm * sd)
        else:
            L, S = I.cross_up(c, vw + bm * sd), I.cross_dn(c, vw - bm * sd)
        first = np.r_[True, sid[1:] != sid[:-1]]
        L &= ~first; S &= ~first
    elif typ == "stochastic":
        k, d = ctx.get((tf, "stoch", _i(p, "k", 14), _i(p, "d", 3), _i(p, "smooth", 3)),
                       lambda: I.stochastic(h, l, c, _i(p, "k", 14), _i(p, "d", 3), _i(p, "smooth", 3)))
        cu, cd = I.cross_up(k, d), I.cross_dn(k, d)
        if p.get("mode", "revert") == "revert":
            with np.errstate(invalid="ignore"):
                L, S = cu & (I.shift(k, 1) < _f(p, "lower", 20)), cd & (I.shift(k, 1) > _f(p, "upper", 80))
        else:
            L, S = cu, cd
    elif typ == "stoch_rsi":
        rl, sl_ = _i(p, "rsi_length", 14), _i(p, "stoch_length", 14)
        def srsi():
            r = I.rsi(c, rl)
            lo_, hi_ = I.rmin(r, sl_), I.rmax(r, sl_)
            with np.errstate(invalid="ignore", divide="ignore"):
                st = np.where(hi_ > lo_, 100 * (r - lo_) / (hi_ - lo_), 50.0)
            st[np.isnan(lo_)] = np.nan
            kk = I.sma(st, _i(p, "k", 3))
            return kk, I.sma(kk, _i(p, "d", 3))
        k, d = ctx.get((tf, "srsi", rl, sl_, _i(p, "k", 3), _i(p, "d", 3)), srsi)
        cu, cd = I.cross_up(k, d), I.cross_dn(k, d)
        if p.get("mode", "revert") == "revert":
            with np.errstate(invalid="ignore"):
                L, S = cu & (I.shift(k, 1) < _f(p, "lower", 20)), cd & (I.shift(k, 1) > _f(p, "upper", 80))
        else:
            L, S = cu, cd
    elif typ == "vol_breakout":
        ds = hhmm(p.get("day_start", "00:00"))
        kk, nd = _f(p, "k", 0.5), _i(p, "lookback_days", 1)
        rmode = p.get("range", "hl")
        def lv():
            sid1, grp, O_, H_, L_, C_ = _sessions_1m(U, ds)
            if rmode == "dual_thrust":
                hh, ll = I.rmax(H_, nd), I.rmin(L_, nd)
                hc, lc = I.rmax(C_, nd), I.rmin(C_, nd)
                rg = np.maximum(hh - lc, hc - ll)
            else:
                rg = I.sma(H_ - L_, nd)
            rg = np.r_[np.nan, rg[:-1]]                  # previous sessions only
            return O_[grp] + kk * rg[grp], O_[grp] - kk * rg[grp]
        up1, dn1 = ctx.get(("volbo", ds, kk, nd, rmode), lv)
        UPb, DNb = _at_bars(U, b, up1), _at_bars(U, b, dn1)
        sid = (T - 1 - ds * 60) // 86400
        with np.errstate(invalid="ignore"):
            L = _first_per_session(c > UPb, sid)
            S = _first_per_session(c < DNb, sid)
    elif typ == "pivot":
        ds = hhmm(p.get("day_start", "00:00"))
        lvl, mode = str(p.get("level", "R1")).upper(), p.get("mode", "breakout")
        def pv():
            sid1, grp, O_, H_, L_, C_ = _sessions_1m(U, ds)
            H1, L1, C1 = np.r_[np.nan, H_[:-1]], np.r_[np.nan, L_[:-1]], np.r_[np.nan, C_[:-1]]
            P_ = (H1 + L1 + C1) / 3
            if lvl in ("R1", "S1"):
                hi_, lo_ = 2 * P_ - L1, 2 * P_ - H1
            elif lvl in ("R2", "S2"):
                hi_, lo_ = P_ + (H1 - L1), P_ - (H1 - L1)
            elif lvl in ("R3", "S3"):
                hi_, lo_ = H1 + 2 * (P_ - L1), L1 - 2 * (H1 - P_)
            elif lvl == "CPR":
                bc = (H1 + L1) / 2
                tc = 2 * P_ - bc
                hi_, lo_ = np.fmax(tc, bc), np.fmin(tc, bc)
            else:
                hi_, lo_ = P_, P_
            return hi_[grp], lo_[grp]
        hi1, lo1 = ctx.get(("pivot", ds, lvl), pv)
        HIb, LOb = _at_bars(U, b, hi1), _at_bars(U, b, lo1)
        sid = (T - 1 - ds * 60) // 86400
        with np.errstate(invalid="ignore"):
            if mode == "breakout":
                L = _first_per_session(I.cross_up(c, HIb), sid)
                S = _first_per_session(I.cross_dn(c, LOb), sid)
            else:
                L = _first_per_session((l < LOb) & (c > LOb), sid)
                S = _first_per_session((h > HIb) & (c < HIb), sid)
    elif typ == "awesome":
        fa, sa = _i(p, "fast", 5), _i(p, "slow", 34)
        ao = ctx.get((tf, "ao", fa, sa), lambda: I.sma((h + l) / 2, fa) - I.sma((h + l) / 2, sa))
        if p.get("mode", "zero") == "zero":
            L, S = I.cross_up(ao, 0.0), I.cross_dn(ao, 0.0)
        else:
            a1, a2 = I.shift(ao, 1), I.shift(ao, 2)
            with np.errstate(invalid="ignore"):
                L = (ao > a1) & (a1 <= a2)
                S = (ao < a1) & (a1 >= a2)
    elif typ == "ema_alert":
        ln = _i(p, "length", 5)
        e = m(c, ln, "ema")
        ph, pl, pe = I.shift(h, 1), I.shift(l, 1), I.shift(e, 1)
        with np.errstate(invalid="ignore"):
            L = (ph < pe) & (c > ph)                     # alert candle wholly below the EMA, then a close above its high
            S = (pl > pe) & (c < pl)                     # alert candle wholly above the EMA, then a close below its low
    elif typ == "adx_di":
        a, pdi, mdi = ctx.get((tf, "adx", _i(p, "length", 14)), lambda: I.adx(h, l, c, _i(p, "length", 14)))
        with np.errstate(invalid="ignore"):
            ok = a >= _f(p, "adx_min", 20)
        L, S = I.cross_up(pdi, mdi) & ok, I.cross_dn(pdi, mdi) & ok
    elif typ == "psar":
        d = ctx.get((tf, "psar", _f(p, "step", 0.02), _f(p, "max", 0.2)), lambda: I.psar(h, l, _f(p, "step", 0.02), _f(p, "max", 0.2)))
        pd_ = I.shift(d, 1)
        L, S = (d == 1) & (pd_ == -1), (d == -1) & (pd_ == 1)
    elif typ == "heikin_ashi":
        ho, hc = ctx.get((tf, "ha"), lambda: I.heikin_ashi(o, h, l, c))
        g_, r_ = hc > ho, hc < ho
        k = _i(p, "confirm", 1)
        L = g_.copy(); S = r_.copy()
        for j in range(1, k):
            L &= np.r_[np.zeros(j, bool), g_[:-j]]
            S &= np.r_[np.zeros(j, bool), r_[:-j]]
        L &= np.r_[np.zeros(k, bool), r_[:-k]]
        S &= np.r_[np.zeros(k, bool), g_[:-k]]
    elif typ == "ichimoku":
        tk, kj = _i(p, "tenkan", 9), _i(p, "kijun", 26)
        ten = (I.rmax(h, tk) + I.rmin(l, tk)) / 2
        kij = (I.rmax(h, kj) + I.rmin(l, kj)) / 2
        if p.get("mode", "tk") == "tk":
            L, S = I.cross_up(ten, kij), I.cross_dn(ten, kij)
        else:
            sa = I.shift((ten + kij) / 2, kj)
            sb = I.shift((I.rmax(h, 2 * kj) + I.rmin(l, 2 * kj)) / 2, kj)
            top, bot = np.fmax(sa, sb), np.fmin(sa, sb)
            L, S = I.cross_up(c, top), I.cross_dn(c, bot)
    elif typ == "candle":
        pat = p.get("pattern", "engulfing")
        body, rng = np.abs(c - o), h - l
        lw, uw = np.minimum(o, c) - l, h - np.maximum(o, c)
        gr, rd = c > o, c < o
        po, pc_ = I.shift(o, 1), I.shift(c, 1)
        with np.errstate(invalid="ignore"):
            if pat == "engulfing":
                L = gr & (pc_ < po) & (c >= po) & (o <= pc_)
                S = rd & (pc_ > po) & (c <= po) & (o >= pc_)
            elif pat == "hammer":
                L = (rng > 0) & (lw >= 2 * body) & (uw <= body)
                S = (rng > 0) & (uw >= 2 * body) & (lw <= body)
            elif pat == "pin_bar":
                L = (rng > 0) & (lw >= 0.66 * rng)
                S = (rng > 0) & (uw >= 0.66 * rng)
            elif pat == "inside_break":
                h2, l2, h1, l1 = I.shift(h, 2), I.shift(l, 2), I.shift(h, 1), I.shift(l, 1)
                ins = (h1 <= h2) & (l1 >= l2)
                L, S = ins & (c > h2), ins & (c < l2)
            elif pat == "three_in_row":
                L = gr & np.r_[False, gr[:-1]] & np.r_[False, False, gr[:-2]]
                S = rd & np.r_[False, rd[:-1]] & np.r_[False, False, rd[:-2]]
            elif pat == "outside_bar":
                ob = (h > I.shift(h, 1)) & (l < I.shift(l, 1))
                L, S = ob & (c > (h + l) / 2), ob & (c < (h + l) / 2)
            elif pat == "marubozu":
                L = (rng > 0) & (body >= 0.9 * rng) & gr
                S = (rng > 0) & (body >= 0.9 * rng) & rd
    elif typ == "roc":
        ln, th = _i(p, "length", 10), _f(p, "threshold_pct", 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            r = (c / I.shift(c, ln) - 1) * 100
        L, S = I.cross_up(r, th), I.cross_dn(r, -th)
    elif typ == "zscore":
        ln, z = _i(p, "length", 20), _f(p, "z", 2.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            zz = (c - I.sma(c, ln)) / I.rstd(c, ln)
        L, S = I.cross_up(zz, -z), I.cross_dn(zz, z)
    elif typ == "range_expansion":
        a = I.shift(ctx.get((tf, "atr", _i(p, "atr_length", 14)), lambda: I.atr(h, l, c, _i(p, "atr_length", 14))), 1)
        with np.errstate(invalid="ignore"):
            big = (h - l) > _f(p, "mult", 2.0) * a
        L, S = big & (c > o), big & (c < o)
    elif typ == "cci":
        x = ctx.get((tf, "cci", _i(p, "length", 20)), lambda: I.cci(h, l, c, _i(p, "length", 20)))
        lv = _f(p, "level", 100)
        if p.get("mode", "breakout") == "breakout":
            L, S = I.cross_up(x, lv), I.cross_dn(x, -lv)
        else:
            L, S = I.cross_up(x, -lv), I.cross_dn(x, lv)
    elif typ == "volume_spike":
        av = I.shift(I.sma(v, _i(p, "length", 20)), 1)
        with np.errstate(invalid="ignore"):
            big = (v > _f(p, "mult", 2.0) * av) & (av > 0)
        L, S = big & (c > o), big & (c < o)
    elif typ == "consecutive":
        k = _i(p, "n", 3)
        gr, rd = c > o, c < o
        G, R = gr.copy(), rd.copy()
        for j in range(1, k):
            G &= np.r_[np.zeros(j, bool), gr[:-j]]
            R &= np.r_[np.zeros(j, bool), rd[:-j]]
        G &= ~np.r_[False, G[:-1]]                 # first bar that completes the run
        R &= ~np.r_[False, R[:-1]]
        if p.get("mode", "follow") == "follow":
            L, S = G, R
        else:
            L, S = R, G
    elif typ == "sweep_reclaim":
        lvl = p.get("level", "prev_day")
        ds = hhmm(p.get("day_start", "00:00"))
        if lvl == "prev_week":
            # weeks start Monday 00:00 UTC (unix day 4 = Monday 5 Jan 1970)
            def wk():
                sid1 = (U.t - 4 * 86400) // (7 * 86400)
                starts = np.r_[0, np.where(np.diff(sid1) != 0)[0] + 1]
                hi = np.maximum.reduceat(U.h, starts); lo = np.minimum.reduceat(U.l, starts)
                grp = np.cumsum(np.r_[True, np.diff(sid1) != 0]) - 1
                return sid1, np.r_[np.nan, hi[:-1]][grp], np.r_[np.nan, lo[:-1]][grp]
            sid1, ph, pl = ctx.get(("pwk",), wk)
            sid = (T - 1 - 4 * 86400) // (7 * 86400)
        elif lvl == "asia":
            a0, a1 = hhmm(p.get("asia_start", "00:00")), hhmm(p.get("asia_end", "08:00"))
            def asia():
                s1 = (U.t - ds * 60) // 86400
                tod = ((U.t - s1 * 86400 - ds * 60) // 60)          # minutes since session start
                rel0, rel1 = (a0 - ds) % 1440, (a1 - ds) % 1440
                inr = (tod >= rel0) & (tod < rel1)
                idx = np.where(inr)[0]
                ss = s1[idx]
                starts = np.r_[0, np.where(np.diff(ss) != 0)[0] + 1]
                hs, ls = np.maximum.reduceat(U.h[idx], starts), np.minimum.reduceat(U.l[idx], starts)
                keys = ss[starts]
                j = np.clip(np.searchsorted(keys, s1), 0, len(keys) - 1)
                ok = (keys[j] == s1) & (tod >= rel1)                 # level known only after the range ends
                return s1, np.where(ok, hs[j], np.nan), np.where(ok, ls[j], np.nan)
            sid1, ph, pl = ctx.get(("asia", ds, a0, a1), asia)
            sid = (T - 1 - ds * 60) // 86400
        else:
            sid1, ph, pl = ctx.get(("pdl", ds), lambda: _session_levels_1m(U, ds))
            sid = (T - 1 - ds * 60) // 86400
        PH, PL = _at_bars(U, b, ph), _at_bars(U, b, pl)
        with np.errstate(invalid="ignore"):
            L = _first_per_session((l < PL) & (c > PL), sid)
            S = _first_per_session((h > PH) & (c < PH), sid)
    elif typ == "pullback_trend":
        hb = ctx.bars(p.get("htf", "1h"))
        hm = I.ma(hb["c"], _i(p, "htf_length", 50), p.get("ma", "ema"))
        j = np.searchsorted(hb["t_close"], T, side="right") - 1
        okj = j >= 0
        htc = np.where(okj, hb["c"][np.maximum(j, 0)], np.nan)
        htm = np.where(okj, hm[np.maximum(j, 0)], np.nan)
        lm = m(c, _i(p, "ltf_length", 20), p.get("ma", "ema"))
        with np.errstate(invalid="ignore"):
            L = (htc > htm) & I.cross_up(c, lm)
            S = (htc < htm) & I.cross_dn(c, lm)
    elif typ == "time":
        at = hhmm(p.get("at", "00:00"))
        side = p.get("side", "none")
        # the first bar that closes at or after the clock time each day
        hit = ((T - at * 60) % 86400) < TFM[tf] * 60
        if side == "long":
            L = hit
        elif side == "short":
            S = hit
        elif side == "none":
            A = hit
        else:
            lb = max(_i(p, "lookback_min", 60), 1)
            i_now = np.clip(U.i(T - 60), 0, U.n - 1)
            i_then = np.clip(i_now - lb, 0, U.n - 1)
            up = U.c[i_now] > U.c[i_then]
            if side == "trend":
                L, S = hit & up, hit & ~up
            else:
                L, S = hit & ~up, hit & up
    elif typ == "weekend_gap":
        # Monday 00:00 UTC vs Friday 21:00 UTC
        wd = ((T // 86400) + 3) % 7                           # 0 = Monday
        hit = (wd == 0) & ((T % 86400) == 0)
        i_now = np.clip(U.i(T - 60), 0, U.n - 1)
        i_fri = np.clip(U.i(T - 60 - (2 * 86400 + 3 * 3600)), 0, U.n - 1)
        up = U.c[i_now] > U.c[i_fri]
        if p.get("mode", "follow") == "follow":
            L, S = hit & up, hit & ~up
        else:
            L, S = hit & ~up, hit & up
    elif typ == "iv_low":
        if ctx.iv is None:
            raise ValueError("iv_low needs the implied-volatility series")
        it_, iv_ = ctx.iv
        look = int(_f(p, "lookback_days", 30) * 24)
        rk = ctx.get(("ivrank", look), lambda: I.pct_rank(iv_, look))
        j = np.searchsorted(it_, T, side="right") - 1
        A = (j >= 0) & (rk[np.maximum(j, 0)] <= _f(p, "pct", 20))
    elif typ == "rv_squeeze":
        ln = _i(p, "length", 24)
        lr = np.diff(np.log(c), prepend=np.nan)
        rv = I.rstd(lr, ln)
        A = I.pct_rank(rv, _i(p, "lookback", 240)) <= _f(p, "pct", 20)
    else:
        raise ValueError(f"unknown signal type {typ}")
    L = np.asarray(L, bool) & np.isfinite(c)
    S = np.asarray(S, bool) & np.isfinite(c)
    out = (T, L, S, (np.asarray(A, bool) if A is not None else None), b)
    ctx.put(("raw",) + key, out)
    return out


def _filter_masks(card, ctx, T):
    """(long_ok, short_ok) at each candidate time T."""
    lok = np.ones(len(T), bool)
    sok = np.ones(len(T), bool)
    U = ctx.U
    for f in card.get("filters") or []:
        ft, p = f["type"], f.get("params") or {}
        if ft == "vwap_side":
            ds = hhmm(p.get("day_start", "00:00"))
            b = ctx.bars("1m")
            sid = I.session_id(b["t_close"], ds)
            vw, _ = ctx.get(("1m", "vwap", ds), lambda: I.vwap_session(b["h"], b["l"], b["c"], b["v"], sid))
            i = np.clip(U.i(T - 60), 0, U.n - 1)
            lok &= U.c[i] > vw[i]
            sok &= U.c[i] < vw[i]
            continue
        if ft in ("iv_max", "iv_min"):
            if ctx.iv is None:
                continue
            it_, iv_ = ctx.iv
            j = np.searchsorted(it_, T, side="right") - 1
            val = np.where(j >= 0, iv_[np.maximum(j, 0)], np.nan)
            with np.errstate(invalid="ignore"):
                ok = val <= _f(p, "value", 9) if ft == "iv_max" else val >= _f(p, "value", 0)
            lok &= ok; sok &= ok
            continue
        if ft in ("iv_rank_max", "iv_rank_min", "iv_rv_max", "iv_rv_min"):
            # option volatility (hourly, nearest expiry) against its own last 30 days, or against how much BTC really moved in the last 24 hours
            it_, iv_ = ctx.iv
            j = np.searchsorted(it_, T, side="right") - 1
            if ft.startswith("iv_rank"):
                x = ctx.get(("ivrank", 720), lambda: I.pct_rank(iv_, 720))
            else:
                def ratio():
                    c5 = U.c[4::5]; t5 = U.t[4::5] + 60
                    r = np.r_[0.0, np.diff(np.log(c5))]
                    rv = np.sqrt(np.convolve(r * r, np.ones(288))[:len(r)] / 288 * 105120)
                    rv[:288] = np.nan
                    k = np.searchsorted(t5, it_, side="right") - 1
                    return iv_ / np.maximum(np.where(k >= 0, rv[np.maximum(k, 0)], np.nan), 0.05)
                x = ctx.get(("ivrv",), ratio)
            val = np.where(j >= 0, x[np.maximum(j, 0)], np.nan)
            with np.errstate(invalid="ignore"):
                ok = val <= _f(p, "value", 50) if ft.endswith("max") else val >= _f(p, "value", 50)
            lok &= ok; sok &= ok
            continue
        if ft in ("mom_side", "mom_against"):
            # BTC's move over the last minutes: at least so many % in the trade's direction (or against it)
            lb, need = _i(p, "minutes", 60), _f(p, "pct", 0.2)
            i1 = np.clip(U.i(T - 60), 0, U.n - 1)
            r = (U.c[i1] / U.c[np.maximum(i1 - lb, 0)] - 1) * 100
            up, dn = r >= need, r <= -need
            lok &= up if ft == "mom_side" else dn
            sok &= dn if ft == "mom_side" else up
            continue
        if ft in ("move_min", "move_max"):
            # BTC's high-to-low range over the last minutes, in %
            lb = _i(p, "minutes", 60)
            i1 = np.clip(U.i(T - 60), 0, U.n - 1)
            hh = ctx.get(("rmax1", lb), lambda: I.rmax(U.h, lb)); ll = ctx.get(("rmin1", lb), lambda: I.rmin(U.l, lb))
            with np.errstate(invalid="ignore"):
                x = (hh[i1] / ll[i1] - 1) * 100
                ok = x >= _f(p, "pct", 0.5) if ft == "move_min" else x <= _f(p, "pct", 1.0)
            lok &= ok; sok &= ok
            continue
        tf = p.get("tf", "1h")
        b = ctx.bars(tf)
        h, l, c, v = b["h"], b["l"], b["c"], b["v"]
        j = np.searchsorted(b["t_close"], T, side="right") - 1
        jj = np.maximum(j, 0)
        valid = j >= 0
        with np.errstate(invalid="ignore"):
            if ft == "trend_ma":
                mm = ctx.get((tf, "ma", p.get("ma", "ema"), _i(p, "length", 200), "c"), lambda: I.ma(c, _i(p, "length", 200), p.get("ma", "ema")))
                lok &= valid & (c[jj] > mm[jj]); sok &= valid & (c[jj] < mm[jj])
            elif ft == "rsi_side":
                r = ctx.get((tf, "rsi", _i(p, "length", 14)), lambda: I.rsi(c, _i(p, "length", 14)))
                lv = _f(p, "level", 50)
                lok &= valid & (r[jj] > lv); sok &= valid & (r[jj] < 100 - lv)
            elif ft in ("adx_min", "adx_max"):
                a, _, _ = ctx.get((tf, "adx", _i(p, "length", 14)), lambda: I.adx(h, l, c, _i(p, "length", 14)))
                ok = valid & ((a[jj] >= _f(p, "min", 20)) if ft == "adx_min" else (a[jj] <= _f(p, "max", 25)))
                lok &= ok; sok &= ok
            elif ft == "atr_pct":
                a = ctx.get((tf, "atr", _i(p, "length", 14)), lambda: I.atr(h, l, c, _i(p, "length", 14)))
                x = a[jj] / c[jj] * 100
                ok = valid & (x >= _f(p, "min_pct", 0)) & (x <= _f(p, "max_pct", 100))
                lok &= ok; sok &= ok
            elif ft == "supertrend_side":
                d = ctx.get((tf, "st", _i(p, "atr_length", 10), _f(p, "mult", 3)), lambda: I.supertrend(h, l, c, _i(p, "atr_length", 10), _f(p, "mult", 3)))
                lok &= valid & (d[jj] == 1); sok &= valid & (d[jj] == -1)
            elif ft == "volume_min":
                av = I.sma(v, _i(p, "length", 20))
                ok = valid & (v[jj] >= _f(p, "mult", 1.5) * av[jj])
                lok &= ok; sok &= ok
            elif ft == "macd_side":
                mm, sg, _ = ctx.get((tf, "macd", _i(p, "fast", 12), _i(p, "slow", 26), _i(p, "signal", 9)),
                                    lambda: I.macd(c, _i(p, "fast", 12), _i(p, "slow", 26), _i(p, "signal", 9)))
                lok &= valid & (mm[jj] > sg[jj]); sok &= valid & (mm[jj] < sg[jj])
            elif ft == "bb_width_max":
                ln = _i(p, "length", 20)
                mid = I.sma(c, ln)
                w = 2 * _f(p, "mult", 2) * I.rstd(c, ln)
                rk = I.pct_rank(w / mid, _i(p, "lookback", 120))
                ok = valid & (rk[jj] <= _f(p, "pct", 20))
                lok &= ok; sok &= ok
    return lok, sok


def _session_mask(card, T):
    s = card.get("session") or {}
    a, e = hhmm(s.get("start", "00:00")), hhmm(s.get("end", "24:00"))
    tod = (T % 86400) // 60
    if a == 0 and e >= 1440:
        ok = np.ones(len(T), bool)
    elif a < e:
        ok = (tod >= a) & (tod < e)
    else:
        ok = (tod >= a) | (tod < e)
    d = s.get("days", "all")
    wd = ((T // 86400) + 3) % 7                    # 0 = Monday
    if d == "weekdays":
        ok &= wd < 5
    elif d == "weekends":
        ok &= wd >= 5
    elif isinstance(d, list) and d:
        ok &= np.isin(wd, [DAYS[x] for x in d if x in DAYS])
    return ok


def signals(card, ctx, t_from, t_to):
    T, L, S, A, b = raw_signals(card, ctx)
    g = card["signal"]
    direction = g.get("direction", "both")
    struct = card["option"]["structure"]
    nondir = struct in ("straddle", "strangle") or direction == "none"
    a = ctx.get((g["tf"], "atr", 14), lambda: I.atr(b["h"], b["l"], b["c"], 14))
    rawL, rawS = T[L], T[S]
    if nondir:
        anyc = A if A is not None else (L | S)
        sel = np.where(anyc)[0]
        d = np.zeros(len(sel), np.int8)
    else:
        if A is not None and not (L.any() or S.any()):
            L = A                                  # a non-directional type used with single options: calls
        if direction == "long_only":
            S = np.zeros_like(S)
        elif direction == "short_only":
            L = np.zeros_like(L)
        sel = np.where(L | S)[0]
        d = np.where(L[sel], 1, -1).astype(np.int8)
        both = L[sel] & S[sel]
        if both.any():                              # contradictory bar: skip
            sel, d = sel[~both], d[~both]
    Tc = T[sel]
    keep = (Tc >= t_from) & (Tc < t_to)
    sel, d, Tc = sel[keep], d[keep], Tc[keep]
    lok, sok = _filter_masks(card, ctx, Tc)
    ok = np.where(d > 0, lok, np.where(d < 0, sok, lok | sok)) & _session_mask(card, Tc)
    sel, d, Tc = sel[ok], d[ok], Tc[ok]
    return {"T": Tc.astype(np.int64), "d": d, "lo": b["l"][sel], "hi": b["h"][sel], "atr": a[sel],
            "rawL": rawL, "rawS": rawS}
