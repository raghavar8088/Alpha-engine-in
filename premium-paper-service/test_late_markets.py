"""The "too late" rule for new entries (cycle._fresh_only): an hour for EUR/USD, GBP/USD and the Nasdaq, as before for everyone else.
Run in the paper desk's image: python test_late_markets.py"""
import time
import types

import catalog as C
import cycle as CY

bad = []


class DB:
    def __init__(self, known=()):
        self.premium_trades = types.SimpleNamespace(find=lambda q, p=None: [{"_id": k} for k in known])


def kept(market, minutes, source=C.YC2, known=()):
    a = types.SimpleNamespace(id="T", source=source)
    docs = [{"_id": str(m), "entry_t": time.time() - m * 60} for m in minutes]
    return [int(d["_id"]) for d in CY._fresh_only(DB(known), a, market, docs)]


def check(label, got, want):
    print("PASS" if got == want else "FAIL", label, got)
    if got != want:
        bad.append(label)


AGES = [5, 19, 21, 41, 59, 61, 300]
for m in ("EURUSD", "GBPUSD", "NAS100"):
    check(f"{m}: an entry counts for an hour", kept(m, AGES), [5, 19, 21, 41, 59])
for m in ("XAUUSD", "BTCUSD", "ETHUSD", "AAPL", "NIFTY", "BANKNIFTY"):
    check(f"{m}: twenty minutes, as before", kept(m, AGES), [5, 19])
check("a trade already on record always stays", kept("EURUSD", AGES, known=("300",)), [5, 19, 21, 41, 59, 300])
check("strategies without this rule: everything, as before", kept("EURUSD", AGES, source="BB"), AGES)
raise SystemExit(f"FAILED: {bad}" if bad else print("ALL PASSED"))
