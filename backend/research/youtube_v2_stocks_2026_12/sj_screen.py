"""A screen of the list-J check results for books worth a second look: no or few trades on 40 sessions of 30 stocks
(rules that can never fire, or wrong data), mostly time exits (a stop or target that never works), signals far above
trades (orders that never fill). Counts only: nothing here measures performance.

    python -I sj_screen.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(encoding="utf-8")


def main() -> None:
    res: dict = {}
    for f in sorted((HERE / "results").glob("checks_J*.json")):
        res.update(json.loads(f.read_text(encoding="utf-8")).get("results", {}))
    print("sid       sig   trd stks  exits")
    for sid in sorted(res, key=lambda s: (int(s[1:s.index("-")]), s)):
        r = res[sid]
        rs = r.get("reasons", {})
        n = max(1, r.get("trades", 0))
        mix = " ".join(f"{k}:{round(100 * v / n)}%" for k, v in sorted(rs.items(), key=lambda kv: -kv[1]))
        flag = ""
        if r.get("trades", 0) == 0:
            flag = "  <-- NO TRADES"
        elif r.get("trades", 0) < 5:
            flag = "  <-- few"
        elif rs.get("time", 0) / n > 0.85:
            flag = "  <-- mostly time exits"
        if r.get("signals", 0) > 4 * max(1, r.get("trades", 0)) and r.get("signals", 0) > 50:
            flag += "  <-- signals >> trades"
        print(f"{sid:8s} {r.get('signals', 0):5d} {r.get('trades', 0):5d} {r.get('stocks_with_trades', 0):4d}  {mix}{flag}")


if __name__ == "__main__":
    main()
