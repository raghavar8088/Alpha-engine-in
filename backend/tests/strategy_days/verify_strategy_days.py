"""Every leaderboard's Daily performance (services/strategy_days.py): the pure parts.

Run:  python backend/tests/strategy_days/verify_strategy_days.py

Pure - no Mongo, no network. What is tested:
- every Rank board with a trade record is served, plus the Tournament; backtest boards are not;
- params: only the ones a board takes, and only safe strings; ids the same;
- a board's OPEN trades: the same filter with status OPEN, none for a board that stores only closed trades;
- the first-set-field expression nests two-argument $ifNull in the order given;
- sides, epoch times and a Python-computed board's days (net, trades, winners, largest position) per strategy.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.services import strategy_days as sd  # noqa: E402
from app.services.strategy_rank_desks import BACKTESTS, DESKS, PY_TRADES  # noqa: E402

failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    failures += 0 if ok else 1


check("every trade-record Rank board is served", all(sd.known(b) for b in DESKS) and all(sd.known(b) for b in PY_TRADES))
check("the Tournament is served", sd.known("tournament"))
check("no backtest board is served", not any(sd.known(b) for b in BACKTESTS), str([b for b in BACKTESTS if sd.known(b)]))
check("an unknown board is not served", not sd.known("no-such-board"))
check("Long-Horizon reads its closed trades", sd.BOARDS["long-horizon"].coll == "long_horizon_trades"
      and sd.BOARDS["long-horizon"].pnl == "net_pnl" and sd.open_match(sd.BOARDS["long-horizon"].match) is None)

check("params: only the board's own", sd.clean_params("gold", {"venue": "delta", "book": "x"}) == {"venue": "delta"})
check("params: empty dropped", sd.clean_params("top10-books", {"desk": "gold", "book": ""}) == {"desk": "gold"})
try:
    sd.clean_params("gold", {"venue": "delta'; drop"})
    check("params: unsafe refused", False)
except ValueError:
    check("params: unsafe refused", True)
check("ids: plain ids pass", sd.safe_id("UP-03|NSE15") and sd.safe_id("XAUTUSD-atr_thrust-4h") and sd.safe_id("ema:1m"))
check("ids: odd ones refused", not sd.safe_id("") and not sd.safe_id("a" * 65) and not sd.safe_id("$where"))

check("open: CLOSED board", sd.open_match({"status": "CLOSED", "book": "b"}) == {"status": "OPEN", "book": "b"})
check("open: not-OPEN board", sd.open_match({"engine": "v2", "status": {"$ne": "OPEN"}}) == {"engine": "v2", "status": "OPEN"})
check("open: closed-only store", sd.open_match({}) is None)

check("first field: one", sd._first("a") == "$a")
check("first field: nested in order", sd._first("a", "b", "c") == {"$ifNull": ["$a", {"$ifNull": ["$b", "$c"]}]})

check("side: BUY/LONG long", sd.side_of("BUY") == 1 and sd.side_of("long") == 1 and sd.side_of(None) == 1)
check("side: SELL/SHORT short", sd.side_of("SELL") == -1 and sd.side_of("Short") == -1 and sd.side_of(-1) == -1)
check("side: a selling desk sells", sd.side_of("BUY", selling=True) == -1)

t = datetime(2026, 12, 4, 9, 30, tzinfo=timezone.utc)
check("epoch: aware datetime", sd.epoch(t) == t.timestamp())
check("epoch: naive is UTC", sd.epoch(datetime(2026, 12, 4, 9, 30)) == t.timestamp())
check("epoch: ISO string", sd.epoch("2026-12-04T09:30:00+00:00") == t.timestamp())
check("epoch: ms number", sd.epoch(t.timestamp() * 1000) == t.timestamp())
check("epoch: junk", sd.epoch("not a date") is None)

per = sd.group_items([
    {"key": "A", "pnl": 100.0, "day": "2026-12-01", "deployed": 5000},
    {"key": "A", "pnl": -40.0, "day": "2026-12-01", "deployed": 8000},
    {"key": "A", "pnl": -10.0, "day": "2026-12-02T10:00", "deployed": 2000},
    {"key": "B", "pnl": 5.0, "day": "", "deployed": 1},          # no day: not counted
    {"key": None, "pnl": 5.0, "day": "2026-12-01"},              # no strategy: not counted
])
shaped = sd._shape(per, {"A": (1, 12.5), "C": (2, -3.0)})
check("days: net, trades, winners per day, oldest first",
      shaped["A"]["days"] == [["2026-12-01", 60.0, 2, 1], ["2026-12-02", -10.0, 1, 0]], str(shaped["A"]["days"]))
check("days: largest single position", shaped["A"]["capital"] == 8000.0)
check("days: open trades carried", shaped["A"]["open"] == 1 and shaped["A"]["open_pnl"] == 12.5)
check("days: a strategy only open now is listed", shaped["C"] == {"days": [], "capital": None, "open": 2, "open_pnl": -3.0})
check("days: no day, no strategy", "B" not in shaped)

print("\n" + ("ALL PASS" if not failures else f"{failures} FAILED"))
sys.exit(1 if failures else 0)
