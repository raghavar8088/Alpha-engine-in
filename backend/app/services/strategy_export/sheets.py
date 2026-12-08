"""The worksheets of each report, as tables (Section: columns + rows as dicts). writers.py turns them into files."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from . import metrics as M
from .sources import Dataset
from .spec import REPORTS

NA = None   # a value the records cannot give; written "N/A"


@dataclass
class Col:
    name: str
    kind: str = "text"          # text | int | num | money | pct | ratio | date | datetime | hours | link
    width: int | None = None


@dataclass
class Section:
    title: str | None
    cols: list[Col]
    rows: Any                   # list of dicts, or a generator with n set
    key: str = ""
    heat: bool = False          # profit green / loss red / zero grey fills on the numeric cells
    scale: bool = False         # a red-white-green colour scale (correlations)
    top3: bool = False          # rank columns: 1-3 highlighted
    note: str | None = None
    n: int | None = None        # row count when rows is a generator

    def count(self) -> int:
        return self.n if self.n is not None else len(self.rows)  # type: ignore[arg-type]


@dataclass
class Chart:
    kind: str                   # line | column | area
    title: str
    section: str                # Section.key the data is in
    x: str                      # column name
    ys: list[str]
    sheet: str                  # the sheet it is drawn on
    anchor: str
    y_title: str = ""


@dataclass
class Sheet:
    name: str
    intro: list[str] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    freeze_cols: int = 0


def _d(t: float | None) -> datetime | None:
    return M.ist(t).replace(tzinfo=None) if t is not None else None


def _utc(t: float | None) -> str | None:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t is not None else None


def _pct(x: float | None) -> float | None:
    """percent numbers (12.5) become fractions (0.125): the workbook shows them with a % format."""
    return None if x is None else x / 100.0


def _side(s: Any) -> str:
    return "Short" if (s or 1) < 0 else "Long"


class Build:
    """Everything a report needs, computed once."""

    def __init__(self, ds: Dataset, req: dict, today: str):
        self.ds, self.req, self.today = ds, req, today
        self.cur = ds.currency
        self.money = "money"
        self.every_day = ds.annual_days == 365
        by: dict[str, list[dict]] = {}
        for t in ds.trades:
            by.setdefault(t["strategy"], []).append(t)
        ob: dict[str, list[dict]] = {}
        for t in ds.opens:
            ob.setdefault(t["strategy"], []).append(t)
        keys = list(ds.strategies)
        self.trades_by, self.opens_by = by, ob
        self.m: dict[str, dict] = {}
        for k in keys:
            cap = ds.strategies[k].get("capital")
            if not cap and ds.kind == "rank":
                deps = [t["deployed"] for t in by.get(k, []) + ob.get(k, []) if t.get("deployed")]
                if deps:
                    cap = max(deps)
                    ds.strategies[k]["capital"] = cap
                    ds.strategies[k]["capital_basis"] = "largest position"
            self.m[k] = M.strategy_metrics(by.get(k, []), ob.get(k, []), cap, ds.annual_days, today)
        # strategy selection that needs the numbers
        mode = req["select"]["mode"]
        if mode == "active":
            keys = [k for k in keys if self.m[k]["active"]]
        elif mode == "inactive":
            keys = [k for k in keys if not self.m[k]["active"]]
        elif mode == "profitable":
            keys = [k for k in keys if self.m[k]["net"] > 0]
        elif mode == "losing":
            keys = [k for k in keys if self.m[k]["net"] < 0]
        self.keys = sorted(keys, key=lambda k: (-(self.m[k]["net"]), k))
        ks = set(self.keys)
        self.trades = sorted([t for t in ds.trades if t["strategy"] in ks], key=lambda t: (t["strategy"], M.sort_key(t)))
        self.opens = [t for t in ds.opens if t["strategy"] in ks]
        self.skipped = [t for t in ds.skipped if t["strategy"] in ks]
        self.port_days = M.portfolio_daily({k: self.m[k]["days"] for k in self.keys})
        groups: dict[str, float | None] = {}
        for k in self.keys:
            g = ds.strategies[k].get("capital_group") or k
            c = ds.strategies[k].get("capital")
            groups[g] = max(groups.get(g) or 0.0, c) if c else groups.get(g)
        self.cap_known = [v for v in groups.values() if v]
        self.cap_missing = sum(1 for v in groups.values() if not v)
        self.allocated = sum(self.cap_known) if self.cap_known else None

    # -- helpers -------------------------------------------------------------------------------------------------
    def name(self, k: str) -> str:
        return self.ds.strategies[k].get("name") or k

    def meta(self, k: str) -> dict:
        return self.ds.strategies[k]

    def rank(self, k: str) -> dict:
        return self.ds.ranks.get(k) or {}


# -- the sheets ------------------------------------------------------------------------------------------------------

def leaderboard(b: Build) -> Sheet:
    cols = [Col("Rank", "int"), Col("Strategy ID"), Col("Strategy name", width=34), Col("Description", width=30),
            Col("Category"), Col("Market"), Col("Instrument"), Col("Timeframe"), Col("Strategy source"),
            Col("Source URL", "link"), Col("Original / Mirror"), Col("Status"), Col("Trading mode"),
            Col("Start date", "date"), Col("Last trade date", "date"), Col("Trading days", "int"),
            Col("Calendar days", "int"),
            Col("Initial capital", "money"), Col("Capital basis"), Col("Current equity", "money"),
            Col("Allocated capital", "money"), Col("Max capital deployed", "money"), Col("Avg capital deployed", "money"),
            Col("Available capital", "money"), Col("Margin used", "money"), Col("Capital utilisation %", "pct"),
            Col("Leverage", "ratio"), Col("Position sizing"),
            Col("Gross profit (winning trades)", "money"), Col("Gross loss (losing trades)", "money"),
            Col("Realized P&L", "money"), Col("Unrealized P&L", "money"), Col("Net P&L after charges", "money"),
            Col("Total return %", "pct"), Col("Avg daily P&L", "money"), Col("Avg daily return %", "pct"),
            Col("Avg weekly return %", "pct"), Col("Avg monthly return %", "pct"), Col("Best day", "money"),
            Col("Worst day", "money"), Col("Best trade", "money"), Col("Worst trade", "money"),
            Col("Avg P&L per trade", "money"), Col("Avg winning trade", "money"), Col("Avg losing trade", "money"),
            Col("Total trades", "int"), Col("Closed trades", "int"), Col("Open trades", "int"),
            Col("Winning trades", "int"), Col("Losing trades", "int"), Col("Breakeven trades", "int"),
            Col("Win rate %", "pct"), Col("Loss rate %", "pct"), Col("Long trades", "int"), Col("Short trades", "int"),
            Col("Long win rate %", "pct"), Col("Short win rate %", "pct"), Col("Long P&L", "money"),
            Col("Short P&L", "money"), Col("Max consecutive wins", "int"), Col("Max consecutive losses", "int"),
            Col("Avg holding (hours)", "hours"), Col("Avg trades per day", "num"),
            Col("Winning days", "int"), Col("Losing days", "int"), Col("Breakeven days", "int"),
            Col("Winning days %", "pct"), Col("Losing days %", "pct"), Col("Max consecutive winning days", "int"),
            Col("Max consecutive losing days", "int"), Col("Profitable weeks", "text"), Col("Profitable months", "text"),
            Col("Profit factor", "ratio"), Col("Planned reward:risk (avg)", "ratio"),
            Col("Achieved win:loss size (payoff)", "ratio"), Col("Expectancy per trade", "money"),
            Col("Max drawdown", "money"), Col("Max drawdown %", "pct"), Col("Current drawdown", "money"),
            Col("Longest time under water (trading days)", "int"), Col("Drawdown recovery (trading days)", "int"),
            Col("Sharpe ratio", "ratio"), Col("Sortino ratio", "ratio"), Col("Calmar ratio", "ratio"),
            Col("Recovery factor", "ratio"), Col("Daily return volatility %", "pct"), Col("Max planned risk a trade", "money"),
            Col("Consistency score", "num"), Col("Existing rank score", "num"),
            Col("Total trading cost", "money"), Col("Trades with cost data", "int"),
            Col("Trading cost % of gross P&L", "pct")]
    rows = []
    for k in b.keys:
        m, s, r = b.m[k], b.meta(k), b.rank(k)
        cap = s.get("capital")
        mx = m["max_deployed"]
        rows.append({
            "Rank": r.get("rank"), "Strategy ID": k, "Strategy name": b.name(k), "Description": s.get("description"),
            "Category": s.get("category") or s.get("source"), "Market": s.get("market"),
            "Instrument": s.get("instrument"), "Timeframe": s.get("timeframe"),
            "Strategy source": s.get("channel") or s.get("source"), "Source URL": s.get("source_url"),
            "Original / Mirror": s.get("variant"), "Status": s.get("status") or ("Active" if m["active"] else "Inactive"),
            "Trading mode": b.ds.mode, "Start date": m["first_day"], "Last trade date": m["last_day"],
            "Trading days": m["trading_days"], "Calendar days": m["calendar_days"],
            "Initial capital": cap, "Capital basis": {"page": "the page's own capital", "largest position":
                                                      "largest single position"}.get(s.get("capital_basis") or "",
                                                                                      "the account's capital" if cap else "none"),
            "Current equity": s.get("equity") if s.get("equity") is not None else ((cap + m["net"] + m["unrealized"]) if cap else None),
            "Allocated capital": cap, "Max capital deployed": mx, "Avg capital deployed": m["avg_deployed"],
            "Available capital": s.get("available"), "Margin used": s.get("margin_used"),
            "Capital utilisation %": _pct(100.0 * mx / cap) if mx and cap else None,
            "Leverage": s.get("leverage"), "Position sizing": s.get("sizing"),
            "Gross profit (winning trades)": m["gross_profit"], "Gross loss (losing trades)": m["gross_loss"],
            "Realized P&L": m["realized"], "Unrealized P&L": m["unrealized"], "Net P&L after charges": m["net"],
            "Total return %": _pct(m["return_pct"]), "Avg daily P&L": m["avg_daily_pnl"],
            "Avg daily return %": _pct(m["avg_daily_return"]), "Avg weekly return %": _pct(m["avg_weekly_return"]),
            "Avg monthly return %": _pct(m["avg_monthly_return"]), "Best day": m["best_day"], "Worst day": m["worst_day"],
            "Best trade": m["best_trade"], "Worst trade": m["worst_trade"], "Avg P&L per trade": m["avg_trade"],
            "Avg winning trade": m["avg_win"], "Avg losing trade": m["avg_loss"], "Total trades": m["trades"],
            "Closed trades": m["closed"], "Open trades": m["open"], "Winning trades": m["wins"],
            "Losing trades": m["losses"], "Breakeven trades": m["breakeven"], "Win rate %": _pct(m["win_rate"]),
            "Loss rate %": _pct(m["loss_rate"]), "Long trades": m["long_trades"], "Short trades": m["short_trades"],
            "Long win rate %": _pct(m["long_win_rate"]), "Short win rate %": _pct(m["short_win_rate"]),
            "Long P&L": m["long_pnl"], "Short P&L": m["short_pnl"], "Max consecutive wins": m["max_win_streak"],
            "Max consecutive losses": m["max_loss_streak"], "Avg holding (hours)": m["avg_hold_h"],
            "Avg trades per day": m["trades_per_day"], "Winning days": m["win_days"], "Losing days": m["loss_days"],
            "Breakeven days": m["flat_days"], "Winning days %": _pct(m["win_days_pct"]),
            "Losing days %": _pct(m["loss_days_pct"]), "Max consecutive winning days": m["max_win_days"],
            "Max consecutive losing days": m["max_loss_days"],
            "Profitable weeks": f"{m['profitable_weeks']} of {m['weeks']}" if m["weeks"] else None,
            "Profitable months": f"{m['profitable_months']} of {m['months']}" if m["months"] else None,
            "Profit factor": m["profit_factor"], "Planned reward:risk (avg)": m["planned_rr"],
            "Achieved win:loss size (payoff)": m["payoff"], "Expectancy per trade": m["expectancy"],
            "Max drawdown": m["max_dd"], "Max drawdown %": _pct(m["max_dd_pct"]), "Current drawdown": m["current_dd"],
            "Longest time under water (trading days)": m["dd_days"], "Drawdown recovery (trading days)": m["recovery_days"],
            "Sharpe ratio": m["sharpe"], "Sortino ratio": m["sortino"], "Calmar ratio": m["calmar"],
            "Recovery factor": m["recovery_factor"], "Daily return volatility %": _pct(m["volatility"]),
            "Max planned risk a trade": m["max_risk"], "Consistency score": m["consistency"],
            "Existing rank score": r.get("score"), "Total trading cost": m["fees_total"],
            "Trades with cost data": m["fees_known"], "Trading cost % of gross P&L": _pct(m["cost_pct_gross"]),
        })
    return Sheet("Leaderboard", [f"Every selected strategy, {len(rows)} of them, sorted by net P&L. Rank is the "
                                 "board's own Rank where it has one."],
                 [Section(None, cols, rows, key="leaderboard")], freeze_cols=3)


TRADE_COLS = [
    Col("Trade ID"), Col("Strategy ID"), Col("Strategy name", width=30), Col("Account"), Col("Book / desk"),
    Col("Paper / Live"), Col("Market"), Col("Exchange"), Col("Instrument"), Col("Symbol"), Col("Expiry"),
    Col("Strike", "num"), Col("Option type"), Col("Long / Short"), Col("Order type"), Col("Entry date", "date"),
    Col("Entry time (IST)", "datetime"), Col("Entry price", "num"), Col("Exit date", "date"),
    Col("Exit time (IST)", "datetime"), Col("Exit price", "num"), Col("Quantity", "num"), Col("Lots", "num"),
    Col("Contract size", "num"), Col("Leverage", "ratio"), Col("Trade value", "money"), Col("Margin used", "money"),
    Col("Capital deployed", "money"), Col("Initial stop-loss", "num"), Col("Final stop-loss", "num"),
    Col("Trailing stop-loss", "num"), Col("Target price", "num"), Col("Planned risk", "money"),
    Col("Planned reward", "money"), Col("Planned reward:risk", "ratio"), Col("Actual R (net)", "ratio"),
    Col("Highest price", "num"), Col("Lowest price", "num"), Col("MFE", "num"), Col("MAE", "num"),
    Col("Gross P&L", "money"), Col("Fees and charges", "money"), Col("Funding", "money"), Col("Taxes", "money"),
    Col("Slippage", "money"), Col("Net P&L", "money"), Col("Return %", "pct"), Col("Cumulative P&L", "money"),
    Col("Account balance after trade", "money"), Col("Holding (hours)", "hours"), Col("Entry signal"),
    Col("Exit reason"), Col("Exit type"), Col("Status"), Col("Order ID"), Col("Remarks", width=30),
    Col("Day counted"), Col("Provisional"), Col("P&L currency"), Col("Price currency"), Col("FX rate", "num"),
    Col("Entry (UTC)"), Col("Exit (UTC)"), Col("Original record (JSON)", width=40),
]


def _exit_type(reason: Any) -> str | None:
    r = str(reason or "").lower()
    if not r:
        return None
    if "stop" in r or r in ("sl", "venue stop"):
        return "Stop-loss hit"
    if "target" in r or "tp" in r or "take" in r:
        return "Target hit"
    if "manual" in r or "owner" in r or "close now" in r or "flatten" in r:
        return "Manual exit"
    if "time" in r or "session" in r or "eod" in r or "square" in r or "expiry" in r:
        return "Time exit"
    return "Other (" + str(reason)[:40] + ")"


def _fee_part(t: dict, *words: str) -> float | None:
    vals = [v for k, v in (t.get("fee_parts") or {}).items() if any(w in k.lower() for w in words)]
    return sum(vals) if vals else None


def trade_rows(b: Build):
    """One row a trade (a generator: a big board's history is written as it is produced, never held twice)."""
    import json
    cum: dict[str, float] = {}
    for t in b.trades + sorted(b.opens, key=lambda x: (x["strategy"], x.get("entry_t") or 0)):
        k = t["strategy"]
        net = t.get("net")
        cap = b.meta(k).get("capital")
        if net is not None:
            cum[k] = cum.get(k, 0.0) + net
        dep = t.get("deployed") or t.get("margin") or t.get("value")
        yield {
            "Trade ID": t.get("trade_id"), "Strategy ID": k, "Strategy name": b.name(k), "Account": t.get("account"),
            "Book / desk": t.get("book"), "Paper / Live": t.get("mode"), "Market": t.get("market"),
            "Exchange": t.get("exchange"), "Instrument": t.get("instrument"), "Symbol": t.get("symbol"),
            "Expiry": t.get("expiry"), "Strike": t.get("strike"), "Option type": t.get("option_type"),
            "Long / Short": _side(t.get("side")), "Order type": t.get("order_type"),
            "Entry date": M.ist(t["entry_t"]).date().isoformat() if t.get("entry_t") else None,
            "Entry time (IST)": _d(t.get("entry_t")), "Entry price": t.get("entry"),
            "Exit date": M.ist(t["exit_t"]).date().isoformat() if t.get("exit_t") else None,
            "Exit time (IST)": _d(t.get("exit_t")), "Exit price": t.get("exit"), "Quantity": t.get("qty"),
            "Lots": t.get("lots"), "Contract size": t.get("contract_size"), "Leverage": t.get("leverage"),
            "Trade value": t.get("value"), "Margin used": t.get("margin"), "Capital deployed": t.get("deployed"),
            "Initial stop-loss": t.get("stop"), "Final stop-loss": t.get("final_stop"),
            "Trailing stop-loss": t.get("trail_stop"), "Target price": t.get("target"),
            "Planned risk": t.get("planned_risk"), "Planned reward": t.get("planned_reward"),
            "Planned reward:risk": t.get("planned_rr"), "Actual R (net)": t.get("actual_r"),
            "Highest price": t.get("high"), "Lowest price": t.get("low"), "MFE": t.get("mfe"), "MAE": t.get("mae"),
            "Gross P&L": t.get("gross"), "Fees and charges": t.get("fees"), "Funding": _fee_part(t, "funding"),
            "Taxes": _fee_part(t, "gst", "stt", "ctt", "tax", "stamp"), "Slippage": t.get("slippage"),
            "Net P&L": net if net is not None else None,
            "Return %": _pct(100.0 * net / dep) if net is not None and dep else None,
            "Cumulative P&L": cum.get(k) if net is not None else None,
            "Account balance after trade": (cap + cum[k]) if cap and net is not None else None,
            "Holding (hours)": ((t["exit_t"] - t["entry_t"]) / 3600.0) if t.get("exit_t") and t.get("entry_t") else None,
            "Entry signal": t.get("entry_reason"), "Exit reason": t.get("reason"),
            "Exit type": None if net is None else _exit_type(t.get("reason")),
            "Status": ("OPEN - unrealized " + (f"{t['unrealized']:.2f}" if t.get("unrealized") is not None else "N/A"))
            if net is None and t.get("status") not in ("skipped",) else t.get("status"),
            "Order ID": t.get("order_id"), "Remarks": t.get("remarks"), "Day counted": t.get("day"),
            "Provisional": "yes (session not final)" if t.get("provisional") else None,
            "P&L currency": t.get("currency") or b.cur, "Price currency": t.get("price_currency"),
            "FX rate": t.get("fx_rate"), "Entry (UTC)": _utc(t.get("entry_t")), "Exit (UTC)": _utc(t.get("exit_t")),
            "Original record (JSON)": json.dumps(t.get("raw") or {}, default=str)[:30000],
        }


def trades_sheet(b: Build) -> Sheet:
    rows = trade_rows(b)
    return Sheet("Trade History", [f"{len(b.trades)} closed trades and {len(b.opens)} open ones, every one in the "
                                   "date range, read from the database (no page limit). Times are IST; the UTC columns "
                                   "keep the original timestamps."],
                 [Section(None, TRADE_COLS, rows, key="trades", n=len(b.trades) + len(b.opens))], freeze_cols=3)


def fills_sheet(b: Build) -> Sheet | None:
    rows = []
    for t in b.trades + b.opens:
        for f in t.get("fills") or []:
            rows.append({"Trade ID": t.get("trade_id"), "Strategy ID": t["strategy"], "Strategy name": b.name(t["strategy"]),
                         "Leg": f.get("leg"), "Order ID": f.get("order_id"), "State": f.get("state"),
                         "Filled quantity": f.get("filled"), "Average price": f.get("price"),
                         "Commission": f.get("commission"), "Time (IST)": _d(f.get("time")),
                         "Time (UTC)": _utc(f.get("time")), "Basis": f.get("basis")})
    if not rows:
        return None
    cols = [Col("Trade ID"), Col("Strategy ID"), Col("Strategy name", width=30), Col("Leg"), Col("Order ID"),
            Col("State"), Col("Filled quantity", "num"), Col("Average price", "num"), Col("Commission", "money"),
            Col("Time (IST)", "datetime"), Col("Time (UTC)"), Col("Basis")]
    return Sheet("Order Fills", ["Each order fill the desk recorded: the entry order's average fill, then the exit."],
                 [Section(None, cols, rows, key="fills")], freeze_cols=2)


def daily_sheet(b: Build) -> Sheet:
    cols = [Col("Date", "date"), Col("Day"), Col("Strategy ID"), Col("Strategy name", width=30),
            Col("Opening capital", "money"), Col("Capital deployed", "money"), Col("Closing equity", "money"),
            Col("Trades", "int"), Col("Winning trades", "int"), Col("Losing trades", "int"), Col("Win rate %", "pct"),
            Col("Gross P&L", "money"), Col("Charges", "money"), Col("Net realized P&L", "money"),
            Col("Unrealized P&L", "money"), Col("Daily return %", "pct"), Col("Cumulative P&L", "money"),
            Col("Cumulative return %", "pct"), Col("Drawdown from peak", "money"), Col("Drawdown %", "pct"),
            Col("Max intraday drawdown (realized)", "money"), Col("Day type"), Col("Winning streak (days)", "int"),
            Col("Losing streak (days)", "int")]
    rows = []
    for k in b.keys:
        m = b.m[k]
        days = m["days"]
        if not days:
            continue
        cap = b.meta(k).get("capital")
        cum, peak = 0.0, (cap or 0.0)
        ws = ls = 0
        for d in M.calendar_days(min(days), max(days), b.every_day):
            x = days.get(d)
            open_cap = (cap + cum) if cap else None
            if x:
                cum += x["net"]
                if x["net"] > 0:
                    ws, ls, kind = ws + 1, 0, "Winning day"
                elif x["net"] < 0:
                    ws, ls, kind = 0, ls + 1, "Losing day"
                else:
                    ws, ls, kind = 0, 0, "Breakeven day"
                run = lo = hi = 0.0
                intraday = 0.0
                for v in x["seq"]:
                    run += v
                    hi = max(hi, run)
                    intraday = max(intraday, hi - run)
                    lo = min(lo, run)
            else:
                kind = "No-trade day"
            eq = (cap or 0.0) + cum
            peak = max(peak, eq)
            rows.append({
                "Date": d, "Day": M.WEEKDAYS[date.fromisoformat(d).weekday()], "Strategy ID": k, "Strategy name": b.name(k),
                "Opening capital": open_cap, "Capital deployed": x["deployed"] if x else None,
                "Closing equity": (cap + cum) if cap else None, "Trades": x["trades"] if x else 0,
                "Winning trades": x["wins"] if x else 0, "Losing trades": x["losses"] if x else 0,
                "Win rate %": _pct(100.0 * x["wins"] / x["trades"]) if x and x["trades"] else None,
                "Gross P&L": x["gross"] if x and x["gross_known"] else None,
                "Charges": x["fees"] if x and x["fees_known"] else None, "Net realized P&L": x["net"] if x else 0.0,
                "Unrealized P&L": m["unrealized"] if d == b.today and m["open"] else None,
                "Daily return %": _pct(100.0 * x["net"] / cap) if x and cap else (0.0 if cap else None),
                "Cumulative P&L": cum, "Cumulative return %": _pct(100.0 * cum / cap) if cap else None,
                "Drawdown from peak": peak - eq, "Drawdown %": _pct(100.0 * (peak - eq) / peak) if cap and peak > 0 else None,
                "Max intraday drawdown (realized)": intraday if x else None, "Day type": kind,
                "Winning streak (days)": ws, "Losing streak (days)": ls,
            })
    intro = ["One row per strategy per day from its first trading day to its last" +
             ("" if b.every_day else " (Saturdays and Sundays, with no Indian session, left out)") +
             ". A no-trade day shows zero. Historical unrealized P&L is not stored: only today's row carries it."]
    intro.append("The charts at the right: every selected strategy's closed trades added up per day (each trade once).")
    charts = [Chart("column", "Daily net P&L (all selected strategies)", "pday", "Date", ["Net P&L"],
                    "Daily Performance", "Z7", b.cur)]
    if b.allocated:
        charts.append(Chart("line", "Daily return % (all selected strategies)", "pday", "Date", ["Daily return %"],
                            "Daily Performance", "Z25", "%"))
    return Sheet("Daily Performance", intro, [Section(None, cols, rows, key="daily", heat=False)], charts, freeze_cols=4)


def portfolio_sheet(b: Build) -> Sheet:
    cols = [Col("Date", "date"), Col("Trades", "int"), Col("Winning trades", "int"), Col("Net P&L", "money"),
            Col("Cumulative P&L", "money"), Col("Equity", "money"), Col("Drawdown", "money"), Col("Drawdown %", "pct"),
            Col("Daily return %", "pct")]
    base = b.allocated or 0.0
    rows, cum, peak = [], 0.0, base
    for d, x in b.port_days.items():
        cum += x["net"]
        eq = base + cum
        peak = max(peak, eq)
        rows.append({"Date": d, "Trades": x["trades"], "Winning trades": x["wins"], "Net P&L": x["net"],
                     "Cumulative P&L": cum, "Equity": eq if b.allocated else None, "Drawdown": peak - eq,
                     "Drawdown %": _pct(100.0 * (peak - eq) / peak) if b.allocated and peak > 0 else None,
                     "Daily return %": _pct(100.0 * x["net"] / b.allocated) if b.allocated else None})
    months: dict[str, list[float]] = {}
    for d, x in b.port_days.items():
        v = months.setdefault(d[:7], [0.0, 0])
        v[0] += x["net"]
        v[1] += x["trades"]
    mcols = [Col("Month"), Col("Net P&L", "money"), Col("Trades", "int"), Col("Return %", "pct")]
    mrows = [{"Month": mo, "Net P&L": v[0], "Trades": v[1],
              "Return %": _pct(100.0 * v[0] / b.allocated) if b.allocated else None} for mo, v in months.items()]
    return Sheet("Portfolio Daily", ["Every selected strategy's closed trades added up per day (each trade counted "
                                     "once). Equity starts at the total allocated capital, each capital pool once."],
                 [Section("Portfolio by day", cols, rows, key="pday"),
                  Section("Portfolio by month", mcols, mrows, key="pmonth")],
                 [Chart("line", "Portfolio equity" if b.allocated else "Portfolio cumulative net P&L", "pday", "Date",
                        ["Equity" if b.allocated else "Cumulative P&L"], "Portfolio Daily", "L3", b.cur),
                  Chart("column", "Daily net P&L", "pday", "Date", ["Net P&L"], "Portfolio Daily", "L21", b.cur),
                  Chart("area", "Underwater: drawdown from the peak", "pday", "Date", ["Drawdown"], "Portfolio Daily",
                        "L39", b.cur)] +
                 ([Chart("line", "Daily return %", "pday", "Date", ["Daily return %"], "Portfolio Daily", "L57", "%")]
                  if b.allocated else []) +
                 [Chart("column", "Monthly net P&L", "pmonth", "Month", ["Net P&L"], "Portfolio Daily", "L75", b.cur)])


def weekly_sheet(b: Build) -> Sheet:
    cols = [Col("Week start", "date"), Col("Week end", "date"), Col("Strategy ID"), Col("Strategy name", width=30),
            Col("Trading days", "int"), Col("Trades", "int"), Col("Winning days", "int"), Col("Losing days", "int"),
            Col("Weekly net P&L", "money"), Col("Weekly return %", "pct"), Col("Weekly max drawdown", "money"),
            Col("Cumulative P&L", "money"), Col("Cumulative return %", "pct")]
    rows = []
    for k in b.keys:
        days = b.m[k]["days"]
        cap = b.meta(k).get("capital")
        weeks: dict[str, list[str]] = {}
        for d in sorted(days):
            dd = date.fromisoformat(d)
            weeks.setdefault((dd - timedelta(days=dd.weekday())).isoformat(), []).append(d)
        cum = 0.0
        peak = cap or 0.0
        for wk, ds_ in weeks.items():
            net = sum(days[d]["net"] for d in ds_)
            wdd = 0.0
            for d in ds_:
                cum += days[d]["net"]
                eq = (cap or 0.0) + cum
                peak = max(peak, eq)
                wdd = max(wdd, peak - eq)
            rows.append({"Week start": wk, "Week end": (date.fromisoformat(wk) + timedelta(days=6)).isoformat(),
                         "Strategy ID": k, "Strategy name": b.name(k), "Trading days": len(ds_),
                         "Trades": sum(days[d]["trades"] for d in ds_),
                         "Winning days": sum(1 for d in ds_ if days[d]["net"] > 0),
                         "Losing days": sum(1 for d in ds_ if days[d]["net"] < 0), "Weekly net P&L": net,
                         "Weekly return %": _pct(100.0 * net / cap) if cap else None, "Weekly max drawdown": wdd,
                         "Cumulative P&L": cum, "Cumulative return %": _pct(100.0 * cum / cap) if cap else None})
    return Sheet("Weekly Performance", ["Monday-to-Sunday weeks in which the strategy closed a trade."],
                 [Section(None, cols, rows, key="weekly")], freeze_cols=4)


def monthly_sheets(b: Build) -> list[Sheet]:
    cols = [Col("Month"), Col("Strategy ID"), Col("Strategy name", width=30), Col("Opening capital", "money"),
            Col("Closing equity", "money"), Col("Trading days", "int"), Col("Trades", "int"), Col("Win rate %", "pct"),
            Col("Winning days", "int"), Col("Losing days", "int"), Col("Gross P&L", "money"),
            Col("Total expenses", "money"), Col("Net P&L", "money"), Col("Monthly return %", "pct"),
            Col("Monthly max drawdown", "money"), Col("Cumulative return %", "pct"), Col("Cumulative P&L", "money")]
    rows = []
    heat_ret: dict[str, dict[str, float | None]] = {}
    heat_pnl: dict[str, dict[str, float]] = {}
    all_months: set[str] = set()
    for k in b.keys:
        days = b.m[k]["days"]
        cap = b.meta(k).get("capital")
        months: dict[str, list[str]] = {}
        for d in sorted(days):
            months.setdefault(d[:7], []).append(d)
        cum, peak = 0.0, cap or 0.0
        for mo, ds_ in months.items():
            open_cum = cum
            mdd = 0.0
            for d in ds_:
                cum += days[d]["net"]
                eq = (cap or 0.0) + cum
                peak = max(peak, eq)
                mdd = max(mdd, peak - eq)
            net = cum - open_cum
            n = sum(days[d]["trades"] for d in ds_)
            w = sum(days[d]["wins"] for d in ds_)
            known = all(days[d]["gross_known"] for d in ds_)
            fees = sum(days[d]["fees"] for d in ds_) if any(days[d]["fees_known"] for d in ds_) else None
            all_months.add(mo)
            heat_pnl.setdefault(k, {})[mo] = net
            heat_ret.setdefault(k, {})[mo] = _pct(100.0 * net / cap) if cap else None
            rows.append({"Month": mo, "Strategy ID": k, "Strategy name": b.name(k),
                         "Opening capital": (cap + open_cum) if cap else None, "Closing equity": (cap + cum) if cap else None,
                         "Trading days": len(ds_), "Trades": n, "Win rate %": _pct(100.0 * w / n) if n else None,
                         "Winning days": sum(1 for d in ds_ if days[d]["net"] > 0),
                         "Losing days": sum(1 for d in ds_ if days[d]["net"] < 0),
                         "Gross P&L": sum(days[d]["gross"] for d in ds_) if known else None, "Total expenses": fees,
                         "Net P&L": net, "Monthly return %": _pct(100.0 * net / cap) if cap else None,
                         "Monthly max drawdown": mdd, "Cumulative return %": _pct(100.0 * cum / cap) if cap else None,
                         "Cumulative P&L": cum})
    mlist = sorted(all_months)
    hcols = [Col("Strategy ID"), Col("Strategy name", width=30)] + [Col(mo, "pct", 9) for mo in mlist]
    hrows = [{"Strategy ID": k, "Strategy name": b.name(k), **heat_ret.get(k, {})} for k in b.keys]
    pcols = [Col("Strategy ID"), Col("Strategy name", width=30)] + [Col(mo, "money", 12) for mo in mlist]
    prows = [{"Strategy ID": k, "Strategy name": b.name(k), **heat_pnl.get(k, {})} for k in b.keys]
    return [Sheet("Monthly Performance", ["Calendar months in which the strategy closed a trade."],
                  [Section(None, cols, rows, key="monthly")], freeze_cols=3),
            Sheet("Monthly Heatmap", ["Green: profit, red: loss, grey: breakeven. A blank cell: no closed trade "
                                      "that month (N/A: the strategy has no capital basis for a return)."],
                  [Section("Monthly return %", hcols, hrows, key="heat_ret", heat=True),
                   Section("Monthly net P&L", pcols, prows, key="heat_pnl", heat=True)], freeze_cols=2)]


def equity_sheets(b: Build) -> list[Sheet]:
    cols = [Col("Time (IST)", "datetime"), Col("Strategy ID"), Col("Strategy name", width=30),
            Col("Initial capital", "money"), Col("Realized P&L", "money"), Col("Unrealized P&L", "money"),
            Col("Equity", "money"), Col("Peak equity", "money"), Col("Drawdown", "money"), Col("Drawdown %", "pct"),
            Col("Cumulative return %", "pct"), Col("Point")]
    rows = []
    for k in b.keys:
        cap = b.meta(k).get("capital")
        base = cap or 0.0
        cum, peak = 0.0, base
        for t in b.trades_by.get(k, []):
            if t["strategy"] != k:
                continue
            cum += float(t.get("net") or 0.0)
            eq = base + cum
            peak = max(peak, eq)
            rows.append({"Time (IST)": _d(t.get("exit_t")) or t.get("day"), "Strategy ID": k, "Strategy name": b.name(k),
                         "Initial capital": cap, "Realized P&L": cum, "Unrealized P&L": None,
                         "Equity": eq if cap else None, "Peak equity": peak if cap else None, "Drawdown": peak - eq,
                         "Drawdown %": _pct(100.0 * (peak - eq) / peak) if cap and peak > 0 else None,
                         "Cumulative return %": _pct(100.0 * cum / cap) if cap else None, "Point": "trade close"})
        m = b.m[k]
        if m["open"]:
            eq = base + cum + m["unrealized"]
            rows.append({"Time (IST)": _d(b.ds.snapshot_at), "Strategy ID": k, "Strategy name": b.name(k),
                         "Initial capital": cap, "Realized P&L": cum, "Unrealized P&L": m["unrealized"],
                         "Equity": eq if cap else None, "Peak equity": max(peak, eq) if cap else None,
                         "Drawdown": max(peak, eq) - eq, "Drawdown %": None,
                         "Cumulative return %": _pct(100.0 * (cum + m["unrealized"]) / cap) if cap else None,
                         "Point": "now, with open trades at their last mark"})
    charts = [Chart("line", "Portfolio equity, day by day" if b.allocated else "Portfolio cumulative net P&L, day by day",
                    "pday", "Date", ["Equity" if b.allocated else "Cumulative P&L"], "Equity Curve", "N7", b.cur),
              Chart("area", "Underwater: drawdown from the peak", "pday", "Date", ["Drawdown"], "Equity Curve", "N25",
                    b.cur)]
    out = [Sheet("Equity Curve", ["Each strategy's equity after every closed trade (capital + cumulative realized net "
                                  "P&L), and now with its open trades. The charts at the right use the portfolio's daily "
                                  "equity (one strategy selected: that strategy's)."],
                 [Section(None, cols, rows, key="equity")], charts, freeze_cols=3)]
    stored = [r for r in b.ds.equity_records if r[0] in set(b.keys)]
    if stored:
        scol = [Col("Time (IST)", "datetime"), Col("Strategy ID"), Col("Strategy name", width=30), Col("Equity (stored)", "money")]
        srows = [{"Time (IST)": _d(t), "Strategy ID": k, "Strategy name": b.name(k), "Equity (stored)": eq}
                 for k, t, eq in stored]
        out.append(Sheet("Stored Equity", ["The paper account's own equity record as the desk stored it (marked to "
                                           "market at each point; the whole account, all its markets)."],
                         [Section(None, scol, srows, key="stored_eq")]))
    return out


def open_sheet(b: Build) -> Sheet:
    cols = [Col("Strategy ID"), Col("Strategy name", width=30), Col("Trade ID"), Col("Symbol"), Col("Direction"),
            Col("Entry price", "num"), Col("Current price", "num"), Col("Quantity", "num"), Col("Lots", "num"),
            Col("Leverage", "ratio"), Col("Margin used", "money"), Col("Stop-loss", "num"), Col("Target", "num"),
            Col("Unrealized P&L", "money"), Col("Unrealized return %", "pct"), Col("Opened (IST)", "datetime"),
            Col("Holding (hours)", "hours"), Col("Liquidation price", "num"), Col("Last price update (IST)", "datetime"),
            Col("Book / desk")]
    rows = []
    now = b.ds.snapshot_at
    for t in sorted(b.opens, key=lambda x: (x["strategy"], x.get("entry_t") or 0)):
        base = t.get("margin") or t.get("deployed") or t.get("value")
        u = t.get("unrealized")
        rows.append({"Strategy ID": t["strategy"], "Strategy name": b.name(t["strategy"]), "Trade ID": t.get("trade_id"),
                     "Symbol": t.get("symbol"), "Direction": _side(t.get("side")), "Entry price": t.get("entry"),
                     "Current price": t.get("last"), "Quantity": t.get("qty"), "Lots": t.get("lots"),
                     "Leverage": t.get("leverage"), "Margin used": t.get("margin"), "Stop-loss": t.get("final_stop"),
                     "Target": t.get("target"), "Unrealized P&L": u,
                     "Unrealized return %": _pct(100.0 * u / base) if u is not None and base else None,
                     "Opened (IST)": _d(t.get("entry_t")),
                     "Holding (hours)": (now - t["entry_t"]) / 3600.0 if t.get("entry_t") else None,
                     "Liquidation price": None, "Last price update (IST)": _d(t.get("updated_t")),
                     "Book / desk": t.get("book")})
    return Sheet("Open Positions", [f"{len(rows)} open trades at the export time. Liquidation prices are not stored "
                                    "by these desks (N/A)."], [Section(None, cols, rows, key="open")], freeze_cols=2)


def config_sheet(b: Build) -> Sheet:
    import json
    cols = [Col("Strategy ID"), Col("Strategy name", width=30), Col("Version"), Col("Description", width=30),
            Col("Entry rules", width=30), Col("Exit rules", width=30), Col("Indicators"), Col("Indicator parameters"),
            Col("Timeframe"), Col("Stop-loss rules"), Col("Target rules"), Col("Trailing stop rules"),
            Col("Breakeven rules"), Col("Risk management"), Col("Position sizing"), Col("Capital allocation", "money"),
            Col("Leverage", "ratio"), Col("Max simultaneous positions (observed)", "int"), Col("Max daily loss"),
            Col("Session timings"), Col("Source and links"), Col("Activation date"), Col("Status"),
            Col("Recorded settings (JSON)", width=50)]
    rows = []
    rules_na = "N/A: not in the trade records (see the strategy's card in the app)"
    for k in b.keys:
        s = b.meta(k)
        cfg = s.get("config") or {}
        obs = _max_concurrent(b.trades_by.get(k, []) + b.opens_by.get(k, []))
        rows.append({"Strategy ID": k, "Strategy name": b.name(k), "Version": None,
                     "Description": s.get("description"), "Entry rules": rules_na, "Exit rules": rules_na,
                     "Indicators": None, "Indicator parameters": None, "Timeframe": s.get("timeframe"),
                     "Stop-loss rules": "a stop price is stored on each trade" if any(t.get("stop") is not None for t in b.trades_by.get(k, [])) else None,
                     "Target rules": "a target price is stored on each trade" if any(t.get("target") is not None for t in b.trades_by.get(k, [])) else None,
                     "Trailing stop rules": None, "Breakeven rules": None,
                     "Risk management": cfg.get("desk risk a trade (USD)") and f"desk risk {cfg.get('desk risk a trade (USD)')} USD a trade",
                     "Position sizing": s.get("sizing"), "Capital allocation": s.get("capital"), "Leverage": s.get("leverage"),
                     "Max simultaneous positions (observed)": obs,
                     "Max daily loss": (f"{cfg.get('desk daily stop (USD)')} USD (desk daily stop)"
                                        if cfg.get("desk daily stop (USD)") else None),
                     "Session timings": None, "Source and links": s.get("channel") or s.get("source"),
                     "Activation date": s.get("activated") or b.m[k]["first_day"], "Status": s.get("status"),
                     "Recorded settings (JSON)": json.dumps(cfg, default=str)[:30000] if cfg else None})
    secs = [Section(None, cols, rows, key="config")]
    if b.ds.change_log:
        keys = sorted({kk for e in b.ds.change_log for kk in e})
        secs.append(Section("Configuration change history (the desk's own log)", [Col(x, width=22) for x in keys],
                            b.ds.change_log, key="changes"))
    return Sheet("Configuration", ["What the records hold about each strategy's setup. No credentials are ever "
                                   "exported. Rules the records do not hold are marked N/A."], secs, freeze_cols=2)


def _max_concurrent(ts: list[dict]) -> int | None:
    ev = []
    for t in ts:
        if t.get("entry_t") is None:
            continue
        ev.append((t["entry_t"], 1))
        if t.get("exit_t") is not None:
            ev.append((t["exit_t"], -1))
    if not ev:
        return None
    cur = best = 0
    for _, d in sorted(ev, key=lambda x: (x[0], x[1])):
        cur += d
        best = max(best, cur)
    return best


def risk_sheet(b: Build) -> Sheet:
    cols = [Col("Strategy ID"), Col("Strategy name", width=30), Col("Max capital exposure", "money"),
            Col("Avg capital exposure", "money"), Col("Max drawdown", "money"), Col("Max drawdown %", "pct"),
            Col("Drawdown duration (trading days)", "int"), Col("Recovery duration (trading days)", "int"),
            Col("Worst trade", "money"), Col("Worst day", "money"), Col("Worst week", "money"), Col("Worst month", "money"),
            Col("Daily return volatility %", "pct"), Col("Max consecutive losses", "int"),
            Col("Share of profit from best 5 trades %", "pct"), Col("Sharpe ratio", "ratio"),
            Col("Risk-adjusted rank", "int"), Col("Trading days", "int")]
    order = sorted(b.keys, key=lambda k: (b.m[k]["sharpe"] is None, -(b.m[k]["sharpe"] or 0)))
    ra = {k: i + 1 for i, k in enumerate(order) if b.m[k]["sharpe"] is not None}
    rows = []
    for k in order:
        m = b.m[k]
        rows.append({"Strategy ID": k, "Strategy name": b.name(k), "Max capital exposure": m["max_deployed"],
                     "Avg capital exposure": m["avg_deployed"], "Max drawdown": m["max_dd"],
                     "Max drawdown %": _pct(m["max_dd_pct"]), "Drawdown duration (trading days)": m["dd_days"],
                     "Recovery duration (trading days)": m["recovery_days"], "Worst trade": m["worst_trade"],
                     "Worst day": m["worst_day"], "Worst week": min(m["weeks_map"].values()) if m["weeks_map"] else None,
                     "Worst month": min(m["months_map"].values()) if m["months_map"] else None,
                     "Daily return volatility %": _pct(m["volatility"]), "Max consecutive losses": m["max_loss_streak"],
                     "Share of profit from best 5 trades %": _pct(m["top5_share"]), "Sharpe ratio": m["sharpe"],
                     "Risk-adjusted rank": ra.get(k), "Trading days": m["trading_days"]})
    secs = [Section(None, cols, rows, key="risk")]
    # correlation of aligned daily returns (net P&L by day), the 40 strategies with the most trading days
    top = [k for k in sorted(b.keys, key=lambda k: -b.m[k]["trading_days"]) if b.m[k]["trading_days"] >= 5][:40]
    if len(top) >= 2:
        series = {k: {d: x["net"] for d, x in b.m[k]["days"].items()} for k in top}
        ccols = [Col("Strategy ID")] + [Col(k, "ratio", 10) for k in top]
        crows = [{"Strategy ID": a, **{c: M.correlation(series[a], series[c]) for c in top}} for a in top]
        secs.append(Section("Correlation of daily P&L (days both traded; at least 5 in common, else N/A)", ccols, crows,
                            key="corr", scale=True))
    return Sheet("Risk Analysis", ["Risk-adjusted rank: by Sharpe ratio (at least 10 trading days; else N/A)."],
                 secs, freeze_cols=2)


def time_sheet(b: Build) -> Sheet:
    cols = [Col("Group"), Col("Trades", "int"), Col("Win rate %", "pct"), Col("Net P&L", "money"),
            Col("Avg profit (winning trades)", "money"), Col("Avg loss (losing trades)", "money"),
            Col("Profit factor", "ratio")]
    tr = b.trades

    def sec(title: str, key: str, fn, order: list[str] | None = None) -> Section:
        groups: dict[str, list[dict]] = {}
        for t in tr:
            groups.setdefault(fn(t), []).append(t)
        names = order or sorted(groups)
        rows = []
        for g in names:
            if g not in groups:
                continue
            st = M.group_stats(groups[g])
            rows.append({"Group": g, "Trades": st["trades"], "Win rate %": _pct(st["win_rate"]), "Net P&L": st["net"],
                         "Avg profit (winning trades)": st["avg_profit"], "Avg loss (losing trades)": st["avg_loss"],
                         "Profit factor": st["profit_factor"]})
        return Section(title, cols, rows, key=key)

    def wd(t):
        if t.get("entry_t"):
            return M.WEEKDAYS[M.ist(t["entry_t"]).weekday()]
        return M.WEEKDAYS[date.fromisoformat(t["day"]).weekday()] + " (trade day)" if t.get("day") else "unknown"

    def hr(t):
        return f"{M.ist(t['entry_t']).hour:02d}:00-{M.ist(t['entry_t']).hour:02d}:59 IST" if t.get("entry_t") else "unknown"

    secs = [sec("By weekday of entry", "t_wd", wd, list(M.WEEKDAYS) + [w + " (trade day)" for w in M.WEEKDAYS] + ["unknown"]),
            sec("By hour of entry (IST)", "t_hr", hr),
            sec("By session of entry", "t_ss", lambda t: M.session_of(M.ist(t["entry_t"]).hour) if t.get("entry_t") else "unknown"),
            sec("Long versus short", "t_ls", lambda t: _side(t.get("side"))),
            sec("By holding time", "t_hold", lambda t: M.hold_bucket((t["exit_t"] - t["entry_t"]) / 3600.0
                                                                       if t.get("exit_t") and t.get("entry_t") else None),
                ["under 15 min", "15-60 min", "1-4 hours", "4-24 hours", "1-7 days", "over 7 days",
                 "unknown (no entry or exit time)"]),
            sec("By instrument", "t_ins", lambda t: str(t.get("symbol") or t.get("instrument") or "unknown"))]
    return Sheet("Time Analysis", ["Every closed trade of the selected strategies together, grouped by when and how it "
                                   "was traded. Times are IST."], secs)


def execution_sheet(b: Build) -> Sheet:
    cols = [Col("Order ID"), Col("Trade ID"), Col("Strategy ID"), Col("Strategy name", width=30),
            Col("Signal time (IST)", "datetime"), Col("Order placed (IST)", "datetime"),
            Col("Order executed (IST)", "datetime"), Col("Latency (s)", "num"), Col("Expected entry price", "num"),
            Col("Actual entry price", "num"), Col("Expected exit price", "num"), Col("Actual exit price", "num"),
            Col("Slippage (price points, + is worse)", "num"), Col("Slippage", "money"), Col("Order status"),
            Col("Outcome"), Col("Reason / response", width=40), Col("Book / desk")]
    rows = []
    for t in b.trades + b.opens + b.skipped:
        st = str(t.get("status") or "")
        outcome = {"error": "Failed", "skipped": "Missed / not taken", "rejected": "Rejected",
                   "cancelled": "Cancelled"}.get(st.lower(), "Executed" if t.get("entry") is not None else "N/A")
        rows.append({"Order ID": t.get("order_id"), "Trade ID": t.get("trade_id"), "Strategy ID": t["strategy"],
                     "Strategy name": b.name(t["strategy"]), "Signal time (IST)": _d(t.get("signal_t")),
                     "Order placed (IST)": _d(t.get("placed_t")), "Order executed (IST)": _d(t.get("filled_t")),
                     "Latency (s)": t.get("latency_s"), "Expected entry price": t.get("expected_entry"),
                     "Actual entry price": t.get("entry"), "Expected exit price": t.get("expected_exit"),
                     "Actual exit price": t.get("exit"), "Slippage (price points, + is worse)": t.get("slippage_pts"),
                     "Slippage": t.get("slippage"), "Order status": st or None, "Outcome": outcome,
                     "Reason / response": t.get("remarks") or t.get("reason"), "Book / desk": t.get("book")})
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["Outcome"]] = counts.get(r["Outcome"], 0) + 1
    srows = [{"Outcome": k, "Records": v} for k, v in sorted(counts.items())]
    note = ("Paper trading sends no orders: order ids, latency and slippage are N/A." if b.ds.mode == "paper" else
            "Signal time: the paper desk's entry; placed: the record's creation; executed: the fill. Slippage: fill "
            "minus the paper entry, signed by side.")
    return Sheet("Execution Log", [note], [Section("Records by outcome", [Col("Outcome"), Col("Records", "int")], srows,
                                                   key="exec_n"),
                                           Section("Every order and missed trade", cols, rows, key="exec")], freeze_cols=0)


