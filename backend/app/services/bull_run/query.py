"""Reading the Bull-Run module: the tabs, filters, sorting, the stock page, the exports and the watchlist."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta, timezone

from app.core.db import screener_fundamentals_collection
from app.services.bull_run import engine as E
from app.services.bull_run import score as S
from app.services.bull_run import tech as T
from app.services.bull_run import xlsx

COLUMNS = {
    "rank": "Rank", "name": "Stock", "symbol": "NSE symbol", "sector": "Sector", "industry": "Industry",
    "mcap": "Market cap (Rs Cr)", "cap_bucket": "Market-cap category", "close": "Price", "chg1d": "Day change %",
    "ltp": "Live price", "ltp_chg": "Live change %",
    "rating": "Rating", "overall": "Overall score", "fund": "Fundamental", "technical": "Technical", "momentum": "Momentum",
    "bull": "Bull-run strength", "growth_score": "Growth", "business_score": "Business quality",
    "valuation_score": "Valuation", "inst_score": "Institutional", "sector_score": "Sector strength",
    "risk_score": "Risk (higher = riskier)", "risk_label": "Risk level", "stage_label": "Bull-run stage",
    "run_start": "Run started", "run_start_px": "Run start price", "run_cal_days": "Run length (days)",
    "run_ret": "Run return %", "r1d": "1D %", "r1w": "1W %", "r2w": "2W %", "r1m": "1M %", "r2m": "2M %", "r3m": "3M %",
    "r6m": "6M %", "r1y": "1Y %", "r2y": "2Y %", "r3y": "3Y %", "r5y": "5Y %", "r10y": "10Y %",
    "rev_growth": "Revenue growth % (qtr YoY)", "profit_growth": "Profit growth % (qtr YoY)", "eps_growth": "EPS growth % (qtr YoY)",
    "roe": "ROE %", "roce": "ROCE %", "de": "Debt/equity", "pe": "P/E", "promoter": "Promoter %", "pledge": "Pledge %",
    "fii": "FII %", "dii": "DII %", "rsi": "RSI", "adx": "ADX", "rv": "Relative volume", "hi52": "52-week high",
    "from_hi52": "From 52W high %", "ath": "All-time high", "from_ath": "From ATH %", "support": "Support",
    "resistance": "Resistance", "reversal_risk": "Reversal risk", "q_since": "Qualified on", "q_ret": "Since qualified %",
    "v_at": "Data as of",
}
TABLE_FIELDS = sorted(set(COLUMNS) - {"rank"} | {
    "stage", "stage_key", "rating_key", "qualified", "strong_fund", "early_candidate", "fund_rating", "risk_level",
    "flag_labels", "failed_gates", "patterns", "vcp", "fresh_bo", "fresh_bo_vol", "potential_bo", "healthy_pullback",
    "new_hi52", "new_ath", "inst_accum", "earnings_accel", "multibagger", "undervalued", "sector_leader", "sector_rank",
    "weakening", "q_px", "last_run_end", "last_run_end_px", "since_end_ret", "index_label", "indices", "tt",
    "rs_rating", "run_start_clipped", "confirm_date", "pivot", "lender", "data_ok", "data_note", "critical",
    "q_latest", "ltp_at", "industry_group", "peg", "pb", "cats", "fund_cov", "accel", "ext50", "dd_from_peak",
    "run_mdd", "tv_3m", "rs_n500_3m", "rs_n50_3m", "sector_rel_3m", "piotroski", "piotroski_of", "graham_mos",
    "updated_at", "delisted_or_missing"})
PROJ = {k: 1 for k in TABLE_FIELDS}

TABS = {
    "qualified": ("All Qualified Stocks", {"qualified": True}, "overall", False),
    "early": ("Early Bull-Run Stocks", {"stage": 2}, "fund", True),
    "confirmed": ("Confirmed Bull-Run Stocks", {"stage": 3}, "overall", True),
    "strong": ("Strong Bull-Run Stocks", {"stage": {"$in": [4, 5]}}, "overall", True),
    "potential_breakout": ("Potential Breakout Stocks", {"potential_bo": True}, "overall", True),
    "fresh_breakout": ("Fresh Breakout Stocks", {"fresh_bo": True}, "overall", True),
    "pullback": ("Fundamentally Strong Pullback Stocks", {"healthy_pullback": True}, "fund", True),
    "undervalued": ("Fundamentally Strong Undervalued Stocks", {"undervalued": True}, "valuation_score", True),
    "high52": ("52-Week High Stocks", {"from_hi52": {"$gte": -2}}, "overall", True),
    "ath": ("All-Time High Stocks", {"from_ath": {"$gte": -3}}, "overall", True),
    "inst_accum": ("Institutional Accumulation", {"inst_accum": True}, "inst_score", True),
    "earnings_accel": ("Earnings Acceleration", {"earnings_accel": True}, "growth_score", True),
    "sector_leaders": ("Sector Leaders", {"sector_leader": True}, "overall", False),
    "multibagger": ("Potential Multibagger Candidates", {"multibagger": True}, "overall", False),
    "newly_qualified": ("Newly Qualified Stocks", {"qualified": True}, "q_since", False),
    "weakening": ("Weakening Bull-Run Stocks", {"weakening": True}, "fund", True),
    "exit_history": ("Bull-Run Exit History", {"last_run_end": {"$ne": None}}, "last_run_end", True),
    "all": ("All stocks", {}, "overall", False),
}
SORTABLE = set(COLUMNS) | {"stage", "q_since", "last_run_end", "since_end_ret", "rs_rating", "tv_3m", "ext50",
                           "dd_from_peak", "growth_score", "valuation_score", "inst_score"}


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


async def build_query(tab: str, q: str | None, f: dict, cfg: dict) -> tuple[dict, str, bool]:
    """(mongo filter, default sort field, whether the strong-fundamentals universe applies)."""
    label, base, sort, strong_only = TABS.get(tab, TABS["all"])
    flt: dict = {"delisted_or_missing": {"$ne": True}, **base}
    if tab == "newly_qualified":
        flt["q_since"] = {"$gte": (date.today() - timedelta(days=14)).isoformat()}
    if strong_only and f.get("universe", "strong") == "strong":
        flt["fund"] = {"$gte": cfg["thresholds"]["fund_min"]}
    if tab == "watchlist":
        syms = [d["_id"] async for d in E.watchlist.find({}, {"_id": 1})]
        flt = {"_id": {"$in": syms}}
    if q:
        rx = re.escape(q.strip())
        flt["$or"] = [{"_id": {"$regex": f"^{rx}", "$options": "i"}}, {"name": {"$regex": rx, "$options": "i"}}]
    for key, field in (("cap", "cap_bucket"), ("sector", "sector"), ("industry", "industry"), ("rating", "rating"),
                       ("risk", "risk_label")):
        if f.get(key):
            vals = [x for x in str(f[key]).split("|") if x]
            flt[field] = {"$in": vals} if len(vals) > 1 else vals[0]
    if f.get("index"):
        flt["indices"] = f["index"]
    if f.get("stages"):
        st = [int(x) for x in str(f["stages"]).split(",") if x.strip().isdigit()]
        if st:
            flt["stage"] = {"$in": st}
    for key, field in (("min_overall", "overall"), ("min_fund", "fund"), ("min_bull", "bull"), ("min_liq", "tv_3m")):
        v = _num(f.get(key))
        if v is not None:
            cur = flt.get(field) if isinstance(flt.get(field), dict) else {}
            flt[field] = {**cur, "$gte": max(v, cur.get("$gte", v))}
    if f.get("max_risk"):
        lv = {"low": ["Low"], "moderate": ["Low", "Moderate"], "high": ["Low", "Moderate", "High"]}.get(f["max_risk"])
        if lv:
            flt["risk_label"] = {"$in": lv}
    return flt, sort, strong_only


async def table(tab: str, q: str | None, f: dict, sort: str | None, desc: bool, page: int, size: int) -> dict:
    cfg = await E.config()
    flt, dsort, strong_only = await build_query(tab, q, f, cfg)
    key = sort if sort in SORTABLE else dsort
    if key == "rank":
        key = dsort
    direction = -1 if desc else 1
    total = await E.rows.count_documents(flt)
    cur = E.rows.find(flt, PROJ).sort([(key, direction), ("overall", -1), ("_id", 1)]).skip(page * size).limit(size)
    out = []
    i = page * size
    async for d in cur:
        i += 1
        d["symbol"] = d.pop("_id")
        d["rank"] = i
        out.append(d)
    return {"tab": tab, "label": TABS.get(tab, ("Watchlist",))[0] if tab != "watchlist" else "Watchlist", "total": total,
            "page": page, "size": size, "sort": key, "desc": desc, "rows": out,
            "universe": "strong" if strong_only and f.get("universe", "strong") == "strong" else "all",
            "fund_min": cfg["thresholds"]["fund_min"]}


async def facets() -> dict:
    out = {}
    for field in ("sector", "industry", "cap_bucket", "rating", "risk_label"):
        vals = await E.rows.distinct(field, {"delisted_or_missing": {"$ne": True}})
        out[field] = sorted(v for v in vals if v)
    out["indices"] = [{"key": k, "label": lbl} for k, lbl in (
        ("nifty50", "NIFTY 50"), ("niftynext50", "NIFTY Next 50"), ("nifty100", "NIFTY 100"), ("nifty200", "NIFTY 200"),
        ("niftymidcap150", "NIFTY Midcap 150"), ("nifty500", "NIFTY 500"), ("niftysmallcap250", "NIFTY Smallcap 250"),
        ("niftymicrocap250", "NIFTY Microcap 250"), ("niftytotalmarket", "NIFTY Total Market"),
        ("nserest", "Not in a NIFTY index"))]
    out["stages"] = [{"n": n, "key": k, "label": lbl} for n, (k, lbl) in T.STAGES.items() if n]
    out["tabs"] = [{"key": k, "label": v[0]} for k, v in TABS.items() if k != "all"]
    out["columns"] = [{"key": k, "label": v} for k, v in COLUMNS.items()]
    return out


async def export(tab: str, q: str | None, f: dict, sort: str | None, desc: bool, cols: list[str], fmt: str) -> tuple[bytes, str, str]:
    res = await table(tab, q, f, sort, desc, 0, 5000)
    cols = [c for c in cols if c in COLUMNS] or list(COLUMNS)
    head = [COLUMNS[c] for c in cols]
    body = [[r.get(c) for c in cols] for r in res["rows"]]
    stamp = datetime.now(E.IST).strftime("%Y%m%d-%H%M")
    name = f"bull-run-{tab}-{stamp}"
    if fmt == "xlsx":
        return xlsx.build(head, body, res["label"][:31]), f"{name}.xlsx", \
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    for r in body:
        w.writerow(["" if v is None else ("Yes" if v is True else "No" if v is False else v) for v in r])
    return ("﻿" + buf.getvalue()).encode("utf-8"), f"{name}.csv", "text/csv; charset=utf-8"


# ── the stock page ───────────────────────────────────────────────────────────────


def _tbl(page: dict, key: str, n: int | None = None) -> dict:
    per = list(page.get(key + "_periods") or [])
    rows = page.get(key) or {}
    if n:
        per = per[-n:]
        rows = {k: list(v)[-n:] for k, v in rows.items()}
    return {"periods": per, "rows": [{"label": k, "values": v} for k, v in rows.items()]}


def _strengths(detail: dict) -> tuple[list[str], list[str]]:
    parts = []
    for cat in ("growth", "profitability", "debt_cash", "business", "governance", "valuation", "institutional"):
        for p in ((detail.get("_breakdown") or {}).get(cat) or {}).get("parts") or []:
            if p.get("score") is not None and p.get("value") is not None:
                parts.append((p["score"], p, cat))
    parts.sort(key=lambda x: -x[0])

    def say(p):
        v = p["value"]
        unit = p.get("unit") or ""
        if isinstance(v, (int, float)):
            vs = f"{v:,.2f}".rstrip("0").rstrip(".") + ("%" if unit == "%" else f" {unit}" if unit and unit not in ("yes/no",) else "")
        else:
            vs = str(v)
        return f"{p['label']}: {vs}"
    strong = [say(p) for s, p, _ in parts if s >= 80][:6]
    weak = [say(p) for s, p, _ in reversed(parts) if s <= 40][:6]
    return strong, weak


async def stock(sym: str) -> dict | None:
    sym = sym.upper().strip()
    row = await E.rows.find_one({"_id": sym})
    if not row:
        return None
    row["symbol"] = row.pop("_id")
    detail = E.read_detail(sym) or {}
    fdoc = await E.fundc.find_one({"_id": sym}) or {}
    f = fdoc.get("f") or {}
    page = await screener_fundamentals_collection.find_one({"_id": sym}, {"about": 1, "pros": 1, "cons": 1, "quarters": 1,
                                                                          "quarters_periods": 1, "profit_loss": 1,
                                                                          "profit_loss_periods": 1, "balance_sheet": 1,
                                                                          "balance_sheet_periods": 1, "cash_flow": 1,
                                                                          "cash_flow_periods": 1, "ratios_table": 1,
                                                                          "ratios_table_periods": 1, "shareholding": 1,
                                                                          "shareholding_periods": 1, "ratios": 1, "ranges": 1,
                                                                          "fetched_at": 1, "source_url": 1, "basis": 1,
                                                                          "basis_note": 1}) or {}
    peers = []
    if row.get("industry_group") or row.get("industry"):
        key = {"industry_group": row["industry_group"]} if row.get("industry_group") else {"industry": row["industry"]}
        async for d in E.rows.find({**key, "delisted_or_missing": {"$ne": True}},
                                   {"name": 1, "close": 1, "mcap": 1, "overall": 1, "fund": 1, "bull": 1, "pe": 1, "roce": 1,
                                    "roe": 1, "de": 1, "r1y": 1, "stage_label": 1, "stage": 1, "rating": 1,
                                    "profit_growth": 1, "rev_growth": 1}).sort("mcap", -1).limit(15):
            d["symbol"] = d.pop("_id")
            peers.append(d)
    st = await E.meta.find_one({"_id": "status"}, {"sectors": 1, "header": 1, "as_of": 1}) or {}
    sector = (st.get("sectors") or {}).get(row.get("sector")) if row.get("sector") else None
    strong, weak = _strengths(detail)
    cfg = await E.config()
    eps = [e async for e in E.episodes.find({"sym": sym}, {"_id": 0}).sort("start", -1).limit(20)]
    evs = [e async for e in E.events.find({"sym": sym}, {"_id": 0}).sort("day", -1).limit(40)]
    wl = await E.watchlist.find_one({"_id": sym})
    from app.services.bull_run import paper
    paper_pos = [p async for p in paper.positions.find({"sym": sym}).sort("signal_day", -1).limit(10)]
    return {
        "row": row, "detail": {k.lstrip("_"): v for k, v in detail.items()}, "features": f,
        "statements": {"quarters": _tbl(page, "quarters"), "annual": _tbl(page, "profit_loss"),
                       "balance_sheet": _tbl(page, "balance_sheet"), "cash_flow": _tbl(page, "cash_flow"),
                       "ratios": _tbl(page, "ratios_table"), "shareholding": _tbl(page, "shareholding")},
        "about": page.get("about"), "pros": page.get("pros") or [], "cons": page.get("cons") or [],
        "ratios": page.get("ratios"), "ranges": page.get("ranges"),
        "source": {"url": page.get("source_url"), "fetched_at": page.get("fetched_at"), "basis": page.get("basis"),
                   "basis_note": page.get("basis_note")},
        "peers": peers, "sector": sector, "market": (st.get("header") or {}).get("market"),
        "strengths": strong, "weaknesses": weak, "thresholds": cfg["thresholds"], "weights": cfg["weights"],
        "episodes": eps, "events": evs, "watch": bool(wl), "watch_note": (wl or {}).get("note"), "paper": paper_pos,
        "category_labels": S.CATEGORY_LABELS,
        "not_available": [
            "gross margin (no cost-of-goods line in screener.in's summary statements)",
            "current and quick ratios, cash balance and contingent liabilities (not split out in the summary balance sheet)",
            "mutual-fund holding on its own (screener.in reports DIIs as one figure)",
            "promoter pledge and insider-trading disclosures (NSE's feeds do not answer this server)",
            "earnings estimates, surprises and revisions; management guidance and commentary; order books and market share",
            "capital adequacy, CASA and provision coverage for banks",
        ],
    }


# ── forward record ───────────────────────────────────────────────────────────────


async def record() -> dict:
    """The live record: every qualification since the module's first run, with its return so far."""
    eps = [e async for e in E.episodes.find({}, {"_id": 0}).sort("start", -1).limit(2000)]
    open_ = [e for e in eps if not e.get("end")]
    closed = [e for e in eps if e.get("end")]

    def stats(xs, key):
        v = sorted(x[key] for x in xs if x.get(key) is not None)
        if not v:
            return None
        return {"n": len(v), "avg": round(sum(v) / len(v), 2), "median": v[len(v) // 2],
                "pos": round(100 * sum(1 for x in v if x > 0) / len(v), 1), "max": v[-1], "min": v[0]}
    first = min((e["start"] for e in eps), default=None)
    return {"since": first, "open": len(open_), "closed": len(closed), "open_stats": stats(open_, "ret"),
            "closed_stats": stats(closed, "ret"), "after_exit": stats(closed, "after_exit_ret"),
            "episodes": eps[:300]}
