"""Verification for News-Based Intraday Trading (PAPER ONLY): no network, no shared database.

    python backend/tests/news_intraday/verify_news_intraday.py

- The module's own database is in memory (mongomock-motor through `store.use`).
- MONGO_URL points at a closed port, so an accidental read of a shared database fails fast
  instead of touching real data.
- Every market-data call is replaced by a deterministic fake on a simulated clock.
- Angel's order method is replaced by a trap: the run fails if anything reaches it.

Covered: classification and scores, the eight strategies' gates, sizing and risk limits, fills
(depth walk, slippage once, stop-first), the ledger (unique entry identity, compare-and-set
closes, derived balances), the news pipeline (duplicates, candidates), the engine end to end
(scan -> fresh-quote fill -> stop -> square-off -> failed exit -> reconciliation), Main
Control draining, analytics separation, the API routes, and a static check that the package has
no order-placing code.
"""
from __future__ import annotations

import asyncio
import copy
import importlib
import json
import os
import re
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="nit_"))
os.environ["MONGO_URL"] = "mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=200"
os.environ["FACTORY_MONGO_URL"] = ""
os.environ["INTRADAY_DATA_DIR"] = str(TMP)
os.environ["ANGEL_STREAM_ENABLED"] = "0"
os.environ["ANTHROPIC_API_KEY"] = ""

# load the real motor (through mongomock_motor) before the harness, so the harness does not stub it
importlib.import_module("mongomock_motor")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gold_desk"))
from _harness import check, finish, section  # noqa: E402

from mongomock_motor import AsyncMongoMockClient  # noqa: E402

from app.services import market_calendar as MC  # noqa: E402
from app.services.angel_client import angel_client  # noqa: E402
from app.services.intraday_fills import scan_exit  # noqa: E402
from app.services.news_intraday import (analytics, classify, collector, config, data, engine, execution,  # noqa: E402
                                        indicators, ledger, market, newsflow, risk, scoring, store, strategies)
from app.services.news_intraday import settings as NS  # noqa: E402

UTC = timezone.utc
IST = config.IST
BACKEND = Path(__file__).resolve().parents[2]
PKG = BACKEND / "app" / "services" / "news_intraday"
ROUTE = BACKEND / "app" / "api" / "routes" / "news_intraday.py"

# ── no order may ever leave: a trap on the broker client's order method ──────────────
ORDER_CALLS: list = []


async def _trap(*a, **k):
    ORDER_CALLS.append((a, k))
    raise AssertionError("News-Based Intraday Trading reached the broker's order method")


angel_client.place_order = _trap

# ── the in-memory database ───────────────────────────────────────────────────────────
DB = AsyncMongoMockClient(tz_aware=True)["verify_news_intraday"]
store.use(DB)
# Main Control reads its switches from the shared database; here they live in the mock
from app.services import desk_switches as _ds  # noqa: E402
_ds.desk_switches_collection = DB["desk_switches"]

# ── the simulated clock and market ──────────────────────────────────────────────────
d0 = date(2026, 12, 7)
while not MC.is_listed_trading_day(d0):
    d0 += timedelta(days=1)
TODAY = d0
TODAY_S = TODAY.isoformat()
PRIOR: list[date] = []
_x = TODAY
for _ in range(10):
    _x = MC.previous_trading_day(_x)
    PRIOR.append(_x)
PRIOR.reverse()


def at(hh: int, mm: int, ss: int = 0, day: date = TODAY) -> datetime:
    return datetime(day.year, day.month, day.day, hh, mm, ss, tzinfo=IST).astimezone(UTC)


def ep(hh: int, mm: int, day: date = TODAY) -> int:
    return int(datetime(day.year, day.month, day.day, hh, mm, tzinfo=IST).timestamp())


CLOCK = {"now": at(8, 0)}
data.utcnow = lambda: CLOCK["now"]


def history() -> tuple[list[tuple], float]:
    rows, p = [], 95.0
    for dd in PRIOR:
        for k in range(75):
            t = ep(9, 15, dd) + k * 300
            o = p
            c = round(o + (0.32 if k % 2 == 0 else -0.29), 2)
            rows.append((t, round(o, 2), round(max(o, c) + 0.12, 2), round(min(o, c) - 0.12, 2), c, 200000))
            p = c
    return rows, p


HIST, PREV_CLOSE = history()
OP = round(PREV_CLOSE * 1.02, 2)
OR_BARS = [(ep(9, 15), OP, OP + 0.55, OP - 0.35, OP + 0.35, 560000),
           (ep(9, 20), OP + 0.35, OP + 0.70, OP + 0.05, OP + 0.45, 480000),
           (ep(9, 25), OP + 0.45, OP + 0.78, OP + 0.20, OP + 0.60, 460000)]
OR_HIGH = max(b[2] for b in OR_BARS)
BREAK = (ep(9, 30), OP + 0.62, OR_HIGH + 0.40, OP + 0.50, OR_HIGH + 0.33, 1100000)
BARS: dict[str, list[tuple]] = {"TESTCO": HIST + OR_BARS + [BREAK]}
MINUTES: dict[str, list[tuple]] = {}
STREAMQ: dict[str, dict] = {}
FULLQ: dict[str, dict] = {}
UNIVERSE = {"TESTCO": {"symbol": "TESTCO", "token": "99001", "exchange": "NSE", "cas": False, "turnover_cr": 500.0}}
SECTOR_ORDER = ["FINNIFTY", "NIFTYIT", "NIFTYAUTO", "NIFTYPHARMA", "NIFTYFMCG", "NIFTYMETAL", "NIFTYENERGY",
                "NIFTYREALTY", "NIFTYMEDIA", "NIFTYINFRA"]


def add_symbol(sym: str, token: str, turnover: float = 400.0) -> None:
    UNIVERSE[sym] = {"symbol": sym, "token": token, "exchange": "NSE", "cas": False, "turnover_cr": turnover}


async def f_universe():
    return UNIVERSE


async def f_instrument(sym):
    return None


async def f_sectors(symbols):
    return ({s: "Information Technology" for s in symbols}, {s: f"{s.title()} Ltd" for s in symbols})


def f_stream_bars(sym, now):
    cut = int(now.timestamp())
    return [b for b in BARS.get(sym, []) if b[0] + 300 <= cut]


def f_stream_quote(sym, now):
    q = STREAMQ.get(sym)
    if not q:
        return None
    if now.timestamp() - q["received_at"] > config.QUOTE_MAX_AGE_S:
        return None
    return dict(q)


async def f_full_quotes(instruments):
    out = {}
    for ins in instruments:
        q = FULLQ.get(str(ins.get("token")))
        if q:
            out[str(ins["token"])] = dict(q)
    return out


def f_stream_minutes(sym, since):
    return [m for m in MINUTES.get(sym, []) if m[0] >= since]


def f_stream_day(sym):
    return {"prev_close": PREV_CLOSE, "open": OP} if sym in UNIVERSE else None


async def f_tier_b_bars(sym, token, exchange, now):
    return f_stream_bars(sym, now)


async def f_fundamentals(symbol, *, fresh=False):
    return {"_id": symbol, "quarters": {"Sales": [480.0, 500.0, 510.0, 510.0]}, "ratios": {"Market Cap": 8000.0},
            "fetched_at": CLOCK["now"], "source": "test fixture"}


async def f_cached_figures(symbol):
    return 2000.0, 8000.0


async def f_context(now):
    return {"at": now.isoformat(), "nifty": {"ok": True, "ret_pct": 0.2, "vs_twap": 0.05},
            "banknifty": {"ok": True, "ret_pct": 0.1}, "vix": {"ok": True}, "breadth": {"advances": 120, "declines": 80},
            "regime": "bullish", "volatility": "normal",
            "sectors": {"NIFTYIT": {"ok": True, "ret_pct": 0.3, "rank": 2, "vs_nifty_pct": 0.1}},
            "sector_order": SECTOR_ORDER, "nifty_gap_pct": 0.1}


async def f_shortable(today):
    return set(UNIVERSE), True, True


async def f_surv(today):
    return lambda sym: {"known": True, "band_pct": 20.0, "t2t": False, "gsm": None, "asm": None}


data.universe = f_universe
data.instrument = f_instrument
data.sectors = f_sectors
data.stream_bars = f_stream_bars
data.stream_quote = f_stream_quote
data.full_quotes = f_full_quotes
data.stream_minutes = f_stream_minutes
data.stream_day = f_stream_day
data.tier_b_bars = f_tier_b_bars
newsflow.fundamentals = f_fundamentals
newsflow.cached_figures = f_cached_figures
market.context = f_context
engine._shortable = f_shortable
engine._surv = f_surv


