"""Correctness checks of the list-J strategies (Version 2 batch 2), with the 11-channel study's harness pieces
(yc_checks: signal and trade keys, the fill check, the cut universe). Counts only: nothing here measures performance (the
owner asked for no backtests).

1. Smoke run: every strategy runs on recent real data (the local 5-minute store: the POOL most liquid stocks over the last
   DAYS sessions, NIFTY / BANKNIFTY minutes, NSE daily bars) and must not crash; signal and trade counts and exit
   reasons are reported.
2. Fills: every trade's fills lie inside its rows' price range plus the spread and slippage the engine charges.
3. Look-ahead: the data are cut at random minutes and at fixed morning minutes of the last sessions (09:22 ... 11:12,
   where the stock-selection rules act), the pool contexts (sj_lib.contexts) are rebuilt from the cut data, and every
   signal and closed trade known before the cut must equal the full run's, field by field.

    python -I sj_checks.py [cuts=3] [SID,SID,...] [--morning N] [--out results/checks_G2.json]
        -> results/checks.json (or --out), merged by strategy id
"""

from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import sg_strategies as SS  # noqa: E402  (registers the records first)
import sj_lib as SJL  # noqa: E402

import numpy as np  # noqa: E402

import yc_checks as YCK  # noqa: E402
import yc_markets as MK  # noqa: E402
import yc_run as R  # noqa: E402
from yc_strategies import STRATEGIES  # noqa: E402

_flags: dict = {}
args: list = []
_it = iter(sys.argv[1:])
for _a in _it:
    if _a.startswith("--"):
        _flags[_a] = next(_it, "")
    else:
        args.append(_a)
CUTS = int(args[0]) if args and args[0].isdigit() else 3
ONLY = set(args[1].split(",")) if len(args) > 1 else None
MORNING_DAYS = int(_flags.get("--morning") or 2)
OUT = HERE / (_flags.get("--out") or "results/checks.json")
POOL, DAYS = 30, 40
T = SJL.T
MORNING = (T(9, 22), T(9, 27), T(9, 33), T(9, 48), T(10, 7), T(10, 32), T(11, 12), T(13, 3))


def load_base() -> dict:
    t0 = time.time()
    base = {nm: MK.window(nm, DAYS) for nm in ("NIFTY", "BANKNIFTY")}
    have = {p.stem for p in Path("D:/intraday_ai_data/intraday/5m").glob("*.ibar")}
    nsed = [m for m in MK.nsed() if m.name in have and hasattr(m, "value")]
    nsed.sort(key=lambda m: (-float(np.nansum(np.asarray(m.value, float)[-20:])), m.name))   # the most traded first
    syms = [m.name for m in nsed][:POOL]
    base["NSED"] = [m for m in nsed if m.name in set(syms)]
    pool = MK.nse_pool(syms, DAYS)
    base["NSE5"] = base["NSE15"] = pool
    print("data loaded in", round(time.time() - t0, 1), "s; pool", len(syms), "stocks:", " ".join(syms), flush=True)
    return base


class U(YCK.Universe):
    """A cut universe whose pool contexts are rebuilt from its own (cut) data, once per universe."""

    def ctx(self, needs: set) -> dict:
        key = ("sjctx", tuple(sorted(needs)))
        if key not in self.cache:
            pool = self.market("NSE5") if "sj_morning" in needs else None
            nifty = self.market("NIFTY") if "sj_nifty" in needs else None
            cx = SJL.contexts(needs, pool=pool, nifty=nifty)
            other = needs - {"sj_morning", "sj_nifty"}
            if other:
                cx.update(R.contexts(other, nifty=self.market("NIFTY"), pool=pool))
            self.cache[key] = cx
        return self.cache[key]


def run_strategy(sid: str, Uv: U) -> dict:
    st = STRATEGIES[sid]
    out = {}
    for market in st.markets:
        ms = Uv.market(market)
        if ms is None:
            continue
        cx = Uv.ctx(set(st.needs)) if st.needs else {}
        p = {"ctx": cx} if cx else {}
        for m in (ms if isinstance(ms, list) else [ms]):
            cache = Uv.cache.setdefault((market, m.name), {})
            tr, _, S = R.run(sid, market, m, cache, p, None)
            out[f"{market}|{m.name}"] = ({YCK.sig_key(s) for s in S}, tr, m)
    return out


