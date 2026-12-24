"""ND-186 and 27 of its 500 versions on paper (catalog.ND186; the owner's ask of 24 Dec 2026): NIFTY weekly option buying
from the option chain itself, one lot (65) a trade.

THE SIGNAL. 32 to 36 numbers a minute, read from this week's option chain (put/call skew, open interest, traded premium,
the options' own forward price, implied volatility) and from NIFTY, Bank Nifty and India VIX, each against the same minute
of its last 12 sessions with as many days to expiry. A linear model (or small trees) turns them into the expected NIFTY move
over the next 30 minutes to 15:10. A forecast stronger than the training data's own percentile buys the call (up) or the put
(down). Models: D:/intraday_ai_data/nd186_500 on the owner's PC; nd186_model.npz holds the fits on days before 1 Oct 2026, used
until 31 Dec 2026, and on days to 17 Dec 2026, used from 1 Jan 2027. The study refits every quarter: the next bundle is due on
1 Apr 2027 (until then the last one stays in force).

THE PRICES. The app's recorded chain (ATM +-10 strikes, a snapshot 2-7 seconds after every minute). A signal read on one
snapshot buys at the ASK of the next one; a stop, target or model exit read on a snapshot sells at the BID of the next one;
the time exits (the holding time, and 15:10 at the latest) sell at the bid of the snapshot of that minute. Angel One's option
charges. Stops, targets and trails are read on the mid price, as the study read traded prices.

NOTHING IS REWRITTEN. Each minute's inputs are stored the first time they are seen (DATA/nd186/<date>.npz) and never worked out
again, so a later correction of a candle cannot move an earlier signal. Numpy only (the paper container has no scipy)."""

from __future__ import annotations

import logging
import math
import os
import warnings
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

log = logging.getLogger("premium.nd186")
IST = timezone(timedelta(hours=5, minutes=30))
MODEL_FILE = Path(__file__).resolve().parent / "nd186_model.npz"
LOT, END, OVN = 65, 354, 0.45                    # END: the minute whose close is 15:10
NSTR = 5
LAG = 10                                         # minutes the index may trail the chain before the desk stops waiting for it
MIX_Q = (.45, .52, .60, .68, .78, .90, 1.05, 1.18, 1.30, 1.48)
PCT = (60, 65, 70, 75, 80, 85, 90, 93, 95, 97)
EXTRA = ("r5", "r15", "r30", "r60", "fromopen", "frompc", "gap", "pos", "twap", "dPDH", "dPDL", "brk30", "em", "Katm", "F")


@dataclass(frozen=True)
class V:
    id: str
    model: str = "m0"
    pct: int = 80
    smooth: int = 1                              # the forecast averaged over this many minutes
    strike: int = 0                              # strikes in the money when negative
    hold: int = 120
    sl: float = 0.0
    tp: float = 0.0
    trail: tuple = ()                            # (armed at, given back)
    flip: str = "no"                             # no | zero: out when the forecast changes sign | opp: on an opposite signal
    stay: bool = False                           # after the holding time, stay while the forecast agrees
    maxn: int = 2
    start: int = 30                              # signal minutes after 09:15
    last: int = 285
    expiry_day: bool = False
    filter: str = ""                             # chain | allend: this one's sign must agree too
    cool: int = 5


# The exact settings of D:/intraday_ai_data/nd186_500/code/versions500.json
VERSIONS = (
    V("ND-186"),
    V("ND-186-V073", strike=-4, flip="opp", maxn=3, expiry_day=True),
    V("ND-186-V116", model="all120-W250", strike=-4, trail=(.25, .15), expiry_day=True),
    V("ND-186-V446", strike=-4, tp=1.0, last=240),
    V("ND-186-V416", model="mix", pct=75, hold=150, expiry_day=True),
    V("ND-186-V311", model="wide30", strike=-4, flip="opp"),
    V("ND-186-V071", model="allend-W250", strike=-2, sl=.5, expiry_day=True),
    V("ND-186-V185", model="allens", strike=-4, trail=(.25, .2), stay=True),
    V("ND-186-V021", strike=-3, stay=True, last=240, expiry_day=True),
    V("ND-186-V284", model="core60", strike=-3, tp=1.0, expiry_day=True),
    V("ND-186-V074", model="coreens", stay=True, expiry_day=True),
    V("ND-186-V150", strike=-2, tp=.4, stay=True, last=195),
    V("ND-186-V403", hold=60, tp=.6, stay=True, expiry_day=True),
    V("ND-186-V017", model="all60-L0.1", strike=-3, flip="zero"),
    V("ND-186-V103", model="optens", pct=90, strike=-3),
    V("ND-186-V318", model="opt30", strike=-3, trail=(.25, .2)),
    V("ND-186-V081", model="opt60", strike=-4, expiry_day=True),
    V("ND-186-V473", tp=.6, stay=True, last=240, cool=60),
    V("ND-186-V477", model="allens", sl=.25, tp=.6, last=240),
    V("ND-186-V083", strike=-3, start=60, expiry_day=True, filter="chain"),
    V("ND-186-V300", model="allend-W500", strike=-3, last=240, filter="allend"),
    V("ND-186-V105", model="all60-W250", stay=True, last=195, expiry_day=True),
    V("ND-186-V479", pct=60, strike=-2, flip="opp", expiry_day=True),
    V("ND-186-V123", model="treeend", strike=-4, sl=.15, stay=True),
    V("ND-186-V411", model="tree60+all60", smooth=5, tp=.6, expiry_day=True),
    V("ND-186-V355", model="tree60", hold=180, flip="zero", maxn=1),
    V("ND-186-V034", model="tree60", flip="zero", maxn=1, expiry_day=True),
    V("ND-186-V388", model="tree60", strike=-3, tp=.4, expiry_day=True),
)
BY_ID = {v.id: v for v in VERSIONS}


