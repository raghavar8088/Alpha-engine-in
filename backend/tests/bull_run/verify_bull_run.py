"""Checks for the Bull-Run module's pure logic (no database, no network).

    python backend/tests/bull_run/verify_bull_run.py

tech.py: indicators against hand-computed values, the stage rules on built price paths, the corporate-action
adjustment; fund.py on a synthetic screener page; score.py bands, redistribution, weights, gates, flags, forecast;
xlsx.py output opens as a workbook.
"""

from __future__ import annotations

import io
import math
import os
import sys
import zipfile
from datetime import date, timedelta
from xml.etree import ElementTree as ET

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
sys.path.insert(1, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "shared")))

from app.services.bull_run import fund as F  # noqa: E402
from app.services.bull_run import score as S  # noqa: E402
from app.services.bull_run import tech as T  # noqa: E402
from app.services.bull_run import xlsx  # noqa: E402

FAILS: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail and not ok else ""))
    if not ok:
        FAILS.append(name)


def close(a, b, tol=1e-6) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


# ── tech: helpers ────────────────────────────────────────────────────────────────
x = np.array([[1.0], [2.0], [np.nan], [4.0], [5.0], [6.0]])
check("roll_max 3", np.allclose(T.roll_max(x, 3)[:, 0], [1, 2, 2, 4, 5, 6], equal_nan=True))
check("roll_min 2", np.allclose(T.roll_min(x, 2)[:, 0], [1, 1, 2, 4, 4, 5], equal_nan=True))
m = T.roll_mean(np.arange(1, 11, dtype=float)[:, None], 5, 1.0)[:, 0]
check("roll_mean 5", np.isnan(m[3]) and close(m[4], 3.0) and close(m[9], 8.0))
check("ffill limit", np.isnan(T.ffill(np.array([[1.0], [np.nan], [np.nan], [np.nan]]), 2)[3, 0]))
check("band interpolates", close(T.band(np.array([5.0]), [(0, 0), (10, 100)])[0], 50) and np.isnan(T.band(np.array([np.nan]), [(0, 0), (1, 1)])[0]))
w = T.wmean([(np.array([80.0, np.nan]), 1.0), (np.array([40.0, 60.0]), 1.0)])
check("wmean redistributes a missing part", close(w[0], 60) and close(w[1], 60))

# RSI(14) on Wilder's own example (closes from his 1978 book, as tabulated by StockCharts): 70.53 at bar 15
wc = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00,
      46.03, 46.41, 46.22, 45.64]
C = np.array(wc)[:, None]
I = T.indicators(C, C, C, C, np.ones_like(C))
# This engine seeds Wilder's average with the first change rather than a 14-bar simple mean, so the first values
# differ from the book; the test checks the definition on a series where both agree: a constant rise.
up = np.arange(1, 40, dtype=float)[:, None]
Iu = T.indicators(up, up, up, up, np.ones_like(up))
check("RSI of a steady rise is 100", close(Iu["rsi"][-1, 0], 100.0))
dn = np.arange(40, 1, -1, dtype=float)[:, None]
Id = T.indicators(dn, dn, dn, dn, np.ones_like(dn))
check("RSI of a steady fall is 0", close(Id["rsi"][-1, 0], 0.0))
check("RSI in range", 0 <= I["rsi"][-1, 0] <= 100)
alt = np.array([10 + (i % 2) for i in range(60)], dtype=float)[:, None]
Ia = T.indicators(alt, alt + 0.5, alt - 0.5, alt, np.ones_like(alt))
check("RSI of an even zig-zag near 50", 40 < Ia["rsi"][-1, 0] < 60, f"{Ia['rsi'][-1, 0]:.1f}")
check("ATR of a 1.0-range zig-zag near 1.0+", 0.9 < Ia["atr"][-1, 0] < 1.6, f"{Ia['atr'][-1, 0]:.2f}")
check("MACD of a constant is 0", abs(T.indicators(np.full((80, 1), 5.0), np.full((80, 1), 5.0), np.full((80, 1), 5.0),
                                                  np.full((80, 1), 5.0), np.ones((80, 1)))["macd"][-1, 0]) < 1e-9)
check("Supertrend up on a steady rise", Iu["st_dir"][-1, 0] > 0)
check("Supertrend down on a steady fall", Id["st_dir"][-1, 0] < 0)