def charges_sheet(b: Build) -> Sheet:
    parts = sorted({k for t in b.trades for k in (t.get("fee_parts") or {})})
    cols = [Col("Strategy ID"), Col("Strategy name", width=30), Col("Closed trades", "int"),
            Col("Trades with cost data", "int")] + [Col(p, "money") for p in parts] + [
        Col("Total trading cost", "money"), Col("Gross P&L (before costs)", "money"), Col("Net P&L (after costs)", "money"),
        Col("Cost % of gross P&L", "pct"), Col("Return % before costs", "pct"), Col("Return % after costs", "pct")]
    rows = []
    for k in b.keys:
        tr = b.trades_by.get(k, [])
        m = b.m[k]
        cap = b.meta(k).get("capital")
        row = {"Strategy ID": k, "Strategy name": b.name(k), "Closed trades": m["closed"],
               "Trades with cost data": m["fees_known"]}
        for p in parts:
            vals = [t["fee_parts"][p] for t in tr if p in (t.get("fee_parts") or {})]
            row[p] = sum(vals) if vals else None
        row.update({"Total trading cost": m["fees_total"], "Gross P&L (before costs)": m["gross_total"],
                    "Net P&L (after costs)": m["net"], "Cost % of gross P&L": _pct(m["cost_pct_gross"]),
                    "Return % before costs": _pct(100.0 * m["gross_total"] / cap) if cap and m["gross_total"] is not None else None,
                    "Return % after costs": _pct(m["return_pct"])})
        rows.append(row)
    tcols = [Col("Trade ID"), Col("Strategy ID"), Col("Day", "date")] + [Col(p, "money") for p in parts] + [
        Col("Total cost", "money"), Col("Gross P&L", "money"), Col("Net P&L", "money")]
    trows = [{"Trade ID": t.get("trade_id"), "Strategy ID": t["strategy"], "Day": t.get("day"),
              **{p: (t.get("fee_parts") or {}).get(p) for p in parts}, "Total cost": t.get("fees"),
              "Gross P&L": t.get("gross"), "Net P&L": t.get("net")}
             for t in b.trades if t.get("fees") is not None or t.get("fee_parts")]
    intro = ["Costs exactly as the records hold them; nothing is deducted twice: Net P&L is the record's own net figure "
             "and Gross is shown only where the record holds it (or holds both the net and every cost)."]
    if not trows:
        intro.append("These records hold no per-trade cost breakdown: costs are N/A.")
    return Sheet("Charges", intro, [Section("By strategy", cols, rows, key="chg"),
                                    Section("By trade", tcols, trows, key="chg_t")], freeze_cols=2)