def full_quote(ltp: float, spread: float = 0.10, depth_qty: int = 5000, at_: datetime | None = None,
               trade_lag_s: float = 2.0) -> dict:
    rec = (at_ or CLOCK["now"]).timestamp()
    bid, ask = round(ltp - spread / 2, 2), round(ltp + spread / 2, 2)
    return {"ltp": ltp, "bid": bid, "ask": ask, "source": "angel_full", "received_at": rec, "trade_at": rec - trade_lag_s,
            "depth_buy": [[bid, depth_qty], [round(bid - 0.05, 2), depth_qty], [round(bid - 0.10, 2), depth_qty * 4]],
            "depth_sell": [[ask, depth_qty], [round(ask + 0.05, 2), depth_qty], [round(ask + 0.10, 2), depth_qty * 4]]}


def raw(sym: str, seq: str, subject: str, text: str, dis: datetime, received: datetime) -> dict:
    return {"_id": f"NSE:{sym}:{seq}", "source": "NSE", "source_kind": "exchange_filing", "source_reliability": 1.0,
            "announcement_id": seq, "symbol": sym, "company": f"{sym.title()} Ltd", "nse_industry": "Software",
            "headline": subject, "summary": text, "url": None, "disseminated_at": dis, "published_at": dis,
            "first_received_at": received, "received_via": "nse_poll",
            "ann_day": dis.astimezone(IST).date().isoformat()}


ORDER_TEXT = ("Test Company Limited has received a work order worth Rs 450 crore from Northern Railways for the "
              "upgrade of signalling systems, to be executed over 24 months.")


def reset_engine() -> None:
    engine.st.update(day=None, last_boundary=0, pending={}, spreads={}, snap_cache={}, scans_today=0, entries_today=0,
                     force_close={}, report_day=None, reconcile_at=0.0, results_retry_at=1e18, tier_b_quote_at=0.0,
                     draining=False)
    engine.st["short"] = {"day": None, "set": set(), "ban_known": False, "fno_known": False}


async def positions(q: dict | None = None) -> list[dict]:
    return [p async for p in store.coll(store.POSITIONS).find(q or {})]