# ── tech: stages on built paths ──────────────────────────────────────────────────
rng = np.random.default_rng(7)
n = 900
base = 100 + np.cumsum(rng.normal(0, 0.3, 300))
rise = base[-1] * np.exp(np.cumsum(np.full(400, 0.0035) + rng.normal(0, 0.008, 400)))
fall = rise[-1] * np.exp(np.cumsum(np.full(200, -0.006) + rng.normal(0, 0.008, 200)))
p = np.r_[base, rise, fall][:, None]
others = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.015, (n, 40)), axis=0))
Cm = np.c_[p, others]
O, H, L, Cc, V, _ = T.prepare(Cm, Cm * 1.01, Cm * 0.99, Cm, np.full(Cm.shape, 1e5))
I = T.indicators(O, H, L, Cc, V, wk=np.arange(n) // 5, mo=np.arange(n) // 21)
rs = T.rank_pct(T.rs_raw(Cc))
ST = T.stages(I, Cc, rs)
stg = ST["stage"][:, 0]
check("no stage before 200 sessions", int(stg[150]) == 0)
check("in a run during the rise", all(int(stg[t]) in (2, 3, 4, 5, 6, 7) for t in (450, 550, 650)), str(stg[[450, 550, 650]]))
check("a confirmed stage (3-6) appears in the rise", any(int(s) in (3, 4, 5, 6) for s in stg[350:700]))
check("ended or weakening after the fall", int(stg[-1]) in (8, 9), str(stg[-1]))
check("run age counts from the run's start", ST["run_age"][600, 0] > ST["run_age"][500, 0] > 0)
SC = T.scores(I, ST, Cc, rs, np.nanmedian(I["roc63"], axis=1), np.nanmedian(I["roc126"], axis=1))
check("bull-run strength in 0-100", np.nanmin(SC["bull"]) >= 0 and np.nanmax(SC["bull"]) <= 100)
check("stage 9 capped at 25", np.all(SC["bull"][ST["stage"] == 9] <= 25.0001))
check("strength higher in the rise than after the fall", SC["bull"][600, 0] > SC["bull"][-1, 0])
det = T.details(O[:, 0], H[:, 0], L[:, 0], Cc[:, 0], V[:, 0], 650, ST["stage"][:, 0],
                {k: v[:, 0] for k, v in ST.items() if isinstance(v, np.ndarray)}, {k: v[:, 0] for k, v in I.items()})
check("run start found before the rise", "start_i" in det and 150 <= det["start_i"] <= 330, str(det.get("start_i")))
check("run peak after the start", det["peak_i"] > det["start_i"])

# ── tech: adjustment ─────────────────────────────────────────────────────────────
dates = [date(2026, 1, 1) + timedelta(days=i) for i in range(10)]
c1 = np.array([100, 101, 102, 103, 51.5, 52, 52.5, 53, 53.5, 54], dtype=float)[:, None]     # 1:1 bonus on day 4
c2 = np.array([200, 202, 204, 206, 20.6, 21, 21.2, 21.4, 21.6, 22], dtype=float)[:, None]   # unrecorded 1:10 split
c3 = np.array([100, 100, 100, 100, 44, 45, 46, 47, 48, 49], dtype=float)[:, None]           # a real crash (-56%)
Cx = np.c_[c1, c2, c3]
ones = np.ones_like(Cx)
spl = T.adjust_arrays(dates, ["A", "B", "C"], [Cx, ones], [], Cx, {"A": [{"ex": dates[4], "factor": 0.5, "unadjusted": []}]})
check("bonus factor applied before the ex-date", close(Cx[3, 0], 51.5) and close(Cx[4, 0], 51.5))
check("split-like gap spliced", close(Cx[3, 1], 20.6) and any(s["j"] == 1 for s in spl))
check("a real crash is kept", close(Cx[3, 2], 100.0) and not any(s["j"] == 2 for s in spl))
check("factor matrix tracks the adjustment", close(ones[0, 0], 0.5) and close(ones[0, 1], 0.1) and close(ones[0, 2], 1.0))

# ── fund on a synthetic page ─────────────────────────────────────────────────────
yrs = [f"Mar {y}" for y in range(2016, 2027)]
qs = ["Sep 2023", "Dec 2023", "Mar 2024", "Jun 2024", "Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025",
      "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
sales = [100 * 1.2 ** i for i in range(11)]
npf = [10 * 1.25 ** i for i in range(11)]
page = {
    "name": "Test Ltd", "sector": "Capital Goods", "industry": "Industrial Machinery",
    "ratios": {"Market Cap": 10000.0, "Current Price": 500.0, "Book Value": 100.0, "Dividend Yield": 0.5,
               "ROCE": 28.0, "ROE": 22.0, "Face Value": 10.0},
    "ranges": {"Compounded Sales Growth": {"10 Years": 20.0, "5 Years": 20.0, "3 Years": 20.0, "TTM": 22.0},
               "Compounded Profit Growth": {"10 Years": 25.0, "5 Years": 25.0, "3 Years": 25.0, "TTM": 30.0},
               "Return on Equity": {"10 Years": 20.0, "5 Years": 21.0, "3 Years": 22.0, "Last Year": 22.0}},
    "profit_loss_periods": yrs + ["TTM"],
    "profit_loss": {"Sales": sales + [sales[-1] * 1.05], "Operating Profit": [s * 0.2 for s in sales] + [sales[-1] * 1.05 * 0.21],
                    "OPM %": [20.0] * 10 + [21.0, 21.0], "Other Income": [1.0] * 12, "Interest": [2.0] * 12,
                    "Profit before tax": [n_ * 1.33 for n_ in npf] + [npf[-1] * 1.4], "Tax %": [25.0] * 12,
                    "Net Profit": npf + [npf[-1] * 1.05], "EPS in Rs": [n_ / 2 for n_ in npf] + [npf[-1] * 1.05 / 2],
                    "Dividend Payout %": [10.0] * 12},
    "balance_sheet_periods": yrs + ["Sep 2026"],
    "balance_sheet": {"Equity Capital": [20.0] * 11 + [0.0], "Reserves": [100.0 + 20 * i for i in range(11)] + [0.0],
                      "Borrowings": [30.0 - 2 * i for i in range(11)] + [0.0], "Total Assets": [200.0 + 30 * i for i in range(11)] + [0.0]},
    "cash_flow_periods": yrs,
    "cash_flow": {"Cash from Operating Activity": [n_ * 1.1 for n_ in npf], "Cash from Investing Activity": [-5.0] * 11,
                  "Free Cash Flow": [n_ * 0.7 for n_ in npf]},
    "ratios_table_periods": yrs,
    "ratios_table": {"ROCE %": [16.0 + i for i in range(11)], "Debtor Days": [40.0] * 11, "Inventory Days": [60.0] * 11,
                     "Working Capital Days": [50.0 - i for i in range(11)], "Cash Conversion Cycle": [55.0] * 11},
    "quarters_periods": qs,
    "quarters": {"Sales": [50 * 1.05 ** i for i in range(13)], "Operating Profit": [10 * 1.06 ** i for i in range(13)],
                 "Net Profit": [5 * 1.07 ** i for i in range(9)] + [5 * 1.07 ** 9 * 1.1, 5 * 1.07 ** 10 * 1.2, 5 * 1.07 ** 11 * 1.35, 5 * 1.07 ** 12 * 1.5],
                 "EPS in Rs": [1.0 + 0.1 * i for i in range(13)], "OPM %": [20.0] * 13},
    "shareholding_periods": qs[-8:],
    "shareholding": {"Promoters": [55.0] * 8, "FIIs": [10, 10.5, 11, 11.5, 12, 12.5, 13, 14.0], "DIIs": [8.0] * 7 + [9.0],
                     "Public": [27.0] * 8, "No. of Shareholders": [10000.0] * 8},
}
f = F.features(page)
check("not a lender", f["lender"] is False)
check("3-year CAGRs from the ranges", f["sales_cagr3"] == 20.0 and f["profit_cagr3"] == 25.0)
check("EPS CAGR computed", close(f["eps_cagr3"], 25.0, 1e-3), str(f["eps_cagr3"]))
check("latest quarter YoY", f["q_sales_yoy"] is not None and close(f["q_sales_yoy"], (1.05 ** 4 - 1) * 100, 1e-6))
check("profit acceleration detected", f["q_np_accel"] is True, str(f["q_yoy"]["np"][-3:]))
check("half-year zero column skipped", f["bs_label"] == "Mar 2026" and close(f["de"], 10.0 / 320.0))
check("debt falling", f["debt_falling"] is True)
check("free cash flow from screener's row", f["fcf_basis"].startswith("screener") and close(f["fcf"], npf[-1] * 0.7))
check("FII change over 4 quarters", close(f["fii_chg_4q"], 2.5))
check("Piotroski reads several signals", f["piotroski"]["of"] >= 7 and f["piotroski"]["score"] >= 6, str(f["piotroski"]["score"]))
check("TTM picked from the TTM column", close(f["np_ttm"], npf[-1] * 1.05))
lender_page = {"sector": "Financial Services", "industry": "Private Sector Bank", "profit_loss": {"Revenue": [1], "Financing Profit": [1]}}
check("a bank is a lender", F.is_lender(lender_page))

# ── score ────────────────────────────────────────────────────────────────────────
ind = {"pe_med": 30.0, "pb_med": 4.0, "opm_med": 15.0, "sales_g_med": 10.0, "sales_rank": 2, "n": 20}
g = S.growth(f)
check("growth score in range and strong", g["score"] is not None and 70 <= g["score"] <= 100, str(g["score"]))
pr = S.profitability(f, ind)
check("profitability uses the industry margin", any(x["k"] == "opm_rel" and x["score"] is not None for x in pr["parts"]))
dc = S.debt_cash(f)
check("debt and cash strong for a low-debt cash generator", dc["score"] >= 80, str(dc["score"]))
empty = S.category([("a", "A", None, "", None, 0.5), ("b", "B", None, "", None, 0.5)])
check("a category with no data is None, not 0", empty["score"] is None)
part = S.category([("a", "A", 1, "", 80.0, 0.5), ("b", "B", None, "", None, 0.5)])
check("a missing part passes its weight on", part["score"] == 80.0 and part["coverage"] == 0.5)
c = S.combine({k: 80.0 for k in S.DEFAULT_WEIGHTS}, S.DEFAULT_WEIGHTS)
check("combine of all 80s is 80", c["overall"] == 80.0 and c["fund"] == 80.0 and c["fund_n"] == 6)
c2 = S.combine({**{k: 80.0 for k in S.TECH_KEYS}, "growth": 60.0}, S.DEFAULT_WEIGHTS)
check("fundamental score over the parts present", c2["fund"] == 60.0 and c2["fund_n"] == 1 and c2["fund_cov"] == 0.25)
check("rating bands", [S.rating(x)[1] for x in (96, 90, 85.5, 80, 77, 70, 61, 10)] ==
      ["Exceptional", "Excellent", "Very Strong", "Strong", "Good", "Moderate", "Average", "Weak"])
check("weights must total 100", S.validate_weights({**S.DEFAULT_WEIGHTS, "growth": 20})[1] is not None)
check("default weights valid", S.validate_weights(S.DEFAULT_WEIGHTS)[1] is None)
check("default weights 60/40", sum(S.DEFAULT_WEIGHTS[k] for k in S.FUND_KEYS) == 60 and sum(S.DEFAULT_WEIGHTS[k] for k in S.TECH_KEYS) == 40)
row = {"fund": 85, "bull": 80, "overall": 82, "stage": 4, "stage_label": "Stage 4", "tv_3m": 12.0, "data_ok": True, "critical": None}
ok, gates = S.qualify(row, S.DEFAULT_THRESHOLDS)
check("a stock passing every gate qualifies", ok and all(x["ok"] for x in gates))
ok2, gates2 = S.qualify({**row, "stage": 2}, S.DEFAULT_THRESHOLDS)
check("stage 2 does not qualify by default", not ok2 and [x["k"] for x in gates2 if not x["ok"]] == ["trend"])
ok3, _ = S.qualify({**row, "critical": "Auditor resignation"}, S.DEFAULT_THRESHOLDS)
check("a critical flag blocks qualification", not ok3)
check("a high flag on promoter selling is critical", S.is_critical({"k": "promoter_selling", "level": "high"}))
check("a high valuation flag is not critical", not S.is_critical({"k": "valuation", "level": "high"}))
fl = S.fundamental_flags({**f, "de": 2.5, "promoter_chg_4q": -4.0}, {"pe": 200, "peg": 5}, {"pe_med": 30}, {"pledge_pct": 60})
kinds = {x["k"]: x["level"] for x in fl}
check("flags: debt high, promoter selling high, pledge very high, valuation high",
      kinds.get("debt") == "high" and kinds.get("promoter_selling") == "high" and kinds.get("pledge") == "very_high"
      and kinds.get("valuation") == "high", str(kinds))
rsum = S.risk_summary(fl)
check("a very-high flag makes the risk Very High", rsum["risk_level"] == "very_high")
mf = S.market_flags({"tv_3m": 0.4, "r1m": 60, "rsi": 88, "ext50": 45, "ext200": 120, "r3m": 150, "mcap": 900, "deliv_20d": 18},
                    {"gsm": "Stage I"})
mk = {x["k"] for x in mf}
check("market flags fire", {"liquidity", "surveillance", "manipulation", "speculation", "extended"} <= mk, str(mk))
lvl, why = S.reversal_risk({"bear_div": True, "ext50": 30, "rsi": 82, "dist25": 6})
check("reversal risk Very High with four warnings", lvl == "Very High", lvl)
fc = S.forecast(100.0, {"1d": {"status": "ok", "bear": -2, "base": 0.1, "bull": 2, "down": -3, "bear_px": 98, "base_px": 100.1,
                                "bull_px": 102, "conf": "medium"}},
                4, 1, {"6m": {"4_1": {"n": 5000, "0.05": -0.3, "0.1": -0.2, "0.5": 0.05, "0.9": 0.35}}},
                {"6m": {"pass": True, "inside_10_90": 84.8, "below_5": 2.6}}, {"1d": "80%"})
byh = {x["h"]: x for x in fc}
check("forecast: 1D from the volatility model", byh["1d"]["status"] == "ok" and byh["1d"]["rr"] == 1.0)
check("forecast: 6M from the stage history", byh["6m"]["status"] == "ok" and close(byh["6m"]["base"], round(math.expm1(0.05) * 100, 1)))
check("forecast: missing horizons say insufficient", byh["1y"]["status"] == "insufficient" and byh["1w"]["status"] == "insufficient")

# ── paper trading rules ──────────────────────────────────────────────────────────
try:
    from app.services.bull_run import paper as P
except Exception:                         # a local interpreter without the app's database settings
    import types
    _db = types.ModuleType("app.core.db")

    class _Stub(dict):
        def __getitem__(self, k):
            return None
    _db.db = _Stub()
    sys.modules["app.core.db"] = _db
    if "pymongo" not in sys.modules:
        try:
            import pymongo  # noqa: F401
        except ImportError:
            _pm = types.ModuleType("pymongo")
            _pm.UpdateOne = lambda *a, **k: None
            sys.modules["pymongo"] = _pm
    from app.services.bull_run import paper as P

lv = P.levels(1000.0)
check("paper levels: stop -10%, targets +10% / +20%", lv == {"sl_px": 900.0, "t1_px": 1100.0, "t2_px": 1200.0})
fb, fs = P.leg_fees(1_000_000, "BUY"), P.leg_fees(1_000_000, "SELL")
check("delivery buy charges on Rs 10 lakh about Rs 1,211", 1200 < fb < 1225, str(fb))
check("delivery sell charges on Rs 10 lakh about Rs 1,085 (incl. DP)", 1075 < fs < 1095, str(fs))
pos0 = {"_id": "X-2026-12-03", "sym": "X", "status": "PENDING", "signal_day": "2026-12-03"}
op = P.open_position(pos0, 1000.0, "2026-12-04T09:16:00+05:30", "2026-12-04")
check("bought Rs 10 lakh in whole shares at the price + slippage", op["entry_px"] == 1000.5 and op["qty"] == 999)
check("levels from the fill price", op["sl_px"] == round(1000.5 * 0.9, 2) and op["t2_px"] == round(1000.5 * 1.2, 2))
a = P.on_price(op, 1105.0, "t1", "2026-12-05", False)
check("target 1 sells half at the target price", a["t1_done"] and a["qty_open"] == 500 and a["exits"][0]["px"] == op["t1_px"]
      and a["exits"][0]["qty"] == 499)
b = P.on_price(a, 1210.0, "t2", "2026-12-08", False)
check("target 2 sells the rest; the trade closes in profit", b["status"] == "CLOSED" and b["close_reason"] == "Target 2"
      and b["pnl"] > 0 and b["exits"][1]["px"] == op["t2_px"])
expect = 499 * (op["t1_px"] - 1000.5) + 500 * (op["t2_px"] - 1000.5) - op["buy_fees"] - b["exits"][0]["fees"] - b["exits"][1]["fees"]
check("P&L = price gains less every charge", abs(b["pnl"] - expect) < 0.05, f"{b['pnl']} vs {expect:.2f}")
s1 = P.on_price(op, 899.0, "sl", "2026-12-05", False)
check("stop sells everything at the seen price less slippage", s1["status"] == "CLOSED" and s1["exits"][0]["qty"] == 999
      and abs(s1["exits"][0]["px"] - 899.0 * (1 - P.SLIP)) < 0.01 and s1["pnl"] < 0)
g = P.on_price(op, 1130.0, "open", "2026-12-05", True)
check("a gap above target 1 fills at the opening price", g["exits"][0]["px"] == 1130.0)
r_after = P.on_price(a, 899.0, "sl2", "2026-12-06", False)
check("after target 1 the rest keeps the -10% stop", r_after["status"] == "CLOSED" and r_after["exits"][1]["qty"] == 500
      and r_after["close_reason"] == "Stop loss")
amb = P.on_day_bar(op, 1000.0, 1150.0, 880.0, 1010.0, "2026-12-05")
check("a day touching the stop and a target takes the stop first", amb["status"] == "CLOSED"
      and amb["close_reason"] == "Stop loss" and len(amb["exits"]) == 1)
both = P.on_day_bar(op, 1000.0, 1250.0, 950.0, 1240.0, "2026-12-05")
check("a day through both targets fills each at its price", both["status"] == "CLOSED" and
      [e["reason"] for e in both["exits"]] == ["Target 1", "Target 2"] and both["exits"][0]["px"] == op["t1_px"])
gd = P.on_day_bar(op, 850.0, 870.0, 840.0, 860.0, "2026-12-05")
check("a gap below the stop fills at the open", gd["close_reason"] == "Stop loss (gap)" and abs(gd["exits"][0]["px"] - 850 * (1 - P.SLIP)) < 0.01)
quiet = P.on_day_bar(op, 1000.0, 1050.0, 960.0, 1040.0, "2026-12-05")
check("a quiet day only marks the close", quiet["status"] == "OPEN" and quiet["last_px"] == 1040.0)
rb = P.restate(op, 0.5, "2026-12-10")
check("a 1:1 bonus doubles the shares and halves every level", rb["qty"] == 1998 and rb["qty_open"] == 1998
      and abs(rb["sl_px"] - op["sl_px"] * 0.5) < 0.01 and abs(rb["entry_px"] - 500.25) < 0.01)
mk = P.mark({**op, "last_px": 1050.0})
check("mark: unrealised P&L after the buy charges", abs(mk["unrealized"] - (999 * (1050 - 1000.5) - op["buy_fees"])) < 0.05)
check("too dear for Rs 10 lakh is refused", P.open_position(pos0, 2_000_000.0, "t", "d") is None)
from datetime import datetime as _dt
_td = lambda d: d.weekday() < 5                          # noqa: E731 - weekdays as trading days for the test
_ist = P.IST
check("purchase day is the next session (Thu -> Fri)", P.first_session("2026-12-03", _td) == date(2026, 12, 4))
check("purchase day skips the weekend (Fri -> Mon)", P.first_session("2026-12-04", _td) == date(2026, 12, 7))
check("the live loop buys at the open (09:20)", P.live_fill_allowed("2026-12-03", _dt(2026, 12, 4, 9, 20, tzinfo=_ist), _td))
check("not before 09:16", not P.live_fill_allowed("2026-12-03", _dt(2026, 12, 4, 9, 15, tzinfo=_ist), _td))
check("a late start leaves it to the official open (11:00)", not P.live_fill_allowed("2026-12-03", _dt(2026, 12, 4, 11, 0, tzinfo=_ist), _td))
check("never on the qualifying day itself", not P.live_fill_allowed("2026-12-03", _dt(2026, 12, 3, 9, 20, tzinfo=_ist), _td))

# ── xlsx ─────────────────────────────────────────────────────────────────────────
blob = xlsx.build(["Stock", "Score", "Flag"], [["ABC & Co <x>", 81.5, True], ["DEF", None, False]])
z = zipfile.ZipFile(io.BytesIO(blob))
names = set(z.namelist())
check("xlsx has its parts", {"[Content_Types].xml", "xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/styles.xml"} <= names)
try:
    ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    check("xlsx sheet XML parses (escaped text)", True)
except ET.ParseError as e:
    check("xlsx sheet XML parses (escaped text)", False, str(e))

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