def comparison_sheet(b: Build) -> Sheet:
    cats = [("Net P&L", "net", True, "money"), ("Return %", "return_pct", True, "pct"),
            ("Win rate %", "win_rate", True, "pct"), ("Winning days %", "win_days_pct", True, "pct"),
            ("Max drawdown %", "max_dd_pct", False, "pct"), ("Profit factor", "profit_factor", True, "ratio"),
            ("Sharpe ratio", "sharpe", True, "ratio"), ("Consistency score", "consistency", True, "num"),
            ("Calmar ratio", "calmar", True, "ratio"), ("Avg daily return %", "avg_daily_return", True, "pct")]
    ranks: dict[str, dict[str, int]] = {}
    for label, key, hib, _ in cats:
        have = [k for k in b.keys if b.m[k][key] is not None]
        have.sort(key=lambda k: -b.m[k][key] if hib else b.m[k][key])
        for i, k in enumerate(have):
            ranks.setdefault(k, {})[label] = i + 1
    sc = [k for k in b.keys if b.rank(k).get("score") is not None]
    sc.sort(key=lambda k: -b.rank(k)["score"])
    for i, k in enumerate(sc):
        ranks.setdefault(k, {})["Existing rank score"] = i + 1
    cols = [Col("Strategy ID"), Col("Strategy name", width=30), Col("Trades", "int"), Col("Trading days", "int")]
    for label, _, _, kind in cats:
        cols.append(Col(label, kind))
    cols.append(Col("Existing rank score", "num"))
    rcols = [Col("Rank: " + label, "int", 11) for label, *_ in cats] + [Col("Rank: Existing rank score", "int", 11)]
    rows = []
    for k in b.keys:
        m = b.m[k]
        row = {"Strategy ID": k, "Strategy name": b.name(k), "Trades": m["closed"], "Trading days": m["trading_days"],
               "Existing rank score": b.rank(k).get("score")}
        for label, key, _, kind in cats:
            row[label] = _pct(m[key]) if kind == "pct" else m[key]
        for c in rcols:
            row[c.name] = ranks.get(k, {}).get(c.name[6:])
        rows.append(row)
    best = []
    for label, *_ in cats + [("Existing rank score",)]:
        top = sorted((k for k in b.keys if ranks.get(k, {}).get(label)), key=lambda k: ranks[k][label])[:3]
        best.append({"Category": "Best " + label.replace("Max drawdown %", "(lowest) max drawdown %"),
                     "1st": b.name(top[0]) if top else None, "2nd": b.name(top[1]) if len(top) > 1 else None,
                     "3rd": b.name(top[2]) if len(top) > 2 else None,
                     "Sample of the 1st (trades / trading days)": f"{b.m[top[0]]['closed']} / {b.m[top[0]]['trading_days']}" if top else None})
    return Sheet("Comparison", ["Each category's rank (1 = best; highlighted 1st-3rd). Small samples rank as they are: "
                                "read the Trades and Trading days columns beside them."],
                 [Section("Leaders by category", [Col("Category", width=30), Col("1st", width=28), Col("2nd", width=28),
                                                  Col("3rd", width=28), Col("Sample of the 1st (trades / trading days)", width=20)],
                          best, key="cmp_best"),
                  Section("Side by side", cols + rcols, rows, key="cmp", top3=True)], freeze_cols=2)