# ── the option-chain arithmetic (features.py and signals.py of the study, for one session) ───────────────────────────

_erf = np.frompyfunc(math.erf, 1, 1)


def ndtr(x):
    x = np.asarray(x, float)
    ok = np.isfinite(x)
    out = np.where(np.isnan(x), np.nan, np.where(x > 0, 1.0, 0.0))
    if ok.any():
        out[ok] = 0.5 * (1.0 + _erf(x[ok] / math.sqrt(2.0)).astype(float))
    return out


def _call(F, K, w):
    d1 = np.log(F / K) / w + w / 2
    return F * ndtr(d1) - K * ndtr(d1 - w)


def solve_w(price, F, K, kind):
    """Total standard deviation to expiry from a straddle ('s'), call ('c') or put ('p') price."""
    lo, hi = np.full(np.shape(price), 1e-5), np.full(np.shape(price), 0.6)
    for _ in range(26):
        m = (lo + hi) / 2
        c = _call(F, K, m)
        v = c + (c - F + K) if kind == "s" else c if kind == "c" else c - F + K
        up = v < price
        lo, hi = np.where(up, m, lo), np.where(up, hi, m)
    w = (lo + hi) / 2
    return np.where((w > 2e-5) & (w < 0.59) & np.isfinite(price) & np.isfinite(F), w, np.nan)


def ffill(x, lim=None):
    n = x.shape[-1]
    j = np.maximum.accumulate(np.where(np.isfinite(x), np.arange(n), -1), -1)
    y = np.take_along_axis(x, np.maximum(j, 0), -1)
    bad = j < 0
    if lim is not None:
        bad |= (np.arange(n) - j) > lim
    return np.where(bad, np.nan, y)


def lag(x, k):
    y = np.full_like(x, np.nan)
    y[..., k:] = x[..., :-k]
    return y


def rsum(x, k):
    c = np.cumsum(np.nan_to_num(x))
    y = np.full_like(c, np.nan)
    y[k - 1] = c[k - 1]
    y[k:] = c[k:] - c[:-k]
    return y


def _roll(x, k, f, pad):
    p = np.concatenate([np.full(k - 1, pad), np.where(np.isfinite(x), x, pad)])
    y = f(np.lib.stride_tricks.sliding_window_view(p, k), -1)
    return np.where(np.isfinite(y), y, np.nan)


def day_inputs(blk, k0: float, ix, bnf, vix, prev, dte: int) -> dict:
    """Every raw input of one session, minute by minute, each from data known at that minute's close.
    blk [2 call/put, strikes, 375, 6: open high low close volume open-interest], ix [375, 4] NIFTY, bnf and vix [375],
    prev = (yesterday's close, high, low)."""
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        return _day_inputs(blk, k0, ix, bnf, vix, prev, dte)


