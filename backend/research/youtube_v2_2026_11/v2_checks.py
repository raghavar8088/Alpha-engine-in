"""Correctness checks of the Version 2 strategies with the 11-channel study's harness (yc_checks): each strategy runs
on recent real data (a smoke run: it must not crash), every market is cut at random minutes and the signals and closed
trades known at the cut must equal the full run's (no look-ahead), and every fill must lie inside its row's range plus
costs. Counts only: nothing here measures performance (the owner asked for no backtests, 29 Nov 2026).

    python -I v2_checks.py [cuts=2] [SID,SID,...]      -> results/checks.json      (index, stock, daily, gold books)
    python -I v2_checks.py opt                         -> results/checks_opt.json  (the NIFTY option books)
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import v2_strategies as VS  # noqa: E402  (registers the records first)

_argv = sys.argv[1:]


def opt_checks() -> None:
    import numpy as np

    import v2_opt as OP
    import yc_run as R
    import ze_opt as O
    days = O.load_days()
    out, t0 = {}, time.time()
    ctx, picks = OP.CONTEXT(days)
    pool = O.pool_of(days, picks)
    fill_bad: list = []
    for sid in OP.SELL_SIDS + OP.BUY_SIDS:
        n_sig = n_tr = 0
        errs = []
        reasons: dict = {}
        for m in pool:
            if not OP._legs_of({"ctx": ctx}, sid, m):
                continue
            try:
                tr, _, S = R.run(sid, "NIFTY_OPT", m, {}, {"ctx": ctx}, None)
            except Exception as exc:  # noqa: BLE001
                errs.append(f"{m.chain_date} {getattr(m, 'contract', '')}: {exc!r}"[:200])
                continue
            n_sig += len(S)
            n_tr += len(tr)
            for t in tr:
                reasons[t.reason] = reasons.get(t.reason, 0) + 1
                # fills: a buy at or above the recorded ask, a sale at or below the bid (mid +- half spread)
                ask_in, bid_in = m.c[t.entry_k] + m.half[t.entry_k], m.c[t.entry_k] - m.half[t.entry_k]
                ask_out, bid_out = m.c[t.exit_k] + m.half[t.exit_k], m.c[t.exit_k] - m.half[t.exit_k]
                bad_in = t.entry < ask_in - 1e-6 if t.side > 0 else t.entry > bid_in + 1e-6
                bad_out = t.exit > bid_out + 1e-6 if t.side > 0 else t.exit < ask_out - 1e-6
                if bad_in or bad_out:
                    fill_bad.append(f"{sid} {m.chain_date} {t.setup} entry {t.entry:.2f} exit {t.exit:.2f}")
        out[sid] = {"days_picked": len(ctx.get(sid, {})), "signals": n_sig, "trades": n_tr, "reasons": reasons,
                    "errors": errs[:5], "fill_problems": len([f for f in fill_bad if f.startswith(sid + " ")])}
        print(sid, out[sid], flush=True)
    # look-ahead: cut the newest session at random minutes; every decision made before the cut must be the same
    rng = np.random.default_rng(7)
    last = days[-1]
    bad = []
    for cut in sorted(rng.integers(30, len(last.t) - 5, 4)):
        d2 = list(days[:-1]) + [O.ChainDay(last.date, last.t[:cut], last.spot[:cut], last.vix[:cut], last.exp,
                                           {k: v[:cut] for k, v in last.q.items()})]
        c2, _ = OP.CONTEXT(d2)
        t_cut = int(last.t[cut - 1])
        for sid in OP.SELL_SIDS + OP.BUY_SIDS:
            full = ctx.get(sid, {}).get(last.date, {})
            part = c2.get(sid, {}).get(last.date, {})
            for key, legs in full.items():
                known = [(lg["t"], lg["t_out"] if lg["t_out"] is not None and lg["t_out"] <= t_cut else None)
                         for lg in legs if lg["t"] <= t_cut]
                got = [(lg["t"], lg["t_out"]) for lg in part.get(key, [])]
                if known != got:
                    bad.append(f"{sid} cut {cut} {key}: full {known} cut {got}")
            for key in part:
                if key not in full:
                    bad.append(f"{sid} cut {cut} {key}: only in the cut run")
    res = {"built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sessions": [days[0].date, days[-1].date],
           "results": out, "lookahead_problems": bad[:40], "lookahead_ok": not bad, "fill_problems": fill_bad[:40], "seconds": round(time.time() - t0)}
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "checks_opt.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("option books: look-ahead", "OK" if not bad else f"{len(bad)} problems", flush=True)
    for b in bad[:10]:
        print("  ", b)


if _argv[:1] == ["opt"]:
    opt_checks()
    sys.exit(0)

sys.argv = [sys.argv[0]] + _argv
import yc_checks as YCK  # noqa: E402

YCK.ONLY = set(_argv[1].split(",")) if len(_argv) > 1 else {s for s in VS.NEW if "NIFTY_OPT" not in VS.YS.STRATEGIES[s].markets}
YCK.HERE = HERE
YCK.DAYS = {"NIFTY": 60, "BANKNIFTY": 45, "XAUUSD": 45, "EURUSD": 5, "GBPUSD": 5, "NAS100": 5, "BTCUSD": 5}

if __name__ == "__main__":
    YCK.main()
