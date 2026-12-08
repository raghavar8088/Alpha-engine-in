"""An export request: validated, normalised, and named.

A request is a plain dict (it travels to the worker process as JSON):

  source   {"kind": "rank", "board": "<board>", "params": {...}, "currency": "INR" | "USD"}
           {"kind": "premium"}                      Premium Strategies paper accounts (ids: "acct" or "acct|mkt")
           {"kind": "delta", "desk": "<desk>"}      a Delta Exchange real-money desk (ids: "acct|mkt")
  module   the page's name for the file name and the summary, e.g. "Premium Strategies - Crypto"
  report   full | leaderboard | trades | daily | monthly | open | selected | config | execution
  format   xlsx | csv | json
  select   {"mode": "all" | "ids" | "active" | "inactive" | "profitable" | "losing", "ids": [...]}
           ids, when given, are the board's strategies (mode "all" then means all of them): a leaderboard knows
           which strategies it lists; the trades themselves are always read from the database
  range    {"preset": today | yesterday | 7d | 15d | 30d | 3m | 6m | 1y | custom | all, "from": "YYYY-MM-DD", "to": ...}
  filters  {"market", "symbol", "timeframe", "account", "variant": text, "side": "long" | "short"}
  labels   {"<id>": {"name", "capital", "market"}}: what the page shows for each strategy (names only label rows)
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))

REPORTS: dict[str, str] = {
    "full": "Full Performance Report",
    "leaderboard": "Strategy Leaderboard",
    "trades": "Complete Trade History",
    "daily": "Daily Performance",
    "monthly": "Monthly Performance",
    "open": "Open Positions",
    "selected": "Selected Strategies",
    "config": "Strategy Configuration",
    "execution": "Execution Logs",
}
# the words a file name carries for each report
FILE_WORDS: dict[str, str] = {
    "full": "Full_Report", "leaderboard": "Strategy_Leaderboard", "trades": "Trade_History",
    "daily": "Daily_Performance", "monthly": "Monthly_Performance", "open": "Open_Positions",
    "selected": "Selected_Strategies", "config": "Strategy_Configuration", "execution": "Execution_Logs",
}
FORMATS = ("xlsx", "csv", "json")
SELECT_MODES = ("all", "ids", "active", "inactive", "profitable", "losing")
RANGES = ("today", "yesterday", "7d", "15d", "30d", "3m", "6m", "1y", "custom", "all")
RANGE_LABELS = {"today": "Today", "yesterday": "Yesterday", "7d": "Last 7 days", "15d": "Last 15 days",
                "30d": "Last 30 days", "3m": "Last 3 months", "6m": "Last 6 months", "1y": "Last 1 year",
                "custom": "Custom range", "all": "All time (since each strategy's first trade)"}
FILTER_KEYS = ("market", "symbol", "timeframe", "account", "variant")
MAX_IDS = 5000
ACTIVE_DAYS = 14          # "active": an open trade now, or a trade closed in the last 14 calendar days

# a strategy id as the boards write them ("TW-01", "acct|mkt", "v2_orb+vwap (15m)"): only ever a database VALUE and a
# cell, never code or a path (file names go through _slug)
_SAFE = re.compile(r"^[A-Za-z0-9_.\-@&|:+#/(),=' ]{1,96}$")
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _text(v: Any, n: int) -> str:
    return _CTRL.sub(" ", str(v or "")).strip()[:n]


def _safe(v: Any, what: str) -> str:
    s = str(v or "").strip()
    if not _SAFE.match(s):
        raise ValueError(f"bad {what}")
    return s


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def today_ist(now: datetime | None = None) -> date:
    return (now or datetime.now(timezone.utc)).astimezone(IST).date()


def _months_back(d: date, months: int) -> date:
    y, m = d.year, d.month - months
    while m <= 0:
        m += 12
        y -= 1
    last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
    return date(y, m, min(d.day, last))


def range_days(preset: str, frm: str | None = None, to: str | None = None,
               now: datetime | None = None) -> tuple[str | None, str | None]:
    """The first and last IST day a preset covers (inclusive); (None, None) for all time."""
    t = today_ist(now)
    if preset == "all":
        return None, None
    if preset == "today":
        a = b = t
    elif preset == "yesterday":
        a = b = t - timedelta(days=1)
    elif preset in ("7d", "15d", "30d"):
        a, b = t - timedelta(days=int(preset[:-1]) - 1), t
    elif preset in ("3m", "6m"):
        a, b = _months_back(t, int(preset[0])) + timedelta(days=1), t
    elif preset == "1y":
        a, b = _months_back(t, 12) + timedelta(days=1), t
    elif preset == "custom":
        if not (frm and _DAY.match(frm)) or not (to and _DAY.match(to)):
            raise ValueError("a custom range needs from and to as YYYY-MM-DD")
        a, b = date.fromisoformat(frm), date.fromisoformat(to)
        if a > b:
            raise ValueError("the range starts after it ends")
    else:
        raise ValueError(f"unknown date range {preset!r}")
    return a.isoformat(), b.isoformat()


def _source(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("source is required")
    kind = raw.get("kind")
    if kind == "rank":
        from app.services import strategy_days
        board = str(raw.get("board") or "")
        if not strategy_days.known(board):
            raise ValueError(f"no trade record for a board called {board!r}")
        params = strategy_days.clean_params(board, {k: (None if v is None else str(v))
                                                    for k, v in dict(raw.get("params") or {}).items()})
        cur = str(raw.get("currency") or "INR").upper()
        if cur not in ("INR", "USD"):
            raise ValueError("currency is INR or USD")
        return {"kind": "rank", "board": board, "params": params, "currency": cur}
    if kind == "premium":
        return {"kind": "premium"}
    if kind == "delta":
        desk = str(raw.get("desk") or "")
        from app.services import premium_live
        if desk not in premium_live.DESKS:
            raise ValueError(f"no Delta desk called {desk!r}")
        return {"kind": "delta", "desk": desk}
    raise ValueError("source kind is rank, premium or delta")


def parse(body: Any, now: datetime | None = None) -> dict:
    """The request, checked and normalised; ValueError says what is wrong."""
    if not isinstance(body, dict):
        raise ValueError("the request is a JSON object")
    src = _source(body.get("source"))
    report = str(body.get("report") or "full")
    if report not in REPORTS:
        raise ValueError(f"unknown report {report!r}")
    fmt = str(body.get("format") or "xlsx").lower()
    if fmt not in FORMATS:
        raise ValueError("format is xlsx, csv or json")

    sel = body.get("select") or {}
    mode = str(sel.get("mode") or "all")
    if mode not in SELECT_MODES:
        raise ValueError(f"unknown strategy selection {mode!r}")
    ids_raw = sel.get("ids") or []
    if not isinstance(ids_raw, list) or len(ids_raw) > MAX_IDS:
        raise ValueError(f"ids is a list of at most {MAX_IDS}")
    ids = list(dict.fromkeys(_safe(i, "strategy id") for i in ids_raw))
    if mode == "ids" and not ids:
        raise ValueError("pick at least one strategy")
    if src["kind"] == "premium" and not ids:
        raise ValueError("a Premium Strategies export lists the board's accounts")

    rng = body.get("range") or {}
    preset = str(rng.get("preset") or "all")
    if preset not in RANGES:
        raise ValueError(f"unknown date range {preset!r}")
    d_from, d_to = range_days(preset, rng.get("from"), rng.get("to"), now)

    flt_raw = body.get("filters") or {}
    filters: dict[str, str] = {}
    for k in FILTER_KEYS:
        v = _text(flt_raw.get(k), 64)
        if v:
            filters[k] = v
    side = str(flt_raw.get("side") or "").lower()
    if side in ("long", "short"):
        filters["side"] = side

    labels: dict[str, dict] = {}
    lab_raw = body.get("labels") or {}
    if isinstance(lab_raw, dict):
        for k, v in list(lab_raw.items())[:MAX_IDS]:
            if not _SAFE.match(str(k)) or not isinstance(v, dict):
                continue
            labels[str(k)] = {"name": _text(v.get("name"), 200) or None, "capital": _num(v.get("capital")),
                              "market": _text(v.get("market"), 64) or None}

    module = _text(body.get("module"), 80) or "Strategies"
    return {"source": src, "module": module, "report": report, "format": fmt,
            "select": {"mode": mode, "ids": ids},
            "range": {"preset": preset, "from": d_from, "to": d_to, "label": RANGE_LABELS[preset]},
            "filters": filters, "labels": labels}


def _slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9.\-]+", "_", s).strip("_")
    return re.sub(r"_+", "_", s)[:60] or "Strategies"


def file_name(req: dict, ext: str, day: date | None = None) -> str:
    """Premium_Strategies_Full_Report_2026-12-07.xlsx; one strategy's full report: DT-02_Complete_Performance_....xlsx"""
    d = (day or today_ist()).isoformat()
    ids = req["select"]["ids"]
    if req["select"]["mode"] == "ids" and len(ids) == 1:
        who = _slug(ids[0].replace("|", "_"))
        words = "Complete_Performance" if req["report"] in ("full", "selected") else FILE_WORDS[req["report"]]
        return f"{who}_{words}_{d}.{ext}"
    scope = "Selected" if req["select"]["mode"] == "ids" else ""
    parts = [_slug(req["module"]), scope, FILE_WORDS[req["report"]], d]
    return "_".join(p for p in parts if p) + f".{ext}"


def fingerprint(req: dict) -> str:
    """The same request twice is the same export (a double click starts one job, not two)."""
    import hashlib
    import json
    key = {k: req[k] for k in ("source", "report", "format", "select", "range", "filters")}
    return hashlib.sha1(json.dumps(key, sort_keys=True, default=str).encode()).hexdigest()[:16]