def _day_inputs(blk, k0, ix, bnf, vix, prev, dte):
    nK, T = blk.shape[1], np.arange(375)
    O, H, L, C, Vv, OI = (blk[..., k] for k in range(6))
    S = ffill(np.asarray(ix[:, 3], float))
    Vv = np.nan_to_num(Vv)
    Cf, OIf = ffill(C, 3), ffill(np.where(OI > 0, OI, np.nan), 10)
    Ks = k0 + 50.0 * np.arange(nK)
    atm = lambda x: np.clip(np.round((np.nan_to_num(x, nan=k0) - k0) / 50).astype(int), 4, nK - 5)  # noqa: E731
    ja = atm(S)
    F0 = np.nanmedian(np.stack([Ks[ja + o] + Cf[0, ja + o, T] - Cf[1, ja + o, T] for o in (-1, 0, 1)]), 0)
    F0 = np.where(np.abs(F0 - S) > 0.02 * S, np.nan, F0)
    jf = atm(np.where(np.isfinite(F0), F0, S))
    K = Ks[jf]
    ce, pe = Cf[0, jf, T], Cf[1, jf, T]
    w0 = solve_w(ce + pe, F0, K, "s")
    off = np.where(np.isfinite(w0), np.clip(np.round(np.nan_to_num(w0) * F0 / 50), 1, 8), 1)
    off = np.nan_to_num(off, nan=1).astype(int)
    jp, jc = np.clip(jf - off, 0, nK - 1), np.clip(jf + off, 0, nK - 1)
    wp, wc = solve_w(Cf[1, jp, T], F0, Ks[jp], "p"), solve_w(Cf[0, jc, T], F0, Ks[jc], "c")
    skew0, smile0 = np.log(wp / wc), (wp + wc) / 2 / w0 - 1
    rel = np.arange(nK)[:, None] - jf[None, :]
    near = np.abs(rel) <= NSTR
    tv = Vv * np.nan_to_num(np.where(np.isfinite(C), (O + H + L + C) / 4, 0.0))
    vC, vP, tC, tP = (Vv[0] * near).sum(0), (Vv[1] * near).sum(0), (tv[0] * near).sum(0), (tv[1] * near).sum(0)
    oC, oP = (Vv[0] * ((rel >= 1) & (rel <= NSTR))).sum(0), (Vv[1] * ((rel <= -1) & (rel >= -NSTR))).sum(0)
    sC, sP = np.nansum(np.where(near, OIf[0], np.nan), 0), np.nansum(np.where(near, OIf[1], np.nan), 0)
    oiC, oiP = np.where(sC > 0, sC, np.nan), np.where(sP > 0, sP, np.nan)
    G: dict = {}

    def share(dz, s):
        dz = np.where(near, dz, np.nan)
        return np.where(np.isfinite(dz).sum(0) >= 6, np.nansum(dz, 0) / s, np.nan)
    for k in (5, 15, 30):
        G[f"oinet{k}"] = share(OIf[1] - lag(OIf[1], k), sP) - share(OIf[0] - lag(OIf[0], k), sC)
    first = [np.array([r[np.flatnonzero(np.isfinite(r))[0]] if np.isfinite(r).any() else np.nan for r in z])[:, None] for z in OIf]
    G["oinetday"] = share(OIf[1] - first[1], sP) - share(OIf[0] - first[0], sC)
    dc = ndtr(np.log(F0 / K) / w0 + w0 / 2)
    jl = np.concatenate([[jf[0]], jf[:-1]])
    dF, dl = F0 - lag(F0, 1), lag(dc, 1)
    before = lambda cp: np.concatenate([[np.nan], Cf[cp, jl[1:], T[:-1]]])  # noqa: E731
    res = (Cf[0, jl, T] - before(0) - dl * dF) + (Cf[1, jl, T] - before(1) - (dl - 1) * dF)
    a, b = np.nan_to_num(OIf[0]), np.nan_to_num(OIf[1])
    cK, pK = np.cumsum(a, 0), np.cumsum(b[::-1], 0)[::-1]
    pay = (50 * np.vstack([np.zeros(375), np.cumsum(cK, 0)[:-1]])
           + 50 * np.vstack([np.cumsum(pK[::-1], 0)[::-1][1:], np.zeros(375)]))
    mp0 = np.where(sC + sP > 0, Ks[pay.argmin(0)] - F0, np.nan)
    # ---- signals.py
    F, w = ffill(F0), ffill(w0)
    H1 = np.maximum.accumulate(np.where(np.isfinite(ix[:, 1]), ix[:, 1], -np.inf))
    L1 = np.minimum.accumulate(np.where(np.isfinite(ix[:, 2]), ix[:, 2], np.inf))
    op = ix[np.flatnonzero(np.isfinite(ix[:, 0]))[0], 0]
    pc, ph, pl = prev
    em = w * F
    sm = w / np.sqrt((375 - T) + dte * 375 * (1 + OVN))
    de = sm * np.sqrt(375) * F
    G["sm"] = sm * np.sqrt(375 * 250) * 100
    for k in (5, 15, 30, 60):
        G[f"r{k}"] = (F - lag(F, k)) / de
    G["gap"], G["fromopen"], G["frompc"] = (op - pc) / de, (S - op) / de, (S - pc) / de
    G["pos"], G["dPDH"], G["dPDL"] = (S - L1) / (H1 - L1), (S - ph) / de, (S - pl) / de
    G["twap"] = (S - np.cumsum(np.nan_to_num(S)) / np.cumsum(np.isfinite(S))) / de
    s1 = np.nan_to_num((S - lag(S, 1)) / S)
    for k in (15, 30, 60):
        G[f"rv{k}"] = np.sqrt(rsum(s1 ** 2, k) / k) / sm
    G["rvday"] = np.sqrt(np.cumsum(s1 ** 2) / np.maximum(T, 1)) / sm
    hi30, lo30 = _roll(ix[:, 1], 30, np.max, -np.inf), _roll(ix[:, 2], 30, np.min, np.inf)
    G["rng30"] = (hi30 - lo30) / (sm * np.sqrt(30) * F)
    G["brk30"] = np.where(S > lag(hi30, 1), 1.0, np.where(S < lag(lo30, 1), -1.0, 0.0))
    ls = np.log(sm)
    for k in (15, 30):
        G[f"div{k}"] = ls - lag(ls, k)
    G["divopen"] = ls - ls[15]
    sk = ffill(skew0)
    G["skew"], G["smile"], G["dskew30"] = sk, ffill(smile0), sk - lag(sk, 30)
    G["res15"] = rsum(res, 15) / (ce + pe)
    G["lv5"] = np.log(np.maximum(rsum(vC + vP, 5), 1))
    x, y = rsum(vC, 15), rsum(vP, 15)
    G["cshare15"] = (x - y) / (x + y)
    x, y = rsum(tC, 15), rsum(tP, 15)
    G["tshare15"] = (x - y) / (x + y)
    x, y = rsum(oC, 15), rsum(oP, 15)
    G["otmshare15"] = (x - y) / (x + y)
    x, y = np.cumsum(tC), np.cumsum(tP)
    G["tshareday"] = (x - y) / (x + y)
    G["pcr"], G["maxpain"] = np.log(oiP / oiC), mp0 / em
    bs = (F - S) / S * 1e4
    med = np.full_like(bs, np.nan)
    med[29:] = np.median(np.lib.stride_tricks.sliding_window_view(bs, 30), -1)
    G["basis"], G["dbasis5"] = bs, rsum(bs - lag(med, 1), 5) / 5
    vx = np.log(vix)
    G["vixopen"] = vx - vx[5]
    bl, ln = np.log(ffill(bnf)), np.log(S)
    for k in (5, 15, 30):
        G[f"bn{k}"] = ((bl - lag(bl, k)) - (ln - lag(ln, k))) * F / de
    G["bnday"] = ((bl - bl[0]) - (ln - ln[0])) * F / de
    G["em"], G["Katm"], G["F"] = em, K, F
    return {k: np.broadcast_to(np.asarray(v, float), (375,)) for k, v in G.items()}


