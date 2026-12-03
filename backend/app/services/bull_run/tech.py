"""The price side of the Bull-Run module: indicators, the trend template, bull-run stages and the technical scores.

Pure numpy over (sessions x stocks) matrices, with no I/O and no app imports, so the backtest in
backend/research/bull_run_2026_12 runs this file unchanged on 15 years of NSE files. Every score below is computed the
same way there and here. Chart patterns (VCP, bases, flags, cup and handle) are descriptors only: they appear on the
page and in the tabs, but they are not in any score, because they are per-stock geometry the backtest does not replay.

INPUTS: O, H, L, C, V as float arrays (T sessions x N stocks), already adjusted for splits, bonuses and
consolidations, NaN on a day a stock did not trade. `prepare` fills short gaps (a stock that did not trade is marked
at its last close for up to 5 sessions) and returns the traded mask.

THE STAGES (rules, not judgement; the first that applies wins)
  An uptrend is B: close above the 200-day average and the 50-day above the 200-day. A run is a stretch of sessions
  where B held at least once in every 10 (so a dip of under two weeks does not end it). It starts at the lowest close
  in the 120 sessions before B first held.
  Not in a run:
    9 Bull Run Ended / Downtrend   a run ended in the last 60 sessions, or close below the 200-day with the 200-day
                                   falling over a month and the 50-day below it
    1 Accumulation                 otherwise: basing around a flat 200-day, or above it before the 50-day crosses up
  In a run:
    8 Weakening       B broke inside the 10-session grace, or close below the 50-day with the 50-day falling or the
                      close 15%+ below the run's peak
    7 Overextended    close 25%+ above the 50-day, or 70%+ above the 200-day, or RSI(14) 80+
    5 Accelerating    trend template 7+ of 8, 1-month and 3-month momentum both faster than a month earlier,
                      ADX 30+, close within 5% of the 52-week high
    6 Mature          run 250+ sessions old and 3-month momentum slower than 3 months ago, or 500+ sessions old
    4 Strong          all 8 template points, ADX 25+, within 10% of the 52-week high, RS rating 80+
    3 Confirmed       template 7+ of 8
    2 Early           in a run, template not yet complete
A stock with under 200 sessions of history has no stage (0).

THE TREND TEMPLATE (Minervini's eight points)
  close above the 150- and 200-day; 150-day above 200-day; 200-day rising over a month; 50-day above both;
  close above the 50-day; close 30%+ above the 52-week low; close within 25% of the 52-week high; RS rating 70+.
RS RATING: IBD's weighting of 3, 6, 9 and 12-month returns (40/20/20/20), ranked 1-99 across every stock that day.
"""

from __future__ import annotations

import math

import numpy as np

NAN = np.nan
YEAR = 252
GRACE = 10                     # sessions a run survives without B
TROUGH_LOOKBACK = 120          # sessions before B first held, searched for the run's starting low
MIN_HISTORY = 200              # sessions before a stage is given
ENDED_FOR = 60                 # sessions a finished run reads as ended before it can be a base again

STAGES = {
    0: ("none", "Insufficient price history"),
    1: ("accumulation", "Stage 1 - Accumulation"),
    2: ("early", "Stage 2 - Early Bull Run"),
    3: ("confirmed", "Stage 3 - Confirmed Bull Run"),
    4: ("strong", "Stage 4 - Strong Bull Run"),
    5: ("accelerating", "Stage 5 - Accelerating Bull Run"),
    6: ("mature", "Stage 6 - Mature Bull Run"),
    7: ("overextended", "Stage 7 - Overextended Bull Run"),
    8: ("weakening", "Stage 8 - Weakening Bull Run"),
    9: ("ended", "Stage 9 - Bull Run Ended / Downtrend"),
}
# Stages that are an established uptrend; 2 is a run the template has not confirmed yet.
CONFIRMED_STAGES = (3, 4, 5, 6, 7)
# Bull-run strength cannot exceed these in a stage that is not a healthy run.
STAGE_CAP = {1: 50.0, 8: 55.0, 9: 25.0}


# ── array helpers ────────────────────────────────────────────────────────────────


def shift(X: np.ndarray, k: int) -> np.ndarray:
    """X[t-k] aligned to t (k > 0 looks back), NaN where there is no such session."""
    out = np.full(X.shape, NAN, dtype=np.float64)
    if k == 0:
        out[:] = X
    elif 0 < k < X.shape[0]:
        out[k:] = X[:-k]
    return out


def ffill(X: np.ndarray, limit: int) -> np.ndarray:
    """Carry the last value forward over up to `limit` missing sessions."""
    out = np.array(X, dtype=np.float64, copy=True)
    age = np.zeros(X.shape[1:], dtype=np.int32)
    for t in range(1, out.shape[0]):
        m = np.isnan(out[t])
        age = np.where(m, age + 1, 0)
        out[t] = np.where(m & (age <= limit), out[t - 1], out[t])
    return out


