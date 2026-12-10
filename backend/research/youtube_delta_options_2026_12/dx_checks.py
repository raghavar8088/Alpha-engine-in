"""Checks of the Delta-options engine and the strategies (run: python -I dx_checks.py [--real DIR] [--only IDS]).

On a synthetic option chain (Black-Scholes prices with a bid/ask spread, Delta's expiry calendar and strike grids;
the numbers mean nothing, only the mechanics are checked):
1. fills: every entry at the ask (bought) / bid (sold) of its fill snapshot; every exit at the bid / ask of its fill
   snapshot or, at expiry, at the intrinsic value against the last spot at or before the settlement;
2. increments: a run cut at random points into pieces, its state dumped to JSON and loaded between them, gives the
   same trades and the same final state as one continuous run;
3. no look-ahead: replacing every snapshot after a time T by a different future changes nothing that was decided or
   finished before T;
4. the rules: a leg stopped / booked by a strategy crossed its level on the snapshot before its fill; intraday books
   are flat after their exit time; every book trades.
With --real DIR (a PREMIUM_DATA_DIR holding optchain_delta/), every book also runs on the recorded quotes.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import Counter
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dx_engine as E          # noqa: E402
import dx_strategies as DS     # noqa: E402

UTC = timezone.utc
T0 = int(datetime(2026, 11, 2, tzinfo=UTC).timestamp())        # a Monday


# ── a synthetic chain ────────────────────────────────────────────────────────────────

def _ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _bs(typ, s, k, tau, vol):
    if tau <= 0:
        return max(s - k, 0.0) if typ == "C" else max(k - s, 0.0), (1.0 if (typ == "C" and s > k) else 0.0)
    v = vol * math.sqrt(tau)
    d1 = (math.log(s / k) + 0.5 * v * v) / v
    d2 = d1 - v
    if typ == "C":
        return s * _ncdf(d1) - k * _ncdf(d2), _ncdf(d1)
    return k * _ncdf(-d2) - s * _ncdf(-d1), _ncdf(d1) - 1


@lru_cache(maxsize=None)
def _code(e):
    d = datetime.fromtimestamp(e, UTC)
    return d.strftime("%d%m%y")


def _expiries(und, t):
    h = E.SETTLE_H[und]
    day0 = datetime.fromtimestamp(t, UTC).replace(hour=h, minute=0, second=0, microsecond=0)
    out = set()
    nd = 3 if und == "BTC" else 2
    d = day0
    while len(out) < nd:
        if d.timestamp() > t:
            out.add(int(d.timestamp()))
        d += timedelta(days=1)
    if und == "BTC":
        for i in range(0, 100):
            d = day0 + timedelta(days=i)
            if d.timestamp() <= t:
                continue
            last_fri = d.weekday() == 4 and (d + timedelta(days=7)).month != d.month
            if (d.weekday() == 4 and i <= 15) or (last_fri and i <= 95):
                out.add(int(d.timestamp()))
    return sorted(out)


def synth(und, days, step_s, seed, vol=None, t0=T0, s0=None, jumps=True):
    """Snapshots every step_s seconds for `days` days."""
    rnd = random.Random(seed)
    vol = vol or (0.55 if und == "BTC" else 0.18)
    s = s0 or (47500.0 if und == "BTC" else 3720.0)
    per = vol * math.sqrt(step_s / (365 * 86400))
    tick = 1.0 if und == "BTC" else 0.05
    out = []
    for i in range(int(days * 86400 / step_s)):
        t = t0 + i * step_s
        s *= math.exp(rnd.gauss(0, per) - 0.5 * per * per)
        if jumps and rnd.random() < 0.002:
            s *= 1 + rnd.choice((-1, 1)) * rnd.uniform(0.01, 0.03)
        rows = []
        for e in _expiries(und, t):
            tau = (e - t) / (365 * 86400)
            dd = (e - t) / 86400
            # the recorder's bands, widened: it also keeps every contract a book holds whatever the band
            # (dx_chain.held_symbols), which a pre-generated chain cannot know
            if und == "BTC":
                step, band = (200, 0.20) if dd <= 1.6 else (500, 0.25) if dd <= 8 else (1000, 0.60)
            else:
                step, band = 10, 0.08
            lo, hi = math.ceil(s * (1 - band) / step) * step, math.floor(s * (1 + band) / step) * step
            for k in range(int(lo), int(hi) + 1, step):
                for typ in "CP":
                    iv = vol * (1 + 0.6 * abs(math.log(k / s)))
                    px, dl = _bs(typ, s, k, tau, iv)
                    px += 3.0 * tick if und == "BTC" else 0.5 * tick    # market makers' minimum quote (Delta's far strikes: $1-5)
                    half = max(0.02 * px, tick)
                    bid = round(px - half, 2) if px - half >= tick else None
                    ask = round(px + half, 2)
                    k_txt = str(int(k)) if float(k).is_integer() else str(k)
                    rows.append([f"{typ}-{und}-{k_txt}-{_code(e)}", bid, ask, 1, 1, round(px, 4), round(iv, 4), round(dl, 4), 1])
        if rnd.random() < 0.01:
            rows = []                                   # a minute with no quotes
        out.append({"t": t, "s": round(s, 3), "q": rows})
    return out


# ── running ──────────────────────────────────────────────────────────────────────────

def engines_for(rec, start_t):
    return [(slot, E.Engine(rec.cls(slot), rec.und, start_t)) for slot in rec.slots]


def run(rec, snaps, start_t, chains=None):
    engs = engines_for(rec, start_t)
    for i, sn in enumerate(snaps):
        ch = chains[i] if chains is not None else None
        for _, e in engs:
            e.step(sn, ch)
    return engs


def run_split(rec, snaps, start_t, cuts):
    engs = engines_for(rec, start_t)
    trades = {slot: [] for slot, _ in engs}
    i0 = 0
    for c in list(cuts) + [len(snaps)]:
        for sn in snaps[i0:c]:
            for _, e in engs:
                e.step(sn)
        new = []
        for slot, e in engs:
            trades[slot] += e.trades
            st = json.loads(json.dumps(e.dump()))
            e2 = E.Engine(rec.cls(slot), rec.und, start_t)
            e2.load(st)
            new.append((slot, e2))
        engs = new
        i0 = c
    for slot, e in engs:
        e.trades = trades[slot]
    return engs


def all_trades(engs):
    return sorted((tr for _, e in engs for tr in e.trades), key=lambda x: (x["entry_t"], json.dumps(x, sort_keys=True)))


def state_of(engs):
    return json.dumps([e.dump() for _, e in engs], sort_keys=True)


# ── checks ───────────────────────────────────────────────────────────────────────────

def check_fills(trades, by_t, und):
    bad = []
    ts = sorted(by_t)
    for tr in trades:
        for x in tr["legs"]:
            ch = by_t.get(x["entry_t"])
            want = ch.ask(x["sym"]) if x["side"] > 0 else ch.bid(x["sym"])
            if want is None or abs(want - x["entry"]) > 1e-9:
                bad.append(("entry", tr["setup"], x))
            if x["exit_t"] is None:
                continue
            if x["why"] == "expiry":
                exp = E.parse(x["sym"])[3]
                before = [t for t in ts if t <= exp and by_t[t].spot is not None]
                spot = by_t[before[-1]].spot
                if abs(E.intrinsic(x["sym"], spot) - x["exit"]) > 1e-9:
                    bad.append(("settle", tr["setup"], x))
            else:
                ch = by_t.get(x["exit_t"])
                want = ch.bid(x["sym"]) if x["side"] > 0 else ch.ask(x["sym"])
                if want is None or abs(want - x["exit"]) > 1e-9:
                    bad.append(("exit", tr["setup"], x))
    return bad


def check_leg_levels(rec, trades, by_t):
    """LegShort books: a leg closed 'stop' / 'target' crossed its level on the snapshot before the fill."""
    cls = rec.cls
    if not issubclass(cls, DS.LegShort):
        return []
    ts = sorted(by_t)
    pos = {t: i for i, t in enumerate(ts)}
    bad = []
    for tr in trades:
        for x in tr["legs"]:
            if x["why"] not in ("stop", "target"):
                continue
            j = pos[x["exit_t"]] - 1                # the decision: the last snapshot before the fill with a price for it
            while j >= 0 and (by_t[ts[j]].spot is None or by_t[ts[j]].mid(x["sym"]) is None):
                j -= 1
            m = by_t[ts[j]].mid(x["sym"]) if j >= 0 else None
            lvl = x["entry"] * (1 + cls.STOP) if x["why"] == "stop" else x["entry"] * (1 - cls.TARGET)
            ok = m is not None and (m >= lvl - 1e-9 if x["why"] == "stop" else m <= lvl + 1e-9)
            if not ok:
                bad.append((x["sym"], x["why"], m, lvl))
    return bad


def check_time_exits(rec, trades):
    """Books with a clock exit hold nothing past it (a minute's fill allowed)."""
    cls = rec.cls
    bad = []
    if issubclass(cls, DS.LegShort):
        for tr in trades:
            d0 = DS.ist_day(tr["entry_t"])
            end = DS.ist_at(d0 + timedelta(days=cls.EXIT[0]), cls.EXIT[1])
            if tr["exit_t"] is not None and tr["exit_t"] > end + 600:
                bad.append((tr["entry_t"], tr["exit_t"], end))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=float, default=36)
    ap.add_argument("--step", type=int, default=300)
    ap.add_argument("--real", help="a PREMIUM_DATA_DIR with optchain_delta/ to smoke-run every book on")
    ap.add_argument("--only", help="comma-separated ids (or id prefixes) to check, e.g. DXB-2,DXB-3,DXG-05")
    a = ap.parse_args()
    only = [x.strip() for x in a.only.split(",")] if a.only else None
    recs = {sid: r for sid, r in DS.STRATEGIES.items() if only is None or any(sid.startswith(o) for o in only)}
    t_start = time.time()
    problems = 0
    data = {}
    for und, seed in (("BTC", 11), ("XAUT", 12)):
        if not any(r.und == und for r in recs.values()):
            continue                                      # no book here: spare the memory (a long --days is large)
        snaps = synth(und, a.days, a.step, seed)
        chains = [E.Chain(s) for s in snaps]
        other = synth(und, a.days, a.step, 999)           # another future, for the look-ahead check
        data[und] = (snaps, chains, {c.t: c for c in chains}, other)
    print(f"synthetic chains: {a.days} days every {a.step}s ({time.time() - t_start:.0f}s)")
    start_t = T0 + 3600
    print(f"{'book':7} {'trades':>6} {'win':>4}  reasons")
    for sid, rec in recs.items():
        snaps, chains, by_t, other = data[rec.und]
        engs = run(rec, snaps, start_t, chains)
        trades = all_trades(engs)
        fin = [tr for tr in trades]
        reasons = Counter(tr["reason"] for tr in fin)
        wins = sum(tr["net"] > 0 for tr in fin)
        notes = Counter()
        for _, e in engs:
            notes.update(e.notes)
        print(f"{sid:7} {len(fin):6} {wins:4}  {dict(reasons)}  notes={dict(notes)}")
        bad = check_fills(trades, by_t, rec.und)
        bad += [("level",) + b for b in check_leg_levels(rec, trades, by_t)]
        bad += [("time",) + b for b in check_time_exits(rec, trades)]
        if not fin:
            bad.append(("no trades",))
        for tr in trades:
            if not (tr["risk"] > 0 and tr["margin"] >= 0):
                bad.append(("risk/margin", tr["risk"], tr["margin"]))
        # increments: 40 random cuts
        rnd = random.Random(hash(sid) % 1000)
        cuts = sorted(rnd.sample(range(1, len(snaps)), 40))
        engs2 = run_split(rec, snaps, start_t, cuts)
        if json.dumps(all_trades(engs2), sort_keys=True) != json.dumps(trades, sort_keys=True):
            bad.append(("split trades differ",))
        if state_of(engs2) != state_of(engs):
            bad.append(("split state differs",))
        # no look-ahead: another future from the middle on
        mid = len(snaps) // 2
        T = snaps[mid]["t"]
        alt = snaps[:mid] + [{"t": o["t"], "s": o["s"] * snaps[mid - 1]["s"] / other[mid - 1]["s"] if o["s"] else None,
                              "q": o["q"]} for o in other[mid:]]
        engs3 = run(rec, alt, start_t)
        before = [json.dumps(tr, sort_keys=True) for tr in trades if tr["exit_t"] is not None and tr["exit_t"] < T]
        before3 = [json.dumps(tr, sort_keys=True) for tr in all_trades(engs3) if tr["exit_t"] is not None and tr["exit_t"] < T]
        if before != before3:
            bad.append(("look-ahead: trades before T changed",))
        if bad:
            problems += len(bad)
            for b in bad[:5]:
                print("   PROBLEM", b)
    if a.real:
        import gzip
        for und in ("BTC", "XAUT"):
            snaps, seen = [], set()
            for p in sorted((Path(a.real) / "optchain_delta" / und).glob("*.jsonl*")):
                with (gzip.open if p.suffix == ".gz" else open)(p, "rt", encoding="utf-8") as fh:
                    for line in fh:
                        sn = json.loads(line)
                        if sn["t"] not in seen:
                            seen.add(sn["t"])
                            snaps.append(sn)
            snaps.sort(key=lambda x: x["t"])
            print(f"recorded {und}: {len(snaps)} snapshots")
            for sid, rec in recs.items():
                if rec.und != und or not snaps:
                    continue
                engs = run(rec, snaps, snaps[0]["t"])
                print(f"   {sid}: open={[e.pos is not None for _, e in engs]} orders={[len(e.orders) for _, e in engs]} "
                      f"trades={sum(len(e.trades) for _, e in engs)} notes={[dict(e.notes) for _, e in engs]}")
    print(f"{problems} problems ({time.time() - t_start:.0f}s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