# ── the models ───────────────────────────────────────────────────────────────────────────────────────────────────────

class Bundle:
    def __init__(self, path: Path = MODEL_FILE):
        z = np.load(path, allow_pickle=False)
        self.z = {k: z[k] for k in z.files}
        self.models = [str(x) for x in self.z["models"]]
        self.zcols = [str(x) for x in self.z["zcols"]]            # the study's 31 compared inputs + lv5 (log volume of 5 minutes)
        self.xcols = [str(x) for x in self.z["xcols"]]
        self.cuts = [str(x) for x in self.z["cuts"]]
        self.days = [str(x) for x in self.z["hist_days"]]
        self.dte = [int(x) for x in self.z["hist_dte"]]
        self.cols = self.zcols + list(EXTRA)                      # what a stored session holds per minute

    def fit_no(self, day: str) -> int:
        return max(0, sum(c <= day for c in self.cuts) - 1)


def _trees(nodes, X):
    """Sum of the trees' leaves; nodes [trees, 15, (feature or -1, threshold, left, right, value)]."""
    n, out = len(X), np.zeros(len(X))
    for t in nodes:
        at = np.zeros(n, int)
        for _ in range(8):
            f = t[at, 0].astype(int)
            go = f >= 0
            if not go.any():
                break
            left = X[np.arange(n), np.maximum(f, 0)] <= t[at, 1]
            at = np.where(go, np.where(left, t[at, 2], t[at, 3]), at).astype(int)
        out += t[at, 4]
    return out