def roll_sum(X: np.ndarray, n: int, min_count: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """(sum, count of non-NaN) over the last n sessions."""
    v = np.where(np.isnan(X), 0.0, X).astype(np.float64)
    c = np.cumsum(v, axis=0)
    k = np.cumsum(~np.isnan(X), axis=0).astype(np.float64)
    s, m = c.copy(), k.copy()
    s[n:] -= c[:-n]
    m[n:] -= k[:-n]
    return s, m


def roll_mean(X: np.ndarray, n: int, min_frac: float = 0.9) -> np.ndarray:
    s, m = roll_sum(X, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = s / m
    out[m < max(1, int(n * min_frac))] = NAN
    return out


def roll_std(X: np.ndarray, n: int) -> np.ndarray:
    s, m = roll_sum(X, n)
    s2, _ = roll_sum(np.asarray(X, dtype=np.float64) ** 2, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = s / m
        var = np.maximum(s2 / m - mean ** 2, 0.0)
    out = np.sqrt(var)
    out[m < int(n * 0.9)] = NAN
    return out


def _roll_ext(X: np.ndarray, n: int, fn, fill: float) -> np.ndarray:
    """Rolling max/min by doubling: log2(n) passes of elementwise max, never an n-wide window in memory."""
    A = np.where(np.isnan(X), fill, X).astype(np.float64)
    out, w = A.copy(), 1
    while w * 2 <= n:
        sh = np.full(out.shape, fill)
        sh[w:] = out[:-w]
        out = fn(out, sh)
        w *= 2
    if w < n:
        r = n - w
        sh = np.full(out.shape, fill)
        sh[r:] = out[:-r]
        out = fn(out, sh)
    out[np.isinf(out)] = NAN
    return out


def roll_max(X: np.ndarray, n: int) -> np.ndarray:
    return _roll_ext(X, n, np.maximum, -np.inf)


def roll_min(X: np.ndarray, n: int) -> np.ndarray:
    return _roll_ext(X, n, np.minimum, np.inf)


def roll_any(B: np.ndarray, n: int) -> np.ndarray:
    s, _ = roll_sum(B.astype(np.float64), n)
    return s > 0


def ewm(X: np.ndarray, alpha: float) -> np.ndarray:
    """Exponential average, seeded with the first value; a missing session carries the average."""
    out = np.full(X.shape, NAN)
    prev = np.full(X.shape[1:], NAN)
    for t in range(X.shape[0]):
        x = X[t]
        prev = np.where(np.isnan(prev), x, np.where(np.isnan(x), prev, prev + alpha * (x - prev)))
        out[t] = prev
    return out


def ema(X: np.ndarray, n: int) -> np.ndarray:
    return ewm(X, 2.0 / (n + 1))


def wilder(X: np.ndarray, n: int) -> np.ndarray:
    return ewm(X, 1.0 / n)


def band(x, pts) -> np.ndarray:
    """Piecewise-linear 0-100 score through (x, score) points; NaN stays NaN."""
    x = np.asarray(x, dtype=np.float64)
    xp = np.array([p[0] for p in pts], dtype=np.float64)
    fp = np.array([p[1] for p in pts], dtype=np.float64)
    out = np.interp(np.nan_to_num(x, nan=0.0), xp, fp)
    return np.where(np.isnan(x), NAN, out)


def wmean(parts: list[tuple[np.ndarray, float]]) -> np.ndarray:
    """Weighted mean of score arrays; a NaN part's weight goes to the parts present."""
    num = None
    den = None
    for arr, w in parts:
        a = np.asarray(arr, dtype=np.float64)
        ok = ~np.isnan(a)
        n_ = np.where(ok, a * w, 0.0)
        d_ = np.where(ok, w, 0.0)
        num = n_ if num is None else num + n_
        den = d_ if den is None else den + d_
    with np.errstate(invalid="ignore", divide="ignore"):
        out = num / den
    return np.where(den > 0, out, NAN)


def rank_pct(X: np.ndarray) -> np.ndarray:
    """Cross-sectional percentile, 1-99, of each row (NaN stays NaN)."""
    out = np.full(X.shape, NAN)
    for t in range(X.shape[0]):
        row = X[t]
        ok = ~np.isnan(row)
        n = int(ok.sum())
        if n < 20:
            continue
        order = np.argsort(row[ok], kind="mergesort")
        r = np.empty(n)
        r[order] = np.arange(n)
        out[t, ok] = 1 + 98 * r / max(n - 1, 1)
    return out


# ── preparation ──────────────────────────────────────────────────────────────────

SPLICE_MIN = 0.10      # an unadjusted action (demerger, capital reduction, rights) moving the price 10%+ is spliced
JUMP = 0.40            # a one-day |ln| move beyond any NSE price band: an unrecorded action, spliced


# Price ratios a missing split, bonus or consolidation leaves behind (1/k drops, k-fold rises, a:b bonuses).
ACTION_RATIOS = sorted({1 / k for k in (1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 15, 20, 25, 50, 100)} | {0.4, 0.6} |
                       {float(k) for k in (2, 4, 5, 10, 20, 50, 100)})


def _ratio_like(g: float, tol: float = 0.04) -> bool:
    return any(abs(g / x - 1) <= tol for x in ACTION_RATIOS)


def adjust(dates: list, syms: list[str], O, H, L, C, V, actions: dict[str, list[dict]]) -> list[dict]:
    """Put every price on today's share basis, in place. Returns the splices made. See adjust_arrays."""
    return adjust_arrays(dates, syms, [O, H, L, C], [V], C, actions)


def adjust_arrays(dates: list, syms: list[str], prices: list, volumes: list, ref, actions: dict[str, list[dict]]) -> list[dict]:
    """Adjust `prices` (multiplied) and `volumes` (divided) in place; `ref` is the close the gaps are read from and is
    normally one of `prices`. Passing an array of ones among `prices` returns the cumulative factor in it.

    `actions`: {symbol: [{"ex": date, "factor": float | None, "unadjusted": [labels]}]}, as
    nse_ratings_logic.parse_action reads NSE's corporate-actions feed. Bonuses, splits and consolidations multiply
    every earlier price by their factor (volume by its inverse). A demerger, capital reduction or rights issue has
    no share-count factor, so when its ex-date gap is 10%+ the earlier prices are scaled by that gap. A one-day move
    beyond |ln| 0.40 with no action in the feed is spliced only when it is a split-like ratio (1/2, 1/5, 1/10, 2x...,
    within 4%): that is a missing action. Any other big move is real (F&O stocks have no fixed band) and is kept.
    """
    import bisect
    T = len(dates)
    col = {s: i for i, s in enumerate(syms)}
    unadj: dict[tuple[int, int], str] = {}
    for sym, acts in actions.items():
        j = col.get(sym)
        if j is None:
            continue
        for a in acts:
            t_ex = bisect.bisect_left(dates, a["ex"])
            if t_ex <= 0 or t_ex >= T:
                continue
            f = a.get("factor")
            if f and f > 0 and abs(f - 1) > 1e-9:
                for X in prices:
                    X[:t_ex, j] *= f
                for X in volumes:
                    X[:t_ex, j] /= f
            if a.get("unadjusted"):
                unadj[(t_ex, j)] = ", ".join(a["unadjusted"])
    prev = ffill(ref, 100000)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.log(ref / np.concatenate([np.full((1, ref.shape[1]), NAN), prev[:-1]], axis=0))
    del prev
    big = np.abs(np.nan_to_num(r)) > JUMP
    for (t, j) in unadj:
        if abs(np.nan_to_num(r[t, j])) >= SPLICE_MIN:
            big[t, j] = True
    out = []
    for t, j in zip(*np.nonzero(big)):
        g = math.exp(float(r[t, j]))
        if (int(t), int(j)) not in unadj and not _ratio_like(g):
            continue                       # a real move (an F&O stock has no fixed band): kept as it happened
        for X in prices:
            X[:t, j] *= g
        for X in volumes:
            X[:t, j] /= g
        out.append({"j": int(j), "t": int(t), "gap": round((g - 1) * 100, 1), "why": unadj.get((int(t), int(j)), "")})
    return out


def prepare(O, H, L, C, V):
    """Fill short gaps: a stock that did not trade is marked flat at its last close (up to 5 sessions)."""
    traded = ~np.isnan(np.asarray(C, dtype=np.float64))
    Cf = ffill(C, 5)
    gap = ~traded & ~np.isnan(Cf)
    Of = np.where(gap, Cf, O).astype(np.float64)
    Hf = np.where(gap, Cf, H).astype(np.float64)
    Lf = np.where(gap, Cf, L).astype(np.float64)
    # a file without a high or low (rare) leaves the bar as its close
    Hf = np.where(np.isnan(Hf), Cf, np.fmax(Hf, Cf))
    Lf = np.where(np.isnan(Lf), Cf, np.fmin(Lf, Cf))
    Of = np.where(np.isnan(Of), Cf, Of)
    Vf = np.where(traded, np.nan_to_num(np.asarray(V, dtype=np.float64)), np.where(np.isnan(Cf), NAN, 0.0))
    return Of, Hf, Lf, Cf, Vf, traded


def rs_raw(Cf: np.ndarray) -> np.ndarray:
    """IBD's RS weighting: 40% the latest 3 months' return, 20% each of 6, 9 and 12 months."""
    with np.errstate(invalid="ignore", divide="ignore"):
        r3 = Cf / shift(Cf, 63) - 1
        r6 = Cf / shift(Cf, 126) - 1
        r9 = Cf / shift(Cf, 189) - 1
        r12 = Cf / shift(Cf, 252) - 1
    return 0.4 * r3 + 0.2 * r6 + 0.2 * r9 + 0.2 * r12


def period_index(day_keys: list) -> np.ndarray:
    """0, 0, 0, 1, 1, ... : a new number where the period key (an ISO week or a month) changes."""
    out = np.zeros(len(day_keys), dtype=np.int32)
    for i in range(1, len(day_keys)):
        out[i] = out[i - 1] + (day_keys[i] != day_keys[i - 1])
    return out


def period_sma(Cf: np.ndarray, pid: np.ndarray, n: int) -> np.ndarray:
    """An n-period average of period closes as a chart shows it on each day: the last n-1 completed periods plus
    today's close for the period in progress."""
    T = Cf.shape[0]
    last_of = np.r_[pid[1:] != pid[:-1], True]           # last session of each period
    ends = np.nonzero(last_of)[0]                          # session index of each period's close
    P = Cf[ends]                                           # completed-period closes (the last one may be partial)
    cs = np.vstack([np.zeros((1,) + P.shape[1:]), np.cumsum(np.nan_to_num(P), axis=0)])
    cn = np.vstack([np.zeros((1,) + P.shape[1:]), np.cumsum(~np.isnan(P), axis=0)])
    out = np.full(Cf.shape, NAN)
    for t in range(T):
        k = pid[t]                                         # completed periods before this one: 0..k-1
        a = max(0, k - (n - 1))
        s = cs[k] - cs[a]
        c = cn[k] - cn[a]
        with np.errstate(invalid="ignore", divide="ignore"):
            v = (s + Cf[t]) / (c + 1)
        out[t] = np.where(c >= n - 1, v, NAN)
    return out


# ── indicators ───────────────────────────────────────────────────────────────────


def indicators(O, H, L, C, V, wk: np.ndarray | None = None, mo: np.ndarray | None = None) -> dict:
    """Every indicator the stages and scores read, as (T x n) arrays. Inputs are `prepare`d arrays."""
    T = C.shape[0]
    I: dict = {}
    for n in (20, 50, 100, 150, 200):
        I[f"sma{n}"] = roll_mean(C, n)
    pc = shift(C, 1)
    # RSI(14), Wilder
    d = C - pc
    up = wilder(np.where(d > 0, d, np.where(np.isnan(d), NAN, 0.0)), 14)
    dn = wilder(np.where(d < 0, -d, np.where(np.isnan(d), NAN, 0.0)), 14)
    with np.errstate(invalid="ignore", divide="ignore"):
        I["rsi"] = np.where(dn == 0, 100.0, 100 - 100 / (1 + up / dn))
    # MACD 12/26/9
    macd = ema(C, 12) - ema(C, 26)
    sig = ema(macd, 9)
    I["macd"], I["macd_sig"], I["macd_hist"] = macd, sig, macd - sig
    # ATR(14), ADX(14)
    tr = np.fmax(H - L, np.fmax(np.abs(H - pc), np.abs(L - pc)))
    atr = wilder(tr, 14)
    I["atr"] = atr
    ph, pl = shift(H, 1), shift(L, 1)
    upm, dnm = H - ph, pl - L
    pdm = np.where((upm > dnm) & (upm > 0), upm, 0.0)
    mdm = np.where((dnm > upm) & (dnm > 0), dnm, 0.0)
    pdm[np.isnan(upm)] = NAN
    mdm[np.isnan(dnm)] = NAN
    with np.errstate(invalid="ignore", divide="ignore"):
        pdi = 100 * wilder(pdm, 14) / atr
        mdi = 100 * wilder(mdm, 14) / atr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    I["pdi"], I["mdi"], I["adx"] = pdi, mdi, wilder(dx, 14)
    # Supertrend(10, 3)
    I["st"], I["st_dir"] = supertrend(H, L, C, wilder(tr, 10), 3.0)
    # Bollinger(20, 2) width, and the width against its own 120-session low
    sd20 = roll_std(C, 20)
    with np.errstate(invalid="ignore", divide="ignore"):
        bbw = 4 * sd20 / I["sma20"]
    I["bbw"] = bbw
    I["bbw_min120"] = roll_min(bbw, 120)
    # OBV and its averages and 52-week high
    sgn = np.sign(np.nan_to_num(d))
    obv = np.cumsum(sgn * np.nan_to_num(V), axis=0)
    I["obv"] = obv
    I["obv_sma20"] = roll_mean(obv, 20)
    I["obv_sma50"] = roll_mean(obv, 50)
    I["obv_max252"] = roll_max(obv, YEAR)
    # MFI(14)
    tp = (H + L + C) / 3
    mf = tp * V
    ptp = shift(tp, 1)
    pos = np.where(tp > ptp, mf, 0.0)
    neg = np.where(tp < ptp, mf, 0.0)
    sp, _ = roll_sum(pos, 14)
    sn, _ = roll_sum(neg, 14)
    with np.errstate(invalid="ignore", divide="ignore"):
        I["mfi"] = np.where(sn == 0, 100.0, 100 - 100 / (1 + sp / sn))
    I["mfi"][:14] = NAN
    # volume
    I["vol50"] = roll_mean(V, 50, 0.6)
    I["vol50_prev"] = shift(I["vol50"], 1)
    upday = C > pc
    dnday = C < pc
    su, _ = roll_sum(np.where(upday, V, 0.0), 50)
    sdn, _ = roll_sum(np.where(dnday, V, 0.0), 50)
    with np.errstate(invalid="ignore", divide="ignore"):
        I["ud_vol"] = np.where(sdn > 0, su / sdn, NAN)
        nup, _ = roll_sum(upday.astype(float), 20)
        vu, _ = roll_sum(np.where(upday, V, 0.0), 20)
        I["rv_up"] = (vu / np.maximum(nup, 1)) / I["vol50"]
        I["rv"] = V / I["vol50_prev"]
    dist = dnday & (C <= pc * 0.998) & (V > I["vol50_prev"])
    I["dist25"], _ = roll_sum(dist.astype(float), 25)
    # 20-session VWAP (typical price)
    s1, _ = roll_sum(tp * V, 20)
    s2, _ = roll_sum(V, 20)
    with np.errstate(invalid="ignore", divide="ignore"):
        I["vwap20"] = np.where(s2 > 0, s1 / s2, NAN)
    # highs, lows, structure
    I["hi252"] = roll_max(H, YEAR)
    I["lo252"] = roll_min(L, YEAR)
    I["hi252_prev"] = shift(I["hi252"], 1)
    I["hi50_prev"] = shift(roll_max(H, 50), 1)
    mx20, mn20 = roll_max(H, 20), roll_min(L, 20)
    I["hh1"] = mx20 > shift(mx20, 20)
    I["hl1"] = mn20 > shift(mn20, 20)
    I["hh2"] = shift(mx20, 20) > shift(mx20, 40)
    I["hl2"] = shift(mn20, 20) > shift(mn20, 40)
    # momentum
    with np.errstate(invalid="ignore", divide="ignore"):
        I["roc21"] = C / shift(C, 21) - 1
        I["roc63"] = C / shift(C, 63) - 1
        I["roc126"] = C / shift(C, 126) - 1
    I["roc21_prev"] = shift(I["roc21"], 21)
    I["roc63_prev21"] = shift(I["roc63"], 21)
    I["roc63_prev63"] = shift(I["roc63"], 63)
    # RSI bearish divergence: a close above everything in the prior 60 sessions while RSI sits 5+ points under its
    # own high of that window
    cmax60 = shift(roll_max(C, 55), 5)
    rmax60 = shift(roll_max(I["rsi"], 55), 5)
    I["bear_div"] = roll_any((C >= cmax60) & (I["rsi"] < rmax60 - 5), 10)
    # weekly and monthly trend, as a chart of weekly / monthly bars would show it
    if wk is not None:
        I["w10"], I["w30"] = period_sma(C, wk, 10), period_sma(C, wk, 30)
        I["w30_prev"] = shift(I["w30"], 20)
    if mo is not None:
        I["m10"] = period_sma(C, mo, 10)
    I["hist_n"] = np.cumsum(~np.isnan(C), axis=0)
    return I


def supertrend(H, L, C, atr, mult: float):
    """(line, direction +1/-1) of the classic Supertrend."""
    hl2 = (H + L) / 2
    ub, lb = hl2 + mult * atr, hl2 - mult * atr
    T = C.shape[0]
    line = np.full(C.shape, NAN)
    dirn = np.zeros(C.shape)
    fub = np.full(C.shape[1:], NAN)
    flb = np.full(C.shape[1:], NAN)
    prev_dir = np.ones(C.shape[1:])
    prev_c = np.full(C.shape[1:], NAN)
    for t in range(T):
        u, l_, c = ub[t], lb[t], C[t]
        fub = np.where(np.isnan(fub) | (u < fub) | (prev_c > fub), u, fub)
        flb = np.where(np.isnan(flb) | (l_ > flb) | (prev_c < flb), l_, flb)
        d = np.where(prev_dir > 0, np.where(c < flb, -1.0, 1.0), np.where(c > fub, 1.0, -1.0))
        d = np.where(np.isnan(c) | np.isnan(u), prev_dir, d)
        line[t] = np.where(d > 0, flb, fub)
        dirn[t] = d
        prev_dir = d
        prev_c = np.where(np.isnan(c), prev_c, c)
    return line, dirn


# ── the stages ───────────────────────────────────────────────────────────────────


def template(I: dict, C: np.ndarray, rs: np.ndarray) -> tuple[np.ndarray, dict]:
    """(points met 0-8, each point as a boolean array)."""
    s50, s150, s200 = I["sma50"], I["sma150"], I["sma200"]
    pts = {
        "above_150_200": (C > s150) & (C > s200),
        "150_above_200": s150 > s200,
        "200_rising": s200 > shift(s200, 21),
        "50_above_150_200": (s50 > s150) & (s50 > s200),
        "above_50": C > s50,
        "30pct_above_low": C >= 1.30 * I["lo252"],
        "within_25pct_high": C >= 0.75 * I["hi252"],
        "rs_70": rs >= 70,
    }
    tt = np.zeros(C.shape, dtype=np.int8)
    for v in pts.values():
        tt += v.astype(np.int8)
    return tt, pts


def stages(I: dict, C: np.ndarray, rs: np.ndarray) -> dict:
    """Stage, run start and run statistics on every session (see the module docstring)."""
    T = C.shape[0]
    s50, s200 = I["sma50"], I["sma200"]
    tt, pts = template(I, C, rs)
    B = (C > s200) & (s50 > s200)
    Bs = roll_any(B, GRACE)
    idx = np.arange(T)[:, None] * np.ones(C.shape[1:], dtype=np.int64)
    first = Bs & ~np.concatenate([np.zeros((1,) + Bs.shape[1:], dtype=bool), Bs[:-1]], axis=0)
    S = np.maximum.accumulate(np.where(first, idx, -1), axis=0)       # the session B first held in this run
    S = np.where(Bs, S, -1)
    age = np.where(Bs, idx - S, -1)
    # running peak close and worst drawdown since the run began (a segmented cumulative max)
    peak = np.full(C.shape, NAN)
    mdd = np.full(C.shape, NAN)
    above50 = np.full(C.shape, NAN)
    p = np.full(C.shape[1:], NAN)
    w = np.full(C.shape[1:], NAN)
    na = np.zeros(C.shape[1:])
    nn = np.zeros(C.shape[1:])
    for t in range(T):
        st = first[t]
        c = C[t]
        p = np.where(st, c, np.fmax(p, c))
        dd = c / p - 1
        w = np.where(st, 0.0, np.fmin(w, dd))
        a = (c > s50[t]).astype(float)
        na = np.where(st, a, na + a)
        nn = np.where(st, 1.0, nn + 1)
        on = Bs[t]
        peak[t] = np.where(on, p, NAN)
        mdd[t] = np.where(on, w, NAN)
        above50[t] = np.where(on, na / nn, NAN)
    with np.errstate(invalid="ignore", divide="ignore"):
        ext50 = C / s50 - 1
        ext200 = C / s200 - 1
        dd_run = C / peak - 1
    near_hi = C >= 0.95 * I["hi252"]
    within10 = C >= 0.90 * I["hi252"]
    accel = (I["roc21"] > I["roc21_prev"]) & (I["roc63"] > I["roc63_prev21"])
    decel = I["roc63"] < I["roc63_prev63"]
    s200_slope = s200 / shift(s200, 21) - 1
    s50_slope10 = s50 / shift(s50, 10) - 1

    stage = np.zeros(C.shape, dtype=np.int8)
    have = (I["hist_n"] >= MIN_HISTORY) & ~np.isnan(s200) & ~np.isnan(C)
    # not in a run: a downtrend, or a run that ended in the last ENDED_FOR sessions, is stage 9
    down = ((C < s200) & (s200_slope < 0) & (s50 < s200)) | roll_any(Bs, ENDED_FOR)
    stage = np.where(have & ~Bs & down, 9, stage)
    stage = np.where(have & ~Bs & ~down, 1, stage)
    # in a run: assign from the lowest priority up, so the highest priority is written last
    run = have & Bs
    stage = np.where(run, 2, stage)
    stage = np.where(run & (tt >= 7), 3, stage)
    stage = np.where(run & (tt == 8) & (I["adx"] >= 25) & within10 & (rs >= 80), 4, stage)
    stage = np.where(run & (((age >= 250) & decel) | (age >= 500)), 6, stage)
    stage = np.where(run & (tt >= 7) & accel & (I["adx"] >= 30) & near_hi, 5, stage)
    stage = np.where(run & ((ext50 >= 0.25) | (ext200 >= 0.70) | (I["rsi"] >= 80)), 7, stage)
    weak = (~B) | ((C < s50) & ((s50_slope10 < 0) | (dd_run <= -0.15)))
    stage = np.where(run & weak, 8, stage)
    return {"stage": stage.astype(np.int8), "tt": tt, "tt_points": pts, "B": B, "Bs": Bs, "run_s": S,
            "run_age": age, "run_peak": peak, "run_mdd": mdd, "run_above50": above50, "ext50": ext50,
            "ext200": ext200, "dd_run": dd_run, "accel": accel, "s200_slope": s200_slope}


# ── the technical scores (0-100) ─────────────────────────────────────────────────


def scores(I: dict, ST: dict, C: np.ndarray, rs: np.ndarray, mkt_r63: np.ndarray, mkt_r126: np.ndarray,
           deliv: np.ndarray | None = None, sector_rel: np.ndarray | None = None) -> dict:
    """Momentum, technical, volume, relative-strength, breakout and sustainability scores, and the bull-run strength
    they make. `mkt_r63` / `mkt_r126` are each session's median 3- and 6-month return across all stocks (shape T, or
    broadcastable); `deliv` the 20- over 60-session delivery ratio; `sector_rel` the 3-month return less the
    sector's median (both None in the backtest, whose files have neither)."""
    s20, s50, s100, s200 = I["sma20"], I["sma50"], I["sma100"], I["sma200"]
    mkt_r63 = np.asarray(mkt_r63, dtype=np.float64)
    mkt_r126 = np.asarray(mkt_r126, dtype=np.float64)
    if mkt_r63.ndim == 1:
        mkt_r63, mkt_r126 = mkt_r63[:, None], mkt_r126[:, None]
    # momentum
    with np.errstate(invalid="ignore", divide="ignore"):
        prox = C / I["hi252"]
    trend3 = ((C > s20) & (s20 > shift(s20, 5))).astype(float) + \
             ((C > s50) & (s50 > shift(s50, 10))).astype(float) + \
             ((C > s200) & (s200 > shift(s200, 21))).astype(float)
    mom = wmean([(rs, 0.40),
                 (band(prox, [(0.5, 0), (0.75, 40), (0.85, 65), (0.95, 90), (1.0, 100)]), 0.20),
                 (band(I["roc21"] - I["roc21_prev"], [(-0.15, 0), (-0.05, 30), (0, 50), (0.05, 75), (0.15, 100)]), 0.15),
                 (np.where(np.isnan(s200), NAN, trend3 * 100 / 3), 0.25)])
    # technical indicators
    stack = ((C > s20).astype(float) + (s20 > s50) + (s50 > s100) + (s100 > s200)) * 25
    macd = (I["macd"] > I["macd_sig"]) * 50.0 + (I["macd"] > 0) * 30.0 + \
           (I["macd_hist"] > shift(I["macd_hist"], 3)) * 20.0
    adx = np.where(I["pdi"] > I["mdi"],
                   band(I["adx"], [(10, 30), (20, 55), (25, 70), (35, 90), (50, 100)]),
                   band(I["adx"], [(10, 30), (25, 15), (40, 0)]))
    with np.errstate(invalid="ignore", divide="ignore"):
        bbx = np.where(C > s20, band(I["bbw"] / I["bbw_min120"], [(1, 30), (1.5, 60), (2.5, 100)]), 30.0)
    parts = [(np.where(np.isnan(s200), NAN, stack), 0.18),
             (band(I["rsi"], [(30, 0), (40, 20), (50, 55), (60, 85), (68, 100), (75, 85), (82, 40), (90, 10)]), 0.12),
             (np.where(np.isnan(I["macd_sig"]), NAN, macd), 0.12),
             (adx, 0.14),
             (np.where(I["st_dir"] == 0, NAN, (I["st_dir"] > 0) * 100.0), 0.08),
             (np.where(np.isnan(s20), NAN, ((I["hh1"].astype(float) + I["hl1"] + I["hh2"] + I["hl2"]) * 25)), 0.12),
             (bbx, 0.08)]
    if "w10" in I and "m10" in I:
        wkm = ((C > I["w10"]) & (C > I["w30"]) & (I["w30"] > I["w30_prev"])) * 50.0 + (C > I["m10"]) * 50.0
        parts.append((np.where(np.isnan(I["w30"]) | np.isnan(I["m10"]), NAN, wkm), 0.16))
    tech = wmean(parts)
    # volume and participation (price-volume only)
    obv = (I["obv"] > I["obv_sma20"]) * 40.0 + (I["obv_sma20"] > I["obv_sma50"]) * 30.0 + \
          (I["obv"] >= I["obv_max252"] - 0.02 * np.abs(I["obv_max252"])) * 30.0
    vparts = [(band(I["ud_vol"], [(0.6, 0), (0.9, 30), (1.1, 55), (1.4, 80), (2.0, 100)]), 0.30),
              (np.where(np.isnan(I["obv_sma50"]), NAN, obv), 0.25),
              (band(I["mfi"], [(20, 0), (40, 30), (55, 65), (70, 100), (80, 80), (90, 40)]), 0.15),
              (band(I["rv_up"], [(0.7, 10), (1.0, 50), (1.3, 80), (1.8, 100)]), 0.15)]
    if deliv is not None:
        vparts.append((band(deliv, [(0.8, 10), (0.95, 45), (1.05, 65), (1.2, 90), (1.4, 100)]), 0.15))
    vol = wmean(vparts)
    # relative strength (against the typical NSE stock, and the sector where known)
    ex3 = (I["roc63"] - mkt_r63) * 100
    ex6 = (I["roc126"] - mkt_r126) * 100
    rparts = [(band(ex3, [(-20, 0), (-5, 30), (0, 50), (10, 75), (25, 100)]), 0.35),
              (band(ex6, [(-30, 0), (-10, 30), (0, 50), (15, 75), (35, 100)]), 0.25)]
    if sector_rel is not None:
        rparts.append((band(sector_rel * 100, [(-20, 0), (-5, 30), (0, 50), (10, 75), (25, 100)]), 0.40))
    rsc = wmean(rparts)
    # breakout quality
    bo = C > I["hi252_prev"]
    bo_vol = bo & (I["rv"] >= 1.5)
    level = ffill(np.where(bo, I["hi252_prev"], NAN), 20)
    failed = roll_any(bo, 20) & (C < 0.95 * level)
    brk = np.full(C.shape, 40.0)
    near_pivot = (C >= 0.97 * I["hi50_prev"]) & (C <= I["hi50_prev"]) & (I["vol50"] < shift(I["vol50"], 20))
    brk = np.where(near_pivot, 60.0, brk)
    brk = np.where(roll_any(bo, 10), 70.0, brk)
    brk = np.where(roll_any(bo_vol, 10), 100.0, brk)
    brk = np.where(failed, 10.0, brk)
    brk = np.where(np.isnan(I["hi252_prev"]), NAN, brk)
    # sustainability
    sus = wmean([(band(ST["run_above50"], [(0.5, 0), (0.65, 40), (0.8, 75), (0.9, 100)]), 0.25),
                 (band(ST["run_mdd"], [(-0.45, 0), (-0.30, 35), (-0.20, 65), (-0.12, 90), (-0.05, 100)]), 0.20),
                 (band(ST["ext50"], [(-0.05, 40), (0.0, 70), (0.08, 100), (0.15, 80), (0.25, 35), (0.4, 0)]), 0.20),
                 (np.where(np.isnan(I["rsi"]), NAN, np.where(I["bear_div"], 20.0, 100.0)), 0.15),
                 (band(I["dist25"], [(0, 100), (3, 80), (5, 50), (7, 20), (9, 0)]), 0.20)])
    sus = np.where(ST["Bs"], sus, NAN)
    bks = wmean([(brk, 0.5), (sus, 0.5)])
    bull = wmean([(mom, 15), (tech, 10), (vol, 5), (rsc, 5), (bks, 5)])
    stg = ST["stage"]
    for s, cap in STAGE_CAP.items():
        bull = np.where(stg == s, np.fmin(bull, cap), bull)
    bull = np.where(stg == 0, NAN, bull)
    return {"momentum": mom, "technical": tech, "volume_pv": vol, "rs_score": rsc, "breakout": brk,
            "sustain": sus, "breakout_sustain": bks, "bull": bull, "failed_bo": failed, "fresh_bo": roll_any(bo, 10),
            "fresh_bo_vol": roll_any(bo_vol, 10), "near_pivot": near_pivot, "ex3": ex3, "ex6": ex6}


# ── per-stock descriptors for the page (latest session only; not scored) ─────────


def pivots(h: np.ndarray, l: np.ndarray, k: int = 5) -> tuple[list[int], list[int]]:
    """Swing highs and lows: a bar whose high (low) is the extreme of k bars on each side. The last k bars can
    never be pivots - a swing is confirmed only once price has turned away from it."""
    hs, ls = [], []
    n = len(h)
    for i in range(k, n - k):
        if np.isnan(h[i]) or np.isnan(l[i]):
            continue
        if h[i] >= np.nanmax(h[i - k:i + k + 1]):
            hs.append(i)
        if l[i] <= np.nanmin(l[i - k:i + k + 1]):
            ls.append(i)
    return hs, ls


def run_start(c: np.ndarray, s_idx: int) -> int:
    """The run's starting low: the lowest close in the TROUGH_LOOKBACK sessions up to the session B first held."""
    a = max(0, s_idx - TROUGH_LOOKBACK)
    seg = c[a:s_idx + 1]
    if not len(seg) or np.all(np.isnan(seg)):
        return s_idx
    return a + int(np.nanargmin(seg))


def vcp(h: np.ndarray, l: np.ndarray, c: np.ndarray, v: np.ndarray) -> dict | None:
    """A volatility contraction: two or more pullbacks inside the last 65 sessions, each at most 80% as deep as the one
    before, the last no deeper than 12%, volume in the last 10 sessions under 80% of its 50-session average and the
    close within 8% of the base's high. Returns the contractions and the pivot (the last swing high)."""
    n = len(c)
    if n < 70:
        return None
    a = n - 65
    hs, ls = pivots(h[a:], l[a:], 3)
    hs = [i + a for i in hs]
    ls = [i + a for i in ls]
    depths = []
    for hi in hs:
        lows_after = [j for j in ls if j > hi]
        if not lows_after:
            continue
        lo = lows_after[0]
        nxt = [x for x in hs if x > hi]
        if nxt and lo > nxt[0]:
            continue
        depths.append((hi, lo, 1 - l[lo] / h[hi]))
    if len(depths) < 2:
        return None
    seq = [d[2] for d in depths[-4:]]
    if not all(seq[i] <= seq[i - 1] * 0.8 for i in range(1, len(seq))) or seq[-1] > 0.12:
        return None
    v10 = np.nanmean(v[-10:])
    v50 = np.nanmean(v[-50:])
    base_hi = np.nanmax(h[a:])
    pivot = float(h[depths[-1][0]])
    if not (v50 > 0 and v10 < 0.8 * v50 and c[-1] >= 0.92 * base_hi):
        return None
    return {"contractions": [round(x * 100, 1) for x in seq], "pivot": round(pivot, 2),
            "vol_dry": round(float(v10 / v50), 2)}


def base(h: np.ndarray, l: np.ndarray, c: np.ndarray, v: np.ndarray, max_depth: float = 0.15) -> dict | None:
    """The longest tight range (high/low within `max_depth`) of 15-60 sessions ending at or just before the latest
    session; None when there is none. `pivot` is its high, the level a breakout clears."""
    n = len(c)
    best = None
    for end_off in range(0, 6):
        end = n - end_off
        for length in range(60, 14, -1):
            a = end - length
            if a < 0:
                continue
            hi, lo = np.nanmax(h[a:end]), np.nanmin(l[a:end])
            if lo > 0 and hi / lo - 1 <= max_depth:
                if best is None or length > best["length"]:
                    best = {"start": a, "end": end - 1, "length": length, "pivot": float(hi), "floor": float(lo),
                            "depth": round((1 - lo / hi) * 100, 1), "ended_ago": end_off}
                break
    return best


def details(o, h, l, c, v, i_last: int, stage_col: np.ndarray, ST_col: dict, I_col: dict) -> dict:
    """What the page shows about one stock's chart at its latest session. Arrays are that stock's columns."""
    out: dict = {}
    S = int(ST_col["run_s"][i_last])
    if S >= 0:
        k = run_start(c, S)
        seg = c[k:i_last + 1]
        pk = k + int(np.nanargmax(seg))
        run_dd = np.nanmin(seg / np.fmax.accumulate(seg) - 1)
        conf = None
        for t in range(S, i_last + 1):
            if stage_col[t] in CONFIRMED_STAGES:
                conf = t
                break
        out.update({"start_i": k, "start_px": float(c[k]), "peak_i": pk, "peak_px": float(c[pk]),
                    "run_mdd": float(run_dd), "confirm_i": conf, "b_i": S})
    hs, ls = pivots(h[max(0, i_last - YEAR):i_last + 1], l[max(0, i_last - YEAR):i_last + 1], 5)
    off = max(0, i_last - YEAR)
    hs = [x + off for x in hs]
    ls = [x + off for x in ls]
    last = float(c[i_last])
    res = [float(h[x]) for x in hs if h[x] > last * 1.005]
    sup = [float(l[x]) for x in ls if l[x] < last and x >= i_last - 60]
    out["resistance"] = min(res) if res else None
    out["swing_low"] = max(sup) if sup else None
    hh = [float(h[x]) for x in hs[-3:]]
    hl = [float(l[x]) for x in ls[-3:]]
    out["hh"] = len(hh) >= 2 and all(hh[i] > hh[i - 1] for i in range(1, len(hh)))
    out["hl"] = len(hl) >= 2 and all(hl[i] > hl[i - 1] for i in range(1, len(hl)))
    out["vcp"] = vcp(h[:i_last + 1], l[:i_last + 1], c[:i_last + 1], v[:i_last + 1])
    out["base"] = base(h[:i_last + 1], l[:i_last + 1], c[:i_last + 1], v[:i_last + 1])
    # golden cross: the latest session the 50-day crossed above the 200-day, in the last year
    s50, s200 = I_col["sma50"], I_col["sma200"]
    gc = None
    for t in range(i_last, max(0, i_last - YEAR), -1):
        if s50[t] > s200[t] and s50[t - 1] <= s200[t - 1]:
            gc = t
            break
    out["golden_i"] = gc
    # a breakout above the 50-session high in the last 30 sessions that came back to the level and held it
    lvl_i = None
    for t in range(i_last, max(0, i_last - 30), -1):
        if c[t] > I_col["hi50_prev"][t] and (t == 0 or c[t - 1] <= I_col["hi50_prev"][t - 1]):
            lvl_i = t
            break
    out["retest"] = None
    if lvl_i is not None and lvl_i < i_last - 2:
        lvl = float(I_col["hi50_prev"][lvl_i])
        after = l[lvl_i + 1:i_last + 1]
        if len(after) and np.nanmin(after) <= lvl * 1.03 and np.nanmin(c[lvl_i + 1:i_last + 1]) >= lvl * 0.98 \
                and last >= lvl:
            out["retest"] = {"level": round(lvl, 2), "breakout_i": lvl_i}
    lo10 = np.nanmin(c[max(0, i_last - 9):i_last + 1])
    out["recovery_10d"] = float(last / lo10 - 1) if lo10 > 0 else None
    return out
