"""Reproducible, DESCRIPTIVE measurements of the stored Delta market data. Each analysis is stored as an experiment
with its hypothesis, exact definitions, dataset id and version, date range, sample size, missing-data treatment,
method, parameters, uncertainty and limitations. None is an out-of-sample test or a trading signal; every one says so.

Returns are log returns between CONSECUTIVE closed bars only (a gap never becomes one long "bar"). Uncertainty is a
percentile bootstrap (2,000 resamples, fixed seed 7) unless stated; overlapping windows are flagged where they make
the bootstrap optimistic."""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone

import numpy as np

from . import config as C
from . import quality as Q
from .store import col

CODE_VERSION = "wmi-analyses-1"
SEED = 7
BOOT = 2000
DS = "delta_india:BTCUSD:1h"


def _bars(db, ds: str):
    rows = list(col(db, "bars").find({"ds": ds}, {"_id": 0, "t": 1, "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}).sort("t", 1))
    if not rows:
        return None
    a = {k: np.array([r.get(k) if r.get(k) is not None else np.nan for r in rows], dtype=float) for k in "ohlcv"}
    a["t"] = np.array([r["t"] for r in rows], dtype=np.int64)
    return a


def _ds_meta(db, ds: str) -> dict:
    d = col(db, "datasets").find_one({"_id": ds}) or {}
    return {"id": ds, "version": d.get("version"), "rows": d.get("rows"), "start": d.get("start"), "end": d.get("end"),
            "missing_bars": d.get("missing_bars"), "venue": d.get("venue"), "instrument": d.get("instrument")}


def _iso(t) -> str | None:
    return datetime.fromtimestamp(int(t), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t is not None else None


def _boot_mean(x: np.ndarray, rng) -> tuple[float, float]:
    x = x[~np.isnan(x)]
    if len(x) < 5:
        return (math.nan, math.nan)
    idx = rng.integers(0, len(x), size=(BOOT, len(x)))
    m = x[idx].mean(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def _boot_diff(a: np.ndarray, b: np.ndarray, rng) -> tuple[float, float]:
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 5 or len(b) < 5:
        return (math.nan, math.nan)
    ma = a[rng.integers(0, len(a), size=(BOOT, len(a)))].mean(axis=1)
    mb = b[rng.integers(0, len(b), size=(BOOT, len(b)))].mean(axis=1)
    d = ma - mb
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def _r(x, d=4):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), d)


def hourly_returns(b):
    """Log return of each 1h bar from the previous bar's close, only where the previous bar is the hour before."""
    c, t = b["c"], b["t"]
    ok = np.zeros(len(c), dtype=bool)
    ok[1:] = (t[1:] - t[:-1]) == 3600
    r = np.full(len(c), np.nan)
    r[1:] = np.log(c[1:] / c[:-1])
    r[~ok] = np.nan
    return r


def daily_bars(b):
    """UTC-day bars from complete days of 24 hourly bars (open of the first, max high, min low, close of the last)."""
    day = b["t"] // 86400
    out = {"day": [], "o": [], "h": [], "l": [], "c": []}
    for d in np.unique(day):
        m = day == d
        if m.sum() != 24:
            continue
        out["day"].append(int(d)); out["o"].append(b["o"][m][0]); out["h"].append(np.nanmax(b["h"][m]))
        out["l"].append(np.nanmin(b["l"][m])); out["c"].append(b["c"][m][-1])
    return {k: np.array(v) for k, v in out.items()}


def _exp(analysis, title, hypothesis, definitions, ds_meta, n, start, end, method, params, results, limitations,
         missing="returns only between consecutive closed bars; days with fewer than 24 hourly bars are left out; bars "
                 "before the venue's liquidity start are excluded (dataset.liquidity_rule, dataset.analysis_start)",
         uncertainty="percentile bootstrap, 2,000 resamples, seed 7 (95% intervals)", summary=None):
    return {"asset": C.DEFAULT_ASSET, "analysis": analysis, "title": title, "hypothesis": hypothesis,
            "definitions": definitions, "dataset": ds_meta, "n": int(n), "start": _iso(start), "end": _iso(end),
            "missing_data": missing, "method": method, "params": params, "results": results,
            "uncertainty": uncertainty, "oos_status": "descriptive and in-sample: no out-of-sample test, not a signal",
            "limitations": limitations, "summary": summary, "computed_at": time.time(), "code_version": CODE_VERSION}


def a_hour_of_day(b, meta, rng):
    r = hourly_returns(b)
    hrs = (b["t"] % 86400) // 3600
    rows = []
    for h in range(24):
        x = r[hrs == h] * 1e4
        x = x[~np.isnan(x)]
        lo, hi = _boot_mean(x, rng)
        rows.append({"utc_hour": h, "ist": f"{(h * 60 + 330) // 60 % 24:02d}:{(h * 60 + 330) % 60:02d}", "n": int(len(x)),
                     "mean_bp": _r(x.mean(), 2) if len(x) else None, "ci95_bp": [_r(lo, 2), _r(hi, 2)],
                     "mean_abs_bp": _r(np.abs(x).mean(), 2) if len(x) else None,
                     "sd_bp": _r(x.std(ddof=1), 2) if len(x) > 1 else None})
    absx = [x["mean_abs_bp"] for x in rows if x["mean_abs_bp"] is not None]
    act = sorted(rows, key=lambda x: -(x["mean_abs_bp"] or 0))[:3]
    excl0 = [x for x in rows if x["ci95_bp"][0] is not None and (x["ci95_bp"][0] > 0 or x["ci95_bp"][1] < 0)]
    return _exp("hour_of_day", "Returns and volatility by hour of day",
                "The average return and the average size of moves differ by hour of the (UTC) day.",
                {"return": "log(close_t / close_t-1) of consecutive 1h bars, in basis points",
                 "hour": "UTC hour of the bar's open (IST shown = UTC + 5:30, the half-hour IST label of the same bar)",
                 "volatility": "mean absolute hourly return, bp"},
                meta, int(np.sum(~np.isnan(r))), b["t"][0], b["t"][-1], "group means with bootstrap intervals",
                {"bars": "1h"}, {"by_hour": rows, "busiest_hours_utc": [x["utc_hour"] for x in act],
                                 "hours_whose_mean_interval_excludes_zero": [x["utc_hour"] for x in excl0],
                                 "abs_move_range_bp": [_r(min(absx), 2), _r(max(absx), 2)] if absx else None},
                ["24 comparisons: with 95% intervals about one hour would exclude zero by chance alone",
                 "the hourly MEAN return is tiny next to its spread: a mean that differs from zero here is not a usable "
                 "edge before fees (Delta taker 0.05% a side + GST, about 12 bp a round trip)",
                 "one venue (Delta India BTCUSD perpetual) since its listing (Jan 2024): one market regime family"],
                summary=f"Moves are largest around UTC hours {', '.join(str(x['utc_hour']) for x in act)}; "
                        f"{len(excl0)} of 24 hourly mean returns have intervals excluding zero (about 1 expected by chance).")


def a_weekday(b, meta, rng):
    d = daily_bars(b)
    if len(d["c"]) < 30:
        return None
    r = np.log(d["c"] / d["o"])
    rng_pct = (d["h"] - d["l"]) / d["o"] * 100
    wd = ((d["day"] + 3) % 7)                     # 1970-01-01 was a Thursday: 0 = Monday
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    rows = []
    for k in range(7):
        x, g = r[wd == k] * 100, rng_pct[wd == k]
        lo, hi = _boot_mean(x, rng)
        rows.append({"day": names[k], "n": int(len(x)), "mean_return_pct": _r(x.mean(), 3), "ci95_pct": [_r(lo, 3), _r(hi, 3)],
                     "mean_range_pct": _r(g.mean(), 3), "mean_abs_return_pct": _r(np.abs(x).mean(), 3)})
    we, wk = rng_pct[wd >= 5], rng_pct[wd < 5]
    lo, hi = _boot_diff(we, wk, rng)
    return _exp("weekday_weekend", "Weekday versus weekend behaviour",
                "Weekend (UTC Saturday-Sunday) days have smaller ranges than weekdays.",
                {"day": "UTC calendar day from 24 complete hourly bars", "return": "log(close / open) of the day, %",
                 "range": "(high - low) / open, %"}, meta, len(r), d["day"][0] * 86400, d["day"][-1] * 86400,
                "group means; weekend-minus-weekday difference of mean range with a bootstrap interval", {},
                {"by_weekday": rows, "weekend_range_pct": _r(we.mean(), 3), "weekday_range_pct": _r(wk.mean(), 3),
                 "weekend_minus_weekday_range_pct": _r(we.mean() - wk.mean(), 3), "ci95": [_r(lo, 3), _r(hi, 3)]},
                ["calendar days in UTC; IST weekends start 5.5 hours earlier",
                 "one venue, Jan 2024 onward; weekend liquidity on other venues may differ"],
                summary=f"Weekend days ranged {_r(we.mean(), 2)}% on average against {_r(wk.mean(), 2)}% on weekdays "
                        f"(difference 95% interval {_r(lo, 2)} to {_r(hi, 2)} points).")


def _acf(x, lags):
    x = x[~np.isnan(x)]
    x = x - x.mean()
    den = float((x * x).sum())
    return {int(k): _r(float((x[k:] * x[:-k]).sum()) / den, 4) for k in lags}


def a_vol_clustering(b, meta, rng):
    r = hourly_returns(b)
    lags = [1, 2, 3, 6, 12, 24, 48, 168]
    n = int(np.sum(~np.isnan(r)))
    band = 1.96 / math.sqrt(max(n, 1))
    acf_abs, acf_r = _acf(np.abs(r), lags), _acf(r, lags)
    return _exp("vol_clustering", "Volatility clustering",
                "Large hourly moves tend to follow large moves (absolute returns are autocorrelated) while signed "
                "returns are close to uncorrelated.",
                {"return": "hourly log return of consecutive bars", "acf": "sample autocorrelation at the lag (hours)"},
                meta, n, b["t"][0], b["t"][-1], "sample autocorrelation; approximate 95% band +-1.96/sqrt(n)",
                {"lags_h": lags}, {"acf_abs_returns": acf_abs, "acf_returns": acf_r, "approx_band": _r(band, 4)},
                ["the +-1.96/sqrt(n) band assumes independence; with clustered volatility it understates the uncertainty "
                 "of the signed-return autocorrelations",
                 "gaps are skipped (NaN), not filled"], uncertainty="approximate white-noise band +-1.96/sqrt(n)",
                summary=f"Absolute-return autocorrelation at lag 1h {acf_abs[1]}, 24h {acf_abs[24]} (band +-{_r(band, 3)}); "
                        f"signed returns at lag 1h {acf_r[1]}.")


def a_trend_persistence(b, meta, rng):
    d = daily_bars(b)
    if len(d["c"]) < 60:
        return None
    lc = np.log(d["c"])
    r = np.diff(lc)
    n = len(r)
    mu = r.mean()
    out = {}
    for q in (2, 5, 10, 20):
        if n <= 2 * q:
            continue
        rq = lc[q:] - lc[:-q]
        var1 = ((r - mu) ** 2).sum() / (n - 1)
        m = q * (n - q + 1) * (1 - q / n)
        varq = ((rq - q * mu) ** 2).sum() / m
        vr = varq / var1
        # Lo-MacKinlay heteroskedasticity-robust z
        e2 = (r - mu) ** 2
        theta = 0.0
        for j in range(1, q):
            dj = ((e2[j:] * e2[:-j]).sum()) / (e2.sum() ** 2) * n
            theta += (2 * (q - j) / q) ** 2 * dj
        # with delta_j scaled by n (above), sqrt(n) * (VR - 1) / sqrt(theta) is asymptotically N(0, 1)
        z = math.sqrt(n) * (vr - 1) / math.sqrt(theta) if theta > 0 else math.nan
        out[str(q)] = {"vr": _r(vr, 3), "z_robust": _r(z, 2)}
    ac = _acf(r, [1, 2, 3, 5])
    return _exp("trend_persistence", "Trend persistence of daily returns (variance ratio)",
                "Daily BTC returns show momentum (variance ratio above 1) or mean reversion (below 1) at 2-20 days.",
                {"return": "daily log close-to-close return of complete UTC days",
                 "VR(q)": "variance of q-day returns / (q x variance of 1-day returns), overlapping q-day returns",
                 "z": "Lo-MacKinlay heteroskedasticity-robust z statistic"},
                meta, n, d["day"][0] * 86400, d["day"][-1] * 86400, "variance ratio test (Lo-MacKinlay 1988)",
                {"q_days": [2, 5, 10, 20]}, {"variance_ratio": out, "acf_daily": ac},
                ["with about 1,000 daily returns, |z| < 2 is common for VR in either direction",
                 "one period (2024-2026) dominated by one cycle; trend persistence is regime-dependent"],
                uncertainty="asymptotic robust z (|z| > 1.96 ~ 5% two-sided)",
                summary="Variance ratios: " + ", ".join(f"VR({q})={v['vr']} (z {v['z_robust']})" for q, v in out.items()))


def a_compression(b, meta, rng):
    d = daily_bars(b)
    if len(d["c"]) < 90:
        return None
    rng_ = (d["h"] - d["l"]) / d["c"]
    comp, ratio_c, ratio_n = [], [], []
    for i in range(30, len(rng_) - 1):
        past = rng_[i - 30:i]
        thr, med = np.percentile(past, 20), np.median(past)
        ratio = rng_[i + 1] / med
        (ratio_c if rng_[i] <= thr else ratio_n).append(ratio)
    a, bb = np.array(ratio_c), np.array(ratio_n)
    lo, hi = _boot_diff(a, bb, rng)
    return _exp("compression_expansion", "Volatility expansion after compression",
                "After a day whose range is in the lowest 20% of the previous 30 days, the next day's range is larger "
                "(relative to the 30-day median) than after other days.",
                {"range": "(high - low) / close of a complete UTC day",
                 "compression day": "range <= 20th percentile of the previous 30 days' ranges (past data only)",
                 "next-day ratio": "next day's range / median range of the 30 days before the compression day"},
                meta, len(a) + len(bb), d["day"][30] * 86400, d["day"][-1] * 86400,
                "compare mean next-day ratios; bootstrap the difference", {"lookback_days": 30, "pct": 20},
                {"compression_days": int(len(a)), "other_days": int(len(bb)), "next_ratio_after_compression": _r(a.mean(), 3),
                 "next_ratio_after_other": _r(bb.mean(), 3), "difference": _r(a.mean() - bb.mean(), 3),
                 "ci95": [_r(lo, 3), _r(hi, 3)],
                 "share_next_day_above_median_after_compression": _r((a > 1).mean(), 3)},
                ["ranges mean-revert by construction: a low day is followed by a more ordinary one even with no "
                 "'expansion' mechanism (regression to the mean); compare with the other-days ratio, not with 1",
                 "direction of the expansion is not measured here"],
                summary=f"After {len(a)} compression days the next day's range averaged {_r(a.mean(), 2)}x the 30-day median, "
                        f"against {_r(bb.mean(), 2)}x after other days.")


def a_breakout(b, meta, rng):
    d = daily_bars(b)
    if len(d["c"]) < 90:
        return None
    c, h, l = d["c"], d["h"], d["l"]
    fwd = 5
    up, dn, allf, fail_up, fail_dn = [], [], [], 0, 0
    for i in range(20, len(c) - fwd):
        f = math.log(c[i + fwd] / c[i])
        allf.append(f)
        hi20, lo20 = h[i - 20:i].max(), l[i - 20:i].min()
        if c[i] > hi20:
            up.append(f)
            if (c[i + 1:i + 4] < hi20).any():
                fail_up += 1
        elif c[i] < lo20:
            dn.append(f)
            if (c[i + 1:i + 4] > lo20).any():
                fail_dn += 1
    U, Dn, A = np.array(up) * 100, np.array(dn) * 100, np.array(allf) * 100
    lou, hiu = _boot_mean(U, rng)
    lod, hid = _boot_mean(Dn, rng)
    return _exp("breakout_followthrough", "Breakout follow-through and failure (20-day Donchian, daily closes)",
                "A close beyond the prior 20-day high (low) is followed by a 5-day return in the breakout's direction more "
                "often than an average day, and fails (closes back inside within 3 days) less than half the time.",
                {"breakout": "daily close above the highest high (below the lowest low) of the previous 20 complete days",
                 "follow-through": "log return from the breakout close to the close 5 days later, %",
                 "failure": "any of the next 3 daily closes back inside the prior 20-day range"},
                meta, len(A), d["day"][20] * 86400, d["day"][-1] * 86400,
                "conditional means vs the unconditional 5-day return; bootstrap intervals", {"lookback": 20, "forward_days": fwd},
                {"up_breakouts": int(len(U)), "up_fwd5_mean_pct": _r(U.mean(), 3) if len(U) else None, "up_ci95": [_r(lou, 3), _r(hiu, 3)],
                 "up_failure_rate": _r(fail_up / len(U), 3) if len(U) else None,
                 "down_breakouts": int(len(Dn)), "down_fwd5_mean_pct": _r(Dn.mean(), 3) if len(Dn) else None,
                 "down_ci95": [_r(lod, 3), _r(hid, 3)], "down_failure_rate": _r(fail_dn / len(Dn), 3) if len(Dn) else None,
                 "all_days_fwd5_mean_pct": _r(A.mean(), 3)},
                ["consecutive breakout days overlap (their 5-day windows share days): the bootstrap treats them as "
                 "independent and is too narrow",
                 "few events (tens), one venue, one cycle; costs are not included",
                 "the 3-day failure rule is one choice among many (the result is sensitive to it)"],
                summary=f"{len(U)} up-breakouts: next 5 days {_r(U.mean(), 2) if len(U) else '-'}% on average, "
                        f"{_r(100 * fail_up / len(U), 0) if len(U) else '-'}% failed within 3 days; "
                        f"{len(Dn)} down-breakouts: {_r(Dn.mean(), 2) if len(Dn) else '-'}%.")


def a_drawdowns(b, meta, rng):
    d = daily_bars(b)
    if len(d["c"]) < 30:
        return None
    c = d["c"]
    peak = np.maximum.accumulate(c)
    dd = c / peak - 1
    eps, in_dd, start, trough = [], False, 0, 0
    for i in range(len(c)):
        if dd[i] < 0 and not in_dd:
            in_dd, start, trough = True, i - 1, i
        if in_dd:
            if c[i] < c[trough]:
                trough = i
            if dd[i] >= 0:
                eps.append({"peak": _iso(d["day"][start] * 86400), "trough": _iso(d["day"][trough] * 86400),
                            "recovered": _iso(d["day"][i] * 86400), "depth_pct": _r(dd[trough] * 100, 2),
                            "days_to_trough": int(trough - start), "days_to_recover": int(i - start)})
                in_dd = False
    cur = None
    if in_dd:
        cur = {"peak": _iso(d["day"][start] * 86400), "trough": _iso(d["day"][trough] * 86400),
               "depth_pct": _r(dd[trough] * 100, 2), "now_pct": _r(dd[-1] * 100, 2), "days_so_far": int(len(c) - 1 - start)}
    deep = sorted(eps, key=lambda e: e["depth_pct"])[:10]
    buckets = {k: sum(1 for e in eps if e["depth_pct"] <= -k) for k in (5, 10, 20, 30)}
    return _exp("drawdowns", "Drawdowns and recoveries (daily closes)",
                "Describe how deep BTC's falls from a prior high went in the stored period and how long recoveries took.",
                {"drawdown": "close / running maximum of closes - 1", "episode": "from the last high to the next new high"},
                meta, len(c), d["day"][0] * 86400, d["day"][-1] * 86400, "episode listing", {},
                {"episodes": len(eps), "deepest": deep, "count_at_least_pct": buckets, "current": cur,
                 "max_drawdown_pct": _r(dd.min() * 100, 2)},
                ["daily closes understate intraday lows", "the period starts at Delta's listing (Jan 2024), so earlier "
                 "cycles' drawdowns (2018: -84%, 2022: -77% on other venues) are not in this dataset"],
                uncertainty="none (a description of one path)",
                summary=f"Deepest close-to-close drawdown in the stored period {_r(dd.min() * 100, 1)}%; "
                        f"{buckets[10]} episodes reached -10% or worse.")


def a_funding(db, b, meta, rng):
    f = _bars(db, "delta_india:FUNDING:BTCUSD:1h")
    if f is None or len(f["t"]) < 200:
        return None
    price = dict(zip(b["t"].tolist(), b["c"].tolist()))
    fr = dict(zip(f["t"].tolist(), f["c"].tolist()))
    pts, used = [], []
    for t0 in sorted(fr):
        if t0 % 28800:
            continue                     # sample every 8 hours from 00:00 UTC (non-overlapping 8h windows)
        # the hour's funding is known when its bar closes (t0 + 1h) = the close of the price bar opening at t0
        p0, p8, p24 = price.get(t0), price.get(t0 + 28800), price.get(t0 + 86400)
        if p0 and p8:
            pts.append((fr[t0], math.log(p8 / p0) * 1e4, math.log(p24 / p0) * 1e4 if p24 else math.nan))
            used.append(t0)
    if len(pts) < 60:
        return None
    a = np.array(pts)
    q1, q2 = np.percentile(a[:, 0], [33.3, 66.7])
    rows = []
    for name, m in (("low", a[:, 0] <= q1), ("middle", (a[:, 0] > q1) & (a[:, 0] <= q2)), ("high", a[:, 0] > q2)):
        lo, hi = _boot_mean(a[m, 1], rng)
        x24 = a[m, 2][~np.isnan(a[m, 2])]
        rows.append({"tercile": name, "n": int(m.sum()), "funding_pct_range": [_r(a[m, 0].min(), 5), _r(a[m, 0].max(), 5)],
                     "next_8h_bp": _r(a[m, 1].mean(), 2), "ci95_bp": [_r(lo, 2), _r(hi, 2)],
                     "next_24h_bp": _r(x24.mean(), 2) if len(x24) else None})
    return _exp("funding_vs_returns", "Funding rate and the following returns",
                "BTC's return over the next 8 (and 24) hours differs between high- and low-funding periods.",
                {"funding": "Delta's FUNDING:BTCUSD hourly series (percent per 8-hour interval) at the sample hour",
                 "sample": "every 8 hours from 00:00 UTC (Delta's actual settlement times are not assumed)",
                 "next return": "log return from the close of the sampled hour (when its funding value is known) to "
                                "8h (24h) later, bp",
                 "terciles": "IN-SAMPLE terciles of the funding values (thresholds use the whole period)"},
                meta | {"funding_dataset": "delta_india:FUNDING:BTCUSD:1h"}, len(a), used[0], used[-1],
                "tercile means with bootstrap intervals", {"sample_every_h": 8},
                {"by_tercile": rows, "thresholds_pct": [_r(q1, 5), _r(q2, 5)]},
                ["in-sample thresholds: a trader at the time could not have known them",
                 "funding is a positioning/cost measure, not a timing signal; the 24h windows overlap",
                 "one venue's funding (Delta India); other venues' funding differs"],
                summary="Next-8h mean return by funding tercile: " + ", ".join(f"{r['tercile']} {r['next_8h_bp']} bp" for r in rows))


def a_tails(b, meta, rng):
    r = hourly_returns(b)
    x = r[~np.isnan(r)]
    if len(x) < 500:
        return None
    sd = x.std(ddof=1)
    z = (x - x.mean()) / sd
    k = float(((z ** 4).mean()) - 3)
    sk = float((z ** 3).mean())
    beyond = {str(n): {"observed": int((np.abs(z) > n).sum()),
                       "normal_expected": _r(len(z) * math.erfc(n / math.sqrt(2)), 1)} for n in (3, 4, 5)}
    big = np.argsort(-np.abs(np.nan_to_num(r)))[:8]
    return _exp("tails", "Fat tails of hourly returns",
                "Hourly BTC returns have more extreme moves than a normal distribution with the same standard deviation.",
                {"return": "hourly log return of consecutive bars", "z": "(return - mean) / sd"},
                meta, len(x), b["t"][0], b["t"][-1], "moments and exceedance counts vs normal expectation", {},
                {"sd_bp": _r(sd * 1e4, 2), "skew": _r(sk, 3), "excess_kurtosis": _r(k, 2), "beyond_sd": beyond,
                 "largest_moves": [{"at": _iso(b["t"][i]), "return_pct": _r(r[i] * 100, 2)} for i in big]},
                ["kurtosis is dominated by a few hours; one venue's prints (wicks on Delta can differ from other venues)"],
                uncertainty="none (descriptive moments)",
                summary=f"Hourly sd {_r(sd * 1e4, 1)} bp, excess kurtosis {_r(k, 1)}: "
                        f"{beyond['4']['observed']} hours beyond 4 sd against {beyond['4']['normal_expected']} expected under a normal law.")


def a_cross_market(db, b, meta, rng):
    g, gnote = liquid(_bars(db, "delta_india:XAUTUSD:1h"), "delta_india:XAUTUSD:1h")
    if g is None:
        return None
    db_ = daily_bars(b)
    dg = daily_bars(g)
    common = sorted(set(db_["day"].tolist()) & set(dg["day"].tolist()))
    if len(common) < 90:
        return None
    ib = {d: i for i, d in enumerate(db_["day"].tolist())}
    ig = {d: i for i, d in enumerate(dg["day"].tolist())}
    rb = np.array([math.log(db_["c"][ib[d]] / db_["o"][ib[d]]) for d in common])
    rg = np.array([math.log(dg["c"][ig[d]] / dg["o"][ig[d]]) for d in common])
    roll = []
    for i in range(60, len(common) + 1, 30):
        roll.append({"to": _iso(common[i - 1] * 86400), "corr_60d": _r(float(np.corrcoef(rb[i - 60:i], rg[i - 60:i])[0, 1]), 3)})
    full = float(np.corrcoef(rb, rg)[0, 1])
    vals = [x["corr_60d"] for x in roll if x["corr_60d"] is not None]
    return _exp("cross_market_gold", "Rolling correlation with gold (Delta XAUTUSD)",
                "The correlation between BTC and gold daily returns is unstable over time.",
                {"return": "daily log(close/open) of complete UTC days on both series",
                 "gold": "Delta's XAUTUSD perpetual (tokenised gold), not COMEX futures; a same-venue reference",
                 "rolling": "60-day correlation, stepped every 30 days"},
                meta | {"reference_dataset": "delta_india:XAUTUSD:1h", "reference_quality": gnote}, len(common),
                common[0] * 86400, common[-1] * 86400,
                "Pearson correlation, full period and rolling", {"window_days": 60, "step_days": 30},
                {"full_period_corr": _r(full, 3), "rolling": roll, "rolling_range": [min(vals), max(vals)] if vals else None},
                ["correlation is not causation and changes across regimes", "XAUT trades every day while COMEX closes at "
                 "weekends: weekend days compare BTC with a thin gold market"],
                uncertainty="the spread of the rolling values is the uncertainty shown",
                summary=f"Full-period daily correlation {_r(full, 2)}; 60-day values ranged "
                        f"{min(vals) if vals else '-'} to {max(vals) if vals else '-'}.")


def a_spread(db, meta):
    snaps = list(col(db, "snapshots").find({"instrument": "delta_india:BTCUSD"},
                                           {"_id": 0, "observed_at": 1, "spread_bp": 1, "oi_btc": 1, "funding_rate_pct": 1}))
    x = np.array([s["spread_bp"] for s in snaps if s.get("spread_bp") is not None])
    if len(x) < 24:
        return None
    hrs = np.array([int(((s["observed_at"] + 19800) % 86400) // 3600) for s in snaps if s.get("spread_bp") is not None])
    by = [{"ist_hour": h, "n": int((hrs == h).sum()), "median_spread_bp": _r(float(np.median(x[hrs == h])), 3)}
          for h in range(24) if (hrs == h).sum()]
    return _exp("spread_liquidity", "Delta BTCUSD bid/ask spread by hour (from collected snapshots)",
                "The quoted spread on Delta's BTCUSD perpetual varies by time of day.",
                {"spread": "(best ask - best bid) / mid, bp, from /v2/tickers snapshots every 5 minutes"},
                {"id": "snapshots:delta_india:BTCUSD", "rows": len(x)}, len(x), min(s["observed_at"] for s in snaps),
                max(s["observed_at"] for s in snaps), "medians by IST hour", {},
                {"median_spread_bp": _r(float(np.median(x)), 3), "p90_spread_bp": _r(float(np.percentile(x, 90)), 3),
                 "by_ist_hour": by},
                ["top-of-book spread only (no depth): the cost of a larger order is not shown",
                 "covers only the days since collection began"], uncertainty="none (medians of the collected sample)",
                missing="hours with no snapshot are absent",
                summary=f"Median quoted spread {_r(float(np.median(x)), 2)} bp over {len(x)} snapshots.")


ALL = ("hour_of_day", "weekday_weekend", "vol_clustering", "trend_persistence", "compression_expansion",
       "breakout_followthrough", "drawdowns", "funding_vs_returns", "tails", "cross_market_gold", "spread_liquidity")


def liquid(b, ds: str):
    """Keep only the bars from the dataset's liquidity start (quality.py). Returns (bars or None, note)."""
    spec = C.DATASETS[ds]
    if b is None:
        return None, {}
    ls = Q.liquid_start(b["t"], b["h"], b["l"], b["v"], int(spec["seconds"]), spec.get("liquid_min_day_contracts"))
    note = {"liquidity_rule": Q.rule_text(spec.get("liquid_min_day_contracts")), "analysis_start": _iso(ls)}
    if ls is None:
        return None, note
    keep = b["t"] >= ls
    out = {k: v[keep] for k, v in b.items()}
    note.update(excluded_bars_before_start=int((~keep).sum()),
                single_price_bars_in_range=int(Q.no_range(out["h"], out["l"], out["v"]).sum()))
    return out, note


def run_all(db, beat=lambda **k: {}) -> dict:
    b, note = liquid(_bars(db, DS), DS)
    out = {}
    if b is None or len(b["t"]) < 24 * 30:
        return {"skipped": "not enough liquid Delta BTCUSD hourly bars yet (needs 30 days from the liquidity start)",
                **note}
    meta = _ds_meta(db, DS) | note
    rng = np.random.default_rng(SEED)
    fns = [("hour_of_day", lambda: a_hour_of_day(b, meta, rng)), ("weekday_weekend", lambda: a_weekday(b, meta, rng)),
           ("vol_clustering", lambda: a_vol_clustering(b, meta, rng)),
           ("trend_persistence", lambda: a_trend_persistence(b, meta, rng)),
           ("compression_expansion", lambda: a_compression(b, meta, rng)),
           ("breakout_followthrough", lambda: a_breakout(b, meta, rng)), ("drawdowns", lambda: a_drawdowns(b, meta, rng)),
           ("funding_vs_returns", lambda: a_funding(db, b, meta, rng)), ("tails", lambda: a_tails(b, meta, rng)),
           ("cross_market_gold", lambda: a_cross_market(db, b, meta, rng)), ("spread_liquidity", lambda: a_spread(db, meta))]
    for i, (name, fn) in enumerate(fns):
        try:
            e = fn()
            if e is None:
                out[name] = "not enough data yet"
                continue
            e = bson_safe(e)
            e["_id"] = f"exp.{name}.{int(e['computed_at'])}"
            col(db, "experiments").update_many({"analysis": name, "latest": True}, {"$set": {"latest": False}})
            col(db, "experiments").insert_one({**e, "latest": True})
        except Exception as exc:  # noqa: BLE001 - one analysis failing never stops the others
            out[name] = f"error: {type(exc).__name__}: {str(exc)[:160]}"
            continue
        out[name] = e.get("summary") or "done"
        beat(done=i + 1, total=len(fns), note=name)
    return out


def bson_safe(x):
    """What MongoDB can store: string keys (lags and thresholds are numbers in the results), plain numbers, and
    null for NaN or infinity."""
    if isinstance(x, dict):
        return {str(k): bson_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [bson_safe(v) for v in x]
    if isinstance(x, np.ndarray):
        return [bson_safe(v) for v in x.tolist()]
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if not math.isfinite(float(x)) else float(x)
    return x
