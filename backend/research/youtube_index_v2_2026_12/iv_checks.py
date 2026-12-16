"""Correctness checks of the Version 2 option books on the recorded NIFTY chain (counts only: nothing here measures
performance). Writes results/checks.json.

1. Look-ahead (truncation) test: the chain is cut at random minutes as the desk sees it live (the cut day's snapshots
   after the cut and every later day dropped); the cut day's context and pool are rebuilt from the cut chain; every
   signal and every closed trade of that day known before the cut must equal the full run's, field by field. And each
   day's decisions built from the chain up to that day must equal the full walk's (later_days), so no day's depend on
   a later day (which is why a cut only needs its own day rebuilt).
2. Fill test: every buy fills at or above the recorded ask of its entry minute; every sale at or below the recorded
   bid of its exit minute (a resting target never above the bid that reached it); costs are charged; no trade is
   taken on the previous session's warm-up quotes.

    python -I iv_checks.py [cuts=30] [seed=7] [SID,SID]
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("ZE_OPTCHAIN_DIR", "D:/intraday_ai_data/optchain_iv2")

import iv_strategies as IS  # noqa: E402
import iv_opt as OP  # noqa: E402
import yc_run as R  # noqa: E402
import ze_opt as O  # noqa: E402


def cut_day(day, cut_t):
    n = int(np.searchsorted(day.t, cut_t, "left"))
    return O.ChainDay(day.date, day.t[:n], day.spot[:n], day.vix[:n], day.exp, {k: a[:n] for k, a in day.q.items()})


def book(days, sid, live_date=None, since=None):
    """Signals and trades of one strategy. `live_date`: the cut day, which the desk sees as still running - a trade
    'closed' by time on that day's last recorded row of its contract is still open there (runner.docs_from marks it so),
    so it is not a closed trade (a contract whose quotes stop early, e.g. after leaving the recorded strike window).
    `since`: only the days from that date on (the earlier ones are the indicators' history)."""
    ctx, picks = OP.CONTEXT(days, only={sid}, since=since)   # this strategy's context only: the others cannot change its book
    pool = O.pool_of(days, picks)
    sigs, trades, raw, pending = set(), set(), [], set()
    for m in pool:
        tr, _rej, S = R.run(sid, "NIFTY_OPT", m, {}, {"ctx": ctx}, None)
        for s in S:
            fill_t = int(m.t[s.k + 1]) if s.k + 1 < len(m.t) else None      # the minute its order can first fill
            sigs.add((m.name, m.chain_date, int(m.t[s.k]), s.side, round(s.stop, 4),
                      None if s.entry_stop is None else round(s.entry_stop, 4), fill_t))
        for t in tr:
            if live_date is not None and m.chain_date == live_date and t.reason == "time" and t.exit_k == len(m.t) - 1:
                pending.add((m.name, m.chain_date, int(m.t[t.entry_k]), round(t.entry, 4)))
                continue
            trades.add((m.name, m.chain_date, int(m.t[t.entry_k]), int(m.t[t.exit_k]), round(t.entry, 4), round(t.exit, 4),
                        t.reason))
            raw.append((m, t))
    return sigs, trades, raw, pending


def _canon(x):
    if isinstance(x, dict):
        return {repr(k): _canon(v) for k, v in sorted(x.items(), key=lambda kv: repr(kv[0]))}
    if isinstance(x, (list, tuple)):
        return [_canon(v) for v in x]
    return sorted(map(repr, x)) if isinstance(x, (set, frozenset)) else repr(x)


def later_days(days, sid) -> list:
    """The dates whose decisions or picked contracts differ when built from the chain up to that day only (none may)."""
    full, picks = OP.CONTEXT(days, only={sid})
    out = []
    for di, day in enumerate(days):
        if not len(day.t) or not day.exp:
            continue
        one, p1 = OP.CONTEXT(days[:di + 1], only={sid}, since=day.date)
        if _canon((full.get(sid) or {}).get(day.date) or {}) != _canon((one.get(sid) or {}).get(day.date) or {}) \
                or _canon(picks.get(day.date) or set()) != _canon(p1.get(day.date) or set()):
            out.append(day.date)
    return out


def fills(raw) -> tuple[int, list]:
    bad = []
    for m, t in raw:
        ask_in = m.c[t.entry_k] + m.half[t.entry_k]
        bid_out = m.c[t.exit_k] - m.half[t.exit_k]
        if t.entry < ask_in - 1e-6:
            bad.append(("buy below ask", m.name, m.chain_date, t.entry, float(ask_in)))
        if t.reason == "target":
            if t.exit > max(bid_out, t.target) + 1e-6:
                bad.append(("target above bid", m.name, m.chain_date, t.exit, float(bid_out)))
        elif t.exit > bid_out + 1e-6:
            bad.append(("sale above bid", m.name, m.chain_date, t.reason, t.exit, float(bid_out)))
        if not (t.cost_r > 0):
            bad.append(("no cost", m.name, t.cost_r))
        if m.day[t.entry_k] != m.n_days - 1:
            bad.append(("traded the warm-up day", m.name))
    return len(raw), bad


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    cuts = int(argv[0]) if argv else 30
    seed = int(argv[1]) if len(argv) > 1 else 7
    only = argv[2].split(",") if len(argv) > 2 else list(IS.NEW)
    rnd = random.Random(seed)
    days = O.load_days()
    span = f"{days[0].date} to {days[-1].date} ({len(days)} recorded sessions)"
    print("chain:", span, flush=True)
    full = {sid: book(days, sid) for sid in only}
    for sid in only:
        print(f"{sid}: full run {len(full[sid][0])} signals, {len(full[sid][1])} trades", flush=True)
    n_pending: Counter = Counter()
    bad: dict = {}
    for sid in only:
        for d in later_days(days, sid):
            bad.setdefault(sid, []).append((d, "decisions change when later days are known", [], []))
    print(f"each day's decisions without the later days: {sum(1 for s in only if s not in bad)} of {len(only)} the same", flush=True)
    t0 = time.time()
    plan = []                                        # (day index, cut epoch): random, or fixed IST clock times on every day
    fixed = [x for x in os.getenv("IV_CUTS_AT", "").split(",") if x]
    if fixed:
        for di, day in enumerate(days):
            for hm in fixed:
                h, mi = (int(x) for x in hm.split(":"))
                i = O.at_minute(day, h * 60 + mi)
                if i > 0:
                    plan.append((di, int(day.t[i]) + 30))
        cuts = len(plan)
    for c in range(cuts):
        if plan:
            di, cut_t = plan[c]
            day = days[di]
        else:
            di = rnd.randrange(len(days))
            day = days[di]
            lo, hi = int(day.t[0]) + 5 * 60, int(day.t[-1]) - 5 * 60
            cut_t = rnd.randrange(lo, hi)
        cdays = days[:di] + [cut_day(day, cut_t)]
        lim = cut_t - 60
        for sid in only:
            fs, ft, _, _ = full[sid]
            cs, ct, _, cp = book(cdays, sid, day.date, since=day.date)
            # a trade the live view still shows open (its contract's last recorded quote is its 'time' exit, so its close
            # waits for the session's end) is the same trade as the full run's: same contract, entry minute and price
            n_pending[sid] += len(cp)
            orphan = {p for p in cp if not any(t[0] == p[0] and t[1] == p[1] and t[2] == p[2] and t[4] == p[3] for t in ft)}
            if orphan:
                bad.setdefault(sid, []).append((day.date, "pending trade unknown to the full run", sorted(orphan)[:3], []))
            pend = {(p[0], p[1], p[2]) for p in cp}
            # a signal counts once its fill minute is known (a decision whose contract has no newer quote yet waits for
            # it, live and in replay alike); the fill minute itself is not compared (the cut run may not have it yet)
            want_s = {s[:6] for s in fs if s[6] is not None and s[6] < lim and s[1] == day.date}
            got_s = {s[:6] for s in cs if s[6] is not None and s[6] < lim}
            want_t = {t for t in ft if t[3] < lim and t[1] == day.date and (t[0], t[1], t[2]) not in pend}
            got_t = {t for t in ct if t[3] < lim}
            if want_s != got_s or want_t != got_t:
                bad.setdefault(sid, []).append((day.date, time.strftime("%H:%M", time.gmtime(cut_t + 19800)),
                                                sorted(want_s ^ got_s)[:3], sorted(want_t ^ got_t)[:3]))
        print(f"cut {c + 1}/{cuts}: {day.date} at {time.strftime('%H:%M', time.gmtime(cut_t + 19800))} IST", flush=True)
    print(f"{cuts} cuts in {round(time.time() - t0)} s")
    out = {}
    for sid in only:
        fs, ft, raw, _ = full[sid]
        n_fill, fb = fills(raw)
        ok = sid not in bad
        print(sid, "look-ahead ok" if ok else f"DIFFERS {bad[sid][:2]}", f"| fills {n_fill} trades, {len(fb)} problems",
              fb[:2] if fb else "")
        out[sid] = {"signals": len(fs), "trades": len(ft), "reasons": dict(Counter(t[6] for t in ft)), "lookahead_ok": ok,
                    "cuts": cuts, "seed": seed, "fill_problems": len(fb), "fills_ok": not fb, "days": span,
                    "pending_at_cut": n_pending[sid],
                    "differs": [list(map(str, x)) for x in bad.get(sid, [])[:3]]}
    (HERE / "results").mkdir(exist_ok=True)
    path = HERE / "results" / (os.getenv("IV_CHECKS_OUT") or ("checks_morning.json" if fixed else "checks.json"))
    prev = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    prev.update(out)
    prev["_meta"] = {"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "chain": span}
    path.write_text(json.dumps(prev, indent=1), encoding="utf-8")
    print("written", path)


if __name__ == "__main__":
    main()