def predictions(B: Bundle, raw, dte: int, day: str, hist, hist_dte) -> tuple[dict, dict]:
    """Every model's forecast by minute, and its thresholds. `hist` [days, 375, zcols]: earlier sessions only, oldest first."""
    zi = {n: i for i, n in enumerate(B.zcols)}
    raw = np.array(raw, float)
    hd = np.array(hist_dte)
    with warnings.catch_warnings(), np.errstate(all="ignore"):
        warnings.simplefilter("ignore")
        same = np.flatnonzero(hd == dte)
        if dte <= 4 and len(same) >= 3:
            raw[:, zi["vday5"]] = raw[:, zi["lv5"]] - np.nanmean(hist[same[-5:], :, zi["lv5"]].astype(float), 0)
        else:
            raw[:, zi["vday5"]] = np.nan
        i = np.flatnonzero(np.minimum(hd, 4) == min(dte, 4))[-12:]
        if len(i) >= 8:
            h = hist[i].astype(float)
            Z = np.clip((raw[:, :len(B.zcols)] - np.nanmean(h, 0)) / np.nanstd(h, 0), -6, 6)
        else:
            Z = np.zeros((375, len(B.zcols)))
    Z = np.nan_to_num(Z)
    X = np.zeros((375, len(B.xcols)))
    for k, n in enumerate(B.xcols):
        if n in zi:
            X[:, k] = Z[:, zi[n]]
        else:
            x = raw[:, B.cols.index(n)]
            X[:, k] = np.nan_to_num(np.clip((x - .5) * 3 if n == "pos" else x, -4, 4))
    X = np.clip(X, -4, 4)
    s = B.fit_no(day)
    P = {m: X @ B.z[f"W{s}"][k] for k, m in enumerate(B.models)}
    Q = {m: B.z[f"Q{s}"][k] for k, m in enumerate(B.models)}
    c3 = lambda n: np.clip(Z[:, zi[n]], -3, 3)  # noqa: E731
    P["chain"], Q["chain"] = (c3("skew") + c3("pcr") + c3("oinet30") - c3("basis")) / 2, B.z[f"Qc{s}"]
    U = np.column_stack([Z[:, zi[n]] for n in ("rv15", "rv30", "rv60", "rvday", "rng30", "vday5", "sm")] + [np.arange(375.0), np.full(375, float(dte))])
    for t in ("tree60", "treeend"):
        N = B.z[f"{t}_{s}"]
        P[t] = (_trees(N, np.hstack([X, U])) - _trees(N, np.hstack([-X, U]))) / 2
        Q[t] = B.z[f"Q{t}_{s}"]
    blind = ~np.isfinite(raw[:, B.cols.index("em")])                # no expected move known: no forecast
    for m in P:
        P[m] = np.where(blind, np.nan, P[m])
    q80 = PCT.index(80)
    P["mix"], Q["mix"] = (P["all60"] / Q["all60"][q80] + P["chain"] / Q["chain"][q80]) / 2, np.array(MIX_Q)
    P["tree60+all60"], Q["tree60+all60"] = (P["tree60"] / Q["tree60"][q80] + P["all60"] / Q["all60"][q80]) / 2, np.array(MIX_Q)
    return P, Q


# ── the recorded chain, one session ──────────────────────────────────────────────────────────────────────────────────

class Session:
    """One recorded session on the study's minutes: minute m closes at 09:16 + m, and is read from the first snapshot after
    that close. `chain` is ze_opt.ChainDay."""

    def __init__(self, chain):
        self.date, self.chain = chain.date, chain
        d = date.fromisoformat(chain.date)
        self.open_t = int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp())
        m = (chain.t - self.open_t) // 60 - 1
        self.row = np.full(375, -1)
        for i, x in enumerate(m):
            if 0 <= x < 375 and self.row[x] < 0:
                self.row[x] = i
        self.base = int(np.flatnonzero(m < 0)[-1]) if (m < 0).any() else None
        self.upto = int(np.flatnonzero(self.row >= 0)[-1]) if (self.row >= 0).any() else -1
        self.exp = min((e for e in chain.exp if e >= chain.date), default=None)
        self.keys = {k: v for k, v in chain.q.items() if k[0] == self.exp}

    def known_t(self, m: int) -> int:
        return int(self.chain.t[self.row[m]])

    def block(self):
        ks = sorted({k[1] for k in self.keys})
        k0, nK = ks[0], int(round((ks[-1] - ks[0]) / 50)) + 1
        blk = np.full((2, nK, 375, 6), np.nan)
        have = np.flatnonzero(self.row >= 0)
        for (_, K, cp), a in self.keys.items():
            j, c = int(round((K - k0) / 50)), 0 if cp == "C" else 1
            before = a[self.base, 4] if self.base is not None else (0.0 if len(have) and have[0] == 0 else np.nan)
            for m in have:
                ltp, _b, _a, oi, cum = a[self.row[m]]
                if np.isfinite(cum):
                    vol = max(cum - before, 0.0) if np.isfinite(before) else np.nan
                    before = cum
                else:
                    vol = np.nan
                if np.isfinite(ltp) and ltp > 0 and not vol == 0:          # no trade in the minute: no candle, as the exchange's
                    blk[c, j, m, :4] = ltp
                    blk[c, j, m, 4] = vol
                blk[c, j, m, 5] = oi
        return blk, k0

    def vix(self):
        v = np.full(375, np.nan)
        ok = self.row >= 0
        v[ok] = self.chain.vix[self.row[ok]]
        return ffill(v)

    def quote(self, key, m: int):
        """(bid, ask) of the contract in minute m's snapshot, or None without a two-sided quote."""
        a = self.keys.get(key)
        if a is None or self.row[m] < 0:
            return None
        b, s = a[self.row[m], 1], a[self.row[m], 2]
        return (float(b), float(s)) if np.isfinite(b) and np.isfinite(s) and 0 < b <= s else None


FIXED = {(1, 26), (4, 14), (5, 1), (8, 15), (10, 2), (12, 25)}      # shut every year, whatever the published list covers


def trading_days_left(day: str, exp: str, holidays) -> int:
    d, e, n = date.fromisoformat(day), date.fromisoformat(exp), 0
    while d < e:
        d += timedelta(days=1)
        n += d.weekday() < 5 and (d.month, d.day) not in FIXED and d.isoformat() not in holidays
    return n