def main():
    base = load_base()
    rng = np.random.default_rng(23)
    sids = [s for s in SS.NEW if ONLY is None or s in ONLY]
    full = U(base, None)
    ref = base["NSE5"][0]
    lo = len(ref.t) // 3
    cut_times = {"NSE5": [int(ref.t[i]) for i in rng.integers(lo, len(ref.t) - 5, CUTS)]}
    # morning cuts: the fixed minutes on each of the last MORNING_DAYS sessions (IST minute -> UTC seconds of that row)
    for d in range(ref.n_days - MORNING_DAYS, ref.n_days):
        a = int(ref.d0[d])
        if int(ref.ist[a]) != SJL.NSE_OPEN:
            continue
        for mi in MORNING:                                  # the session's 09:15 row start + the minutes since 09:15
            cut_times["NSE5"].append(int(ref.t[a]) + 60 * (mi - SJL.NSE_OPEN))
    for nm in ("NIFTY", "BANKNIFTY"):
        t = base[nm].t
        cut_times[nm] = [int(t[i]) for i in rng.integers(len(t) // 3, len(t) - 5, CUTS)]
    nsed_ref = base["NSED"][0]
    cut_times["NSED"] = [int(nsed_ref.t[i]) for i in rng.integers(len(nsed_ref.t) // 2, len(nsed_ref.t) - 2, CUTS)]
    prev = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    results, problems = dict(prev.get("results", {})), dict(prev.get("problems", {}))
    cut_univ: dict = {}
    t_all = time.time()
    for sid in sids:
        st = STRATEGIES[sid]
        t1 = time.time()
        problems.pop(sid, None)
        try:
            F = run_strategy(sid, full)
        except Exception as exc:  # noqa: BLE001
            import traceback
            results[sid] = {"error": repr(exc)}
            problems[sid] = {"error": traceback.format_exc()[-1500:]}
            print(sid, "ERROR", repr(exc), flush=True)
            continue
        smoke = {"signals": sum(len(v[0]) for v in F.values()), "trades": sum(len(v[1]) for v in F.values()),
                 "reasons": dict(Counter(t.reason for v in F.values() for t in v[1])),
                 "stocks_with_trades": sum(1 for v in F.values() if v[1])}
        bad, worse = [], 0
        for key, (_, tr, m) in F.items():
            for t in tr:
                msgs, w = YCK.fill_ok(m, t)
                worse += w
                bad += [f"{key} {t.setup} {msg}" for msg in msgs]
        smoke["conservative_fills"] = worse
        look, diffs, n_cuts = True, [], 0
        for market in st.markets:
            fam = "NSE5" if market in ("NSE5", "NSE15") else market
            for ci, tc in enumerate(cut_times.get(fam, [])):
                ck = (fam, ci)
                if ck not in cut_univ:
                    cut_univ[ck] = U(base, tc)
                try:
                    P = run_strategy(sid, cut_univ[ck])
                except Exception as exc:  # noqa: BLE001
                    look = False
                    diffs.append(f"cut {ci}: {exc!r}")
                    continue
                n_cuts += 1
                for key, (fs, ftr, fm) in F.items():
                    if not key.startswith(market + "|"):
                        continue
                    ps, ptr, pm = P.get(key, (set(), [], None))
                    if pm is None:
                        continue
                    cut_row = len(pm.t) - 1
                    ks = {x for x in fs if x[0] < cut_row - 1}
                    kp = {x for x in ps if x[0] < cut_row - 1}
                    kt = {YCK.trade_key(t) for t in ftr if t.exit_k < cut_row - 1}
                    kq = {YCK.trade_key(t) for t in ptr if t.exit_k < cut_row - 1}
                    if ks != kp:
                        look = False
                        diffs.append(f"{key} cut {ci} signals: " + "; ".join(map(str, sorted(ks ^ kp, key=str)[:2])))
                    if kt != kq:
                        look = False
                        diffs.append(f"{key} cut {ci} trades: " + "; ".join(map(str, sorted(kt ^ kq, key=str)[:2])))
        results[sid] = {**smoke, "lookahead_ok": look, "cuts": n_cuts, "fill_problems": len(bad),
                        "seconds": round(time.time() - t1, 1)}
        if diffs or bad:
            problems[sid] = {"lookahead": diffs[:6], "fills": bad[:6]}
        print(f"{sid:7s} signals {smoke['signals']:6d} trades {smoke['trades']:5d} on {smoke['stocks_with_trades']:3d} "
              f"look-ahead {'ok' if look else 'DIFFERS'} ({n_cuts} cuts)  fills {'ok' if not bad else len(bad)}  "
              f"{results[sid]['seconds']}s", flush=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                                             "pool": POOL, "days": DAYS, "results": results,
                                                             "problems": problems}, indent=1, default=str), encoding="utf-8")
    failed = [s for s in sids if results.get(s, {}).get("error") or not results.get(s, {}).get("lookahead_ok")
              or results.get(s, {}).get("fill_problems")]
    print("strategies", len(sids), "failed", failed, "in", round(time.time() - t_all), "s")


if __name__ == "__main__":
    main()