# ═══════════════════════════════════════════════════════════════════════════════════
def pure_checks() -> None:
    section("Classification (deterministic rules, no invented figures)")
    c = classify.classify("Bagging/Receiving of orders/contracts", ORDER_TEXT, ttm_revenue_cr=2000.0, mcap_cr=8000.0)
    check("order win classified", c.category == "order_win" and c.direction == 1, c.category)
    check("order sized against revenue, annualised over 24 months",
          c.figures.get("order_per_year_cr") == 225.0 and c.figures.get("pct_of_ttm_revenue") == 11.25, c.figures)
    check("order materiality from the figures (>= 10% of revenue -> 0.85)", abs(c.materiality - 0.85) < 1e-9, c.materiality)
    c0 = classify.classify("Bagging/Receiving of orders/contracts", ORDER_TEXT)
    check("no company figures -> materiality 0, never assumed", c0.materiality == 0.0, c0.materiality)
    cl = classify.classify("Bagging/Receiving of orders/contracts",
                           "The company has emerged as the L1 bidder for a project worth Rs 300 crore from NHAI.",
                           ttm_revenue_cr=1000.0, mcap_cr=4000.0)
    check("L1 / LoI is an order PROSPECT, sized low", cl.category == "order_prospect" and cl.materiality <= 0.2, cl.category)
    cg = classify.amounts("A contract of Rs 118 crore (including GST) was signed.")
    check("an amount stated including GST is sized ex-GST", cg and abs(cg[0].value_cr - 100.0) < 0.01, cg)
    cf = classify.amounts("Allotment of 5,00,000 equity shares of face value Rs 10 each.")
    check("face value is not an amount", all(a.value_cr != 10 for a in cf), [a.text for a in cf])
    cw = classify.classify("Withdrawal of announcement", "The announcement dated 4 Dec stands cancelled; please ignore.")
    check("withdrawal detected and never directional", cw.correction == "withdrawal" and cw.direction is None)
    cr = classify.classify("Financial Results", "Unaudited financial results for the quarter ended September 30, 2026.")
    check("results without reported figures are not judged", cr.category == "results" and cr.direction is None,
          cr.notes)
    cr2 = classify.classify("Financial Results", "Unaudited financial results for the quarter ended September 30, 2026.",
                            results={"rated": True, "quarter_matches": False, "band": "strong"})
    check("results whose quarter is not yet on file are not judged", cr2.direction is None)
    crt = classify.classify("Trading Window-XBRL", "Closure of trading window for designated persons.")
    check("routine compliance is neutral/low", crt.direction in (0, None) and crt.materiality == 0.0, crt.category)

    section("News impact score")
    s = scoring.news_score(c.as_dict(), reliability=1.0, freshness_frac=0.9, independent_sources=0)
    check("weights add to 100", sum(config.NEWS_WEIGHTS.values()) == 100 and sum(config.TECH_WEIGHTS.values()) == 100)
    check("no independent source -> corroboration 0", s["parts"]["corroboration"] == 0.0)
    check("order win scores Significant or better", s["total"] >= 70, s)
    s_noev = scoring.news_score({**c.as_dict(), "evidence": 0.0}, reliability=1.0, freshness_frac=0.9, independent_sources=0)
    check("missing evidence earns no evidence points", s_noev["parts"]["evidence"] == 0.0)
    check("classes", config.news_class(91) == "Very High" and config.news_class(80) == "High"
          and config.news_class(70) == "Significant" and config.news_class(60) == "Moderate"
          and config.news_class(59.9) == "Low")
    tm, sd = scoring.timing(at(7, 50), MC.is_listed_trading_day, MC.next_trading_day)
    check("07:50 on a trading day = overnight, traded that day", tm == "overnight" and sd == TODAY_S, (tm, sd))
    tm2, sd2 = scoring.timing(at(18, 40, day=PRIOR[-1]), MC.is_listed_trading_day, MC.next_trading_day)
    check("18:40 = previous evening, traded the next session", tm2 == "previous_evening" and sd2 == TODAY_S, (tm2, sd2))
    fr = scoring.freshness("intraday", TODAY_S, at(10, 0), at(10, 3), config.DEFAULT_GATES)
    check("intraday news 3 minutes old is fully fresh", fr == (1.0, "0-5 min", False), fr)
    fe = scoring.freshness("intraday", TODAY_S, at(10, 0), at(11, 45), config.DEFAULT_GATES)
    check("intraday news past its 90-minute window is expired", fe[2] is True)
    fo = scoring.freshness("overnight", TODAY_S, at(7, 50), at(11, 5), config.DEFAULT_GATES)
    check("overnight news expires after 11:00", fo[2] is True)

    section("Indicators")
    snap = indicators.snapshot(BARS["TESTCO"], ep(7, 50))
    check("opening range from the 09:15-09:25 candles", snap["or_complete"] and snap["or_high"] == OR_HIGH)
    check("gap vs the previous close", abs(snap["gap_pct"] - 2.0) < 0.05, snap["gap_pct"])
    check("relative volume vs the same time in earlier sessions", snap["rvol"] and snap["rvol"] > 2, snap["rvol"])
    check("swing low read inside today's session only", snap["swing_low"] >= min(b[3] for b in OR_BARS) - 1e-9,
          snap["swing_low"])
    up = [(i * 300, 10 + i, 10.5 + i, 9.5 + i, 10 + i, 1000) for i in range(60)]
    check("RSI of a steady rise is 100", indicators.rsi([b[4] for b in up])[-1] == 100.0)

    section("The eight strategies (news AND chart; neither alone)")
    mkt = asyncio.run(f_context(at(9, 35, 10)))
    rel = market.stock_relative(snap, "NIFTYIT", mkt)
    ev = {"expired": False, "fresh_label": "overnight", "correction": None, "withdrawn": False,
          "processed_epoch": ep(8, 0), "direction": 1, "direction_label": "Bullish", "news_score": 77.6,
          "timing": "overnight", "session_day": TODAY_S, "group_id": "G1", "age_min": 100, "category": "order_win",
          "figures": {"pct_of_ttm_revenue": 11.25}}
    liq = {"turnover_cr": 500.0, "spread_bp": None}
    ex = {"short_ok": True, "short_reason": "ok", "circuit": {"upper": PREV_CLOSE * 1.2, "lower": PREV_CLOSE * 0.8},
          "bars": BARS["TESTCO"], "bars_since_eligible": 4}
    now_ts = BREAK[0] + 310
    p1 = config.BY_ID["NEWS-01"]["params"]
    d1 = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, ev, snap, rel, liq, ex, now_ts, "09:35")
    check("NEWS-01 confirms overnight news + an opening-range breakout", d1["status"] == "BUY_CONFIRMED", d1["reasons"])
    check("NEWS-01 stop below the trigger candle", d1["trigger"]["stop"] < snap["l"], d1.get("trigger"))
    no_dir = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, {**ev, "direction": None}, snap, rel, liq, ex,
                                 now_ts, "09:35")
    check("chart alone (no news direction) never confirms", no_dir["status"] == "REJECTED")
    weak = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, {**ev, "news_score": 60}, snap, rel, liq, ex,
                               now_ts, "09:35")
    check("news below the score gate never confirms", weak["status"] == "REJECTED")
    flat = indicators.snapshot(HIST + OR_BARS, ep(7, 50))
    nb = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, ev, flat, market.stock_relative(flat, "NIFTYIT", mkt),
                             liq, {**ex, "bars": HIST + OR_BARS}, OR_BARS[-1][0] + 310, "09:30")
    check("news alone (no breakout) never confirms", nb["status"] in ("WAITING_BREAKOUT", "WAITING_CONFIRMATION"),
          nb["status"])
    late = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, {**ev, "processed_epoch": BREAK[0] + 400}, snap, rel,
                               liq, ex, now_ts, "09:35")
    check("a candle that closed before the news was processed cannot confirm",
          late["status"] == "WAITING_CONFIRMATION", late["reasons"])
    stale = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, ev, snap, rel, liq, ex, now_ts + 600, "09:45")
    check("stale data never confirms", stale["status"] == "DATA_UNAVAILABLE")
    no_to = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, ev, snap, rel, {"turnover_cr": None}, ex, now_ts, "09:35")
    check("unknown traded value blocks the entry", no_to["status"] == "REJECTED", no_to["reasons"])
    circ = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, ev, snap, rel, liq,
                               {**ex, "circuit": {"upper": snap["c"] * 1.004, "lower": 1}}, now_ts, "09:35")
    check("too close to the upper circuit is refused", circ["status"] == "REJECTED", circ["reasons"])
    sev = {**ev, "direction": -1, "direction_label": "Bearish"}
    d2 = strategies.evaluate("NEWS-02", config.BY_ID["NEWS-02"]["params"], config.DEFAULT_GATES, sev, snap, rel, liq,
                             {**ex, "short_ok": False, "short_reason": "not an F&O stock"}, now_ts, "09:35")
    check("a short needs an F&O stock outside the ban list", d2["status"] != "SHORT_CONFIRMED", d2["status"])
    cut = strategies.evaluate("NEWS-01", p1, config.DEFAULT_GATES, ev, snap, rel, liq, ex, now_ts, "14:31")
    check("no new entry after 14:30", cut["status"] in ("REJECTED", "NEWS_EXPIRED", "DATA_UNAVAILABLE"), cut["status"])
    for sid in config.STRATEGY_IDS:
        dd = strategies.evaluate(sid, config.BY_ID[sid]["params"], config.DEFAULT_GATES, ev, snap, rel, liq, ex,
                                 now_ts, "09:35")
        check(f"{sid} returns a known status", dd["status"] in strategies.STATUS_LABEL, dd["status"])

    section("Risk and sizing (one account, 0.5% risk, caps, R:R after costs)")
    stt = risk.AccountState("NEWS-01", initial=1_000_000.0, opening_equity=1_000_000.0)
    sz = risk.size(stt, config.DEFAULT_RISK, entry=110.0, stop=109.0, target_r=2.0, slip_bp=2.0,
                   fee_fn=execution.fee_total, avg_bar_volume=1_000_000, side="BUY")
    check("risk to the stop within 0.5% of equity (costs included)",
          sz.qty > 0 and sz.qty * (1.0 + sz.slip_ps + sz.cost_ps) <= 5000.0 + 1e-6, sz.as_dict())
    check("position value within 25% of equity", sz.qty * 110.0 <= 250_000.0 + 1e-6)
    thin = risk.size(stt, config.DEFAULT_RISK, entry=110.0, stop=109.0, target_r=2.0, slip_bp=2.0,
                     fee_fn=execution.fee_total, avg_bar_volume=50_000, side="BUY")
    check("thin volume caps the size", 0 < thin.qty <= 1000 and thin.binding == "liquidity", thin.as_dict())
    tiny = risk.size(stt, config.DEFAULT_RISK, entry=110.0, stop=109.0, target_r=2.0, slip_bp=2.0,
                     fee_fn=execution.fee_total, avg_bar_volume=2000, side="BUY")
    check("a very thin book: fixed charges on 40 shares break R:R, so no trade", tiny.qty == 0, tiny.as_dict())
    poor = risk.size(stt, config.DEFAULT_RISK, entry=110.0, stop=109.98, target_r=2.0, slip_bp=5.0,
                     fee_fn=execution.fee_total, avg_bar_volume=1_000_000, side="BUY")
    check("R:R below 1.5 after costs gives zero quantity", poor.qty == 0, poor.as_dict())
    lost = risk.AccountState("NEWS-01", initial=1_000_000.0, opening_equity=1_000_000.0, day_realized=-15_000.0,
                             day_unrealized=-6_000.0, unrealized=-6_000.0, realized=-15_000.0)
    dl = risk.daily_limit(lost, config.DEFAULT_RISK)
    check("daily loss limit counts unrealized P&L", dl["hit"] and dl["day_pnl"] == -21000.0, dl)
    check("daily limit blocks entries", any("daily loss" in b for b in risk.entry_blocks(lost, config.DEFAULT_RISK, "X", "g",
                                                                                        at(10, 0))))
    st5 = risk.AccountState("NEWS-01", initial=1e6, opening_equity=1e6, open_count=5)
    check("max 5 open positions", any("max 5" in b for b in risk.entry_blocks(st5, config.DEFAULT_RISK, "X", "g", at(10, 0))))
    held = risk.AccountState("NEWS-01", initial=1e6, opening_equity=1e6, open_symbols={"X"})
    check("one position per stock (no averaging)", "already holding this stock" in
          risk.entry_blocks(held, config.DEFAULT_RISK, "X", "g", at(10, 0)))
    cool = risk.AccountState("NEWS-01", initial=1e6, opening_equity=1e6, loss_streak=3, last_loss_at=at(10, 0))
    check("3 losses in a row -> 30-minute cool-down",
          any("cool-down" in b for b in risk.entry_blocks(cool, config.DEFAULT_RISK, "Y", "g", at(10, 20)))
          and not any("cool-down" in b for b in risk.entry_blocks(cool, config.DEFAULT_RISK, "Y", "g", at(10, 31))))
    ten = risk.AccountState("NEWS-01", initial=1e6, opening_equity=1e6, trades_today=10)
    check("max 10 trades a day", any("trades today" in b for b in risk.entry_blocks(ten, config.DEFAULT_RISK, "Y", "g",
                                                                                     at(10, 0))))
    ev1 = risk.AccountState("NEWS-01", initial=1e6, opening_equity=1e6, entries_by_event={"g": 1})
    check("one entry per news item (no re-entry)", "already traded this news" in
          risk.entry_blocks(ev1, config.DEFAULT_RISK, "Y", "g", at(10, 0)))

    section("Fills: fresh quote after the decision, depth walk, slippage once, stop first")
    q = full_quote(100.0, depth_qty=100)
    f = execution.entry_fill(q, "BUY", 250, 3.0)
    check("buy walks the asks", f["method"] == "depth" and f["filled"] == 250 and f["price"] > q["ask"], f)
    fp = execution.entry_fill({**q, "depth_sell": [[100.05, 100]]}, "BUY", 250, 3.0)
    check("visible book too thin -> partial fill, never invented", fp["filled"] == 100 and fp["partial"], fp)
    fe_ = execution.entry_fill({**q, "depth_sell": []}, "BUY", 250, 3.0)
    check("empty side -> no fill", fe_["filled"] == 0)
    fs = execution.entry_fill({"ltp": 100.0, "source": "stream", "received_at": 0}, "BUY", 10, 3.0)
    check("without a book: last price + slippage once", abs(fs["price"] - 100.03) < 1e-9, fs)
    mx = execution.market_exit_fill({**q, "depth_buy": [[99.95, 100]]}, "BUY", 300, 3.0)
    check("an exit beyond the book is still priced, worse than the book", mx["filled"] == 300 and mx["price"] < 99.95, mx)
    check("a stop pays slippage once", abs(execution.stop_fill(100.0, "BUY", 3.0) - 99.97) < 1e-9)
    check("a target is a limit fill (no slippage)", execution.target_fill(105.0) == 105.0)
    pos = {"side": "BUY", "stoploss": 99.0, "target": 102.0, "checked_through": 0, "symbol": "Z"}
    check("stop first when stop and target share a minute", scan_exit(pos, [(60, 100.0, 102.5, 98.5, 101.0)])[0] == "stoploss")
    check("gap through the stop fills at the open", scan_exit(pos, [(60, 98.0, 98.4, 97.5, 98.2)]) == ("stoploss", 98.0, 60))
    check("a quote beyond the stop fills at the worse price", execution.quote_breach(pos, 98.6) == ("stoploss", 98.6))
    t0 = CLOCK["now"]
    ok_a, _ = data.executable(full_quote(100.0, at_=t0 - timedelta(seconds=5)), t0, after=t0)
    check("a quote received BEFORE the decision is refused", ok_a is False)
    ok_b, _ = data.executable(full_quote(100.0, at_=t0 - timedelta(seconds=40)), t0)
    check("a quote older than 30 s is refused", ok_b is False)
    ok_c, _ = data.executable(full_quote(100.0, at_=t0, trade_lag_s=400), t0)
    check("a FULL quote with no trade for 3 minutes is refused", ok_c is False)
    fee, br = execution.fee_model(100.0, 101.0, 1000, "BUY")
    check("charges: brokerage capped at Rs 20 an order", br.get("brokerage") <= 40.0 + 1e-9 and fee > 0, br)

    section("Break-even and trailing stops (off unless a strategy's settings turn them on)")
    bp0 = {"side": "BUY", "entry_price": 100.0, "stoploss": 98.0, "initial_risk_ps": 2.0, "target": 106.0,
           "checked_through": 0, "symbol": "Z"}
    check("no exit rules -> the plain stop-first rule", not execution.rules_active(bp0)
          and not execution.rules_active({**bp0, "exit_rules": {"breakeven_r": 0, "trail_r": 0, "trail_atr": 1}}))
    be = {**bp0, "exit_rules": {"breakeven_r": 1.0, "trail_r": 0.0, "trail_atr": 1.0, "atr": 1.0, "cost_ps": 0.12}}
    nts = 10_000.0
    hit, chg = execution.walk_exit(be, [(60, 100.5, 102.0, 100.4, 101.8), (120, 101.5, 101.6, 100.05, 100.3)],
                                   60, nts, scan_exit)
    check("after +1R the stop moves to break-even after charges (rounded up to a tick) from the NEXT bar",
          hit == ("stoploss", 100.15, 120) and chg["stop_moves"][0]["to"] == 100.15
          and chg["stop_moves"][0]["rule"] == "break-even", (hit, chg))
    hit2, chg2 = execution.walk_exit(be, [(60, 100.5, 102.2, 99.9, 101.0)], 60, nts, scan_exit)
    check("a bar never both moves the stop and is tested against the moved stop",
          hit2 is None and chg2.get("stoploss") == 100.15 and chg2.get("checked_through") == 120, (hit2, chg2))
    hit3, chg3 = execution.walk_exit(be, [(9_960, 100.5, 102.5, 100.4, 102.3)], 60, nts, scan_exit)
    check("a bar still forming never moves the stop", hit3 is None and "stoploss" not in chg3
          and "checked_through" not in chg3, chg3)
    trl = {**bp0, "exit_rules": {"breakeven_r": 0.0, "trail_r": 1.5, "trail_atr": 1.0, "atr": 0.8, "cost_ps": 0.1}}
    hit4, chg4 = execution.walk_exit(trl, [(60, 100.2, 103.2, 100.1, 103.0), (120, 103.0, 104.0, 102.9, 103.9),
                                           (180, 103.8, 103.9, 102.9, 103.1)], 60, nts, scan_exit)
    check("trailing: 1 ATR behind the best price once it has run 1.5R, tightening bar by bar",
          hit4 == ("stoploss", 103.2, 180) and [m["to"] for m in chg4["stop_moves"]] == [102.4, 103.2], (hit4, chg4))
    check("a stop never loosens", execution.tightened_stop(trl, 103.5, 103.2) is None)
    shp = {"side": "SELL", "entry_price": 100.0, "stoploss": 102.0, "initial_risk_ps": 2.0, "target": 94.0,
           "checked_through": 0, "symbol": "Z",
           "exit_rules": {"breakeven_r": 1.0, "trail_r": 0, "trail_atr": 1, "atr": 1.0, "cost_ps": 0.12}}
    hit5, _c5 = execution.walk_exit(shp, [(60, 99.5, 99.6, 97.9, 98.1), (120, 98.5, 99.95, 98.4, 99.8)], 60, nts, scan_exit)
    check("short side mirrors it: break-even below the entry, rounded down", hit5 == ("stoploss", 99.85, 120), hit5)
    check("settings narrow, never widen: long entries switched off",
          "switched off" in (engine.settings_block({"allow_long": False}, True, "10:00") or ""))
    check("settings narrow: before / after the strategy's own entry window",
          "before" in (engine.settings_block({"entry_start": "10:00", "entry_end": "13:00"}, True, "09:45") or "")
          and "after" in (engine.settings_block({"entry_start": "10:00", "entry_end": "13:00"}, True, "13:00") or "")
          and engine.settings_block({"entry_start": "10:00", "entry_end": "13:00"}, True, "12:59") is None)
    check("the defaults narrow nothing", engine.settings_block(config.DEFAULT_GATES, True, "09:20") is None
          and engine.settings_block(config.DEFAULT_GATES, False, "14:29") is None)

    section("Paper only: no order code in the package or its API")
    src = "\n".join(p.read_text(encoding="utf-8") for p in sorted(PKG.glob("*.py"))) + ROUTE.read_text(encoding="utf-8")
    calls = set(re.findall(r"angel_client\.(\w+)", src))
    check("only market-data / margin-calculator methods of the Angel client are used",
          calls <= {"candles", "full_quote", "configured", "margin_batch"}, calls)
    check("no order placement, modification or cancellation anywhere",
          not re.search(r"place_?order|modify_?order|cancel_?order|placeOrder|/order/", src))
    check("no live-trading or broker-order module imported",
          not re.search(r"import .*(live_engine|live_trading_engine|broker_orders|order_router|delta_rest)", src))
    check("PAPER_ONLY is a constant", config.PAPER_ONLY is True)