# ── the store of inputs: written once a minute, never rewritten ──────────────────────────────────────────────────────

def _load(path: Path, ncol: int):
    if path.exists():
        try:
            z = np.load(path, allow_pickle=False)
            if z["raw"].shape == (375, ncol):
                return np.array(z["raw"]), int(z["done"]), int(z["dte"]), bool(z["final"])
        except Exception:  # noqa: BLE001 - an unreadable file is worked out again
            log.warning("unreadable %s", path)
    return np.full((375, ncol), np.nan, np.float32), -1, -1, False


def _save(path: Path, raw, done: int, dte: int, final: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, raw=raw.astype(np.float32), done=done, dte=dte, final=final)
    os.replace(tmp, path)


def stored_days(folder: Path, final_only: bool = False) -> list[str]:
    out = []
    for f in sorted(Path(folder).glob("????-??-??.npz")):
        if final_only:
            try:
                if not bool(np.load(f, allow_pickle=False)["final"]):
                    continue
            except Exception:  # noqa: BLE001
                continue
        out.append(f.name[:10])
    return out


def inputs_of(B: Bundle, S: Session, idx: dict, prev, dte: int, folder: Path, over: bool):
    """The session's stored inputs, brought forward to the newest minute the chain and both indices know."""
    path = folder / f"{S.date}.npz"
    raw, done, kept_dte, final = _load(path, len(B.cols))
    if kept_dte >= 0:
        dte = kept_dte
    if final:
        return raw, done, dte
    ix, bn = idx["NIFTY"], idx["BANKNIFTY"][:, 3] if idx["BANKNIFTY"] is not None else np.full(375, np.nan)
    ix = ix if ix is not None else np.full((375, 4), np.nan)
    last = lambda x: int(np.flatnonzero(np.isfinite(x))[-1]) if np.isfinite(x).any() else -1  # noqa: E731
    known = min(S.upto, last(ix[:, 3]), last(bn))
    if over or S.upto - known > LAG:                   # an index feed that stopped: no signal on those minutes, but the option
        known = max(known, S.upto)                     # prices go on, so open trades still reach their exits
    if known > done and not np.isfinite(ix[:, 0]).any():
        done = known
    elif known > done:
        blk, k0 = S.block()
        G = day_inputs(blk, k0, ix, bn, S.vix(), prev, dte)
        new = np.column_stack([G[c] if c in G else np.full(375, np.nan) for c in B.cols])
        new[min(last(ix[:, 3]), last(bn)) + 1:] = np.nan
        raw[done + 1:known + 1] = new[done + 1:known + 1]
        done = known
    if done >= 0:
        _save(path, raw, done, dte, over)
    return raw, done, dte


# ── one book, one session ────────────────────────────────────────────────────────────────────────────────────────────

def fees(buy: float, sell: float, qty: int = LOT) -> float:
    """Angel One's option charges on one round trip (signals.fees of the study)."""
    b, s = buy * qty, sell * qty
    ex, se = (b + s) * 0.000355299, (b + s) * 1e-6
    return 40 + 0.0015 * s + ex + se + 3e-5 * b + 0.18 * (40 + ex + se)


def _half_gap(p: float) -> float:
    return 0.025 + 0.0014 * p


