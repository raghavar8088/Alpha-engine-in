"""The money layer, on hand-worked trades.   python -I test_ledger.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ledger as L  # noqa: E402


def t(i, mkt, entry, unit, r_net, entry_t, exit_t, date="2026-11-09", side=1, **kw):
    d = {"_id": f"x{i}", "mkt": mkt, "sym": mkt, "side": side, "date": date, "exit_date": kw.pop("exit_date", date), "entry_t": entry_t,
         "exit_t": exit_t, "entry": entry, "exit": kw.pop("exit", entry), "stop": entry - unit, "target": None, "unit": unit, "r_net": r_net,
         "last": entry, "setup": "t", "open": exit_t is None}
    d.update(kw)
    return d


def fields(res, i):
    return res["fields"][f"x{i}"]


ok = True


def check(name, cond, detail=""):
    global ok
    print(("ok  " if cond else "FAIL"), name, detail)
    ok = ok and bool(cond)


# Nifty: 1% of 10L = 10,000. A 50-point stop risks 50 x 65 = 3,250 a lot, so 3 lots. Margin 12% x 25,000 x 65 = 1.95L a lot.
res = L.walk([t(1, "NIFTY", 25000.0, 50.0, 2.0, 1000, 2000)], {}, "2026-11-09")
check("nifty lots from 1% risk", fields(res, 1)["qty"] == 195, fields(res, 1))
check("nifty pnl = qty x r x unit", fields(res, 1)["pnl"] == 195 * 2.0 * 50.0)
check("equity includes it", res["summary"]["equity"] == 1_000_000 + 19500.0)

# A very tight stop would want many lots: the margin caps it at 5 (5 x 1.95L = 9.75L of the 10L).
res = L.walk([t(1, "NIFTY", 25000.0, 2.0, -1.0, 1000, 2000)], {}, "2026-11-09")
check("nifty margin cap", fields(res, 1)["qty"] == 5 * 65, fields(res, 1))

# A 300-point stop: one lot risks 19,500 (1.95%), more than the 1% budget but under the 5% floor: one lot.
res = L.walk([t(1, "NIFTY", 25000.0, 300.0, -1.0, 1000, 2000)], {}, "2026-11-09")
check("one-lot floor", fields(res, 1)["qty"] == 65, fields(res, 1))
# A 900-point unit: one lot risks 58,500 (5.85%). The 5% rule refuses it, but since 29 Nov 2026 the paper account takes
# it anyway at one lot (paper_qty), never as qty: the real-money desks copy qty > 0 only.
res = L.walk([t(1, "NIFTY", 25000.0, 900.0, -1.0, 1000, 2000)], {}, "2026-11-09")
f = fields(res, 1)
check("too wide for one lot: taken on paper at one lot", f["skip"] is None and f["qty"] == 0 and f["paper_qty"] == 65
      and f["over_limit"] == "below one lot", f)
check("its loss counts in the account", res["summary"]["equity"] == 1_000_000 - 65 * 900.0
      and res["summary"]["over_limit"] == {"below one lot": 1} and res["summary"]["skipped"] == {}, res["summary"])

# Two positions at once share the margin; the second finds none free. On paper it is now sized as if it were alone
# (1% risk wants 66 lots, the account's margin allows 4 of Bank Nifty's 2.16L) - as paper_qty, so qty stays 0.
res = L.walk([t(1, "NIFTY", 25000.0, 5.0, 0.0, 1000, 5000), t(2, "BANKNIFTY", 60000.0, 5.0, 0.0, 2000, 6000)], {}, "2026-11-09")
check("margin is shared", fields(res, 1)["qty"] == 5 * 65 and fields(res, 2)["qty"] == 0, (fields(res, 1), fields(res, 2)))
check("the second is taken on paper, sized alone", fields(res, 2)["paper_qty"] == 4 * 30
      and fields(res, 2)["over_limit"] == "below one lot" and fields(res, 2)["skip"] is None, fields(res, 2))

# Equity compounds: a closed win raises the next trade's budget; a position still open does not.
res = L.walk([t(1, "EURUSD", 1.08, 0.002, 5.0, 1000, 2000), t(2, "EURUSD", 1.08, 0.002, 0.0, 3000, 4000)], {"2026-11-09": 88.0}, "2026-11-09")
q1, q2 = fields(res, 1)["qty"], fields(res, 2)["qty"]
check("usd sized through the rate", q1 == 56000.0, q1)            # 10,000 / (0.002 x 88) = 56,818 -> 56,000
check("compounds on closed profit", q2 > q1, (q1, q2))
check("usd pnl in rupees", abs(fields(res, 1)["pnl"] - 56000 * 5 * 0.002 * 88) < 0.01, fields(res, 1))

# An open position is unrealised, and its margin stays held.
res = L.walk([t(1, "XAUUSD", 4000.0, 10.0, 1.0, 1000, None)], {"2026-11-09": 88.0}, "2026-11-09")
s = res["summary"]
check("open position counted as unrealised", s["open"] == 1 and s["closed"] == 0 and s["unrealised"] == s["equity"] - 1_000_000 and s["realised"] == 0, s)
check("position listed", res["positions"][0]["sym"] == "XAUUSD" and res["positions"][0]["pnl"] == s["unrealised"])

# VWAP: Rs 2,500 risk, a value cap of Rs 12.5 lakh (5x intraday leverage since 16 Nov 2026; it was Rs 2.5 lakh at 1x),
# 5% of the signal bar's volume, the study's own charges.
d = t(1, "VWAP", 1000.0, 5.0, None, 1000, 2000, exit=1010.0, slip=0.0005, vol_cap=10000.0, vwap_costs=True)
res = L.walk([d], {}, "2026-11-09")
check("vwap risk sizing", fields(res, 1)["qty"] == 500, fields(res, 1))         # min(risk 500, cap 1,250, margin 5,000, vol 10,000)
qty = 500.0
expected = L.vwap_net(1, qty, 1000.0, 1010.0, 0.0005)
check("vwap net uses the study's costs", abs(fields(res, 1)["pnl"] - round(expected, 2)) < 0.01 and expected < qty * 10, expected)
d = t(1, "VWAP", 1000.0, 5.0, None, 1000, 2000, exit=1010.0, slip=0.0005, vol_cap=7.0, vwap_costs=True)
check("vwap volume cap", fields(L.walk([d], {}, "2026-11-09"), 1)["qty"] == 7)

# The cost formula, by hand: 100 shares long at 1000, out at 1010, no slippage.
bv, sv = 100_000.0, 101_000.0
brok = 20.0 + 20.0
stt, exch, sebi, stamp = 0.00025 * sv, 0.0000297 * (bv + sv), 1e-6 * (bv + sv), 3e-5 * bv
gst = 0.18 * (brok + exch + sebi)
check("vwap_net by hand", abs(L.vwap_net(1, 100, 1000.0, 1010.0, 0.0) - (1000.0 - (brok + stt + exch + sebi + stamp + gst))) < 1e-6)

# NSE daily pool: 10% notional cap in a cash account.
res = L.walk([t(1, "NSED", 500.0, 5.0, 1.0, 1000, 2000)], {}, "2026-11-09")
check("daily stock notional cap", fields(res, 1)["qty"] == 200, fields(res, 1))  # 10,000/5 = 2000, capped at 1L/500 = 200

# 5x intraday leverage on the NSE stock pools (16 Nov 2026): a position may be worth 125% of equity (5 x its 25% slot)
# and blocks 20% of its value; the 0.25% risk rule still sizes it. Stop Rs 1 on a Rs 1,000 share wants 2,500 shares.
import catalog as C  # noqa: E402
check("pools are 5x: margin 20%, value cap 1.25", all(C.MONEY[m].margin == 0.2 and C.MONEY[m].notional_cap == 1.25 for m in ("NSE15", "NSE5", "VWAP")))
check("eligible: the intraday pools only", [m for m in ("NSE15", "NSE5", "VWAP", "NSED", "NIFTY", "BANKNIFTY", "NIFTY_OPT", "NIFTY_D", "BTCUSD")
                                              if C.equity_intraday(m)] == ["NSE15", "NSE5", "VWAP"])
res = L.walk([t(1, "NSE15", 1000.0, 1.0, 1.0, 1000, None)], {}, "2026-11-09")
f, pos, s = fields(res, 1), res["positions"][0], res["summary"]
check("value cap at 5x: 1,250 shares (was 250)", f["qty"] == 1250, f)
check("its value is 5 x the slot and its margin a fifth", pos["value"] == 1_250_000.0 and pos["margin"] == 250_000.0, pos)
check("summary: margin used, exposure, available margin", s["margin_used"] == 250_000.0 and s["exposure"] == 1_250_000.0
      and s["available_margin"] == 750_000.0, s)
check("P&L is the per-unit result on the shares held", f["pnl"] == 1250 * 1.0 * 1.0, f)
# Four such positions use the whole account as margin (exposure 5 x equity); a fifth finds no free margin.
four = [t(i, "NSE15", 1000.0, 1.0, 0.0, 1000 + i, None) for i in range(1, 6)]
s4 = L.walk(four[:4], {}, "2026-11-09")["summary"]
check("four 5x positions: margin = the account, exposure = 5 x it", s4["margin_used"] == 1_000_000.0 and s4["exposure"] == 5_000_000.0
      and s4["available_margin"] == 0.0, s4)
res = L.walk(four, {}, "2026-11-09")
s = res["summary"]
check("the fifth finds no free margin: taken on paper, sized alone", fields(res, 5)["skip"] is None and fields(res, 5)["qty"] == 0
      and fields(res, 5)["paper_qty"] == 1250 and fields(res, 5)["over_limit"] == "below minimum size"
      and s["available_margin"] == -250_000.0, (fields(res, 5), s["available_margin"]))
# A wide stop is still the risk rule's: Rs 10 stop -> 250 shares, as at 1x.
check("wide stop unchanged by leverage", fields(L.walk([t(1, "NSE5", 1000.0, 10.0, 1.0, 1000, 2000)], {}, "x"), 1)["qty"] == 250)

# The real-money guard: a trade taken past the limits is never a qty > 0 trade (what premium_live and the Live Trading
# desk copy), and a normally sized one never carries paper_qty.
every = [f for r in (L.walk([t(1, "NIFTY", 25000.0, 900.0, 1.0, 1000, 2000)], {}, "x"), res) for f in r["fields"].values()]
check("over-limit trades keep qty 0; normal ones no paper_qty", all((f["qty"] == 0) == bool(f["over_limit"]) for f in every if f["skip"] is None)
      and all(f["paper_qty"] is None for f in every if not f["over_limit"]), every)
# Gold on XAUUSD buys whole ounces: a wide stop that wants under one ounce is taken at one ounce.
res = L.walk([t(1, "XAUUSD", 4000.0, 200.0, 1.0, 1000, 2000)], {"2026-11-09": 88.0}, "2026-11-09")
check("below one ounce: one ounce on paper", fields(res, 1)["paper_qty"] == 1.0 and fields(res, 1)["over_limit"] == "below minimum size",
      fields(res, 1))

# Replays agree: the same trades in any order give the same account.
a = [t(1, "NIFTY", 25000.0, 50.0, 1.0, 1000, 2000), t(2, "NIFTY", 25000.0, 50.0, -1.0, 3000, 4000), t(3, "NIFTY", 25000.0, 50.0, 2.0, 5000, 6000)]
check("deterministic", L.walk(a, {}, "x")["summary"] == L.walk(list(reversed(a)), {}, "x")["summary"])

sys.exit(0 if ok else 1)
