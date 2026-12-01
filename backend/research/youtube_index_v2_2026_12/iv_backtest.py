"""Backtest of the Version 2 option books on the app's recorded NIFTY option chain (every recorded session: real best bid
and ask each minute; buys at the ask, sales at the bid, NSE option costs and one tick of slippage per side). Each
strategy is replayed exactly as the paper desk will run it - the same engine, the same contract choice, at most two
contracts open (the desk's take_slots) - and its trades are sized and accounted by the desk's own ledger (ledger.walk:
Rs 10 lakh, 1% of equity at risk a trade, whole lots of 65, the premium paid in full). Writes results/backtest.json.

This is a short sample: the recorder started on 5 Oct 2026, so a handful of weeks, one market regime, no out-of-sample
split. It shows how the coded rules behaved on real premiums, not that any of them has an edge.

    python -I iv_backtest.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("ZE_OPTCHAIN_DIR", "D:/intraday_ai_data/optchain_iv2")
DESK = HERE.parents[2] / "premium-paper-service"

import iv_strategies as IS  # noqa: E402
import iv_opt as OP  # noqa: E402
import yc_run as R  # noqa: E402
import ze_opt as O  # noqa: E402

sys.path.insert(0, str(DESK))
import ledger as L  # noqa: E402   (the desk's sizing and accounting, a pure function of the trades)


def docs_of(sid, market, m, trades):
    out = []
    for t in trades:
        entry_t = int(m.t[t.entry_k])
        out.append({"_id": f"{sid}|{market}|{m.name}|{entry_t}|{t.side}", "acct": sid, "book": f"{sid}|{market}", "mkt": market,
                    "sym": m.name, "setup": t.setup, "side": int(t.side), "date": t.date, "entry_t": entry_t,
                    "exit_t": int(m.t[t.exit_k]), "exit_date": str(m.date[m.day[t.exit_k]]), "entry": float(t.entry),
                    "stop": float(t.stop), "target": None if t.target is None else float(t.target), "exit": float(t.exit),
                    "reason": t.reason, "unit": float(t.risk), "r_net": float(t.r_net), "r_gross": float(t.r_gross),
                    "cost_r": float(t.cost_r), "open": False, "last": float(m.c[-1]), "rank": None})
    return out


def take_slots(docs, max_open):
    docs = sorted(docs, key=lambda d: (d["entry_t"], d["sym"]))
    taken, busy = [], []
    for d in docs:
        busy = [x for x in busy if x >= d["entry_t"]]
        if len(busy) < max_open:
            taken.append(d)
            busy.append(d["exit_t"])
    return taken


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    days = O.load_days()
    ctx, picks = OP.CONTEXT(days)
    pool = O.pool_of(days, picks)
    span = {"first": days[0].date, "last": days[-1].date, "sessions": len(days)}
    print(f"{len(days)} sessions {days[0].date} .. {days[-1].date}, {len(pool)} contract-days ({time.time() - t0:.1f} s)")
    out = {"_meta": {"built": datetime.now(timezone.utc).isoformat(timespec="seconds"), "chain": span,
                     "sizing": "desk ledger.walk: Rs 10 lakh, 1% risk a trade, whole lots of 65, premium paid in full, at most 2 open",
                     "costs": "recorded ask in, recorded bid out, NSE option charges, one tick of slippage per side"}}
    for sid in IS.NEW:
        docs = []
        for m in pool:
            tr, _rej, _S = R.run(sid, "NIFTY_OPT", m, {}, {"ctx": ctx}, None)
            docs += docs_of(sid, "NIFTY_OPT", m, tr)
        docs = take_slots(docs, 2)
        res = L.walk(docs, {}, days[-1].date)
        s = res["summary"]
        by_day = defaultdict(float)
        for d in docs:
            f = res["fields"][d["_id"]]
            by_day[d["exit_date"]] += f["pnl"]
        green = sum(1 for v in by_day.values() if v > 0)
        net = round(s["equity"] - s["capital"], 2)
        out[sid] = {"trades": s["closed"], "wins": s["wins"], "win_rate": s["win_rate"], "net": net,
                    "return_pct": s["return_pct"], "profit_factor": s["profit_factor"], "max_dd_pct": s["max_dd_pct"],
                    "days_traded": len(by_day), "green_days": green, "skipped": s["skipped"], "over_limit": s["over_limit"],
                    "curve": res["curve"], "by_reason": {r: sum(1 for d in docs if d["reason"] == r) for r in {d["reason"] for d in docs}}}
        print(f"{sid}: {s['closed']} trades, win rate {s['win_rate']}%, net Rs {net:,.0f} ({s['return_pct']}%), "
              f"PF {s['profit_factor']}, max DD {s['max_dd_pct']}%, green days {green}/{len(by_day)}")
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "backtest.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("written results/backtest.json")


if __name__ == "__main__":
    main()