def definitions_sheet(b: Build, report: str) -> Sheet:
    ds, req = b.ds, b.req
    f = req["filters"]
    tr = b.trades
    known = lambda key: sum(1 for t in tr if t.get(key) is not None)  # noqa: E731
    info = [
        ("Report", REPORTS[report]), ("Module", ds.module), ("Source", ds.source_label),
        ("Trading mode", {"paper": "Paper trading (simulated, no broker orders)",
                          "live": "Live trading (real orders, real money)"}[ds.mode]),
        ("Data read from", "; ".join(ds.collections)), ("Export time (IST)", M.ist(ds.snapshot_at).strftime("%Y-%m-%d %H:%M:%S")),
        ("Export time (UTC)", _utc(ds.snapshot_at)), ("Reporting timezone", "IST (UTC+05:30); UTC columns keep the originals"),
        ("Currency", f"P&L in {ds.currency}; prices in each instrument's own currency" +
         ("; no INR and USD amount is ever added together" if ds.currency else "")),
        ("Date range", f"{req['range']['label']}" + (f": {req['range']['from']} to {req['range']['to']}"
                                                     if req['range']['from'] else "")),
        ("Strategies", f"{len(b.keys)} ({req['select']['mode']})"),
        ("Filters", ", ".join(f"{k} = {v}" for k, v in f.items()) or "none"),
        ("Net P&L", ds.pnl_rule), ("Day of a trade", ds.day_rule), ("Capital basis", ds.capital_rule),
        ("Closed trades exported", str(len(tr))), ("Open trades exported", str(len(b.opens))),
        ("Missed / failed records", str(len(b.skipped))),
        ("Completeness", f"entry time on {known('entry_t')} of {len(tr)} trades; entry price on {known('entry')}; "
                         f"quantity on {known('qty')}; gross P&L on {known('gross')}; costs on {known('fees')}"),
        ("Annualisation", f"{ds.annual_days} trading days a year (" +
         ("a 24/7 venue" if ds.annual_days == 365 else "Indian markets") + "); daily statistics use trading days only"),
        ("Historical availability", f"first trading day {min((b.m[k]['first_day'] for k in b.keys if b.m[k]['first_day']), default='none')}, "
                                    f"last {max((b.m[k]['last_day'] for k in b.keys if b.m[k]['last_day']), default='none')}"),
    ] + [(n, x) for n, x in (("Note", t) for t in ds.notes)]
    terms = [
        ("Trading day", "A day on which the strategy closed at least one trade. Calendar days run from its first to its "
                        "last trading day. A no-trade day is a weekday (every day on 24/7 venues) with no closed trade."),
        ("Net P&L", "The record's own P&L after the charges it carries (see 'Net P&L' above). Never re-computed."),
        ("Gross P&L", "Before costs, only where the record holds it or holds both the net and every cost."),
        ("Realized / unrealized", "Realized: closed trades. Unrealized: open trades at their last stored mark."),
        ("Total return %", "Net P&L / capital basis x 100. N/A with no capital basis."),
        ("Avg daily P&L / return", "Net P&L (or return %) / trading days."),
        ("Avg weekly / monthly return", "Mean of the weeks' (months') net P&L in which it traded / capital basis."),
        ("Win rate %", "Winning closed trades (net > 0) / closed trades. Kept apart from winning days %."),
        ("Winning days %", "Trading days with net > 0 / trading days."),
        ("Profit factor", "Sum of winning trades' net / |sum of losing trades' net|. N/A with no losing trade."),
        ("Planned reward:risk", "|target - entry| / |entry - stop| where both are stored, averaged."),
        ("Achieved payoff", "Average winning trade / |average losing trade|."),
        ("Expectancy", "Net P&L / closed trades."),
        ("Equity, drawdown", "Equity = capital + cumulative net P&L after each close; drawdown = peak equity - equity; "
                             "% of the peak. Durations count trading days (daily equity)."),
        ("Sharpe ratio", "Mean daily return / standard deviation x sqrt(annualisation days); at least 10 trading days."),
        ("Sortino ratio", "Mean daily return / downside deviation x sqrt(annualisation days)."),
        ("Calmar ratio", "Mean daily return x annualisation days / max drawdown %."),
        ("Recovery factor", "Net P&L / max drawdown."),
        ("Consistency score", "Winning days % x (1 - share of all profitable-day P&L made on the single best day). "
                              "0-100; high = many winning days and profit spread out."),
        ("Existing rank score", "The leaderboard's own Rank score (strategy_rank), where the board has one."),
        ("Active strategy", "An open trade now, or a trade closed in the last 14 calendar days."),
        ("Portfolio totals", "Each trade belongs to exactly one strategy: totals add each trade once. Capital that "
                             "several strategies share (one paper account's markets) is counted once."),
        ("Correlation", "Pearson correlation of daily net P&L over the days both strategies traded."),
        ("Ranking methodology", "Comparison ranks sort each metric (1 = best; lowest drawdown is best). The risk-adjusted "
                                "rank sorts by Sharpe ratio."),
    ]
    miss = [{"Field": a, "Why it is N/A": w} for a, w in ds.missing]
    if b.cap_missing:
        miss.append({"Field": "returns, equity", "Why it is N/A": f"{b.cap_missing} strategies have no capital basis"})
    return Sheet("Data Definitions", ["How every number was produced, and what the records do not hold."],
                 [Section("This export", [Col("Item", width=26), Col("Value", width=110)],
                          [{"Item": a, "Value": v} for a, v in info], key="def_info"),
                  Section("Metric definitions", [Col("Metric", width=26), Col("Definition and formula", width=110)],
                          [{"Metric": a, "Definition and formula": v} for a, v in terms], key="def_terms"),
                  Section("Missing data", [Col("Field", width=40), Col("Why it is N/A", width=96)], miss, key="def_miss")])