def trades_of(v: V, S: Session, P: dict, Q: dict, raw, done: int, dte: int, cols, start_t: int, over: bool):
    """The book's trades of the session so far, and its latest signal's fate."""
    fate = {"n_today": 0, "last_t": None, "today": False, "taken": None, "why": None}
    out: list[dict] = []
    if dte == 0 and not v.expiry_day:
        return out, fate
    p = np.array(P[v.model], float)
    have = (S.row >= 0) & (np.arange(375) <= done)
    if v.smooth > 1:
        c = np.concatenate([[0.0], np.cumsum(np.nan_to_num(p))])
        a = np.maximum(np.arange(375) + 1 - v.smooth, 0)
        p = np.where(np.isfinite(p), (c[1:] - c[a]) / (np.arange(375) + 1 - a), np.nan)
    q = float(Q[v.model][PCT.index(v.pct)])
    side = np.where(p > q, 1, np.where(p < -q, -1, 0))
    em, Katm, F = (raw[:, cols.index(n)].astype(float) for n in ("em", "Katm", "F"))
    ok = (side != 0) & have & np.isfinite(em) & np.isfinite(Katm)
    if v.filter:
        ok &= P[v.filter] * side > 0
    ok[:v.start] = False
    ok[v.last + 1:] = False
    for m in np.flatnonzero(ok):
        ok[m] = S.known_t(m) >= start_t
    on = np.flatnonzero(ok)
    if len(on):
        fate.update(n_today=len(on), last_t=S.known_t(on[-1]), today=True)
    at = 0
    nexts = lambda m, n: [u for u in range(m + 1, min(m + n, done) + 1) if have[u]]  # noqa: E731
    while len(out) < v.maxn:
        t = next((int(u) for u in on if u >= at), None)
        if t is None:
            break
        sd = int(side[t])
        K = float(Katm[t] + sd * v.strike * 50)
        key = (S.exp, K, "C" if sd > 0 else "P")
        f = next((u for u in nexts(t, 3) if S.quote(key, u)), None)
        if f is None:
            if done < t + 3 and not over:
                fate["why"] = "waiting for the next quote"
                break
            at = t + 1
            fate["why"] = "no quote to buy at"
            continue
        bid, ask = S.quote(key, f)
        if ask <= 3:
            at = t + 1
            fate["why"] = "the option costs Rs 3 or less"
            continue
        mid0, top = (bid + ask) / 2, -9.0
        lim = min(END, t + v.hold)
        read, why, now = None, None, False                  # the minute the exit is read, its reason, sold on that snapshot
        for u in range(f, done + 1):
            if not have[u] and u < END:
                continue
            if u >= END:
                read, why, now = u, "time", True
                break
            if u >= lim and not (v.stay and not p[u] * sd <= 0):        # an unknown forecast changes nothing
                read, why, now = u, "time", not v.stay
                break
            if u <= f:
                continue
            x = S.quote(key, u)
            hit = None
            if x:
                pl = (x[0] + x[1]) / 2 / mid0 - 1
                top = max(top, pl)
                if v.sl and pl <= -v.sl:
                    hit = "stop"
                elif v.tp and pl >= v.tp:
                    hit = "target"
                elif v.trail and top >= v.trail[0] and pl <= top - v.trail[1]:
                    hit = "trail"
            if hit is None and v.flip == "zero" and p[u] * sd <= 0:
                hit = "model"
            if hit is None and v.flip == "opp" and side[u] == -sd:
                hit = "model"
            if hit:
                read, why = u, hit
                break
        sell_m, sell, est = None, None, False
        if read is not None:
            for u in ([read] if now else []) + list(range(read + 1, min(read + 4, 374) + 1)):
                if u <= done and have[u] and S.quote(key, u):
                    sell_m, sell = u, S.quote(key, u)[0]
                    break
        if sell_m is None and (over or (read is not None and done >= min(read + 4, 374))):
            # no quote to sell at (the option left the recorded strikes, or the recording stopped): the last bid while it is at
            # most 3 minutes old, else its intrinsic value on the options' own forward less half a usual spread; marked as such
            est = True
            sell_m = max(read if read is not None else done, f)
            old = next((S.quote(key, u)[0] for u in range(sell_m, max(f, sell_m - 3) - 1, -1) if have[u] and S.quote(key, u)), None)
            x = float(ffill(F)[sell_m])
            intr = max((x - K) * sd, 0.05) if np.isfinite(x) else 0.05
            sell = old if old is not None else max(intr - _half_gap(intr), 0.05)
            why = why or "time"
        last_bid = next((S.quote(key, u)[0] for u in range(done, f - 1, -1) if have[u] and S.quote(key, u)), bid)
        out.append({"K": K, "cp": key[2], "exp": S.exp, "side": sd, "sig_m": t, "in_m": f, "entry": ask, "out_m": sell_m, "exit": sell, "why": why,
                    "est": est, "last": last_bid, "p": float(p[t]), "q": q,
                    "stop": round(mid0 * (1 - v.sl), 2) if v.sl else None, "target": round(mid0 * (1 + v.tp), 2) if v.tp else None})
        if sell_m is None:
            break
        at = max(read if read is not None else sell_m, f) + v.cool
    if fate["today"]:
        fate["taken"] = bool(out and out[-1]["sig_m"] == on[-1])
        if not fate["taken"] and not fate["why"]:
            fate["why"] = ("a trade was already open" if out and out[-1]["out_m"] is None else
                           "the day's trades are used up" if len(out) >= v.maxn else "too soon after the last trade")
    return out, fate


WHY = {"time": "time", "stop": "stop", "target": "target", "trail": "trail", "model": "signal"}


def docs(v: V, market: str, S: Session, trades: list[dict]) -> list[dict]:
    """Ledger documents. One unit risks the whole premium paid; r_net carries one lot's exact charges."""
    out = []
    for x in trades:
        is_open = x["out_m"] is None
        sell = x["last"] if is_open else x["exit"]
        net = (sell - x["entry"]) - fees(x["entry"], sell) / LOT
        sym = f"NIFTY {datetime.strptime(x['exp'], '%Y-%m-%d').strftime('%d%b%y').upper()} {int(x['K'])} {x['cp']}E"
        entry_t = S.known_t(x["in_m"])
        exit_t = None if is_open else (S.known_t(x["out_m"]) if S.row[x["out_m"]] >= 0 else S.open_t + 60 * (x["out_m"] + 1))
        out.append({
            "_id": f"{v.id}|{market}|{sym}|{entry_t}|1", "acct": v.id, "book": f"{v.id}|{market}", "mkt": market, "sym": sym,
            "variant": v.id.rsplit("-", 1)[-1] if v.id != "ND-186" else "V0",
            "setup": f"{'Call' if x['side'] > 0 else 'Put'}: forecast {abs(x['p']) / x['q']:.1f}x its entry level", "side": 1, "date": S.date,
            "entry_t": entry_t, "exit_t": exit_t, "exit_date": S.date, "entry": round(x["entry"], 2), "stop": x["stop"],
            "target": x["target"], "exit": round(sell, 2), "reason": "open" if is_open else WHY[x["why"]] + (" (price estimated)" if x["est"] else ""),
            "unit": round(x["entry"], 2), "r_net": net / x["entry"], "r_gross": (sell - x["entry"]) / x["entry"],
            "cost_r": fees(x["entry"], sell) / LOT / x["entry"], "open": is_open, "last": round(x["last"], 2), "rank": None})
    return out