# ═══════════════════════════════════════════════════════════════════════════════════
async def db_checks() -> None:
    section("Accounts: eight independent Rs 10 lakh accounts, never reset")
    await store.ensure_indexes()
    n1 = await ledger.ensure_accounts()
    n2 = await ledger.ensure_accounts()
    accs = await ledger.accounts()
    check("eight accounts created once", n1 == 8 and n2 == 0 and len(accs) == 8, (n1, n2, len(accs)))
    check("each starts with Rs 10,00,000", all(ledger._capital(a) == 1_000_000.0 for a in accs.values()))

    section("Settings: versioned, validated")
    await NS.ensure_defaults()
    cur = await NS.current_all(fresh=True)
    check("every strategy has version 1", all(cur[s]["version"] == 1 for s in config.STRATEGY_IDS))
    v2 = await NS.update("NEWS-01", {"params": {"rsi_min": 57}}, "test", "tighter RSI")
    check("a change writes a new version", v2["version"] == 2 and (await NS.current("NEWS-01"))["params"]["rsi_min"] == 57)
    for bad, why in (({"risk": {"leverage": 6}}, "leverage above 5x"), ({"params": {"nope": 1}}, "unknown parameter"),
                     ({"risk": {"risk_per_trade_pct": 50}}, "out of range"),
                     ({"gates": {"entry_start": "13:00", "entry_end": "10:00"}}, "an entry window ending before it starts"),
                     ({"gates": {"entry_end": "15:00"}}, "an entry window past 14:30"),
                     ({"gates": {"allow_long": "yes"}}, "a side permission that is not true/false"),
                     ({"gates": {"allowed_categories": ["order_win", "made_up"]}}, "an unknown news category"),
                     ({"risk": {"breakeven_r": 0.2}}, "break-even below 0.5R"),
                     ({"gates": {"allow_long": False}}, "switching off the only side a long-only strategy has")):
        try:
            await NS.update("NEWS-01", bad, "test")
            check(f"refused: {why}", False)
        except ValueError:
            check(f"refused: {why}", True)
    await NS.update("NEWS-01", {"params": {"rsi_min": 55}}, "test", "back to default")
    v4 = await NS.update("NEWS-05", {"gates": {"allowed_categories": ["order_win", "results"], "entry_start": "09:30"},
                                     "risk": {"breakeven_r": 1.0, "trail_r": 2.0}}, "test", "narrower")
    check("narrowing settings and exit rules are accepted, as a new version",
          v4["gates"]["allowed_categories"] == ["order_win", "results"] and v4["risk"]["trail_r"] == 2.0, v4["version"])
    await NS.update("NEWS-05", {"gates": {"allowed_categories": None, "entry_start": "09:15"},
                                "risk": {"breakeven_r": 0, "trail_r": 0}}, "test", "back to default")
    check("and back to the defaults", (await NS.current("NEWS-05"))["gates"]["allowed_categories"] is None)

    section("News pipeline: store, de-duplicate, classify, score, candidate")
    CLOCK["now"] = at(8, 0)
    r1 = raw("TESTCO", "900001", "Bagging/Receiving of orders/contracts", ORDER_TEXT, at(7, 50), at(7, 50, 40))
    res = await newsflow.process([r1], CLOCK["now"], config.DEFAULT_GATES)
    ev = await store.coll(store.EVENTS).find_one({"_id": r1["_id"]})
    check("announcement stored with its timings", ev and ev["timing"] == "overnight" and ev["ingestion_latency_s"] == 40.0,
          ev and ev.get("timing"))
    check("classified as an order win against the company's figures",
          ev["classification"]["category"] == "order_win" and ev["classification"]["figures"].get("pct_of_ttm_revenue") == 11.25)
    check("a candidate for today's session", res["candidates"] == 1 and ev["status"] == "candidate", res)
    r2 = raw("TESTCO", "900002", "Bagging/Receiving of orders/contracts", ORDER_TEXT, at(7, 55), at(7, 55, 30))
    res2 = await newsflow.process([r2], CLOCK["now"], config.DEFAULT_GATES)
    dup = await store.coll(store.EVENTS).find_one({"_id": r2["_id"]})
    check("a re-filed copy is a duplicate, never a second candidate or corroboration",
          res2["duplicates"] == 1 and dup["status"] == "duplicate" and dup["duplicate_of"] == r1["_id"], res2)
    cands = [c async for c in store.coll(store.CANDIDATES).find({"session": TODAY_S})]
    check("one candidate for the group", len(cands) == 1 and cands[0]["symbol"] == "TESTCO", len(cands))
    r3 = raw("TESTCO", "900003", "Trading Window-XBRL", "Closure of trading window for designated persons.",
             at(7, 58), at(7, 58, 20))
    await newsflow.process([r3], CLOCK["now"], config.DEFAULT_GATES)
    rt = await store.coll(store.EVENTS).find_one({"_id": r3["_id"]})
    check("routine compliance is stored but not a candidate", rt["status"] != "candidate", rt["status"])

    section("Engine: scan on a closed bar, enter against a fresh quote")
    reset_engine()
    CLOCK["now"] = at(9, 35, 10)
    await engine._day_start(TODAY_S, CLOCK["now"])
    cfgs = await NS.current_all(fresh=True)
    FULLQ["99001"] = full_quote(round(BREAK[4] + 0.05, 2), at_=CLOCK["now"] - timedelta(seconds=3))
    narrow = copy.deepcopy(cfgs)
    for sid_ in config.STRATEGY_IDS:
        narrow[sid_]["enabled"] = sid_ == "NEWS-01"
    narrow["NEWS-01"]["gates"]["allowed_categories"] = ["results"]
    await engine.scan(CLOCK["now"], narrow, "09:35", TODAY_S)
    cd = await store.coll(store.CANDIDATES).find_one({"symbol": "TESTCO", "session": TODAY_S})
    check("scan: a category the strategy's settings leave out -> not applicable, nothing queued",
          cd["decisions"]["NEWS-01"]["status"] == "NOT_APPLICABLE" and not engine.st["pending"], cd["decisions"]["NEWS-01"])
    narrow["NEWS-01"]["gates"]["allowed_categories"] = None
    narrow["NEWS-01"]["gates"]["entry_start"] = "10:00"
    await engine.scan(CLOCK["now"], narrow, "09:35", TODAY_S)
    cd = await store.coll(store.CANDIDATES).find_one({"symbol": "TESTCO", "session": TODAY_S})
    check("scan: a confirmation before the strategy's own entry window is refused, with the reason",
          cd["decisions"]["NEWS-01"]["status"] == "REJECTED" and "entry window" in cd["decisions"]["NEWS-01"]["reasons"][0]
          and not engine.st["pending"], cd["decisions"]["NEWS-01"])
    await engine.scan(CLOCK["now"], cfgs, "09:35", TODAY_S)
    pend = dict(engine.st["pending"])
    check("confirmed setups queued for a fill", any(k.startswith("NEWS-01|TESTCO") for k in pend), list(pend))
    await engine.process_pending(CLOCK["now"], cfgs, TODAY_S)
    check("a quote received before the decision is not filled - the entry waits",
          len(await positions()) == 0 and len(engine.st["pending"]) == len(pend))
    CLOCK["now"] = at(9, 35, 14)
    FULLQ["99001"] = full_quote(round(BREAK[4] + 0.05, 2), at_=CLOCK["now"])
    await engine.process_pending(CLOCK["now"], cfgs, TODAY_S)
    pos = await positions({"strategy_id": "NEWS-01"})
    check("NEWS-01 opened one paper position", len(pos) == 1, len(pos))
    p = pos[0]
    check("filled from the book, at or above the ask", p["entry_price"] >= FULLQ["99001"]["ask"], p["entry_price"])
    check("filled after the decision", p["opened_at"] >= p["decided_at"])
    check("entry identity = strategy|symbol|news|session|setup",
          p["entry_key"] == f"NEWS-01|TESTCO|{p['group_id']}|{TODAY_S}|ORB15-{TODAY_S}", p["entry_key"])
    check("risk within 0.5% of the account", p["qty"] * (p["entry_price"] - p["stoploss"]) <= 5000.0 + 1e-6)
    check("the explanation tells the news-to-trade story",
          "Bagging/Receiving" in p["explanation"] and "Opening range" in p["explanation"]
          and "Rs 450 crore" in p["explanation"] and "(paper)" in p["explanation"], p["explanation"][:200])
    check("evidence keeps news, chart and market", set(p["evidence"]) >= {"news", "technical", "market"})
    check("the position keeps its headline, initial stop and the exit rules it opened with (off by default)",
          p["headline"] == "Bagging/Receiving of orders/contracts" and p["initial_stoploss"] == p["stoploss"]
          and not execution.rules_active(p) and p["exit_rules"]["cost_ps"] > 0, p.get("exit_rules"))
    sig = await store.coll(store.SIGNALS).find_one({"_id": p["entry_key"]})
    check("its signal is marked filled", sig and sig["status"] == "filled")
    others = await positions()
    check("other strategies trade the same news in their own accounts",
          len({x["strategy_id"] for x in others}) == len(others) >= 1, [x["strategy_id"] for x in others])

    section("Idempotency: the same setup can never execute twice")
    again = {"key": p["entry_key"], "cand": cands[0] | {"turnover_cr": 500.0}, "ev": ev,
             "view": engine.event_view(ev, cands[0], CLOCK["now"], config.DEFAULT_GATES),
             "dec": {"side": 1, "trigger": {"stop": p["stoploss"], "level": OR_HIGH, "target_r": 2.0,
                                            "setup_id": f"ORB15-{TODAY_S}", "level_name": "Opening range"},
                     "tech": {"total": 90}, "checks": []},
             "snap": indicators.snapshot(BARS["TESTCO"], ep(7, 50)), "rel": {}, "market": {}, "regime": "bullish",
             "sid": "NEWS-01", "decided_at": CLOCK["now"], "deadline": CLOCK["now"] + timedelta(seconds=60),
             "attempts": 0}
    ledger.invalidate()
    st_before = len(await positions())
    # a second worker trying the same identity: the risk check blocks it, and the unique index would too
    await engine._enter(dict(again), CLOCK["now"], cfgs, TODAY_S)
    dup_doc = dict(p)
    dup_ok = await ledger.insert_position(dup_doc)
    check("a duplicate insert of the same entry identity is refused", dup_ok is False)
    check("still one position for that identity", len(await positions({"entry_key": p["entry_key"]})) == 1
          and len(await positions()) == st_before)

    section("Balances are derived from the ledger, per account")
    ledger.invalidate()
    sts = await ledger.states(CLOCK["now"])
    s1 = sts["NEWS-01"]
    check("deployed capital = the position's margin", abs(s1.deployed - p["capital_deployed"]) < 0.01)
    check("available cash = capital + realized - deployed", abs(s1.available_cash - (1e6 - p["capital_deployed"])) < 0.01)
    untouched = [sid for sid in config.STRATEGY_IDS if sid not in {x["strategy_id"] for x in others}]
    check("accounts that did not trade are untouched",
          all(sts[sid].equity == 1e6 and sts[sid].deployed == 0 for sid in untouched), untouched)

    section("Exits: a stop hit (stop first), charges once")
    CLOCK["now"] = at(9, 42)
    MINUTES["TESTCO"] = [(ep(9, 37), p["entry_price"], p["entry_price"] + 0.2, p["entry_price"] - 0.1, p["entry_price"] + 0.1),
                         (ep(9, 38), p["entry_price"], p["target"] + 1.0, p["stoploss"] - 0.5, p["entry_price"])]
    STREAMQ["TESTCO"] = {"ltp": p["entry_price"], "received_at": CLOCK["now"].timestamp(),
                         "exchange_at": CLOCK["now"].timestamp(), "source": "stream"}
    await engine.manage(CLOCK["now"], cfgs, "09:42", TODAY_S)
    pc = (await positions({"_id": p["_id"]}))[0]
    check("closed at the stop when stop and target share a minute", pc["status"] == "CLOSED" and pc["exit_reason"] == "STOP_LOSS",
          (pc["status"], pc.get("exit_reason")))
    check("a stop fills at the stop less slippage", pc["exit_price"] < pc["stoploss"], (pc["exit_price"], pc["stoploss"]))
    check("net = gross - charges (charges counted once)",
          abs(pc["realized_pnl"] - round(pc["gross_pnl"] - pc["charges"], 2)) < 0.011 and pc["charges"] > 0)
    fills = [f async for f in store.coll(store.TRADES).find({"position_id": p["_id"]})]
    check("two fills: entry and exit", sorted(f["leg"] for f in fills) == ["entry", "exit"])
    again_close = await ledger.close(pc, 1.0, "TEST", CLOCK["now"], {})
    check("a second close changes nothing (compare-and-set)", again_close is None)
    ledger.invalidate()
    all_states = await ledger.states(CLOCK["now"])
    s1b = all_states["NEWS-01"]
    check("the loss is booked in NEWS-01's account only", abs(s1b.realized - pc["realized_pnl"]) < 0.01
          and all(all_states[sid].realized == 0 for sid in untouched))

    section("Break-even stop through the engine (a strategy that turned it on)")
    add_symbol("BECO", "99007")
    bk = f"NEWS-06|BECO|G-BECO|{TODAY_S}|T"
    slip_be = execution.slippage_bp(400.0, 20000.0)
    cps = execution.fee_total(200.0, 200.0, 100, "BUY") / 100 + 200.0 * slip_be / 1e4
    await ledger.insert_position({
        "_id": ledger.position_id(bk), "position_id": ledger.position_id(bk), "entry_key": bk, "strategy_id": "NEWS-06",
        "symbol": "BECO", "token": "99007", "group_id": "G-BECO", "tier": "A", "exchange": "NSE", "side": "BUY",
        "direction": "LONG", "qty": 100, "entry_price": 200.0, "stoploss": 198.0, "initial_stoploss": 198.0,
        "target": 206.0, "initial_risk_ps": 2.0, "capital_deployed": 20000.0, "notional": 20000.0, "leverage": 1.0,
        "status": "OPEN", "opened_on": TODAY_S, "opened_at": at(9, 44), "session": TODAY_S, "turnover_cr": 400.0,
        "checked_through": ep(9, 45), "news_score": 80, "tech_score": 80, "category": "order_win",
        "exit_rules": {"breakeven_r": 1.0, "trail_r": 0.0, "trail_atr": 1.0, "atr": 1.0, "cost_ps": round(cps, 4)}})
    MINUTES["BECO"] = [(ep(9, 45), 200.2, 202.1, 200.1, 201.9), (ep(9, 46), 201.8, 201.9, 200.1, 200.2)]
    STREAMQ.pop("BECO", None)
    CLOCK["now"] = at(9, 47, 10)
    await engine.manage(CLOCK["now"], cfgs, "09:47", TODAY_S)
    bpos = (await positions({"symbol": "BECO"}))[0]
    check("the engine moved the stop to break-even after +1R and closed there on the next bar",
          bpos["status"] == "CLOSED" and bpos["exit_reason"] == "BREAKEVEN_STOP"
          and bpos["stop_moves"][0]["rule"] == "break-even" and bpos["stop_moves"][0]["to"] >= 200.0 + cps,
          (bpos["status"], bpos.get("exit_reason"), bpos.get("stop_moves")))
    check("the initial stop is kept and R is measured on it",
          bpos["initial_stoploss"] == 198.0 and abs(bpos["r_multiple"] - (bpos["exit_price"] - 200.0) / 2.0) < 1e-3)
    check("a break-even exit nets about zero after every charge", -1.0 < bpos["realized_pnl"] < 6.0, bpos["realized_pnl"])

    section("Square-off at 15:05, failed exit at 15:10, conservative reconciliation")
    add_symbol("SQCO", "99002")
    add_symbol("NOQCO", "99003")
    add_symbol("NODATA", "99004")
    base = {"tier": "A", "exchange": "NSE", "side": "BUY", "direction": "LONG", "qty": 100, "entry_price": 200.0,
            "stoploss": 196.0, "target": 208.0, "initial_risk_ps": 4.0, "capital_deployed": 20000.0, "notional": 20000.0,
            "leverage": 1.0, "status": "OPEN", "opened_on": TODAY_S, "opened_at": at(11, 0), "session": TODAY_S,
            "turnover_cr": 400.0, "checked_through": ep(11, 1), "news_score": 80, "tech_score": 80, "category": "order_win"}
    for sid, sym, tok in (("NEWS-07", "SQCO", "99002"), ("NEWS-08", "NOQCO", "99003"), ("NEWS-04", "NODATA", "99004")):
        key = f"{sid}|{sym}|G-{sym}|{TODAY_S}|T"
        await ledger.insert_position({**base, "_id": ledger.position_id(key), "position_id": ledger.position_id(key),
                                      "entry_key": key, "strategy_id": sid, "symbol": sym, "token": tok,
                                      "group_id": f"G-{sym}"})
    CLOCK["now"] = at(15, 5, 5)
    FULLQ["99002"] = full_quote(203.0, at_=CLOCK["now"])
    FULLQ.pop("99003", None)
    STREAMQ.pop("NOQCO", None)
    await engine.manage(CLOCK["now"], cfgs, "15:05", TODAY_S)
    sq = (await positions({"symbol": "SQCO"}))[0]
    check("square-off closes against a fresh quote", sq["status"] == "CLOSED" and sq["exit_reason"] == "SQUARE_OFF"
          and sq["exit_price"] <= 203.0, (sq["status"], sq.get("exit_price")))
    nq = (await positions({"symbol": "NOQCO"}))[0]
    check("no quote before 15:10: still open, retried, never filled at an invented price", nq["status"] == "OPEN")
    CLOCK["now"] = at(15, 10, 2)
    await engine.manage(CLOCK["now"], cfgs, "15:10", TODAY_S)
    nq = (await positions({"symbol": "NOQCO"}))[0]
    check("still no quote at 15:10 -> EXIT_FAILED (alerted)", nq["status"] == "EXIT_FAILED")
    ledger.invalidate()
    st8 = (await ledger.states(CLOCK["now"]))["NEWS-08"]
    check("an unresolved failed exit blocks that account's entries",
          any("failed exit" in b for b in risk.entry_blocks(st8, config.DEFAULT_RISK, "ANY", "g", CLOCK["now"])))
    BARS["NOQCO"] = [(ep(15, 10), 201.0, 201.5, 199.4, 200.5, 1000), (ep(15, 15), 200.5, 201.0, 199.9, 200.2, 1000),
                     (ep(15, 20), 200.2, 200.4, 199.8, 200.0, 1000), (ep(15, 25), 200.0, 200.3, 199.7, 200.1, 1000)]
    CLOCK["now"] = at(15, 40)
    n_rec = await engine.reconcile_failed(CLOCK["now"])
    nq = (await positions({"symbol": "NOQCO"}))[0]
    check("reconciled at the WORST print after 15:10, less one market-order cost",
          n_rec >= 1 and nq["status"] == "CLOSED" and nq["exit_price"] < 199.4
          and nq["exit_reason"] == "SQUARE_OFF_FAILED_RECONCILED", (nq["status"], nq.get("exit_price")))
    check("booked to the session it belongs to", nq["closed_on"] == TODAY_S)
    nd = (await positions({"symbol": "NODATA"}))[0]
    # NODATA had no quote either, so it failed at 15:10 too; with no bars and no bhavcopy row it must stay failed
    check("without any real price it stays EXIT_FAILED (never invented)", nd["status"] == "EXIT_FAILED", nd["status"])
    os.makedirs(TMP / "nse" / "cm", exist_ok=True)
    (TMP / "nse" / "cm" / f"{TODAY_S}.json").write_text(json.dumps(
        {"d": TODAY_S, "x": {"NODATA": [198.5, 200.0, 40.0, 100000, 1985.0, 5000]}}), encoding="utf-8")
    await engine.reconcile_failed(CLOCK["now"])
    nd = (await positions({"symbol": "NODATA"}))[0]
    check("then NSE's official close (bhavcopy) less one market-order cost", nd["status"] == "CLOSED"
          and nd["exit_price"] < 198.5 and nd["exit_fill"]["basis"] == "NSE bhavcopy closing price", nd.get("exit_fill"))

    section("Main Control: OFF drains - exits only, no new entries")
    from app.services import desk_switches
    reset_engine()
    add_symbol("DRAIN", "99005")
    BARS["DRAIN"] = [(b[0], *b[1:]) for b in BARS["TESTCO"]]
    CLOCK["now"] = at(9, 50)
    rd = raw("DRAIN", "900010", "Bagging/Receiving of orders/contracts", ORDER_TEXT.replace("Test Company", "Drain"),
             at(9, 40), at(9, 40, 30))
    await newsflow.process([rd], CLOCK["now"], config.DEFAULT_GATES)
    add_symbol("HELD", "99006")
    hk = f"NEWS-02|HELD|G-HELD|{TODAY_S}|T"
    await ledger.insert_position({**base, "_id": ledger.position_id(hk), "position_id": ledger.position_id(hk),
                                  "entry_key": hk, "strategy_id": "NEWS-02", "symbol": "HELD", "token": "99006",
                                  "group_id": "G-HELD", "opened_at": at(9, 45), "checked_through": ep(9, 46)})
    # HELD trades through its stop at 10:02 - the drain cycle must still close it
    MINUTES["HELD"] = [(ep(10, 1), 200.0, 200.5, 199.5, 200.0), (ep(10, 2), 199.0, 199.2, 195.5, 195.8)]
    STREAMQ["HELD"] = {"ltp": 195.8, "received_at": at(10, 5, 10).timestamp(),
                       "exchange_at": at(10, 5, 10).timestamp(), "source": "stream"}
    before = len(await positions())
    await DB["desk_switches"].update_one({"_id": config.MODULE_KEY}, {"$set": {"enabled": False}}, upsert=True)
    desk_switches._invalidate()
    check("switched OFF while holding a position -> Stopping (managing open positions)",
          await desk_switches.state(config.MODULE_KEY) == desk_switches.STOPPING)
    CLOCK["now"] = at(10, 5, 10)
    await desk_switches.gated(config.MODULE_KEY, engine.cycle, CLOCK["now"])
    check("while draining: no scan, no queued entry, no new position",
          engine.st["scans_today"] == 0 and not engine.st["pending"] and len(await positions()) == before)
    check("the engine knew it was draining", engine.st["draining"] is True)
    held = (await positions({"_id": ledger.position_id(hk)}))[0]
    check("while draining the open position is still managed: its stop closed it",
          held["status"] == "CLOSED" and held["exit_reason"] == "STOP_LOSS", (held["status"], held.get("exit_reason")))
    left = [(x["strategy_id"], x["symbol"], x["status"]) for x in await positions({"status": {"$in": ["OPEN", "EXIT_FAILED"]}})]
    check("OFF with an unresolved failed exit stays Stopping - it keeps trying to reconcile",
          left == [("NEWS-07", "TESTCO", "EXIT_FAILED")]
          and await desk_switches.state(config.MODULE_KEY) == desk_switches.STOPPING, left)
    # NSE's official close for TESTCO arrives; the next drain cycle after the close reconciles it
    (TMP / "nse" / "cm" / f"{TODAY_S}.json").write_text(json.dumps(
        {"d": TODAY_S, "x": {"NODATA": [198.5, 200.0, 40.0, 100000, 1985.0, 5000],
                             "TESTCO": [113.0, 114.0, 110.0, 900000, 1010.0, 9000]}}), encoding="utf-8")
    CLOCK["now"] = at(15, 40)
    await desk_switches.gated(config.MODULE_KEY, engine.cycle, CLOCK["now"])
    t7 = (await positions({"strategy_id": "NEWS-07", "symbol": "TESTCO"}))[0]
    check("the drain cycle reconciled it at the official close, less one market-order cost",
          t7["status"] == "CLOSED" and t7["exit_reason"] == "SQUARE_OFF_FAILED_RECONCILED" and t7["exit_price"] < 113.0,
          (t7["status"], t7.get("exit_price")))
    check("flat and OFF -> Paused", await desk_switches.state(config.MODULE_KEY) == desk_switches.PAUSED)
    ran = []

    async def _probe(*a):
        ran.append(a)
        return {"ran": True}
    check("Paused: the cycle does not run at all",
          await desk_switches.gated(config.MODULE_KEY, _probe) == {} and not ran)
    await DB["desk_switches"].update_one({"_id": config.MODULE_KEY}, {"$set": {"enabled": True}})
    desk_switches._invalidate()
    check("switched back ON -> Active", await desk_switches.state(config.MODULE_KEY) == desk_switches.ACTIVE)

    section("Emergency square-off (paper) and the daily report")
    key = f"NEWS-05|TESTCO|G-EM|{TODAY_S}|T"
    await ledger.insert_position({**base, "_id": ledger.position_id(key), "position_id": ledger.position_id(key),
                                  "entry_key": key, "strategy_id": "NEWS-05", "symbol": "TESTCO", "token": "99001",
                                  "group_id": "G-EM", "opened_at": at(10, 30)})
    CLOCK["now"] = at(11, 0)
    FULLQ["99001"] = full_quote(201.0, at_=CLOCK["now"])
    em = await engine.emergency_square_off("NEWS-05", "test")
    check("emergency square-off closes against a fresh quote", ledger.position_id(key) in em["closed"] and em["paper_only"])
    await engine.daily_report(TODAY_S, at(15, 45))
    rows = [r async for r in store.coll(store.DAILY).find({"day": TODAY_S})]
    eq = [r async for r in store.coll(store.EQUITY).find({"day": TODAY_S})]
    check("one daily row and one equity point per strategy", len(rows) == 8 and len(eq) == 8, (len(rows), len(eq)))
    r1d = next(r for r in rows if r["strategy_id"] == "NEWS-01")
    check("NEWS-01's day = its closed trade, net", abs(r1d["net"] - pc["realized_pnl"]) < 0.01 and r1d["trades"] == 1)

    section("Leaderboard and analytics")
    ledger.invalidate()
    summ = await ledger.summary(at(15, 50), ttl=0)
    check("eight strategies on the board", len(summ["strategies"]) == 8)
    check("no strategy is called proven on a handful of trades", all(not r["sample_ok"] for r in summ["strategies"])
          and all(r["warnings"] for r in summ["strategies"] if r["trades"]))
    a = await analytics.executed()
    check("analytics read closed paper trades only", a["overall"]["trades"] == len(await positions({"status": "CLOSED"})))
    check("breakdowns by category, score, regime, strategy, side ...",
          {"category", "news_score", "regime", "strategy", "side", "half_day", "rvol", "rsi", "market_cap"} <= set(a["by"]))
    check("small samples are flagged", a["overall"]["small_sample"] is True)
    check("breakdowns also by technical score and hour of entry", {"tech_score", "hour"} <= set(a["by"]))
    check("each slice: expectancy, max drawdown, average return and holding time",
          {"expectancy", "max_drawdown", "avg_return_pct", "avg_holding_min"} <= set(a["overall"]))
    r1_ = summ["strategies"][0]
    check("leaderboard: current drawdown, return on deployed capital, planned R:R, winning / losing days",
          {"current_drawdown", "current_drawdown_pct", "return_on_deployed_pct", "avg_planned_rr", "winning_days",
           "losing_days", "winning_days_pct", "avg_profit_per_day", "avg_daily_return_pct"} <= set(r1_))
    m = await analytics.missed()
    rx = await analytics.reactions()
    check("missed opportunities and reactions are labelled hypothetical",
          "Hypothetical" in m["note"] and "NOT paper trades" in rx["note"])

    section("API routes")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.deps import get_current_user
    from app.api.routes import news_intraday as R
    app = FastAPI()
    app.include_router(R.router)
    app.dependency_overrides[get_current_user] = lambda: {"_id": "test"}
    with TestClient(app) as cl:
        for path in ("/overview", "/news", f"/news/{r1['_id']}", "/scanner", "/scanner/TESTCO", "/leaderboard",
                     "/positions", "/trades", f"/trades/{p['_id']}", "/rejections", "/analytics", "/settings",
                     "/settings/NEWS-01/history", "/daily", "/equity", "/sources", "/health", "/market"):
            r = cl.get("/api/news-intraday" + path)
            check(f"GET {path} -> 200", r.status_code == 200, r.status_code)
        nw = cl.get(f"/api/news-intraday/news?day={TODAY_S}").json()
        tc = [e for e in nw["items"] if e.get("group_id") == p["group_id"]]
        check("news feed rows carry what the scanner and the accounts did with them",
              tc and tc[0]["scan"]["candidate"] is True and {"NEWS-01"} <= {t["strategy_id"] for t in tc[0]["scan"]["traded"]},
              tc[0]["scan"] if tc else None)
        ov = cl.get("/api/news-intraday/overview").json()
        check("overview says PAPER ONLY and shows eight accounts", ov["paper_only"] is True and len(ov["strategies"]) == 8)
        tr = cl.get("/api/news-intraday/trades").json()
        check("trade list carries the money column and the reason", tr["items"] and "realized_pnl" in tr["items"][0]
              and "exit_reason" in tr["items"][0])
        # the overview counts the REAL today; the fixtures sit on their own session day, so add three items on it
        real_today = R._today()
        await store.coll(store.EVENTS).insert_many([
            {"_id": "NT:1", "session_day": real_today, "duplicate_of": None, "tradeable": True,
             "classification": {"direction": 1}, "score_at_receipt": {"total": 84.0}},
            {"_id": "NT:2", "session_day": real_today, "duplicate_of": None, "tradeable": False,
             "classification": {"direction": None}, "score_at_receipt": {"total": 40.0}},
            {"_id": "NT:3", "session_day": real_today, "duplicate_of": "NT:1", "tradeable": True,
             "classification": {"direction": 1}, "score_at_receipt": {"total": 84.0}}])
        nt = cl.get("/api/news-intraday/overview").json().get("news_today") or {}
        await store.coll(store.EVENTS).delete_many({"_id": {"$in": ["NT:1", "NT:2", "NT:3"]}})
        check("overview counts today's news by sentiment and impact (a repeat is not counted)",
              {"total", "positive", "negative", "neutral", "uncertain", "high_impact", "tradeable"} <= set(nt)
              and nt["total"] >= 2 and nt["positive"] >= 1 and nt["uncertain"] >= 1 and nt["high_impact"] >= 1
              and nt["tradeable"] >= 1 and nt["positive"] + nt["negative"] + nt["neutral"] + nt["uncertain"] == nt["total"]
              and nt["total"] - nt["tradeable"] >= 1, nt)
        check("trade list carries whole-filter totals and its filter choices",
              {"net", "gross", "charges", "wins"} <= set(tr.get("sums") or {}) and isinstance(tr.get("sectors"), list)
              and isinstance(tr.get("categories"), list), {k: tr.get(k) for k in ("sums", "sectors", "categories")})
        if tr["total"] <= len(tr["items"]):
            check("whole-filter net equals the sum of the rows",
                  abs(tr["sums"]["net"] - sum(x["realized_pnl"] for x in tr["items"])) < 0.01, tr["sums"])
        won = cl.get("/api/news-intraday/trades?outcome=profit").json()["items"]
        lost = cl.get("/api/news-intraday/trades?outcome=loss").json()["items"]
        check("profit / loss filter", all(x["realized_pnl"] > 0 for x in won) and all(x["realized_pnl"] <= 0 for x in lost)
              and len(won) + len(lost) == tr["total"], (len(won), len(lost), tr["total"]))
        pos_ = cl.get("/api/news-intraday/trades?sentiment=positive&full=true").json()["items"]
        check("sentiment filter reads the recorded classification",
              all(x["evidence"]["news"]["classification"]["direction"] == 1 for x in pos_), len(pos_))
        hi = cl.get("/api/news-intraday/trades?min_news=99.9&min_tech=99.9").json()
        check("score filters", all(x["news_score"] >= 99.9 and x["tech_score"] >= 99.9 for x in hi["items"]), hi["total"])
        check("filter values are validated", cl.get("/api/news-intraday/trades?min_news=101").status_code == 422
              and cl.get("/api/news-intraday/trades?sector=a;b").status_code == 400)
        sg = cl.get("/api/news-intraday/settings").json()
        check("settings list the categories and the kinds of keys",
              "other" in sg["categories"] and len(sg["categories"]) >= 30 and "entry_end" in sg["time_keys"]
              and "allow_short" in sg["bool_keys"] and "allowed_categories" in sg["list_keys"], list(sg))
        hl = cl.get("/api/news-intraday/health").json()
        check("health shows data freshness, the news by status and failed exits",
              {"last_bar_t", "last_eval_at", "last_mark_at"} <= set(hl.get("freshness") or {})
              and isinstance(hl.get("events_by_status_today"), dict) and isinstance(hl.get("failed_exits"), int),
              {k: hl.get(k) for k in ("freshness", "events_by_status_today", "failed_exits")})
        check("bad settings are refused", cl.post("/api/news-intraday/settings/NEWS-01",
                                                  json={"changes": {"risk": {"leverage": 9}}}).status_code == 400)
        check("emergency square-off needs an explicit confirmation",
              cl.post("/api/news-intraday/emergency/square-off", json={}).status_code == 400)
        tg = cl.post("/api/news-intraday/strategies/NEWS-03/toggle", json={"enabled": False})
        check("a strategy can be switched off (new version)", tg.status_code == 200 and tg.json()["enabled"] is False)
        cl.post("/api/news-intraday/strategies/NEWS-03/toggle", json={"enabled": True})
        check("unknown strategy is 404", cl.get("/api/news-intraday/settings/NEWS-99/history").status_code == 404)

    section("Main Control wiring")
    from app.services import module_registry as MR
    m_ = MR.REGISTRY.get(config.MODULE_KEY)
    check("news_intraday is registered with its page and API prefix",
          m_ is not None and m_.href == "/news-intraday" and "/api/news-intraday" in m_.api_prefixes)
    check("its OFF behaviour drains through the module's own probe",
          m_ is not None and m_.drains and "app.services.news_intraday.ledger:open_count" in m_.positions)
    check("the emergency square-off is an EXIT (served while OFF)",
          MR.is_exit("POST", "/api/news-intraday/emergency/square-off"))
    check("settings writes are refused while OFF (a write, not an exit)",
          MR.is_work("POST", "/api/news-intraday/settings/NEWS-01") and not MR.is_exit("POST", "/api/news-intraday/settings/NEWS-01"))
    check("its reads are not 'work' (served while OFF)",
          not any(MR.is_work("GET", "/api/news-intraday/" + x) for x in ("overview", "news", "scanner", "leaderboard",
                                                                          "positions", "trades", "rejections", "analytics",
                                                                          "settings", "health", "daily", "equity", "market")))
    from app.services import strategy_rank_desks as SRD
    check("the leaderboard's Rank reads this module's positions",
          "news-intraday" in SRD.DESKS and SRD.DESKS["news-intraday"].coll == store.POSITIONS)

    check("no order reached the broker", not ORDER_CALLS, ORDER_CALLS)


if __name__ == "__main__":
    pure_checks()
    asyncio.run(db_checks())
    print(f"\ncollector sources: {', '.join(s['id'] + '=' + s['status'] for s in collector.SOURCES[:3])}, ...")
    finish()