def summary_sheet(b: Build, sheets: list[Sheet]) -> Sheet:
    ms = [b.m[k] for k in b.keys]
    net = sum(m["net"] for m in ms)
    gp = sum(m["gross_profit"] for m in ms)
    gl = sum(m["gross_loss"] for m in ms)
    fees = [m["fees_total"] for m in ms if m["fees_total"] is not None]
    n = sum(m["closed"] for m in ms)
    w = sum(m["wins"] for m in ms)
    pd = b.port_days
    alloc = b.allocated
    eq = [(d, (alloc or 0.0) + c) for d, c in _cum(pd)]
    dd = M.drawdown(eq, alloc or 0.0) if eq else {"max": 0.0, "max_pct": None}
    deployed = sum(m["max_deployed"] or 0.0 for m in ms)
    best = max(b.keys, key=lambda k: b.m[k]["net"]) if b.keys else None
    worst = min(b.keys, key=lambda k: b.m[k]["net"]) if b.keys else None
    full_cap = alloc and not b.cap_missing
    kv = [
        ("Module", b.ds.module), ("Market / source", b.ds.source_label),
        ("Report generated (IST)", M.ist(b.ds.snapshot_at).strftime("%Y-%m-%d %H:%M:%S")),
        ("Date range", b.req["range"]["label"] + (f": {b.req['range']['from']} to {b.req['range']['to']}"
                                                  if b.req["range"]["from"] else "")),
        ("Trading mode", b.ds.mode), ("Currency", b.ds.currency),
        ("Total strategies", len(b.keys)), ("Active strategies", sum(1 for m in ms if m["active"])),
        ("Inactive strategies", sum(1 for m in ms if not m["active"])),
        ("Profitable strategies", sum(1 for m in ms if m["net"] > 0)),
        ("Loss-making strategies", sum(1 for m in ms if m["net"] < 0)),
        ("Total allocated capital", alloc if alloc else "N/A: no capital basis"),
        ("Strategies with no capital basis", b.cap_missing),
        ("Total deployed capital (sum of each strategy's largest position)", deployed or None),
        ("Gross profit (winning trades)", gp), ("Gross loss (losing trades)", gl), ("Total net P&L", net),
        ("Total charges", sum(fees) if fees else "N/A: no cost data on these records"),
        ("Total return %", (net / alloc) if full_cap else "N/A: not every strategy has a capital basis"),
        ("Average daily profit", (net / len(pd)) if pd else None),
        ("Average daily return %", (net / alloc / len(pd)) if full_cap and pd else None),
        ("Total closed trades", n), ("Open trades now", len(b.opens)),
        ("Overall win rate %", (w / n) if n else None),
        ("Best-performing strategy", f"{b.name(best)} ({best})" if best else None),
        ("Worst-performing strategy", f"{b.name(worst)} ({worst})" if worst else None),
        ("Overall maximum drawdown (portfolio, daily)", dd["max"]),
        ("Overall maximum drawdown %", (dd["max_pct"] / 100.0) if dd.get("max_pct") is not None and alloc else None),
        ("Portfolio trading days", len(pd)),
    ]
    pct_items = {"Total return %", "Average daily return %", "Overall win rate %", "Overall maximum drawdown %"}
    money_items = {"Total allocated capital", "Total deployed capital (sum of each strategy's largest position)",
                   "Gross profit (winning trades)", "Gross loss (losing trades)", "Total net P&L", "Total charges",
                   "Average daily profit", "Overall maximum drawdown (portfolio, daily)"}
    rows = [{"Item": a, "Value": v, "_kind": "pct" if a in pct_items else "money" if a in money_items else None}
            for a, v in kv]
    tcols = [Col("Rank", "int"), Col("Strategy ID"), Col("Strategy name", width=34), Col("Net P&L", "money"),
             Col("Return %", "pct"), Col("Win rate %", "pct"), Col("Trades", "int")]

    def top(keys: list[str]) -> list[dict]:
        return [{"Rank": i + 1, "Strategy ID": k, "Strategy name": b.name(k), "Net P&L": b.m[k]["net"],
                 "Return %": _pct(b.m[k]["return_pct"]), "Win rate %": _pct(b.m[k]["win_rate"]),
                 "Trades": b.m[k]["closed"]} for i, k in enumerate(keys)]

    order = sorted(b.keys, key=lambda k: -b.m[k]["net"])
    contents = [{"Sheet": s.name, "What it holds": (s.intro[0] if s.intro else "")[:160]} for s in sheets]
    charts = [Chart("line", "Portfolio equity" if alloc else "Portfolio cumulative net P&L", "pday", "Date",
                    ["Equity" if alloc else "Cumulative P&L"], "Executive Summary", "J3", b.cur),
              Chart("column", "Daily net P&L", "pday", "Date", ["Net P&L"], "Executive Summary", "J21", b.cur),
              Chart("column", "Monthly net P&L", "pmonth", "Month", ["Net P&L"], "Executive Summary", "J39", b.cur)]
    return Sheet("Executive Summary", [f"{b.ds.module}: {REPORTS[b.req['report']]}"],
                 [Section("Summary", [Col("Item", width=44), Col("Value", "auto", 30)], rows, key="sum"),
                  Section("Top 10 strategies (net P&L)", tcols, top(order[:10]), key="top10"),
                  Section("Bottom 10 strategies (net P&L)", tcols, top(list(reversed(order))[:10]), key="bottom10"),
                  Section("Contents", [Col("Sheet", "link", 24), Col("What it holds", width=90)], contents, key="contents")],
                 charts)