# ── one pass over every book ─────────────────────────────────────────────────────────────────────────────────────────

def _index_day(m, day: str):
    """[375, 4] open high low close of one session of a feeds.index_market series, or None."""
    k = np.flatnonzero(np.asarray(m.date).astype(str) == day)
    if not len(k):
        return None
    a, b = int(m.d0[k[0]]), int(m.d1[k[0]])
    d = date.fromisoformat(day)
    r = (np.asarray(m.t[a:b]) - int(datetime(d.year, d.month, d.day, 9, 15, tzinfo=IST).timestamp())) // 60
    out, ok = np.full((375, 4), np.nan), (r >= 0) & (r < 375)
    for c, n in enumerate("ohlc"):
        out[r[ok], c] = np.asarray(getattr(m, n)[a:b], float)[ok]
    return out


class Pass:
    """The sessions from `first` on: their inputs (stored), forecasts and prices. `chains`: the sessions to trade or to bring up
    to date; every other finished session since the bundle comes from the store, as history."""

    def __init__(self, chains: list, markets: dict, first: str, folder: Path, holidays, today: str, B: Bundle | None = None,
                 closed: bool = False):
        self.B = B = B or Bundle()
        self.sessions = []
        hist, dtes = [h for h in B.z["hist"]], list(B.dte)
        by_day = {c.date: c for c in chains}
        keep = [i for i, d in enumerate(B.days) if not chains or d < min(by_day)]
        hist, dtes = [hist[i] for i in keep], [dtes[i] for i in keep]
        after = B.days[keep[-1]] if keep else ""
        dates = sorted({str(x) for x in np.asarray(markets["NIFTY"].date).astype(str)} | set(by_day))
        for day in sorted(set(by_day) | {d for d in stored_days(folder) if after < d < today}):
            if day not in by_day:
                raw, done, dte, _ = _load(folder / f"{day}.npz", len(B.cols))
                if done >= 0:
                    self._remember(hist, dtes, raw, dte)
                continue
            ch = by_day[day]
            S = Session(ch)
            if S.exp is None or S.upto < 0 or ch.date not in dates or dates.index(ch.date) == 0:
                continue
            ix, bn = _index_day(markets["NIFTY"], ch.date), _index_day(markets["BANKNIFTY"], ch.date)
            y = _index_day(markets["NIFTY"], dates[dates.index(ch.date) - 1])
            prev = (y[:, 3][np.isfinite(y[:, 3])][-1], np.nanmax(y[:, 1]), np.nanmin(y[:, 2])) if y is not None else (np.nan,) * 3
            over = ch.date < today or closed
            raw, done, dte = inputs_of(B, S, {"NIFTY": ix, "BANKNIFTY": bn}, prev, trading_days_left(ch.date, S.exp, holidays), folder, over)
            if done < 0:
                continue
            H = np.stack(hist[-90:])
            P, Q = predictions(B, raw, dte, ch.date, H, dtes[-90:])
            if ch.date >= first:
                self.sessions.append((S, P, Q, raw, done, dte, over))
            self._remember(hist, dtes, raw, dte)

    def _remember(self, hist: list, dtes: list, raw, dte: int) -> None:
        """A session becomes history for the ones after it."""
        z = raw[:, :len(self.B.zcols)].astype(float).copy()
        zi = self.B.zcols.index
        i = [k for k, d in enumerate(dtes) if d == dte][-5:]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            z[:, zi("vday5")] = (z[:, zi("lv5")] - np.nanmean(np.stack([hist[k][:, zi("lv5")] for k in i]).astype(float), 0)
                                 if dte <= 4 and len(i) >= 3 else np.nan)
        hist.append(z.astype(np.float32))
        dtes.append(dte)

    def run(self, v: V, market: str, start_t: int, since: str = "") -> tuple[list[dict], dict]:
        out, fate = [], {}
        for S, P, Q, raw, done, dte, over in self.sessions:
            if S.date < since:
                continue
            tr, fate = trades_of(v, S, P, Q, raw, done, dte, self.B.cols, start_t, over)
            fate["today"] = fate["today"] and not over
            out += docs(v, market, S, tr)
        return out, fate