def _cum(pd: dict[str, dict]) -> list[tuple[str, float]]:
    out, c = [], 0.0
    for d, x in pd.items():
        c += x["net"]
        out.append((d, c))
    return out


def build(ds: Dataset, req: dict, today: str) -> tuple[Build, list[Sheet]]:
    b = Build(ds, req, today)
    rep = req["report"]
    sheets: list[Sheet] = []
    fills = fills_sheet(b)
    if rep in ("full", "selected"):
        sheets = [leaderboard(b), trades_sheet(b)] + ([fills] if fills else []) + [
            daily_sheet(b), weekly_sheet(b), *monthly_sheets(b), *equity_sheets(b), open_sheet(b), config_sheet(b),
            risk_sheet(b), time_sheet(b), execution_sheet(b), charges_sheet(b), comparison_sheet(b), portfolio_sheet(b)]
    elif rep == "leaderboard":
        sheets = [leaderboard(b)]
    elif rep == "trades":
        sheets = [trades_sheet(b)] + ([fills] if fills else [])
    elif rep == "daily":
        sheets = [daily_sheet(b), portfolio_sheet(b)]
    elif rep == "monthly":
        sheets = [*monthly_sheets(b), portfolio_sheet(b)]
    elif rep == "open":
        sheets = [open_sheet(b)]
    elif rep == "config":
        sheets = [config_sheet(b)]
    elif rep == "execution":
        sheets = [execution_sheet(b)] + ([fills] if fills else [])
    sheets.append(definitions_sheet(b, rep))
    if rep in ("full", "selected"):
        sheets.insert(0, summary_sheet(b, sheets))
    return b, sheets
